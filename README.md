# Jinn OS

**A quiet helper spirit for your desktop.**

Jinn OS is a Celestia-Shell-style dotfiles distribution for Debian 13. It takes a normal Debian installation and turns it into a clean, intentional i3 desktop without asking the user to understand package management.

This repository is the source of truth for:

- the desktop dotfiles,
- the four built-in themes,
- the GTK installer,
- package manifests,
- the GitHub-releases updater,
- community theme support.

> **Current status:** runtime installer first. A bootable ISO is a future goal, but the same GTK installer is designed to run from either an installed Debian system or a live Debian session.

---

## What the desktop feels like

- **Window manager:** i3
- **Display server:** X11/Xorg
- **Status bar:** Polybar
- **Launcher:** Rofi
- **Terminal:** Kitty
- **Notifications:** Dunst
- **Compositor:** Picom
- **File manager:** Thunar (prompted during install)
- **Browser:** Firefox ESR default; Chromium optional
- **Session:** nm-applet for Wi-Fi, PipeWire/WirePlumber for audio
- **Extras kept from the current desktop:** hover window controls, dock, clipboard card, instant volume/brightness OSD, power menu, lock screen, touchpad gestures, system widget, XFCE Settings Manager, dark-mode toggle and four themes

The wallpaper remains the main visual element. The rest of the desktop is quiet, theme-aware and deliberately small.

---

## Quick start

On a fresh Debian 13 install with a normal user account:

```bash
git clone <your-repo-url> Jinn-os
cd Jinn-os
sudo ./install.sh
```

The bootstrap script checks Debian, installs the installer's own dependencies, then opens the GTK installer as the invoking user.

> The installer is graphical, so the VM must already be booted into an X11 desktop session when you run it. If you installed Debian without a desktop, install `xorg`/`xinit` and start X first.

Normal installation **does not touch disks or partitions**. Disk tools live only in **Advanced** and require explicit typed confirmation.

See [docs/INSTALL.md](docs/INSTALL.md) for the full walkthrough.

---

## Installer

The GTK installer guides the user through:

1. Welcome
2. Hardware detection and firmware choice
3. Essential desktop components
4. Application choices
5. Additional Debian packages
6. Advanced options (Niri, firmware override, disk tools)
7. Summary
8. Install
9. Done

No package names are ever executed as shell commands. User-entered package names are validated with `apt-cache` and installed through argument-list `subprocess` calls.

See [docs/PACKAGES.md](docs/PACKAGES.md).

---

## Themes

Four themes ship in the repository:

- Minimal Dark
- Cyberpunk
- Tokyo Night
- Forest

Switch themes from **Start → Themes**, or with:

```bash
jinn theme set tokyo-night
```

Community themes are supported through a small `theme.yml` manifest and can be published in any user's own GitHub repository:

```bash
jinn theme install https://github.com/user/my-jinn-theme
```

See [themes/THEME_FORMAT.md](themes/THEME_FORMAT.md).

---

## Updates

Jinn OS updates from **GitHub Releases only** by default. It never removes packages the user installed independently, and it never overwrites user-edited files without a backup and explicit handling.

```bash
jinn update
```

See [docs/UPDATER.md](docs/UPDATER.md).

---

## Repository layout

```text
Jinn-os/
├── install.sh              # bootstrap + launch GTK installer
├── uninstall.sh            # remove Jinn-managed dotfiles
├── installer/              # GTK installer source
├── packages/               # YAML package manifests
├── updater/                # GitHub-release updater + systemd timer
├── dotfiles/               # complete current desktop configuration
├── themes/                 # four built-in themes + community format
└── docs/                   # installation, packaging, update and safety docs
```

---

## Branding

Jinn means a **quiet helper spirit**: a small companion that makes the desktop just work. No hardware codenames or device branding appear in user-facing output.

See [docs/BRANDING.md](docs/BRANDING.md).

---

## License

Jinn OS is free and open source under the **GNU GPL v3**. See [LICENSE](LICENSE).
