"""Publishes the shipped vocabulary packs as the static feed AvC syncs from.

Run after tools/lexicon/build_packs.py: it copies data/packs/*.json into website/dist/v1/ and writes
the index the background service reads, with the byte length and sha256 of each file as published, so
the checksum the app verifies is the checksum of the bytes that actually go online.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from avc_core import paths  # noqa: E402
from avc_core.model import LEVELS  # noqa: E402

SRC = ROOT / "data" / "packs"
OUT = ROOT / "website" / "dist" / "v1"
MAX_PACK_BYTES = 6 * 1024 * 1024
ATTRIBUTION = "Oxford 3000/5000 + CEFR-J + Octanove + vi.wiktionary (kaikki)"


def main() -> int:
    (OUT / "packs").mkdir(parents=True, exist_ok=True)
    entries = []
    total = 0
    for level in LEVELS:
        source = SRC / f"{level.lower()}.json"
        pack = json.loads(source.read_text(encoding="utf-8"))
        if pack.get("level") != level:
            print(f"FAIL {source.name} says level {pack.get('level')!r}, expected {level!r}")
            return 1
        # The feed describes the file as published, so copy first and hash the copy.
        target = OUT / "packs" / source.name
        target.write_bytes(source.read_bytes())
        raw = target.read_bytes()
        if len(raw) > MAX_PACK_BYTES:
            print(f"FAIL {target.name} is {len(raw)} bytes, above the {MAX_PACK_BYTES} the app refuses")
            return 1
        words = len(pack.get("words") or [])
        total += words
        entries.append({"level": level, "url": f"packs/{source.name}", "bytes": len(raw),
                        "words": words, "sha256": hashlib.sha256(raw).hexdigest()})

    document = {
        "format": 1,
        "pack_version": paths.PACK_VERSION,
        "updated": date.today().isoformat(),
        "license": "CC BY-SA 4.0",
        "attribution": ATTRIBUTION,
        "total_words": total,
        "packs": entries,
    }
    (OUT / "index.json").write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n",
                                    encoding="utf-8")
    for entry in entries:
        print(f"{entry['level']}  {entry['words']:>5} words  {entry['bytes']:>7} bytes  {entry['sha256']}")
    print(f"total_words {total} · pack_version {paths.PACK_VERSION} -> {OUT / 'index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
