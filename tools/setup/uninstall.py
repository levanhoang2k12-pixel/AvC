"""Removes AvC again: startup entry, shortcuts, Control Panel entry, program files.

The learning data is never deleted silently. The user is asked, in Vietnamese, whether the words
already learned should stay on the machine, because deleting them throws away real study history.

When this script runs from inside the folder it must delete, it hands the last step to a detached
helper: a running pythonw keeps its own __pycache__ mapped, and Windows refuses to delete a mapped
file until the process is gone.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import winreg
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "app"))

from avc_core import ipc  # noqa: E402

APP_NAME = "AvC"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\AvC"
START_MENU = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / \
    "Start Menu" / "Programs" / "AvC"
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / "AvC"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "AvC"
DETACHED_PROCESS = 0x00000008
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

kernel32 = ctypes.windll.kernel32
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
kernel32.CloseHandle.restype = ctypes.c_bool
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]


def say(text: str) -> None:
    print(text, flush=True)


def mark(ok: bool) -> str:
    return "OK " if ok else "X  "


def installed_root() -> Path | None:
    """The folder the installer created, or None.

    A folder is only trusted when it carries the install.json the installer writes, so running this
    script straight from a source checkout can never point the deletion at the sources themselves.
    """
    for candidate in (ROOT, INSTALL_DIR):
        manifest = candidate / "install.json"
        if manifest.is_file():
            try:
                root = Path(str(json.loads(manifest.read_text(encoding="utf-8"))["root"]))
            except (OSError, ValueError, KeyError):
                return None
            return root if (root / "install.json").is_file() else None
    return None


def stop_background() -> str:
    client = ipc.PipeClient()
    if not client.is_background_running():
        return "không có tiến trình nền nào đang chạy"
    try:
        client.call(ipc.OP_QUIT)
    except (TimeoutError, ConnectionError, OSError, RuntimeError) as exc:
        return f"không dừng được qua ống đặt tên ({type(exc).__name__})"
    deadline = time.time() + 10
    while time.time() < deadline:
        if not client.is_background_running():
            return "đã dừng AvC chạy nền"
        time.sleep(0.2)
    return "AvC chạy nền không phản hồi lệnh dừng"


def live_avc_processes() -> list[str]:
    script = ("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | "
              "Where-Object { $_.CommandLine -like '*avc_background*main.py*' -or "
              "$_.CommandLine -like '*avc_control_center*main.py*' } | "
              "ForEach-Object { \"$($_.ProcessId)\" }")
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def remove_registry() -> list[tuple[str, bool]]:
    results: list[tuple[str, bool]] = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        results.append(("Khởi động cùng Windows đã bỏ", True))
    except OSError as exc:
        results.append((f"Khởi động cùng Windows: {exc}", False))
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
        results.append(("Mục Apps & features đã xóa", True))
    except FileNotFoundError:
        results.append(("Mục Apps & features đã xóa", True))
    except OSError as exc:
        results.append((f"Mục Apps & features: {exc}", False))
    return results


def desktop_folder() -> Path:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as key:
            return Path(str(winreg.QueryValueEx(key, "Desktop")[0]))
    except (OSError, ValueError):
        return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def remove_shortcuts() -> list[tuple[str, bool]]:
    results: list[tuple[str, bool]] = []
    for path in (START_MENU, desktop_folder() / "AvC.lnk"):
        try:
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
            results.append((f"Đã xóa {path}", True))
        except OSError as exc:
            results.append((f"{path}: {exc}", False))
    return results


def learned_words() -> int:
    try:
        with sqlite3.connect(f"file:{DATA_DIR / 'avc.db'}?mode=ro", uri=True, timeout=2.0) as handle:
            return int(handle.execute("select count(*) from words").fetchone()[0])
    except Exception:  # a missing or locked database simply means "nothing obvious to show"
        return 0


def delete_data_chosen(interactive: bool) -> bool:
    if not DATA_DIR.exists():
        return False
    say(f"\nThư mục dữ liệu học: {DATA_DIR}")
    say(f"  {learned_words()} từ đã được ghi nhận, kèm toàn bộ lịch sử ôn tập.")
    if not interactive:
        say("  Giữ lại toàn bộ (mặc định khi chạy tự động).")
        return False
    say("  Xóa luôn dữ liệu học không? Gõ x rồi Enter để xóa, chỉ Enter để giữ lại.")
    try:
        answer = input("  > ").strip().lower()
    except EOFError:
        answer = ""
    return answer in ("x", "yes", "y", "delete")


def pid_exists(pid: int) -> bool:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    kernel32.CloseHandle(handle)
    return True


def purge(target: Path, waiter_pid: int = 0) -> bool:
    if waiter_pid:
        deadline = time.time() + 30
        while time.time() < deadline:
            if not pid_exists(waiter_pid):
                break
            time.sleep(0.2)
    for _ in range(12):
        try:
            shutil.rmtree(target)
            return True
        except OSError:
            time.sleep(0.5)
    return not target.exists()


def spawn_purge(target: Path) -> None:
    """Deletes the folder this script lives in, once this process has exited."""
    helper = Path(os.environ.get("TEMP", ".")) / "avc_uninstall_purge.py"
    helper.write_text(
        "import shutil, sys, time\n"
        "from ctypes import wintypes\n"
        "target, waiter = sys.argv[1], int(sys.argv[2])\n"
        "kernel32 = __import__('ctypes').windll.kernel32\n"
        "kernel32.OpenProcess.restype = wintypes.HANDLE\n"
        "kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]\n"
        "deadline = time.time() + 30\n"
        "while time.time() < deadline:\n"
        "    if not kernel32.OpenProcess(0x1000, False, waiter):\n"
        "        break\n"
        "    time.sleep(0.2)\n"
        "for _ in range(120):\n"
        "    try:\n"
        "        shutil.rmtree(target)\n"
        "        break\n"
        "    except OSError:\n"
        "        time.sleep(0.5)\n",
        encoding="utf-8")
    compile(helper.read_text(encoding="utf-8"), str(helper), "exec")
    subprocess.Popen([sys.executable, str(helper), str(target), str(os.getpid())],
                     close_fds=True, creationflags=DETACHED_PROCESS)


def inside_target(target: Path) -> bool:
    try:
        HERE.resolve().relative_to(target.resolve())
        return True
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Uninstall AvC for the current user.")
    parser.add_argument("--yes", action="store_true", help="do not ask anything")
    parser.add_argument("--keep-data", action="store_true", help="keep the learning folder")
    parser.add_argument("--delete-data", action="store_true", help="delete the learning folder")
    parser.add_argument("--purge-dir", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.purge_dir:
        ok = purge(Path(args.purge_dir))
        say(f"  {'đã xóa' if ok else 'còn sót'} {args.purge_dir}")
        return 0 if ok else 1

    target = installed_root()
    interactive = sys.stdin.isatty() and not args.yes
    say("AvC – gỡ cài đặt cho người dùng hiện tại, không cần quyền quản trị")
    say(f"  Thư mục chương trình: {target}" if target else
        "  Không tìm thấy bản cài đặt (không có install.json) – chỉ dọn registry và lối tắt")

    say("\n[1/5] Dừng AvC chạy nền")
    say("  " + stop_background())

    say("\n[2/5] Bỏ khởi động cùng Windows và mục Apps & features")
    for label, ok in remove_registry():
        say(f"  [{mark(ok)}] {label}")

    say("\n[3/5] Xóa lối tắt")
    for label, ok in remove_shortcuts():
        say(f"  [{mark(ok)}] {label}")

    delete_data = args.delete_data or (delete_data_chosen(interactive) and not args.keep_data)

    say("\n[4/5] Xóa thư mục chương trình")
    if target is None or not target.exists():
        say("  không có thư mục chương trình để xóa")
    elif inside_target(target):
        spawn_purge(target)
        say(f"  đã giao tiến trình phụ xóa {target} sau khi lệnh này thoát")
    elif purge(target):
        say(f"  đã xóa {target}")
    else:
        say(f"  ! còn sót {target}, hãy xóa thủ công")

    say("\n[5/5] Dữ liệu học")
    if delete_data:
        shutil.rmtree(DATA_DIR, ignore_errors=True)
        say(f"  [{mark(not DATA_DIR.exists())}] {DATA_DIR}")
    else:
        say(f"  giữ nguyên {DATA_DIR} (cài lại AvC sẽ học tiếp đúng từ đó)")

    leftovers = live_avc_processes()
    run_value = read_run_value()
    say("\nKiểm tra lại sau gỡ cài đặt")
    detail = "; pid " + ", ".join(leftovers) if leftovers else ""
    say(f"  [{mark(not leftovers)}] Không còn tiến trình AvC nào{detail}")
    say(f"  [{mark(not run_value)}] Khóa khởi động sạch{(' — ' + run_value) if run_value else ''}")
    say(f"  [{mark(not START_MENU.exists())}] Lối tắt Start Menu đã xóa")
    return 0


def read_run_value() -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(winreg.QueryValueEx(key, APP_NAME)[0])
    except OSError:
        return ""


if __name__ == "__main__":
    sys.exit(main())
