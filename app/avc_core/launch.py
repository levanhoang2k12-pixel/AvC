"""How the two AvC processes are actually started on this machine.

There is no installer executable and no .py file association, so every entry point is
`pythonw.exe` plus the absolute path of a script. Keeping that in one place means the registry
Run key, the shortcuts and the Control Center all launch exactly the same command.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent


def frozen() -> bool:
    """True inside the PyInstaller one-file build (``AvC.exe``)."""
    return bool(getattr(sys, "frozen", False))


def pythonw() -> Path:
    """The windowed interpreter of the same build that is running right now."""
    home = Path(sys.executable)
    if frozen():
        return home
    windowed = home.with_name("pythonw.exe")
    return windowed if windowed.exists() else home


def quote(*parts: str) -> str:
    return " ".join(f'"{part}"' for part in parts)


def script_command(script_name: str) -> str:
    return quote(str(pythonw()), str(APP_DIR / script_name))


def script_argv(script_name: str) -> list[str]:
    """The same command as a real argument list, so nothing ever goes through a shell."""
    return [str(pythonw()), str(APP_DIR / script_name)]


def background_command() -> str:
    if frozen():
        return quote(sys.executable, "--background")
    return script_command("avc_background\\main.py")


def background_argv() -> list[str]:
    if frozen():
        return [sys.executable, "--background"]
    return script_argv("avc_background/main.py")


def control_center_command() -> str:
    if frozen():
        return quote(sys.executable)
    return script_command("avc_control_center\\main.py")


def control_center_argv() -> list[str]:
    if frozen():
        return [sys.executable]
    return script_argv("avc_control_center/main.py")


def data_environment() -> dict[str, str]:
    return {"AVC_DATA_DIR": os.environ.get("AVC_DATA_DIR", "")}
