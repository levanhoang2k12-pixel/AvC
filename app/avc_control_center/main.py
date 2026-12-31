"""AvC Control Center - the window the learner configures, and nothing else.

It is a separate process from the one that teaches. Closing this window with its X leaves the
background, the card and the learning state completely untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QEvent  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QFrame, QHBoxLayout, QListWidget, QLabel, QMainWindow, QStackedWidget, QVBoxLayout,
    QWidget,
)

from avc_core import paths  # noqa: E402
from avc_core.startup import SingleInstance  # noqa: E402

from avc_control_center import theme  # noqa: E402
from avc_control_center.bridge import Bridge  # noqa: E402
from avc_control_center.pages import HomePage, LevelsPage, MiniPage, SettingsPage, StatsPage  # noqa: E402

PAGES = (
    ("Trang nhất", HomePage),
    ("Trình độ", LevelsPage),
    ("Thẻ từ", MiniPage),
    ("Thống kê", StatsPage),
    ("Cài đặt", SettingsPage),
)


class ControlCenter(QMainWindow):
    def __init__(self, bridge: Bridge):
        super().__init__()
        self.bridge = bridge
        self.status: dict = {}
        self.summary: dict = {}
        self.setWindowTitle("AvC Control Center")
        self.setWindowIcon(QIcon(str(paths.icon_file())))
        self.resize(760, 560)
        self.setMinimumSize(680, 500)

        shell = QWidget()
        shell.setObjectName("Shell")
        self.setCentralWidget(shell)
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(208)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 18, 12, 14)
        side_layout.setSpacing(6)

        brand = QLabel("AvC")
        brand.setObjectName("BrandTitle")
        side_layout.addWidget(brand)
        sub = QLabel("Tiny English Learning")
        sub.setObjectName("BrandSub")
        side_layout.addWidget(sub)
        side_layout.addSpacing(14)

        self.nav = QListWidget()
        self.nav.setFocusPolicy(Qt.NoFocus)
        for name, _page in PAGES:
            self.nav.addItem(name)
        self.nav.currentRowChanged.connect(self._switched)
        side_layout.addWidget(self.nav, 1)

        self.footer = QLabel("AvC đang chạy nền")
        self.footer.setObjectName("BrandSub")
        self.footer.setWordWrap(True)
        side_layout.addWidget(self.footer)
        outer.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.pages = [factory(bridge) for _name, factory in PAGES]
        for page in self.pages:
            self.stack.addWidget(page)
        outer.addWidget(self.stack, 1)

        bridge.status_ready.connect(self._on_status)
        bridge.summary_ready.connect(self._on_summary)
        bridge.settings_ready.connect(self._on_settings)
        bridge.word_ready.connect(self._on_word)
        bridge.background_changed.connect(self._on_background)
        bridge.failure.connect(self._on_failure)

        self.nav.setCurrentRow(0)
        bridge.ask_status()
        bridge.ask_summary()

    # ------------------------------------------------------------------ signals

    def _switched(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        if row in (3, 4):
            self.bridge.ask_summary()

    def _on_status(self, payload: dict) -> None:
        if "stats" in payload and "settings" not in payload:
            self.status.update(payload)
        else:
            self.status = payload
        self._repaint()

    def _on_summary(self, summary: dict) -> None:
        self.summary = summary
        self._repaint()

    def _on_settings(self, settings: dict) -> None:
        self.status["settings"] = settings
        # The card's own visibility travels inside the settings event, so the status pill has to
        # follow it; otherwise a card hidden or shown outside this window leaves the pill lying.
        if "mini_enabled" in settings:
            self.status["miniVisible"] = bool(settings["mini_enabled"])
        self._repaint()

    def _on_word(self, word: dict | None) -> None:
        self.status["word"] = word
        self._repaint()

    def _on_background(self, running: bool) -> None:
        self.footer.setText(f"AvC chạy nền: {'đang bật' if running else 'không chạy'}"
                            f" · phiên bản {paths.VERSION}")
        if running:
            self.bridge.ask_status()
            self.bridge.ask_summary()
        else:
            self.status = {"running": False, "miniVisible": False, "settings": {}, "stats": {}}
            self._repaint()

    def _on_failure(self, message: str) -> None:
        self.footer.setText(message)

    def _repaint(self) -> None:
        for page in self.pages:
            page.receive(self.status, self.summary)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Came back to the window: pull the freshest numbers once, then go quiet again."""
        if event.type() == QEvent.ActivationChange and self.isActiveWindow():
            self.bridge.ask_status()
        super().changeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """The X closes this window only. The background is a different process and stays up."""
        self.bridge.shutdown()
        event.accept()


def main(argv: list[str] | None = None) -> int:
    hold = SingleInstance.try_acquire("AvC.ControlCenter.v1")
    if hold is None:
        return 0
    application = QApplication(argv if argv is not None else sys.argv[1:])
    application.setApplicationName("AvC Control Center")
    application.setStyleSheet(theme.STYLESHEET)
    bridge = Bridge()
    window = ControlCenter(bridge)
    window.show()
    try:
        code = application.exec()
    finally:
        bridge.shutdown()
        hold.release()
    return code


if __name__ == "__main__":
    sys.exit(main())
