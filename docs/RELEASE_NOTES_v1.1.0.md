# Wallpaper 转换器 v1.1.0 — 粒子 / 着色器 Scene 也能转 MP4 了

这次更新解决了 Scene 壁纸「只显示跳过」的问题：**由粒子、着色器、脚本实时渲染的壁纸，现在也会被录制为可播放的 MP4。**

Porsche GT3 RS 的樱花 / 烟雾粒子、Girl on an airplane 的星光、The Dock 的云层与水面效果、动态时钟与日期，都通过 Wallpaper Engine 自己的渲染器实时渲染后录进视频。

## 下载

| 文件 | 说明 |
|---|---|
| `WallpaperConverter-v1.1.0-win-x64.zip` | **推荐**：Windows 10/11 x64 便携版，解压后双击 `Wallpaper转换器.exe` 即用（内置 FFmpeg 9，免安装 Python / FFmpeg） |
| `WallpaperConverter-v1.1.0-source.zip` | 完整源码快照（与仓库 `v1.1.0` 标签一致） |
| `SHA256SUMS.txt` | 以上压缩包的 SHA-256 校验值 |

升级自 v1.0.0 的用户直接换用新 EXE 即可；旧的 `config.json` 会自动兼容并补齐新渲染选项。

## 新功能：Scene 实时渲染录制

- **什么时候走实时渲染？**
  - Scene 没有内嵌视频纹理（纯贴图 / 着色器 / 粒子 / 模型驱动）
  - 或 Scene 含粒子图层（即使同时带有视频纹理，也按完整画面录制，保留粒子与效果图层）
  - 仍含内嵌视频纹理且没有粒子的 Scene（如「【初音】虚与实」）继续走原来的**无损视频纹理提取**，速度更快、画质零损失。
- **怎么渲染？**
  - 调用本机 Wallpaper Engine（`wallpaper64.exe -control openWallpaper -playInWindow`）打开一个独立录制窗口，不修改当前桌面壁纸与设置。
  - 窗口默认放在屏幕外；离屏渲染受限时临时切到屏幕左上角，录完自动关闭。
  - 使用 FFmpeg 的 Windows Graphics Capture（`gfxcapture`）按窗口句柄录制，不录鼠标指针、不带桌面图标。
  - 先测 3 秒实时帧率；若选 60 fps 但机器达不到，自动采用能稳定输出的标准帧率（如 30 fps），避免重复帧。
  - 优先 NVENC / AMF / Quick Sync 硬件编码；不可用时回退 CPU libx264（veryfast / CRF 18 / yuv420p）。
  - 原生比例与输出比例不同的 Scene 按用户的对齐设置裁剪，不变形。
- **界面新增一行「粒子 / 着色器 Scene 实时渲染」**：
  - 开关（默认开启）
  - 时长 2~120 秒（默认 10 秒）
  - 帧率 30 fps / 60 fps（默认 60）
  - 分辨率 1920×1080 / 2560×1440 / 3840×2160（默认 1080p）
- **CLI 新参数**：`--render-seconds 10`、`--render-fps 60`、`--render-res 1080p|1440p|4k`、`--no-render`。
- **需要的环境**：实时渲染要求本机装有 Wallpaper Engine（Steam 版）。`Wallpaper转换器.exe` 已内置带 `gfxcapture` 的 **FFmpeg 9.0.2**；硬件编码不可用时 CPU 编码依然可用，只是耗时更长。
- **音频**：与以前一致，实时渲染的 MP4 为纯画面；Scene 声音对象引用的音乐 / 音效仍单独导出为 MP3（如 `Girl on an airplane [1440p].mp4` + `.mp3`）。

## 实测片段

- `Porsche GT3 RS`：7 个粒子图层；1920×1080 @ 60 fps、5 秒 → H.264 High、yuv420p、60 fps、5.00 s，零错误解码；画面含实时飘落的樱花瓣、动态时钟与日期。
- `The Dock`：无粒子、着色器驱动；成功实时渲染。
- `Girl on an airplane [1440p]`：实时渲染 MP4 + 5.08 MB MP3 同时产出。
- `【初音】虚与实`：仍为无损提取 2 个 1440p MP4 + 1 个 MP3，逐包哈希一致，零回归。
- 录制中途取消：约 0.5 秒收尾，Wallpaper Engine 录制窗口关闭，临时文件清理。

## 已知边界

- 实时渲染的画面依赖本机 Wallpaper Engine 的实时帧率；默认的 10 秒录制为随机粒子的一段录像，首尾不一定能无缝循环（可自行剪辑或用播放器循环）。
- 纯 Web 交互壁纸仍只扫描并转换文件夹内媒体，不执行页面 JS 录制。
- 实时渲染的 MP4 不含音轨，BGM 为单独 MP3。
- EXE 未做商业代码签名，SmartScreen 可能提示。

## 许可与致谢

- 项目：GNU General Public License v3.0。
- FFmpeg 9.0.2-essentials（gyan.dev 构建，来自 imageio-ffmpeg 0.8.2 wheel）：GPLv3。
- 实时录制模块 `src/wpconv/we_render.py` 改编自 [easilo/wp2video](https://github.com/easilo/wp2video)（MIT，Copyright (c) 2026 Henry Zou），许可证全文见 `LICENSES/MIT-wp2video.txt`。

详细说明见仓库 [README](https://github.com/zwx5408-wq/wallpaper-converter#readme) 与压缩包内 `使用说明.txt`。
