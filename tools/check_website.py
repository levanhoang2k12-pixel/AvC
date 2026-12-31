"""Checks that every page in website/dist resolves: local links, images, scripts and feed files.

Run with:  python tools/check_website.py
"""

from __future__ import annotations

import pathlib
import re
import sys

DIST = pathlib.Path(__file__).resolve().parents[1] / "website" / "dist"
ATTR = re.compile(r"""(?:href|src|data-src)\s*=\s*["']([^"'#?]+)["']""")
INLINE = re.compile(r"""(?:fetch|open|get)\s*\(\s*["']([^"']+)["']""")

pages = sorted(DIST.rglob("*.html"))
problems: list[str] = []
checked = 0

for page in pages:
    text = page.read_text(encoding="utf-8")
    for target in set(ATTR.findall(text)) | set(INLINE.findall(text)):
        if target.startswith(("http:", "https:", "mailto:", "data:", "//")):
            continue
        checked += 1
        if not (DIST / target).exists():
            problems.append(f"{page.name}: thiếu {target}")
    for title in re.findall(r"<title>(.*?)</title>", text, flags=re.S):
        if len(title) > 70:
            problems.append(f"{page.name}: tiêu đề dài {len(title)} ký tự")
    if text.count("<html") != 1 or "</html>" not in text:
        problems.append(f"{page.name}: không phải một trang HTML hoàn chỉnh")
    if 'lang="vi"' not in text:
        problems.append(f"{page.name}: thiếu lang")
    if 'name="viewport"' not in text:
        problems.append(f"{page.name}: thiếu viewport")
    if not re.search(r'<meta name="description"', text):
        problems.append(f"{page.name}: thiếu mô tả")

index = DIST / "index.html"
for page in pages:
    if f'href="{page.name}"' not in index.read_text(encoding="utf-8") and page.name != "index.html":
        problems.append(f"index.html không liên kết tới {page.name}")

forbidden = [p for p in DIST.rglob("*") if p.is_file() and p.suffix in {".map", ".ts"}]
problems += [f"tệp không nên publish: {p.relative_to(DIST)}" for p in forbidden]

files = [p for p in DIST.rglob("*") if p.is_file()]
size = sum(p.stat().st_size for p in files)
print(f"{len(pages)} trang · {len(files)} tệp · {size / 1024:.0f} KiB · {checked} liên kết nội bộ đã soi")
for problem in problems:
    print("  X ", problem)
print("PASS" if not problems else f"{len(problems)} vấn đề")
sys.exit(1 if problems else 0)
