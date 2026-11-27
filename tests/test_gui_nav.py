"""Headless test for GUI navigation callbacks.

No display is needed: the GTK application object is created with ``__new__``
and only the navigation logic is exercised.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer.app import JinnInstaller  # noqa: E402


class FakePage:
    def __init__(self, error: str = "") -> None:
        self.error = error

    def validate(self) -> str | None:
        return self.error or None


def main() -> int:
    app = JinnInstaller.__new__(JinnInstaller)
    app.current = "welcome"
    app.install_running = False
    app.pages = {"welcome": FakePage()}
    shown: list[str] = []
    app._show = lambda page_id: shown.append(page_id)  # type: ignore[method-assign]

    # This is the exact call the Welcome "Yes, begin" button makes.
    JinnInstaller._on_next(app)

    assert shown == ["hardware"], shown
    print("[jinn-gui-test] PASS welcome Yes advances to hardware with no button argument")

    app.pages = {"welcome": FakePage("not ready")}
    shown.clear()
    dialogs: list[tuple] = []
    import installer.app as gui

    original_dialog = gui._dialog
    gui._dialog = lambda *args: dialogs.append(args) or 0  # type: ignore[assignment]
    try:
        JinnInstaller._on_next(app)
    finally:
        gui._dialog = original_dialog  # type: ignore[assignment]
    assert shown == [] and dialogs, (shown, dialogs)
    print("[jinn-gui-test] PASS validation still blocks with a dialog")
    print("[jinn-gui-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
