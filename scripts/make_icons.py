"""One-off: generate the PWA icons committed under static/.

Run with the project venv:  python scripts/make_icons.py
"""
import pathlib

from PIL import Image, ImageDraw, ImageFont

OUT = pathlib.Path(__file__).resolve().parent.parent / "static"
OUT.mkdir(exist_ok=True)

BLUE = (29, 78, 216)
WHITE = (255, 255, 255)
RED = (239, 68, 68)


def _font(size: int):
    for p in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
    ):
        if pathlib.Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build(size: int, path: pathlib.Path, pad: float = 0.0):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    inset = int(size * pad)
    box = (inset, inset, size - inset - 1, size - inset - 1)
    radius = int((size - 2 * inset) * 0.22)
    d.rounded_rectangle(box, radius=radius, fill=BLUE)

    # tricolour bar near the bottom, the one unmistakably French cue
    inner = size - 2 * inset
    bar_w = int(inner * 0.46)
    bar_h = max(3, int(inner * 0.075))
    bx = inset + (inner - bar_w) // 2
    by = inset + int(inner * 0.70)
    third = bar_w // 3
    d.rectangle([bx, by, bx + third, by + bar_h], fill=BLUE)
    d.rectangle([bx, by, bx + third, by + bar_h], outline=WHITE, width=1)
    d.rectangle([bx + third, by, bx + 2 * third, by + bar_h], fill=WHITE)
    d.rectangle([bx + 2 * third, by, bx + bar_w, by + bar_h], fill=RED)

    f = _font(int(inner * 0.44))
    text = "FF"
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text(
        (inset + (inner - (r - l)) / 2 - l, inset + int(inner * 0.24) - t),
        text, font=f, fill=WHITE,
    )
    img.save(path)
    print(f"wrote {path.name} ({size}x{size})")


build(192, OUT / "icon-192.png")
build(512, OUT / "icon-512.png")
build(512, OUT / "icon-maskable.png", pad=0.10)   # safe zone for Android masks
build(180, OUT / "apple-touch-icon.png")
