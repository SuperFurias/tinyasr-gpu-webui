param(
    [switch]$CpuOnly,
    [switch]$SkipModels,
    [switch]$AllModels,
    [switch]$SkipDeps
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Require-Command {
    param([string]$Name, [string]$Hint)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "$Name was not found on PATH. $Hint"
    }
}

Require-Command git "Install Git for Windows first."
Require-Command cargo "Install Rust with rustup first: https://rustup.rs"

$python = "python"
if (Test-Path (Join-Path $Root "python\python.exe")) {
    $python = Join-Path $Root "python\python.exe"
}
& $python --version
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.12 was not found. Install Python 3.12 and make sure 'python' is on PATH."
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root "bin") | Out-Null

if (-not $SkipDeps) {
    Write-Host "Installing Python packages"
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
}

Write-Host "Building the CPU TinyASR CLI"
if (-not (Test-Path "tinyasr-src")) {
    git clone --depth 1 --filter=blob:none --sparse https://github.com/dkaraush/tinyasr.git tinyasr-src
    if ($LASTEXITCODE -ne 0) { throw "Could not clone dkaraush/tinyasr." }
    git -C tinyasr-src sparse-checkout set src include
    if ($LASTEXITCODE -ne 0) { throw "Could not check out the TinyASR source." }
}
cargo build --release --manifest-path tinyasr-cli\Cargo.toml
if ($LASTEXITCODE -ne 0) { throw "tinyasr-cli build failed." }
Copy-Item "tinyasr-cli\target\release\tinyasr-cli.exe" "bin\tinyasr-cli.exe" -Force

if (-not $CpuOnly) {
    Write-Host "Building the CUDA TinyASR CLI"
    $cudaBins = @()
    if ($env:CUDA_PATH) { $cudaBins += (Join-Path $env:CUDA_PATH "bin") }
    $cudaRoot = "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA"
    if (Test-Path $cudaRoot) {
        Get-ChildItem -LiteralPath $cudaRoot -Directory -Filter "v12*" |
            Sort-Object Name -Descending |
            ForEach-Object { $cudaBins += (Join-Path $_.FullName "bin") }
    }
    $cudaBin = $cudaBins |
        Where-Object { (Test-Path (Join-Path $_ "nvrtc64_120_0.dll")) -and (Test-Path (Join-Path $_ "cublas64_12.dll")) } |
        Select-Object -First 1
    if (-not $cudaBin) {
        throw "CUDA 12 toolkit was not found. Install CUDA 12 with NVRTC and cuBLAS, or run this script with -CpuOnly."
    }
    $env:CUDA_PATH = Split-Path -Parent $cudaBin
    $env:PATH = "$cudaBin;$env:PATH"

    if (-not (Test-Path "tinyasr-gpu")) {
        git clone https://github.com/pfrankov/tinyasr-gpu.git tinyasr-gpu
        if ($LASTEXITCODE -ne 0) { throw "Could not clone pfrankov/tinyasr-gpu." }
        git -C tinyasr-gpu checkout 2c09164fa82a1f4d982386d607ae66af60fe6073
        if ($LASTEXITCODE -ne 0) { throw "Could not check out the pinned TinyASR GPU source." }
    }
    $patched = (Test-Path "tinyasr-gpu\src\quality\mod.rs") -and (Select-String -Path "tinyasr-gpu\src\quality\mod.rs" -Pattern "TimedSegment" -Quiet)
    if (-not $patched) {
        git -C tinyasr-gpu apply (Join-Path $Root "patches\tinyasr-gpu-timed-output.patch")
        if ($LASTEXITCODE -ne 0) { throw "Could not apply the timed output patch to tinyasr-gpu." }
    }
    cargo build --locked --release --features cli,cuda --bin tinyasr --manifest-path tinyasr-gpu\Cargo.toml
    if ($LASTEXITCODE -ne 0) { throw "The CUDA build failed. Check the CUDA toolkit, or run this script with -CpuOnly." }
    Copy-Item "tinyasr-gpu\target\release\tinyasr.exe" "bin\tinyasr-gpu.exe" -Force
}

if (-not (Test-Path "bin\ffmpeg.exe") -or -not (Test-Path "bin\ffprobe.exe")) {
    Write-Host "Downloading FFmpeg"
    $ProgressPreference = "SilentlyContinue"
    $temp = Join-Path $Root "Temp"
    New-Item -ItemType Directory -Force -Path $temp | Out-Null
    $zip = Join-Path $temp "ffmpeg.zip"
    Invoke-WebRequest -Uri "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip" -OutFile $zip
    $extract = Join-Path $temp "ffmpeg"
    Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force
    $ffmpeg = Get-ChildItem -LiteralPath $extract -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    $ffprobe = Get-ChildItem -LiteralPath $extract -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
    if (-not $ffmpeg -or -not $ffprobe) { throw "FFmpeg binaries were not found in the downloaded archive." }
    Copy-Item $ffmpeg.FullName "bin\ffmpeg.exe" -Force
    Copy-Item $ffprobe.FullName "bin\ffprobe.exe" -Force
    Remove-Item -LiteralPath $temp -Recurse -Force
}

if (-not $SkipModels) {
    if ($AllModels) {
        Write-Host "Downloading and verifying all 37 language packs"
        & $python scripts\download_models.py --all
    } else {
        Write-Host "Downloading and verifying the default language pack (English / Spanish / Italian / Portuguese)"
        & $python scripts\download_models.py
    }
    if ($LASTEXITCODE -ne 0) { throw "Model download or verification failed." }
}

Write-Host ""
Write-Host "Setup complete."
if (-not $SkipModels -and -not $AllModels) {
    Write-Host "The English / Spanish / Italian / Portuguese pack is ready. Open Models in the web UI to add more packs."
}
Write-Host "Run Start TinyASR Studio.bat, then open http://127.0.0.1:8765"
