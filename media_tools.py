import json
import math
import re
import shutil
import subprocess
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent
BIN_DIR = BASE_DIR / "bin"
FFMPEG = BIN_DIR / "ffmpeg.exe"
FFPROBE = BIN_DIR / "ffprobe.exe"
TINYASR_CLI = BIN_DIR / "tinyasr-cli.exe"
UPLOADS_DIR = BASE_DIR / "uploads"
MODEL_DIR = BASE_DIR / "models" / "tinyasr"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_cmd(cmd, timeout=300):
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
        timeout=timeout,
    )
    return proc


def media_dir(media_id):
    return UPLOADS_DIR / media_id


def probe(path):
    proc = run_cmd(
        [
            str(FFPROBE),
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate,format_name:stream=index,codec_type,codec_name,width,height,sample_rate,channels:stream_disposition=attached_pic",
            "-of",
            "json",
            str(path),
        ],
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr.strip()[:400]}")
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    video_streams = [
        s
        for s in streams
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
    ]
    has_video = bool(video_streams)
    width = video_streams[0].get("width") if video_streams else None
    height = video_streams[0].get("height") if video_streams else None
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = None
    try:
        duration = float(fmt.get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {
        "duration": duration,
        "size": int(fmt.get("size") or path.stat().st_size),
        "bit_rate": fmt.get("bit_rate"),
        "format_name": fmt.get("format_name"),
        "has_audio": has_audio,
        "has_video": has_video,
        "width": width,
        "height": height,
        "video_codec": video_streams[0].get("codec_name") if video_streams else None,
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "sample_rate": audio_stream.get("sample_rate") if audio_stream else None,
        "channels": audio_stream.get("channels") if audio_stream else None,
    }


def extract_audio(original_path, audio_path):
    proc = run_cmd(
        [
            str(FFMPEG),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(original_path),
            "-vn",
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(audio_path),
        ],
        timeout=1800,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg audio extraction failed: {proc.stderr.strip()[:400]}")


def wav_info(wav_path):
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return {
            "duration": frames / rate if rate else 0.0,
            "sample_rate": rate,
            "channels": wf.getnchannels(),
        }


def compute_peaks(wav_path, buckets=3000):
    with wave.open(str(wav_path), "rb") as wf:
        rate = wf.getframerate()
        channels = wf.getnchannels()
        frames = wf.getnframes()
        raw = wf.readframes(frames)
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    n = len(samples)
    if n == 0:
        return []
    buckets = max(200, min(int(buckets), n))
    edges = np.linspace(0, n, buckets + 1, dtype=np.int64)
    peaks = np.zeros(buckets, dtype=np.float32)
    for i in range(buckets):
        a, b = edges[i], edges[i + 1]
        if b > a:
            peaks[i] = float(np.max(np.abs(samples[a:b])))
    peak = float(np.max(peaks)) if peaks.size else 0.0
    if peak > 0:
        peaks = peaks / peak
    return [round(float(v), 4) for v in peaks]


def prepare_media(media_id, original_path, display_name):
    mdir = media_dir(media_id)
    mdir.mkdir(parents=True, exist_ok=True)
    info = probe(original_path)
    if not info["has_audio"]:
        raise RuntimeError("No audio stream found in this file.")
    audio_path = mdir / "audio.wav"
    extract_audio(original_path, audio_path)
    wav = wav_info(audio_path)
    duration = info["duration"] or wav["duration"]
    if not duration or duration <= 0:
        raise RuntimeError("Could not determine media duration.")
    peaks = compute_peaks(audio_path)
    meta = {
        "id": media_id,
        "name": display_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "duration": round(float(duration), 3),
        "size_bytes": info["size"],
        "format_name": info["format_name"],
        "has_video": info["has_video"],
        "has_audio": info["has_audio"],
        "width": info["width"],
        "height": info["height"],
        "video_codec": info["video_codec"],
        "audio_codec": info["audio_codec"],
        "sample_rate": wav["sample_rate"],
        "peaks_count": len(peaks),
    }
    (mdir / "peaks.json").write_text(json.dumps(peaks), encoding="utf-8")
    (mdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def load_meta(media_id):
    p = media_dir(media_id) / "meta.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def list_media():
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for d in UPLOADS_DIR.iterdir():
        if not d.is_dir():
            continue
        p = d / "meta.json"
        if p.exists():
            try:
                items.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                pass
    items.sort(key=lambda m: m.get("created_at") or "", reverse=True)
    return items


def original_path(media_id):
    mdir = media_dir(media_id)
    for candidate in mdir.glob("original.*"):
        return candidate
    return None


def delete_media(media_id):
    mdir = media_dir(media_id)
    if mdir.exists():
        shutil.rmtree(mdir, ignore_errors=True)


def make_raw_f32(media_id, out_path, start=None, end=None):
    audio = media_dir(media_id) / "audio.wav"
    if not audio.exists():
        raise RuntimeError("Audio track is not prepared for this media.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio)]
    if start is not None and end is not None:
        duration = max(0.01, float(end) - float(start))
        cmd += ["-ss", f"{float(start):.3f}", "-t", f"{duration:.3f}"]
    cmd += ["-ac", "1", "-ar", "16000", "-f", "f32le", str(out_path)]
    proc = run_cmd(cmd, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg raw audio failed: {proc.stderr.strip()[:400]}")
    return out_path


def cut_media(media_id, start, end, mode="audio"):
    meta = load_meta(media_id)
    if not meta:
        raise RuntimeError("Media not found.")
    src = original_path(media_id)
    if not src:
        raise RuntimeError("Original file not found.")
    duration = float(meta["duration"])
    start = max(0.0, min(float(start), duration))
    end = max(start + 0.01, min(float(end), duration))
    clips_dir = media_dir(media_id) / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    if mode == "video":
        if not meta.get("has_video"):
            raise RuntimeError("This file has no video stream.")
        out = clips_dir / f"clip-{start:.2f}-{end:.2f}-{token}.mp4"
        cmd = [
            str(FFMPEG),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{end - start:.3f}",
            "-i",
            str(src),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out),
        ]
    else:
        out = clips_dir / f"clip-{start:.2f}-{end:.2f}-{token}.mp3"
        cmd = [
            str(FFMPEG),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{end - start:.3f}",
            "-i",
            str(src),
            "-vn",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(out),
        ]
    proc = run_cmd(cmd, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg cut failed: {proc.stderr.strip()[:400]}")
    return out


def slugify_filename(name, default="media"):
    name = Path(name or "").name
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" ._")
    if not name:
        name = default
    return name[:120]


def human_size(num):
    if num is None:
        return ""
    num = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} GB"
