# 更新日志 · Changelog

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.0.0] - 2026-12-27

首个公开版本。

### 新增

- 单文件 Windows 桌面程序 `Wallpaper转换器.exe`（x64，约 37 MB），内置 FFmpeg，双击即用。
- 暗色 Tkinter 界面：原生拖拽导入、文件夹/文件选择、批量队列、进度条、取消、实时日志、完成后打开输出目录。
- **Scene 壁纸**：读取 `scene.pkg`（实测 `PKGV0009` ~ `PKGV0023`），提取 `.tex` 纹理容器内嵌的 MP4 视频纹理；按 `scene.json` / 模型 / 材质链路把纹理映射回对象名（如「虚」「实」），默认显示的变体自动标记「（默认）」。
- **音频提取**：提取 `scene.json` 声音对象引用的音频；自动识别并丢弃视频纹理自带的纯静音 AAC 音轨。
- **Video 壁纸**：H.264 / HEVC 视频流无损复制；VP8 / VP9 / AV1 / GIF 等自动转码 H.264；有声轨道同步提取 MP3。
- **Web / Application 文件夹壁纸**：扫描其中的视频、音频媒体；无媒体时优雅跳过并在日志说明。
- 直接导入常见视频、音频、`.tex`、`project.json`、`scene.pkg` 或整个 Steam 创意工坊目录（自动展开）。
- MP4：H.264 / HEVC 码流复制；AAC / MP3 音轨复制；其他编码按需转码（libx264 veryfast CRF 20 / AAC 192k），`+faststart`。
- MP3：源为 MP3 时原样复制，其余使用 LAME V0（`libmp3lame -q:a 0`）。
- 完整 CLI：`--cli`、`-o`、`--no-mp4`、`--no-mp3`、`-q`、`--report report.json`。
- 输出目录、勾选格式、完成后打开文件夹等设置自动保存；每次运行写入 `转换日志.txt`。
- 一键 PyInstaller 构建脚本、FFmpeg 自动下载脚本、应用图标生成脚本、第三方组件声明。

### 验证

- 「【初音】虚与实」Scene → 2 个 2560×1440 H.264 MP4（码流与内嵌源逐包 MD5 一致）+ 1 个 2560 kbps MP3，全部零错误解码。
- 真实 Video 壁纸、纯音频 Scene、纯网页壁纸跳过、VP8+Vorbis WebM → H.264+AAC、WAV → MP3、4K VP9 转码中途取消、成品 EXE 的 GUI 与 CLI 流程均已实测。

[1.0.0]: https://github.com/zwx5408-wq/wallpaper-converter/releases/tag/v1.0.0
