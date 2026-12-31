"""Builds the downloadable installer: website/dist/download/AvC-Setup-<version>.zip

The manifest is explicit on purpose. A folder walk would ship `__pycache__`, the lexicon working
files and the website itself, and the learner's first double-click would run a stale `.pyc`.

Run from the repository root:  python tools/build_setup_zip.py
"""

from __future__ import annotations

import hashlib
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "website" / "dist" / "download"
PREFIX = "AvC-1.0.0"

FILES = (
    "README.md", "requirements.txt",
    "install-avc.bat", "uninstall-avc.bat", "run-avc.bat", "check-avc.bat",
    "data/LICENSES.md",
    "app/avc_background/__init__.py", "app/avc_background/main.py", "app/avc_background/mini.py",
    "app/avc_control_center/__init__.py", "app/avc_control_center/bridge.py",
    "app/avc_control_center/main.py", "app/avc_control_center/pages.py", "app/avc_control_center/theme.py",
    "app/avc_core/__init__.py", "app/avc_core/card_painter.py", "app/avc_core/context.py",
    "app/avc_core/database.py", "app/avc_core/engine.py", "app/avc_core/ipc.py", "app/avc_core/launch.py",
    "app/avc_core/model.py", "app/avc_core/packs.py", "app/avc_core/paths.py", "app/avc_core/placement.py",
    "app/avc_core/startup.py", "app/avc_core/store.py", "app/avc_core/sync.py",
    "assets/avc.ico", "assets/brand/avc-192.png", "assets/brand/avc-256.png", "assets/brand/avc-512.png",
    "assets/brand/avc-1024.png", "assets/brand/wordmark.png",
    "data/packs/a1.json", "data/packs/a2.json", "data/packs/b1.json", "data/packs/b2.json",
    "data/packs/c1.json", "data/packs/c2.json",
    "docs/HUONG-DAN-CAI-DAT.md", "docs/HUONG-DAN-CAP-NHAT.md", "docs/HUONG-DAN-PHAT-HANH.md",
    "docs/HUONG-DAN-SU-DUNG.md", "docs/KIEM-THU.md",
    "scripts/avcprobe.py", "scripts/selfcheck.py", "scripts/verify_control_center.py",
    "scripts/verify_isolation.py", "scripts/verify_mini.py", "scripts/verify_sync.py",
    "tools/setup/install.py", "tools/setup/uninstall.py",
)


def main() -> int:
    missing = [name for name in FILES if not (ROOT / name).exists()]
    if missing:
        print("missing from the repository: " + ", ".join(missing))
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{PREFIX.replace('AvC-', 'AvC-Setup-')}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(FILES):
            archive.write(ROOT / name, f"{PREFIX}/{name}")

    data = target.read_bytes()
    print(f"{target.relative_to(ROOT)}  {len(data)} bytes  {len(FILES)} entries")
    print(hashlib.sha256(data).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
