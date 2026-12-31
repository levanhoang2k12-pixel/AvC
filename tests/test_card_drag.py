"""Drag behaviour of the floating card, driven by Qt events instead of the real cursor.

The desktop check (scripts/verify_mini.py) has to move the physical pointer, so it only works
while nothing else is using the mouse. These cases pin down the same rules in-process.

Run with:  python tests/test_card_drag.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from avc_background.mini import WordCard, _screen_area
from avc_core.card_painter import ARROW_INSET
from avc_core.model import AppSettings
from avc_core.placement import MIN_VISIBLE

PRESS, MOVE, RELEASE = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
LEFT = Qt.MouseButton.LeftButton
NONE = Qt.MouseButton.NoButton

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def post(card: WordCard, kind: QEvent.Type, local: tuple[float, float]) -> None:
    """Delivers one mouse event at a position of the card, with the global point that implies."""
    top = card.geometry().topLeft()
    event = QMouseEvent(kind, QPointF(*local), QPointF(top.x() + local[0], top.y() + local[1]),
                        LEFT, NONE if kind is RELEASE else LEFT, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(card, event)


def handle(card: WordCard) -> tuple[float, float]:
    return card.width() * 0.35, card.height() / 2.0


def drag_by(card: WordCard, dx: float, dy: float, steps: int = 1) -> tuple[int, int]:
    """Walks the cursor by (dx, dy) while holding the card at its grab point."""
    start = card.geometry().topLeft()
    cursor = (start.x() + handle(card)[0], start.y() + handle(card)[1])
    post(card, PRESS, handle(card))
    for step in range(1, steps + 1):
        post(card, MOVE, (cursor[0] + dx * step / steps - card.geometry().x(),
                          cursor[1] + dy * step / steps - card.geometry().y()))
    post(card, RELEASE, (cursor[0] + dx - card.geometry().x(), cursor[1] + dy - card.geometry().y()))
    return card.geometry().x(), card.geometry().y()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    card = WordCard(AppSettings(x=120.0, y=80.0))
    card.place(AppSettings(x=120.0, y=80.0))
    card.show()
    QTest.qWaitForWindowExposed(card)

    area = _screen_area()
    origin = (card.geometry().x(), card.geometry().y())
    moves: list[tuple[float, float]] = []
    presses: list[int] = []
    card.moved.connect(lambda x, y: moves.append((x, y)))
    card.arrow_pressed.connect(lambda: presses.append(1))

    # ---------------------------------------------------------------- 1. it follows the cursor
    landed = drag_by(card, 120, 60)
    check("A drag moves the card by exactly the distance the cursor travelled",
          (landed[0] - origin[0], landed[1] - origin[1]) == (120, 60),
          f"from {origin} to {landed}, cursor went +120/+60")
    check("The finished drag is reported once, with the position it landed on",
          moves == [(landed[0], landed[1])], f"moved fired with {moves}")

    # ---------------------------------------------------------------- 2. many steps do not drift
    stepped = drag_by(card, -90, 37, steps=25)
    check("The same drag split into 25 steps lands on the same pixel",
          (stepped[0] - landed[0], stepped[1] - landed[1]) == (-90, 37),
          f"25 steps from {landed} ended at {stepped}")

    # ---------------------------------------------------------------- 3. it cannot be lost
    card.move(*origin)
    beyond = drag_by(card, area.width + 400, area.height + 400)
    check("A drag past the edge of the screen leaves the card reachable",
          MIN_VISIBLE - card.width() <= beyond[0] <= area.right - MIN_VISIBLE
          and MIN_VISIBLE - card.height() <= beyond[1] <= area.bottom - MIN_VISIBLE
          and beyond[0] + card.width() > area.left + MIN_VISIBLE,
          f"card stopped at {beyond} inside a work area of {area.width:.0f} x {area.height:.0f}")

    offscreen = drag_by(card, -900, -900)
    check("A drag far past the top-left edge stops before the card is out of reach",
          offscreen[0] + card.width() >= area.left + MIN_VISIBLE
          and offscreen[1] + card.height() >= area.top + MIN_VISIBLE
          and offscreen[0] <= area.right - MIN_VISIBLE and offscreen[1] <= area.bottom - MIN_VISIBLE,
          f"card stopped at {offscreen}")

    # ---------------------------------------------------------------- 4. the arrow is not a handle
    hold = (card.geometry().x(), card.geometry().y())
    arrow = (card.width() - ARROW_INSET, card.height() / 2.0)
    post(card, PRESS, arrow)
    post(card, MOVE, (arrow[0] - 200, arrow[1] - 100))
    post(card, RELEASE, (arrow[0] - 200, arrow[1] - 100))
    check("Grabbing the arrow never starts a drag",
          (card.geometry().x(), card.geometry().y()) == hold, f"card stayed at {(card.geometry().x(), card.geometry().y())}")

    # ---------------------------------------------------------------- 5. a click on the arrow is a press
    before = len(presses)
    post(card, PRESS, arrow)
    post(card, RELEASE, arrow)
    check("A click on the arrow arrives as one arrow_pressed",
          len(presses) == before + 1, f"arrow_pressed fired {len(presses) - before} extra time(s)")

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} tests passed ({time.strftime('%Y-%m-%d %H:%M:%S')})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
