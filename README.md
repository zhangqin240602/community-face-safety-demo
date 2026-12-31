# 社区安防人脸识别系统的善意创新方案

这是《创新创业与工程导论》题目 5 的 Streamlit 课程作业原型。系统服务于老旧开放式社区的公共通道和楼栋入口，重点体现隐私保护、知情同意、数据最小化、公平性测试和人工复核。

## Windows 安装

建议使用 Python 3.11。PowerShell 中执行：

```powershell
cd D:\人脸识别
py -3.11 -m venv .venv311
.\.venv311\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果 PowerShell 禁止激活脚本，可以直接调用虚拟环境解释器：

```powershell
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
```

## 启动

```powershell
streamlit run app.py
```

浏览器打开 Streamlit 输出的本地地址，通常是 `http://localhost:8501`。

## 当前云端访问地址

本项目已经部署到 Streamlit Community Cloud，稳定访问地址是：

`https://community-face-safety-demo.streamlit.app/`

云端实例会在服务器本地运行 OpenCV 检测和特征比对，不调用云端人脸识别 API。免费实例休眠后第一次打开可能需要等待几十秒唤醒。

## 让其他设备通过公网访问

### 课程演示的临时公网链接

项目目录现在包含 `public_tunnel.bat`。它会启动 Streamlit，并通过 Cloudflare Quick Tunnel 生成一个 `https://*.trycloudflare.com` 地址。拿到地址后，任何能联网的手机或电脑都可以打开，不要求处于同一 Wi-Fi：

1. 从 Cloudflare 下载 Windows amd64 版 `cloudflared.exe`，放入项目根目录。
2. 双击 `public_tunnel.bat`。
3. 复制窗口里 `https://` 开头的地址，发给同学访问。

这是无账号临时隧道，关闭窗口后链接失效，重新启动会生成新地址。它适合课程演示，不要放入真实居民姓名、联系方式或真实人脸照片。公网访问使用 HTTPS，手机浏览器通常可以正常请求摄像头权限。

手机打不开时，请确认使用的是当前窗口刚生成的新地址，不要继续使用上一次的地址。运行 `public_tunnel.bat` 的黑色窗口必须保持打开，窗口关闭后公网访问就会停止。手机直接用微信内置浏览器、Chrome 或 Safari 打开 `https://` 地址即可，不需要安装 Cloudflare。仍然打不开时可以切换手机流量测试，并等待 5 到 10 秒后刷新。

也可以在 PowerShell 中手动运行：

```powershell
.\cloudflared.exe tunnel --url http://127.0.0.1:8501 --no-autoupdate
```

### 长期公开部署

仓库已经提供 `Dockerfile`、`render.yaml`、`packages.txt` 和 `.streamlit/config.toml`。可以把项目推送到自己的 GitHub 仓库，然后在 Streamlit Community Cloud 选择 `app.py`，或在 Render 选择 Docker 部署。长期部署前请替换演示账号、配置持久化数据库，并继续只使用演示数据。当前 SQLite 文件和本地模型设计用于课程原型，免费云服务重启后可能清空运行时数据。

首次登录可以使用课程演示账号：

| 账号 | 密码 | 权限 |
| --- | --- | --- |
| `admin` | `admin123` | 登记、删除、撤回、修改阈值、识别、复核、审计和公平性测试 |
| `security` | `security123` | 识别和告警人工复核 |
| `auditor` | `auditor123` | 只查看审计日志 |

## 模型下载

优先使用 OpenCV Zoo 的 YuNet 和 SFace 本地 ONNX 模型：

```powershell
python download_models.py
streamlit run app.py
```

模型文件放在 `models/` 目录。系统不会调用云端人脸识别 API。

模型不可下载、模型文件缺失或 OpenCV 不支持 `FaceDetectorYN` / `FaceRecognizerSF` 时，页面会明确显示 **当前为模拟模式**。模拟模式使用确定性的 mock 特征，只用于演示登记、匹配、告警和审计流程，不能代表真实识别性能。

## 课程演示流程

1. 使用管理员账号登录。
2. 在“居民登记”页上传一张或多张经同意的照片，必须勾选知情同意。
3. 也可以点击“生成 mock 演示居民”，不使用真实姓名或照片。
4. 在“人脸识别”页上传图片、调用浏览器摄像头，或生成明确标注的 mock 样本。
5. 查看三种结果。已授权居民、访客/未知、无法确认。
6. 在“告警/人工复核”页确认、驳回或标记误报。
7. 在“数据管理”页撤回授权、删除居民数据、清理 7 天前数据和导出审计日志。
8. 由管理员在“公平性测试”页只使用测试数据自带且已授权的分组标签，不从图像推断年龄、性别或种族。
9. 在“匿名替代方案”页查看匿名人流统计的模拟对比。

公平性测试的课程演示门槛是每个分组至少 30 个授权样本，并比较各组准确率、FAR 和 FRR。组间最大差异不超过 5 个百分点时才显示“满足课程演示门槛”。这只是原型评估规则，不等于真实部署的精度保证。真实评估还需要独立的代表性测试集、按人员划分的训练和测试数据、置信区间以及人工复核。

## 测试

安装依赖后运行：

```powershell
pytest -q
```

测试覆盖数据库初始化、居民撤回和删除、角色权限、mock 特征匹配、阈值拒绝强行匹配、数据清理和应用文件结构。

## 常见报错

### `streamlit` 不是内部或外部命令

确认虚拟环境已经激活，或使用 `python -m streamlit run app.py`。

### 页面显示当前为模拟模式

运行 `python download_models.py`。如果网络受限，系统仍能启动并保留明确的模拟模式标识。模拟结果不能用于真实社区决策。

### 摄像头无法打开

浏览器需要摄像头权限。可以改用上传图片，摄像头只会在当前本地 Streamlit 页面中使用。

### OpenCV 找不到 `FaceDetectorYN` 或 `FaceRecognizerSF`

确认安装的是 `opencv-contrib-python`，并卸载可能冲突的 `opencv-python` 后重新安装依赖。

## 安全边界

- 只模拟公共通道和楼栋入口，禁止室内和私人空间监控。
- 未勾选知情同意时不能登记特征。
- 原始识别图片默认不保存，只有演示者明确勾选后才保存到本机。
- 未知人员不能被强行识别成某位居民。
- 识别结果不自动处罚、报警或生成黑名单。
- 不自动推断年龄、性别、种族、情绪或其他敏感属性。
- 真实部署前需要授权数据、独立性能测试、公平性评估、数据保护影响评估和社区协商。
