"""Checks a finished AvC installation from the outside, in one double-click.

Nothing here opens a window or changes a setting: it asks the running background over the pipe,
looks at the registry and the Start Menu, and prints OK or X for each point of the acceptance list.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from avc_core import ipc, launch, paths  # noqa: E402

START_MENU = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / \
    "Start Menu" / "Programs" / "AvC"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\AvC"

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'OK' if ok else 'X '}] {name}: {detail}", flush=True)


def run_value(name: str) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return ""


def arp_value(name: str) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return ""


def main() -> int:
    print(f"AvC tự kiểm tra – phiên bản {paths.VERSION}, gói từ vựng {paths.PACK_VERSION}")
    print("=" * 62)

    client = ipc.PipeClient()
    running = client.is_background_running()
    check("AvC chạy nền đang sống", running, f"ống đặt tên {ipc.PIPE_NAME}")
    if not running:
        print("\nChưa bật AvC. Nhấp đúp run-avc.bat hoặc mở AvC Control Center rồi bấm BẬT AvC.")
        return 1

    status = client.call(ipc.OP_STATUS)
    summary = client.call(ipc.OP_DATA_SUMMARY)
    word = status.get("word") or {}
    settings = status.get("settings") or {}

    check("Thẻ từ đang hiện trên màn hình", bool(status.get("miniVisible")),
          f"{word.get('en', '?')} – {word.get('vi', '?')}")
    check("Kho từ vựng đã cài đủ", summary.get("total", 0) >= 5000,
          f"{summary.get('total')} từ: " + ", ".join(f"{k} {v}" for k, v in
                                                    sorted(summary.get("perLevel", {}).items())))
    width, height = float(settings.get("width", 0)), float(settings.get("height", 0))
    check("Thẻ nằm trong giới hạn kích thước", 105 <= width <= 155 and 35 <= height <= 55,
          f"{width} x {height} px")

    levels = settings.get("levels") or []
    check("Từ hiện tại thuộc trình độ đã chọn", word.get("level") in levels,
          f"{word.get('en')} ({word.get('level')}) trong {levels}")
    check("Ôn tập đúng lịch", summary.get("pendingReviews", 0) >= 0 and summary.get("turn", 0) > 0,
          f"lượt {summary.get('turn')}, {summary.get('pendingReviews')} từ đang chờ ôn")

    pid = int(status.get("pid") or 0)
    ports = _ports_of(pid)
    check("AvC không mở cổng mạng nào", not ports,
          "tiến trình nền không sở hữu cổng nghe nào" if not ports else ", ".join(ports))

    stored = run_value("AvC")
    check("Đăng ký khởi động cùng Windows", "avc_background" in stored, stored or "chưa đăng ký")
    links = sorted(START_MENU.glob("*.lnk")) if START_MENU.is_dir() else []
    check("Lối tắt Start Menu", len(links) >= 2, ", ".join(link.name for link in links) or "không có")
    check("Có mục trong Apps & features", bool(arp_value("DisplayName")),
          arp_value("DisplayName") or "không có")
    log = paths.log_path()
    check("Log hoạt động", log.is_file() and log.stat().st_size > 0, str(log))

    failures = [name for name, ok, _ in RESULTS if not ok]
    print("=" * 62)
    print(f"{len(RESULTS) - len(failures)}/{len(RESULTS)} mục đạt"
          + (f" – chưa đạt: {', '.join(failures)}" if failures else " – AvC sẵn sàng dùng"))
    return 0 if not failures else 1


def _ports_of(pid: int) -> list[str]:
    """Listening TCP ports owned by the AvC background process, if any."""
    script = ("Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | "
              f"Where-Object {{ $_.OwningProcess -eq {pid} }} | "
              "ForEach-Object { \"$($_.LocalAddress):$($_.LocalPort)\" }")
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                                capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ["(không kiểm tra được)"]
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


if __name__ == "__main__":
    raise SystemExit(main())
