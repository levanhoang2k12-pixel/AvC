"""Draws AvC's avocado mark and writes every icon size the app, the shortcut and the site need.

Run: python tools/branding/make_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "brand"
ICO = ROOT / "assets" / "avc.ico"
CANVAS = 1024

LEAF = (127, 166, 91)
AVOCADO = (91, 140, 90)
DEEP = (35, 64, 43)
FLESH = (243, 240, 214)
RIND = (60, 92, 55)
PIT = (151, 111, 62)
LIGHT_LEAF = (168, 198, 134)


def rounded(draw: ImageDraw.ImageDraw, box, radius: int, fill) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def base_mark() -> Image.Image:
    image = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    rounded(draw, (0, 0, CANVAS - 1, CANVAS - 1), 220, LEAF)
    band = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    band_draw = ImageDraw.Draw(band)
    band_draw.ellipse((-260, 620, CANVAS + 260, CANVAS + 520), fill=(*AVOCADO, 130))
    image = Image.alpha_composite(image, band.filter(ImageFilter.GaussianBlur(60)))
    draw = ImageDraw.Draw(image)

    # a pear-shaped half: narrow shoulder, round bottom, dark rind, cream flesh, brown pit
    draw.ellipse((378, 196, 646, 464), fill=RIND)
    draw.ellipse((296, 300, 728, 872), fill=RIND)
    draw.ellipse((400, 220, 624, 444), fill=FLESH)
    draw.ellipse((320, 322, 704, 848), fill=FLESH)
    draw.ellipse((398, 528, 626, 756), fill=PIT)
    draw.ellipse((446, 574, 520, 648), fill=(186, 145, 96))

    # one leaf resting on the shoulder, same family of green so it reads as a leaf
    leaf = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    leaf_draw = ImageDraw.Draw(leaf)
    leaf_draw.ellipse((612, 214, 812, 306), fill=LIGHT_LEAF)
    leaf_draw.line((640, 260, 786, 252), fill=RIND, width=9)
    leaf = leaf.rotate(-32, center=(712, 260), resample=Image.BICUBIC)
    image = Image.alpha_composite(image, leaf)
    return image


def write_ico(mark: Image.Image) -> None:
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    mark.save(ICO, format="ICO", sizes=[(size, size) for size in sizes])


def write_pngs(mark: Image.Image) -> None:
    for size in (256, 512, 1024):
        mark.resize((size, size), Image.LANCZOS).save(OUT / f"avc-{size}.png")
    mark.resize((192, 192), Image.LANCZOS).save(OUT / "avc-192.png")

    tile = Image.new("RGBA", (1500, 420), (0, 0, 0, 0))
    icon = mark.resize((300, 300), Image.LANCZOS)
    tile.alpha_composite(icon, (60, 60))
    draw = ImageDraw.Draw(tile)
    font = ImageFont.truetype("segoeui.ttf", 190)
    draw.text((420, 70), "AvC", font=font, fill=DEEP)
    small = ImageFont.truetype("segoeui.ttf", 62)
    draw.text((428, 268), "Tiny English Learning", font=small, fill=AVOCADO)
    tile.save(OUT / "wordmark.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ICO.parent.mkdir(parents=True, exist_ok=True)
    mark = base_mark()
    write_ico(mark)
    write_pngs(mark)
    print(f"wrote {ICO} and {len(list(OUT.glob('*.png')))} png files into {OUT}")


if __name__ == "__main__":
    main()
