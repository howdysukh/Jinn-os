# Installing Jinn OS

Jinn OS is currently a runtime desktop installer for Debian 13. It assumes Debian is already installed and configures the latest Jinn desktop for the current logged-in user.

The same installer can run from a live Debian session, in GTK or terminal mode. There is no bespoke Jinn ISO image yet.

---

## Requirements

- Debian 13
- A normal unprivileged user with `sudo`
- Internet access to Debian repositories
- An X11 session for the graphical installer, or no desktop at all for the terminal installer
- A display resolution around 1366×768 is the design target, but the desktop scales to other sizes

Jinn installs the complete desktop packages and dotfiles. On a bare machine it can do this from the terminal installer.

---

## Normal install

```bash
git clone <your-repo-url> Jinn-os
cd Jinn-os
sudo ./install.sh
```

`install.sh` first asks you to pick:

```text
1) Graphical installer
2) Terminal installer
```

You can skip the question with `--gui` or `--cli`.

`install.sh` will:

1. Verify Debian and the invoking user.
2. Install only the dependencies the chosen mode needs (`python3-yaml`, plus GTK 3 for GUI mode).
3. Launch the chosen installer as the invoking user.
4. Leave the user's existing files alone unless the installer explicitly says otherwise.

Normal mode **never** formats, resizes or mounts disks.

---

## Installer pages

### Welcome

Explains that Jinn OS is a dotfiles layer on top of Debian.

### Hardware

Detects Wi-Fi, GPU, touchpad/backlight and asks whether to install common non-free firmware. The firmware choice is never silent.

### Desktop

Shows the essential components that are always installed:

- i3
- Kitty
- Rofi
- Polybar
- Dunst
- NetworkManager
- PipeWire + WirePlumber
- Xorg
- i3lock/xss-lock
- Jinn desktop services and scripts

### Applications

- **Thunar** is preselected. The installer asks before replacing it.
- **Firefox ESR** is the default browser.
- **Chromium** is an optional checkbox for passkeys and compatibility.

### Additional packages

The user can enter Debian package names. Each name is checked with `apt-cache` before installation. Package names are treated as data, never shell commands.

### Advanced

- Niri (Wayland alternative session, skipped if Debian does not package it)
- Non-free firmware choice
- Disk cards: Erase, Dual-boot, Manual partitioning

### Summary

Shows actual package count, estimated download size, disk requirement and any major dependency changes before proceeding.

---

## Disk modes

Disk tools are only in **Advanced**. Read [DISK_SAFETY.md](DISK_SAFETY.md) before using them.

The installer refuses destructive operations when:

- the target is the running root filesystem and the installer is not running from live media,
- the target is mounted,
- the red acknowledgement was not ticked.

---

## Uninstall

```bash
./uninstall.sh
```

The uninstaller removes only files listed in the Jinn managed-file manifest. It never removes independently installed user packages.

Backups are written to `~/.local/state/jinn-os/backups/` before removal.
