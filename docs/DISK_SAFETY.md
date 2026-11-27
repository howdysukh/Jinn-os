# Disk safety

Disk operations are available only under **Advanced** in the installer. They are never part of a normal Jinn OS installation.

Jinn OS supports three disk modes:

1. **Erase** — wipe a selected disk and install Debian/Jinn onto it.
2. **Dual-boot** — resize an existing partition and install alongside another OS.
3. **Manual** — choose mount points and partitions explicitly.

---

## Hard safety rules

The installer refuses to continue if:

- no disk was explicitly selected,
- the exact typed confirmation phrase was not entered,
- the dry-run preview was rejected,
- the target is the currently running root device and the installer is not running from live media,
- the target partition is currently mounted,
- the EFI System Partition would be overwritten without explicit selection.

The confirmation phrase for erase mode is:

```text
I UNDERSTAND JINN OS WILL ERASE DATA
```

---

## Dry run

Every disk workflow first prints a preview:

```text
TARGET: /dev/nvme0n1
ERASE:  /dev/nvme0n1p2
EFI:    /dev/nvme0n1p1 (mounted at /boot/efi, kept)
ROOT:   new ext4 partition
SWAP:   existing /dev/nvme0n1p3
```

Nothing is written until the user accepts the preview and types the phrase.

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
