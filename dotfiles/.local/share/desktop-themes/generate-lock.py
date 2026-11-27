#!/usr/bin/env python3
"""Generate a themed i3lock background for the current Desktop theme.

Usage: generate-lock.py THEME OUTPUT.png
"""
import datetime
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.abspath(__file__))
W, H = 1366, 768

REG_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO_PATH = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"


def rgb(value, fallback):
    value = (value or fallback).strip().strip('"').lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return rgb(fallback, "ffffff")


def load_palette(theme):
    palette = {}
    path = os.path.join(ROOT, "themes", theme, "i3.conf")
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                palette[key.strip()] = value.strip()
    return palette


def font(path, size):
    if os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def centered(draw, y, text, fnt, fill):
    box = draw.textbbox((0, 0), text, font=fnt)
    width = box[2] - box[0]
    draw.text(((W - width) // 2, y), text, font=fnt, fill=fill)


def main():
    if len(sys.argv) != 3:
        print("usage: generate-lock.py THEME OUTPUT.png", file=sys.stderr)
        return 2

    theme, output = sys.argv[1], sys.argv[2]
    palette = load_palette(theme)

    bg = rgb(palette.get("BG"), "111316")
    surface = rgb(palette.get("SURFACE"), "1b1b22")
    fg = rgb(palette.get("FG"), "f2f2f2")
    dim = rgb(palette.get("DIM"), "9aa0a6")
    accent = rgb(palette.get("ACCENT"), "7cb342")
    accent2 = rgb(palette.get("ACCENT2"), "a3be8c")

    # Prefer the per-theme lock wallpaper, then the shared lock asset,
    # then fall back to the theme's desktop wallpaper.
    candidates = [
        os.path.join(ROOT, "themes", theme, "wallpapers", "lock.jpg"),
        *sorted(glob.glob(os.path.join(ROOT, "lock-assets", "*"))),
        os.path.join(ROOT, "themes", theme, "wallpaper.png"),
    ]
    wall_path = next((p for p in candidates if os.path.exists(p)), "")
    if wall_path:
        wall = Image.open(wall_path).convert("RGB")
        wall = ImageOps.fit(wall, (W, H), method=Image.Resampling.LANCZOS)
    else:
        wall = Image.new("RGB", (W, H), bg)

    canvas = Image.alpha_composite(
        wall.convert("RGBA"),
        Image.new("RGBA", (W, H), bg + (208,)),
    )
    draw = ImageDraw.Draw(canvas)

    cx, cy, radius = W // 2, 250, 68

    # Soft accent halo, then the avatar disc.
    draw.ellipse(
        [cx - radius - 12, cy - radius - 12, cx + radius + 12, cy + radius + 12],
        fill=accent + (38,),
    )
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=surface + (250,),
        outline=accent + (255,),
        width=4,
    )

    # Small padlock glyph inside the disc.
    draw.rounded_rectangle(
        [cx - 23, cy - 6, cx + 23, cy + 25], radius=7, fill=fg + (255,)
    )
    draw.arc([cx - 14, cy - 29, cx + 14, cy + 5], 180, 360, fill=fg + (255,), width=6)

    now = datetime.datetime.now()
    centered(draw, 360, now.strftime("%H:%M"), font(MONO_PATH, 72), fg + (255,))
    draw.line([cx - 78, 452, cx + 78, 452], fill=accent + (255,), width=2)
    centered(draw, 472, now.strftime("%A, %d %B"), font(REG_PATH, 22), dim + (255,))
    centered(draw, 540, "ENTER PASSWORD TO UNLOCK", font(BOLD_PATH, 18), accent2 + (255,))
    centered(
        draw,
        700,
        "Desktop  •  " + theme.replace("-", " ").title(),
        font(REG_PATH, 16),
        dim + (255,),
    )

    parent = os.path.dirname(output)
    if parent:
        os.makedirs(parent, exist_ok=True)
    canvas.save(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
