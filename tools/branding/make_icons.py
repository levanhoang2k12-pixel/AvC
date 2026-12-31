"""Build AvC's icon family from the supplied rounded-square brand mark.

Run:
    python tools/branding/make_icons.py

Inputs:
    assets/avc-logo.png       finished square brand mark (preferred)
    assets/avc-logo-src.png    original supplied artwork, used only as fallback

Outputs:
    assets/avc.ico            Windows icon for the app, shortcuts and taskbar
    assets/brand/avc-192.png
    assets/brand/avc-256.png
    assets/brand/avc-512.png
    assets/brand/avc-1024.png
    assets/brand/wordmark.png horizontal lockup for the website and README
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "brand"
LOGO = ROOT / "assets" / "avc-logo.png"
LOGO_FALLBACK = ROOT / "assets" / "avc-logo-src.png"
ICO = ROOT / "assets" / "avc.ico"

DARK_GREEN = (22, 101, 52, 255)
MID_GREEN = (22, 163, 74, 255)
RADIUS_RATIO = 0.24


def rounded_square(mark: Image.Image, size: int) -> Image.Image:
    """Crop to a centered square and apply a transparent rounded-square mask."""
    mark = mark.convert("RGBA")
    side = min(mark.size)
    left = (mark.width - side) // 2
    top = (mark.height - side) // 2
    mark = mark.crop((left, top, left + side, top + side)).resize(
        (size, size), Image.LANCZOS
    )

    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        (0, 0, size - 1, size - 1),
        radius=max(8, int(size * RADIUS_RATIO)),
        fill=255,
    )
    transparent = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    transparent.paste(mark, (0, 0), mask)
    return transparent


def base_mark() -> Image.Image:
    source = LOGO if LOGO.exists() else LOGO_FALLBACK
    return rounded_square(Image.open(source), 1024)


def write_ico(mark: Image.Image) -> None:
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    mark.save(ICO, format="ICO", sizes=[(size, size) for size in sizes])


def write_wordmark(mark: Image.Image) -> None:
    tile = Image.new("RGBA", (1500, 420), (0, 0, 0, 0))
    icon = rounded_square(mark, 300)
    tile.alpha_composite(icon, (60, 60))
    draw = ImageDraw.Draw(tile)

    title_font = ImageFont.truetype("segoeuib.ttf", 190)
    subtitle_font = ImageFont.truetype("segoeui.ttf", 62)
    draw.text((420, 72), "AvC", font=title_font, fill=DARK_GREEN)
    draw.text((428, 270), "Tiny English Learning", font=subtitle_font, fill=MID_GREEN)
    tile.save(OUT / "wordmark.png")


def write_pngs(mark: Image.Image) -> None:
    for size in (192, 256, 512, 1024):
        rounded_square(mark, size).save(OUT / f"avc-{size}.png")
    write_wordmark(mark)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ICO.parent.mkdir(parents=True, exist_ok=True)
    mark = base_mark()
    write_ico(mark)
    write_pngs(mark)
    print(f"wrote {ICO} and {len(list(OUT.glob('*.png')))} png files into {OUT}")


if __name__ == "__main__":
    main()
