import pathlib

CJK = set(range(0x3000, 0x3100)) | set(range(0x3400, 0x4DC0)) | set(range(0x4E00, 0xA000)) | set(range(0xFF00, 0xFFF0))

for page in sorted(pathlib.Path("website/dist").glob("*.html")):
    text = page.read_text(encoding="utf-8")
    hits = [(i, text[max(0, i - 45):i + 25].replace("\n", " "))
            for i, ch in enumerate(text) if ord(ch) in CJK]
    caps = sorted({w for w in text.split() if any(c.isupper() for c in w[1:]) and w.isalpha()})
    print(f"{page.name:16s} cjk={len(hits):3d} odd-caps={caps[:6]}")
    for _, ctx in hits[:3]:
        print("      ", ctx)
