#!/usr/bin/env python3
"""Render Polybar and Picom configs from theme palette + settings.conf."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
TEMPLATES = os.path.join(ROOT, "templates")
SETTINGS_FILE = os.path.join(HOME, ".config", "desktop", "settings.conf")


def read_pairs(path):
    pairs = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("["):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                pairs[key.strip()] = value.strip()
    return pairs


def render(template_name, replacements, destination):
    with open(os.path.join(TEMPLATES, template_name), encoding="utf-8") as fh:
        text = fh.read()
    for key, value in replacements.items():
        text = text.replace("__" + key + "__", str(value))
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    with open(destination, "w", encoding="utf-8") as fh:
        fh.write(text)


def main():
    theme = sys.argv[1] if len(sys.argv) > 1 else "minimal-dark"
    palette_file = os.path.join(ROOT, "themes", theme, "polybar.ini")
    if not os.path.exists(palette_file):
        print("Unknown theme:", theme, file=sys.stderr)
        return 1

    palette = read_pairs(palette_file)
    settings = read_pairs(SETTINGS_FILE)

    def enabled(key, default=False):
        return settings.get(key, "1" if default else "0") == "1"

    # --- Polybar module layout -------------------------------------------
    left = []
    if enabled("logo", True):
        left += ["logo", "sep"]
    left += ["ws1", "ws2", "ws3", "ws4"]

    center = ["windowtitle"] if enabled("show_windowtitle", True) else []

    right = []
    if enabled("show_volume", True):
        right.append("volume")
    if enabled("show_brightness", True):
        right.append("brightness")
    if enabled("show_wifi", True):
        right.append("wifi")
    if enabled("show_clipboard", True):
        right.append("clipboard")
    right.append("battery")
    right.append("tray")
    if enabled("show_power", True):
        right.append("power")
    right.append("clock")

    pct = "%percentage:02%%"
    battery_label = pct if enabled("battery_percent", True) else ""
    polybar_repl = {
        "THEME_INI": os.path.join(ROOT, "themes", theme, "polybar.ini"),
        "BAR_HEIGHT": settings.get("bar_height", "30"),
        "LEFT": " ".join(left),
        "CENTER": " ".join(center),
        "RIGHT": " ".join(right),
        "CLOCK_TIME": settings.get("clock_time", "%H:%M"),
        "BATTERY_DISCHARGE_LABEL": battery_label,
        "BATTERY_CHARGE_LABEL": battery_label,
        "BATTERY_FULL_LABEL": battery_label,
    }
    render("polybar.tmpl", polybar_repl,
           os.path.join(HOME, ".config", "polybar", "config.ini"))

    # --- Picom appearance -------------------------------------------------
    try:
        opacity = int(settings.get("transparency", "92"))
    except ValueError:
        opacity = 92
    opacity = max(50, min(100, opacity)) / 100.0
    animations = enabled("animations", True)
    picom_repl = {
        "SHADOW": "true" if animations else "false",
        "FADE": "true" if animations else "false",
        "ACTIVE_OPACITY": "%.2f" % opacity,
        "INACTIVE_OPACITY": "%.2f" % max(0.5, opacity - 0.05),
    }
    render("picom.tmpl", picom_repl,
           os.path.join(HOME, ".config", "picom", "picom.conf"))

    print("ui configs generated for", theme)


if __name__ == "__main__":
    sys.exit(main())
