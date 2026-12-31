"""Local face detection and feature matching with an explicit mock fallback.

The preferred path uses OpenCV Zoo YuNet and SFace models.  When either model
or OpenCV's contrib face API is unavailable, the app switches to a deterministic
mock feature generator.  The caller receives ``mode='mock'`` and must display
that state to the user.
"""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:  # Optional during repository tests. requirements.txt installs both.
    import cv2  # type: ignore
except Exception:  # pragma: no cover - exercised on minimal environments
    cv2 = None

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover - exercised on minimal environments
    np = None


ROOT = Path(__file__).resolve().parent
# OpenCV's ONNX loader on Windows can mishandle a non-ASCII absolute path in
# some builds. The app is launched from the project root, so a relative models
# path keeps the loader reliable while remaining local-only.
MODELS_DIR = Path("models")
DETECTION_MODEL = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
RECOGNITION_MODEL = MODELS_DIR / "face_recognition_sface_2021dec.onnx"
REAL_COSINE_THRESHOLD = 0.363
MOCK_COSINE_THRESHOLD = 0.90


@dataclass(frozen=True)
class ModelStatus:
    available: bool
    mode: str
    message: str
    detection_path: str
    recognition_path: str


_detector: Any = None
_recognizer: Any = None
_loaded_model_key: tuple[str, str] | None = None
_auto_download_attempted = False

MODEL_URLS = {
    "face_detection_yunet_2023mar.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def _attempt_auto_download_models() -> None:
    """Best-effort model bootstrap for cloud deployments.

    Local Windows runs can use ``download_models.py``. Streamlit Cloud and
    Docker deployments may not have the 39 MB SFace file in the repository,
    so the first model-status check tries the official OpenCV Zoo URLs once.
    Failure is intentionally silent here because the UI must fall back to an
    explicit mock mode instead of preventing the app from starting.
    """

    global _auto_download_attempted
    if _auto_download_attempted or os.getenv("FACE_MODEL_AUTO_DOWNLOAD", "1").lower() in {"0", "false", "no"}:
        return
    _auto_download_attempted = True
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        for filename, url in MODEL_URLS.items():
            destination = MODELS_DIR / filename
            if destination.exists() and destination.stat().st_size > 100_000:
                continue
            temporary = destination.with_suffix(destination.suffix + ".part")
            request = urllib.request.Request(url, headers={"User-Agent": "community-face-course-demo/1.0"})
            with urllib.request.urlopen(request, timeout=25) as response, temporary.open("wb") as output:
                shutil.copyfileobj(response, output)
            if temporary.stat().st_size < 100_000:
                raise RuntimeError("下载文件过小")
            temporary.replace(destination)
    except Exception:
        for partial in MODELS_DIR.glob("*.onnx.part"):
            partial.unlink(missing_ok=True)


def get_model_status() -> ModelStatus:
    _attempt_auto_download_models()
    has_files = DETECTION_MODEL.exists() and RECOGNITION_MODEL.exists()
    has_api = bool(cv2 is not None and hasattr(cv2, "FaceDetectorYN") and hasattr(cv2, "FaceRecognizerSF"))
    if has_files and has_api:
        provisional = ModelStatus(True, "real", "OpenCV YuNet + SFace 本地模型已就绪", str(DETECTION_MODEL), str(RECOGNITION_MODEL))
        if _load_real_models(provisional):
            return provisional
        return ModelStatus(False, "mock", "当前为模拟模式。模型文件存在但加载失败，请检查 ONNX 文件和 OpenCV 版本。", str(DETECTION_MODEL), str(RECOGNITION_MODEL))
    missing = []
    if not DETECTION_MODEL.exists():
        missing.append(DETECTION_MODEL.name)
    if not RECOGNITION_MODEL.exists():
        missing.append(RECOGNITION_MODEL.name)
    if not has_api:
        missing.append("opencv-contrib-python / FaceRecognizerSF API")
    return ModelStatus(False, "mock", f"当前为模拟模式。未就绪项：{', '.join(missing)}", str(DETECTION_MODEL), str(RECOGNITION_MODEL))


def _load_real_models(status: ModelStatus | None = None) -> bool:
    global _detector, _recognizer, _loaded_model_key
    status = status or get_model_status()
    if not status.available or cv2 is None:
        return False
    key = (status.detection_path, status.recognition_path)
    if _detector is not None and _recognizer is not None and _loaded_model_key == key:
        return True
    try:
        _detector = cv2.FaceDetectorYN.create(str(DETECTION_MODEL), "", (320, 320), 0.90, 0.30, 5000)
        _recognizer = cv2.FaceRecognizerSF.create(str(RECOGNITION_MODEL), "")
        _loaded_model_key = key
        return True
    except Exception:
        _detector = None
        _recognizer = None
        _loaded_model_key = None
        return False


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [float(value / norm) for value in values]


def mock_feature_from_seed(seed: str) -> list[float]:
    """Create a deterministic, non-biometric feature for demo residents."""

    digest = hashlib.sha256(f"course-demo-face::{seed}".encode("utf-8")).digest()
    values = []
    for index in range(64):
        byte = digest[index % len(digest)]
        mix = digest[(index * 7 + 3) % len(digest)]
        values.append(((byte ^ mix) / 255.0) - 0.5)
    return _normalize(values)


def _mock_feature_from_bytes(image_bytes: bytes) -> list[float]:
    marker = b"MOCK_DEMO:"
    if image_bytes.startswith(marker):
        seed = image_bytes[len(marker):].decode("utf-8", errors="ignore") or "default"
        return mock_feature_from_seed(seed)
    digest = hashlib.sha256(image_bytes).digest()
    values = []
    for index in range(64):
        values.append((digest[index % len(digest)] / 127.5) - 1.0)
    return _normalize(values)


def create_mock_demo_payload(seed: str) -> bytes:
    return b"MOCK_DEMO:" + seed.encode("utf-8")


def process_mock_demo_payload(image_bytes: bytes) -> dict[str, Any]:
    """Process the explicit mock payload without invoking OpenCV models."""

    started = time.perf_counter()
    feature = _mock_feature_from_bytes(image_bytes)
    return {
        "mode": "mock",
        "faces": [{"feature": feature, "bbox": [0, 0, 0, 0], "quality": 0.92}],
        "processing_ms": _elapsed_ms(started),
        "width": 0,
        "height": 0,
        "message": "当前为模拟模式。该结果不代表真实人脸识别性能。",
    }


def _decode_image(image_bytes: bytes):
    if cv2 is None or np is None:
        return None
    try:
        buffer = np.frombuffer(image_bytes, dtype=np.uint8)
        return cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _real_feature(image, face) -> list[float] | None:
    if _recognizer is None or np is None:
        return None
    try:
        aligned = _recognizer.alignCrop(image, face)
        feature = _recognizer.feature(aligned)
        flat = np.asarray(feature, dtype=np.float32).reshape(-1)
        values = [float(value) for value in flat]
        return _normalize(values)
    except Exception:
        return None


def process_image_bytes(image_bytes: bytes, status: ModelStatus | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    status = status or get_model_status()
    if not image_bytes:
        return {"mode": status.mode, "faces": [], "processing_ms": 0.0, "width": 0, "height": 0, "message": "没有收到图像"}

    if status.available and _load_real_models(status):
        image = _decode_image(image_bytes)
        if image is None:
            return {"mode": "real", "faces": [], "processing_ms": _elapsed_ms(started), "width": 0, "height": 0, "message": "图片无法解码，结果为无法确认"}
        height, width = image.shape[:2]
        try:
            _detector.setInputSize((width, height))
            _, detections = _detector.detect(image)
        except Exception as exc:
            detections = None
            return {"mode": "real", "faces": [], "processing_ms": _elapsed_ms(started), "width": width, "height": height, "message": f"检测失败：{exc}"}
        faces = []
        for raw in detections if detections is not None else []:
            raw = raw.tolist() if hasattr(raw, "tolist") else list(raw)
            feature = _real_feature(image, raw)
            if feature is None:
                continue
            x, y, w, h = [int(max(0, item)) for item in raw[:4]]
            area_ratio = min(1.0, max(0.0, (w * h) / float(width * height)))
            quality = min(1.0, 0.45 + area_ratio * 5.0 + float(raw[14] if len(raw) > 14 else 0.0) * 0.15)
            faces.append({"feature": feature, "bbox": [x, y, w, h], "quality": round(quality, 4)})
        return {"mode": "real", "faces": faces, "processing_ms": _elapsed_ms(started), "width": width, "height": height, "message": "OpenCV 本地检测完成"}

    # Explicit mock mode.  The app must show the mode and never call the result
    # a real biometric match.
    image = _decode_image(image_bytes)
    width = int(image.shape[1]) if image is not None else 0
    height = int(image.shape[0]) if image is not None else 0
    return {
        "mode": "mock",
        "faces": [{"feature": _mock_feature_from_bytes(image_bytes), "bbox": [0, 0, width, height], "quality": 0.92}],
        "processing_ms": _elapsed_ms(started),
        "width": width,
        "height": height,
        "message": "当前为模拟模式。该结果不代表真实人脸识别性能。",
    }


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def cosine_similarity(first: list[float], second: list[float]) -> float:
    if not first or not second or len(first) != len(second):
        return 0.0
    # Both vectors are normalized. Clamp for floating-point noise.
    score = sum(left * right for left, right in zip(first, second))
    return float(max(-1.0, min(1.0, score)))


def average_features(features: list[list[float]]) -> list[float]:
    """Average several authorized samples into one normalized template."""

    if not features:
        return []
    length = len(features[0])
    values = [0.0] * length
    count = 0
    for feature in features:
        if len(feature) != length:
            continue
        for index, value in enumerate(feature):
            values[index] += float(value)
        count += 1
    if not count:
        return []
    return _normalize([value / count for value in values])


def find_best_match(feature: list[float], residents: list[dict[str, Any]], mode: str, threshold: float) -> dict[str, Any]:
    candidates = []
    for resident in residents:
        template = resident.get("template")
        if not template or resident.get("consent_status") != "active":
            continue
        score = cosine_similarity(feature, template)
        candidates.append((score, resident))
    candidates.sort(key=lambda item: item[0], reverse=True)
    best_score, best_resident = candidates[0] if candidates else (0.0, None)
    if best_resident is not None and best_score >= threshold:
        return {"status": "authorized", "resident": best_resident, "similarity": round(best_score, 4), "mode": mode}
    if best_resident is None:
        return {"status": "unknown", "resident": None, "similarity": None, "mode": mode}
    # A detected face with a score below threshold is a visitor/unknown. The
    # resident name is deliberately omitted to prevent forced matching.
    return {"status": "unknown", "resident": None, "similarity": round(best_score, 4), "mode": mode}


def classify_face(face: dict[str, Any], residents: list[dict[str, Any]], mode: str, threshold: float) -> dict[str, Any]:
    quality = float(face.get("quality") or 0)
    if quality < 0.25:
        return {"status": "unconfirmed", "resident": None, "similarity": None, "mode": mode, "reason": "图像质量不足"}
    result = find_best_match(face["feature"], residents, mode, threshold)
    result["reason"] = "达到授权阈值" if result["status"] == "authorized" else "低于授权阈值"
    return result

