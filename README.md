<div align="center">
  <img src="assets/jinn-banner.svg" alt="Jinn OS" width="900">
</div>

<div align="center">

# Jinn OS

**A quiet helper spirit for your desktop.**

Debian 13 + i3 + your stuff, already set up.

[GPL-3.0](LICENSE) · [Install](#install) · [Collaborate](COLLABORATION.md) · [Themes](themes/THEME_FORMAT.md)

</div>

---

## What is this?

Jinn OS is a dotfiles project, like Celestia Shell.

It is not a whole new Linux distro.  
It does not ask you to reinstall your computer.

You install Debian on bare metal (recommended), or boot a Debian live ISO.
You log in. You run one command.
Jinn turns that desktop into the one you see here.

Nothing fancy. Just a clean desktop that works.

---

## What you get

- i3 window manager
- Polybar with only what you need
- Rofi launcher and Start menu with a generic native Settings app
- Kitty terminal
- Dunst notifications
- Picom for soft shadows
- PCManFM file manager
- Firefox ESR as the default browser
- Chromium as an option, with low-power tweaks
- Wi-Fi through `nm-applet`
- PipeWire audio
- touchpad gestures
- hover window buttons: minimize, maximize, close
- power menu, lock screen and dark mode
- system widget on the desktop layer
- four themes: Minimal Dark, Cyberpunk, Tokyo Night, Forest

The idea is simple: the wallpaper stays the star. Everything else stays quiet.

---

## Install

You need:

- Debian 13
- a normal user with `sudo`, or a root/live session
- internet
- a graphical X11 session for the GUI installer, or nothing special for the terminal installer

If you are using a **live ISO**, boot it, connect Wi-Fi, open a terminal, then do the steps below.

### 1. Get the files

```bash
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

For a safe test:

```bash
sudo ./install.sh --cli --dry-run
```

The graphical installer always installs; dry-run is terminal-only.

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
XFCE packages are no longer installed or needed by the rice.

Already installed and stuck in XFCE? From the repo run:

```bash
./scripts/repair.sh
```

It re-extracts the bundled rice into your home, sets `~/.dmrc` to Jinn OS and
(with sudo) hides the other login sessions. Nothing is downloaded and no disks
are touched. Log out and back in afterwards.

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

If the live session has no window manager, choose **2) Terminal installer**. It works from a plain console and installs the whole desktop itself.

Important: this sets up the Debian session you are running. It does not install a fresh Debian base system onto another disk. If you want Jinn on a new machine, install Debian first, then run this installer inside that Debian system.

---

## After install

At the login screen, **Jinn OS** is the only session offered. Just log in.

If the greeter still offers other sessions, run `./scripts/repair.sh` with sudo
cached (`sudo -v` first), then log out and back in.

The top bar detects the connected display automatically on laptops, desktops
and VMs — no `eDP-1` assumption. If typing ever stops after a host/VM handoff,
press `Alt + Shift + i` to release stuck modifiers and return focus to the real
window. Your existing Debian keyboard layout is preserved.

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

Installs made before 0.2.0 need `jinn update` twice for this release: the first
run upgrades the updater itself, the second applies the desktop fixes.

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
