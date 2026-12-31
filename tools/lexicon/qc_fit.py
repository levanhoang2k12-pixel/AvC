"""QA: which shipped words would the smallest and the default card still have to cut?

Uses the real Windows font engine (QT_QPA_PLATFORM=windows, no window is created) and the exact
fit_font/fit_text pair the card paints with, so the lists below are what a learner would see.
Writes build/fit-cut.tsv. Run after build_packs.py:

    python tools/lexicon/qc_fit.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from avc_core.card_painter import (  # noqa: E402
    BASE_ENGLISH_PT, BASE_GLOSS_RATIO, MIN_ENGLISH_PT, MIN_GLOSS_PT, fit_font, fit_text, text_width,
)
from avc_core.model import LEVELS  # noqa: E402

CARDS = {"smallest": QRect(0, 0, 105, 35), "default": QRect(0, 0, 150, 46),
         "largest": QRect(0, 0, 155, 55)}
OUT = ROOT / "build" / "fit-cut.tsv"


def drawn(rect, text, gloss: bool):
    width = text_width(rect)
    height = rect.height() - 12
    if gloss:
        font = fit_font(text, width, height * 0.45, BASE_ENGLISH_PT * BASE_GLOSS_RATIO,
                        MIN_GLOSS_PT, False)
    else:
        font = fit_font(text, width, height * 0.55, BASE_ENGLISH_PT, MIN_ENGLISH_PT, True)
    return fit_text(text, font, width)


def main() -> int:
    QApplication.instance() or QApplication([])
    rows = []
    counts = {}
    for level in LEVELS:
        document = json.loads((ROOT / "data" / "packs" / f"{level.lower()}.json").read_text(encoding="utf-8"))
        for entry in document["words"]:
            for card, rect in CARDS.items():
                english = drawn(rect, entry["en"], gloss=False)
                vietnamese = drawn(rect, entry["vi"], gloss=True)
                if "…" in english:
                    counts[f"{card}-english"] = counts.get(f"{card}-english", 0) + 1
                    rows.append((card, "english", level, entry["en"], entry["en"], english))
                if "…" in vietnamese:
                    counts[f"{card}-gloss"] = counts.get(f"{card}-gloss", 0) + 1
                    rows.append((card, "gloss", level, entry["en"], entry["vi"], vietnamese))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        handle.write("card\tside\tlevel\tword\tstored\tshown\n")
        for row in rows:
            handle.write("\t".join(row) + "\n")
    for key in sorted(counts):
        print(f"{key:16} {counts[key]}")
    print(f"{len(rows)} rows -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
