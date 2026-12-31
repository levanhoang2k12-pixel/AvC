"""Both AvC windows launched the way a learner actually launches them: a file path.

The Start Menu shortcut, `run-avc.bat` and the HKCU Run key all execute
`pythonw.exe <...>\\main.py`. That is *not* the same as `python -m avc_background.main`: run as a file,
the script has no parent package, so one `from . import theme` aborts the process before any window is
created. With `pythonw.exe` there is no console either, so all the learner sees is a double-click that
does nothing. Every earlier check used `-m`, which is why this survived until someone actually clicked
the icon.

The two entry points refuse to start a second time (single-instance guard), and that guard used to make
this test harmless while it was actually dangerous: run while a learner's AvC was live, the child walked
straight into the real instance's pipe and database. So every child here runs with its own mutex/pipe
suffix and its own data folder, and the assertion gets stronger as a result — a window must genuinely
come up. The failure this test exists for is a traceback, never a quiet exit.

Run with:  python tests/test_entrypoints.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
CASES = (
    ("AvC Background", APP / "avc_background" / "main.py"),
    ("AvC Control Center", APP / "avc_control_center" / "main.py"),
)
ALIVE_SECONDS = 8.0

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def run_by_path(script: Path, sandbox: Path) -> tuple[int | None, str]:
    """Start the file the way the shortcut does: as a path, from an unrelated working directory."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", AVC_INSTANCE_SUFFIX=".entrypoint-test",
               AVC_DATA_DIR=str(sandbox))
    proc = subprocess.Popen([sys.executable, str(script)], cwd=str(ROOT.parent),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
    deadline = time.time() + ALIVE_SECONDS
    while proc.poll() is None and time.time() < deadline:
        time.sleep(0.2)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        return None, ""
    return proc.returncode, (proc.stderr.read() or "") if proc.stderr else ""


def tracebacks(text: str) -> list[str]:
    return [line for line in text.splitlines() if line and not line.startswith(" ")] if "Traceback" in text else []


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="avc-entrypoints-") as sandbox:
        sandbox_path = Path(sandbox)
        for label, script in CASES:
            if not script.exists():
                check(f"{label} exists at its launch path", False, str(script))
                continue
            code, err = run_by_path(script, sandbox_path)
            crash = tracebacks(err)
            if crash:
                detail = f"exit {code}: {crash[-1]}"
            elif code is None:
                detail = f"window stayed up for {ALIVE_SECONDS:.0f} s"
            else:
                detail = f"exit {code} with no traceback, but no window either"
            check(f"{label} starts from a file path", code is None, detail)

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} tests passed ({time.strftime('%Y-%m-%d %H:%M:%S')})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
