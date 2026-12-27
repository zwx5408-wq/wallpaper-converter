#requires -Version 5.1
<#
    Build the single-file Windows executable for the Wallpaper Converter.

    Usage (from any directory):
        powershell -ExecutionPolicy Bypass -File tools\build.ps1

    Requirements:
        Python 3.10+ (with tkinter), PyInstaller, tkinterdnd2
        assets\app.ico, assets\app.png
        assets\ffmpeg.exe is fetched automatically (FFmpeg 9 with gfxcapture) when missing.
    Output:
        ..\Wallpaper<converter>.exe   (single file, windowed, icon + version info embedded)
#>
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = if ($env:WPCONV_PYTHON) { $env:WPCONV_PYTHON } else { 'python' }

Write-Host "[1/3] Checking environment ..." -ForegroundColor Cyan
$ffmpegExe = Join-Path $ProjectRoot 'assets\ffmpeg.exe'
if (-not (Test-Path -LiteralPath $ffmpegExe)) {
    Write-Host 'assets\ffmpeg.exe is missing; downloading it with tools\fetch_ffmpeg.ps1 ...' -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot 'fetch_ffmpeg.ps1') -PythonExe $Python
    if (-not (Test-Path -LiteralPath $ffmpegExe)) { throw 'assets\ffmpeg.exe is missing after download' }
}
if (-not (Test-Path (Join-Path $ProjectRoot 'assets\app.ico'))) { throw 'assets\app.ico is missing' }
& $Python -c "import PyInstaller, tkinter, tkinterdnd2; print('Python/PyInstaller/tkinterdnd2 OK')"
if ($LASTEXITCODE -ne 0) { throw 'Missing build dependencies: pip install pyinstaller tkinterdnd2' }

$build = Join-Path $ProjectRoot 'build'
$dist = Join-Path $build 'dist'
$work = Join-Path $build 'work'
New-Item -ItemType Directory -Force -Path $build, $dist | Out-Null

Write-Host "[2/3] Running PyInstaller (onefile, windowed) ..." -ForegroundColor Cyan
$argsList = @(
    '--noconfirm', '--clean', '--onefile', '--windowed',
    '--name', 'WallpaperConverter',
    '--icon', (Join-Path $ProjectRoot 'assets\app.ico'),
    '--add-binary', ((Join-Path $ProjectRoot 'assets\ffmpeg.exe') + ';assets'),
    '--add-data', ((Join-Path $ProjectRoot 'assets\app.png') + ';assets'),
    '--add-data', ((Join-Path $ProjectRoot 'assets\app.ico') + ';assets'),
    '--paths', (Join-Path $ProjectRoot 'src'),
    '--version-file', (Join-Path $ProjectRoot 'tools\version_info.txt'),
    '--distpath', $dist,
    '--workpath', $work,
    '--specpath', $build,
    (Join-Path $ProjectRoot 'src\launcher.py')
)
& $Python -m PyInstaller @argsList
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

Write-Host "[3/3] Publishing executable ..." -ForegroundColor Cyan
$exe = Join-Path $dist 'WallpaperConverter.exe'
if (-not (Test-Path $exe)) { throw 'Build finished without producing WallpaperConverter.exe' }
# Build the Chinese file name from code points so this script stays ASCII-safe
# for Windows PowerShell 5.1 (which reads BOM-less files as ANSI).
$cnName = 'Wallpaper' + [string][char]0x8F6C + [string][char]0x6362 + [string][char]0x5668 + '.exe'
$target = Join-Path $ProjectRoot $cnName
Copy-Item -LiteralPath $exe -Destination $target -Force
$info = Get-Item -LiteralPath $target
Write-Host ("Done: {0}  ({1:N1} MB)" -f $info.FullName, ($info.Length / 1MB)) -ForegroundColor Green
