import gzip
import json
import shutil
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models" / "tinyasr"
HF_BASE = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/main/models"

LANGUAGE_NAMES = {
    "af": "Afrikaans",
    "am": "Amharic",
    "ar": "Arabic",
    "as": "Assamese",
    "az": "Azerbaijani",
    "ba": "Bashkir",
    "be": "Belarusian",
    "bg": "Bulgarian",
    "bn": "Bengali",
    "bs": "Bosnian",
    "cs": "Czech",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "et": "Estonian",
    "fa": "Persian",
    "fi": "Finnish",
    "fr": "French",
    "gu": "Gujarati",
    "he": "Hebrew",
    "hi": "Hindi",
    "hr": "Croatian",
    "hu": "Hungarian",
    "hy": "Armenian",
    "id": "Indonesian",
    "is": "Icelandic",
    "it": "Italian",
    "ja": "Japanese",
    "ka": "Georgian",
    "kk": "Kazakh",
    "km": "Khmer",
    "kn": "Kannada",
    "ko": "Korean",
    "ku": "Kurdish",
    "ky": "Kyrgyz",
    "lo": "Lao",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "mk": "Macedonian",
    "ml": "Malayalam",
    "mn": "Mongolian",
    "mr": "Marathi",
    "ms": "Malay",
    "my": "Burmese",
    "nl": "Dutch",
    "no": "Norwegian",
    "or": "Odia",
    "pa": "Punjabi",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "si": "Sinhala",
    "sk": "Slovak",
    "sl": "Slovenian",
    "sq": "Albanian",
    "sr": "Serbian",
    "sv": "Swedish",
    "ta": "Tamil",
    "te": "Telugu",
    "tg": "Tajik",
    "th": "Thai",
    "tk": "Turkmen",
    "tr": "Turkish",
    "tt": "Tatar",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "uz": "Uzbek",
    "vi": "Vietnamese",
    "yue": "Cantonese",
    "zh": "Chinese",
}

VARIANT_NAMES = {
    "ar-EG": "Arabic (Egyptian)",
    "ar-Levantine": "Arabic (Levantine)",
    "ar-Gulf": "Arabic (Gulf)",
    "ar-IQ": "Arabic (Iraqi)",
    "ar-MA": "Arabic (Moroccan)",
    "ar-DZ": "Arabic (Algerian)",
    "ar-TN": "Arabic (Tunisian)",
    "ar-LY": "Arabic (Libyan)",
    "ar-SD": "Arabic (Sudanese)",
    "ar-YE": "Arabic (Yemeni)",
    "ar-MR": "Arabic (Mauritanian)",
    "sr_latn": "Serbian (Latin)",
    "hi-Deva": "Hindi (Devanagari)",
    "mr-Deva": "Marathi (Devanagari)",
    "ja-Hira": "Japanese (Hiragana)",
    "ja-Kana": "Japanese (Katakana)",
    "ku-Kurmanji": "Kurdish (Kurmanji)",
    "ku-Sorani": "Kurdish (Sorani)",
    "no-Bokmål": "Norwegian (Bokmål)",
    "no-Nynorsk": "Norwegian (Nynorsk)",
    "uz-Latn": "Uzbek (Latin)",
    "uz-Latin-Russian": "Uzbek (Latin, Russian)",
    "uz-Cyrl": "Uzbek (Cyrillic)",
    "zh-Hans": "Chinese (Simplified)",
    "zh-Hant": "Chinese (Traditional)",
}

# pack id -> (language/script codes, compressed download size in MiB)
PACKS = {
    "am": (["am"], 35.0),
    "ar": (["ar", "ar-EG", "ar-Levantine", "ar-Gulf", "ar-IQ", "ar-MA", "ar-DZ", "ar-TN", "ar-LY", "ar-SD", "ar-YE", "ar-MR"], 29.8),
    "be": (["be"], 35.1),
    "bg-sr-hr-bs-sl-mk": (["bg", "sr", "sr_latn", "hr", "bs", "sl", "mk"], 35.1),
    "bn": (["bn"], 34.2),
    "el": (["el"], 34.2),
    "en-es-it-pt": (["en", "es", "it", "pt"], 30.7),
    "en-km": (["en", "km"], 28.7),
    "en-ru-uk": (["en", "ru", "uk"], 31.9),
    "fa": (["fa"], 34.2),
    "fr-de": (["fr", "de"], 30.8),
    "gu-bn-pa-si-or-as": (["gu", "bn", "pa", "si", "or", "as"], 36.5),
    "he": (["he"], 36.0),
    "hi-mr-ur": (["hi", "hi-Deva", "mr", "mr-Deva", "ur"], 30.4),
    "hu-fi-et": (["hu", "fi", "et"], 36.0),
    "id-ms": (["id", "ms"], 29.9),
    "ja": (["ja", "ja-Hira", "ja-Kana"], 37.0),
    "ka-hy": (["ka", "hy"], 35.1),
    "kk-ky": (["kk", "ky"], 36.0),
    "ko": (["ko"], 36.0),
    "ku": (["ku-Kurmanji", "ku-Sorani"], 35.1),
    "lt-lv": (["lt", "lv"], 35.1),
    "mn": (["mn"], 35.0),
    "my": (["my"], 34.2),
    "nl-sv-no-da-is-af": (["nl", "sv", "no-Bokmål", "no-Nynorsk", "da", "is", "af"], 36.5),
    "pl-cs-sk": (["pl", "cs", "sk"], 30.3),
    "ro-sq": (["ro", "sq"], 35.1),
    "ta-te-kn-ml": (["ta", "te", "kn", "ml"], 37.0),
    "tg": (["tg"], 35.0),
    "th-lo": (["th", "lo"], 35.1),
    "tk": (["tk"], 35.1),
    "tr-az": (["tr", "az"], 29.9),
    "tt-ba": (["tt", "ba"], 36.0),
    "uz": (["uz-Latn", "uz-Latin-Russian", "uz-Cyrl"], 32.6),
    "vi": (["vi"], 35.1),
    "yue": (["yue"], 37.9),
    "zh": (["zh-Hans", "zh-Hant"], 35.5),
}

SUPPORT = {
    "vad": ("silero_vad.onnx.gz", "silero_vad.onnx", 1.9),
    "para": ("tinypar.tpar.gz", "tinypar.tpar", 0.7),
    "tinylid": ("tinylid.bin.gz", "tinylid.bin", 3.7),
}

DEFAULT_PACK = "en-es-it-pt"
DEFAULT_PACKS = [DEFAULT_PACK]

# The GPU manifest maps each language code to one pack for hash lookup.
# Packs whose names list a shared language still accept it on CPU, but the
# GPU CLI must receive the pack named in its manifest.
GPU_PACK_OVERRIDES = {"en": "en-ru-uk", "bn": "bn"}


def gpu_pack_for_language(language):
    if not language:
        return None, None
    base = language.lower().split("-")[0].split("_")[0]
    pack_id = GPU_PACK_OVERRIDES.get(base)
    if pack_id and pack_id in PACKS:
        code = resolve_language_code(language, pack_id) or resolve_language_code(base, pack_id)
        if code:
            return pack_id, code
    return None, None


def base_codes(codes):
    out = []
    for code in codes:
        base = code.split("-")[0].split("_")[0]
        if base not in out:
            out.append(base)
    return out


def pack_label(pack_id):
    codes = base_codes(PACKS[pack_id][0])
    return " / ".join(LANGUAGE_NAMES.get(c, c.upper()) for c in codes)


def resolve_language_code(lang, pack_id):
    if not lang or lang == "auto" or pack_id not in PACKS:
        return None
    codes = PACKS[pack_id][0]
    lower = lang.lower()
    for code in codes:
        if code.lower() == lower:
            return code
    base = lower.split("-")[0].split("_")[0]
    for code in codes:
        if code.lower().split("-")[0].split("_")[0] == base:
            return code
    return None


def pack_path(pack_id):
    return MODEL_DIR / f"{pack_id}.tzf"


def support_path(key):
    return MODEL_DIR / SUPPORT[key][1]


def is_pack_downloaded(pack_id):
    p = pack_path(pack_id)
    return p.exists() and p.stat().st_size > 1024 * 1024


def is_support_downloaded(key):
    p = support_path(key)
    return p.exists() and p.stat().st_size > 100 * 1024


def is_ready(pack_id=None):
    if not all(is_support_downloaded(k) for k in SUPPORT):
        return False
    if pack_id:
        return is_pack_downloaded(pack_id)
    return any(is_pack_downloaded(p) for p in PACKS)


def _download(url, dest, progress=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "TinyASR-STT-UI/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as response, open(part, "wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        part.replace(dest)
    except Exception:
        try:
            part.unlink()
        except OSError:
            pass
        raise


def _gunzip(gz_path, out_path):
    tmp = out_path.with_name(out_path.name + ".tmp")
    with gzip.open(gz_path, "rb") as src, open(tmp, "wb") as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)
    tmp.replace(out_path)
    try:
        gz_path.unlink()
    except OSError:
        pass


def download_support(key, progress=None):
    if is_support_downloaded(key):
        return support_path(key)
    gz_name, out_name, _ = SUPPORT[key]
    gz_path = MODEL_DIR / gz_name
    _download(f"{HF_BASE}/{gz_name}", gz_path, progress)
    _gunzip(gz_path, MODEL_DIR / out_name)
    return MODEL_DIR / out_name


def download_pack(pack_id, progress=None):
    if pack_id not in PACKS:
        raise ValueError(f"unknown model pack: {pack_id}")
    if is_pack_downloaded(pack_id):
        return pack_path(pack_id)
    gz_path = MODEL_DIR / f"{pack_id}.tzf.gz"
    _download(f"{HF_BASE}/{pack_id}.tzf.gz", gz_path, progress)
    _gunzip(gz_path, pack_path(pack_id))
    return pack_path(pack_id)


def ensure_defaults(progress=None, packs=None):
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for key in ("vad", "para", "tinylid"):
        download_support(key, progress)
    for pack_id in packs or DEFAULT_PACKS:
        download_pack(pack_id, progress)


def status():
    packs = []
    for pack_id, (codes, size_mb) in PACKS.items():
        packs.append(
            {
                "id": pack_id,
                "languages": codes,
                "label": pack_label(pack_id),
                "size_mb": size_mb,
                "downloaded": is_pack_downloaded(pack_id),
            }
        )
    packs.sort(key=lambda p: (not p["downloaded"], p["label"]))
    return {
        "model_dir": str(MODEL_DIR),
        "packs": packs,
        "support": {
            key: {"downloaded": is_support_downloaded(key), "size_mb": SUPPORT[key][2]}
            for key in SUPPORT
        },
        "ready": is_ready(),
        "default_packs": DEFAULT_PACKS,
        "language_names": {**LANGUAGE_NAMES, **VARIANT_NAMES},
    }


def downloaded_packs():
    return [p for p in PACKS if is_pack_downloaded(p)]


def candidates_for_packs(pack_ids):
    codes = []
    for pack_id in pack_ids:
        for code in PACKS.get(pack_id, ([], 0))[0]:
            if code not in codes:
                codes.append(code)
    return codes


def find_pack_for_language(lang, downloaded_only=True):
    lang = (lang or "").lower()
    base = lang.split("-")[0]
    pool = downloaded_packs() if downloaded_only else list(PACKS)
    for pack_id in pool:
        for code in PACKS[pack_id][0]:
            if code.lower() == lang or code.lower().split("-")[0] == base:
                return pack_id
    return None


def describe_pack(pack_id):
    codes, size_mb = PACKS[pack_id]
    return {
        "id": pack_id,
        "languages": codes,
        "label": pack_label(pack_id),
        "size_mb": size_mb,
    }
