# Disk safety

Disk operations are available only under **Advanced** in the installer. They are never part of a normal Jinn OS installation.

Jinn OS supports three disk modes:

1. **Erase** — wipe a whole disk and create a fresh EFI partition and root partition.
2. **Dual-boot** — use existing partitions without formatting them.
3. **Manual** — choose partitions and optional formatting yourself.

---

## Hard safety rules

The installer refuses to continue if:

- no disk was explicitly selected,
- the red “I understand” line was not ticked,
- the target is the running system or the booted live USB,
- the target partition is currently mounted,
- a Ventoy/live USB or Windows partition is offered as EFI or root,
- the disk is internal and contains Windows partitions,
- a partition or filesystem step did not produce the expected result,
- a mount did not end up pointing at the expected device.

The live USB and internal Windows disks are hidden from the normal choices. A
Ventoy disk that is not the booted media is marked and is never auto-selected.
There is no typing test. The dangerous choice is written in red and must be
ticked before anything runs.

---

## Preview

Every disk workflow can show the exact steps first:

```text
EXECUTE: Create mount point: mkdir -p /mnt/jinn-os
EXECUTE: Create a fresh GPT label: parted -s /dev/sdb mklabel gpt
EXECUTE: Create EFI system partition: parted -s /dev/sdb mkpart EFI fat32 1MiB 513MiB
EXECUTE: Format EFI partition: mkfs.vfat -F32 -n JinnEFI /dev/sdb1
EXECUTE: Format root partition: mkfs.ext4 -F -L JinnOS /dev/sdb2
EXECUTE: Create EFI mount point: mkdir -p /mnt/jinn-os/boot/efi
EXECUTE: Mount root partition: mount /dev/sdb2 /mnt/jinn-os
EXECUTE: Mount EFI partition: mount /dev/sdb1 /mnt/jinn-os/boot/efi
```

The preview button is optional. Nothing is written until the user ticks the red warning line.

---

## Why Ventoy can survive

An older version accepted any FAT partition as the EFI target. On a Ventoy
drive that could leave `/dev/sdb1` as an exFAT Ventoy partition while a Jinn
root was created on `/dev/sdb2`. That was a bug, not a preserved partition.
Erase mode now writes a fresh GPT and formats a new `JinnEFI` partition. Dual
and manual modes refuse Ventoy/live partitions instead of reusing them.

The same older version also mounted the root partition before creating
`/mnt/jinn-os`, which caused:

```text
mount: /mnt/jinn-os: mount point does not exist
```

Every plan now creates the root mount point, the EFI mount point, and the home
mount point first. Partition devices and filesystem types are checked before a
mount. If any step fails, mounts made by the plan are undone in reverse order.
Partitions and data are never rolled back automatically.

---

## Backups

Before dual-boot or manual operations, Jinn offers to create a backup manifest of partition UUIDs and mount points in:

```text
~/.local/state/jinn-os/backups/disk-<timestamp>/
```

This is not a full data backup. The installer repeatedly tells users to make their own full backup before destructive operations.

---

## Live media

Disk installation is intended for a live Debian session. Running it from the installed desktop is allowed only for non-destructive inspection unless the user explicitly overrides the running-root safety check.
