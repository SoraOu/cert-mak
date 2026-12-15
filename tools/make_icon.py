"""Draws the Event Toolkit icon and writes assets/app.ico + assets/app.png.

    python tools/make_icon.py

The design: a photo (with a caption banner, for Photo Watermark) behind a
certificate with a gold seal (for Certificates), on a teal tile (the app's accent).
Tiny sizes (16-32 px) get a simplified drawing so they stay readable.
Everything is drawn large and scaled down, so edges are smooth.
"""

import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets")
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
PNG_SIZE = 512
SS = 4  # supersampling factor

TILE_TOP, TILE_BOTTOM = (32, 196, 176), (13, 104, 97)
WHITE = (255, 255, 255, 255)
SKY, HILL, HILL_DARK, SUN = (142, 197, 255), (74, 186, 126), (44, 150, 100), (255, 206, 84)
BANNER = (255, 92, 120)
LINE, LINE_LIGHT = (15, 118, 110), (178, 226, 218)
GOLD, GOLD_DARK, RIBBON = (255, 184, 28), (240, 128, 0), (232, 72, 72)


def _gradient(size, top, bottom):
    g = Image.new("RGBA", (1, 256))
    for y in range(256):
        t = y / 255
        g.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    return g.resize((size, size), Image.BICUBIC)


def _tile(n):
    """Rounded-square background with a soft top highlight."""
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), radius=round(n * 0.22), fill=255)
    tile = _gradient(n, TILE_TOP, TILE_BOTTOM)
    shine = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    ImageDraw.Draw(shine).ellipse((-n * 0.3, -n * 0.75, n * 1.3, n * 0.42), fill=(255, 255, 255, 30))
    tile.alpha_composite(shine)
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.paste(tile, (0, 0), mask)
    return out


def _card(w, h, radius, draw_inside):
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=WHITE)
    draw_inside(d, w, h)
    return card


def _place(base, card, cx, cy, angle, shadow=True):
    """Rotate card and paste it centered at (cx, cy) with a soft shadow."""
    rot = card.rotate(angle, resample=Image.BICUBIC, expand=True)
    x, y = round(cx - rot.width / 2), round(cy - rot.height / 2)
    if shadow:
        n = base.width
        sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
        alpha = rot.getchannel("A").point(lambda a: a * 0.42)
        sh.paste((3, 42, 38, 255), (x + round(n * 0.012), y + round(n * 0.03)), alpha)
        base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(n * 0.028)))
    base.alpha_composite(rot, (x, y))


def _photo_inside(d, w, h):
    m = round(w * 0.075)
    l, t, r, b = m, m, w - m, h - round(h * 0.075)
    d.rectangle((l, t, r, b), fill=SKY)
    iw, ih = r - l, b - t
    d.ellipse((l + iw * 0.62, t + ih * 0.12, l + iw * 0.86, t + ih * 0.12 + iw * 0.24), fill=SUN)
    d.polygon([(l, b), (l + iw * 0.36, t + ih * 0.38), (l + iw * 0.72, b)], fill=HILL_DARK)
    d.polygon([(l + iw * 0.3, b), (l + iw * 0.66, t + ih * 0.5), (r, t + ih * 0.78), (r, b)], fill=HILL)
    # caption banner across the bottom (the watermark)
    d.rectangle((l, b - ih * 0.25, r, b), fill=BANNER)
    d.rounded_rectangle((l + iw * 0.14, b - ih * 0.155, l + iw * 0.7, b - ih * 0.095),
                        radius=ih * 0.03, fill=WHITE)


def _cert_inside(d, w, h, detailed=True):
    bw = max(2, round(w * 0.035))
    d.rounded_rectangle((bw * 1.6, bw * 1.6, w - bw * 1.6, h - bw * 1.6), radius=w * 0.03,
                        outline=LINE_LIGHT, width=bw)
    cx = w / 2
    if detailed:
        d.rounded_rectangle((cx - w * 0.3, h * 0.2, cx + w * 0.3, h * 0.29), radius=h * 0.045, fill=LINE)
        for i, half in enumerate((0.36, 0.28, 0.32)):
            y = h * (0.4 + i * 0.1)
            d.rounded_rectangle((cx - w * half, y, cx + w * half, y + h * 0.05), radius=h * 0.025,
                                fill=LINE_LIGHT)
    else:
        d.rounded_rectangle((cx - w * 0.3, h * 0.22, cx + w * 0.3, h * 0.36), radius=h * 0.07, fill=LINE)
        d.rounded_rectangle((cx - w * 0.3, h * 0.48, cx + w * 0.2, h * 0.6), radius=h * 0.06, fill=LINE_LIGHT)


def _seal(base, cx, cy, r, ribbons=True):
    d = ImageDraw.Draw(base)
    if ribbons:
        for dx in (-0.55, 0.55):
            x = cx + dx * r
            d.polygon([(x - r * 0.38, cy), (x + r * 0.38, cy), (x + r * 0.38, cy + r * 1.75),
                       (x, cy + r * 1.4), (x - r * 0.38, cy + r * 1.75)], fill=RIBBON)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GOLD)
    d.ellipse((cx - r * 0.62, cy - r * 0.62, cx + r * 0.62, cy + r * 0.62), fill=GOLD_DARK)
    d.ellipse((cx - r * 0.36, cy - r * 0.36, cx + r * 0.36, cy + r * 0.36), fill=GOLD)


def draw_icon(size):
    n = size * SS
    img = _tile(n)
    if size <= 32:   # simplified: one certificate + big seal
        cert = _card(round(n * 0.7), round(n * 0.52), round(n * 0.05), lambda d, w, h: _cert_inside(d, w, h, False))
        _place(img, cert, n * 0.48, n * 0.47, 0, shadow=size > 20)
        _seal(img, n * 0.7, n * 0.66, n * 0.14, ribbons=size > 20)
    else:
        photo = _card(round(n * 0.5), round(n * 0.42), round(n * 0.03), _photo_inside)
        _place(img, photo, n * 0.36, n * 0.36, 9)
        cert = _card(round(n * 0.56), round(n * 0.42), round(n * 0.035), _cert_inside)
        _place(img, cert, n * 0.57, n * 0.6, -5)
        _seal(img, n * 0.74, n * 0.72, n * 0.085)
    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    big = draw_icon(PNG_SIZE)
    big.save(os.path.join(OUT_DIR, "app.png"))
    frames = [draw_icon(s) for s in ICO_SIZES]
    frames[-1].save(os.path.join(OUT_DIR, "app.ico"), format="ICO",
                    sizes=[(s, s) for s in ICO_SIZES], append_images=frames[:-1])
    # preview sheet (not shipped): every size side by side on light and dark
    sheet = Image.new("RGBA", (sum(ICO_SIZES) + 12 * len(ICO_SIZES) + 12, 2 * 256 + 36), (240, 242, 246, 255))
    ImageDraw.Draw(sheet).rectangle((0, sheet.height // 2, sheet.width, sheet.height), fill=(32, 34, 40, 255))
    x = 12
    for f in frames:
        sheet.alpha_composite(f, (x, 12 + 256 - f.height))
        sheet.alpha_composite(f, (x, sheet.height // 2 + 6 + 256 - f.height))
        x += f.width + 12
    return big, sheet


if __name__ == "__main__":
    import sys
    big, sheet = main()
    if len(sys.argv) > 1:          # optional: where to save the preview sheet
        sheet.save(sys.argv[1])
    print("wrote", os.path.join(OUT_DIR, "app.ico"), "and app.png")
