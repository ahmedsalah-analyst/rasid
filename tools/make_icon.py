"""Draws Rasid's default icon: the letter ر inside a radar arc, on modern blue.

Writes frontend/img/logo.png (512), icon-512.png, icon-192.png and apple-touch-icon.png (180).
A company replaces these with its own logo from the admin page; these are only the defaults.

    python tools/make_icon.py          (needs Pillow and the Segoe UI Bold font from Windows)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "img"
FONT = Path(r"C:\Windows\Fonts\segoeuib.ttf")

TOP, BOTTOM = (31, 95, 214), (15, 42, 92)      # #1F5FD6 → #0F2A5C
ARC, LETTER = (255, 255, 255, 110), (255, 255, 255, 255)
S = 1024                                       # draw big, then downscale for clean edges


def draw() -> Image.Image:
    bg = Image.new("RGB", (S, S))
    px = bg.load()
    for y in range(S):
        t = y / (S - 1)
        c = tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
        for x in range(S):
            px[x, y] = c
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.22), fill=255)
    img.paste(bg, (0, 0), mask)

    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = int(S * 0.5), int(S * 0.56)
    for r, w in ((int(S * 0.36), int(S * 0.035)), (int(S * 0.27), int(S * 0.03))):
        d.arc((cx - r, cy - r, cx + r, cy + r), start=200, end=340, fill=ARC, width=w)
    d.ellipse((cx + int(S * 0.20), cy - int(S * 0.30), cx + int(S * 0.26), cy - int(S * 0.24)), fill=LETTER)

    font = ImageFont.truetype(str(FONT), int(S * 0.52))
    box = d.textbbox((0, 0), "ر", font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    d.text((cx - tw / 2 - box[0], cy - th / 2 - box[1] + int(S * 0.05)), "ر", font=font, fill=LETTER)
    return Image.alpha_composite(img, layer)


def main() -> None:
    big = draw()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size in (("logo.png", 512), ("icon-512.png", 512), ("icon-192.png", 192)):
        big.resize((size, size), Image.LANCZOS).save(OUT / name, optimize=True)
    # iOS ignores transparency: give the touch icon a solid background
    touch = Image.new("RGB", (180, 180), BOTTOM)
    small = big.resize((180, 180), Image.LANCZOS)
    touch.paste(small, (0, 0), small)
    touch.save(OUT / "apple-touch-icon.png", optimize=True)
    print("written to", OUT)


if __name__ == "__main__":
    main()
