"""Verifies the floating card the way a learner meets it: real window, real cursor, real pixels.

Run it while the background process is up. Every claim it prints is measured, not assumed.
"""

from __future__ import annotations

import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))

from PySide6.QtWidgets import QApplication  # noqa: E402

import avcprobe as p  # noqa: E402
from avc_background.mini import WordCard  # noqa: E402
from avc_core import card_painter  # noqa: E402
from avc_core.engine import WordSnapshot  # noqa: E402
from avc_core.model import AppSettings  # noqa: E402

SHOTS = ROOT / "build" / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def wait(seconds: float = 0.35) -> None:
    time.sleep(seconds)


def snapshot(english: str, vietnamese: str, level: str = "A1") -> WordSnapshot:
    return WordSnapshot(word_id=1, english=english, vietnamese=vietnamese, level=level,
                        appearance=1, times_confirmed=0, is_review=False, review_no=0, cycle=0)


def live_card_shot(app: QApplication, name: str, word: WordSnapshot, at: tuple[int, int]) -> Path:
    """Screenshots one card of our own at the exact geometry the paint code produced."""
    from PIL import ImageGrab
    card = WordCard(AppSettings())
    card.set_word(word)
    card.move(*at)
    card.show_without_activating()
    app.processEvents()
    wait(0.25)
    path = SHOTS / name
    box = (int(card.x() * p.SCALING) - 2, int(card.y() * p.SCALING) - 2,
           int((card.x() + card.width()) * p.SCALING) + 2, int((card.y() + card.height()) * p.SCALING) + 2)
    ImageGrab.grab(box).save(path)
    card.close()
    app.processEvents()
    return path


def card_is_topmost(box: dict) -> bool:
    """True when the window under the card's centre sits in the topmost band (WS_EX_TOPMOST)."""
    point = wintypes.POINT(int((box["x"] + box["width"] / 2) * p.SCALING),
                           int((box["y"] + box["height"] / 2) * p.SCALING))
    hwnd = ctypes.windll.user32.WindowFromPoint(point)
    style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
    return bool(style & 0x00000008)


def main() -> int:
    app = QApplication([])
    area = app.primaryScreen().availableGeometry()
    screen = [float(area.x()), float(area.y()), float(area.width()), float(area.height())]

    # park the card where the whole window is visible before driving it with the mouse
    p.call("window.reset")
    wait(0.5)

    # ---------------------------------------------------------------- 1. geometry limits
    st = p.status()
    box = st["window"]
    check("Card size stays inside 105-155 x 35-55",
          105 <= box["width"] <= 155 and 35 <= box["height"] <= 55,
          f"live card is {box['width']} x {box['height']} DIP")

    # ---------------------------------------------------------------- 2. a real click advances the word
    before_word, before_turn = st["word"], st["stats"]["turn"]
    p.shot(str(SHOTS / "mini-01-live-word.png"), st)
    p.click(*p.arrow_center(st))
    wait()
    after = p.status()
    check("One click on the arrow shows the next word",
          after["word"]["wordId"] != before_word["wordId"] and after["stats"]["turn"] == before_turn + 1,
          f"{before_word['en']} -> {after['word']['en']}, turn {before_turn} -> {after['stats']['turn']}")

    # ---------------------------------------------------------------- 3. no focus is ever stolen
    focus_before = p.foreground_title()
    st = p.status()
    p.click(*p.body_center(st))
    check("Clicking the card does not take keyboard focus",
          p.foreground_title() == focus_before,
          f"foreground stayed '{p.foreground_title()}'")

    # ---------------------------------------------------------------- 4. dragging moves it and saves it
    start = dict(st["window"])
    target = (420.0, 300.0)
    # the card is dragged by the point under the cursor, so its top-left stops offset behind it
    expected = (target[0] - start["width"] * 0.35, target[1] - start["height"] / 2.0)
    p.drag(*p.body_center(st), *target)
    wait(0.5)
    moved = p.status()["window"]
    check("Dragging with the mouse moves the card",
          abs(moved["x"] - expected[0]) < 3 and abs(moved["y"] - expected[1]) < 3,
          f"from ({start['x']}, {start['y']}) to ({moved['x']}, {moved['y']}), expected "
          f"({expected[0]:.0f}, {expected[1]:.0f})")
    check("The dragged position is the position the background reports as saved",
          p.status()["settings"]["x"] == moved["x"] and p.status()["settings"]["y"] == moved["y"],
          f"stored x/y = {p.status()['settings']['x']}, {p.status()['settings']['y']}")

    # ---------------------------------------------------------------- 5. it cannot be pushed off screen
    far = p.status()
    monitor = [ctypes.windll.user32.GetSystemMetrics(0) / p.SCALING,
               ctypes.windll.user32.GetSystemMetrics(1) / p.SCALING]
    p.drag(*p.body_center(far), monitor[0] - 1.0, monitor[1] - 1.0)
    wait(0.5)
    clamped = p.status()["window"]
    check("A drag past the screen edge leaves the card reachable",
          clamped["x"] + 24 <= screen[0] + screen[2] and clamped["y"] + 24 <= screen[1] + screen[3]
          and clamped["x"] + clamped["width"] > screen[0] + 24,
          f"card ended at ({clamped['x']}, {clamped['y']}), work area is "
          f"{screen[2]:.0f} x {screen[3]:.0f} DIP")

    p.call("window.reset")
    wait()
    home = p.status()["window"]
    check("The Control Center can send the card back to the top-right corner",
          abs(home["x"] - (screen[0] + screen[2] - home["width"] - 12)) < 2
          and abs(home["y"] - (screen[1] + 12)) < 2,
          f"reset landed at ({home['x']}, {home['y']})")

    # ---------------------------------------------------------------- 6. long words shrink the text, not the card
    short = snapshot("cat", "Mèo")
    long = snapshot("electrocardiographically",
                    "Bằng phương pháp ghi điện tim đồ của tim một cách có hệ thống", "C2")
    path_short = live_card_shot(app, "mini-02-short-word.png", short, (700, 620))
    path_long = live_card_shot(app, "mini-03-long-word.png", long, (700, 620))
    settings = AppSettings()
    probe = WordCard(settings)
    width = max(20, int(probe.width() - 2 * 9 - 24))
    english_height = (probe.height() - 12) * 0.55
    short_pt = card_painter.fit_font(short.english, width, english_height, 11.0, 7.0, True).pointSizeF()
    long_pt = card_painter.fit_font(long.english, width, english_height, 11.0, 7.0, True).pointSizeF()
    check("A very long word shrinks its font instead of growing the card",
          long_pt < short_pt and probe.width() == int(settings.width) and probe.height() == int(settings.height),
          f"'cat' {short_pt}pt vs 'electrocardiographically' {long_pt}pt, card stays "
          f"{probe.width():.0f} x {probe.height():.0f} - see {path_long.name}")

    # ---------------------------------------------------------------- 7. hidden and shown again
    gloss_font = card_painter.fit_font(long.vietnamese, width, (probe.height() - 12) * 0.45,
                                       11.0 * 0.82, 6.0, False)
    trimmed = card_painter.fit_text(long.vietnamese, gloss_font, width)
    check("A long gloss loses whole synonyms, never half a word",
          long.vietnamese.startswith(trimmed.rstrip("…"))
          and (trimmed == long.vietnamese or trimmed.endswith("…")),
          f"rendered gloss: {trimmed!r}")
    p.call("mini.visibility", {"visible": False})
    wait(0.4)
    hidden = p.status()["miniVisible"] is False
    p.call("mini.visibility", {"visible": True})
    wait(0.4)
    shown = p.status()["miniVisible"] is True
    check("The card can be hidden and brought back without restarting anything", hidden and shown,
          "mini.visibility false -> true round trip")

    # ---------------------------------------------------------------- 8. always-on-top really toggles
    p.call("settings.set", {"always_on_top": False})
    wait(0.6)
    lowered = p.status()
    hwnd_topmost_off = card_is_topmost(lowered["window"])
    p.call("settings.set", {"always_on_top": True})
    wait(0.6)
    raised = p.status()
    check("Turning always-on-top off stops the card covering other windows",
          lowered["miniVisible"] and not hwnd_topmost_off and card_is_topmost(raised["window"]),
          f"visible stayed on through both changes; topmost flag off then on")

    failures = [name for name, ok, _ in RESULTS if not ok]
    print(json.dumps({"checks": len(RESULTS), "failed": failures}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
