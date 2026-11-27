#!/usr/bin/env python3
"""Generate themed bar icons: mascot logo, battery, power."""
import os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))

PAL = {
    "minimal-dark": {"bg": "#111316", "fg": "#c8ccd4", "accent": "#7aa2c7", "dim": "#7d8794"},
    "cyberpunk":    {"bg": "#0b0512", "fg": "#f3e8ff", "accent": "#ff2fb9", "dim": "#a78bca"},
    "tokyo-night":  {"bg": "#1a1b26", "fg": "#c0caf5", "accent": "#7aa2f7", "dim": "#8a93b5"},
    "forest":       {"bg": "#0f1a14", "fg": "#cfe0d0", "accent": "#7cb342", "dim": "#8fa792"},
}


def hx(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def logo(name, colors):
    """A tiny cute cat/blob mascot."""
    s = 32
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a = hx(colors["accent"])
    # ears
    d.polygon([(5, 13), (9, 4), (14, 10)], fill=a + (255,))
    d.polygon([(18, 10), (23, 4), (27, 13)], fill=a + (255,))
    # head
    d.ellipse((4, 8, 28, 27), fill=a + (235,))
    # inner ears
    d.polygon([(8, 12), (10, 7), (13, 11)], fill=hx(colors["bg"]) + (180,))
    d.polygon([(19, 11), (22, 7), (24, 12)], fill=hx(colors["bg"]) + (180,))
    # eyes + smile
    eye = hx(colors["bg"])
    d.ellipse((11, 16, 13, 19), fill=eye + (255,))
    d.ellipse((19, 16, 21, 19), fill=eye + (255,))
    d.arc((13, 18, 19, 23), start=10, end=170, fill=eye + (255,), width=1)
    img.save(os.path.join(ROOT, "themes", name, "logo.png"))


def battery(name, colors):
    s = (28, 16)
    img = Image.new("RGBA", s, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a = hx(colors["accent"])
    dim = hx(colors["dim"])
    # outline
    d.rounded_rectangle((1, 2, 22, 13), radius=3, outline=a + (255,), width=2)
    d.rectangle((23, 6, 26, 9), fill=a + (255,))
    # fill
    d.rounded_rectangle((4, 5, 17, 10), radius=2, fill=a + (210,))
    d.line((19, 7, 19, 9), fill=dim + (220,), width=1)
    img.save(os.path.join(ROOT, "themes", name, "battery.png"))


def power(name, colors):
    s = 24
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a = hx(colors["accent"])
    d.arc((3, 3, 21, 21), start=125, end=415, fill=a + (255,), width=2)
    d.line((12, 4, 12, 12), fill=a + (255,), width=2)
    img.save(os.path.join(ROOT, "themes", name, "power.png"))


for theme_name, palette in PAL.items():
    logo(theme_name, palette)
    battery(theme_name, palette)
    power(theme_name, palette)
    print("icons:", theme_name)
