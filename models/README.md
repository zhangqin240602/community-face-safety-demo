# 本地模型目录

系统优先使用 OpenCV Zoo 的两个本地 ONNX 模型。

- `face_detection_yunet_2023mar.onnx` 用于人脸检测
- `face_recognition_sface_2021dec.onnx` 用于特征提取和相似度比对

在项目根目录运行：

```powershell
python download_models.py
```

模型只会下载到当前项目的 `models/` 目录，识别过程不会调用云端人脸 API。网络不可用、模型文件缺失或 OpenCV 不支持 `FaceDetectorYN` / `FaceRecognizerSF` 时，系统会自动进入页面明确标注的模拟模式。模拟结果只用于演示数据流，不能代表真实识别性能。

模型来源为 OpenCV Zoo，使用前请遵守对应的开源许可和模型使用条款。
