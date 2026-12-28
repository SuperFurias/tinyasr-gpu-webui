import argparse
import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import gpu_backend
import media_tools
import model_store

BASE_DIR = Path(__file__).resolve().parent

MEDIA_EXTS = {
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aiff", ".aif", ".amr",
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".ts", ".m2ts", ".wmv", ".flv", ".3gp",
}

DEFAULT_FORMATS = "txt,srt"


def clock(seconds):
    ms = max(0, int(round(seconds * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return h, m, s, ms


def stamp(seconds, sep=","):
    h, m, s, ms = clock(seconds)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def human_size(num):
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.1f} {unit}"
        num /= 1024


def collect_inputs(raw):
    files = []
    seen = set()
    for item in raw:
        p = Path(item).expanduser()
        if p.is_dir():
            candidates = sorted(c for c in p.rglob("*") if c.is_file() and c.suffix.lower() in MEDIA_EXTS)
            if not candidates:
                print(f"No audio/video files found in: {p}")
            for c in candidates:
                key = str(c.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    files.append(c)
        elif p.is_file():
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                files.append(p)
        else:
            print(f"Not found: {p}")
    return files


def words_to_text(words):
    parts = []
    prev = ""
    for i, word in enumerate(words):
        text = str(word.get("text", ""))
        if i > 0 and not word.get("join", False):
            if prev and not prev.endswith(("\n", " ")) and not text.startswith(("\n", " ")):
                parts.append(" ")
        parts.append(text)
        prev = text
    return "".join(parts)


def _download_progress(label):
    last = [-1]

    def on_progress(done, total):
        pct = int((done / total) * 100) if total else -1
        if pct >= 0 and pct // 25 != last[0]:
            last[0] = pct // 25
            print(f"  {label}: {pct}% ({done / 1048576:.1f}/{total / 1048576:.1f} MB)")
        elif pct < 0 and done // (4 * 1048576) != last[0]:
            last[0] = done // (4 * 1048576)
            print(f"  {label}: {done / 1048576:.1f} MB")

    return on_progress


def ensure_model(pack_id):
    if pack_id not in model_store.PACKS:
        raise RuntimeError(
            f"Unknown TinyASR pack '{pack_id}'. Run with --list-packs to see available packs."
        )
    for key in ("vad", "para", "tinylid"):
        if not model_store.is_support_downloaded(key):
            name = model_store.SUPPORT[key][1]
            print(f"Downloading support model {name}...")
            model_store.download_support(key, _download_progress(name))
    if not model_store.is_pack_downloaded(pack_id):
        name = f"{pack_id}.tzf.gz"
        print(f"Downloading TinyASR pack {pack_id} ({model_store.PACKS[pack_id][1]} MB)...")
        model_store.download_pack(pack_id, _download_progress(name))


def choose_pack(language, requested_pack=None, backend="cpu"):
    gpu_pack = gpu_code = None
    if backend == "gpu":
        gpu_pack, gpu_code = model_store.gpu_pack_for_language(language)
    if requested_pack and requested_pack in model_store.PACKS:
        code = model_store.resolve_language_code(language, requested_pack)
        if code:
            return requested_pack, code
    if backend == "gpu" and gpu_pack and model_store.is_pack_downloaded(gpu_pack):
        return gpu_pack, gpu_code
    pack = model_store.find_pack_for_language(language)
    if pack:
        code = model_store.resolve_language_code(language, pack)
        if code:
            return pack, code
    if backend == "gpu" and gpu_pack:
        return gpu_pack, gpu_code
    return None, None


def run_cpu(wav_path, raw_path, pack, language, args):
    proc = media_tools.run_cmd(
        [
            str(media_tools.FFMPEG),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(wav_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            str(raw_path),
        ],
        timeout=1800,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg raw audio failed: {proc.stderr.strip()[:300]}")
    cmd = [
        str(media_tools.TINYASR_CLI),
        "--mode",
        "transcribe",
        "--pcm",
        str(raw_path),
        "--model",
        str(model_store.pack_path(pack)),
        "--vad",
        str(model_store.support_path("vad")),
        "--para",
        str(model_store.support_path("para")),
        "--tinylid",
        str(model_store.support_path("tinylid")),
        "--lang",
        language,
        "--beam",
        str(max(1, min(8, args.beam_size))),
        "--threads",
        str(args.threads),
    ]
    if args.hotwords:
        cmd += ["--hotwords", args.hotwords]
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=media_tools.CREATE_NO_WINDOW,
    )
    segments = []
    last_quarter = -1
    for line in process.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except Exception:
            continue
        kind = event.get("type")
        if kind == "progress":
            frac = float(event.get("fraction") or 0.0)
            q = int(frac * 4)
            if q != last_quarter and q < 4:
                last_quarter = q
                print(f"  Transcribing... {int(frac * 100)}%")
        elif kind == "piece":
            words = event.get("words") or []
            if not words:
                continue
            text = words_to_text(words).strip()
            if not text:
                continue
            segments.append(
                {
                    "start": float(words[0].get("start", 0.0)),
                    "end": float(words[-1].get("end", 0.0)),
                    "text": text,
                    "words": words,
                }
            )
        elif kind == "error":
            raise RuntimeError(event.get("message") or "TinyASR error")
    returncode = process.wait()
    if returncode != 0:
        raise RuntimeError(f"tinyasr-cli exited with code {returncode}")
    return segments


def run_file(source, args, backend):
    tmp_dir = BASE_DIR / "Temp" / f"cli-{uuid.uuid4().hex[:8]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    wav_path = tmp_dir / "audio.wav"
    raw_path = tmp_dir / "audio.f32"
    try:
        started = time.time()
        info = media_tools.probe(source)
        if not info["has_audio"]:
            raise RuntimeError("No audio stream found.")
        media_tools.extract_audio(source, wav_path)
        wav = media_tools.wav_info(wav_path)
        duration = float(info["duration"] or wav["duration"])
        detected = None
        if (args.language or "auto") == "auto":
            packs = [args.model] if args.model in model_store.PACKS else model_store.downloaded_packs()
            bases = gpu_backend.base_candidates_for_packs(packs)
            det = gpu_backend.detect_language(wav_path, bases, args.threads)
            if not det.get("language"):
                raise RuntimeError("No speech detected. Choose a language with --language.")
            detected = det
            language = det["language"]
        else:
            language = args.language
        pack, code = choose_pack(language, args.model, backend)
        if backend == "gpu" and args.backend == "gpu" and not args.model:
            gpu_pack, gpu_code = model_store.gpu_pack_for_language(language)
            if gpu_pack:
                pack, code = gpu_pack, gpu_code
        if not pack:
            raise RuntimeError(
                f"No downloaded TinyASR pack contains the language '{language}'. Run --list-packs."
            )
        ensure_model(pack)

        active = backend
        if active == "gpu":
            try:
                payload, backend_label = gpu_backend.run_gpu(
                    wav_path, model_store.pack_path(pack), code
                )
                segments = gpu_backend.build_segments(payload, 0.0, duration)
                elapsed = float(payload.get("elapsed_s") or payload.get("processing_s") or 0.0)
                speed = duration / elapsed if elapsed > 0 else 0.0
                return {
                    "language": code,
                    "detected": detected,
                    "pack": pack,
                    "duration": round(duration, 3),
                    "elapsed": round(elapsed, 2),
                    "speed": round(speed, 1),
                    "segments": segments,
                    "backend": backend_label,
                }
            except Exception as exc:
                if args.backend != "auto":
                    raise
                print(f"GPU backend failed ({exc}). Falling back to CPU.")
                active = "cpu"

        segments = run_cpu(wav_path, raw_path, pack, code, args)
        elapsed = time.time() - started
        speed = duration / elapsed if elapsed > 0 else 0.0
        return {
            "language": code,
            "detected": detected,
            "pack": pack,
            "duration": round(duration, 3),
            "elapsed": round(elapsed, 2),
            "speed": round(speed, 1),
            "segments": segments,
            "backend": "CPU",
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def write_outputs(source, result, formats, out_dir, words):
    target_dir = Path(out_dir) if out_dir else source.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    base = target_dir / source.stem
    rows = result["segments"]
    outputs = []
    if "txt" in formats:
        text = "\n".join(r["text"] for r in rows if r["text"])
        p = base.with_suffix(".txt")
        p.write_text((text + "\n") if text else "", encoding="utf-8")
        outputs.append(p)
    if "srt" in formats:
        lines = []
        for i, r in enumerate(rows, 1):
            lines.append(str(i))
            lines.append(f"{stamp(r['start'])} --> {stamp(r['end'])}")
            lines.append(r["text"])
            lines.append("")
        p = base.with_suffix(".srt")
        p.write_text("\n".join(lines), encoding="utf-8")
        outputs.append(p)
    if "vtt" in formats:
        lines = ["WEBVTT", ""]
        for i, r in enumerate(rows, 1):
            lines.append(str(i))
            lines.append(f"{stamp(r['start'], '.')} --> {stamp(r['end'], '.')}")
            lines.append(r["text"])
            lines.append("")
        p = base.with_suffix(".vtt")
        p.write_text("\n".join(lines), encoding="utf-8")
        outputs.append(p)
    if "json" in formats:
        payload = {
            "source": str(source),
            "language": result["language"],
            "detected": result["detected"],
            "pack": result["pack"],
            "backend": result["backend"],
            "duration": result["duration"],
            "segments": rows,
        }
        if not words:
            for row in payload["segments"]:
                row.pop("words", None)
        p = base.with_suffix(".json")
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        outputs.append(p)
    return outputs


def list_packs():
    print(f"{'':1} {'Pack':26} {'Size':>8}  Languages")
    for pack_id, (codes, size_mb) in sorted(model_store.PACKS.items()):
        mark = "*" if model_store.is_pack_downloaded(pack_id) else " "
        label = model_store.pack_label(pack_id)
        print(f"{mark} {pack_id:26} {size_mb:6.1f} MB  {label}")
    print("\n* = downloaded. The language is chosen automatically; --model forces a pack.")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Portable speech-to-text with TinyASR (CPU or CUDA, 37 packs, 75 languages)."
    )
    parser.add_argument("inputs", nargs="*", help="Audio/video files or folders. Drag and drop onto Transcribe.bat.")
    parser.add_argument("--language", default="auto", help="Spoken language code, e.g. en, it, ru (default: auto).")
    parser.add_argument("--model", default=None, help="Force a TinyASR pack id (default: choose from the language).")
    parser.add_argument("--backend", default="auto", choices=["auto", "gpu", "cpu"], help="Inference backend (default: auto, prefers CUDA).")
    parser.add_argument("--formats", default=DEFAULT_FORMATS, help="Comma list: txt,srt,vtt,json (default: txt,srt).")
    parser.add_argument("--output-dir", default=None, help="Write results here instead of next to each source file.")
    parser.add_argument("--words", action="store_true", help="Include word-level timestamps in JSON.")
    parser.add_argument("--beam-size", type=int, default=4, help="Beam width 1-8 (default: 4).")
    parser.add_argument("--threads", type=int, default=0, help="CPU threads for detection and CPU mode (default: auto).")
    parser.add_argument("--hotwords", default="", help="Comma-separated hotwords/phrases for context biasing (CPU mode).")
    parser.add_argument("--skip-existing", action="store_true", help="Skip files that already have a .txt output.")
    parser.add_argument("--list-packs", action="store_true", help="List TinyASR language packs and exit.")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    if args.list_packs:
        list_packs()
        return 0
    if not args.inputs:
        print("No input files. Drag audio/video files onto Transcribe.bat, or pass paths as arguments.")
        print("For the full interface, run Start TinyASR Studio.bat.")
        return 1
    if args.model and args.model not in model_store.PACKS:
        print(f"Unknown TinyASR pack '{args.model}'. Run with --list-packs to see available packs.")
        return 1
    formats = {f.strip().lower() for f in args.formats.split(",") if f.strip()}
    unknown = formats - {"txt", "srt", "vtt", "json"}
    if unknown:
        print(f"Unknown output format(s): {', '.join(sorted(unknown))}")
        return 1
    gpu = gpu_backend.gpu_info()
    if args.backend == "gpu" and not gpu["available"]:
        print(f"GPU backend unavailable: {gpu['reason'] or 'CUDA is not ready'}")
        return 1
    backend = "gpu" if (args.backend == "gpu" or (args.backend == "auto" and gpu["available"])) else "cpu"
    print(f"TinyASR | backend: {'GPU CUDA' if backend == 'gpu' else 'CPU'} | language: {args.language} | files: {len(collect_inputs(args.inputs))}")
    files = collect_inputs(args.inputs)
    if not files:
        print("Nothing to transcribe.")
        return 1
    if args.skip_existing:
        files = [
            f for f in files
            if not ((Path(args.output_dir) if args.output_dir else f.parent) / f.with_suffix(".txt").name).exists()
        ]
        if not files:
            print("All outputs already exist. Nothing to do.")
            return 0

    failures = 0
    total_started = time.time()
    for index, source in enumerate(files, 1):
        print(f"\n=== [{index}/{len(files)}] {source.name} ===")
        try:
            result = run_file(source, args, backend)
            language = result["language"]
            detected = result["detected"]
            extra = ""
            if detected and detected.get("probability"):
                extra = f" (detected, p={float(detected['probability']):.2f})"
            print(f"Language: {language}{extra} | {result['speed']}x realtime | {result['backend']}")
            for seg in result["segments"]:
                print(f"[{stamp(seg['start'], '.')} --> {stamp(seg['end'], '.')}] {seg['text']}")
            outputs = write_outputs(source, result, formats, args.output_dir, args.words)
            for out in outputs:
                print(f"  -> {out} ({human_size(out.stat().st_size)})")
        except Exception as exc:
            failures += 1
            print(f"FAILED: {source}: {exc}")

    elapsed = time.time() - total_started
    print(f"\nFinished {len(files) - failures}/{len(files)} file(s) in {elapsed:.1f}s")
    if failures:
        print(f"{failures} file(s) failed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
