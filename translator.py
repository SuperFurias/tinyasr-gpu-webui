import json
import urllib.parse

import requests

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"


def _split_text(text, limit=3500):
    text = text or ""
    if len(text) <= limit:
        return [text] if text else []
    parts = []
    current = ""
    for paragraph in text.split("\n"):
        if len(paragraph) > limit:
            if current:
                parts.append(current)
                current = ""
            start = 0
            while start < len(paragraph):
                parts.append(paragraph[start : start + limit])
                start += limit
            continue
        if current and len(current) + len(paragraph) + 1 > limit:
            parts.append(current)
            current = paragraph
        else:
            current = paragraph if not current else current + "\n" + paragraph
    if current:
        parts.append(current)
    return parts


def translate_text(text, target="it", source="auto"):
    text = (text or "").strip()
    if not text:
        return {"text": "", "source": source, "target": target}
    if not target:
        raise RuntimeError("No target language selected.")
    chunks = _split_text(text)
    out_parts = []
    detected = source
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 TinyASR-Studio"})
    for chunk in chunks:
        params = {
            "client": "gtx",
            "sl": source or "auto",
            "tl": target,
            "dt": "t",
            "q": chunk,
        }
        try:
            response = session.get(
                GOOGLE_URL,
                params=params,
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            raise RuntimeError(f"Online translation failed: {exc}") from exc
        segments = data[0] if data and isinstance(data, list) and data[0] else []
        translated = "".join(seg[0] for seg in segments if seg and seg[0])
        out_parts.append(translated)
        if source in (None, "", "auto") and len(data) > 2 and isinstance(data[2], str):
            detected = data[2]
    return {
        "text": "\n".join(out_parts),
        "source": detected,
        "target": target,
    }
