"""Download the OpenCV Zoo YuNet and SFace models into models/."""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / "models"
MODEL_URLS = {
    "face_detection_yunet_2023mar.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def download_one(filename: str, url: str, force: bool = False) -> Path:
    destination = MODELS_DIR / filename
    if destination.exists() and destination.stat().st_size > 100_000 and not force:
        print(f"已存在，跳过：{destination}")
        return destination
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    print(f"下载 {filename} ...")
    request = urllib.request.Request(url, headers={"User-Agent": "community-face-course-demo/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        if temporary.stat().st_size < 100_000:
            raise RuntimeError("下载文件过小，可能是错误页面而不是 ONNX 模型")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    print(f"完成：{destination}（{destination.stat().st_size / 1024 / 1024:.1f} MB）")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="下载 OpenCV YuNet 与 SFace 模型")
    parser.add_argument("--force", action="store_true", help="覆盖已有模型")
    args = parser.parse_args()
    try:
        for filename, url in MODEL_URLS.items():
            download_one(filename, url, force=args.force)
    except Exception as exc:
        print(f"模型下载失败：{exc}", file=sys.stderr)
        print("系统仍可启动，页面会明确显示当前为模拟模式。", file=sys.stderr)
        return 1
    print("模型准备完成。重新启动 Streamlit 后会自动使用真实本地模式。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
