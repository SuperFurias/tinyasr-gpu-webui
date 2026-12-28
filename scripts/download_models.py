import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import model_store


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def progress_printer(label):
    last = [-1]

    def on_progress(done, total):
        pct = int(done / total * 100) if total else -1
        bucket = pct // 25 if pct >= 0 else done // (4 * 1048576)
        if bucket != last[0]:
            last[0] = bucket
            if pct >= 0:
                print(f"  {label}: {pct}% ({done / 1048576:.1f}/{total / 1048576:.1f} MB)", flush=True)
            else:
                print(f"  {label}: {done / 1048576:.1f} MB", flush=True)

    return on_progress


def selected_packs(args):
    if args.all:
        return list(model_store.PACKS)
    if args.packs:
        packs = []
        for raw in args.packs.split(","):
            pack = raw.strip()
            if not pack:
                continue
            if pack not in model_store.PACKS:
                print(f"Unknown TinyASR pack '{pack}'.", flush=True)
                return None
            if pack not in packs:
                packs.append(pack)
        if not packs:
            print("No pack ids were given.", flush=True)
            return None
        return packs
    return list(model_store.DEFAULT_PACKS)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Download and verify TinyASR model packs.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="Download and verify all 37 language packs.")
    group.add_argument("--packs", default="", help="Comma-separated pack ids to download and verify.")
    args = parser.parse_args(argv)

    packs = selected_packs(args)
    if packs is None:
        return 1

    model_store.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "models_manifest.json").read_text(encoding="utf-8"))
    expected = {item["name"]: item["sha256"] for item in manifest["models"]}

    for key in ("vad", "para", "tinylid"):
        if not model_store.is_support_downloaded(key):
            label = model_store.SUPPORT[key][1]
            print(f"Downloading {label}", flush=True)
            model_store.download_support(key, progress_printer(label))

    missing = [pack for pack in packs if not model_store.is_pack_downloaded(pack)]
    print(f"Downloading {len(missing)} of {len(packs)} selected language pack(s) into {model_store.MODEL_DIR}", flush=True)
    for index, pack in enumerate(missing, 1):
        label = f"{pack}.tzf"
        print(f"[{index}/{len(missing)}] {label}", flush=True)
        started = time.time()
        model_store.download_pack(pack, progress_printer(label))
        print(f"[{index}/{len(missing)}] {label} done in {time.time() - started:.1f}s", flush=True)

    bad = []
    for key in ("vad", "para", "tinylid"):
        if not model_store.is_support_downloaded(key):
            bad.append((model_store.SUPPORT[key][1], "missing"))
    for pack in packs:
        filename = f"{pack}.tzf"
        path = model_store.pack_path(pack)
        if not path.exists():
            bad.append((filename, "missing"))
            continue
        actual = sha256_file(path)
        if actual != expected.get(filename):
            bad.append((filename, "hash mismatch"))
    if bad:
        for filename, reason in bad:
            print(f"FAILED {filename}: {reason}", flush=True)
        return 1
    print(f"All {len(packs)} selected pack(s) verified. Models are ready in {model_store.MODEL_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
