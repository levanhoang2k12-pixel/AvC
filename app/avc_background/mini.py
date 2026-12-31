"""The floating word card: one English word, one Vietnamese meaning, one small arrow.

It is deliberately the simplest window in the program - no animation, no sound, no popup, and it
never takes focus, because the learner is supposed to keep doing whatever they were doing.
All the drawing lives in avc_core.card_painter so the Control Center can preview the same pixels.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from avc_core.card_painter import over_arrow, paint_card
from avc_core.engine import WordSnapshot
from avc_core.model import AppSettings
from avc_core.placement import ScreenArea, clamp, resolve

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetWindowLongW.restype = wintypes.LONG
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.restype = wintypes.LONG
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]


def make_unactivatable(hwnd: int) -> None:
    """WS_EX_NOACTIVATE is the whole trick: clicks land on the card but focus stays elsewhere."""
    try:
        style = user32.GetWindowLongW(int(hwnd), GWL_EXSTYLE)
        user32.SetWindowLongW(int(hwnd), GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except OSError:
        pass


def _screen_area() -> ScreenArea:
    screen = QApplication.primaryScreen()
    geometry = screen.availableGeometry()
    return ScreenArea(geometry.x(), geometry.y(), geometry.width(), geometry.height())


class WordCard(QWidget):
    """A fixed-size, frameless, always-on-top card that shows exactly one word."""

    arrow_pressed = Signal()
    moved = Signal(float, float)
    closed_by_user = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.snapshot: WordSnapshot | None = None
        self.settings = settings.normalized()
        self._drag_offset = QPoint()
        self._dragging = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(int(self.settings.width), int(self.settings.height))
        self.apply_settings(settings)

    # ---------------------------------------------------------------- presentation

    def apply_settings(self, settings: AppSettings) -> None:
        self.settings = settings.normalized()
        self.setFixedSize(int(self.settings.width), int(self.settings.height))
        self.setWindowOpacity(self.settings.opacity)
        top = Qt.WindowStaysOnTopHint if self.settings.always_on_top else Qt.WindowType(0)
        flags = Qt.FramelessWindowHint | Qt.Tool | top
        if self.windowFlags() != flags:
            visible = self.isVisible()
            self.setWindowFlags(flags)
            if visible:
                self.show_without_activating()
        self.update()

    def show_without_activating(self) -> None:
        self.show()
        make_unactivatable(int(self.winId()))

    def set_word(self, snapshot: WordSnapshot | None) -> None:
        self.snapshot = snapshot
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        paint_card(QPainter(self), self.rect(), self.settings, self.snapshot)

    # ----------------------------------------------------------------------- input

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        if over_arrow(self.width(), event.position().toPoint().x()):
            self._dragging = False
            return
        self._dragging = True
        self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self._dragging:
            return
        point = event.globalPosition().toPoint() - self._drag_offset
        x, y = clamp(_screen_area(), self.width(), self.height(), point.x(), point.y())
        self.move(int(x), int(y))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        if over_arrow(self.width(), event.position().toPoint().x()):
            self.arrow_pressed.emit()
            self._dragging = False
            return
        if self._dragging:
            self._dragging = False
            self.moved.emit(float(self.x()), float(self.y()))

    def keyPressEvent(self, event) -> None:  # noqa: N802 - the card never has focus, but just in case
        event.ignore()

    # ------------------------------------------------------------------- position

    def place(self, settings: AppSettings) -> None:
        x, y = resolve(_screen_area(), self.width(), self.height(), settings.x, settings.y)
        self.move(int(x), int(y))

    def rescue_onto_screen(self) -> None:
        area = _screen_area()
        x, y = clamp(area, self.width(), self.height(), self.x(), self.y())
        self.move(int(x), int(y))
