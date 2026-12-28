import json
import os
import re
import shutil
import subprocess
import uuid
from functools import lru_cache
from pathlib import Path

import media_tools
import model_store

GPU_CLI = media_tools.BIN_DIR / "tinyasr-gpu.exe"
CREATE_NO_WINDOW = media_tools.CREATE_NO_WINDOW
CUDA_ROOT = Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA")


def _cuda_bin_dirs():
    dirs = []
    env_path = os.environ.get("CUDA_PATH")
    if env_path:
        dirs.append(Path(env_path) / "bin")
    if CUDA_ROOT.exists():
        for version_dir in sorted(CUDA_ROOT.glob("v12*"), reverse=True):
            dirs.append(version_dir / "bin")
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry and "cuda" in entry.lower():
            dirs.append(Path(entry))
    dirs.append(Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin"))
    unique = []
    for directory in dirs:
        text = str(directory)
        if text not in unique:
            unique.append(text)
    return [Path(d) for d in unique]


def cuda_env():
    env = os.environ.copy()
    dirs = [str(d) for d in _cuda_bin_dirs() if d.exists()]
    env["PATH"] = os.pathsep.join(dirs + [env.get("PATH", "")])
    for directory in dirs:
        if (Path(directory) / "nvcc.exe").exists():
            env["CUDA_PATH"] = str(Path(directory).parent)
            break
    return env


@lru_cache(maxsize=1)
def gpu_info():
    if not GPU_CLI.exists():
        return {"available": False, "name": None, "reason": "tinyasr-gpu.exe is not built"}
    dirs = _cuda_bin_dirs()
    if not any((d / "nvrtc64_120_0.dll").exists() and (d / "cublas64_12.dll").exists() for d in dirs):
        return {"available": False, "name": None, "reason": "CUDA 12 NVRTC and cuBLAS DLLs were not found"}
    smi = shutil.which("nvidia-smi") or r"C:\Windows\System32\nvidia-smi.exe"
    if not Path(smi).exists():
        return {"available": False, "name": None, "reason": "nvidia-smi was not found"}
    try:
        proc = subprocess.run(
            [smi, "--query-gpu=name,compute_cap", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return {"available": False, "name": None, "reason": f"nvidia-smi failed: {exc}"}
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"available": False, "name": None, "reason": "no NVIDIA GPU was detected"}
    line = proc.stdout.strip().splitlines()[0]
    parts = [p.strip() for p in line.split(",")]
    name = parts[0]
    if len(parts) > 1:
        try:
            major, minor = parts[1].split(".")
            if (int(major), int(minor)) < (7, 5):
                return {"available": False, "name": name, "reason": "GPU compute capability is below 7.5"}
        except ValueError:
            pass
    return {"available": True, "name": name, "reason": None}


def _norm_token(text):
    return re.sub(r"[^\w]", "", text, flags=re.UNICODE).lower()


def _align_words(text, words, offset, join_all):
    tokens = re.findall(r"\S+", text or "")
    if not words:
        return []
    if not tokens:
        return []
    aligned = []
    if len(tokens) == len(words):
        chosen = tokens
    else:
        whole = _norm_token(text)
        joined = _norm_token("".join(str(word.get("text", "")) for word in words))
        if (join_all or len(tokens) == 1) and whole and joined == whole:
            chosen = [str(word.get("text", "")) for word in words]
        else:
            chosen = []
            cursor = 0
            for word in words:
                target = _norm_token(str(word.get("text", "")))
                found = None
                for idx in range(cursor, len(tokens)):
                    if _norm_token(tokens[idx]) == target and target:
                        found = idx
                        break
                if found is None:
                    chosen.append(str(word.get("text", "")))
                else:
                    chosen.append(tokens[found])
                    cursor = found + 1
            if cursor != len(tokens):
                return []
    for word, token in zip(words, chosen):
        start = max(0.0, float(word.get("start", 0.0)) + offset)
        end = max(start, float(word.get("end", 0.0)) + offset)
        aligned.append({"text": token, "start": round(start, 3), "end": round(end, 3), "join": bool(join_all)})
    return aligned


def build_segments(payload, offset=0.0, duration=None):
    offset = float(offset or 0.0)
    total_duration = float(payload.get("duration_s") or duration or 0.0)
    timed = payload.get("timed_segments") or []
    words = sorted(payload.get("words") or [], key=lambda w: float(w.get("start", 0.0)))
    segments = []

    if timed:
        cursor = 0
        for item in timed:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            seg_start = float(item.get("start", 0.0))
            seg_end = float(item.get("end", seg_start))
            while cursor < len(words) and float(words[cursor].get("end", 0.0)) <= seg_start + 0.03:
                cursor += 1
            seg_words = []
            while cursor < len(words) and float(words[cursor].get("start", 0.0)) < seg_end + 0.05:
                seg_words.append(words[cursor])
                cursor += 1
            join_all = " " not in text and len(seg_words) > 1
            aligned = _align_words(text, seg_words, offset, join_all)
            start = max(0.0, seg_start + offset)
            end = max(start, seg_end + offset)
            segments.append(
                {
                    "id": len(segments),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "text": text,
                    "words": aligned,
                }
            )
    elif words:
        current = []
        current_start = None
        for word in words:
            start = float(word.get("start", 0.0))
            end = float(word.get("end", start))
            if current and start - float(current[-1].get("end", start)) > 0.9:
                text = " ".join(str(w.get("text", "")) for w in current).strip()
                segments.append(
                    {
                        "id": len(segments),
                        "start": round(max(0.0, current_start + offset), 3),
                        "end": round(max(0.0, float(current[-1].get("end", 0.0)) + offset), 3),
                        "text": text,
                        "words": [
                            {
                                "text": str(w.get("text", "")),
                                "start": round(max(0.0, float(w.get("start", 0.0)) + offset), 3),
                                "end": round(max(0.0, float(w.get("end", 0.0)) + offset), 3),
                                "join": False,
                            }
                            for w in current
                        ],
                    }
                )
                current = []
            if not current:
                current_start = start
            current.append(word)
        if current:
            text = " ".join(str(w.get("text", "")) for w in current).strip()
            segments.append(
                {
                    "id": len(segments),
                    "start": round(max(0.0, current_start + offset), 3),
                    "end": round(max(0.0, float(current[-1].get("end", 0.0)) + offset), 3),
                    "text": text,
                    "words": [
                        {
                            "text": str(w.get("text", "")),
                            "start": round(max(0.0, float(w.get("start", 0.0)) + offset), 3),
                            "end": round(max(0.0, float(w.get("end", 0.0)) + offset), 3),
                            "join": False,
                        }
                        for w in current
                    ],
                }
            )
    else:
        text = str(payload.get("text", "")).strip()
        if text:
            segments.append(
                {
                    "id": 0,
                    "start": round(offset, 3),
                    "end": round(offset + total_duration, 3),
                    "text": text,
                    "words": [],
                }
            )
    return segments


def run_gpu(input_wav, model_path, language, timeout=3600):
    if not GPU_CLI.exists():
        raise RuntimeError("tinyasr-gpu.exe is not built or missing")
    info = gpu_info()
    if not info["available"]:
        raise RuntimeError(info["reason"] or "CUDA backend is unavailable")
    cmd = [
        str(GPU_CLI),
        "--backend",
        "cuda",
        "--lang",
        language,
        "--model",
        str(model_path),
        "--improve",
        "--jsonl",
        str(input_wav),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=cuda_env(),
        cwd=str(media_tools.BASE_DIR),
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "tinyasr-gpu failed").strip()[:800])
    payload = None
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            candidate = json.loads(line)
        except Exception:
            continue
        if isinstance(candidate, dict) and "text" in candidate:
            payload = candidate
    if payload is None:
        raise RuntimeError("tinyasr-gpu returned no transcript")
    backend = str(payload.get("backend") or "")
    if "CUDA" not in backend.upper() and "GPU" not in backend.upper():
        raise RuntimeError(f"GPU backend did not run on CUDA: {backend or 'unknown backend'}")
    return payload, backend


def cut_wav_range(media_id, out_path, start, end):
    audio = media_tools.media_dir(media_id) / "audio.wav"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.01, float(end) - float(start))
    cmd = [
        str(media_tools.FFMPEG),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(audio),
        "-ss",
        f"{float(start):.3f}",
        "-t",
        f"{duration:.3f}",
        "-c:a",
        "pcm_s16le",
        str(out_path),
    ]
    proc = media_tools.run_cmd(cmd, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg range cut failed: {proc.stderr.strip()[:300]}")
    return out_path


def detect_language(wav_path, base_candidates, threads=0):
    tinylid = model_store.support_path("tinylid")
    vad = model_store.support_path("vad")
    if not tinylid.exists() or not vad.exists():
        raise RuntimeError("Language ID or VAD model is missing")
    tmp = wav_path.with_name(f"detect-{uuid.uuid4().hex[:8]}.f32")
    try:
        proc = media_tools.run_cmd(
            [
                str(media_tools.FFMPEG),
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(wav_path),
                "-t",
                "30",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                str(tmp),
            ],
            timeout=120,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg detect audio failed: {proc.stderr.strip()[:300]}")
        cmd = [
            str(media_tools.TINYASR_CLI),
            "--mode",
            "detect",
            "--pcm",
            str(tmp),
            "--tinylid",
            str(tinylid),
            "--vad",
            str(vad),
            "--candidates",
            ",".join(base_candidates),
            "--threads",
            str(threads),
        ]
        run = media_tools.run_cmd(cmd, timeout=180)
        for line in (run.stdout or "").splitlines():
            try:
                event = json.loads(line)
            except Exception:
                continue
            if event.get("type") == "detect":
                return event
        raise RuntimeError((run.stderr or run.stdout or "language detection failed").strip()[:400])
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def base_candidates_for_packs(pack_ids):
    codes = []
    for pack_id in pack_ids:
        for code in model_store.PACKS.get(pack_id, ([], 0))[0]:
            base = code.split("-")[0].split("_")[0]
            if base not in codes:
                codes.append(base)
    return codes
