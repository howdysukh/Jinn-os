"""Headless test for GUI navigation callbacks.

No display is needed: the GTK application object is created with ``__new__``
and only the navigation logic is exercised.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import installer.app as gui  # noqa: E402
from installer import cleanup, hardware, packages as pkgmod  # noqa: E402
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

    original_dialog = gui._dialog
    gui._dialog = lambda *args: dialogs.append(args) or 0  # type: ignore[assignment]
    try:
        JinnInstaller._on_next(app)
    finally:
        gui._dialog = original_dialog  # type: ignore[assignment]
    assert shown == [] and dialogs, (shown, dialogs)
    print("[jinn-gui-test] PASS validation still blocks with a dialog")

    if not Gtk.init_check([])[0]:
        print("[jinn-gui-test] SKIP widget tests (no display)")
        print("[jinn-gui-test] OK")
        return 0

    original_detect = gui.cleanup.detect
    gui.cleanup.detect = lambda: cleanup.ForeignDesktop(packages=["xfce4"])  # type: ignore[assignment]
    try:
        fresh = JinnInstaller.__new__(JinnInstaller)
        fresh.dry_run = True
        fresh.manifests = pkgmod.load_manifests()
        fresh.hardware_report = hardware.detect()
        fresh.firmware_nonfree = False
        fresh.remove_foreign_desktops = False
        fresh.final_packages = []
        fresh.install_started = False
        fresh.install_running = False
        fresh.result_ok = False
        fresh.result_message = ""
        fresh.window = None
        fresh.current = "welcome"
        fresh.pages = {
            page_id: page_class(fresh)
            for page_id, page_class in (
                ("welcome", gui.WelcomePage),
                ("hardware", gui.HardwarePage),
                ("applications", gui.ApplicationsPage),
                ("additional", gui.AdditionalPage),
                ("advanced", gui.AdvancedPage),
                ("summary", gui.SummaryPage),
                ("install", gui.InstallPage),
                ("done", gui.DonePage),
            )
        }
        # GTK reparents each root into a stack in the real app. Keep those
        # references here too, otherwise the widgets are destroyed and their
        # combo models disappear during this headless test.
        roots = [fresh.pages[page_id].build() for page_id in gui.PAGE_IDS]
        assert all(root is not None for root in roots)
        print("[jinn-gui-test] PASS every installer page builds")

        applications = fresh.pages["applications"]
        assert applications.browser_combo.get_active_id() == "firefox-esr"
        assert applications.fm_combo.get_active_id() == "pcmanfm"
        chosen = applications.selected_packages()
        assert "firefox-esr" in chosen and "pcmanfm" in chosen, chosen
        assert "chromium" not in chosen, chosen
        print("[jinn-gui-test] PASS Firefox and PCManFM are selected by default")

        advanced = fresh.pages["advanced"]
        assert advanced.remove_check is not None and not advanced.remove_check.get_active()
        assert advanced.firmware_check is not None and not advanced.firmware_check.get_active()
        print("[jinn-gui-test] PASS Advanced cleanup and firmware stay opt-in")

        fresh.pages["welcome"].ready = True
        fresh.pages["summary"].confirm.set_active(True)
        for page_id in gui.PAGE_IDS:
            error = fresh.pages[page_id].validate()
            assert error is None, (page_id, error)
        print("[jinn-gui-test] PASS all pages validate for a fresh user")
    finally:
        gui.cleanup.detect = original_detect  # type: ignore[assignment]

    additional = fresh.pages["additional"]
    additional.store.append(("tlp", "Power management"))
    tree_iter = additional.store.get_iter_first()
    selection = SimpleNamespace(get_selected=lambda: (additional.store, tree_iter))
    additional.view = SimpleNamespace(get_selection=lambda: selection)
    additional.confirm.set_active(True)
    additional._on_remove(None)  # type: ignore[arg-type]
    assert len(additional.store) == 0, "Remove selected did not remove the row"
    print("[jinn-gui-test] PASS Remove selected uses the live TreeView")

    print("[jinn-gui-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
