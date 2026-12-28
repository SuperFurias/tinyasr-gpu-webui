import copy
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

import gpu_backend
import media_tools
import model_store
import translator

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
model_store.MODEL_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024 * 1024
app.json.sort_keys = False
app.json.ensure_ascii = False

JOBS = {}
JOBS_LOCK = threading.RLock()
PROCS = {}
MODEL_LOCK = threading.Lock()

LANGUAGE_OPTIONS = [
    ("it", "Italian"),
    ("en", "English"),
    ("ru", "Russian"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("pt", "Portuguese"),
    ("uk", "Ukrainian"),
    ("pl", "Polish"),
    ("nl", "Dutch"),
    ("ja", "Japanese"),
    ("zh", "Chinese"),
    ("ko", "Korean"),
    ("ar", "Arabic"),
    ("tr", "Turkish"),
    ("hi", "Hindi"),
]


def now():
    return datetime.now(timezone.utc).isoformat()


def new_job(kind, **fields):
    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "kind": kind,
        "status": "queued",
        "progress": 0.0,
        "message": "Queued",
        "error": None,
        "created_at": now(),
        "updated_at": now(),
    }
    job.update(fields)
    with JOBS_LOCK:
        JOBS[job_id] = job
    return job_id


def update_job(job_id, **fields):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job.update(fields)
        job["updated_at"] = now()


def update_active_job(job_id, **fields):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job or job.get("status") == "cancelled":
            return False
        job.update(fields)
        job["updated_at"] = now()
        return True


def get_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        return copy.deepcopy(job)


def public_job(job):
    if not job:
        return None
    job = copy.deepcopy(job)
    job.pop("proc", None)
    return job


def media_public(meta):
    if not meta:
        return None
    mid = meta["id"]
    out = dict(meta)
    out["kind"] = "video" if meta.get("has_video") else "audio"
    out["file_url"] = f"/api/media/{mid}/file"
    out["audio_url"] = f"/api/media/{mid}/audio"
    out["waveform_url"] = f"/api/media/{mid}/waveform"
    out["size_human"] = media_tools.human_size(meta.get("size_bytes"))
    return out


def error(message, code=400):
    return jsonify({"error": message}), code


def detect_media_language(media, packs=None, threads=0):
    packs = packs or model_store.downloaded_packs()
    bases = gpu_backend.base_candidates_for_packs(packs)
    if not bases:
        raise RuntimeError("No downloaded language packs.")
    wav = UPLOADS_DIR / media["id"] / "audio.wav"
    return gpu_backend.detect_language(wav, bases, threads)


def resolve_language_and_pack(language, preferred_pack=None, backend="cpu"):
    if not language:
        return None, None
    if backend == "gpu":
        gpu_pack, gpu_code = model_store.gpu_pack_for_language(language)
        if gpu_pack and model_store.is_pack_downloaded(gpu_pack):
            return gpu_pack, gpu_code
    order = []
    if preferred_pack and preferred_pack in model_store.PACKS:
        order.append(preferred_pack)
    for pack_id in model_store.downloaded_packs():
        if pack_id not in order:
            order.append(pack_id)
    for pack_id in order:
        code = model_store.resolve_language_code(language, pack_id)
        if code:
            return pack_id, code
    return None, None


def clock(seconds):
    ms = max(0, int(round(float(seconds) * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return h, m, s, ms


def stamp(seconds, sep=","):
    h, m, s, ms = clock(seconds)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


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


def append_piece(job_id, words, offset):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job or job.get("status") == "cancelled":
            return
        segs = job.setdefault("segments", [])
        ws = []
        for w in words:
            start = float(w.get("start", 0.0)) + offset
            end = float(w.get("end", 0.0)) + offset
            ws.append(
                {
                    "text": str(w.get("text", "")),
                    "start": round(max(0.0, start), 3),
                    "end": round(max(0.0, end), 3),
                    "join": bool(w.get("join", False)),
                }
            )
        if not ws:
            return
        text = words_to_text(ws).strip()
        if not text:
            return
        seg = {
            "id": len(segs),
            "start": ws[0]["start"],
            "end": ws[-1]["end"],
            "text": text,
            "words": ws,
        }
        segs.append(seg)
        job["partial_text"] = " ".join(s["text"] for s in segs[-2:])
        job["segment_count"] = len(segs)
        job["updated_at"] = now()


def run_model_job(job_id, pack):
    with MODEL_LOCK:
        try:
            update_job(job_id, status="running", message="Preparing model download…", progress=0.0)
            steps = []
            for key in ("vad", "para", "tinylid"):
                if not model_store.is_support_downloaded(key):
                    steps.append(("support", key, model_store.SUPPORT[key][1]))
            if not model_store.is_pack_downloaded(pack):
                steps.append(("pack", pack, f"{pack}.tzf.gz"))
            if not steps:
                update_job(job_id, status="done", progress=1.0, message="Model pack ready")
                return
            total = len(steps)
            for index, (kind, name, label) in enumerate(steps):
                update_job(
                    job_id,
                    progress=index / total,
                    message=f"Downloading {label}…",
                )

                def on_progress(done, total_bytes, index=index, label=label, total=total):
                    frac = (done / total_bytes) if total_bytes else 0.0
                    mb = done / 1048576
                    tot_mb = total_bytes / 1048576 if total_bytes else 0
                    if tot_mb:
                        msg = f"Downloading {label} ({mb:.1f} / {tot_mb:.1f} MB)"
                    else:
                        msg = f"Downloading {label} ({mb:.1f} MB)"
                    update_job(job_id, progress=(index + frac) / total, message=msg)

                if kind == "support":
                    model_store.download_support(name, on_progress)
                else:
                    model_store.download_pack(name, on_progress)
                update_job(job_id, progress=(index + 1) / total)
            update_job(job_id, status="done", progress=1.0, message="Model pack ready")
        except Exception as exc:
            update_job(job_id, status="error", error=str(exc), message=str(exc))


def run_gpu_job(job_id, media, pack, language, start, end):
    media_id = media["id"]
    offset = float(start) if start is not None else 0.0
    total_duration = float(end - start) if (start is not None and end is not None) else float(media["duration"])
    tmp_wav = None
    try:
        if not update_active_job(job_id, status="running", message="Preparing audio for GPU…", progress=0.03, indeterminate=True):
            return
        audio = UPLOADS_DIR / media_id / "audio.wav"
        if start is not None and end is not None:
            tmp_wav = UPLOADS_DIR / media_id / f"job-{job_id}.wav"
            gpu_backend.cut_wav_range(media_id, tmp_wav, start, end)
            input_wav = tmp_wav
        else:
            input_wav = audio
        if not model_store.is_pack_downloaded(pack):
            raise RuntimeError(f"Model pack '{pack}' is not downloaded")
        if not update_active_job(job_id, message="Running TinyASR on GPU (CUDA)…", progress=0.1, indeterminate=True):
            return
        payload, backend_label = gpu_backend.run_gpu(input_wav, model_store.pack_path(pack), language)
        with JOBS_LOCK:
            current = JOBS.get(job_id)
            if current and current.get("status") == "cancelled":
                return
        segments = gpu_backend.build_segments(payload, offset, total_duration)
        elapsed = float(payload.get("elapsed_s") or payload.get("processing_s") or 0.0)
        duration = float(payload.get("duration_s") or total_duration)
        speed = (duration / elapsed) if elapsed > 0 else 0.0
        partial = " ".join(s["text"] for s in segments[-2:])
        update_active_job(
            job_id,
            status="done",
            progress=1.0,
            indeterminate=False,
            language=language,
            backend=backend_label,
            segments=segments,
            segment_count=len(segments),
            partial_text=partial,
            elapsed=round(elapsed, 3),
            speed=round(speed, 1),
            message=f"Done · {speed:.1f}× realtime (GPU)",
        )
    except Exception as exc:
        with JOBS_LOCK:
            current = JOBS.get(job_id)
            if current and current.get("status") == "cancelled":
                return
        update_active_job(job_id, status="error", error=str(exc), message=str(exc), indeterminate=False)
    finally:
        if tmp_wav:
            try:
                tmp_wav.unlink()
            except OSError:
                pass


def run_transcribe_job(
    job_id,
    media,
    pack,
    language,
    beam,
    threads,
    start,
    end,
    context,
    backend="cpu",
):
    if backend == "gpu":
        run_gpu_job(job_id, media, pack, language, start, end)
        return
    media_id = media["id"]
    f32_path = UPLOADS_DIR / media_id / f"job-{job_id}.f32"
    offset = float(start) if start is not None else 0.0
    total_duration = float(end - start) if (start is not None and end is not None) else float(media["duration"])
    try:
        if not update_active_job(job_id, status="running", message="Preparing audio for TinyASR…", progress=0.0, backend="CPU", indeterminate=False):
            return
        media_tools.make_raw_f32(media_id, f32_path, start, end)

        model_path = model_store.pack_path(pack)
        vad_path = model_store.support_path("vad")
        para_path = model_store.support_path("para")
        tinylid_path = model_store.support_path("tinylid")

        cmd = [
            str(media_tools.TINYASR_CLI),
            "--mode",
            "transcribe",
            "--pcm",
            str(f32_path),
            "--model",
            str(model_path),
            "--vad",
            str(vad_path),
            "--lang",
            language,
            "--beam",
            str(beam),
            "--threads",
            str(threads),
            "--total-duration",
            f"{total_duration:.3f}",
        ]
        if para_path.exists():
            cmd += ["--para", str(para_path)]
        if tinylid_path.exists():
            cmd += ["--tinylid", str(tinylid_path)]
        for flag, key in (
            ("--context-title", "context_title"),
            ("--context-description", "context_description"),
            ("--context-caption", "context_caption"),
        ):
            value = (context.get(key) or "").strip()
            if value:
                cmd += [flag, value]
        if context.get("hotwords"):
            cmd += ["--hotwords", context["hotwords"]]
        if context.get("context_score") is not None:
            cmd += ["--context-score", str(context["context_score"])]

        if not update_active_job(job_id, status="running", message="Transcribing…", progress=0.01):
            return
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=media_tools.CREATE_NO_WINDOW,
        )
        with JOBS_LOCK:
            PROCS[job_id] = proc
            cancelled = (JOBS.get(job_id) or {}).get("status") == "cancelled"
        if cancelled:
            try:
                proc.terminate()
            except Exception:
                pass

        non_json = []
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                non_json.append(line)
                continue
            kind = event.get("type")
            if kind == "start":
                fields = {
                    "language": event.get("language"),
                    "auto": event.get("auto"),
                    "duration": event.get("duration"),
                }
                if event.get("warning"):
                    fields["warning"] = event.get("warning")
                if event.get("detected") is not None:
                    fields["detected"] = event.get("detected")
                update_active_job(job_id, **fields)
            elif kind == "progress":
                frac = float(event.get("fraction") or 0.0)
                update_active_job(
                    job_id,
                    progress=max(0.0, min(0.99, frac if frac < 1.0 else 0.99)),
                    position=event.get("position"),
                    message=f"Transcribing… {int(round(max(0.0, min(1.0, frac)) * 100))}%",
                )
            elif kind == "piece":
                append_piece(job_id, event.get("words") or [], offset)
            elif kind == "done":
                update_active_job(
                    job_id,
                    status="done",
                    progress=1.0,
                    indeterminate=False,
                    language=event.get("language"),
                    elapsed=event.get("elapsed"),
                    speed=event.get("speed"),
                    message=f"Done · {event.get('speed', 0):.1f}× realtime (CPU)",
                )
            elif kind == "error":
                update_active_job(
                    job_id,
                    status="error",
                    indeterminate=False,
                    error=event.get("message") or "TinyASR error",
                    message=event.get("message") or "TinyASR error",
                )
        returncode = proc.wait()
        with JOBS_LOCK:
            current = JOBS.get(job_id)
            status = current.get("status") if current else None
        if status == "cancelled":
            return
        if returncode != 0 and status != "error":
            tail = " | ".join(non_json[-4:]) if non_json else f"tinyasr-cli exited with code {returncode}"
            update_active_job(job_id, status="error", error=tail[:800], message=tail[:800])
        elif status == "running":
            update_active_job(job_id, status="done", progress=1.0, message="Done")
    except Exception as exc:
        update_active_job(job_id, status="error", indeterminate=False, error=str(exc), message=str(exc))
    finally:
        try:
            f32_path.unlink()
        except OSError:
            pass
        with JOBS_LOCK:
            PROCS.pop(job_id, None)


@app.get("/")
def index():
    return send_from_directory(str(WEB_DIR), "index.html")


@app.get("/api/health")
def health():
    status = model_store.status()
    gpu = gpu_backend.gpu_info()
    return jsonify(
        {
            "ok": True,
            "tinyasr_cli": str(media_tools.TINYASR_CLI),
            "cli_exists": media_tools.TINYASR_CLI.exists(),
            "gpu_cli_exists": gpu_backend.GPU_CLI.exists(),
            "gpu_available": gpu["available"],
            "gpu_name": gpu["name"],
            "gpu_reason": gpu["reason"],
            "models_ready": status["ready"],
            "downloaded_packs": model_store.downloaded_packs(),
            "translation_languages": LANGUAGE_OPTIONS,
        }
    )


@app.get("/api/models")
def models_list():
    return jsonify(model_store.status())


@app.post("/api/models/download")
def models_download():
    data = request.get_json(silent=True) or {}
    pack = (data.get("pack") or "").strip()
    if pack not in model_store.PACKS:
        return error("Unknown model pack.")
    job_id = new_job(
        "model",
        pack=pack,
        label=model_store.pack_label(pack),
        message="Queued",
        progress=0.0,
    )
    threading.Thread(target=run_model_job, args=(job_id, pack), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.get("/api/media")
def media_list():
    return jsonify([media_public(m) for m in media_tools.list_media()])


@app.post("/api/upload")
def upload():
    if "file" not in request.files:
        return error("No file uploaded.")
    file = request.files["file"]
    if not file.filename:
        return error("Empty filename.")
    media_id = uuid.uuid4().hex[:12]
    mdir = UPLOADS_DIR / media_id
    mdir.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename).suffix.lower()
    ext = re.sub(r"[^.a-z0-9]", "", ext)[:12] or ".bin"
    original = mdir / f"original{ext}"
    try:
        file.save(str(original))
        meta = media_tools.prepare_media(media_id, original, media_tools.slugify_filename(file.filename))
        return jsonify(media_public(meta))
    except Exception as exc:
        shutil.rmtree(mdir, ignore_errors=True)
        return error(str(exc), 400)


@app.get("/api/media/<media_id>")
def media_get(media_id):
    meta = media_tools.load_meta(media_id)
    if not meta:
        return error("Media not found.", 404)
    return jsonify(media_public(meta))


@app.get("/api/media/<media_id>/file")
def media_file(media_id):
    meta = media_tools.load_meta(media_id)
    src = media_tools.original_path(media_id)
    if not meta or not src:
        return error("Media not found.", 404)
    as_attachment = request.args.get("download") == "1"
    return send_file(
        str(src),
        conditional=True,
        as_attachment=as_attachment,
        download_name=meta.get("name") if as_attachment else None,
    )


@app.get("/api/media/<media_id>/audio")
def media_audio(media_id):
    audio = UPLOADS_DIR / media_id / "audio.wav"
    if not audio.exists():
        return error("Audio track not found.", 404)
    return send_file(str(audio), mimetype="audio/wav", conditional=True)


@app.get("/api/media/<media_id>/waveform")
def media_waveform(media_id):
    peaks = UPLOADS_DIR / media_id / "peaks.json"
    if not peaks.exists():
        return error("Waveform not found.", 404)
    return Response(peaks.read_text(encoding="utf-8"), mimetype="application/json")


@app.delete("/api/media/<media_id>")
def media_delete(media_id):
    if not media_tools.load_meta(media_id):
        return error("Media not found.", 404)
    media_tools.delete_media(media_id)
    return jsonify({"ok": True})


@app.post("/api/detect")
def detect():
    data = request.get_json(silent=True) or {}
    media_id = data.get("media_id")
    media = media_tools.load_meta(media_id) if media_id else None
    if not media:
        return error("Media not found.")
    if not model_store.is_support_downloaded("tinylid"):
        return error("Language ID model is missing. Download a model pack first.")
    packs = data.get("packs") or model_store.downloaded_packs()
    try:
        threads = int(data.get("threads") or 0)
    except (TypeError, ValueError):
        threads = 0
    try:
        result = detect_media_language(media, packs, threads)
        result["packs"] = packs
        return jsonify(result)
    except Exception as exc:
        return error(str(exc), 500)


@app.post("/api/transcribe")
def transcribe():
    data = request.get_json(silent=True) or {}
    media_id = data.get("media_id")
    media = media_tools.load_meta(media_id) if media_id else None
    if not media:
        return error("Media not found.")
    raw_backend = (data.get("backend") or "auto").lower()
    gpu = gpu_backend.gpu_info()
    if raw_backend == "auto":
        backend = "gpu" if gpu["available"] else "cpu"
    elif raw_backend in ("gpu", "cpu"):
        backend = raw_backend
    else:
        return error("Unknown backend. Use gpu or cpu.")
    if backend == "gpu" and not gpu["available"]:
        return error(f"GPU backend unavailable: {gpu['reason'] or 'CUDA is not ready'}")
    try:
        beam = max(1, min(8, int(data.get("beam") or 4)))
        threads = max(0, min(64, int(data.get("threads") or 0)))
    except (TypeError, ValueError):
        return error("Invalid beam or thread count.")
    requested_language = (data.get("language") or "auto").strip() or "auto"
    requested_pack = (data.get("pack") or "").strip()
    detected = None
    if requested_language == "auto":
        try:
            detection = detect_media_language(media, model_store.downloaded_packs(), threads)
        except Exception as exc:
            return error(f"Language detection failed: {exc}. Choose a language manually.")
        if not detection.get("language"):
            return error("No speech was detected in the first 30 seconds. Choose a language manually.")
        detected = detection
        pack, language = resolve_language_and_pack(detection["language"], requested_pack, backend)
    else:
        pack, language = resolve_language_and_pack(requested_language, requested_pack, backend)
    if not pack or not language:
        return error(f"No downloaded TinyASR pack contains the language '{requested_language}'.")
    if not model_store.is_pack_downloaded(pack):
        return error(f"Model pack '{pack}' is not downloaded yet.")
    warning = None
    if backend == "gpu":
        gpu_pack, _ = model_store.gpu_pack_for_language(language)
        if gpu_pack and gpu_pack != pack:
            backend = "cpu"
            warning = f"{gpu_pack} pack not downloaded; used CPU"
    for key in ("vad", "para", "tinylid"):
        if not model_store.is_support_downloaded(key):
            return error("Model support files are missing. Download the pack again.")
    start = data.get("start")
    end = data.get("end")
    if start is not None or end is not None:
        try:
            start = max(0.0, float(start))
            end = min(float(media["duration"]), float(end))
        except (TypeError, ValueError):
            return error("Invalid selection range.")
        if start is None or end is None or end - start < 0.05:
            return error("Selection range is too short.")
    context = {
        "context_title": data.get("context_title") or "",
        "context_description": data.get("context_description") or "",
        "context_caption": data.get("context_caption") or "",
        "hotwords": data.get("hotwords") or "",
        "context_score": data.get("context_score"),
    }
    job_id = new_job(
        "transcribe",
        media_id=media_id,
        media_name=media.get("name"),
        pack=pack,
        language=language,
        backend=backend,
        backend_requested=raw_backend,
        warning=warning,
        beam=beam,
        threads=threads,
        range={"start": round(start, 3), "end": round(end, 3)} if start is not None else None,
        segments=[],
        segment_count=0,
        partial_text="",
        detected=detected,
        indeterminate=False,
        elapsed=None,
        speed=None,
        duration=float(media["duration"]),
    )
    threading.Thread(
        target=run_transcribe_job,
        args=(job_id, media, pack, language, beam, threads, start, end, context, backend),
        daemon=True,
    ).start()
    return jsonify({"job_id": job_id})


@app.get("/api/jobs/<job_id>")
def job_get(job_id):
    job = get_job(job_id)
    if not job:
        return error("Job not found.", 404)
    return jsonify(public_job(job))


@app.post("/api/jobs/<job_id>/cancel")
def job_cancel(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return error("Job not found.", 404)
        if job.get("status") in ("done", "error", "cancelled"):
            return jsonify({"ok": True, "status": job.get("status")})
        job["status"] = "cancelled"
        job["message"] = "Cancelled"
        job["indeterminate"] = False
        proc = PROCS.get(job_id)
    if proc:
        try:
            proc.terminate()
        except Exception:
            pass
    return jsonify({"ok": True})


@app.post("/api/translate")
def translate():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    target = (data.get("target") or "it").strip()
    source = (data.get("source") or "auto").strip() or "auto"
    if not text:
        return error("Nothing to translate.")
    try:
        result = translator.translate_text(text, target=target, source=source)
        return jsonify(result)
    except Exception as exc:
        return error(str(exc), 502)


@app.post("/api/cut")
def cut():
    data = request.get_json(silent=True) or {}
    media_id = data.get("media_id")
    media = media_tools.load_meta(media_id) if media_id else None
    if not media:
        return error("Media not found.")
    mode = (data.get("mode") or "audio").lower()
    if mode not in ("audio", "video"):
        return error("Mode must be audio or video.")
    try:
        start = float(data.get("start"))
        end = float(data.get("end"))
    except (TypeError, ValueError):
        return error("Select a valid audio range first.")
    if end - start < 0.05:
        return error("Selection range is too short.")
    try:
        out = media_tools.cut_media(media_id, start, end, mode=mode)
    except Exception as exc:
        return error(str(exc), 500)
    rel = out.relative_to(UPLOADS_DIR).as_posix()
    return jsonify(
        {
            "url": f"/api/files/{rel}",
            "filename": out.name,
            "mode": mode,
            "size_bytes": out.stat().st_size,
            "size_human": media_tools.human_size(out.stat().st_size),
            "start": round(start, 3),
            "end": round(end, 3),
        }
    )


@app.get("/api/jobs/<job_id>/export")
def export_job(job_id):
    job = get_job(job_id)
    if not job or job.get("kind") != "transcribe":
        return error("Transcript not found.", 404)
    fmt = (request.args.get("format") or "txt").lower()
    if fmt not in ("txt", "srt", "vtt", "json"):
        return error("Unknown export format.")
    segments = job.get("segments") or []
    selected = request.args.get("segments")
    if selected:
        try:
            wanted = {int(x) for x in selected.split(",") if x.strip() != ""}
            segments = [s for s in segments if s["id"] in wanted]
        except ValueError:
            return error("Invalid segment selection.")
    if fmt == "txt":
        body = "\n".join(s["text"] for s in segments)
        body = body + ("\n" if body else "")
        mimetype = "text/plain; charset=utf-8"
    elif fmt == "srt":
        lines = []
        for i, seg in enumerate(segments, 1):
            lines.append(str(i))
            lines.append(f"{stamp(seg['start'])} --> {stamp(seg['end'])}")
            lines.append(seg["text"])
            lines.append("")
        body = "\n".join(lines)
        mimetype = "application/x-subrip; charset=utf-8"
    elif fmt == "vtt":
        lines = ["WEBVTT", ""]
        for i, seg in enumerate(segments, 1):
            lines.append(str(i))
            lines.append(f"{stamp(seg['start'], '.')} --> {stamp(seg['end'], '.')}")
            lines.append(seg["text"])
            lines.append("")
        body = "\n".join(lines)
        mimetype = "text/vtt; charset=utf-8"
    else:
        payload = {
            "media_id": job.get("media_id"),
            "media_name": job.get("media_name"),
            "language": job.get("language"),
            "pack": job.get("pack"),
            "range": job.get("range"),
            "segments": segments,
        }
        body = json.dumps(payload, ensure_ascii=False, indent=2)
        mimetype = "application/json; charset=utf-8"
    base = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(job.get("media_name") or "transcript").stem).strip() or "transcript"
    filename = f"{base}.{fmt}"
    return Response(
        body,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/files/<path:rel>")
def serve_file(rel):
    root = UPLOADS_DIR.resolve()
    try:
        target = (UPLOADS_DIR / rel).resolve()
        target.relative_to(root)
    except Exception:
        return error("File not found.", 404)
    if not target.exists() or not target.is_file():
        return error("File not found.", 404)
    return send_file(str(target), conditional=True, as_attachment=request.args.get("download") == "1")


@app.errorhandler(413)
def too_large(_exc):
    return error("File is too large (limit 4 GB).", 413)


@app.errorhandler(404)
def not_found(_exc):
    if request.path.startswith("/api/"):
        return error("Not found.", 404)
    return send_from_directory(str(WEB_DIR), "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("STT_PORT", "8765"))
    print(f"TinyASR Studio: http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False, use_reloader=False)
