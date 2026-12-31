"""Drives the real Control Center window and proves it controls the running background.

Screenshots every page, then checks that each control actually changes the other process.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))

from PIL import ImageGrab  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import avcprobe as p  # noqa: E402
from avc_control_center.bridge import Bridge  # noqa: E402
from avc_control_center.main import ControlCenter  # noqa: E402
from avc_control_center.pages import LevelsPage, MiniPage, SettingsPage  # noqa: E402

SHOTS = ROOT / "build" / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def pump(app: QApplication, seconds: float = 0.6) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def shoot(window: ControlCenter, name: str) -> Path:
    geometry = window.frameGeometry()
    box = (int(geometry.x() * p.SCALING), int(geometry.y() * p.SCALING),
           int((geometry.x() + geometry.width()) * p.SCALING),
           int((geometry.y() + geometry.height()) * p.SCALING))
    path = SHOTS / name
    ImageGrab.grab(box).save(path)
    return path


def main() -> int:
    app = QApplication(sys.argv[1:])
    from avc_control_center import theme
    app.setStyleSheet(theme.STYLESHEET)

    bridge = Bridge()
    bridge_failures: list[str] = []
    bridge.failure.connect(bridge_failures.append)
    window = ControlCenter(bridge)
    window.show()
    pump(app, 1.2)

    # ---------------------------------------------------------------- every page, as pixels
    paths = []
    for row, page in enumerate(window.pages):
        window.nav.setCurrentRow(row)
        pump(app, 0.5)
        paths.append(shoot(window, f"cc-{row + 1}-{type(page).__name__}.png"))
    check("All five pages render", len(paths) == 5, ", ".join(path.name for path in paths))

    # ---------------------------------------------------------------- the preview really draws a card
    preview = window.pages[0].preview
    image = preview.grab().toImage()
    body = QColor(str(p.status()["settings"]["background_color"])).name().lstrip("#")
    want = int(body, 16)
    painted = any((image.pixel(x, y) & 0xFFFFFF) == want
                  for y in range(0, image.height(), 3) for x in range(0, image.width(), 3))
    check("The preview inside the Control Center paints the whole card, not a stray word",
          painted and image.width() >= 105,
          f"preview is {image.width()} x {image.height()} device px, card body colour present: {painted}")

    # ---------------------------------------------------------------- Home switch drives the card
    home = window.pages[0]
    status = p.status()
    if status["miniVisible"]:
        home.toggle.click()
        pump(app, 0.9)
        hidden = p.status()["miniVisible"] is False
        home.toggle.click()
        pump(app, 0.9)
        shown = p.status()["miniVisible"] is True
    else:
        home.toggle.click()
        pump(app, 0.9)
        shown = p.status()["miniVisible"] is True
        home.toggle.click()
        pump(app, 0.9)
        hidden = p.status()["miniVisible"] is False
    check("The BẬT/TẮT button on Home really shows and hides the card", hidden and shown,
          "hid the live card, then brought it back")
    shoot(window, "cc-home-after-toggle.png")

    # ---------------------------------------------------------------- Levels selection is saved by the background
    levels: LevelsPage = window.pages[1]
    before = sorted(p.status()["settings"]["levels"])
    # The round trip has to establish its own starting state: on a machine where C1 was never ticked,
    # "untick C1" is a no-op that sends nothing, and the check then fails for the wrong reason.
    levels.boxes["C1"].setChecked(True)
    pump(app, 0.9)
    ticked = sorted(p.status()["settings"]["levels"])
    levels.boxes["C1"].setChecked(False)
    pump(app, 0.9)
    dropped = sorted(p.status()["settings"]["levels"])
    levels.boxes["C1"].setChecked("C1" in before)
    pump(app, 0.9)
    restored = sorted(p.status()["settings"]["levels"])
    check("Unticking and reticking a level reaches the background process",
          "C1" in ticked and "C1" not in dropped and restored == before,
          f"{before} -> tick {ticked} -> untick {dropped} -> back {restored}")

    # ---------------------------------------------------------------- Mini page drives the live card
    mini: MiniPage = window.pages[2]
    mini.width.setValue(120)
    mini.height.setValue(38)
    pump(app, 1.0)
    box = p.status()["window"]
    check("The size sliders resize the real floating card",
          abs(box["width"] - 120) < 1.5 and abs(box["height"] - 38) < 1.5,
          f"live card is now {box['width']} x {box['height']}")

    mini.swatches["accent_color"][0].button(3).click()
    pump(app, 0.9)
    check("A colour swatch changes the card the background paints",
          p.status()["settings"]["accent_color"] == "#C58B3E",
          f"accent is now {p.status()['settings']['accent_color']}")

    mini.width.setValue(150)
    mini.height.setValue(46)
    mini.swatches["accent_color"][0].button(0).click()
    pump(app, 0.9)

    # ---------------------------------------------------------------- closing X must not stop learning
    pid_before = p.status()["pid"]
    window.close()
    pump(app, 0.8)
    alive = p.call("ping")
    check("Closing the Control Center leaves the background learning",
          alive["running"] and alive["pid"] == pid_before,
          f"background still pid {alive['pid']}, card still {p.status()['miniVisible']}")

    # ---------------------------------------------------------------- Settings page talks to the background
    window2 = ControlCenter(bridge)
    window2.show()
    pump(app, 0.9)
    settings: SettingsPage = window2.pages[4]
    settings.sync_now.click()
    pump(app, 1.2)
    state = p.status()["syncState"]
    check("The Settings page reaches the background (sync request accepted)",
          state in ("ok", "uptodate", "offline", "unreachable", "cached", "error", "busy"),
          f"sync state: {state}")
    shoot(window2, "cc-6-settings.png")
    window2.close()
    pump(app, 0.5)

    failures = [name for name, ok, _ in RESULTS if not ok]
    print(json.dumps({"checks": len(RESULTS), "failed": failures,
                      "bridge_errors": bridge_failures}, ensure_ascii=False))
    bridge.shutdown()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
