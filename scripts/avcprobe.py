"""External driver used to verify the running app: asks the pipe, clicks the card, screenshots it.

Nothing here ships to the learner; it exists so acceptance claims can be backed by real pixels.
"""

from __future__ import annotations

import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from avc_core import ipc  # noqa: E402
from PIL import ImageGrab  # noqa: E402

# PIL marks the process DPI-aware, so everything below is in physical pixels: one coordinate space
# for the screen grab, SendInput and WindowFromPoint.
ctypes.windll.user32.SetProcessDPIAware()

SCALING = 1.25  # this laptop runs at 125% - Qt works in DIPs, the screen grab is in physical pixels


def call(op: str, args: dict | None = None) -> dict:
    return ipc.PipeClient().call(op, args)


def status() -> dict:
    return call("status")


def foreground_title() -> str:
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    buffer = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, 512)
    return buffer.value or "(none)"


INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def move(dip_x: float, dip_y: float) -> None:
    """SetCursorPos takes physical pixels and is the only movement Qt's Tool window accepts here.

    SendInput with MOVE|ABSOLUTE|VIRTUALDESK moves the hardware cursor but Qt never sees a
    WM_MOUSEMOVE over the card, so clicks land on nothing.
    """
    if not ctypes.windll.user32.SetCursorPos(int(dip_x * SCALING), int(dip_y * SCALING)):
        raise OSError(f"SetCursorPos failed: {ctypes.get_last_error()}")
    time.sleep(0.06)


def _button(flags: int) -> None:
    payload = INPUT()
    payload.type = INPUT_MOUSE
    payload.mi = MOUSEINPUT(0, 0, 0, flags, 0, None)
    if ctypes.windll.user32.SendInput(1, ctypes.byref(payload), ctypes.sizeof(INPUT)) != 1:
        raise OSError(f"SendInput failed: {ctypes.get_last_error()}")
    time.sleep(0.05)


def click(dip_x: float, dip_y: float) -> None:
    move(dip_x, dip_y)
    _button(MOUSEEVENTF_LEFTDOWN)
    _button(MOUSEEVENTF_LEFTUP)


def drag(dip_x1: float, dip_y1: float, dip_x2: float, dip_y2: float) -> None:
    move(dip_x1, dip_y1)
    _button(MOUSEEVENTF_LEFTDOWN)
    for step in range(1, 11):
        move(dip_x1 + (dip_x2 - dip_x1) * step / 10, dip_y1 + (dip_y2 - dip_y1) * step / 10)
    _button(MOUSEEVENTF_LEFTUP)
    time.sleep(0.1)


def card_box(payload: dict) -> dict:
    """The rectangle the background itself reports for the card, in DIPs."""
    if "window" in payload:
        return payload["window"]
    settings = payload["settings"]
    return {"x": settings["x"] or 1374.0, "y": settings["y"] or 12.0,
            "width": settings["width"], "height": settings["height"]}


def shot(path: str, payload: dict) -> str:
    """Crops the card out of the desktop at the position the background itself reports."""
    box = card_box(payload)
    x = box["x"] * SCALING
    y = box["y"] * SCALING
    w = box["width"] * SCALING + 4
    h = box["height"] * SCALING + 4
    image = ImageGrab.grab((int(x) - 2, int(y) - 2, int(x + w) + 2, int(y + h) + 2))
    image.save(path)
    return path


def arrow_center(payload: dict) -> tuple[float, float]:
    """The small circle on the right edge of the card, in DIPs."""
    box = card_box(payload)
    return box["x"] + box["width"] - 15.0, box["y"] + box["height"] / 2.0


def body_center(payload: dict) -> tuple[float, float]:
    box = card_box(payload)
    return box["x"] + box["width"] * 0.35, box["y"] + box["height"] / 2.0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1))
    elif command == "call":
        print(json.dumps(call(sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else None),
                         ensure_ascii=False))
    elif command == "shot":
        print(shot(sys.argv[2], status()))
    elif command == "press":
        data = status()
        click(*arrow_center(data))
        print(json.dumps(call("status")["word"], ensure_ascii=False))
    elif command == "drag":
        data = status()
        box = card_box(data)
        drag(*body_center(data), box["x"] + 300.0, box["y"] + 200.0)
        print(json.dumps(call("status")["window"], ensure_ascii=False))
    elif command == "focus":
        print(foreground_title())
