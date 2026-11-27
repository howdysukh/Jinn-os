"""GTK 3 graphical installer for Jinn OS.

Page flow: Welcome, Hardware, Applications, More Apps, Advanced, Ready,
Install, Done. Normal mode never touches disks; destructive disk workflows
live only on the Advanced page and need a clear acknowledgement.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from typing import Iterable, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import apt as aptmod
from . import disks, files as filesmod, hardware, packages as pkgmod
from .paths import log
from .spirit import SpiritAnimation

PAGE_IDS = (
    "welcome",
    "hardware",
    "applications",
    "additional",
    "advanced",
    "summary",
    "install",
    "done",
)


def _label(
    text: str,
    *,
    markup: bool = False,
    bold: bool = False,
    wrap: bool = True,
    xalign: float = 0.0,
) -> Gtk.Label:
    label = Gtk.Label(label=None if markup else text)
    if markup:
        label.set_markup(text)
    if bold and not markup:
        label.set_line_wrap(False)
        label.set_markup(f"<b>{_escape(text)}</b>")
    label.set_line_wrap(wrap)
    label.set_xalign(xalign)
    return label


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _section(text: str) -> Gtk.Label:
    label = _label(text, bold=True, wrap=False)
    label.set_margin_top(10)
    label.set_margin_bottom(4)
    return label


def _scrolled(child: Gtk.Widget) -> Gtk.ScrolledWindow:
    window = Gtk.ScrolledWindow()
    window.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    window.add(child)
    return window


def _dialog(
    app: "JinnInstaller",
    kind: Gtk.MessageType,
    buttons: Gtk.ButtonsType,
    message: str,
    secondary: str = "",
) -> int:
    window = getattr(app, "window", None)
    dialog = Gtk.MessageDialog(
        transient_for=window,
        flags=Gtk.DialogFlags.MODAL,
        type=kind,
        buttons=buttons,
        message_format=message,
    )
    if secondary:
        dialog.format_secondary_text(secondary)
    response = dialog.run()
    dialog.destroy()
    return response


class Page:
    """Base class for one installer page."""

    title = "Page"

    def __init__(self, app: "JinnInstaller") -> None:
        self.app = app

    def build(self) -> Gtk.Widget:  # pragma: no cover - abstract
        raise NotImplementedError

    def on_enter(self) -> None:
        pass

    def on_leave(self) -> None:
        pass

    def validate(self) -> str | None:
        return None

    def summary(self) -> list[str]:
        return []

    def selected_packages(self) -> list[str]:
        return []


class WelcomePage(Page):
    """Centred welcome screen with a simple yes/no choice."""

    title = "Welcome"

    def __init__(self, app: "JinnInstaller") -> None:
        super().__init__(app)
        self.ready = False

    def build(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        box.set_margin_top(36)
        box.set_margin_bottom(36)
        box.set_margin_left(40)
        box.set_margin_right(40)

        title = _label(
            "<span size='xx-large' weight='bold'>Jinn OS</span>",
            markup=True,
            wrap=False,
        )
        title.set_halign(Gtk.Align.CENTER)

        question = _label(
            "<span size='large'>Are you ready to define yourself?</span>",
            markup=True,
            wrap=True,
        )
        question.set_justify(Gtk.Justification.CENTER)
        question.set_max_width_chars(46)

        body = _label(
            "A quiet helper spirit will shape this Debian system into the "
            "desktop you see here. Take your time. Nothing starts until you say yes.",
            wrap=True,
        )
        body.set_justify(Gtk.Justification.CENTER)
        body.set_max_width_chars(52)

        self.spirit = SpiritAnimation()
        self.spirit.set_halign(Gtk.Align.CENTER)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        buttons.set_halign(Gtk.Align.CENTER)
        yes = Gtk.Button(label="Yes, begin")
        yes.set_size_request(140, 42)
        yes.connect("clicked", self._on_yes)
        no = Gtk.Button(label="Not yet")
        no.set_size_request(120, 42)
        no.connect("clicked", lambda _button: self.app.quit())
        buttons.pack_start(no, False, False, 0)
        buttons.pack_start(yes, False, False, 0)

        box.pack_start(title, False, False, 0)
        box.pack_start(self.spirit, False, False, 0)
        box.pack_start(question, False, False, 0)
        box.pack_start(body, False, False, 0)
        box.pack_start(buttons, False, False, 10)
        return box

    def _on_yes(self, _button: Gtk.Button) -> None:
        self.ready = True
        self.app._on_next()

    def validate(self) -> str | None:
        return None if self.ready else "Choose “Yes, begin” when you are ready."

    def on_enter(self) -> None:
        self.spirit.start()

    def on_leave(self) -> None:
        self.spirit.stop()


class HardwarePage(Page):
    """Show hardware detection with a soft loading animation."""

    title = "Hardware"

    def __init__(self, app: "JinnInstaller") -> None:
        super().__init__(app)
        self.loaded = False
        self.tick_count = 0
        self.spinner: Gtk.Spinner | None = None

    def build(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_left(28)
        root.set_margin_right(28)

        title = _label(
            "<span size='large' weight='bold'>Reading your machine</span>",
            markup=True,
            wrap=False,
        )
        title.set_halign(Gtk.Align.CENTER)

        self.status = _label("Getting ready to look at your hardware…", wrap=True)
        self.status.set_justify(Gtk.Justification.CENTER)

        self.spinner = Gtk.Spinner()
        self.spinner.set_size_request(56, 56)
        self.spinner.set_halign(Gtk.Align.CENTER)

        self.store = Gtk.ListStore(str, str)
        self.view = Gtk.TreeView(model=self.store)
        for index, heading in enumerate(("Property", "Detected value")):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
            column = Gtk.TreeViewColumn(heading, renderer, text=index)
            column.set_resizable(True)
            column.set_min_width(180)
            self.view.append_column(column)
        self.view.set_visible(False)

        rescan = Gtk.Button(label="Look again")
        rescan.set_halign(Gtk.Align.CENTER)
        rescan.connect("clicked", lambda _button: self._start_scan(force=True))

        self.tags_label = _label("", wrap=True)
        self.tags_label.set_justify(Gtk.Justification.CENTER)

        root.pack_start(title, False, False, 0)
        root.pack_start(self.spinner, False, False, 6)
        root.pack_start(self.status, False, False, 0)
        root.pack_start(_scrolled(self.view), True, True, 4)
        root.pack_start(self.tags_label, False, False, 0)
        root.pack_start(rescan, False, False, 0)
        return root

    def on_enter(self) -> None:
        if not self.loaded:
            self._start_scan()

    def on_leave(self) -> None:
        if self.spinner is not None:
            self.spinner.stop()

    def _start_scan(self, *, force: bool = False) -> None:
        self.loaded = False
        self.tick_count = 0
        self.view.set_visible(False)
        self.tags_label.set_label("")
        self.status.set_label("Detecting your hardware…")
        if self.spinner is not None:
            self.spinner.start()
        self.force_rescan = force
        GLib.timeout_add(140, self._tick)

    def _tick(self) -> bool:
        self.tick_count += 1
        messages = (
            "Checking the display and graphics…",
            "Listening for Wi-Fi and Bluetooth…",
            "Looking for touchpad and backlight…",
            "Matching firmware and support packages…",
        )
        index = min(self.tick_count - 1, len(messages) - 1)
        self.status.set_label(messages[index])
        if self.tick_count < len(messages) + 2:
            return True
        self._load(force=getattr(self, "force_rescan", False))
        return False

    def _load(self, *, force: bool = False) -> None:
        self.hardware_report = hardware.detect()
        self.app.hardware_report = self.hardware_report
        self.store.clear()
        for key, value in self.hardware_report.facts:
            self.store.append((key, value))
        tags = ", ".join(sorted(self.hardware_report.tags)) or "none"
        self.tags_label.set_label(f"Matched hardware tags: {tags}")
        self.status.set_label("All done. Here is what Jinn found.")
        if self.spinner is not None:
            self.spinner.stop()
        self.view.set_visible(True)
        self.loaded = True
        if force:
            log("Hardware scan refreshed")


class ApplicationsPage(Page):
    """Clean application choices with hideable core and optional sections."""

    title = "Applications"

    def __init__(self, app: "JinnInstaller") -> None:
        super().__init__(app)
        self.toggles: dict[str, Gtk.CheckButton] = {}
        self.custom_name = ""
        self.fm_handler = 0

    @property
    def all_packages(self) -> list[pkgmod.Package]:
        return pkgmod.all_packages(self.app.manifests)

    def _role(self, role: str) -> list[pkgmod.Package]:
        return [pkg for pkg in self.all_packages if pkg.role == role]

    @staticmethod
    def _check(pkg: pkgmod.Package) -> Gtk.CheckButton:
        check = Gtk.CheckButton(label=f"{pkg.name} — {pkg.description}")
        check.set_active(pkg.required or pkg.default)
        if pkg.required:
            check.set_sensitive(False)
        return check

    def _hidden_section(
        self, parent: Gtk.Box, title: str, packages: Iterable[pkgmod.Package]
    ) -> tuple[Gtk.Button, Gtk.Revealer]:
        button = Gtk.Button(label=f"Show {title}")
        button.set_halign(Gtk.Align.START)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        content.set_margin_left(12)
        content.set_margin_top(4)
        for pkg in packages:
            check = self._check(pkg)
            self.toggles[pkg.name] = check
            content.pack_start(check, False, False, 0)
        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(160)
        revealer.add(content)

        def toggle(_button: Gtk.Button) -> None:
            opening = not revealer.get_reveal_child()
            revealer.set_reveal_child(opening)
            button.set_label(f"Hide {title}" if opening else f"Show {title}")

        button.connect("clicked", toggle)
        parent.pack_start(button, False, False, 0)
        parent.pack_start(revealer, False, False, 0)
        return button, revealer

    def build(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_left(28)
        root.set_margin_right(28)
        root.pack_start(
            _label("<span size='large' weight='bold'>What goes in?</span>", markup=True, wrap=False),
            False,
            False,
            0,
        )
        root.pack_start(
            _label("Keep the quiet defaults, or open a section and change things."),
            False,
            False,
            0,
        )

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        core = [pkg for pkg in self.app.manifests["core"].packages if not pkg.advanced_only]
        self._hidden_section(inner, "core desktop", core)

        inner.pack_start(_section("Extra apps"), False, False, 0)
        extras = [
            pkg for pkg in self.app.manifests["applications"].packages
            if not pkg.advanced_only and not pkg.role and not pkg.required
        ]
        for pkg in extras:
            check = self._check(pkg)
            self.toggles[pkg.name] = check
            inner.pack_start(check, False, False, 0)

        optional = [pkg for pkg in self.app.manifests["optional"].packages if not pkg.advanced_only]
        self._hidden_section(inner, "optional tools", optional)

        inner.pack_start(_section("Browser"), False, False, 0)
        self.browser_combo = Gtk.ComboBoxText()
        for pkg in self._role("browser-default"):
            self.browser_combo.append(pkg.name, f"{pkg.name} — {pkg.description}")
        for pkg in self._role("browser-optional"):
            self.browser_combo.append(pkg.name, f"{pkg.name} — {pkg.description}")
        first_browser = next(
            (pkg.name for pkg in self._role("browser-default")),
            self.browser_combo.get_active_id() or "",
        )
        self.browser_combo.set_active_id(first_browser)
        inner.pack_start(self.browser_combo, False, False, 0)
        inner.pack_start(
            _label("Chromium uses the tuned low-power launcher when selected."),
            False,
            False,
            0,
        )

        inner.pack_start(_section("File manager"), False, False, 0)
        self.managers = self._role("file-manager")
        self.default_manager = next(
            (pkg.name for pkg in self.managers if pkg.default),
            self.managers[0].name if self.managers else "",
        )
        self.fm_combo = Gtk.ComboBoxText()
        for pkg in self.managers:
            self.fm_combo.append(pkg.name, f"{pkg.name} — {pkg.description}")
        self.fm_combo.append("custom", "Custom Debian package…")
        self.fm_combo.set_active_id(self.default_manager)
        self.fm_handler = self.fm_combo.connect("changed", self._on_manager_changed)
        inner.pack_start(self.fm_combo, False, False, 0)

        custom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.custom_entry = Gtk.Entry()
        self.custom_entry.set_placeholder_text("Debian package name")
        validate = Gtk.Button(label="Check")
        validate.connect("clicked", self._on_validate_custom)
        custom_box.pack_start(self.custom_entry, True, True, 0)
        custom_box.pack_start(validate, False, False, 0)
        self.custom_revealer = Gtk.Revealer()
        self.custom_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.custom_revealer.add(custom_box)
        inner.pack_start(self.custom_revealer, False, False, 0)
        self.custom_info = _label("")
        inner.pack_start(self.custom_info, False, False, 0)

        root.pack_start(_scrolled(inner), True, True, 4)
        return root

    def _on_manager_changed(self, combo: Gtk.ComboBoxText) -> None:
        selected = combo.get_active_id()
        self.custom_revealer.set_reveal_child(selected == "custom")
        if selected == "custom" or not selected or selected == self.default_manager:
            return
        response = _dialog(
            self.app,
            Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.YES_NO,
            f"Use {selected} instead of Thunar?",
            f"{selected} will be installed and chosen as the file manager.",
        )
        if response != Gtk.ResponseType.YES:
            combo.handler_block(self.fm_handler)
            combo.set_active_id(self.default_manager)
            combo.handler_unblock(self.fm_handler)

    def _on_validate_custom(self, _button: Gtk.Button) -> None:
        name = self.custom_entry.get_text().strip()
        if not name:
            self.custom_info.set_label("Enter a Debian package name first.")
            return
        try:
            info = aptmod.validate_package(name)
        except ValueError as exc:
            _dialog(self.app, Gtk.MessageType.ERROR, Gtk.ButtonsType.OK, str(exc))
            self.custom_info.set_label("Input rejected: not Debian package data.")
            return
        if info is None:
            self.custom_info.set_label(f"{name} is not available in the configured apt sources.")
            self.custom_name = ""
            return
        self.custom_name = name
        self.custom_info.set_label(
            f"{info.name} ({info.candidate})\n{info.description}\nDepends: {info.depends}"
        )
        log(f"Validated custom package: {name}")

    def file_manager(self) -> str:
        selected = self.fm_combo.get_active_id() or self.default_manager
        if selected == "custom":
            return self.custom_name
        return selected

    def wants_chromium(self) -> bool:
        """Return True when Chromium was picked as the browser."""
        return self.browser_combo.get_active_id() == "chromium"

    def selected_packages(self) -> list[str]:
        names = [name for name, check in self.toggles.items() if check.get_active()]
        browser = self.browser_combo.get_active_id()
        if browser:
            names.append(browser)
        manager = self.file_manager()
        if manager:
            names.append(manager)
        entry = self.custom_entry.get_text().strip()
        if entry == self.custom_name and self.custom_name:
            names.append(self.custom_name)
        return list(dict.fromkeys(names))

    def validate(self) -> str | None:
        selected = self.fm_combo.get_active_id()
        entry = self.custom_entry.get_text().strip()
        if selected == "custom" and not self.custom_name:
            return "Validate a custom Debian package name or choose another file manager."
        if entry and entry != self.custom_name:
            return "Validate the custom package name before continuing."
        return None


class AdditionalPage(Page):
    """Validate and queue extra Debian packages by name."""

    title = "More Apps"

    def __init__(self, app: "JinnInstaller") -> None:
        super().__init__(app)
        self.store = Gtk.ListStore(str, str)

    def build(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(16)
        root.set_margin_bottom(16)
        root.set_margin_left(20)
        root.set_margin_right(20)
        root.pack_start(_label(self.title, bold=True, wrap=False), False, False, 0)
        root.pack_start(
            _label("Want something else? Type a Debian package name and add it here."),
            False,
            False,
            0,
        )

        entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("e.g. tlp")
        add = Gtk.Button(label="Add")
        add.connect("clicked", self._on_add)
        remove = Gtk.Button(label="Remove selected")
        remove.connect("clicked", self._on_remove)
        entry_box.pack_start(self.entry, True, True, 0)
        entry_box.pack_start(add, False, False, 0)
        entry_box.pack_start(remove, False, False, 0)
        root.pack_start(entry_box, False, False, 0)

        view = Gtk.TreeView(model=self.store)
        for index, heading in enumerate(("Package", "Description")):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
            column = Gtk.TreeViewColumn(heading, renderer, text=index)
            column.set_resizable(True)
            view.append_column(column)
        root.pack_start(_scrolled(view), True, True, 4)

        self.details = Gtk.TextView()
        self.details.set_editable(False)
        self.details.set_wrap_mode(Gtk.WrapMode.WORD)
        root.pack_start(_label("Package details", bold=True, wrap=False), False, False, 0)
        root.pack_start(_scrolled(self.details), True, True, 4)

        self.confirm = Gtk.CheckButton(
            label="Include the validated packages above in this installation"
        )
        root.pack_start(self.confirm, False, False, 0)
        root.pack_start(
            _label("Third-party repositories and local .deb files are out of scope for v1."),
            False,
            False,
            0,
        )
        return root

    def _on_add(self, _button: Gtk.Button) -> None:
        name = self.entry.get_text().strip()
        if not name:
            return
        try:
            info = aptmod.validate_package(name)
        except ValueError as exc:
            _dialog(self.app, Gtk.MessageType.ERROR, Gtk.ButtonsType.OK, str(exc))
            return
        if info is None:
            _dialog(
                self.app,
                Gtk.MessageType.ERROR,
                Gtk.ButtonsType.OK,
                f"{name} is not available in the configured apt sources.",
            )
            return
        for row in self.store:
            if row[0] == name:
                return
        self.store.append((name, info.description))
        buffer = self.details.get_buffer()
        buffer.set_text(
            f"Package: {info.name}\nVersion: {info.candidate}\n"
            f"Description: {info.description}\nDepends: {info.depends}\n"
        )
        self.confirm.set_active(False)
        self.entry.set_text("")
        log(f"Queued additional package: {name}")

    def _on_remove(self, _button: Gtk.Button) -> None:
        view = next(
            widget
            for widget in self._walk(self)
            if isinstance(widget, Gtk.TreeView)
        )
        selection = view.get_selection()
        model, tree_iter = selection.get_selected()
        if tree_iter is not None:
            model.remove(tree_iter)

    @staticmethod
    def _walk(widget: Gtk.Widget) -> Iterable[Gtk.Widget]:
        yield widget
        if hasattr(widget, "get_children"):
            for child in widget.get_children():
                yield from AdditionalPage._walk(child)

    def selected_packages(self) -> list[str]:
        if not self.confirm.get_active():
            return []
        return [row[0] for row in self.store]

    def validate(self) -> str | None:
        if len(self.store) > 0 and not self.confirm.get_active():
            return "Confirm the queued additional packages before continuing."
        return None


class AdvancedPage(Page):
    """Alternatives, firmware choice, and card-based disk workflows."""

    title = "Advanced"

    def __init__(self, app: "JinnInstaller") -> None:
        super().__init__(app)
        self.advanced_toggles: dict[str, Gtk.CheckButton] = {}
        self.devices_loaded = False
        self.selected_mode = "none"
        self.mode_cards: dict[str, Gtk.Button] = {}
        self.mode_marks: dict[str, Gtk.Label] = {}

    def _card(self, mode: str, title: str, body: str) -> Gtk.Button:
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_hexpand(True)
        button.get_style_context().add_class("jinn-card")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        content.set_border_width(12)
        heading = _label(f"<b>{title}</b>", markup=True, wrap=False)
        detail = _label(body, wrap=True)
        mark = _label("", wrap=False)
        content.pack_start(heading, False, False, 0)
        content.pack_start(detail, False, False, 0)
        content.pack_start(mark, False, False, 0)
        button.add(content)
        button.connect("clicked", lambda _button: self._select_mode(mode))
        self.mode_cards[mode] = button
        self.mode_marks[mode] = mark
        return button

    def build(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_left(28)
        root.set_margin_right(28)
        root.pack_start(
            _label("<span size='large' weight='bold'>Advanced choices</span>", markup=True, wrap=False),
            False,
            False,
            0,
        )

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        inner.pack_start(_section("Extra session"), False, False, 0)
        for pkg in pkgmod.all_packages(self.app.manifests):
            if not pkg.advanced_only:
                continue
            check = Gtk.CheckButton(label="niri — Wayland scrollable-tiling session")
            check.set_active(pkg.default)
            self.advanced_toggles[pkg.name] = check
            inner.pack_start(check, False, False, 0)
        inner.pack_start(
            _label("Debian 13 does not package niri yet. Jinn skips it if it is missing."),
            False,
            False,
            0,
        )

        inner.pack_start(_section("Firmware"), False, False, 0)
        self.firmware_check = Gtk.CheckButton(
            label="Include non-free firmware for Wi-Fi and graphics"
        )
        inner.pack_start(self.firmware_check, False, False, 0)

        inner.pack_start(_section("Disk mode"), False, False, 0)
        self.safe_card = self._card("none", "Leave my disks alone", "Nothing on disk changes. This is the default.")
        inner.pack_start(self.safe_card, False, False, 0)

        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        choices.pack_start(
            self._card("erase", "Erase a disk", "Every partition on the chosen disk will be destroyed."),
            False,
            False,
            0,
        )
        choices.pack_start(
            self._card("dual", "Dual-boot", "Use existing partitions without formatting them."),
            False,
            False,
            0,
        )
        choices.pack_start(
            self._card("manual", "Manual", "Choose partitions and optional formatting yourself."),
            False,
            False,
            0,
        )
        inner.pack_start(choices, False, False, 0)

        self.disk_warning = _label("", markup=True, wrap=True)
        self.disk_warning.set_justify(Gtk.Justification.CENTER)
        inner.pack_start(self.disk_warning, False, False, 4)

        self.target_grid = Gtk.Grid()
        self.target_grid.set_row_spacing(5)
        self.target_grid.set_column_spacing(8)
        self.target_grid.set_margin_top(4)

        self.disk_combo = Gtk.ComboBoxText()
        self.root_combo = Gtk.ComboBoxText()
        self.efi_combo = Gtk.ComboBoxText()
        self.home_combo = Gtk.ComboBoxText()
        self.format_root = Gtk.CheckButton(label="Format root partition (ext4)")
        self.format_home = Gtk.CheckButton(label="Format home partition (ext4)")

        rows = (
            (0, "Whole disk to erase", self.disk_combo),
            (1, "Existing root partition", self.root_combo),
            (2, "EFI partition (optional)", self.efi_combo),
            (3, "Home partition (optional)", self.home_combo),
        )
        for row, text, combo in rows:
            self.target_grid.attach(_label(text, wrap=False), 0, row, 1, 1)
            self.target_grid.attach(combo, 1, row, 1, 1)
        self.target_grid.attach(self.format_root, 1, 4, 1, 1)
        self.target_grid.attach(self.format_home, 1, 5, 1, 1)
        inner.pack_start(self.target_grid, False, False, 0)

        self.skipped_label = _label("", wrap=True)
        inner.pack_start(self.skipped_label, False, False, 0)

        self.ack_check = Gtk.CheckButton()
        self.ack_label = _label("", markup=True, wrap=True)
        self.ack_check.add(self.ack_label)
        inner.pack_start(self.ack_check, False, False, 0)

        self.preview_button = Gtk.Button(label="Show disk actions")
        self.preview_button.connect("clicked", self._on_preview)
        inner.pack_start(self.preview_button, False, False, 0)
        self.preview_view = Gtk.TextView()
        self.preview_view.set_editable(False)
        self.preview_view.set_wrap_mode(Gtk.WrapMode.WORD)
        inner.pack_start(_scrolled(self.preview_view), True, True, 4)

        root.pack_start(_scrolled(inner), True, True, 0)
        self._select_mode("none")
        return root

    def on_enter(self) -> None:
        if not self.devices_loaded:
            self._load_devices()

    def _load_devices(self) -> None:
        try:
            devices, skipped = disks.selectable_devices()
        except disks.DiskError as exc:
            self.preview_view.get_buffer().set_text(f"Could not list devices: {exc}")
            return
        for combo in (self.disk_combo, self.root_combo, self.efi_combo, self.home_combo):
            combo.remove_all()
        for device in devices:
            note = disks.device_warning(device)
            text = device.display + (f"  [{note}]" if note else "")
            if device.type == "disk":
                self.disk_combo.append(device.path, text)
            elif device.type == "part":
                for combo in (self.root_combo, self.efi_combo, self.home_combo):
                    combo.append(device.path, text)
        if skipped:
            self.skipped_label.set_label(
                "Hidden for safety: " + "; ".join(skipped)
            )
        else:
            self.skipped_label.set_label("")
        self.devices_loaded = True
        log(f"Disk detection offered {len(devices)} device(s), hid {len(skipped)}")

    def _mode(self) -> str:
        return self.selected_mode

    def _select_mode(self, mode: str) -> None:
        self.selected_mode = mode
        destructive = mode != "none"
        for key, button in self.mode_cards.items():
            context = button.get_style_context()
            if key == mode:
                context.add_class("selected")
                self.mode_marks[key].set_label("● Selected")
            else:
                context.remove_class("selected")
                self.mode_marks[key].set_label("")
        self.target_grid.set_sensitive(destructive)
        self.ack_check.set_sensitive(destructive)
        self.preview_button.set_sensitive(destructive)
        self.format_root.set_sensitive(mode == "manual")
        self.format_home.set_sensitive(mode == "manual")

        warning = "Your disks stay exactly as they are."
        acknowledgement = "Disk changes are allowed"
        if mode == "erase":
            warning = (
                "<span foreground='#e06c75'><b>This will erase every partition "
                "on the disk you choose. All data on it will be gone.</b></span>"
            )
            acknowledgement = (
                "<span foreground='#e06c75'><b>I understand this will erase the selected disk</b></span>"
            )
        elif destructive:
            warning = (
                "<span foreground='#e06c75'><b>This will modify partitions on the "
                "disk you choose. Make a backup first.</b></span>"
            )
            acknowledgement = (
                "<span foreground='#e06c75'><b>I understand this will modify the selected disk</b></span>"
            )
        self.disk_warning.set_markup(warning)
        self.ack_label.set_markup(acknowledgement)
        self.ack_check.set_active(False)
        self.app.disk_dry_run = self.app.dry_run

    def _chosen(self, combo: Gtk.ComboBoxText) -> str:
        return combo.get_active_id() or ""

    def _build_plan(self) -> list[disks.PlanStep]:
        mode = self._mode()
        if mode == "none":
            return []
        if mode == "erase":
            disk = self._chosen(self.disk_combo)
            if not disk:
                raise disks.DiskError("Select a whole disk to erase.")
            return disks.build_erase_plan(disk)
        root = self._chosen(self.root_combo)
        if not root:
            raise disks.DiskError("Select an existing root partition.")
        efi = self._chosen(self.efi_combo)
        if mode == "dual":
            return disks.build_dual_boot_plan(root, efi)
        home = self._chosen(self.home_combo)
        return disks.build_manual_plan(
            root,
            efi,
            home,
            format_root=self.format_root.get_active(),
            format_home=self.format_home.get_active(),
        )

    def _on_preview(self, _button: Gtk.Button) -> None:
        try:
            plan = self._build_plan()
        except disks.DiskError as exc:
            self.preview_view.get_buffer().set_text(f"REFUSED: {exc}")
            _dialog(self.app, Gtk.MessageType.ERROR, Gtk.ButtonsType.OK, str(exc))
            return
        lines = disks.preview_plan(plan, log_fn=self.app.ui_log)
        self.preview_view.get_buffer().set_text("\n".join(lines))

    def validate(self) -> str | None:
        mode = self._mode()
        self.app.firmware_nonfree = self.firmware_check.get_active()
        self.app.advanced_packages = [
            name for name, check in self.advanced_toggles.items() if check.get_active()
        ]
        self.app.disk_dry_run = self.app.dry_run
        self.app.disk_mode = mode
        if mode == "none":
            self.app.disk_plan = []
            self.app.disk_phrase = ""
            self.app.disk_expected_phrase = ""
            return None
        if not self.ack_check.get_active():
            return "Tick the red confirmation line before changing disks."
        expected = (
            disks.ERASE_CONFIRM_PHRASE
            if mode == "erase"
            else disks.MODIFY_CONFIRM_PHRASE
        )
        try:
            self.app.disk_plan = self._build_plan()
        except disks.DiskError as exc:
            return str(exc)
        self.app.disk_phrase = expected
        self.app.disk_expected_phrase = expected
        return None

    def summary(self) -> list[str]:
        lines = [
            f"Non-free firmware: {'included' if self.firmware_check.get_active() else 'not included'}"
        ]
        selected = [name for name, check in self.advanced_toggles.items() if check.get_active()]
        lines.append("Extra sessions: " + (", ".join(selected) or "none"))
        lines.append(f"Disk mode: {self._mode()}")
        return lines


class SummaryPage(Page):
    """Final review with a human confirmation before installation."""

    title = "Ready to transition?"

    def build(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_left(28)
        root.set_margin_right(28)
        root.pack_start(
            _label("<span size='large' weight='bold'>Ready to transition?</span>", markup=True, wrap=False),
            False,
            False,
            0,
        )
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD)
        root.pack_start(_scrolled(self.view), True, True, 4)
        self.confirm = Gtk.CheckButton(label="Yes, let’s do this")
        root.pack_start(self.confirm, False, False, 0)
        return root

    def on_enter(self) -> None:
        self.app.final_packages = self.app.collect_packages()
        lines = [
            f"Target user: {os.environ.get('USER') or os.environ.get('LOGNAME') or 'current user'}",
            f"Target home: {os.environ.get('HOME') or 'current HOME'}",
            "",
            f"Packages selected: {len(self.app.final_packages)}",
            ", ".join(self.app.final_packages) or "(none)",
            "",
        ]
        for page_id in ("hardware", "applications", "additional", "advanced"):
            page = self.app.pages[page_id]
            lines.extend(page.summary())
            lines.append("")
        if self.app.dry_run:
            lines.append("GLOBAL DRY RUN: no apt changes, no file writes, no disk actions.")
        self.view.get_buffer().set_text("\n".join(lines))
        log("Summary displayed")

    def validate(self) -> str | None:
        if not self.confirm.get_active():
            return "Confirm the summary before starting the installation."
        return None


class InstallPage(Page):
    """Centred install screen with a progress bar and hideable logs."""

    title = "Install"

    def build(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        box.set_margin_top(36)
        box.set_margin_bottom(36)
        box.set_margin_left(40)
        box.set_margin_right(40)

        title = _label(
            "<span size='large' weight='bold'>Installing…</span>",
            markup=True,
            wrap=False,
        )
        title.set_halign(Gtk.Align.CENTER)
        subtitle = _label("The quiet helper spirit is doing its work.", wrap=True)
        subtitle.set_justify(Gtk.Justification.CENTER)

        self.progress = Gtk.ProgressBar()
        self.progress.set_show_text(True)
        self.progress.set_text("Preparing…")
        self.progress.set_size_request(420, 24)

        self.log_button = Gtk.Button(label="Show logs")
        self.log_button.set_halign(Gtk.Align.CENTER)
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD)
        self.log_revealer = Gtk.Revealer()
        self.log_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.log_revealer.add(_scrolled(self.view))
        self.log_revealer.set_size_request(560, 220)

        self.log_button.connect("clicked", self._toggle_logs)

        box.pack_start(title, False, False, 0)
        box.pack_start(subtitle, False, False, 0)
        box.pack_start(self.progress, False, False, 8)
        box.pack_start(self.log_button, False, False, 0)
        box.pack_start(self.log_revealer, True, True, 0)
        return box

    def _toggle_logs(self, _button: Gtk.Button) -> None:
        opening = not self.log_revealer.get_reveal_child()
        self.log_revealer.set_reveal_child(opening)
        self.log_button.set_label("Hide logs" if opening else "Show logs")

    def on_enter(self) -> None:
        if not self.app.install_started:
            self.app.install_started = True
            self.app.install_running = True
            thread = threading.Thread(target=self.app.install_worker, daemon=True)
            thread.start()

    def validate(self) -> str | None:
        return None


class DonePage(Page):
    """Completion screen with another quiet animation."""

    title = "Done"

    def build(self) -> Gtk.Widget:
        grid = Gtk.Grid()
        grid.set_row_spacing(12)
        grid.set_halign(Gtk.Align.CENTER)
        grid.set_valign(Gtk.Align.CENTER)
        grid.set_margin_top(24)
        grid.set_margin_bottom(24)
        grid.set_margin_left(24)
        grid.set_margin_right(24)
        self.spirit = SpiritAnimation()
        self.result = _label("", wrap=True)
        self.result.set_justify(Gtk.Justification.CENTER)
        self.detail = _label("", wrap=True)
        self.detail.set_justify(Gtk.Justification.CENTER)
        grid.attach(self.spirit, 0, 0, 1, 1)
        grid.attach(self.result, 0, 1, 1, 1)
        grid.attach(self.detail, 0, 2, 1, 1)
        return grid

    def on_enter(self) -> None:
        self.spirit.start()
        self.result.set_markup(
            "<b><span size='large'>Jinn OS is ready.</span></b>"
            if self.app.result_ok
            else "<b><span foreground='#b3261e' size='large'>Installation needs attention.</span></b>"
        )
        self.detail.set_label(self.app.result_message)

    def on_leave(self) -> None:
        self.spirit.stop()


class JinnInstaller(Gtk.Application):
    """GTK application object coordinating pages and installation."""

    def __init__(self, *, dry_run: bool = False) -> None:
        super().__init__(
            application_id="org.jinnos.Installer",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.dry_run = dry_run
        self.manifests = pkgmod.load_manifests()
        self.hardware_report: hardware.HardwareReport | None = None
        self.firmware_nonfree = False
        self.advanced_packages: list[str] = []
        self.disk_mode = "none"
        self.disk_plan: list[disks.PlanStep] = []
        self.disk_phrase = ""
        self.disk_expected_phrase = ""
        self.disk_dry_run = True
        self.final_packages: list[str] = []
        self.install_started = False
        self.install_running = False
        self.result_ok = False
        self.result_message = ""
        self.window: Gtk.ApplicationWindow | None = None
        self.current = "welcome"
        self.pages: dict[str, Page] = {}

    def do_activate(self) -> None:
        """Build the UI once the application is activated."""
        css = b"""
        .jinn-card {
            border: 1px solid #34384f;
            border-radius: 12px;
            background-color: #171a24;
            padding: 10px;
        }
        .jinn-card.selected {
            border: 1px solid #8f7cff;
            background-color: #221d35;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        window = Gtk.ApplicationWindow(application=self, title="Jinn OS Installer")
        window.set_default_size(920, 720)
        window.set_position(Gtk.WindowPosition.CENTER)
        self.window = window

        self.pages = {
            "welcome": WelcomePage(self),
            "hardware": HardwarePage(self),
            "applications": ApplicationsPage(self),
            "additional": AdditionalPage(self),
            "advanced": AdvancedPage(self),
            "summary": SummaryPage(self),
            "install": InstallPage(self),
            "done": DonePage(self),
        }

        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        stack.set_transition_duration(180)
        for page_id in PAGE_IDS:
            stack.add_named(self.pages[page_id].build(), page_id)
        self.stack = stack
        self.install_view = self.pages["install"].view
        self.progress = self.pages["install"].progress

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        nav.set_margin_top(8)
        nav.set_margin_bottom(12)
        nav.set_margin_left(20)
        nav.set_margin_right(20)
        self.back_button = Gtk.Button(label="Back")
        self.back_button.connect("clicked", self._on_back)
        self.next_button = Gtk.Button(label="Next")
        self.next_button.connect("clicked", self._on_next)
        self.quit_button = Gtk.Button(label="Quit")
        self.quit_button.connect("clicked", self._on_quit)
        self.dry_label = _label(
            "<span foreground='#e06c75'><b>NOTHING WILL BE INSTALLED</b></span>",
            markup=True,
            wrap=False,
        )
        self.dry_label.set_visible(self.dry_run)
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        nav.pack_start(self.back_button, False, False, 0)
        nav.pack_start(spacer, True, True, 0)
        nav.pack_start(self.dry_label, False, False, 0)
        nav.pack_start(self.quit_button, False, False, 0)
        nav.pack_start(self.next_button, False, False, 0)

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        layout.pack_start(stack, True, True, 0)
        layout.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        layout.pack_start(nav, False, False, 0)
        window.add(layout)
        window.show_all()
        self._show("welcome")

    def _show(self, page_id: str) -> None:
        previous = self.current
        if previous in self.pages:
            self.pages[previous].on_leave()
        self.current = page_id
        self.stack.set_visible_child_name(page_id)
        self.pages[page_id].on_enter()
        self._update_nav()

    def _update_nav(self) -> None:
        busy = self.install_running
        self.back_button.set_sensitive(
            self.current not in ("welcome", "install", "done") and not busy
        )
        self.quit_button.set_sensitive(not busy)
        self.next_button.set_visible(self.current not in ("install", "welcome"))
        self.next_button.set_sensitive(not busy)
        if self.current == "summary":
            self.next_button.set_label("Install")
        elif self.current == "done":
            self.next_button.set_label("Close")
        else:
            self.next_button.set_label("Next")

    def _on_next(self, _button: Gtk.Button | None = None) -> None:
        if self.current == "done":
            self.quit()
            return
        error = self.pages[self.current].validate()
        if error:
            _dialog(self.app_or_self(), Gtk.MessageType.ERROR, Gtk.ButtonsType.OK, error)
            return
        index = PAGE_IDS.index(self.current)
        self._show(PAGE_IDS[index + 1])

    def _on_back(self, _button: Gtk.Button) -> None:
        index = PAGE_IDS.index(self.current)
        if index > 0 and self.current != "install":
            self._show(PAGE_IDS[index - 1])

    def _on_quit(self, _button: Gtk.Button) -> None:
        response = _dialog(
            self,
            Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.YES_NO,
            "Quit the Jinn OS installer?",
        )
        if response == Gtk.ResponseType.YES:
            self.quit()

    def app_or_self(self) -> "JinnInstaller":
        """Return self; kept as a named helper for dialog calls."""
        return self

    def ui_log(self, message: str) -> None:
        """Thread-safe append to the install page log view."""
        def append() -> bool:
            buffer = self.install_view.get_buffer()
            buffer.insert(buffer.get_end_iter(), message.rstrip() + "\n")
            return False

        GLib.idle_add(append)

    def ui_progress(self, fraction: float | None = None, text: str = "") -> None:
        """Thread-safe progress update."""
        def update() -> bool:
            if fraction is None:
                self.progress.pulse()
            else:
                self.progress.set_fraction(fraction)
            if text:
                self.progress.set_text(text)
            return False

        GLib.idle_add(update)

    def collect_packages(self) -> list[str]:
        """Combine manifest selections, hardware rules, and extra packages."""
        names: list[str] = []
        if self.hardware_report is None:
            self.hardware_report = hardware.detect()
        for page in ("applications", "advanced", "additional"):
            names.extend(self.pages[page].selected_packages())
        names.extend(self.advanced_packages)
        tags = set(self.hardware_report.tags)
        if self.firmware_nonfree:
            tags.add("firmware_nonfree")
        names.extend(pkg.name for pkg in pkgmod.packages_for_tags(self.manifests, tags))
        optional_missing = {
            pkg.name
            for manifest in self.manifests.values()
            for pkg in manifest.packages
            if pkg.allowed_missing
        }
        filtered = [name for name in names if name not in optional_missing]
        if optional_missing.intersection(names):
            self.ui_log(
                "Skipped packages not available in Debian repositories: "
                + ", ".join(sorted(optional_missing.intersection(names)))
            )
        return list(dict.fromkeys(filtered))

    def install_worker(self) -> None:
        """Perform the install. All external commands use argv lists."""
        success = False
        message = ""
        try:
            log("Jinn OS installation started")
            self.ui_progress(0.05, "Validating packages…")
            names = self.collect_packages()
            self.ui_log(f"Selected packages ({len(names)}): {', '.join(names)}")
            available, missing = aptmod.validate_many(names)
            if missing:
                raise RuntimeError(
                    "These packages are unavailable in the apt sources: " + ", ".join(missing)
                )
            self.ui_progress(0.20, "Installing packages…")
            aptmod.install_packages(
                available,
                dry_run=self.dry_run,
                refresh=not self.dry_run,
                log_fn=self.ui_log,
            )
            self.ui_progress(0.70, "Installing user files…")
            filesmod.install_user_files(
                dry_run=self.dry_run,
                include_chromium=self.pages["applications"].wants_chromium(),
                manifests=self.manifests,
                log_fn=self.ui_log,
            )
            if self.disk_plan:
                self.ui_progress(0.85, "Processing disk plan…")
                disks.execute_plan(
                    self.disk_plan,
                    dry_run=self.dry_run or self.disk_dry_run,
                    confirmation_phrase=self.disk_phrase,
                    expected_phrase=self.disk_expected_phrase,
                    log_fn=self.ui_log,
                )
            self.ui_progress(1.0, "Finished")
            success = True
            message = (
                "Dry run finished. No apt changes, file writes, or disk actions were applied."
                if self.dry_run
                else "Packages and user files are in place. Log out and back in to start the desktop."
            )
            log("Jinn OS installation finished successfully")
        except Exception as exc:  # noqa: BLE001 - report any failure to the UI
            message = str(exc)
            log(f"Jinn OS installation failed: {message}")
        GLib.idle_add(self._finish_install, success, message)

    def _finish_install(self, success: bool, message: str) -> bool:
        self.result_ok = success
        self.result_message = message
        self.install_running = False
        self._update_nav()
        self._show("done")
        return False


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point used by ``install.sh`` via ``python3 -m installer.app``."""
    parser = argparse.ArgumentParser(prog="jinn-installer", description="Jinn OS installer")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate apt actions, write no user files, and never execute disk commands",
    )
    args = parser.parse_args(list(argv) if argv is not None else sys.argv[1:])
    log(f"Launching Jinn OS installer (dry_run={args.dry_run})")
    app = JinnInstaller(dry_run=args.dry_run)
    return int(app.run([sys.argv[0]]))


if __name__ == "__main__":
    raise SystemExit(main())
