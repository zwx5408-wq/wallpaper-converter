# Wallpaper 转换器 v1.0.0

首个公开版本：把 Wallpaper Engine 壁纸直接转成 **MP4**，把壁纸里的音频提取为 **MP3**。单文件 Windows 桌面程序，内置 FFmpeg，拖进去点一下就能转换。

## 下载

| 文件 | 说明 |
|---|---|
| `WallpaperConverter-v1.0.0-win-x64.zip` | **推荐**：Windows 10/11 x64 便携版，解压后双击 `Wallpaper转换器.exe` 即用（约 37 MB，免安装 Python / FFmpeg） |
| `WallpaperConverter-v1.0.0-source.zip` | 完整源码快照（与仓库 `v1.0.0` 标签一致） |
| `SHA256SUMS.txt` | 以上压缩包的 SHA-256 校验值 |

校验方法（PowerShell）：

```powershell
Get-FileHash .\WallpaperConverter-v1.0.0-win-x64.zip -Algorithm SHA256
```

## 亮点

- **Scene 壁纸直接拆出内嵌视频**：解析 `scene.pkg`（实测 `PKGV0009` ~ `PKGV0023`）→ `.tex` 纹理容器 → 内嵌 MP4；「【初音】虚与实」一次得到「虚（默认）」与「实」两套 2560×1440 / 30 fps 动画，逐包哈希与源码流一致。
- **声音对象自动导出 MP3**：读取 `scene.json` 声音引用；自动识别并丢弃视频纹理里的纯静音 AAC；MP3 源直接复制，其余转 LAME V0。
- **Video 壁纸**：H.264 / HEVC 无损复制，VP8 / VP9 / AV1 / GIF 自动转 H.264；有声轨道同步提取 MP3。
- **拖拽批量转换**：支持文件夹、`project.json`、`scene.pkg`、`.tex`、常见视频与音频，甚至整个 Steam 创意工坊目录自动展开。
- **现代暗色界面**：队列状态、实时日志、进度条、取消、完成后自动打开输出目录；设置自动保存。
- **命令行模式**：`--cli` 批量转换，输出 `--report report.json`，方便自动化。

## 系统要求

- Windows 10 / 11 x64
- 免安装、离线运行；EXE 未做商业代码签名，SmartScreen 可能提示，可选择「更多信息 → 仍要运行」

## 已知边界

- 本程序是媒体提取 / 转换工具，不是 Wallpaper Engine 渲染器。
- 纯着色器 / 粒子动画 Scene 与纯网页交互壁纸若没有内嵌视频或音频媒体，会显示「跳过」并在日志说明原因。
- 实时时钟、天气、鼠标视差、粒子脚本属于运行时图层，不会烘焙进提取出的视频。

详细使用说明见仓库 [README](https://github.com/zwx5408-wq/wallpaper-converter#readme) 与压缩包内 `使用说明.txt`。

## 许可

GNU General Public License v3.0。内置 FFmpeg 来自 gyan.dev essentials 构建（GPLv3），详见 `THIRD_PARTY_NOTICES.txt`。
