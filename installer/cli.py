"""Terminal installer for Jinn OS.

No GTK, no desktop, no display server. The flow mirrors the graphical
installer: hardware scan, applications, extra packages, advanced options,
summary, install. Everything still goes through argv lists and Debian package
validation; nothing is passed to a shell.
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Iterable, Sequence

from . import apt as aptmod
from . import disks, files as filesmod, hardware, packages as pkgmod
from .paths import log
from .system import log as system_log

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
CYAN = "\033[36m"
VIOLET = "\033[38;5;141m"

FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


def say(text: str = "", color: str = "") -> None:
    """Print one line with optional colour."""
    if color:
        print(f"{color}{text}{RESET}", flush=True)
    else:
        print(text, flush=True)


def banner() -> None:
    say("")
    say(r"   ╭────────────────────────────╮", VIOLET)
    say(r"   │      ✦    ✧     ✦          │", VIOLET)
    say(r"   │        quiet helper        │", DIM)
    say(r"   ╰────────────────────────────╯", VIOLET)
    say("  J I N N   O S", BOLD + CYAN)
    say("  Debian 13 · made to feel like yours", DIM)
    say("")


def spin(label: str, seconds: float = 0.9) -> None:
    """Small loading animation that does not need GTK."""
    steps = max(3, int(seconds / 0.09))
    for index in range(steps):
        frame = FRAMES[index % len(FRAMES)]
        print(f"\r  {CYAN}{frame}{RESET}  {label}", end="", flush=True)
        time.sleep(0.09)
    print("\r" + " " * 72 + "\r", end="", flush=True)
    say(f"  {GREEN}✓{RESET}  {label}")


def bar(fraction: float, width: int = 28) -> str:
    filled = max(0, min(width, int(fraction * width)))
    return f"{'█' * filled}{'░' * (width - filled)}"


def ask(text: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        answer = input(f"  {text}{suffix}: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def ask_yes(text: str, default: bool = False, auto_yes: bool = False) -> bool:
    if auto_yes:
        return True
    hint = "Y/n" if default else "y/N"
    answer = ask(f"{text} ({hint})", "y" if default else "n").lower()
    return answer in {"y", "yes"}


def ask_choice(title: str, options: Sequence[tuple[str, str]], auto_yes: bool = False) -> str:
    say(f"\n  {BOLD}{title}{RESET}")
    for index, (_value, label) in enumerate(options, 1):
        say(f"    {index}. {label}")
    if auto_yes:
        return options[0][0]
    answer = ask("Pick a number", "1")
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1][0]
    say("  Not a valid pick. Using the default.", DIM)
    return options[0][0]


def echo_log(message: str) -> None:
    line = message.rstrip()
    if line:
        say(f"    {DIM}{line}{RESET}")


class TerminalInstaller:
    """Collect choices and perform the same install as the GTK app."""

    def __init__(self, *, dry_run: bool = False, auto_yes: bool = False) -> None:
        self.dry_run = dry_run
        self.auto_yes = auto_yes
        self.manifests = pkgmod.load_manifests()
        self.hardware_report: hardware.HardwareReport | None = None
        self.firmware_nonfree = False
        self.want_chromium = False
        self.file_manager = "thunar"
        self.extra_packages: list[str] = []
        self.advanced_packages: list[str] = []
        self.disk_mode = "none"
        self.disk_plan: list[disks.PlanStep] = []
        self.disk_phrase = ""
        self.disk_expected_phrase = ""
        self.disk_dry_run = dry_run

    def run(self) -> int:
        banner()
        spin("waking the quiet helper spirit")
        if not ask_yes("Are you ready to define yourself?", True, self.auto_yes):
            say("  No problem. Nothing was changed.", DIM)
            return 0

        if disks.is_live_media():
            say(
                "  Note: this sets up the live session you booted. "
                "It does not install a fresh Debian base onto another disk.",
                DIM,
            )

        self.hardware_page()
        self.applications_page()
        self.more_apps_page()
        self.advanced_page()
        if not self.summary_page():
            return 0
        return self.install_page()

    def hardware_page(self) -> None:
        say(f"\n{BOLD}  ── Hardware ──{RESET}")
        spin("listening to your machine")
        self.hardware_report = hardware.detect()
        for key, value in self.hardware_report.facts:
            say(f"    {DIM}{key:<18}{RESET} {value}")
        tags = ", ".join(sorted(self.hardware_report.tags)) or "none"
        say(f"    {DIM}selection tags:{RESET} {tags}")

    def applications_page(self) -> None:
        say(f"\n{BOLD}  ── Applications ──{RESET}")
        spin("arranging the core desktop")
        core = [p for p in self.manifests["core"].packages if not p.advanced_only]
        say(f"    {GREEN}✓{RESET}  Core desktop ({len(core)} packages, always included)")
        say(f"    {GREEN}✓{RESET}  Firefox ESR as the default browser")

        browsers = [
            ("firefox", "Firefox ESR — quiet default"),
            ("chromium", "Chromium — tuned launcher, optional"),
        ]
        if ask_choice("Web browser", browsers, self.auto_yes) == "chromium":
            self.want_chromium = True

        managers = [
            (p.name, f"{p.name} — {p.description}")
            for p in pkgmod.all_packages(self.manifests)
            if p.role == "file-manager"
        ]
        managers.append(("custom", "Custom Debian package…"))
        picked = ask_choice("File manager", managers, self.auto_yes)
        if picked == "custom":
            while True:
                name = ask("Debian package name").strip()
                if not name:
                    break
                try:
                    info = aptmod.validate_package(name)
                except ValueError as exc:
                    say(f"    {RED}{exc}{RESET}")
                    continue
                if info is None:
                    say(f"    {RED}{name} is not in the apt sources.{RESET}")
                    continue
                self.file_manager = name
                say(f"    {GREEN}✓{RESET}  {info.name} ({info.candidate})")
                break
        else:
            self.file_manager = picked

        suggested = [
            p for p in self.manifests["applications"].packages
            if not p.role and not p.advanced_only and p.default and not p.required
        ]
        if suggested and ask_yes("Install the suggested extras?", True, self.auto_yes):
            self.extra_packages.extend(p.name for p in suggested)

        optional = [p for p in self.manifests["optional"].packages if p.default]
        if optional and ask_yes("Add the optional starter tools?", False, self.auto_yes):
            self.extra_packages.extend(p.name for p in optional)

    def more_apps_page(self) -> None:
        say(f"\n{BOLD}  ── More apps ──{RESET}")
        names = ask("Extra Debian packages, separated by spaces", "")
        if not names:
            return
        for name in names.split():
            try:
                info = aptmod.validate_package(name)
            except ValueError as exc:
                say(f"    {RED}{exc}{RESET}")
                continue
            if info is None:
                say(f"    {RED}{name} is not available. Skipped.{RESET}")
                continue
            self.extra_packages.append(name)
            say(f"    {GREEN}✓{RESET}  {info.name} ({info.candidate})")

    def advanced_page(self) -> None:
        say(f"\n{BOLD}  ── Advanced ──{RESET}")
        self.firmware_nonfree = ask_yes(
            "Include non-free firmware for Wi-Fi and graphics?", False, self.auto_yes
        )
        if ask_yes("Include niri Wayland session when available?", False, self.auto_yes):
            self.advanced_packages.append("niri")
            say("    Debian 13 has no packaged niri build. Jinn will skip it if missing.", DIM)

        options = [
            ("none", "Leave disks alone (safe default)"),
            ("erase", "Erase a whole disk"),
            ("dual", "Dual-boot with existing partitions"),
            ("manual", "Manual partition choices"),
        ]
        self.disk_mode = ask_choice("Disk mode", options, self.auto_yes)

        if self.disk_mode == "none":
            say(f"    {GREEN}✓{RESET}  Your disks will not be touched.")
            return

        expected = (
            disks.ERASE_CONFIRM_PHRASE
            if self.disk_mode == "erase"
            else disks.MODIFY_CONFIRM_PHRASE
        )
        action = "ERASE ALL DATA ON" if self.disk_mode == "erase" else "MODIFY PARTITIONS ON"
        say(f"    {RED}{BOLD}Warning: this will {action} the selected disk.{RESET}")

        devices, skipped = disks.selectable_devices(auto_only=self.auto_yes)
        for device in devices:
            note = disks.device_warning(device)
            text = device.display + (f"  [{note}]" if note else "")
            say(f"      {text}")
        if skipped:
            say(f"    {DIM}Hidden for safety: {'; '.join(skipped)}{RESET}")

        try:
            self.disk_plan = self._build_plan(devices)
        except disks.DiskError as exc:
            say(f"    {RED}Refused: {exc}{RESET}")
            self.disk_mode = "none"
            return

        disks.preview_plan(self.disk_plan, log_fn=echo_log)
        if not ask_yes("I understand the warning above. Continue?", False, self.auto_yes):
            say("    Disk actions cancelled. Nothing was changed.")
            self.disk_mode = "none"
            self.disk_plan = []
            return
        self.disk_phrase = expected
        self.disk_expected_phrase = expected

    def _pick_device(self, devices: Iterable[disks.Device], kind: str, label: str) -> str:
        matches = [d for d in devices if d.type == kind]
        if not matches:
            raise disks.DiskError(f"No {label} was found.")
        options = [(d.path, d.display) for d in matches]
        return ask_choice(label, options, self.auto_yes)

    def _build_plan(self, devices: Iterable[disks.Device]) -> list[disks.PlanStep]:
        devices = list(devices)
        if self.disk_mode == "erase":
            return disks.build_erase_plan(self._pick_device(devices, "disk", "Whole disk to erase"))
        root = self._pick_device(devices, "part", "Existing root partition")
        efi_options = [d for d in devices if d.type == "part"]
        efi = ""
        if efi_options and ask_yes("Use an EFI partition?", False, self.auto_yes):
            efi = self._pick_device(efi_options, "part", "EFI partition")
        if self.disk_mode == "dual":
            return disks.build_dual_boot_plan(root, efi)
        home = ""
        home_options = [d for d in devices if d.type == "part"]
        if home_options and ask_yes("Use a separate home partition?", False, self.auto_yes):
            home = self._pick_device(home_options, "part", "Home partition")
        return disks.build_manual_plan(
            root,
            efi,
            home,
            format_root=ask_yes("Format root as ext4?", False, self.auto_yes),
            format_home=bool(home) and ask_yes("Format home as ext4?", False, self.auto_yes),
        )

    def collect_packages(self) -> list[str]:
        names: list[str] = []
        for key in ("core", "applications", "optional"):
            for pkg in self.manifests[key].packages:
                if pkg.advanced_only or pkg.role == "file-manager":
                    continue
                if pkg.required or pkg.default:
                    names.append(pkg.name)
        names.extend(self.extra_packages)
        names.append(self.file_manager)
        if self.want_chromium:
            names.append("chromium")
        names.extend(self.advanced_packages)
        tags = set(self.hardware_report.tags if self.hardware_report else ())
        if self.firmware_nonfree:
            tags.add("firmware_nonfree")
        names.extend(p.name for p in pkgmod.packages_for_tags(self.manifests, tags))

        optional_missing = {
            pkg.name
            for manifest in self.manifests.values()
            for pkg in manifest.packages
            if pkg.allowed_missing
        }
        skipped = optional_missing.intersection(names)
        if skipped:
            say(f"    {DIM}Skipped unavailable packages: {', '.join(sorted(skipped))}{RESET}")
        return [name for name in dict.fromkeys(names) if name not in optional_missing]

    def summary_page(self) -> bool:
        names = self.collect_packages()
        say(f"\n{BOLD}  ── Ready to transition? ──{RESET}")
        say(f"    Packages: {len(names)}")
        say("    " + ", ".join(names))
        say(f"    File manager: {self.file_manager}")
        say(f"    Non-free firmware: {'yes' if self.firmware_nonfree else 'no'}")
        say(f"    Disk mode: {self.disk_mode}")
        if self.dry_run:
            say(f"    {DIM}Test mode: no real apt changes or disk writes.{RESET}")
        return ask_yes("Start the install?", True, self.auto_yes)

    def install_page(self) -> int:
        say(f"\n{BOLD}  Installing…{RESET}")
        try:
            self._progress(0.05, "Validating packages")
            names = self.collect_packages()
            available, missing = aptmod.validate_many(names)
            if missing:
                raise RuntimeError("Unavailable packages: " + ", ".join(missing))

            self._progress(0.20, "Installing packages")
            aptmod.install_packages(
                available,
                dry_run=self.dry_run,
                refresh=not self.dry_run,
                log_fn=echo_log,
            )

            self._progress(0.70, "Placing dotfiles and launchers")
            filesmod.install_user_files(
                dry_run=self.dry_run,
                include_chromium=self.want_chromium,
                manifests=self.manifests,
                log_fn=echo_log,
            )

            if self.disk_plan:
                self._progress(0.85, "Processing disk plan")
                disks.execute_plan(
                    self.disk_plan,
                    dry_run=self.dry_run or self.disk_dry_run,
                    confirmation_phrase=self.disk_phrase,
                    expected_phrase=self.disk_expected_phrase,
                    log_fn=echo_log,
                )

            self._progress(1.0, "Finished")
        except Exception as exc:  # noqa: BLE001 - report cleanly in the terminal
            say(f"\n  {RED}Installation needs attention: {exc}{RESET}")
            system_log(f"Terminal install failed: {exc}")
            return 1

        spin("settling the quiet helper spirit")
        say(f"\n  {GREEN}{BOLD}Jinn OS is ready.{RESET}")
        if self.dry_run:
            say("  This was a test. Nothing real was changed.", DIM)
        else:
            say("  Log out and back in to start the desktop.", DIM)
        system_log("Terminal install finished successfully")
        return 0

    @staticmethod
    def _progress(fraction: float, text: str) -> None:
        say(f"\r  {bar(fraction)} {int(fraction * 100):3d}%  {text}", CYAN)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jinn-installer-cli", description="Jinn OS terminal installer")
    parser.add_argument("--cli", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--gui", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true", help="Simulate package actions")
    parser.add_argument("--yes", action="store_true", help="Accept all default choices")
    args = parser.parse_args(list(argv) if argv is not None else sys.argv[1:])
    log(f"Launching Jinn OS terminal installer (dry_run={args.dry_run})")
    try:
        return TerminalInstaller(dry_run=args.dry_run, auto_yes=args.yes).run()
    except KeyboardInterrupt:
        say("\n  Cancelled. Nothing else was changed.", DIM)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
