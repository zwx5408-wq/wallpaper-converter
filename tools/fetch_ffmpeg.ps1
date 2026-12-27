[CmdletBinding()]
param(
    [switch]$Force,
    [string]$PythonExe = '',
    [string]$Url = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
)

# Fetches a modern FFmpeg (8.0+ with the Windows Graphics Capture "gfxcapture" filter)
# and places ffmpeg.exe at assets\ffmpeg.exe.  This binary is GPLv3
# (see THIRD_PARTY_NOTICES.txt).
#
# Primary source: the imageio-ffmpeg wheel on PyPI (fast, verified build:
#   FFmpeg 9.0.2 essentials_build by gyan.dev, packaged unmodified).
# Fallback: the gyan.dev release-essentials zip (direct download).
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Assets = Join-Path $ProjectRoot 'assets'
$Target = Join-Path $Assets 'ffmpeg.exe'

if ((Test-Path -LiteralPath $Target) -and -not $Force) {
    Write-Host "FFmpeg already present: $Target (use -Force to re-download)"
    exit 0
}

if (-not $PythonExe) {
    if ($env:WPCONV_PYTHON) { $PythonExe = $env:WPCONV_PYTHON }
    elseif (Get-Command python -ErrorAction SilentlyContinue) { $PythonExe = 'python' }
}
if (-not $PythonExe) {
    throw 'Python is needed to fetch FFmpeg via imageio-ffmpeg. Set -PythonExe or WPCONV_PYTHON.'
}

New-Item -ItemType Directory -Force -Path $Assets | Out-Null
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('wpconv_ffmpeg_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

try {
    $ok = $false
    Write-Host 'Downloading FFmpeg 9 essentials (imageio-ffmpeg 0.8.2 wheel from PyPI, ~37 MB) ...'
    try {
        $oldEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $PythonExe -m pip download --disable-pip-version-check --quiet --no-deps --only-binary=:all: --dest $tmp 'imageio-ffmpeg==0.8.2' --timeout 60 2>&1 | Out-Null
        $pipCode = $LASTEXITCODE
        $ErrorActionPreference = $oldEap
        if ($pipCode -ne 0) { throw "pip download exited with code $pipCode" }
        $whl = Get-ChildItem -LiteralPath $tmp -Filter 'imageio_ffmpeg-*.whl' -File -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $whl) { throw 'pip did not produce an imageio_ffmpeg wheel' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($whl.FullName)
        try {
            $entry = $zip.Entries | Where-Object { $_.FullName -match '^imageio_ffmpeg/binaries/ffmpeg-win-x86_64.*\.exe$' } | Select-Object -First 1
            if (-not $entry) { throw 'ffmpeg-win-x86_64 binary was not found inside the wheel' }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $Target, $true)
        } finally {
            $zip.Dispose()
        }
        $ok = (Test-Path -LiteralPath $Target) -and ((Get-Item -LiteralPath $Target).Length -gt 50MB)
    } catch {
        Write-Warning "PyPI wheel download failed: $($_.Exception.Message)"
    }

    if (-not $ok) {
        Write-Host 'Falling back to gyan.dev direct download (~120 MB) ...'
        $zipPath = Join-Path $tmp 'ffmpeg.zip'
        $ProgressPreference = 'SilentlyContinue'
        try {
            Invoke-WebRequest -Uri $Url -OutFile $zipPath -UseBasicParsing -TimeoutSec 600
        } catch {
            Write-Warning "Invoke-WebRequest failed: $($_.Exception.Message)"
            & curl.exe -L --fail --retry 3 --connect-timeout 30 -o $zipPath $Url
            if ($LASTEXITCODE -ne 0) { throw 'FFmpeg download failed from both PyPI and gyan.dev.' }
        }
        Expand-Archive -LiteralPath $zipPath -DestinationPath (Join-Path $tmp 'x') -Force
        $exe = Get-ChildItem -Path (Join-Path $tmp 'x') -Recurse -Filter 'ffmpeg.exe' -File | Select-Object -First 1
        if (-not $exe) { throw 'ffmpeg.exe was not found inside the downloaded archive.' }
        Copy-Item -LiteralPath $exe.FullName -Destination $Target -Force
    }

    Write-Host ('FFmpeg version: ' + (& $Target -hide_banner -version | Select-Object -First 1))
    $hasGfx = (& $Target -hide_banner -h filter=gfxcapture 2>&1 | Out-String)
    if ($hasGfx -notmatch 'gfxcapture AVOptions') {
        throw 'Downloaded FFmpeg does not provide the gfxcapture filter (FFmpeg 8+ required for real-time Scene rendering).'
    }
    Write-Host 'gfxcapture filter: OK'
    Write-Host "Ready: $Target"
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
