"""Conservative disk inspection and disk-action planning.

Safety policy for this module:

* Normal mode never calls anything in this module that changes a disk.
* Every destructive command is an argv list executed with ``shell=False``.
* Devices are accepted only after explicit checks against mounted root, boot,
  EFI, live USB, and Windows partitions.
* Real execution checks a confirmation token supplied after the UI ack. Dry-run
  only prints and logs the plan.
* No disk operation is attempted unless the caller selected a non-default disk
  mode and supplied a validated device.
* Mount points are created before every mount. Partition and filesystem steps
  are verified before mounting. If a later step fails, mounts made by this plan
  are undone; partitions and data are never rolled back automatically.

Findings from the failed 8 GB install
-------------------------------------

The old erase plan mounted ``/dev/sdb2`` to ``/mnt/jinn-os`` without ever
creating that directory, so ``mount`` failed at the last step. The old
dual-boot and manual plans also accepted any FAT partition as EFI. That is how
a Ventoy exFAT partition can survive as ``/dev/sdb1``: an existing EFI choice
was reused instead of being created and formatted. That was a bug, not an
intentional feature. Erase mode now always writes a fresh GPT and formats a
new EFI partition; other modes refuse Ventoy/live and Windows partitions.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .system import CommandError, log, run

ERASE_CONFIRM_PHRASE = "I UNDERSTAND JINN OS WILL ERASE DATA"
MODIFY_CONFIRM_PHRASE = "I UNDERSTAND JINN OS WILL MODIFY DISKS"
MOUNT_BASE = "/mnt/jinn-os"
WINDOWS_FS = frozenset({"ntfs", "ntfs3", "bitlocker"})
LIVE_LABEL_RE = re.compile(
    r"ventoy|debian[ _-]?live|d-live|live[ _-]?usb|jinn[ _-]?live", re.I
)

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
    label: str = ""
    parent: str = ""

    @property
    def display(self) -> str:
        """Short text for a button or dropdown."""
        parts = [self.path, self.size or "?"]
        if self.model:
            parts.append(self.model.strip())
        if self.label:
            parts.append(f"label:{self.label}")
        if self.fstype:
            parts.append(self.fstype)
        if self.mountpoint:
            parts.append(f"mounted:{self.mountpoint}")
        return " — ".join(parts)


@dataclass(frozen=True)
class PlanStep:
    """One logged argv command in a disk plan.

    ``expect_device`` waits for a partition device to appear, ``expect_fstype``
    checks what a filesystem command actually produced, and ``mount`` records
    the device and target so a later failure can unmount it. ``optional``
    commands are logged but do not stop the plan when they fail.
    """

    description: str
    argv: tuple[str, ...]
    expect_device: str = ""
    expect_fstype: tuple[str, str] = ()
    mount: tuple[str, str] = ()
    optional: bool = False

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
            "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL,LABEL,PKNAME",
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
                label=str(raw.get("label") or ""),
                parent=f"/dev/{parent}" if parent else "",
            )
        )
    return devices


def _device_info(path: str) -> dict[str, str]:
    """Read one device with JSON so empty mount points do not shift columns."""
    empty = {"type": "", "fstype": "", "mountpoint": "", "label": ""}
    info = run(
        ["lsblk", "-J", "-o", "TYPE,FSTYPE,MOUNTPOINT,LABEL", path],
        check=False,
        timeout=10,
    )
    try:
        payload = json.loads(info.stdout or "{}")
    except json.JSONDecodeError:
        return empty
    entries = payload.get("blockdevices", [])
    if not entries:
        return empty
    raw = entries[0]
    return {
        "type": str(raw.get("type") or ""),
        "fstype": str(raw.get("fstype") or ""),
        "mountpoint": str(raw.get("mountpoint") or ""),
        "label": str(raw.get("label") or ""),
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
    """Return devices mounted at the running system or live media, plus disks."""
    protected: set[str] = set()
    for target in ("/", "/boot", "/boot/efi", "/run/live/medium", "/cdrom", "/live"):
        source = _findmnt_source(target)
        if not source:
            continue
        protected.add(source)
        try:
            protected.add(_parent_of(source))
        except DiskError:
            pass
    return protected


def _is_removable(disk: str) -> bool:
    name = canonical(disk).removeprefix("/dev/")
    try:
        return Path(f"/sys/block/{name}/removable").read_text().strip() == "1"
    except OSError:
        return False


def _disk_partitions(disk: str) -> list[Device]:
    return [
        device
        for device in list_devices()
        if device.type == "part" and (device.parent == disk or _parent_of(device.path) == disk)
    ]


def _live_or_ventoy_disk(disk: str) -> list[str]:
    """Return labels/paths that mark this disk as bootable live media."""
    found: list[str] = []
    for device in _disk_partitions(disk):
        if LIVE_LABEL_RE.search(device.label):
            found.append(f"{device.path} label:{device.label}")
        if device.mountpoint and device.mountpoint in {
            "/run/live/medium", "/cdrom", "/live", "/boot/efi"
        } and is_live_media():
            found.append(f"{device.path} mounted:{device.mountpoint}")
    return found


def _windows_partitions(disk: str) -> list[str]:
    return [
        f"{device.path} ({device.fstype or 'unknown'})"
        for device in _disk_partitions(disk)
        if device.fstype.lower() in WINDOWS_FS
    ]


def device_risk(device: Device) -> str:
    """Explain why a device must not be offered as a target, or '' if allowed."""
    protected = protected_devices()
    if device.path in protected or device.parent in protected:
        return "running system or live media"
    if device.mountpoint:
        return f"mounted at {device.mountpoint}"
    if device.type == "part" and LIVE_LABEL_RE.search(device.label):
        return "live USB or Ventoy partition"
    if device.fstype.lower() in WINDOWS_FS:
        return "Windows filesystem"
    if device.type == "disk" and not _is_removable(device.path):
        windows = _windows_partitions(device.path)
        if windows:
            return "internal Windows disk: " + ", ".join(windows)
    return ""


def device_warning(device: Device) -> str:
    """Non-blocking note for media that needs an explicit, careful choice."""
    if device.type == "disk" and _live_or_ventoy_disk(device.path):
        return "contains installer media labels"
    return ""


def selectable_devices(*, auto_only: bool = False) -> tuple[list[Device], list[str]]:
    """Return devices safe to show, plus skipped reasons.

    ``auto_only=True`` also hides installer-media disks so a --yes run can
    never pick the live USB by accident.
    """
    allowed: list[Device] = []
    skipped: list[str] = []
    for device in list_devices():
        reason = device_risk(device)
        if not reason and auto_only and device_warning(device):
            reason = device_warning(device)
        if reason:
            skipped.append(f"{device.path} ({reason})")
        else:
            allowed.append(device)
    return allowed, skipped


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
                f"Refusing to erase {disk}: it is the booted live USB or running "
                "root, boot, or EFI device."
            )
        raise DiskError(
            f"Refusing to erase {disk}: it is the running root, boot, or EFI device."
        )

    mounted = _has_mounted_partitions(disk)
    if mounted:
        raise DiskError(
            "Refusing to erase a disk with mounted partitions: " + ", ".join(mounted)
        )

    windows = _windows_partitions(disk)
    if windows and not _is_removable(disk):
        raise DiskError(
            "Refusing to erase an internal Windows disk: " + ", ".join(windows)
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
    protected = protected_devices()
    if part in protected or _parent_of(part) in protected:
        raise DiskError(
            f"Refusing to touch {part}: it is on the running system or live media."
        )
    if info["mountpoint"]:
        raise DiskError(f"Refusing to use mounted partition {part} ({info['mountpoint']})")
    if LIVE_LABEL_RE.search(info["label"]):
        raise DiskError(
            f"Refusing to reuse {part}: it is live USB or Ventoy media "
            f"(label:{info['label']}). Jinn will not reuse it as EFI or root."
        )
    if info["fstype"].lower() in WINDOWS_FS:
        raise DiskError(f"Refusing to use Windows partition {part} ({info['fstype']}).")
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


def _has_mounted_partitions(disk: str) -> list[str]:
    mounted: list[str] = []
    for device in list_devices():
        if device.type != "part":
            continue
        if device.parent == disk or _parent_of(device.path) == disk:
            if device.mountpoint:
                mounted.append(f"{device.path} on {device.mountpoint}")
    return mounted


def build_erase_plan(disk: str, *, mount_base: str = MOUNT_BASE) -> list[PlanStep]:
    """Build a fresh GPT plan for a validated whole disk.

    This always creates new partitions. It never reuses an old EFI or Ventoy
    partition. It only builds data; it never runs a command.
    """
    disk = validate_erase_target(disk) if Path(disk).exists() else canonical(disk)
    efi = Path("/sys/firmware/efi").exists()
    steps: list[PlanStep] = [
        PlanStep("Create mount point", ("mkdir", "-p", mount_base)),
        PlanStep("Create a fresh GPT label", ("parted", "-s", disk, "mklabel", "gpt")),
    ]
    if efi:
        efi_dev = partition_path(disk, 1)
        root_dev = partition_path(disk, 2)
        steps.extend(
            [
                PlanStep(
                    "Create EFI system partition",
                    ("parted", "-s", disk, "mkpart", "EFI", "fat32", "1MiB", "513MiB"),
                    expect_device=efi_dev,
                ),
                PlanStep(
                    "Mark EFI partition",
                    ("parted", "-s", disk, "set", "1", "esp", "on"),
                ),
                PlanStep(
                    "Create Jinn OS root partition",
                    ("parted", "-s", disk, "mkpart", "JinnOS", "ext4", "513MiB", "100%"),
                    expect_device=root_dev,
                ),
                PlanStep("Refresh partition devices", ("udevadm", "settle"), optional=True),
                PlanStep(
                    "Format EFI partition",
                    ("mkfs.vfat", "-F32", "-n", "JinnEFI", efi_dev),
                    expect_fstype=(efi_dev, "vfat"),
                ),
                PlanStep(
                    "Format root partition",
                    ("mkfs.ext4", "-F", "-L", "JinnOS", root_dev),
                    expect_fstype=(root_dev, "ext4"),
                ),
                PlanStep("Create EFI mount point", ("mkdir", "-p", f"{mount_base}/boot/efi")),
                PlanStep(
                    "Mount root partition",
                    ("mount", root_dev, mount_base),
                    mount=(root_dev, mount_base),
                ),
                PlanStep(
                    "Mount EFI partition",
                    ("mount", efi_dev, f"{mount_base}/boot/efi"),
                    mount=(efi_dev, f"{mount_base}/boot/efi"),
                ),
            ]
        )
    else:
        root_dev = partition_path(disk, 2)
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
                    expect_device=root_dev,
                ),
                PlanStep("Refresh partition devices", ("udevadm", "settle"), optional=True),
                PlanStep(
                    "Format root partition",
                    ("mkfs.ext4", "-F", "-L", "JinnOS", root_dev),
                    expect_fstype=(root_dev, "ext4"),
                ),
                PlanStep(
                    "Mount root partition",
                    ("mount", root_dev, mount_base),
                    mount=(root_dev, mount_base),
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
        PlanStep(
            "Mount existing root partition",
            ("mount", root, mount_base),
            mount=(root, mount_base),
        ),
    ]
    if efi_part.strip():
        efi = validate_partition_target(efi_part, purpose="efi")
        steps.extend(
            [
                PlanStep(
                    "Create EFI mount point", ("mkdir", "-p", f"{mount_base}/boot/efi")
                ),
                PlanStep(
                    "Mount existing EFI partition",
                    ("mount", efi, f"{mount_base}/boot/efi"),
                    mount=(efi, f"{mount_base}/boot/efi"),
                ),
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
            PlanStep(
                "Format root partition",
                ("mkfs.ext4", "-F", root),
                expect_fstype=(root, "ext4"),
            )
        )
    steps.append(
        PlanStep("Mount root partition", ("mount", root, mount_base), mount=(root, mount_base))
    )
    if efi:
        steps.extend(
            [
                PlanStep("Create EFI mount point", ("mkdir", "-p", f"{mount_base}/boot/efi")),
                PlanStep(
                    "Mount EFI partition",
                    ("mount", efi, f"{mount_base}/boot/efi"),
                    mount=(efi, f"{mount_base}/boot/efi"),
                ),
            ]
        )
    if home:
        if format_home:
            steps.append(
                PlanStep(
                    "Format home partition",
                    ("mkfs.ext4", "-F", home),
                    expect_fstype=(home, "ext4"),
                )
            )
        steps.extend(
            [
                PlanStep("Create home mount point", ("mkdir", "-p", f"{mount_base}/home")),
                PlanStep(
                    "Mount home partition",
                    ("mount", home, f"{mount_base}/home"),
                    mount=(home, f"{mount_base}/home"),
                ),
            ]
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


def _device_exists(path: str) -> bool:
    """Check a partition device exists, allowing the kernel a moment to add it."""
    for _attempt in range(15):
        result = run(["lsblk", "-no", "TYPE", path], check=False, timeout=10)
        if result.stdout.strip():
            return True
        time.sleep(0.2)
    return False


def _filesystem_type(path: str) -> str:
    result = run(["blkid", "-o", "value", "-s", "TYPE", path], check=False, timeout=10)
    return result.stdout.strip().splitlines()[0].strip() if result.stdout.strip() else ""


def _cleanup_mounts(completed: Sequence[PlanStep], log_fn: LogFn | None) -> None:
    """Undo mounts made by a failed plan. Never deletes partitions or data."""
    for step in reversed(list(completed)):
        if not step.mount:
            continue
        _device, target = step.mount
        try:
            run(["umount", target], check=False, timeout=30)
            _emit(f"CLEANUP: unmounted {target}", log_fn)
        except CommandError as exc:
            _emit(f"CLEANUP: could not unmount {target}: {exc}", log_fn)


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
    completed: list[PlanStep] = []
    for step in planned:
        line = "EXECUTE: " + step.render()
        rendered.append(line)
        _emit(line, log_fn)
        try:
            result = run(list(step.argv), check=True, timeout=600)
        except CommandError as exc:
            if step.optional:
                _emit(f"Skipped optional step: {exc}", log_fn)
                continue
            _cleanup_mounts(completed, log_fn)
            _emit(
                "Disk plan stopped. Partitions and data were left as they were; "
                "mounts made by this plan were undone.",
                log_fn,
            )
            raise DiskError(f"Disk operation failed: {exc}") from exc

        if step.expect_device and not _device_exists(step.expect_device):
            _cleanup_mounts(completed, log_fn)
            raise DiskError(
                f"Disk operation failed: expected partition "
                f"{step.expect_device} did not appear after {step.description}."
            )
        if step.expect_fstype:
            device, expected = step.expect_fstype
            actual = _filesystem_type(device)
            if actual != expected:
                _cleanup_mounts(completed, log_fn)
                raise DiskError(
                    f"Disk operation failed: {device} has filesystem "
                    f"{actual or 'none'}, expected {expected}. Refusing to mount."
                )
        if step.mount:
            device, target = step.mount
            if _findmnt_source(target) != device:
                _cleanup_mounts(completed + [step], log_fn)
                raise DiskError(
                    f"Disk operation failed: {target} is not mounted from {device}. "
                    "Refusing to continue."
                )
        completed.append(step)
        if result.stdout and result.stdout.strip():
            _emit(result.stdout.strip(), log_fn)
    return rendered
