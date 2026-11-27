"""Conservative disk inspection and disk-action planning.

Safety policy for this module:

* Normal mode never calls anything in this module that changes a disk.
* Every destructive command is represented as an argv list and executed with
  shell=False.
* Devices are only accepted after explicit checks against mounted root, boot,
  and EFI devices. Mounted root/EFI/boot partitions are always refused.
* Real execution checks a confirmation token supplied after the UI ack. Dry-run only
  prints and logs the plan.
* No disk operation is attempted unless the caller selected a non-default
  disk mode and supplied a validated device.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .system import CommandError, log, run

ERASE_CONFIRM_PHRASE = "I UNDERSTAND JINN OS WILL ERASE DATA"
MODIFY_CONFIRM_PHRASE = "I UNDERSTAND JINN OS WILL MODIFY DISKS"
MOUNT_BASE = "/mnt/jinn-os"

LogFn = Callable[[str], None]
_DEVICE_RE = re.compile(r"^/dev/[A-Za-z0-9._-]+$")


class DiskError(RuntimeError):
    """Raised for unsafe or invalid disk requests."""


@dataclass(frozen=True)
class Device:
    """A block device entry from lsblk."""

    name: str
    path: str
    size: str
    type: str
    fstype: str
    mountpoint: str
    model: str
    parent: str = ""

    @property
    def label(self) -> str:
        parts = [self.path, self.size or "?"]
        if self.model:
            parts.append(self.model.strip())
        if self.fstype:
            parts.append(self.fstype)
        if self.mountpoint:
            parts.append(f"mounted:{self.mountpoint}")
        return " — ".join(parts)


@dataclass(frozen=True)
class PlanStep:
    """One logged argv command in a disk plan."""

    description: str
    argv: tuple[str, ...]

    def render(self) -> str:
        return f"{self.description}: {' '.join(self.argv)}"


def _emit(message: str, log_fn: LogFn | None) -> None:
    log(message)
    if log_fn:
        log_fn(message)


def canonical(path: str) -> str:
    """Normalize a device path to a /dev/... name without following data."""
    value = str(path).strip()
    if not value:
        return ""
    if not value.startswith("/dev/"):
        value = f"/dev/{value.lstrip('/')}"
    if not _DEVICE_RE.fullmatch(value):
        raise DiskError(f"Unsafe device path: {path!r}")
    return value


def list_devices() -> list[Device]:
    """Return disks and partitions from lsblk JSON (read-only)."""
    result = run(
        [
            "lsblk",
            "-J",
            "-b",
            "-o",
            "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL,PKNAME",
        ],
        check=False,
        timeout=20,
    )
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise DiskError(f"Could not parse lsblk output: {exc}") from exc

    devices: list[Device] = []
    for raw in payload.get("blockdevices", []):
        if raw.get("type") not in ("disk", "part"):
            continue
        name = str(raw.get("name", ""))
        parent = str(raw.get("pkname") or "")
        devices.append(
            Device(
                name=name,
                path=f"/dev/{name}",
                size=str(raw.get("size") or ""),
                type=str(raw.get("type") or ""),
                fstype=str(raw.get("fstype") or ""),
                mountpoint=str(raw.get("mountpoint") or ""),
                model=str(raw.get("model") or ""),
                parent=f"/dev/{parent}" if parent else "",
            )
        )
    return devices


def _device_info(path: str) -> dict[str, str]:
    info = run(
        ["lsblk", "-no", "TYPE,FSTYPE,MOUNTPOINT", path],
        check=False,
        timeout=10,
    )
    lines = [line.strip() for line in info.stdout.splitlines() if line.strip()]
    if not lines:
        return {"type": "", "fstype": "", "mountpoint": ""}
    fields = lines[0].split(maxsplit=2)
    return {
        "type": fields[0] if fields else "",
        "fstype": fields[1] if len(fields) > 1 else "",
        "mountpoint": fields[2] if len(fields) > 2 else "",
    }


def _parent_of(path: str) -> str:
    result = run(["lsblk", "-no", "PKNAME", path], check=False, timeout=10)
    parent = result.stdout.strip()
    return f"/dev/{parent}" if parent else canonical(path)


def _findmnt_source(target: str) -> str:
    result = run(["findmnt", "-no", "SOURCE", target], check=False, timeout=10)
    source = result.stdout.strip().splitlines()
    if not source:
        return ""
    try:
        return canonical(source[0])
    except DiskError:
        return ""


def is_live_media() -> bool:
    """Detect a Debian live ISO environment using read-only checks."""
    cmdline = ""
    try:
        cmdline = Path("/proc/cmdline").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    if any(
        token.startswith(("boot=live", "live-media", "findiso=", "toram"))
        for token in cmdline.split()
    ):
        return True
    return Path("/run/live/medium").exists() or Path("/cdrom/.disk").exists()


def protected_devices() -> set[str]:
    """Return devices mounted at /, /boot, or /boot/efi, plus their disks."""
    protected: set[str] = set()
    for target in ("/", "/boot", "/boot/efi"):
        source = _findmnt_source(target)
        if not source:
            continue
        protected.add(source)
        try:
            protected.add(_parent_of(source))
        except DiskError:
            pass
    return protected


def _has_mounted_partitions(disk: str) -> list[str]:
    mounted: list[str] = []
    for device in list_devices():
        if device.type != "part":
            continue
        if device.parent == disk or _parent_of(device.path) == disk:
            if device.mountpoint:
                mounted.append(f"{device.path} on {device.mountpoint}")
    return mounted


def validate_erase_target(path: str) -> str:
    """Validate a whole disk for an erase action. Never mutates anything."""
    disk = canonical(path)
    if not Path(disk).exists():
        raise DiskError(f"Device does not exist: {disk}")
    info = _device_info(disk)
    if info["type"] != "disk":
        raise DiskError(f"{disk} is not a whole disk (type={info['type']!r})")

    protected = protected_devices()
    if disk in protected:
        if is_live_media():
            raise DiskError(
                f"Refusing to erase {disk}: it is mounted as the running root, "
                "boot, or EFI device even though live media was detected."
            )
        raise DiskError(
            f"Refusing to erase {disk}: it is the running root, boot, or EFI device."
        )

    mounted = _has_mounted_partitions(disk)
    if mounted:
        raise DiskError(
            "Refusing to erase a disk with mounted partitions: " + ", ".join(mounted)
        )
    return disk


def validate_partition_target(path: str, *, purpose: str) -> str:
    """Validate a partition for dual-boot/manual mounting. Never mutates."""
    part = canonical(path)
    if not Path(part).exists():
        raise DiskError(f"Device does not exist: {part}")
    info = _device_info(part)
    if info["type"] != "part":
        raise DiskError(f"{part} is not a partition (type={info['type']!r})")
    if part in protected_devices():
        raise DiskError(
            f"Refusing to touch {part}: it is mounted as root, boot, or EFI."
        )
    if info["mountpoint"]:
        raise DiskError(f"Refusing to use mounted partition {part} ({info['mountpoint']})")
    if purpose == "efi" and info["fstype"].lower() not in ("vfat", "fat32", "fat"):
        raise DiskError(
            f"EFI target {part} must be a FAT filesystem; detected {info['fstype'] or 'none'}."
        )
    return part


def partition_path(disk: str, number: int) -> str:
    """Build a partition device name without shell/path tricks."""
    disk = canonical(disk)
    name = disk.removeprefix("/dev/")
    if re.fullmatch(r"(nvme|mmcblk)[0-9]+n[0-9]+", name) or name.startswith("mmcblk"):
        return f"/dev/{name}p{number}"
    if name.startswith("loop"):
        return f"/dev/{name}p{number}"
    return f"/dev/{name}{number}"


def build_erase_plan(disk: str, *, mount_base: str = MOUNT_BASE) -> list[PlanStep]:
    """Build a conservative GPT erase plan for a validated whole disk.

    This function only builds data. It never runs a command.
    """
    disk = validate_erase_target(disk) if Path(disk).exists() else canonical(disk)
    efi = Path("/sys/firmware/efi").exists()
    steps: list[PlanStep] = [
        PlanStep("Create a fresh GPT label", ("parted", "-s", disk, "mklabel", "gpt")),
    ]
    if efi:
        steps.extend(
            [
                PlanStep(
                    "Create EFI system partition",
                    ("parted", "-s", disk, "mkpart", "EFI", "fat32", "1MiB", "513MiB"),
                ),
                PlanStep(
                    "Mark EFI partition",
                    ("parted", "-s", disk, "set", "1", "esp", "on"),
                ),
                PlanStep(
                    "Create Jinn OS root partition",
                    ("parted", "-s", disk, "mkpart", "JinnOS", "ext4", "513MiB", "100%"),
                ),
                PlanStep(
                    "Format EFI partition",
                    ("mkfs.vfat", "-F32", partition_path(disk, 1)),
                ),
                PlanStep(
                    "Format root partition",
                    ("mkfs.ext4", "-F", "-L", "JinnOS", partition_path(disk, 2)),
                ),
                PlanStep(
                    "Mount root partition",
                    ("mount", partition_path(disk, 2), mount_base),
                ),
                PlanStep(
                    "Mount EFI partition",
                    (
                        "mount",
                        partition_path(disk, 1),
                        f"{mount_base}/boot/efi",
                    ),
                ),
            ]
        )
    else:
        steps.extend(
            [
                PlanStep(
                    "Create BIOS boot partition",
                    ("parted", "-s", disk, "mkpart", "BIOS", "1MiB", "2MiB"),
                ),
                PlanStep(
                    "Mark BIOS boot partition",
                    ("parted", "-s", disk, "set", "1", "bios_grub", "on"),
                ),
                PlanStep(
                    "Create Jinn OS root partition",
                    ("parted", "-s", disk, "mkpart", "JinnOS", "ext4", "2MiB", "100%"),
                ),
                PlanStep(
                    "Format root partition",
                    ("mkfs.ext4", "-F", "-L", "JinnOS", partition_path(disk, 2)),
                ),
                PlanStep(
                    "Mount root partition",
                    ("mount", partition_path(disk, 2), mount_base),
                ),
            ]
        )
    return steps


def build_dual_boot_plan(
    root_part: str,
    efi_part: str = "",
    *,
    mount_base: str = MOUNT_BASE,
) -> list[PlanStep]:
    """Build a non-formatting plan that only mounts selected partitions."""
    root = validate_partition_target(root_part, purpose="root")
    steps: list[PlanStep] = [
        PlanStep("Create mount point", ("mkdir", "-p", mount_base)),
        PlanStep("Mount existing root partition", ("mount", root, mount_base)),
    ]
    if efi_part.strip():
        efi = validate_partition_target(efi_part, purpose="efi")
        steps.extend(
            [
                PlanStep(
                    "Create EFI mount point",
                    ("mkdir", "-p", f"{mount_base}/boot/efi"),
                ),
                PlanStep("Mount existing EFI partition", ("mount", efi, f"{mount_base}/boot/efi")),
            ]
        )
    return steps


def build_manual_plan(
    root_part: str,
    efi_part: str = "",
    home_part: str = "",
    *,
    format_root: bool = False,
    format_home: bool = False,
    mount_base: str = MOUNT_BASE,
) -> list[PlanStep]:
    """Build an explicit, user-selected manual partitioning plan."""
    root = validate_partition_target(root_part, purpose="root")
    efi = validate_partition_target(efi_part, purpose="efi") if efi_part.strip() else ""
    home = (
        validate_partition_target(home_part, purpose="home")
        if home_part.strip()
        else ""
    )
    steps: list[PlanStep] = [
        PlanStep("Create mount point", ("mkdir", "-p", mount_base)),
    ]
    if format_root:
        steps.append(
            PlanStep("Format root partition", ("mkfs.ext4", "-F", root))
        )
    steps.append(PlanStep("Mount root partition", ("mount", root, mount_base)))
    if efi:
        steps.extend(
            [
                PlanStep(
                    "Create EFI mount point",
                    ("mkdir", "-p", f"{mount_base}/boot/efi"),
                ),
                PlanStep("Mount EFI partition", ("mount", efi, f"{mount_base}/boot/efi")),
            ]
        )
    if home:
        if format_home:
            steps.append(
                PlanStep("Format home partition", ("mkfs.ext4", "-F", home))
            )
        steps.append(
            PlanStep("Mount home partition", ("mount", home, f"{mount_base}/home"))
        )
    return steps


def preview_plan(
    steps: Iterable[PlanStep],
    *,
    log_fn: LogFn | None = None,
) -> list[str]:
    """Log and return a dry-run preview. Never executes anything."""
    rendered: list[str] = []
    for step in steps:
        line = "DRY RUN (not executed): " + step.render()
        rendered.append(line)
        _emit(line, log_fn)
    if not rendered:
        _emit("DRY RUN: no disk actions planned.", log_fn)
    return rendered


def execute_plan(
    steps: Iterable[PlanStep],
    *,
    dry_run: bool,
    confirmation_phrase: str,
    expected_phrase: str,
    log_fn: LogFn | None = None,
) -> list[str]:
    """Execute a disk plan only when every safety gate is satisfied.

    The phrase check lives here, at the lowest execution layer, so a caller
    cannot accidentally bypass it by forgetting a UI validation step.
    """
    planned = list(steps)
    if dry_run:
        return preview_plan(planned, log_fn=log_fn)
    if confirmation_phrase != expected_phrase:
        raise DiskError(
            f"Exact confirmation phrase required: {expected_phrase!r}. "
            "No disk command was executed."
        )
    if not planned:
        _emit("No disk actions to execute.", log_fn)
        return []

    rendered: list[str] = []
    for step in planned:
        line = "EXECUTE: " + step.render()
        rendered.append(line)
        _emit(line, log_fn)
        try:
            result = run(list(step.argv), check=True, timeout=600)
        except CommandError as exc:
            raise DiskError(f"Disk operation failed: {exc}") from exc
        if result.stdout and result.stdout.strip():
            _emit(result.stdout.strip(), log_fn)
    return rendered
