# Credits

This app would not exist without these projects.

## TinyASR

- Project: https://github.com/dkaraush/tinyasr
- Author: Telegram Messenger and the TinyASR contributors (dkaraush)
- License: GPL-3.0-or-later
- Model pack source: https://huggingface.co/TelegramMessenger/TinyASR
- Revision used by the model manifest: `fe093cb214523821999dc66caca0a5ba0d87c07e`

The CPU CLI in `tinyasr-cli/` is a small Rust wrapper around the upstream TinyASR library. Model weights are not stored in this repository. `scripts/download_models.py` downloads them from the official sources and verifies them with `models_manifest.json`.

## tinyasr-gpu

- Project: https://github.com/pfrankov/tinyasr-gpu
- Author: pfrankov
- License: GPL-3.0-or-later
- Pinned commit: `2c09164fa82a1f4d982386d607ae66af60fe6073`
- Local change: `patches/tinyasr-gpu-timed-output.patch` adds timed segments and timed words to the native CLI JSONL output.

The GPU build in this app is produced from that pinned commit plus the patch. The patch and the upstream repository together are the corresponding source for `bin\tinyasr-gpu.exe` when built by `scripts/setup.ps1`.

## FFmpeg

- Project: https://ffmpeg.org
- Windows builds: https://github.com/BtbN/FFmpeg-Builds
- License: GPL-3.0-or-later for the GPL build used by the setup script

FFmpeg is not committed to this repository. `scripts/setup.ps1` downloads the BtbN win64 GPL archive and copies `ffmpeg.exe` and `ffprobe.exe` into `bin/`.

## Python packages

- Flask (BSD-3-Clause)
- NumPy (BSD-3-Clause)
- Requests (Apache-2.0)

## Translation endpoint

The Translate panel uses the public `translate.googleapis.com` web endpoint. It is not affiliated with this project. Only the checked transcript text is sent, and the text is not stored by this app.

## App code

The Python server, browser UI, Rust CPU wrapper, GPU adapter, scripts and documentation in this repository are licensed under GPL-3.0-or-later because the project links and distributes GPL TinyASR components.
