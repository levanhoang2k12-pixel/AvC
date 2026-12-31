"""Where AvC keeps its files and how it writes its log.

Everything lives in one folder per user (%LOCALAPPDATA%\\AvC), needs no administrator rights, and
never leaves the machine: AvC stores learning data locally and sends nothing anywhere.
"""

from __future__ import annotations

import datetime as _dt
import os
import sys
import threading
from pathlib import Path

APP_FOLDER_NAME = "AvC"
VERSION = "1.0.0"
PACK_VERSION = "avcpack-1.2.0"

_lock = threading.Lock()
_log_enabled = True


def data_dir() -> Path:
    overlay = os.environ.get("AVC_DATA_DIR", "")
    if overlay:
        return Path(overlay)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / APP_FOLDER_NAME


def database_path() -> Path:
    return data_dir() / "avc.db"


def log_path() -> Path:
    return data_dir() / "logs" / "avc.log"


def sync_cache_dir() -> Path:
    return data_dir() / "sync"


def _bundle_dir() -> Path | None:
    """The PyInstaller one-file extraction folder, or None in a source checkout."""
    meipass = getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else None


def assets_dir() -> Path:
    """Bundled artwork sits next to the program folder, in a checkout and in an install alike."""
    bundle = _bundle_dir()
    if bundle is not None:
        return bundle / "assets"
    here = Path(__file__).resolve().parent.parent
    for candidate in (here.parent / "assets", here / "assets"):
        if candidate.is_dir():
            return candidate
    return here.parent / "assets"


def icon_file() -> Path:
    return assets_dir() / "avc.ico"


def bundled_pack_dir() -> Path:
    """Packs travel with the program: next to the sources in a checkout, inside the app folder once installed."""
    override = os.environ.get("AVC_PACK_DIR", "")
    if override:
        return Path(override)
    bundle = _bundle_dir()
    if bundle is not None:
        candidate = bundle / "data" / "packs"
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate
    here = Path(__file__).resolve().parent.parent
    candidates = [here / "data" / "packs", here.parent / "data" / "packs", Path(__file__).resolve().parent / "packs"]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate
    return candidates[0]


def ensure_data_dir() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    log_path().parent.mkdir(parents=True, exist_ok=True)


def disable_logging() -> None:
    global _log_enabled
    _log_enabled = False


def info(message: str) -> None:
    if not _log_enabled:
        return
    try:
        ensure_data_dir()
        stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with _lock, log_path().open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp}\t{message}\n")
    except OSError:
        # Logging must never take the app down.
        pass


def error(message: str, exception: BaseException | None = None) -> None:
    if exception is None:
        info(f"{message}")
    else:
        info(f"{message} :: {type(exception).__name__}: {exception}")
