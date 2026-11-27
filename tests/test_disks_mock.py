"""Safe mock tests for the disk workflow.

No real command is run and no device is changed. Every disk command is
intercepted by ``fake_run``. Run with::

    python3 tests/test_disks_mock.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import disks  # noqa: E402
from installer.system import CommandError  # noqa: E402

PASS: list[str] = []


class FakeResult:
    def __init__(self, stdout: str = "", stderr: str = "") -> None:
        self.stdout = stdout
        self.stderr = stderr


class FakeRun:
    """Intercepts every command the disk module tries to execute."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fstypes: dict[str, str] = {}
        self.devtypes: dict[str, str] = {}
        self.mounts: dict[str, str] = {}
        self.lsblk_json = "{\"blockdevices\": []}"
        self.device_info: dict[str, dict[str, str]] = {}
        self.blkid_override: dict[str, str] = {}
        self.parents: dict[str, str] = {}
        self.fail_commands: set[str] = set()
        self.fail_mount_target = ""

    def __call__(self, argv, *, check=True, timeout=60, env=None, capture=True):
        args = tuple(argv)
        self.calls.append(args)
        command = args[0]
        if command in self.fail_commands:
            raise CommandError(f"Command failed: {' '.join(args)}: mock failure")
        if command == "mkdir":
            return FakeResult()
        if command == "parted":
            return FakeResult()
        if command == "udevadm":
            return FakeResult()
        if command in ("mkfs.vfat", "mkfs.ext4"):
            self.fstypes[args[-1]] = "vfat" if command == "mkfs.vfat" else "ext4"
            return FakeResult()
        if command == "blkid":
            return FakeResult(self.blkid_override.get(args[-1], self.fstypes.get(args[-1], "")))
        if command == "lsblk":
            if "-J" in args and "-b" in args:
                return FakeResult(self.lsblk_json)
            if "-J" in args:
                info = self.device_info.get(args[-1], {})
                return FakeResult(json.dumps({"blockdevices": [info] if info else []}))
            if "PKNAME" in args:
                return FakeResult(self.parents.get(args[-1], ""))
            if "TYPE" in args:
                return FakeResult(self.devtypes.get(args[-1], ""))
            return FakeResult()
        if command == "findmnt":
            return FakeResult(self.mounts.get(args[-1], ""))
        if command == "mount":
            if self.fail_mount_target and args[-1] == self.fail_mount_target:
                raise CommandError(f"Command failed: {' '.join(args)}: mock mount failure")
            self.mounts[args[-1]] = args[1]
            return FakeResult()
        if command == "umount":
            self.mounts.pop(args[-1], None)
            return FakeResult()
        return FakeResult()


def install_fakes(fake: FakeRun) -> None:
    disks.run = fake  # type: ignore[assignment]
    disks.log = lambda _message: None  # type: ignore[assignment]
    disks.time = SimpleNamespace(sleep=lambda _seconds: None)  # type: ignore[assignment]
    disks.preview_plan  # keep module import stable


def has_before(calls: list[tuple[str, ...]], first: tuple[str, ...], second: tuple[str, ...]) -> bool:
    try:
        return calls.index(first) < calls.index(second)
    except ValueError:
        return False


def test_erase_plan_creates_mount_points_and_verifies() -> None:
    fake = FakeRun()
    install_fakes(fake)
    disk = "/dev/sdz"
    fake.devtypes = {f"{disk}1": "part", f"{disk}2": "part"}
    fake.fstypes = {f"{disk}1": "vfat", f"{disk}2": "ext4"}
    fake.mounts = {"/mnt/jinn-os": f"{disk}2", "/mnt/jinn-os/boot/efi": f"{disk}1"}

    steps = disks.build_erase_plan(disk)
    descriptions = [step.description for step in steps]
    assert "Create mount point" in descriptions, descriptions
    assert "Create EFI mount point" in descriptions, descriptions
    assert any(step.argv[:2] == ("mkdir", "-p") for step in steps)
    assert not any("Ventoy" in step.description for step in steps)
    PASS.append("erase plan includes mount-point creation")

    disks.execute_plan(
        steps,
        dry_run=False,
        confirmation_phrase=disks.ERASE_CONFIRM_PHRASE,
        expected_phrase=disks.ERASE_CONFIRM_PHRASE,
    )
    calls = fake.calls
    assert ("mkdir", "-p", "/mnt/jinn-os") in calls
    assert has_before(
        calls, ("mkdir", "-p", "/mnt/jinn-os"), ("mount", f"{disk}2", "/mnt/jinn-os")
    )
    assert has_before(
        calls,
        ("mkdir", "-p", "/mnt/jinn-os/boot/efi"),
        ("mount", f"{disk}1", "/mnt/jinn-os/boot/efi"),
    )
    assert any(step.expect_fstype for step in steps)
    assert any(step.mount for step in steps)
    PASS.append("erase plan mounts only after verified mkdir, partitions, filesystems")


def test_mount_failure_cleans_up() -> None:
    fake = FakeRun()
    install_fakes(fake)
    disk = "/dev/sdz"
    fake.devtypes = {f"{disk}1": "part", f"{disk}2": "part"}
    fake.fstypes = {f"{disk}1": "vfat", f"{disk}2": "ext4"}
    fake.fail_mount_target = "/mnt/jinn-os/boot/efi"
    steps = disks.build_erase_plan(disk)
    try:
        disks.execute_plan(
            steps,
            dry_run=False,
            confirmation_phrase=disks.ERASE_CONFIRM_PHRASE,
            expected_phrase=disks.ERASE_CONFIRM_PHRASE,
        )
    except disks.DiskError as exc:
        assert "Disk operation failed" in str(exc)
    else:
        raise AssertionError("expected DiskError on mount failure")
    assert ("umount", "/mnt/jinn-os") in fake.calls, fake.calls
    assert ("umount", "/mnt/jinn-os/boot/efi") not in fake.calls, fake.calls
    PASS.append("failed mount unmounts earlier successful mounts")


def test_mount_verification_failure_cleans_up() -> None:
    fake = FakeRun()
    install_fakes(fake)
    disk = "/dev/sdz"
    fake.devtypes = {f"{disk}1": "part", f"{disk}2": "part"}
    fake.fstypes = {f"{disk}1": "vfat", f"{disk}2": "ext4"}
    steps = disks.build_erase_plan(disk)

    original_findmnt = None

    def source_for(target: str) -> str:
        if target == "/mnt/jinn-os/boot/efi":
            return "/dev/sdx9"
        return fake.mounts.get(target, "")

    original_findmnt = disks._findmnt_source
    disks._findmnt_source = source_for  # type: ignore[assignment]
    try:
        try:
            disks.execute_plan(
                steps,
                dry_run=False,
                confirmation_phrase=disks.ERASE_CONFIRM_PHRASE,
                expected_phrase=disks.ERASE_CONFIRM_PHRASE,
            )
        except disks.DiskError as exc:
            assert "not mounted from" in str(exc)
        else:
            raise AssertionError("expected DiskError on wrong mount source")
        umounts = [call for call in fake.calls if call[0] == "umount"]
        assert umounts == [
            ("umount", "/mnt/jinn-os/boot/efi"),
            ("umount", "/mnt/jinn-os"),
        ], umounts
        PASS.append("wrong mount source cleans up mounts in reverse order")
    finally:
        disks._findmnt_source = original_findmnt  # type: ignore[assignment]


def test_wrong_filesystem_refuses_to_mount() -> None:
    fake = FakeRun()
    install_fakes(fake)
    disk = "/dev/sdz"
    fake.devtypes = {f"{disk}1": "part", f"{disk}2": "part"}
    steps = disks.build_erase_plan(disk)
    fake.blkid_override[f"{disk}2"] = "ntfs"
    try:
        disks.execute_plan(
            steps,
            dry_run=False,
            confirmation_phrase=disks.ERASE_CONFIRM_PHRASE,
            expected_phrase=disks.ERASE_CONFIRM_PHRASE,
        )
    except disks.DiskError as exc:
        assert "expected ext4" in str(exc) or "expected" in str(exc)
    else:
        raise AssertionError("expected DiskError on wrong filesystem")
    assert not any(call[0] == "mount" for call in fake.calls)
    PASS.append("filesystem verification stops before mounting")


def test_phrase_gate_blocks_all_commands() -> None:
    fake = FakeRun()
    install_fakes(fake)
    steps = disks.build_erase_plan("/dev/sdz")
    try:
        disks.execute_plan(
            steps,
            dry_run=False,
            confirmation_phrase="",
            expected_phrase=disks.ERASE_CONFIRM_PHRASE,
        )
    except disks.DiskError:
        pass
    else:
        raise AssertionError("expected DiskError without confirmation")
    assert fake.calls == []
    PASS.append("confirmation gate blocks every command")


def test_ventoy_efi_is_refused() -> None:
    fake = FakeRun()
    install_fakes(fake)
    fake.device_info = {
        "/dev/null": {
            "type": "part", "fstype": "vfat", "mountpoint": "", "label": "Ventoy"
        }
    }
    fake.parents = {"/dev/null": "sdz"}
    try:
        disks.validate_partition_target("/dev/null", purpose="efi")
    except disks.DiskError as exc:
        assert "Ventoy" in str(exc)
    else:
        raise AssertionError("expected Ventoy EFI to be refused")
    PASS.append("Ventoy partition refused as EFI target")


def test_internal_windows_disk_is_refused() -> None:
    fake = FakeRun()
    install_fakes(fake)
    fake.device_info = {
        "/dev/null": {"type": "disk", "fstype": "", "mountpoint": "", "label": ""}
    }
    fake.parents = {"/dev/sdz1": "null"}
    fake.lsblk_json = json.dumps(
        {"blockdevices": [
            {
                "name": "sdz", "size": "500G", "type": "disk", "fstype": None,
                "mountpoint": None, "model": "Internal SSD", "label": None,
                "pkname": None,
            },
            {
                "name": "sdz1", "size": "400G", "type": "part", "fstype": "ntfs",
                "mountpoint": None, "model": None, "label": "Windows",
                "pkname": "sdz",
            },
        ]}
    )
    try:
        disks.validate_erase_target("/dev/null")
    except disks.DiskError as exc:
        assert "Windows" in str(exc)
    else:
        raise AssertionError("expected internal Windows disk to be refused")
    PASS.append("internal Windows disk refused for erase")


def test_manual_plan_creates_home_mount_point() -> None:
    fake = FakeRun()
    install_fakes(fake)
    fake.device_info = {
        "/dev/null": {"type": "part", "fstype": "ext4", "mountpoint": "", "label": ""}
    }
    fake.parents = {"/dev/null": "sdz"}
    steps = disks.build_manual_plan("/dev/null", home_part="/dev/null")
    assert ("mkdir", "-p", "/mnt/jinn-os/home") in [step.argv for step in steps]
    assert any(step.mount and step.mount[1] == "/mnt/jinn-os/home" for step in steps)
    PASS.append("manual plan creates home mount point before mounting")


def main() -> int:
    tests = (
        test_erase_plan_creates_mount_points_and_verifies,
        test_mount_failure_cleans_up,
        test_mount_verification_failure_cleans_up,
        test_wrong_filesystem_refuses_to_mount,
        test_phrase_gate_blocks_all_commands,
        test_ventoy_efi_is_refused,
        test_internal_windows_disk_is_refused,
        test_manual_plan_creates_home_mount_point,
    )
    for test in tests:
        test()
        print(f"[jinn-disk-test] PASS {test.__name__}")
    print(f"[jinn-disk-test] OK ({len(PASS)} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
