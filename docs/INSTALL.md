# Installing Jinn OS

Jinn OS is currently a runtime desktop installer for Debian 13. It assumes Debian is already installed and configures the latest Jinn desktop for the current logged-in user.

The same GTK installer can also run from a live Debian session, but there is no bespoke Jinn ISO image yet.

---

## Requirements

- Debian 13
- A normal unprivileged user with `sudo`
- Internet access to Debian repositories
- **An already running graphical X11 session** — this is important because the installer itself is a GTK app. During Debian VM setup, choose a desktop environment, or install `xorg`/`xinit` and boot into X before running Jinn.
- A display resolution around 1366×768 is the design target, but the desktop scales to other sizes

Jinn installs the complete desktop packages and dotfiles, but it does not start the very first X session for you.

---

## Normal install

```bash
git clone <your-repo-url> Jinn-os
cd Jinn-os
sudo ./install.sh
```

`install.sh` will:

1. Verify Debian and the invoking user.
2. Install the installer's own dependencies if missing (`python3-gi`, `python3-yaml`, GTK 3, etc.).
3. Launch the GTK installer as the invoking user with the correct display/session environment.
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

- Niri (Wayland alternative session)
- Firmware override
- Disk tools: Erase, Dual-boot, Manual partitioning

### Summary

Shows actual package count, estimated download size, disk requirement and any major dependency changes before proceeding.

---

## Disk modes

Disk tools are only in **Advanced**. Read [DISK_SAFETY.md](DISK_SAFETY.md) before using them.

The installer refuses destructive operations when:

- the target is the running root filesystem and the installer is not running from live media,
- the target is mounted,
- no exact typed confirmation was provided,
- the dry-run preview was not accepted.

---

## Uninstall

```bash
./uninstall.sh
```

The uninstaller removes only files listed in the Jinn managed-file manifest. It never removes independently installed user packages.

Backups are written to `~/.local/state/jinn-os/backups/` before removal.
