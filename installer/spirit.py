"""Subtle 'quiet helper spirit' animation for the welcome screen.

Implemented with Gtk.DrawingArea and Cairo only (both ship with PyGObject on
Debian). No animation framework, image assets, or heavy dependencies are used.
The timer stops when the page is left so the installer stays quiet and light.
"""

from __future__ import annotations

import math

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402  (must follow require_version)


class SpiritAnimation(Gtk.DrawingArea):
    """A few slowly twinkling four-point stars beside a soft glow."""

    def __init__(self) -> None:
        super().__init__()
        self.set_size_request(-1, 104)
        self.set_halign(Gtk.Align.CENTER)
        self._phase = 0.0
        self._timer: int | None = None
        self._stars: tuple[tuple[float, float, float, float], ...] = (
            (0.16, 0.52, 4.0, 0.0),
            (0.31, 0.28, 3.0, 1.1),
            (0.46, 0.62, 5.0, 2.2),
            (0.61, 0.34, 3.5, 3.3),
            (0.76, 0.55, 4.5, 4.4),
            (0.88, 0.30, 2.5, 5.5),
        )
        self.connect("draw", self._on_draw)

    def start(self) -> None:
        """Start the low-frequency animation if it is not already running."""
        if self._timer is None:
            self._timer = GLib.timeout_add(110, self._tick)

    def stop(self) -> None:
        """Stop the timer; nothing continues in the background."""
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _tick(self) -> bool:
        self._phase = (self._phase + 0.045) % (2 * math.pi)
        self.queue_draw()
        return True

    @staticmethod
    def _star(cr, x: float, y: float, size: float) -> None:
        cr.move_to(x, y - size)
        cr.line_to(x + size * 0.28, y - size * 0.28)
        cr.line_to(x + size, y)
        cr.line_to(x + size * 0.28, y + size * 0.28)
        cr.line_to(x, y + size)
        cr.line_to(x - size * 0.28, y + size * 0.28)
        cr.line_to(x - size, y)
        cr.line_to(x - size * 0.28, y - size * 0.28)
        cr.close_path()

    def _on_draw(self, _widget: Gtk.Widget, cr) -> bool:
        width = self.get_allocated_width()
        height = self.get_allocated_height()

        cr.set_source_rgba(0.42, 0.55, 0.78, 0.10)
        cr.arc(width * 0.5, height * 0.5, min(width, height) * 0.30, 0, 2 * math.pi)
        cr.fill()

        for xf, yf, size, offset in self._stars:
            glow = 0.5 + 0.5 * math.sin(self._phase + offset)
            alpha = 0.20 + 0.45 * glow
            cr.set_source_rgba(0.86, 0.91, 1.0, alpha)
            self._star(cr, width * xf, height * yf, size + glow * 1.4)
            cr.fill()
        return False
