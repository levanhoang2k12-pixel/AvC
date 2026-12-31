"""Per-user startup registration and the guard that stops two AvC backgrounds from fighting."""

from __future__ import annotations

import ctypes
import os
import winreg

from . import paths

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AvC"
SUFFIX_ENV = "AVC_INSTANCE_SUFFIX"


def instance_suffix() -> str:
    """Suffix for the mutex and pipe names, set only by tests (see ipc.PIPE_NAME)."""
    return os.environ.get(SUFFIX_ENV, "")


def read_command() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return None


def is_enabled(command: str) -> bool:
    stored = read_command()
    if not stored:
        return False
    return stored.replace("/", "\\").strip().casefold() in command.replace("/", "\\").strip().casefold() or \
        command.replace("/", "\\").strip().casefold() in stored.replace("/", "\\").strip().casefold()


def set_enabled(enabled: bool, command: str) -> bool:
    """HKCU only, so AvC never asks for administrator rights."""
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except OSError:
                    pass
        return True
    except OSError as exc:
        paths.error(f"Could not {'enable' if enabled else 'disable'} Windows startup", exc)
        return False


class SingleInstance:
    """A named local mutex: opening AvC twice must not create two floating cards."""

    def __init__(self, handle):
        self._handle = handle

    @classmethod
    def try_acquire(cls, name: str) -> "SingleInstance | None":
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, f"Local\\{name}{instance_suffix()}")
        if not handle:
            return None
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return None
        return cls(handle)

    def release(self) -> None:
        if self._handle:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None
