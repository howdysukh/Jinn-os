"""Lightweight shell overlay state service.

This service intentionally uses only the Python standard library. It watches
Jinn OS state files and publishes a single small status file that desktop
widgets can read. It does not draw a GUI itself and has no heavy dependencies.
"""

from __future__ import annotations

import time

from .paths import config_dir, state_dir
from .system import atomic_write, read_text


def _current_state() -> str:
    mode_file = state_dir() / "dark-mode"
    theme_file = config_dir() / "current-theme"
    mode = read_text(mode_file, "off").strip().lower() or "off"
    if mode not in ("on", "off"):
        mode = "off"
    theme = read_text(theme_file, "default").strip() or "default"
    return f"dark={mode}\ntheme={theme}\n"


def main() -> None:
    """Publish state changes; polling keeps the service predictable."""
    last: str | None = None
    while True:
        current = _current_state()
        if current != last:
            atomic_write(state_dir() / "overlay.status", current)
            last = current
        time.sleep(3)


if __name__ == "__main__":
    main()
