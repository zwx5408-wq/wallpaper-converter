# 更新日志 · Changelog

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.1.0] - 2026-12-27

### 新增：粒子 / 着色器 Scene 实时渲染成 MP4

- 没有内嵌视频纹理的 Scene 壁纸不再跳过：自动调用本机 Wallpaper Engine 自身的渲染器，在独立窗口实时渲染并用 Windows Graphics Capture 录制成 MP4。
- 含粒子图层的 Scene（樱花、烟雾、雨、星光、光束等）同样走实时渲染，粒子、着色器效果（水面波纹、云层流动、模糊等）、动态时钟 / 日期 / SceneScript 图层全部入镜。
- 录制窗口默认离屏；离屏渲染受限时自动切到屏幕左上角，完成后自动关闭，不修改当前桌面壁纸与 Wallpaper Engine 设置。
- 新增录制参数：时长 2~120 秒（默认 10）、帧率 30/60 fps（默认 60，实测帧率不足时自动取稳定标准帧率）、分辨率 1080p/1440p/4K（默认 1080p）。
- 编码器自动选择 NVENC / AMF / Quick Sync，本机硬件编码不可用时回退 CPU libx264（veryfast / CRF 18 / yuv420p）；最终无损重新封装为 faststart MP4。
- 实时渲染场景的声音对象仍单独导出为 MP3；含内嵌视频纹理且不含粒子的 Scene 继续走无损提取（例如「【初音】虚与实」）。
- GUI 新增「粒子 / 着色器 Scene 实时渲染」开关与时长 / 帧率 / 分辨率控件，设置写入 `config.json`；完成状态显示实时渲染数量。
- CLI 新增 `--render-seconds`、`--render-fps`、`--render-res`、`--no-render`；`report.json` 增加 `render_options`、`summary.rendered` 与每个输出的 `rendered` 标记。
- 内置 FFmpeg 升级到 **9.0.2 essentials**（来自 imageio-ffmpeg 0.8.2 wheel，带 `gfxcapture` 滤镜与硬件编码器）；`tools/fetch_ffmpeg.ps1` 优先从 PyPI wheel 获取，保留 gyan.dev 作为回退。
- 实时录制模块 `src/wpconv/we_render.py` 改编自 [wp2video](https://github.com/easilo/wp2video)（MIT），许可证见 `LICENSES/MIT-wp2video.txt`。

### 验证

- `Porsche GT3 RS`（7 个樱花瓣 / 烟雾粒子图层）：实测 1920×1080@60、5 秒 → H.264 High / yuv420p / 60 fps / 5.00 s，零错误解码，画面含樱花瓣、动态时钟日期。
- `The Dock`（无粒子、着色器驱动）：成功实时渲染；`Girl on an airplane [1440p]`（3 个粒子图层 + 音频）：渲染 MP4 同时提取 5.08 MB MP3；`【初音】虚与实` 仍走无损提取 2 MP4 + 1 MP3，零回归。
- 实时渲染中途取消：约 0.5 秒收尾，WE 录制窗口关闭、临时 MKV 与半成品清理完毕。
- 关闭实时渲染 / 仅输出 MP3 时，粒子 Scene 正确给出「跳过」及原因。

[1.1.0]: https://github.com/zwx5408-wq/wallpaper-converter/releases/tag/v1.1.0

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
