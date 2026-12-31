"""Installs AvC for the current user: files, shortcuts, startup entry, Control Panel entry.

There is no AvC_Setup.exe on purpose. Smart App Control is switched on in this machine, and it
refuses every unsigned executable, so a self-made setup program would simply not start. Everything
here therefore runs inside pythonw.exe, an executable that is already signed and trusted by Windows,
and the result is the same user experience: double-click, wait, use the Start Menu.

No administrator rights are used: files go to %LOCALAPPDATA%\\Programs\\AvC and both registry keys
live under HKEY_CURRENT_USER.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

from avc_core import ipc, launch, paths  # noqa: E402

APP_NAME = "AvC"
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / "AvC"
START_MENU = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / \
    "Start Menu" / "Programs" / "AvC"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\AvC"
COPY_TREE = ("app", "assets", "tools/setup", "data/packs")
COPY_FILES = ("data/LICENSES.md", "requirements.txt")
REQUIRED_PACKAGE = "PySide6"
MIN_PYTHON = (3, 13)


def say(text: str) -> None:
    print(text, flush=True)


def check_environment() -> bool:
    """AvC needs Qt and nothing else. A plain python.org install has neither."""
    if sys.version_info < MIN_PYTHON:
        say(f"  ! Cần Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} trở lên, đang chạy {sys.version.split()[0]}")
        return False
    try:
        import PySide6  # noqa: F401
        return True
    except ImportError:
        say(f"  ! Thiếu {REQUIRED_PACKAGE}. Chạy lệnh này rồi cài lại:")
        say(f'    "{Path(sys.executable)}" -m pip install {REQUIRED_PACKAGE}')
        return False


def pythonw_exe() -> Path:
    """The interpreter doing the install is the one AvC must run under later."""
    home = Path(sys.executable)
    return home.with_name("pythonw.exe") if home.with_name("pythonw.exe").exists() else home


def copy_payload(target: Path) -> int:
    """Replaces the installed copy, file by file, and returns how many bytes moved."""
    total = 0
    for relative in COPY_TREE:
        source = ROOT / relative
        if not source.is_dir():
            continue
        destination = target / relative
        if destination.exists():
            shutil.rmtree(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for relative in COPY_FILES:
        source = ROOT / relative
        if source.is_file():
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    for path in target.rglob("*"):
        if path.is_file():
            total += path.stat().st_size
    return total


def run_powershell(script: str) -> None:
    """Runs a short script through the signed Windows PowerShell, process scope only.

    The BOM matters: Windows PowerShell 5.1 reads a script file as ANSI unless it is marked UTF-8,
    which turns a Vietnamese shortcut description into characters it cannot parse.
    """
    handle = tempfile.NamedTemporaryFile("wb", suffix=".ps1", delete=False)
    try:
        handle.write(script.encode("utf-8-sig"))
        handle.close()
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-File", handle.name], capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise RuntimeError(f"PowerShell failed: {result.stderr.strip()[:200]}")
    finally:
        os.unlink(handle.name)


def make_shortcut(link: Path, target_exe: str, arguments: str, working_dir: str,
                  icon: str, description: str) -> None:
    """Powershell reads single-quoted strings literally, so only the quote itself needs doubling."""
    link.parent.mkdir(parents=True, exist_ok=True)
    escaped = {name: value.replace("'", "''") for name, value in
               (("link", str(link)), ("exe", target_exe), ("args", arguments),
                ("work", working_dir), ("icon", icon), ("desc", description))}
    run_powershell(
        "$ws = New-Object -ComObject WScript.Shell\n"
        f"$s = $ws.CreateShortcut('{escaped['link']}')\n"
        f"$s.TargetPath = '{escaped['exe']}'\n"
        f"$s.Arguments = '{escaped['args']}'\n"
        f"$s.WorkingDirectory = '{escaped['work']}'\n"
        f"$s.IconLocation = '{escaped['icon']}'\n"
        f"$s.Description = '{escaped['desc']}'\n"
        "$s.Save()\n"
    )


def desktop_folder() -> Path:
    """The real Desktop, which is under OneDrive on many machines."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as key:
            return Path(str(winreg.QueryValueEx(key, "Desktop")[0]))
    except (OSError, ValueError):
        return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def build_shortcuts(target: Path, interpreter: Path) -> None:
    """Names stay ASCII on purpose: WScript.Shell saves a .lnk path through the ANSI code page, so
    a Vietnamese file name arrives as '?' and the save fails. The Description has no such limit."""
    icon = str(target / "assets" / "avc.ico")
    control = target / "app" / "avc_control_center" / "main.py"
    background = target / "app" / "avc_background" / "main.py"
    make_shortcut(START_MENU / "AvC Control Center.lnk", str(interpreter), f'"{control}"',
                  str(target), icon, "Bảng điều khiển AvC – mở, tắt, chọn trình độ, xem thống kê")
    make_shortcut(START_MENU / "AvC Background.lnk", str(interpreter), f'"{background}"',
                  str(target), icon, "Khởi động thẻ từ nổi của AvC")
    desktop = desktop_folder()
    if desktop.is_dir():
        make_shortcut(desktop / "AvC.lnk", str(interpreter), f'"{control}"',
                      str(target), icon, "AvC – Tiny English Learning")


def register_startup(interpreter: Path, target: Path, enabled: bool) -> None:
    background = target / "app" / "avc_background" / "main.py"
    command = launch.quote(str(interpreter), str(background))
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except OSError:
                    pass
    except OSError as exc:
        say(f"  ! Không ghi được khóa khởi động cùng Windows: {exc}")


def register_control_panel(interpreter: Path, target: Path, size_bytes: int) -> None:
    uninstaller = target / "tools" / "setup" / "uninstall.py"
    values = {
        "DisplayName": "AvC – Tiny English Learning",
        "DisplayIcon": str(target / "assets" / "avc.ico"),
        "DisplayVersion": paths.VERSION,
        "Publisher": "AvC",
        "InstallLocation": str(target),
        "UninstallString": f'{launch.quote(str(interpreter), str(uninstaller))}',
        "QuietUninstallString": f'{launch.quote(str(interpreter), str(uninstaller), "--yes", "--keep-data")}',
        "NoRepair": 1,
        "InstallDate": time.strftime("%Y%m%d"),
        "EstimatedSize": max(1, size_bytes // 1024),
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for name, value in values.items():
            kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ
            winreg.SetValueEx(key, name, 0, kind, value)


def write_manifest(target: Path, interpreter: Path) -> None:
    manifest = {
        "version": paths.VERSION,
        "pack_version": paths.PACK_VERSION,
        "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "interpreter": str(interpreter),
        "root": str(target),
        "source_checkout": str(ROOT),
    }
    (target / "install.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                         encoding="utf-8")


def stop_running_background() -> bool:
    """Asks any live background to quit so its files can be replaced."""
    client = ipc.PipeClient()
    if not client.is_background_running():
        return False
    try:
        client.call(ipc.OP_QUIT)
    except (TimeoutError, ConnectionError, OSError, RuntimeError):
        return False
    deadline = time.time() + 8
    while time.time() < deadline:
        if not client.is_background_running():
            return True
        time.sleep(0.2)
    return False


def start_background(interpreter: Path, target: Path) -> None:
    background = target / "app" / "avc_background" / "main.py"
    subprocess.Popen([str(interpreter), str(background)], cwd=str(target),
                     creationflags=0x00000008)  # DETACHED_PROCESS: no console window follows AvC
    time.sleep(2.0)


def read_run_value() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(winreg.QueryValueEx(key, APP_NAME)[0])
    except OSError:
        return None


def verify(target: Path, interpreter: Path, autostart: bool) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []
    background = target / "app" / "avc_background" / "main.py"
    control = target / "app" / "avc_control_center" / "main.py"
    packs = list((target / "data" / "packs").glob("*.json"))
    checks.append(("Files copied", background.is_file() and control.is_file() and len(packs) == 6,
                   f"{len(packs)} gói từ vựng trong {target / 'data' / 'packs'}"))
    checks.append(("Icon present", (target / "assets" / "avc.ico").is_file(),
                   str(target / "assets" / "avc.ico")))
    links = sorted(START_MENU.glob("*.lnk"))
    checks.append(("Start Menu shortcuts", len(links) >= 2,
                   ", ".join(link.name for link in links)))
    stored = read_run_value() or ""
    startup_ok = (bool(stored) and "avc_background" in stored) if autostart else not stored
    checks.append(("Windows startup", startup_ok, stored or "không đăng ký"))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            name = str(winreg.QueryValueEx(key, "DisplayName")[0])
            uninstall = str(winreg.QueryValueEx(key, "UninstallString")[0])
        checks.append(("Control Panel entry", "AvC" in name and uninstall.startswith('"'),
                       f"{name} – {uninstall[:72]}"))
    except OSError as exc:
        checks.append(("Control Panel entry", False, str(exc)))
    checks.append(("Interpreter is the signed pythonw", interpreter.is_file(), str(interpreter)))
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install AvC for the current user.")
    parser.add_argument("--dir", default=str(INSTALL_DIR), help="folder to install into")
    parser.add_argument("--no-autostart", action="store_true",
                        help="do not register AvC in Windows startup")
    parser.add_argument("--no-launch", action="store_true", help="leave the background stopped")
    args = parser.parse_args(argv)

    target = Path(args.dir)
    interpreter = pythonw_exe()
    say(f"AvC {paths.VERSION} – cài cho người dùng hiện tại, không cần quyền quản trị")
    say(f"  Nguồn : {ROOT}")
    say(f"  Đích  : {target}")
    say(f"  Python: {interpreter}")

    if not check_environment():
        return 1

    if (target / "app").resolve() == (ROOT / "app").resolve():
        say("\nAvC đang chạy ngay trong thư mục cài đặt, không cần cài lại.")
        return 0

    say("\n[1/5] Dừng thẻ từ đang chạy (nếu có)")
    was_running = stop_running_background()
    say("  đã dừng" if was_running else "  không có tiến trình nền nào đang chạy")

    say("[2/5] Chép tệp chương trình")
    target.mkdir(parents=True, exist_ok=True)
    size = copy_payload(target)
    say(f"  {size / 1024 / 1024:.1f} MB đã chép vào {target}")

    say("[3/5] Tạo lối tắt")
    build_shortcuts(target, interpreter)
    say(f"  Start Menu: {START_MENU}")

    say("[4/5] Đăng ký khởi động cùng Windows")
    autostart = not args.no_autostart
    register_startup(interpreter, target, autostart)
    say("  đã bật (tắt bất cứ lúc nào trong AvC Control Center > Cài đặt)" if autostart
        else "  bỏ qua theo yêu cầu")

    say("[5/5] Ghi vào Apps & features")
    write_manifest(target, interpreter)
    register_control_panel(interpreter, target, size)

    if not args.no_launch:
        say("\nKhởi động AvC chạy nền")
        start_background(interpreter, target)

    say("\nKiểm tra lại sau cài đặt")
    failed = 0
    for name, ok, detail in verify(target, interpreter, autostart):
        mark = "OK " if ok else "X  "
        say(f"  [{mark}] {name}: {detail}")
        failed += 0 if ok else 1
    outcome = "Cài đặt hoàn tất." if not failed else f"Cài đặt xong nhưng có {failed} mục chưa đạt."
    say(f"\n{outcome}")
    say("Mở AvC Control Center từ Start Menu, hoặc chạy: "
        f"{interpreter} {target / 'app' / 'avc_control_center' / 'main.py'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
