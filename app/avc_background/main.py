"""AvC Background - the process that owns the card, the data and the queues.

It starts at sign-in and is normally never seen again. The Control Center is a separate process that
only talks to it over a named pipe, which is why closing that window cannot stop learning.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QObject, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from avc_core import ipc  # noqa: E402
from avc_core.context import AvcContext, status_payload, word_node  # noqa: E402
from avc_core.model import AppSettings, LEVELS  # noqa: E402
from avc_core.paths import VERSION, error, info  # noqa: E402
from avc_core.startup import SingleInstance  # noqa: E402
from avc_background.mini import WordCard  # noqa: E402

SYNC_INTERVAL_MS = 20 * 60 * 1000
RESUME_DELAY_MS = 1500


class Background(QObject):
    """Data work runs on the pipe thread; everything that touches the window is queued to Qt."""

    card_visibility_requested = Signal(bool)
    settings_changed = Signal()
    word_refresh_requested = Signal()
    position_reset_requested = Signal()
    quit_requested = Signal()

    def __init__(self, context: AvcContext):
        super().__init__()
        self.context = context
        self.lock = threading.RLock()
        self.mini_visible = False
        self.card_geometry: tuple[float, float, float, float] | None = None
        self.quitting = threading.Event()
        self.server = ipc.PipeServer(handler=self.handle_line)
        self.card = WordCard(context.settings.load())
        self.card.arrow_pressed.connect(self.on_arrow)
        self.card.moved.connect(self.on_moved)
        self.card_visibility_requested.connect(self._do_set_card_visible)
        self.settings_changed.connect(self._do_apply_settings)
        self.word_refresh_requested.connect(self._do_refresh_word)
        self.position_reset_requested.connect(self._do_reset_position)
        self.quit_requested.connect(QGuiApplication.instance().quit)

    # ------------------------------------------------------------------ lifecycle

    def start(self) -> None:
        self.server.start()
        settings = self.context.settings.load()
        self.card.set_word(self.context.engine.ensure_current())
        self.card.place(settings)
        self._remember_geometry()
        if settings.mini_enabled and settings.show_mini_on_startup:
            self._do_set_card_visible(True)
        self.resume_timer = QTimer()
        self.resume_timer.setSingleShot(True)
        self.resume_timer.timeout.connect(self.on_display_change)
        self.resume_timer.start(RESUME_DELAY_MS)
        self.sync_timer = QTimer()
        self.sync_timer.timeout.connect(self.start_sync)
        self.sync_timer.start(SYNC_INTERVAL_MS)
        if settings.auto_sync:
            self.start_sync()
        info(f"Background ready, pid {os.getpid()}")

    def on_display_change(self) -> None:
        """A resolution change can leave the card somewhere unreachable, so pull it back."""
        self.card.rescue_onto_screen()
        self.resume_timer.start(RESUME_DELAY_MS)

    def start_sync(self) -> None:
        threading.Thread(target=self._sync_worker, name="AvC.Sync", daemon=True).start()

    def _sync_worker(self) -> None:
        try:
            result = self.context.sync.run(forced=True)
            # Detailed sync status (state, imported/rejected counts) is logged by
            # sync._record(); here only the Control Center stats view is refreshed.
            self.broadcast(ipc.EVENT_STATS, self.context.engine.stats().to_dict())
        except Exception as exc:  # a failed sync must never take the card down
            error("Sync failed", exc)

    # ------------------------------------------------------------------ card events

    def on_arrow(self) -> None:
        snapshot = self.context.engine.advance()
        self.card.set_word(snapshot)
        self._remember_geometry()
        if snapshot is None:
            return
        self.broadcast(ipc.EVENT_WORD, word_node(snapshot))

    def on_moved(self, x: float, y: float) -> None:
        self.card_geometry = (x, y, float(self.card.width()), float(self.card.height()))
        with self.lock:
            self.context.settings.save(_position_setter(x, y))
        self.broadcast(ipc.EVENT_SETTINGS, self.context.settings.load().to_dict())

    def _remember_geometry(self) -> None:
        self.card_geometry = (float(self.card.x()), float(self.card.y()),
                              float(self.card.width()), float(self.card.height()))

    def _do_set_card_visible(self, visible: bool) -> None:
        if visible:
            self.card.show_without_activating()
            self.card.set_word(self.context.engine.ensure_current())
        else:
            self.card.hide()
        self.mini_visible = visible
        self._remember_geometry()

    def _do_apply_settings(self) -> None:
        settings = self.context.settings.load()
        self.card.apply_settings(settings)
        if settings.x is not None and settings.y is not None:
            self.card.move(int(settings.x), int(settings.y))
        self._remember_geometry()

    def _do_refresh_word(self) -> None:
        self.card.set_word(self.context.engine.ensure_current())

    def _do_reset_position(self) -> None:
        """Parks the card in the top-right corner as if it had never been moved."""
        with self.lock:
            self.context.settings.save(_position_clearer())
        self.card.place(self.context.settings.load())
        with self.lock:
            self.context.settings.save(_position_setter(float(self.card.x()), float(self.card.y())))
        self._remember_geometry()
        self.broadcast(ipc.EVENT_SETTINGS, self.context.settings.load().to_dict())

    # ------------------------------------------------------------------ pipe server

    def broadcast(self, kind: str, data) -> None:
        self.server.broadcast(ipc.event(kind, data))

    def handle_line(self, line: str) -> str:
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            return ipc.response(False, None, f"bad json: {exc}")
        operation = payload.get("op")
        args = payload.get("args") or {}
        try:
            return self.dispatch(operation, args)
        except Exception as exc:
            error(f"op {operation} failed", exc)
            return ipc.response(False, None, f"{type(exc).__name__}: {exc}")

    def dispatch(self, operation: str, args: dict) -> str:
        settings = self.context.settings.load()
        if operation == ipc.OP_PING:
            return ipc.response(True, {"running": True, "version": VERSION, "pid": os.getpid()})
        if operation == ipc.OP_SUBSCRIBE:
            return ipc.response(True, {"subscribed": True})
        if operation == ipc.OP_STATUS:
            payload = status_payload(
                True, self.mini_visible, self.context.engine.current(), self.context.engine.stats(),
                settings, self.context.sync.status().state, self.context.db.path)
            if self.card_geometry is not None:
                x, y, width, height = self.card_geometry
                payload["window"] = {"x": x, "y": y, "width": width, "height": height}
            return ipc.response(True, payload)
        if operation == ipc.OP_STATS:
            return ipc.response(True, self.context.engine.stats().to_dict())
        if operation == ipc.OP_DATA_SUMMARY:
            return ipc.response(True, self.data_summary())
        if operation == ipc.OP_SET_SETTINGS:
            return ipc.response(True, self.apply_settings(args))
        if operation == ipc.OP_SET_LEVELS:
            return ipc.response(True, self.apply_settings({"levels": args.get("levels", [])}))
        if operation == ipc.OP_MINI_VISIBILITY:
            return ipc.response(True, self.set_mini_visible(bool(args.get("visible", True))))
        if operation == ipc.OP_NEXT_WORD:
            snapshot = self.context.engine.advance()
            self.word_refresh_requested.emit()
            self.broadcast(ipc.EVENT_WORD, word_node(snapshot))
            self.broadcast(ipc.EVENT_STATS, self.context.engine.stats().to_dict())
            return ipc.response(True, word_node(snapshot))
        if operation == ipc.OP_RESET_POSITION:
            self.position_reset_requested.emit()
            return ipc.response(True, {"moved": True})
        if operation == ipc.OP_SYNC_NOW:
            self.start_sync()
            return ipc.response(True, {"started": True})
        if operation == ipc.OP_QUIT:
            self.server.broadcast(ipc.event(ipc.EVENT_SHUTDOWN, {"bye": True}))
            threading.Thread(target=self.graceful_stop, name="AvC.Quit", daemon=True).start()
            return ipc.response(True, {"quitting": True})
        return ipc.response(False, None, f"unknown op: {operation}")

    def set_mini_visible(self, visible: bool) -> dict:
        self.card_visibility_requested.emit(visible)
        with self.lock:
            self.context.settings.save(lambda s: setattr(s, "mini_enabled", visible))
        self.broadcast(ipc.EVENT_SETTINGS, self.context.settings.load().to_dict())
        return {"miniVisible": visible}

    def apply_settings(self, args: dict) -> dict:
        with self.lock:
            merged = self.context.settings.load().to_dict()
            merged.update({key: value for key, value in args.items()
                           if key in AppSettings.__dataclass_fields__})
            settings = AppSettings.from_dict(merged)
            self.context.settings.replace(settings)
        self.settings_changed.emit()
        self.broadcast(ipc.EVENT_SETTINGS, settings.to_dict())
        self.broadcast(ipc.EVENT_STATS, self.context.engine.stats().to_dict())
        return settings.to_dict()

    def data_summary(self) -> dict:
        return {
            "total": self.context.words.count(),
            "perLevel": {level: self.context.words.count(level) for level in LEVELS},
            "seen": self.context.state.count_seen(),
            "learned": self.context.state.count_learned(),
            "completed": self.context.state.count_completed(),
            "pendingReviews": self.context.state.count_pending_reviews(),
            "turn": self.context.state.turn,
            "packVersion": self.context.db.get_meta("seeded_pack_version", ""),
        }

    def graceful_stop(self) -> None:
        if self.quitting.is_set():
            return
        self.quitting.set()
        info("Background stopping")
        self.context.checkpoint()
        self.quit_requested.emit()


def _position_setter(x: float, y: float):
    def mutate(settings: AppSettings) -> None:
        settings.x = x
        settings.y = y
    return mutate


def _position_clearer():
    def mutate(settings: AppSettings) -> None:
        settings.x = None
        settings.y = None
    return mutate


def main(argv: list[str] | None = None) -> int:
    hold = SingleInstance.try_acquire("AvC.Background.v1")
    if hold is None:
        info("Second background instance refused")
        return 0

    application = QApplication(argv if argv is not None else sys.argv[1:])
    application.setApplicationName("AvC")
    application.setQuitOnLastWindowClosed(False)
    context = AvcContext()
    background = Background(context)
    background.start()
    code = application.exec()
    context.close()
    hold.release()
    return code


if __name__ == "__main__":
    sys.exit(main())
