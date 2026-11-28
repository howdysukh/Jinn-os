# Installing Jinn OS

Jinn OS is a runtime desktop/dotfiles layer for Debian 13. It assumes Debian is
already installed and configures the current desktop to look and behave like
the Jinn desktop. **It never installs another operating system.**

A normal Debian installation on bare metal is the recommended base. The same
installer also runs from a live Debian session, in GTK or terminal mode. There
is no bespoke Jinn ISO image.

---

## Requirements

- Debian 13
- A normal unprivileged user with `sudo`, or a root/live session
- Internet access to Debian repositories
- An X11 session for the graphical installer, or no desktop at all for the terminal installer
- A display resolution around 1366×768 is the design target, but the desktop scales to other sizes

Jinn installs the desktop packages and dotfiles. On a bare machine it can do
this from the terminal installer.

---

## Normal install

```bash
git clone <your-repo-url> Jinn-os
cd Jinn-os
sudo ./install.sh
```

`sudo`, a root shell, and live USB sessions are all supported. When a root shell
has no `SUDO_USER`, Jinn picks the first regular user with a home and login
shell. Force a specific account with:

```bash
JINN_TARGET_USER=username sudo ./install.sh --cli
```

`install.sh` first asks you to pick:

```text
1) Graphical installer
2) Terminal installer
```

You can skip the question with `--gui` or `--cli`.

`install.sh` will:

1. Verify Debian and resolve the target user.
2. Install only the dependencies the chosen mode needs (`python3-yaml`, plus GTK 3 for GUI mode).
3. Launch the chosen installer as that user, using apt directly when already root.
4. Leave the user's existing files alone unless the installer explicitly says otherwise.

Jinn **never formats, resizes or mounts disks**. It only adds packages,
dotfiles, launchers and a login session on top of the Debian system you already
have.

The install also registers Jinn OS as the single login session: `~/.dmrc` is
set to `jinn`, a LightDM drop-in points the greeter at a private sessions
directory containing only Jinn OS and pins both `user-session` and
`autologin-session` to `jinn` (needed on Debian-based live systems that choose
their own autologin session). Distro session entries are moved to
`/var/lib/jinn-os/disabled-sessions`. `./uninstall.sh` restores them. On an
already-installed machine, `./scripts/repair.sh` applies just this part plus a
fresh copy of the bundled dotfiles. XFCE packages are not installed by Jinn.

The desktop layer is display-agnostic: Polybar starts on every connected output
detected by `xrandr`, so laptops, desktops and VMs all get the top bar. If a
host/VM handoff leaves typing stuck, press `Alt + Shift + i` to release stuck
modifiers and restore focus. That reset re-applies Debian's own XKB layout; it
does not force a country or layout on the user.

The install also installs a NetworkManager drop-in so Wi-Fi is managed by
NetworkManager. If Debian's `/etc/network/interfaces` still lists the wireless
interface, run `sudo ./scripts/fix-wifi.sh` once from the repo; it backs up the
file before changing it and `./uninstall.sh` restores that backup.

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

- **PCManFM** is preselected as the file manager.
- **Firefox ESR** is the default browser.
- **Chromium** is an optional additive choice for passkeys and compatibility.
- **xfce4-settings-manager** is installed only as the generic Settings app for
  Start → Settings; it does not install an XFCE login session.

### Additional packages

The user can enter Debian package names. Each name is checked with `apt-cache` before installation. Package names are treated as data, never shell commands.

### Advanced

- Non-free firmware choice (off by default)
- Detection and optional removal of another desktop already on the machine.
  Its user configuration is backed up to `~/.local/state/jinn-os/backups/` and
  its allowlisted meta packages are purged without `autoremove`.
- Disks are never touched; Jinn installs no OS.

### Summary

Shows the actual package list, browser, file manager and cleanup choice before
proceeding.

---

## Uninstall

```bash
./uninstall.sh
```

The uninstaller removes only files listed in the Jinn managed-file manifest. It
never removes independently installed user packages. It restores the previous
login session and the distro session files that were moved aside, and removes
the Jinn NetworkManager drop-in.

Removed dotfiles are backed up under
`~/.local/state/jinn-os/uninstall-backups/<timestamp>/` first.
