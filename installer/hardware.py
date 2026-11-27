"""Automatic hardware detection for package selection.

Detection is best-effort: missing tools or unreadable sysfs nodes are simply
ignored. Only read-only commands are used, always with argv lists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .system import run


@dataclass
class HardwareReport:
    """Detected facts and package-selection tags."""

    facts: list[tuple[str, str]] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)

    def add(self, key: str, value: str) -> None:
        self.facts.append((key, value or "unknown"))


def _first_line(text: str, prefix: str) -> str:
    for line in text.splitlines():
        if line.strip().startswith(prefix):
            return line.split(":", 1)[1].strip() if ":" in line else line.strip()
    return ""


def _read(path: str, default: str = "") -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return default


def detect() -> HardwareReport:
    """Detect CPU, graphics, networking, input devices, and firmware needs."""
    report = HardwareReport()
    report.tags.add("always")

    cpu = run(["lscpu"], check=False, timeout=10).stdout
    report.add("CPU", _first_line(cpu, "Model name") or _first_line(cpu, "CPU(s)"))

    meminfo = _read("/proc/meminfo")
    memory = ""
    for line in meminfo.splitlines():
        if line.startswith("MemTotal:"):
            memory = line.split(":", 1)[1].strip()
            break
    report.add("Memory", memory)

    root_source = run(
        ["findmnt", "-no", "SOURCE", "/"], check=False, timeout=10
    ).stdout.strip()
    report.add("Running root device", root_source or "unknown")

    cmdline = _read("/proc/cmdline")
    live = any(
        token.startswith(("boot=live", "live-media", "findiso=", "toram"))
        for token in cmdline.split()
    ) or Path("/run/live/medium").exists()
    report.add("Live media", "yes" if live else "no")

    pci = run(["lspci", "-nn"], check=False, timeout=15).stdout
    usb = run(["lsusb"], check=False, timeout=15).stdout
    combined = f"{pci}\n{usb}".lower()

    display_lines = [line.strip() for line in pci.splitlines() if "vga" in line.lower()]
    report.add("Display", "; ".join(display_lines[:3]) or "not detected")

    gpu_tags: set[str] = set()
    if "vga" in combined:
        gpu_tags.add("gpu")
    if any(token in combined for token in ("intel", "8086")):
        gpu_tags.add("intel_gpu")
    if any(token in combined for token in ("amd", "radeon", "1002")):
        gpu_tags.add("amd_gpu")
    if any(token in combined for token in ("nvidia", "10de")):
        gpu_tags.add("nvidia_gpu")
    report.tags.update(gpu_tags)

    wifi = any(token in combined for token in ("wireless", "iwlwifi", "ath", "wifi"))
    wifi = wifi or bool(list(Path("/sys/class/net").glob("*/wireless")))
    if wifi:
        report.tags.add("wifi")
    report.add("Wi-Fi", "detected" if wifi else "not detected")

    bluetooth = "bluetooth" in combined or Path("/sys/class/bluetooth").exists()
    if bluetooth:
        report.tags.add("bluetooth")
    report.add("Bluetooth", "detected" if bluetooth else "not detected")

    touch = "touchscreen" in combined or "touch controller" in combined
    if touch:
        report.tags.add("touchscreen")
    report.add("Touchscreen", "detected" if touch else "not detected")

    try:
        backlight = any(Path("/sys/class/backlight").iterdir())
    except OSError:
        backlight = False
    if backlight:
        report.tags.add("backlight")
    report.add("Backlight", "detected" if backlight else "not detected")

    return report
