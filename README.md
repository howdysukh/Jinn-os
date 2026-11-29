<div align="center">

# Jinn OS

**A quiet helper spirit for your desktop.**
<img width="1435" height="664" alt="AISelect_20261129_120109_Gallery" src="https://github.com/user-attachments/assets/daebf94c-7b59-49ad-9ea0-4f344feee088" />
Debian 13 + i3 || A Non-ugly lightweight OS

[GPL-3.0](LICENSE) · [Latest release](https://github.com/howdysukh/Jinn-os/releases/latest) · [Install](#install) · [Collaborate](COLLABORATION.md) · [Themes](themes/THEME_FORMAT.md)

</div>

---

## What is this?

Jinn OS is a [dotfiles](https://linuxdork.com/glossary/dotfiles/) project.

You install Debian on bare metal (recommended), log in, run one command.

Jinn turns that desktop into the one you see here.

Nothing fancy. Just a clean desktop that works.

---

## What you get

- [i3 window manager](https://i3wm.org/)
- [Polybar](https://github.com/polybar/polybar) with only what you need
- [Rofi launcher](https://github.com/davatorium/rofi) and Start menu with a generic native Settings app
- [Kitty terminal](https://github.com/kovidgoyal/kitty) with a themed powerline tab bar
- Compact themed fastfetch summary on terminal startup
- Dunst notifications
- Picom for soft shadows
- PCManFM file manager
- Firefox ESR as the default browser
- Chromium as an option, with low-power tweaks, for one who need passkeys (I do)
- Wi-Fi through `nm-applet`
- PipeWire audio
- touchpad gestures
- hover window buttons: minimize, maximize, close
- power menu, lock screen and dark mode
- system widget on the desktop layer
- four themes: Minimal Dark, Cyberpunk, Tokyo Night, Forest

---

## Screenshots

The desktop itself, with no application windows open (1366×768 VM):

![Jinn OS desktop](assets/screenshots/desktop.jpg)

All four built-in themes:

| Minimal Dark | Cyberpunk |
| --- | --- |
| ![Minimal Dark](assets/screenshots/themes/minimal-dark.jpg) | ![Cyberpunk](assets/screenshots/themes/cyberpunk.jpg) |

| Tokyo Night | Forest |
| --- | --- |
| ![Tokyo Night](assets/screenshots/themes/tokyo-night.jpg) | ![Forest](assets/screenshots/themes/forest.jpg) |

---

## Install

You need:

- Debian 13 [Bare metal](https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/debian-13.8.0-amd64-netinst.iso)
- Internet
- A potato that could run Debian 13

### 0. System Requirements
- Two-core CPU (Eg: Intel N3060)
- 3Gib RAM (Idle: 600Mib)
- [Secure boot](https://www.howtogeek.com/how-to-disable-secure-boot/) disabled UEFI
- 8 Gib Storage
- 500 Mib Internet Ideally @ 700Kib/s
  
### 1. Get the files

```zsh/bash
git clone https://github.com/howdysukh/Jinn-os.git
cd Jinn-os
```

### 2. Pick your installer

Just run:

```bash
sudo ./install.sh
```

Running as plain `sudo ./install.sh`, as a root shell, or from a live USB all work. Jinn targets the invoking user; if a root shell has no `SUDO_USER`, it picks the first regular user with a login shell. Override that with:

```bash
JINN_TARGET_USER=username sudo ./install.sh --cli
```

It asks first:

```text
1) Graphical installer  - nicer, needs a desktop
2) Terminal installer   - bare metal, no desktop needed
```

You can also skip the question:

```bash
sudo ./install.sh --gui
sudo ./install.sh --cli
```

### 3. What it asks

Both installers ask the same simple things:

- Are you ready?
- What hardware was found?
- Core desktop, extra apps, optional tools
- Browser and file manager
- Any extra Debian packages
- Non-free firmware
- Whether to remove another desktop left on the machine
- “Ready to transition?”

Jinn **never formats, resizes or mounts disks** and never installs an operating
system. It only adds packages, dotfiles and a login session on top of the Debian
system you already have. If another desktop is found, Advanced can remove its
leftovers after confirmation; your files are backed up first.

### 4. Log out and back in

That’s it. The desktop is ready. The installer makes **Jinn OS the default and
only session** in the login menu; distro session entries are moved aside to
`/var/lib/jinn-os/disabled-sessions` and restored by `./uninstall.sh`.

The installer also gives NetworkManager control of Wi-Fi. If a pre-existing
`/etc/network/interfaces` still lists your wireless card, run once:

```bash
sudo ./scripts/fix-wifi.sh
```

That script only edits network ownership; it never installs an OS or touches disks.

---

## Live ISO note

Yes, this works from a live Debian ISO.

Boot the live USB, connect to Wi-Fi, open a terminal, clone the repo, and run:

```bash
sudo ./install.sh
```

If the live session has no window manager, choose **2) Terminal installer**. It works from a plain console and installs the whole desktop itself. You can choose or uncheck "delete current desktop" so it won't delete your DE if you have any

---

## After install

At the login screen, **Jinn OS** is the only session offered, unless you chose not to delete your previous DE. Just log in.

If the greeter still offers other sessions, run `./scripts/repair.sh` with sudo
cached (`sudo -v` first), then log out and back in.

Useful commands:

```bash
jinn status
jinn update
jinn update --dry-run
jinn theme install https://github.com/you/my-theme
jinn theme validate /path/to/theme
jinn-dark-mode toggle
```

Start menu:

- `Alt + Space` or `Super + Space`
- Start → Apps
- Start → Settings
- Start → Themes
- Start → Dark mode
- Start → Power

---

## Updates

Jinn uses **GitHub Releases** only.

```bash
jinn update
```

It refreshes the bundled dotfiles, scripts and updater, then re-renders the bar
and i3 config automatically. It will not delete packages you installed yourself.
It will not overwrite files you edited without asking — those are backed up and
left alone.

---

## Themes

Four themes are included.

Switch with:

- Start → Themes

or:

```bash
jinn theme enable tokyo-night
```

You can also make your own theme and put it on your own GitHub.  
Users install it with:

```bash
jinn theme install https://github.com/you/my-theme
```

Details are in [themes/THEME_FORMAT.md](themes/THEME_FORMAT.md).

---

## Repo layout

```text
Jinn-os/
├── assets/       logo and banner
├── dotfiles/     the real desktop config
├── installer/    GTK installer
├── packages/     package lists
├── scripts/      repair helper for installed systems
├── themes/       built-in theme guide
├── updater/      update command and timer
└── docs/         more notes
```

---

## Help

Read these:

- [docs/INSTALL.md](docs/INSTALL.md)
- [docs/PACKAGES.md](docs/PACKAGES.md)
- [docs/UPDATER.md](docs/UPDATER.md)
- [docs/CURRENT-DESKTOP.md](docs/CURRENT-DESKTOP.md)
- [COLLABORATION.md](COLLABORATION.md)

---

## License

Free software. GPL-3.0. See [LICENSE](LICENSE).
