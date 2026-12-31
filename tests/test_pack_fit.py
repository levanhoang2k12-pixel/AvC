"""The shipped packs must survive the app's own import filters and still fit the card.

This check found two real defects: 22 vocabulary items ("ice cream", "long-term", "at", "in", ...)
were refused at install time because the import filter was stricter than the lexicon builder, and 23
meanings were dictionary-style definitions too long for the card, so they came out with an ellipsis.

Font metrics only mean something on the real Windows font engine, so this runs on the "windows"
platform. No window is ever created: QFont/QFontMetrics work without one.

Run with:  python tests/test_pack_fit.py
"""

from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from avc_core.card_painter import (  # noqa: E402
    BASE_ENGLISH_PT, BASE_GLOSS_RATIO, MIN_ENGLISH_PT, MIN_GLOSS_PT, fit_font, fit_text, text_width,
)
from avc_core.model import AppSettings, is_usable_english_word, is_usable_vietnamese_gloss, LEVELS  # noqa: E402

PACKS = ROOT / "data" / "packs"
SMALLEST = QRect(0, 0, 105, 35)
DEFAULT = QRect(0, 0, int(AppSettings.defaults().width), int(AppSettings.defaults().height))
LARGEST = QRect(0, 0, 155, 55)
# A 63-pixel line simply cannot hold a 13-letter word or a 30-character Vietnamese meaning, so the
# smallest card is measured and documented rather than promised. These bounds only ever tighten.
SMALLEST_ENGLISH_BUDGET = 40
SMALLEST_GLOSS_BUDGET = 300


def pack_entries():
    for level in LEVELS:
        document = json.loads((PACKS / f"{level.lower()}.json").read_text(encoding="utf-8"))
        for entry in document["words"]:
            yield level.upper(), entry


def shown(rect, text: str, gloss: bool) -> str:
    """Exactly what the card paints: the same font fitting and the same trimming rule."""
    width = text_width(rect)
    height = rect.height() - 12
    if gloss:
        font = fit_font(text, width, height * 0.45, BASE_ENGLISH_PT * BASE_GLOSS_RATIO,
                        MIN_GLOSS_PT, False)
    else:
        font = fit_font(text, width, height * 0.55, BASE_ENGLISH_PT, MIN_ENGLISH_PT, True)
    return fit_text(text, font, width)


def cut(rect, text: str, gloss: bool) -> bool:
    return "…" in shown(rect, text, gloss)


def test_every_pack_entry_passes_the_import_filters():
    refused = [(level, entry["en"], entry["vi"]) for level, entry in pack_entries()
               if not is_usable_english_word(entry["en"]) or not is_usable_vietnamese_gloss(entry["vi"])]
    assert not refused, f"{len(refused)} pack entries would be refused at install: {refused[:5]}"


def test_pack_and_app_agree_on_the_word_shape():
    """The builder ships up to three tokens; the app must not be stricter than that."""
    compounds = [entry["en"] for _, entry in pack_entries() if " " in entry["en"] or "-" in entry["en"]]
    assert len(compounds) >= 20, "expected the packs to carry their compound items"
    for english in compounds:
        assert is_usable_english_word(english), f"{english!r} is a real entry but the app refuses it"


def test_nothing_is_cut_on_the_default_card():
    broken = [(level, entry["en"], side, shown(DEFAULT, entry[side], side == "vi"))
              for level, entry in pack_entries() for side in ("en", "vi")
              if cut(DEFAULT, entry[side], side == "vi")]
    assert not broken, f"{len(broken)} entries are cut on a 150x46 card: {broken[:5]}"


def test_nothing_is_cut_on_the_largest_card():
    broken = [(level, entry["en"], side) for level, entry in pack_entries() for side in ("en", "vi")
              if cut(LARGEST, entry[side], side == "vi")]
    assert not broken, f"{len(broken)} entries are cut on a 155x55 card: {broken[:5]}"


def test_the_smallest_card_stays_within_its_measured_budget():
    english = sum(1 for _, entry in pack_entries() if cut(SMALLEST, entry["en"], False))
    gloss = sum(1 for _, entry in pack_entries() if cut(SMALLEST, entry["vi"], True))
    assert english <= SMALLEST_ENGLISH_BUDGET, f"{english} English words cut at 105x35"
    assert gloss <= SMALLEST_GLOSS_BUDGET, f"{gloss} meanings cut at 105x35"
    print(f"      smallest card measured: {english} English, {gloss} meanings shortened")


def test_no_dictionary_apparatus_ships():
    """A card carries a meaning, not a dictionary entry: no ": definition", no brackets, no "(cũng) X".

    Usage notes in parentheses ("áo bành tô (đàn ông)") are kept on purpose - they are the reason the
    gloss makes sense. What must never reach a card is a full definition, raw Wiktionary markup or an
    English note copied out of the source.
    """
    junk = [(entry["en"], entry["vi"]) for _, entry in pack_entries()
            if ":" in entry["vi"] or "[" in entry["vi"] or "]" in entry["vi"]
            or "(cũng)" in entry["vi"] or entry["vi"].startswith("On (")]
    assert not junk, f"{len(junk)} glosses still look like dictionary text: {junk[:5]}"


def test_no_gloss_ends_broken():
    """A meaning must not end on a half-open parenthesis, a trailing comma or a run of dots."""
    bad = [(entry["en"], entry["vi"]) for _, entry in pack_entries()
           if entry["vi"].count("(") != entry["vi"].count(")")
           or entry["vi"].endswith((",", ";", ".", " ")) or ".." in entry["vi"]
           or entry["vi"] != unicodedata.normalize("NFC", entry["vi"])]
    assert not bad, f"{len(bad)} glosses are cut off or unnormalised: {bad[:5]}"


def main() -> int:
    QApplication.instance() or QApplication([])  # font metrics need an application to exist
    tests = [(name, value) for name, value in sorted(globals().items()) if name.startswith("test_")]
    failures = []
    for name, test in tests:
        try:
            test()
            print(f"PASS  {name}")
        except Exception as exc:
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
            failures.append(name)
    total = len(list(pack_entries()))
    print(f"\n{len(tests) - len(failures)}/{len(tests)} tests passed over {total} pack entries")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
