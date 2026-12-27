[CmdletBinding()]
param(
    [switch]$Force,
    [string]$Url = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
)

# Downloads the gyan.dev "essentials" FFmpeg shared-free static build and places
# ffmpeg.exe at assets\ffmpeg.exe.  This binary is GPLv3 (see THIRD_PARTY_NOTICES.txt).
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Assets = Join-Path $ProjectRoot 'assets'
$Target = Join-Path $Assets 'ffmpeg.exe'

if ((Test-Path -LiteralPath $Target) -and -not $Force) {
    Write-Host "FFmpeg already present: $Target (use -Force to re-download)"
    exit 0
}

New-Item -ItemType Directory -Force -Path $Assets | Out-Null
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('wpconv_ffmpeg_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$zip = Join-Path $tmp 'ffmpeg.zip'

Write-Host "Downloading FFmpeg essentials build (~120 MB)..."
Write-Host "  $Url"
$ProgressPreference = 'SilentlyContinue'
try {
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing -TimeoutSec 600
} catch {
    Write-Warning "Invoke-WebRequest failed: $($_.Exception.Message)"
    Write-Host "Retrying with curl.exe ..."
    & curl.exe -L --fail --retry 3 --connect-timeout 30 -o $zip $Url
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        throw 'FFmpeg download failed. Download the essentials zip manually and copy its bin\ffmpeg.exe to assets\ffmpeg.exe.'
    }
}

try {
    Write-Host "Extracting ..."
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $tmp 'x') -Force
    $exe = Get-ChildItem -Path (Join-Path $tmp 'x') -Recurse -Filter 'ffmpeg.exe' -File | Select-Object -First 1
    if (-not $exe) { throw 'ffmpeg.exe was not found inside the downloaded archive.' }
    Copy-Item -LiteralPath $exe.FullName -Destination $Target -Force
    Write-Host ("FFmpeg version: " + (& $Target -hide_banner -version | Select-Object -First 1))
    Write-Host "Ready: $Target"
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
