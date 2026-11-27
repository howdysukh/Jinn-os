#!/usr/bin/env python3
"""Generate abstract, lightweight 1366x768 PNG wallpapers for Desktop themes."""
from PIL import Image, ImageDraw, ImageFilter
import math
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
W, H = 1366, 768

THEMES = {
    "minimal-dark": {"c1": (10, 12, 15), "c2": (31, 37, 46),
                     "glow": (70, 92, 115), "accent": (122, 162, 199)},
    "cyberpunk":    {"c1": (7, 2, 15), "c2": (30, 8, 54),
                     "glow": (128, 26, 150), "accent": (255, 47, 185)},
    "tokyo-night":  {"c1": (13, 15, 25), "c2": (38, 42, 64),
                     "glow": (64, 86, 158), "accent": (122, 162, 247)},
    "forest":       {"c1": (8, 16, 11), "c2": (24, 39, 29),
                     "glow": (56, 100, 66), "accent": (124, 179, 66)},
}


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def build(name, p):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        ny = y / H
        for x in range(W):
            nx = x / W
            t = min(1.0, max(0.0, nx * 0.55 + ny * 0.45))
            base = lerp(p["c1"], p["c2"], t)
            dx = (x - W * 0.74) / (W * 0.58)
            dy = (y - H * 0.28) / (H * 0.78)
            d = math.sqrt(dx * dx + dy * dy)
            g = max(0.0, 1.0 - d) ** 2 * 0.65
            px[x, y] = tuple(min(255, int(base[i] + (p["glow"][i] - base[i]) * g))
                             for i in range(3))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = p["accent"]

    # soft concentric arcs, lower-right anchor
    for i in range(6):
        r = 150 + i * 78
        box = (W * 0.74 - r, H * 0.70 - r, W * 0.74 + r, H * 0.70 + r)
        d.arc(box, start=198, end=338, fill=(a[0], a[1], a[2], 26 + i * 5), width=2)

    # faint grid
    for x in range(0, W, 86):
        d.line((x, 0, x, H), fill=(255, 255, 255, 6))
    for y in range(0, H, 86):
        d.line((0, y, W, y), fill=(255, 255, 255, 6))

    # scattered dots
    for i in range(26):
        x = 60 + (i * 197) % (W - 120)
        y = 60 + (i * 311) % (H - 120)
        r = 2 if i % 5 else 3
        d.ellipse((x - r, y - r, x + r, y + r), fill=(a[0], a[1], a[2], 70))

    # thin diagonal accent line
    d.line((W * 0.08, H * 0.86, W * 0.46, H * 0.14), fill=(a[0], a[1], a[2], 26), width=1)

    ov = ov.filter(ImageFilter.GaussianBlur(0.7))
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    out = os.path.join(ROOT, "themes", name, "wallpaper.png")
    img.save(out, "PNG", optimize=True)
    print("wrote", out)


for theme_name, palette in THEMES.items():
    build(theme_name, palette)
