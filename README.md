# Wallpaper 转换器 · MP4 / MP3

[![License: GPL v3](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![GitHub release](https://img.shields.io/github/v/release/zwx5408-wq/wallpaper-converter?label=release)](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D6.svg)](#系统要求)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)

把 **Wallpaper Engine** 的壁纸转成 **MP4**，把壁纸里的音频提取为 **MP3**。单文件 Windows 桌面程序，内置 FFmpeg 9 与 Python 运行库，拖进去点一下就能转换。

- **视频纹理 Scene / Video 壁纸**：直接无损提取原码流，速度飞快。
- **粒子 / 着色器 / 脚本 Scene**：调用本机 Wallpaper Engine 自己的渲染器实时渲染，再用 Windows Graphics Capture 录制成 MP4——樱花、烟雾、雨、星光、云层流动、水面波纹、动态时钟日期都会入镜。

[**⬇️ 下载最新版 Release**](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)　·　[纯文本使用说明](docs/使用说明.txt)　·　[更新日志](CHANGELOG.md)　·　[从源码构建](#从源码运行--重新打包)

![程序界面预览](docs/preview.png)

## 下载与安装

1. 打开 [Releases 页面](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)，下载 **`WallpaperConverter-v1.1.0-win-x64.zip`**。
2. 解压到任意文件夹（建议避开需要管理员权限的目录）。
3. 双击 **`Wallpaper转换器.exe`** 即可使用。

压缩包内包含 `Wallpaper转换器.exe`、`使用说明.txt`、`README.md`、`CHANGELOG.md`、`LICENSE`、`THIRD_PARTY_NOTICES.txt`、`LICENSES/MIT-wp2video.txt` 与 `docs/preview.png`。发布页同时提供 `WallpaperConverter-v1.1.0-source.zip` 与 `SHA256SUMS.txt`，可校验下载的压缩包：

```powershell
Get-FileHash .\WallpaperConverter-v1.1.0-win-x64.zip -Algorithm SHA256
```

> EXE 未进行商业代码签名，Windows SmartScreen 可能提示，可选择「更多信息 → 仍要运行」。程序完全离线运行，不联网、不上传任何壁纸文件。

### 系统要求

- Windows 10 / 11 **x64**（程序与内置 FFmpeg 均为 64 位）
- 可用磁盘空间约 300 MB（内置 FFmpeg 约 100 MB，运行时解压到系统临时目录；默认录制的 MP4 另计）
- **实时渲染粒子 / 着色器 Scene** 需要本机通过 Steam 安装 **Wallpaper Engine**（能自动从注册表、Steam 库或创意工坊路径找到 `wallpaper64.exe`，也可用环境变量 `WPCONV_WALLPAPER_ENGINE` 指定）。视频纹理提取、音频提取、Video 壁纸转换不需要 Wallpaper Engine。

## 快速上手

1. 把壁纸 **拖进窗口**，或点击「选择文件夹 / 选择文件」。
2. 在「待转换列表」里确认识别出的壁纸（支持一次导入多个）。
3. 选择输出目录、勾选要输出的格式（默认 MP4 + MP3，都支持单独开关）。
4. 需要在粒子 / 着色器 Scene 时，可在第三行调整实时渲染参数（默认开启）：
   - **时长**：2 ~ 120 秒，默认 **10 秒**
   - **帧率**：30 / 60 fps，默认 **60 fps**（先实测 3 秒，本机跑不满时自动取稳定标准帧率）
   - **分辨率**：1920×1080 / 2560×1440 / 3840×2160，默认 **1920×1080**
   - 取消勾选「粒子 / 着色器 Scene 实时渲染」可关闭录制，只做内嵌视频纹理 / 音频提取。
5. 点击 **开始转换**。完成后状态栏显示生成了多少个文件（含几个实时渲染），可一键打开输出文件夹。
   - 转换过程中可以点「取消」，正在运行的 ffmpeg 与 Wallpaper Engine 录制窗口会立即收尾并清理半成品。

默认输出目录是 EXE 所在目录下的 `转换输出\`。设置（输出目录、格式、渲染参数、完成后打开）会自动保存到 EXE 旁边的 `config.json`。

## 支持的导入对象

| 导入对象 | 行为 |
|---|---|
| **Scene 壁纸**（`scene.pkg` 或含 `scene.pkg` 的文件夹） | ① 含内嵌 MP4 视频纹理且**不含粒子** → 无损提取全部视频纹理 → MP4；提取 `scene.json` 声音对象引用的音频 → MP3（支持 `PKGV0009` ~ `PKGV0023` 实测格式）<br>② **含粒子图层**或**没有内嵌视频纹理** → 调用 Wallpaper Engine 实时渲染录制为 MP4；声音对象仍导出 MP3 |
| **Video 壁纸**（含 `project.json` 的文件夹，`type: "video"`） | 主视频 → MP4；若音轨有声 → 额外提取 MP3 |
| **Scene 散装工程目录**（无 pkg，散装 `scene.json` + 素材） | 同 Scene 壁纸：内嵌视频纹理提取；无视频纹理 / 含粒子 → 实时渲染录制 |
| **Web / Application / 其他文件夹壁纸** | 扫描文件夹里的视频、音频媒体并转换（跳过 `preview.gif`）；不执行网页脚本、不录屏 |
| **`project.json` / `scene.pkg` 单文件** | 自动向上识别所属壁纸；同文件夹存在 `project.json` 时，渲染型 Scene 也能实时渲染 |
| **`.tex` 单文件** | 提取其中的内嵌 MP4 → MP4 |
| **视频文件** `.mp4 .m4v .mov .mkv .webm .avi .flv .wmv .ts .m2ts .mpg .mpeg .3gp .ogv .gif` | → MP4（有声则同时提取 MP3） |
| **音频文件** `.mp3 .wav .flac .m4a .aac .ogg .opus .wma .aiff .aif .ape` | → MP3 |
| **拖入上一级目录**（例如 `431960` 整个创意工坊目录） | 自动展开其中每个含 `project.json` / `scene.pkg` 的壁纸并加入队列 |

已经实测的 Scene 类型：

| 壁纸 | 类型 | 转换结果 |
|---|---|---|
| 【初音】虚与实 | 2 个内嵌视频纹理，无粒子 | 无损提取 2 个 2560×1440 MP4 + `grief` MP3 |
| Porsche GT3 RS | 静态 4K 贴图 + 樱花瓣 / 烟雾粒子 + 着色器效果 + 动态时钟日期 | 实时渲染 MP4（含粒子、云动、实时时钟） |
| The Dock | 静态贴图 + 云层 / 水面着色器，无粒子 | 实时渲染 MP4 |
| Girl on an airplane [1440p] | 多层贴图 + 星光粒子 + 多个效果 + 音频 | 实时渲染 MP4 + BGM MP3 |
| 高木10、Spider Man 4K、救星来耶 等 | 粒子 / 着色器 / 模型 / 文字图层 | 实时渲染 MP4（含音频的另出 MP3） |

> 「★ 纹理 / 特效」如何判定：Scene 里只要有对象使用 `particle` 字段，或一个内嵌视频纹理都找不到，就交给 Wallpaper Engine 实时渲染完整画面。仍带视频纹理且无粒子的 Scene 走无损提取，所以「【初音】虚与实」的画质与速度保持原样。

## 实时渲染是怎么工作的

- 调用本机 Wallpaper Engine：`wallpaper64.exe -control openWallpaper -file <project.json> -playInWindow <唯一标题> -width W -height H -x <离屏> -y 0`。
- 录制窗口默认在屏幕外；若系统不给离屏窗口出画面，会临时切到屏幕左上角，结束后用 `-control closeWallpaper -location <标题>` 自动关闭。**不会修改你当前的桌面壁纸和 Wallpaper Engine 设置。**
- FFmpeg 的 `gfxcapture` 滤镜（Windows Graphics Capture）按窗口句柄直接抓取画面，不带鼠标、桌面图标或其它窗口。
- 调整窗口大小时使用 Wallpaper Engine 自己的渲染尺寸；对于原生比例不是 16:9 的 Scene，按你在 Wallpaper Engine 里的对齐位置裁剪，不拉伸变形。
- 先测 3 秒实时帧率：选择 60 fps 但机器只渲染出 55 fps 时按 60 fps 录制；不足 90% 则自动采用能稳定输出的标准帧率（如 30 fps），避免重复帧。
- 编码优先尝试 NVENC → AMF → Quick Sync 硬件 H.264；不可用时回退 CPU `libx264 -preset veryfast -crf 18 -pix_fmt yuv420p`。录制到临时 MKV 后无损封装为 `+faststart` MP4。
- 实时渲染的 MP4 **不带音轨**；Scene 声音对象引用的 BGM / 音效继续单独输出为 MP3。
- 触发条件是「没有内嵌视频纹理」或「存在粒子对象」。没有粒子的静态贴图 / 纯着色器 Scene 也会被实时渲染成视频（内容可能接近静态画面，但动态时钟、云层、水面等效果会照常录入）。
- 若实时渲染不可用（未安装 Wallpaper Engine、缺少 `gfxcapture`、或关闭了实时渲染开关）：自带内嵌视频纹理的 Scene 回退到无损提取；没有可提取媒体的 Scene 显示「失败 / 跳过」并在日志写明具体原因。

## 输出规则

- **壁纸类输入**（文件夹 / project.json / scene.pkg）：输出到 `<输出目录>\<壁纸标题>\`；若已经有同名非空文件夹，自动改名为 `<标题> (2)`，不覆盖旧结果。
  - 单个视频（含实时渲染的 Scene）→ `<标题>.mp4`
  - 多个视频纹理（如 Scene 里多套变体）→ `<标题>_<场景对象名>.mp4`；默认显示的变体追加 `（默认）`
  - 单个音频 → `<标题>.mp3`；多个 → `<标题>_<音频名>.mp3`
  - 视频自带的有声音轨 → 与视频同名的 `.mp3`
- **直接导入的媒体文件 / `.tex`**：直接输出到输出根目录，同名文件已存在时自动追加 ` (2)`。
- 每次转换都会在输出根目录追加写入 `转换日志.txt`；界面「运行日志」同步显示详细步骤与错误原因。

## 编码策略

| 情况 | 处理 |
|---|---|
| 源视频编码为 **H.264 / HEVC**（提取或 Video 壁纸） | 视频流 `copy` 无损封装进 MP4，只重新整理容器（`+faststart`），清晰度零损失 |
| 源视频为 VP8 / VP9 / AV1 / GIF 等 | 使用 `libx264 -preset veryfast -crf 20 -pix_fmt yuv420p` 转为通用 H.264 MP4（奇数尺寸自动修正） |
| MP4 音频（提取 / Video 壁纸） | AAC / MP3 原样复制；其他编码转 AAC 192 kbps；静音音轨直接丢弃 |
| 实时渲染 Scene | 优先硬件 H.264（NVENC / AMF / QSV，constqp 18 / 20）；回退 CPU libx264 veryfast CRF 18；yuv420p；临时 MKV → `-c:v copy -movflags +faststart` 输出 MP4 |
| MP3 输出 | 源音频本身是 MP3 → 原样复制；否则用 `libmp3lame -q:a 0`（LAME V0）转码 |
| H.264 码流复制 | 已用逐包哈希验证提取输出与源视频码流完全一致，解码零错误 |

## 命令行模式（批量 / 自动化）

同一个 EXE 支持无界面 CLI：

```powershell
# 转换单个壁纸到指定目录，并输出 JSON 报告
.\Wallpaper转换器.exe --cli "D:\steam0\steamapps\workshop\content\431960\3618639816" `
    -o "D:\输出目录" --report "D:\输出目录\report.json"

# 粒子 / 着色器 Scene：实时渲染 15 秒、1920x1080@60fps
.\Wallpaper转换器.exe --cli "D:\...\431960\3722749868" -o "D:\out" `
    --render-seconds 15 --render-fps 60 --render-res 1080p --report "D:\out\report.json"

# 实时渲染 1440p 30fps 8 秒；只要 MP4
.\Wallpaper转换器.exe --cli "D:\...\431960\2198745021" -o "D:\out" `
    --render-seconds 8 --render-fps 30 --render-res 1440p --no-mp3

# 关闭实时渲染，仅提取内嵌视频纹理与音频
.\Wallpaper转换器.exe --cli "D:\...\431960\3618639816" -o "D:\out" --no-render

# 只提取 MP3 / 只输出 MP4
.\Wallpaper转换器.exe --cli "D:\...\431960\3618639816" -o "D:\out" --no-mp4
.\Wallpaper转换器.exe --cli "D:\...\431960\3509268338" -o "D:\out" --no-mp3

# 安静模式（仅最后一行摘要）
.\Wallpaper转换器.exe --cli "D:\...\431960\3722749868" -o "D:\out" -q
```

CLI 选项：`--cli`、`-o/--out`、`--no-mp4`、`--no-mp3`、`--render-seconds N`（2~120）、`--render-fps 30|60`、`--render-res 1080p|1440p|4k`、`--no-render`、`-q`、`--report FILE`。

- `--cli` 模式不会弹出转换器窗口，但实时渲染时 Wallpaper Engine 仍会打开临时录制窗口（默认离屏）。
- 窗口化的 EXE 默认没有控制台，请用 `--report` 读取结构化结果。
- `report.json` 字段：`ok`、`summary`（`success / failed / skipped / cancelled / mp4 / mp3 / rendered`）、`render_options`、`results[]`（每项的 `status / title / output_dir / outputs[{kind,path,size,note,lossless_video,rendered}] / message / notes`）、`logs`。
- 退出码：`0` 表示没有失败且未被取消；`1` 表示至少一项失败或中途取消；`2` 表示没有输入。
- 也支持把路径直接作为 GUI 的启动参数：`Wallpaper转换器.exe "D:\...\431960\3722749868"` 会预加载到列表。

## 常见问题 FAQ

**Q：粒子 / 着色器 Scene 以前被跳过，现在怎么处理？**
v1.1.0 起会调用本机 Wallpaper Engine 实时渲染并录制成 MP4，默认 1920×1080 @ 60 fps、10 秒，可在界面第三行或 CLI 参数调整。如果没有安装 Wallpaper Engine，这类 Scene 会在日志说明原因。

**Q：为什么导出的视频里出现了时钟、日期、飘落的花瓣？**
因为这是 Wallpaper Engine 实时渲染的完整画面，文字图层、粒子、着色器效果都按运行时状态录入；时钟 / 日期会显示录制当时的系统时间。

**Q：实时渲染的 MP4 为什么没有声音？**
实时录制只捕获画面；场景里的声音对象仍单独导出为 `<标题>.mp3`。用播放器同时播放同名 MP4 与 MP3 即可还原原壁纸的视听效果。

**Q：录制时屏幕左上角闪了一下 Wallpaper Engine 窗口？**
默认窗口是离屏的；部分系统 / 显卡驱动不给离屏窗口输出画面，程序会自动临时挪到屏幕左上角录制，结束后自动关闭。日志会记录「离屏窗口没有输出画面，临时切到屏幕左上角录制」。

**Q：选了 60 fps，为什么输出成 30 fps？**
程序先测量 3 秒实时帧率；跑不满目标帧率时自动采用能稳定输出的标准帧率，避免生成重复帧。日志会写明实测帧率。

**Q：合并视频 / 多显示器 / 不同显卡会怎样？**
录制按窗口句柄抓取，不使用全屏截图；程序会自动选择可用的硬件编码器，硬件编码不可用时回退 CPU 编码，耗时会更长，但结果一致。

**Q：为什么「【初音】虚与实」没有走实时渲染？**
它由两个内嵌视频纹理构成、且没有粒子图层，走无损提取能保留原始 2560×1440 H.264 码流且速度更快，所以保持原有行为。

**Q：SmartScreen 提示未知发布者 / 杀毒软件有提示？**
EXE 未做商业代码签名；PyInstaller 单文件程序首次运行时会解压内置文件到临时目录，个别启发式引擎可能误报。请从本仓库 Releases 下载，并用 `SHA256SUMS.txt` 校验。

**Q：支持 macOS / Linux 或 32 位 Windows 吗？**
当前发布版只面向 Windows 10/11 x64；实时渲染依赖 Windows Graphics Capture 与 Wallpaper Engine Windows 版。

## 从源码运行 / 重新打包

环境：Windows 10/11 x64、Python 3.10+（含 tkinter）、Git；实时渲染还需要本机安装 Wallpaper Engine。

```powershell
git clone https://github.com/zwx5408-wq/wallpaper-converter.git
cd wallpaper-converter

pip install -r requirements.txt

# 1) 获取 FFmpeg 9（带 gfxcapture）：从 imageio-ffmpeg 0.8.2 wheel 提取 ffmpeg.exe 到 assets\
powershell -ExecutionPolicy Bypass -File .\tools\fetch_ffmpeg.ps1
#    也可以自行准备任意 FFmpeg 8.0+（Windows x64、带 gfxcapture 与 libx264/libmp3lame），
#    放到 assets\ffmpeg.exe；脚本另保留 gyan.dev 直链作为回退。

# 2) 从源码直接运行 GUI
$env:PYTHONPATH = ".\src"
python .\src\launcher.py

# 3) 一键打包成单文件 EXE，成品复制到项目根目录「Wallpaper转换器.exe」
$env:WPCONV_PYTHON = "C:\Path\To\python.exe"
powershell -ExecutionPolicy Bypass -File .\tools\build.ps1
```

- `tools\build.ps1` 在 `assets\ffmpeg.exe` 不存在时会自动调用 `tools\fetch_ffmpeg.ps1 -PythonExe $Python`。
- 运行源码时也可用环境变量 `WPCONV_FFMPEG` 指定 `ffmpeg.exe`，`WPCONV_WALLPAPER_ENGINE` 指定 `wallpaper64.exe`。
- `assets\ffmpeg.exe` 约 100 MB，未纳入 Git（见 `.gitignore`）；打包时压缩进 EXE。首次启动会把内置 FFmpeg 解压到系统临时目录。
- `tkinterdnd2` 提供 Windows 原生拖放（tkdnd），其自带的 PyInstaller hook 会自动打包所需的 `win-x64` 运行库。
- `tools\make_icon.py` 用 Pillow + NumPy 生成 `assets\app.png` / `app.ico`；仓库已带成品图标，重新生成属于可选项。

### 项目结构

```
wallpaper-converter/
├─ README.md
├─ LICENSE                         GNU GPL v3.0 全文
├─ CHANGELOG.md
├─ THIRD_PARTY_NOTICES.txt         FFmpeg / wp2video / Tcl/Tk / tkinterdnd2 等声明
├─ requirements.txt                仅构建与图标生成所需依赖
├─ LICENSES/
│   └─ MIT-wp2video.txt            实时录制模块所改编的 wp2video MIT 许可全文
├─ docs/
│   ├─ preview.png                 成品 EXE 界面截图
│   ├─ 使用说明.txt                 随发布压缩包分发的纯文本说明
│   └─ RELEASE_NOTES_v1.1.0.md     v1.1.0 发布说明
├─ assets/
│   ├─ app.ico                     多尺寸应用图标（已入库）
│   ├─ app.png                     界面 Logo，1024×1024（已入库）
│   └─ ffmpeg.exe                  ↓ 构建前由 tools/fetch_ffmpeg.ps1 下载（未入库）
├─ src/
│   ├─ launcher.py                 入口：默认 GUI，`--cli` 走命令行
│   └─ wpconv/
│       ├─ __init__.py             版本号（1.1.0）
│       ├─ paths.py                源码 / onefile 资源路径、默认输出目录
│       ├─ pkg.py                  PKGV 包读取、TEXB→MP4 提取、场景 / 壁纸 / 媒体识别
│       ├─ engine.py               ffmpeg 探测、静音检测、MP4/MP3 任务、实时渲染调度、日志
│       ├─ we_render.py            Wallpaper Engine 窗口自动化 + gfxcapture 实时渲染录制
│       ├─ cli.py                  命令行参数与 JSON 报告
│       └─ gui.py                  暗色 Tkinter 界面（拖拽、队列、渲染参数、进度、取消）
└─ tools/
    ├─ build.ps1                   一键 PyInstaller 单文件构建脚本
    ├─ fetch_ffmpeg.ps1            获取 FFmpeg 9（PyPI wheel → gyan.dev 回退）
    ├─ version_info.txt            Windows 文件版本信息（1.1.0.0）
    └─ make_icon.py                用 Pillow 生成 app.png / app.ico
```

> 运行 `tools\build.ps1` 时会创建 `build\` 作为 PyInstaller 中间目录；`build\`、根目录的 EXE、`release\`、`config.json`、`转换输出\` 都已写入 `.gitignore`。

## 测试与验证

以下均在 Windows 10/11 x64 本机实测通过（FFmpeg 9.0.2，Wallpaper Engine 2.9.74）：

- **粒子 Scene** `Porsche GT3 RS`（4K 贴图 + 7 个樱花瓣 / 烟雾粒子图层 + 着色器）：`--render-seconds 5 --render-fps 60` → 1920×1080 H.264 High / yuv420p / 60 fps / 5.00 s，零错误解码；抽帧可见飘落花瓣、动态时钟与日期。
- **着色器 Scene** `The Dock`（无粒子）：实时渲染 1920×1080@30、3 秒 → 6.03 MB MP4，通过。
- **粒子 + 音频 Scene** `Girl on an airplane [1440p]`：实时渲染 MP4 + 5.08 MB MP3，通过。
- **无损提取回归** `【初音】虚与实`：仍为 2 个 2560×1440 MP4 + 1 个 MP3；视频 359 帧全解码通过，码流与源纹理内嵌 MP4 逐包 MD5 一致。
- **取消**：30 秒实时渲染进行到 6 秒时取消 → 6.48 秒返回、状态 cancelled、WE 录制窗口全部关闭、`wpconv_render_*.mkv` 临时文件与半成品清理完毕；空目录清理。
- **跳过逻辑**：`--no-render` / `--no-mp4` 对无音频的粒子 Scene 正确给出「跳过」与原因。
- **其他路径**：真实 Video 壁纸 H.264 + AAC（MP4 无损复制 + MP3）；Scene 纯音频 `Girl on an airplane` 此前也验证过只导出 MP3（1.1.0 改为同时实时渲染画面）；WebM→H.264/AAC、WAV→MP3。
- **成品 EXE**：CLI 与 GUI 自动转换流程均已回归（详见 Release Notes 与提交历史）。

## 开源协议与致谢

- 本项目以 **[GNU General Public License v3.0](LICENSE)** 开源，Copyright © 2026 Xs。
- 实时录制模块 `src/wpconv/we_render.py` 改编自 **[easilo/wp2video](https://github.com/easilo/wp2video)**，Copyright (c) 2026 Henry Zou，MIT License；许可全文见 [LICENSES/MIT-wp2video.txt](LICENSES/MIT-wp2video.txt)。它提供了 Wallpaper Engine 窗口自动化、`gfxcapture` 录制、实时帧率测量与硬件编码器选择的关键方法。
- 内置 FFmpeg 9.0.2-essentials 来自 [gyan.dev essentials 构建](https://www.gyan.dev/ffmpeg/builds/)（通过 [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) 0.8.2 wheel 获取，GPLv3），上游为 [FFmpeg](https://ffmpeg.org/)。
- Python / Tcl/Tk / [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) / PyInstaller 等组件许可见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。
- 欢迎通过 [Issues](https://github.com/zwx5408-wq/wallpaper-converter/issues) 反馈问题、提交 PR 或点个 ⭐ Star。
- Wallpaper Engine 及相关名称、素材归其各自权利人所有；本项目是独立的第三方转换工具，与 Wallpaper Engine 官方无关联。程序只在本机处理用户自己导入的壁纸，不会上传或分发创意工坊素材。
