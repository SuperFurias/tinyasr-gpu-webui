# TinyASR GPU WebUI

A local browser interface for TinyASR speech recognition on Windows. It runs on NVIDIA GPUs through CUDA and falls back to CPU. The app supports 37 language packs, timed segments and words, waveform selection, audio and video cutting, translation of selected text, and TXT, SRT, VTT and JSON export.

## Features

- Upload audio or video from the browser, preview it, and read its waveform.
- Drag on the waveform to select a range. Play the selection, transcribe only that range, cut it to MP3 or MP4, or clear it.
- Transcribe with TinyASR on CUDA or CPU. Auto-detect the spoken language with TinyLID, or choose one of 94 language and script codes.
- Shows language, backend, elapsed time and realtime speed. CPU jobs report incremental progress. GPU jobs run the upstream quality pass and show indeterminate progress until the file finishes.
- Click a segment timestamp to seek. Word spans highlight as the media plays.
- Check segments in the transcript, then translate the checked text or export it.
- Switch backend in the UI: `GPU (CUDA)` or `CPU`.
- Manage model packs in the Models panel. Setup downloads only the default English / Spanish / Italian / Portuguese pack and verifies its SHA-256 hash against `models_manifest.json`. Download individual packs or all missing packs from the Models panel.

## Requirements

- Windows 10 or 11, x64. The launchers, FFmpeg paths and CUDA lookup are written for Windows.
- Python 3.12.
- Git and a Rust toolchain installed with rustup. The Rust MSVC target also needs the Visual Studio C++ build tools.
- FFmpeg is downloaded by the setup script into `bin\ffmpeg.exe` and `bin\ffprobe.exe`.
- For GPU mode: an NVIDIA GPU with compute capability 7.5 or newer and a CUDA 12 toolkit with NVRTC and cuBLAS. The setup script looks for `nvrtc64_120_0.dll` and `cublas64_12.dll`.
- CPU mode does not need CUDA or an NVIDIA GPU.

The GPU path was tested on Windows 11 with an RTX 3060 Ti, CUDA 12.8, Python 3.12 and Rust 1.100.1.

## Setup

```powershell
git clone https://github.com/SuperFurias/tinyasr-gpu-webui.git
cd tinyasr-gpu-webui
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

The setup script:

1. Installs the Python packages from `requirements.txt`.
2. Clones the TinyASR source and builds `bin\tinyasr-cli.exe`.
3. Clones `pfrankov/tinyasr-gpu` at commit `2c09164fa82a1f4d982386d607ae66af60fe6073`, applies `patches\tinyasr-gpu-timed-output.patch`, and builds `bin\tinyasr-gpu.exe` with the `cli,cuda` features.
4. Downloads FFmpeg into `bin\`.
5. Runs `scripts\download_models.py`, which downloads and verifies the default language pack (`en-es-it-pt`). Add `-AllModels` to download all 37 packs during setup.

Expect roughly 50 MB of model downloads by default, 330 MB for FFmpeg, and the Rust build cache. Allow several minutes.

Options:

```powershell
# Build only the CPU CLI. The GPU option stays unavailable.
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -CpuOnly

# Download all 37 language packs during setup.
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -AllModels

# Skip model downloads. Add packs later from the Models panel.
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -SkipModels
```

## Run the app

```powershell
Start TinyASR Studio.bat
```

The batch file starts `server.py` in a minimized console and opens `http://127.0.0.1:8765/`. If the browser does not open, visit that address. Close the minimized `TinyASR Studio Server` window to stop the server.

The UI defaults to the English, Spanish, Italian and Portuguese pack (`en-es-it-pt`). The header shows the active backend and the number of downloaded packs. Use the Backend selector to switch between GPU CUDA and CPU. Use the Language selector to choose a language; the matching pack is selected automatically.

## Models

TinyASR uses separate model packs instead of one 75-language file. The 37 packs cover 75 languages and 94 language and script codes. Each pack is about 30 to 38 MB compressed and is stored uncompressed in `models\tinyasr\`.

The setup script downloads only the default `en-es-it-pt` pack and the three support files. Use `scripts\setup.ps1 -AllModels`, `scripts\download_models.py --all`, or `scripts\download_models.py --packs ja,ko,zh` to fetch more from the command line. In the web UI, the Models panel can download one pack at a time or every missing pack.

Packs come from the official model repository:

- https://huggingface.co/TelegramMessenger/TinyASR
- https://github.com/dkaraush/tinyasr (models at revision `fe093cb214523821999dc66caca0a5ba0d87c07e`)

`scripts\download_models.py` verifies each downloaded `.tzf` file against the SHA-256 values in `models_manifest.json`. All 37 packs and support files are about 1.45 GB uncompressed.

## Command line

The batch file keeps the original drag-and-drop workflow:

```powershell
Transcribe.bat "C:\path\to\recording.mp4"
```

Or call the Python script directly:

```powershell
python transcribe.py "C:\path\to\recording.mp4" --backend gpu
python transcribe.py "C:\path\to\recording.mp4" --backend cpu --language it --formats txt,srt,vtt,json
python transcribe.py "C:\path\to\recording.mp4" --words --output-dir transcripts
python transcribe.py --list-packs
```

`--backend auto` is the default and uses CUDA when the GPU CLI is available. `--language auto` runs TinyLID over the first 30 seconds and selects the matching pack. Results are written next to the input as `.txt` and `.srt` unless `--formats` or `--output-dir` changes that.

## Privacy and translation

Audio, video, waveforms and transcripts stay on the local machine. The server binds to `127.0.0.1` only.

Translation is the one online step. The Translate panel sends the checked transcript text to `translate.googleapis.com` through its public web endpoint. Audio and video are never sent there. The UI labels this control as online and text only.

## GPU notes

The official `dkaraush/tinyasr` Rust runtime is CPU-only. GPU mode uses the separate `pfrankov/tinyasr-gpu` runtime, which runs the encoder and decoder on NVIDIA CUDA devices. This repository pins that project to commit `2c09164fa82a1f4d982386d607ae66af60fe6073` and applies `patches\tinyasr-gpu-timed-output.patch`. The patch adds `timed_segments` and `words` to the native CLI JSON output so the web UI can show word timing.

On short clips, CPU can finish faster than GPU because CUDA startup costs more than the decode. GPU mode is meant for longer recordings and for keeping the CPU free.

The GPU CLI maps shared languages to one model pack for hash verification. English requires `en-ru-uk` and Bengali requires `bn`. The default `en-es-it-pt` pack covers Spanish, Italian and Portuguese on GPU. If `en-ru-uk` is not downloaded, English jobs use CPU automatically with `en-es-it-pt`; download `en-ru-uk` from the Models panel to run English on GPU.

If `GPU (CUDA)` is disabled in the UI, check `http://127.0.0.1:8765/api/health` for `gpu_available` and `gpu_reason`, then rerun setup. The CUDA DLLs must be in a CUDA 12 toolkit directory or on `PATH`.

## Project layout

```text
server.py             Flask server and job runner
media_tools.py        FFmpeg audio extraction, waveforms, cutting
model_store.py        TinyASR pack catalog and downloader
gpu_backend.py        CUDA CLI wrapper and timed output conversion
translator.py         Online text translation
transcribe.py         Command-line transcriber and batch workflow
web/                  Browser UI (HTML, CSS, JavaScript)
tinyasr-cli/          Rust wrapper around the CPU TinyASR runtime
patches/              Timed output patch for tinyasr-gpu
scripts/              Setup and model verification scripts
Start TinyASR Studio.bat      Starts the server and opens the browser
Transcribe.bat        Drag-and-drop command-line launcher
```

Generated folders (`bin`, `models`, `uploads`, `python`, `tinyasr-src`, `tinyasr-gpu` and build targets) are excluded by `.gitignore`.

## License and credits

This project is licensed under GPL-3.0-or-later. See `LICENSE` for the full text and `CREDITS.md` for upstream projects, pinned revisions and the local patch.
