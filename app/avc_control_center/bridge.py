"""The Control Center's only door to the rest of AvC: the named pipe.

It never opens the database and never touches the card. Every read and write goes through here, on
one worker thread so requests cannot overtake each other, and results arrive back as Qt signals.
"""

from __future__ import annotations

import queue
import subprocess
import threading

from PySide6.QtCore import QObject, Signal

from avc_core import ipc, launch, startup

REQUEST_TIMEOUT = 4.0


class Bridge(QObject):
    status_ready = Signal(dict)
    summary_ready = Signal(dict)
    settings_ready = Signal(dict)
    word_ready = Signal(dict)
    background_changed = Signal(bool)
    failure = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.client = ipc.PipeClient()
        self._jobs: queue.Queue[tuple | None] = queue.Queue()
        self._stop = threading.Event()
        self.running = False
        self._worker = threading.Thread(target=self._work, name="AvC.CC.Ipc", daemon=True)
        self._worker.start()
        self._listener = threading.Thread(target=self._listen, name="AvC.CC.Events", daemon=True)
        self._listener.start()

    # ------------------------------------------------------------------ plumbing

    def _work(self) -> None:
        while not self._stop.is_set():
            job = self._jobs.get()
            if job is None:
                break
            op, args, sink = job
            try:
                data = self.client.call(op, args)
            except (TimeoutError, ConnectionError, OSError, RuntimeError, ValueError) as exc:
                self.failure.emit(_human(exc))
                self._set_running(False)
                continue
            self._set_running(True)
            if sink is not None:
                try:
                    sink(data)
                except Exception as exc:  # a broken page must not silence the whole bridge
                    self.failure.emit(f"{type(exc).__name__}: {exc}")

    def _listen(self) -> None:
        self.client.listen(self._on_event, self._stop)

    def _on_event(self, payload: dict) -> None:
        kind = payload.get("event")
        data = payload.get("data") or {}
        if kind == ipc.EVENT_WORD:
            self.word_ready.emit(data)
        elif kind == ipc.EVENT_SETTINGS:
            self.settings_ready.emit(data)
        elif kind == ipc.EVENT_STATS:
            self.status_ready.emit({"stats": data})
        elif kind == ipc.EVENT_SHUTDOWN:
            self._set_running(False)

    def _set_running(self, running: bool) -> None:
        if running != self.running:
            self.running = running
            self.background_changed.emit(running)

    # ------------------------------------------------------------------ requests

    def ask_status(self) -> None:
        self._jobs.put((ipc.OP_STATUS, None, self._got_status))

    def ask_summary(self) -> None:
        self._jobs.put((ipc.OP_DATA_SUMMARY, None, self.summary_ready.emit))

    def _got_status(self, data: dict) -> None:
        self.status_ready.emit(data)

    def save_settings(self, changes: dict) -> None:
        self._jobs.put((ipc.OP_SET_SETTINGS, changes, self.settings_ready.emit))

    def save_levels(self, levels: list[str]) -> None:
        self._jobs.put((ipc.OP_SET_LEVELS, {"levels": levels}, self.settings_ready.emit))

    def set_mini_visible(self, visible: bool) -> None:
        self._jobs.put((ipc.OP_MINI_VISIBILITY, {"visible": visible}, self._got_visibility))

    def _got_visibility(self, data: dict) -> None:
        self.ask_status()

    def next_word(self) -> None:
        self._jobs.put((ipc.OP_NEXT_WORD, None, self.word_ready.emit))

    def reset_position(self) -> None:
        self._jobs.put((ipc.OP_RESET_POSITION, None, self._got_status))

    def sync_now(self) -> None:
        self._jobs.put((ipc.OP_SYNC_NOW, None, self._got_status))

    def quit_background(self) -> None:
        self._jobs.put((ipc.OP_QUIT, None, self._got_quit))

    def _got_quit(self, data: dict) -> None:
        self._set_running(False)

    def start_background(self) -> None:
        """Launches the other process if it is not already up; the listener notices when it is."""
        if self.running:
            return
        try:
            subprocess.Popen(launch.background_argv(), close_fds=True)
        except OSError as exc:
            self.failure.emit(f"Không khởi động được AvC Background: {exc}")

    def shutdown(self) -> None:
        self._stop.set()
        self._jobs.put(None)


def _human(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "Không liên lạc được với AvC Background. Hãy bật AvC lại."
    return f"AvC Background trả lời: {exc}"


def autostart_enabled() -> bool:
    return startup.is_enabled(launch.background_command())
