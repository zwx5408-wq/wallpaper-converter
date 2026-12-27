# Wallpaper 转换器 · MP4 / MP3

[![License: GPL v3](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![GitHub release](https://img.shields.io/github/v/release/zwx5408-wq/wallpaper-converter?label=release)](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D6.svg)](#系统要求)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)

把 **Wallpaper Engine** 的壁纸直接转换成 **MP4**，并把壁纸里的音频提取为 **MP3**。单文件 Windows 桌面程序，内置 FFmpeg，拖进去点一下就能转换。

[**⬇️ 下载最新版 Release**](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)　·　[纯文本使用说明](docs/使用说明.txt)　·　[更新日志](CHANGELOG.md)　·　[从源码构建](#从源码运行--重新打包)

![程序界面预览](docs/preview.png)

## 下载与安装

1. 打开 [Releases 页面](https://github.com/zwx5408-wq/wallpaper-converter/releases/latest)，下载 **`WallpaperConverter-v1.0.0-win-x64.zip`**。
2. 解压到任意文件夹（建议不要放在需要管理员权限的目录）。
3. 双击 **`Wallpaper转换器.exe`**（约 37 MB，单文件）即可使用。

压缩包内包含：

- `Wallpaper转换器.exe` — 主程序，内置 Python 运行库与 FFmpeg
- `使用说明.txt` — 图文以外的纯文本快速上手说明
- `README.md`、`LICENSE`、`THIRD_PARTY_NOTICES.txt`

发布页同时提供 `WallpaperConverter-v1.0.0-source.zip` 与 `SHA256SUMS.txt`，可用 PowerShell 校验下载的文件：

```powershell
Get-FileHash .\WallpaperConverter-v1.0.0-win-x64.zip -Algorithm SHA256
```

> 免安装、离线运行，无需另外安装 Python、FFmpeg 或任何运行库。EXE 未进行商业代码签名，Windows SmartScreen 可能提示，可选择「更多信息 → 仍要运行」。

### 系统要求

- Windows 10 / 11 **x64**（程序与内置 FFmpeg 均为 64 位）
- 可用磁盘空间约 150 MB（EXE 运行时会把内置 FFmpeg 解压到系统临时目录）

## 快速上手

1. 把壁纸 **拖进窗口**，或点击「选择文件夹 / 选择文件」。
2. 在「待转换列表」里确认识别出的壁纸（支持一次导入多个）。
3. 选择输出目录、勾选要输出的格式（默认 MP4 + MP3，都支持单独开关）。
4. 点击 **开始转换**。完成后状态栏显示生成了多少个文件，可一键打开输出文件夹。
   - 选项「完成后打开输出文件夹」默认开启，可在界面里取消。
   - 转换过程中可以点「取消」，正在运行的 ffmpeg 会立即结束并清理半成品。

默认输出目录是 EXE 所在目录下的 `转换输出\`。设置（输出目录、勾选项）会自动保存到 EXE 旁边的 `config.json`。

## 支持的导入对象

| 导入对象 | 行为 |
|---|---|
| **Video 壁纸**（含 `project.json` 的文件夹，`type: "video"`） | 主视频 → MP4；若音轨有声 → 额外提取 MP3 |
| **Scene 壁纸**（`scene.pkg` 或含 `scene.pkg` 的文件夹） | 提取内嵌在 `.tex` 纹理（`TEXB0004` 等）里的所有 MP4 视频纹理 → MP4；提取 `scene.json` 声音对象引用的音频 → MP3。支持 `PKGV0009` ~ `PKGV0023` 实测格式 |
| **Scene 散装工程目录**（无 pkg，散装 `scene.json` + 素材） | 扫描工程内嵌 MP4 的 `.tex`、直接视频文件与引用音频 |
| **Web / Application / 其他文件夹壁纸** | 扫描文件夹里的视频、音频媒体并转换（跳过 `preview.gif`） |
| **`project.json` / `scene.pkg` 单文件** | 自动向上识别所属壁纸，效果同文件夹导入 |
| **`.tex` 单文件** | 提取其中的内嵌 MP4 → MP4 |
| **视频文件** `.mp4 .m4v .mov .mkv .webm .avi .flv .wmv .ts .m2ts .mpg .mpeg .3gp .ogv .gif` | → MP4（有声则同时提取 MP3） |
| **音频文件** `.mp3 .wav .flac .m4a .aac .ogg .opus .wma .aiff .aif .ape` | → MP3 |
| **拖入上一级目录**（例如 `431960` 整个创意工坊目录） | 自动展开其中每个含 `project.json` / `scene.pkg` 的壁纸并加入队列 |

示例：导入 `steamapps\workshop\content\431960\3618639816`（【初音】虚与实）会得到：

- `【初音】虚与实_虚（默认）.mp4` — 2560×1440 · 30 fps · 11.97 s · H.264，原码流无损
- `【初音】虚与实_实.mp4` — 同上，另一套「实」画面
- `【初音】虚与实.mp3` — 壁纸声音对象引用的 `grief.mp3`（3:05，原码流复制）

> 场景里两条视频纹理自带的 AAC 音轨是纯静音，程序会自动检测并丢弃，不会生成无意义 MP3。

### 输出规则

- **壁纸类输入**（文件夹 / project.json / scene.pkg）：输出到 `<输出目录>\<壁纸标题>\`；若已经有同名非空文件夹，自动改名为 `<标题> (2)`，不覆盖旧结果。
  - 单个视频 → `<标题>.mp4`
  - 多个视频（如 Scene 里多套变体）→ `<标题>_<场景对象名>.mp4`；默认显示的变体追加 `（默认）`
  - 单个音频 → `<标题>.mp3`；多个 → `<标题>_<音频名>.mp3`
  - 视频自带的有声音轨 → 与视频同名的 `.mp3`
- **直接导入的媒体文件 / `.tex`**：直接输出到输出根目录，同名文件已存在时自动追加 ` (2)`。
- 每次转换都会在输出根目录追加写入 `转换日志.txt`；界面「运行日志」同步显示详细步骤与错误原因。

### MP4 / MP3 编码策略

| 情况 | 处理 |
|---|---|
| 源视频编码为 **H.264 / HEVC** | 视频流 `copy` 无损封装进 MP4，只重新整理容器（`+faststart`），清晰度零损失 |
| 源视频为 VP8 / VP9 / AV1 / GIF 等 | 使用 `libx264 -preset veryfast -crf 20 -pix_fmt yuv420p` 转为通用 H.264 MP4（奇数尺寸自动修正） |
| MP4 音频 | AAC / MP3 原样复制；其他编码转 AAC 192 kbps；静音音轨直接丢弃 |
| MP3 输出 | 源音频本身是 MP3 → 原样复制；否则用 `libmp3lame -q:a 0`（LAME V0）转码 |
| H.264 码流复制 | 已用逐包哈希验证输出与源视频码流完全一致，解码零错误 |

### 明确的边界

- 本程序做的是 **媒体提取 / 转换**，不是 Wallpaper Engine 渲染器。
- **纯着色器 / 粒子动画** 的 Scene 壁纸（没有内嵌视频纹理、也没有音频）不会生成视频，会在日志中标记为「跳过」并说明原因。实测 `The Dock`、`Girl on an airplane` 等场景属于此类；`Girl on an airplane`、`Spider Man 4K` 只含音频，因此只产出 MP3。
- **实时时钟、天气、鼠标视差、粒子脚本** 属于运行时效果，不会烘焙进提取出的 MP4；视频纹理本身的内容完整保留。
- **Web 交互壁纸** 只扫描并转换文件夹内的媒体文件，不执行 HTML/JS，不录屏。
- 本工具面向 Wallpaper Engine 常规创意工坊内容，未支持的专有/加密或损坏包会在对应条目上显示失败原因，其余条目继续执行。

## 命令行模式（批量 / 自动化）

同一个 EXE 支持无界面 CLI：

```powershell
# 转换单个壁纸到指定目录，并输出 JSON 报告
.\Wallpaper转换器.exe --cli "D:\steam0\steamapps\workshop\content\431960\3618639816" `
    -o "D:\输出目录" --report "D:\输出目录\report.json"

# 一次转换多个壁纸 / 媒体文件；只提取 MP3
.\Wallpaper转换器.exe --cli "D:\...\431960\3618639816" "D:\clip.webm" -o "D:\out" --no-mp4

# 只输出 MP4
.\Wallpaper转换器.exe --cli "D:\...\431960\3509268338" -o "D:\out" --no-mp3

# 安静模式（仅最后一行摘要）
.\Wallpaper转换器.exe --cli "D:\...\431960\3509268338" -o "D:\out" -q
```

- `--cli` 模式不会弹出窗口；窗口化的 EXE 默认没有控制台，请用 `--report` 读取结构化结果。
- `report.json` 字段：`ok`、`summary`（`success / failed / skipped / cancelled / mp4 / mp3`）、`results[]`（每项的 `status / title / output_dir / outputs[{kind,path,size,note,lossless_video}] / message / notes`）、`logs`。
- 退出码：`0` 表示没有失败且未被取消；`1` 表示至少一项失败或中途取消；`2` 表示没有输入。
- 也支持把路径直接作为 GUI 的启动参数：`Wallpaper转换器.exe "D:\...\431960\3618639816"` 会预加载到列表。

## 常见问题 FAQ

**Q：为什么某个 Scene 壁纸只生成了 MP3，或者显示「跳过」？**
这类壁纸由静态贴图 + 着色器 / 粒子驱动，没有内嵌视频纹理可提取。程序会在日志中写明原因；若场景引用了音频，音频仍会导出。

**Q：为什么导出的 MP4 里没有右下角时钟、鼠标视差或粒子？**
时钟、天气、交互脚本都是 Wallpaper Engine 运行时叠加的图层，不会烘焙进视频纹理；视频纹理本身的画面会完整保留。

**Q：为什么「【初音】虚与实」没有从视频里提取出 MP3？**
两条内嵌视频的 AAC 轨道是纯静音，已自动检测并丢弃；真正的 BGM 在 `scene.json` 的声音对象里（`grief.mp3`），已单独导出为 `【初音】虚与实.mp3`。

**Q：只想导出 MP3 或只想导出 MP4？**
在界面里取消勾选另一种格式即可；CLI 使用 `--no-mp4` / `--no-mp3`。

**Q：为什么输出目录里多了一个标题文件夹 / 生成了 `(2)`？**
壁纸类输入会按壁纸标题建子文件夹，避免不同壁纸的文件混在一起；同名非空文件夹已存在时自动编号，保留旧结果。

**Q：转换日志在哪里？**
界面底部「运行日志」实时显示；同时追加写入 `<输出目录>\转换日志.txt`。

**Q：SmartScreen 提示未知发布者 / 杀毒软件有提示？**
EXE 未做商业代码签名；PyInstaller 单文件程序首次运行时会解压内置文件到临时目录，个别启发式引擎可能误报。请从本仓库 Releases 下载，并用 `SHA256SUMS.txt` 校验。

**Q：支持 macOS / Linux 或 32 位 Windows 吗？**
当前发布版只面向 Windows 10/11 x64；核心转换逻辑是 Python + FFmpeg，移植可参考 `src/wpconv/engine.py` 与 `pkg.py`。

## 从源码运行 / 重新打包

环境：Windows 10/11 x64、Python 3.10+（含 tkinter）、Git。

```powershell
git clone https://github.com/zwx5408-wq/wallpaper-converter.git
cd wallpaper-converter

pip install -r requirements.txt

# 1) 获取 FFmpeg：脚本会下载 gyan.dev 最新 essentials 构建（约 80 MB）到 assets\ffmpeg.exe
powershell -ExecutionPolicy Bypass -File .\tools\fetch_ffmpeg.ps1
#    也可以自行下载 https://www.gyan.dev/ffmpeg/builds/ 的 essentials zip，
#    把其中的 bin\ffmpeg.exe 放到 assets\ffmpeg.exe

# 2) 从源码直接运行 GUI
$env:PYTHONPATH = ".\src"
python .\src\launcher.py

# 3) 一键打包成单文件 EXE（约 20 秒），成品复制到项目根目录「Wallpaper转换器.exe」
$env:WPCONV_PYTHON = "C:\Path\To\python.exe"
powershell -ExecutionPolicy Bypass -File .\tools\build.ps1
```

- `tools\build.ps1` 在 `assets\ffmpeg.exe` 不存在时会自动调用 `tools\fetch_ffmpeg.ps1`。
- 运行源码时也可用环境变量 `WPCONV_FFMPEG` 指向任意可用的 `ffmpeg.exe`。
- `tkinterdnd2` 提供 Windows 原生拖放（tkdnd），其自带的 PyInstaller hook 会自动打包所需的 `win-x64` 运行库。
- `assets\ffmpeg.exe` 约 79 MB，未纳入 Git（见 `.gitignore`）；打包时它会被压缩进 EXE，因此成品只有约 37 MB。首次启动会把内置 FFmpeg 解压到系统临时目录，通常 1~2 秒。
- `tools\make_icon.py` 用 Pillow + NumPy 生成 `assets\app.png` / `app.ico`；仓库已带成品图标，重新生成属于可选项。

### 项目结构

```
wallpaper-converter/
├─ README.md
├─ LICENSE                         GNU GPL v3.0 全文
├─ CHANGELOG.md
├─ THIRD_PARTY_NOTICES.txt         FFmpeg / Tcl/Tk / tkinterdnd2 等声明
├─ requirements.txt                仅构建与图标生成所需依赖
├─ docs/
│   ├─ preview.png                 成品 EXE 界面截图
│   ├─ 使用说明.txt                 随发布压缩包分发的纯文本说明
│   └─ RELEASE_NOTES_v1.0.0.md     v1.0.0 发布说明
├─ assets/
│   ├─ app.ico                     多尺寸应用图标（已入库）
│   ├─ app.png                     界面 Logo，1024×1024（已入库）
│   └─ ffmpeg.exe                  ↓ 构建前由 tools/fetch_ffmpeg.ps1 下载（未入库）
├─ src/
│   ├─ launcher.py                 入口：默认 GUI，`--cli` 走命令行
│   └─ wpconv/
│       ├─ __init__.py             版本号
│       ├─ paths.py                源码 / onefile 资源路径、默认输出目录
│       ├─ pkg.py                  PKGV 包读取、TEXB→MP4 提取、场景 / 壁纸 / 媒体识别
│       ├─ engine.py               ffmpeg 探测、静音检测、MP4/MP3 任务、批量调度、日志
│       ├─ cli.py                  命令行参数与 JSON 报告
│       └─ gui.py                  暗色 Tkinter 界面（拖拽、队列、进度、取消）
└─ tools/
    ├─ build.ps1                   一键 PyInstaller 单文件构建脚本
    ├─ fetch_ffmpeg.ps1            下载并解出 assets\ffmpeg.exe
    ├─ version_info.txt            Windows 文件版本信息
    └─ make_icon.py                用 Pillow 生成 app.png / app.ico
```

> 运行 `tools\build.ps1` 时会创建 `build\` 作为 PyInstaller 中间目录；`build\`、根目录的 EXE、`release\`、`config.json`、`转换输出\` 都已写入 `.gitignore`。

## 测试与验证

以下均在 Windows 10/11 x64 本机实测通过：

- **真实 Scene 壁纸**（`PKGV0023`）：`【初音】虚与实` → 2 个 2560×1440 H.264 MP4 + 1 个 MP3；359 帧全解码通过，视频码流与源纹理内嵌 MP4 逐包 MD5 一致。
- **真实 Video 壁纸**（`落日与毛主席`，H.264 + AAC）：MP4 无损复制且保留 AAC 音轨；额外提取 MP3 时长一致；`--no-mp4` / `--no-mp3` 单独开关正常。
- **真实 Scene 纯音频**（`Girl on an airplane [1440p]`，`PKGV0020`，90 个条目）：正确识别无视频纹理并只导出 3:41 的 MP3。
- **纯网页壁纸**（`音域回响`）：无媒体时优雅跳过并在日志给出原因。
- **合成转码链**：VP8 + Vorbis `.webm` → H.264 (High) + AAC `.mp4` + `.mp3`；WAV → MP3；直接导入 `.tex` / `.mp3` 均通过。
- **取消**：4K VP9 转码中途取消 → 1.9 秒内结束、半成品删除、空目录清理、状态 `cancelled`。
- **成品 EXE**：CLI 模式与 GUI 自动转换（默认窗口、拖放库加载、进度条、完成状态、日志落盘）均通过；界面截图见 `docs/preview.png`。

## 开源协议与致谢

- 本项目以 **[GNU General Public License v3.0](LICENSE)** 开源，Copyright © 2026 Xs。
- 内置 FFmpeg 来自 [gyan.dev essentials 构建](https://www.gyan.dev/ffmpeg/builds/)（GPLv3），上游为 [FFmpeg](https://ffmpeg.org/)。
- Python / Tcl/Tk / [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) / PyInstaller 等组件许可见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。
- 欢迎通过 [Issues](https://github.com/zwx5408-wq/wallpaper-converter/issues) 反馈问题、提交 PR 或点个 ⭐ Star。
- Wallpaper Engine 及相关名称、素材归其各自权利人所有；本项目是独立的第三方转换工具，与 Wallpaper Engine 官方无关联。
