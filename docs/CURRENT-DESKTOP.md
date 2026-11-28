# Desktop Workstation Notes

This reference laptop runs a lightweight, themed X11 desktop as a
non-root user.

## Architecture
- tty1 autologin (systemd getty drop-in) → `.profile` → `startx` → `~/.xinitrc` → **desktop-boot-animation** (penguin glyph splash) → **i3**
- **Polybar 3.7** status bar with `internal/tray`, Font Awesome icons and the clock as the last/far-right module; no CPU/RAM, no SSID, no top-bar window buttons
- **Start menu** on the top-left bar icon (also `Alt+Space`): a lightweight Rofi menu, styled like the theme picker, with apps, settings, themes, a dark-mode toggle and power
- **Browser**: Firefox ESR is the default. Chromium is optional, follows the desktop dark-mode toggle via its tuned launcher, and is adjusted for the low-power CPU with fewer renderer processes and reduced background work
- **Dark mode** (`darkmode {on|off|toggle|status}`): switches GTK 3/4, GNOME-style apps and Chromium; the Start menu item toggles it instantly. `xfsettingsd` keeps XSettings live for the native settings app.
- **Settings**: Start → Settings includes **Settings app**, which opens the generic `xfce4-settings-manager` (with `xfsettingsd`) for mouse, keyboard, display and appearance controls. Theme changes still flow through `desktop-theme`; Wi‑Fi stays with `nm-applet`.
- **Cursor**: bundled macOS cursor theme from `ful1e5/apple_cursor`, set as the default for X11, GTK and GNOME-style apps
- **Touchpad gestures**: configurable 3/4-finger swipes, pinch and hold actions via `libinput`; no longer listed in the menu. The installer adds the desktop user to Debian's `input` group so `libinput` can actually read touchpad events (log out/in once after adding it). Edit `~/.config/desktop/gestures.conf` or run `gesture-settings` directly; the daemon reloads the file automatically.
- **System widget**: a theme-aware CPU/RAM/disk monitor drawn on the desktop layer, below windows and above the wallpaper
- **desktop-shell-ui**, one persistent GTK process owning the active-window hover controls, minimised-window dock, `Super+V` clipboard card, battery/Wi-Fi/volume/brightness/power hover cards, clock tooltip and centered power menu; managed by user systemd `shell-ui.service` with automatic restart, controlled by the `shellui` command; the Wi-Fi card is informational only, with `nm-applet` still owning the icon and click menu
- **desktop-controls / desktop-controls-daemon**, instant socket client plus one resident GTK process with prebuilt volume/brightness popups; calendar/clipboard are created on first use
- **Dunst** notifications, **Picom** compositor (fades + soft shadows, no blur), **Rofi** launcher
- **Kitty** terminal with a frosted translucent background, a themed powerline tab bar and a compact four-line `fastfetch` summary on startup; **PCManFM** file manager, **feh** wallpaper
- **PipeWire + WirePlumber + pipewire-pulse** audio, ALSA utils for controls/testing
- **xss-lock/i3lock** screen locking, **nm-applet** in the Polybar tray
- Window controls call `desktop-windowctl`, which uses i3-native `floating` and `scratchpad` commands so tiling keeps working
- Four workspaces are labelled with card suits: `♠`, `♥`, `♣`, `♦`
- `desktop-boot-animation` is a lightweight GTK/Cairo splash: symbols drift in from
  every screen edge, ease into the penguin in `~/ascii.txt`, then glow and fade
  before i3 starts. It ends on the penguin alone — no captions, no progress bar.
  `Alt+Shift+B` replays it.
- The centered power menu is a translucent, icon-row card in the Rofi/control
  style: grey labels, accent icons, accent-only hover and a theme-name footer.
  Its four buttons, the bar glyph and the physical power button all work.
- `acpid` handles a short power-button press by calling `desktop-power-menu` as
  the desktop user; logind ignores the key so a tap no longer powers the laptop off.
  Firmware still handles a long press as a forced shutdown.
- A systemd sleep hook refreshes Picom, Polybar and the shell overlays after
  suspend/resume to prevent stale, glitchy frames on lid-open.
- Bar hover targets are calibrated to each full glyph plus 2px of padding.

## Theme system
`~/.local/bin/desktop-theme` is the central switcher. It renders the i3 config from
`~/.config/i3/config.tmpl`, updates symlinks for Kitty/Rofi/Polybar/Dunst/GTK,
sets the wallpaper with feh, recolours the `nm-applet` Wi-Fi tray icons, renders
Polybar/Picom from templates, regenerates the themed `fastfetch` config, then
reloads/restarts i3, Polybar, Kitty, Dunst, the shell UI and Picom. Every new UI
element reads its colours from the active theme palette.

Themes: minimal-dark (default), cyberpunk, tokyo-night, forest.

## Customisation
All optional layout/appearance switches live in `~/.config/desktop/settings.conf`.
After editing it, run `desktop-settings apply` (or just `desktop-theme apply <current>`).
Templates are in `~/.local/share/desktop-themes/templates/`; generators are
`generate-configs.py`, `generate-wallpapers.py`, `generate-icons.py`, `generate-ui.py`.

## Important files
- `~/.config/i3/config` (generated from `config.tmpl` by theme switcher)
- `~/.config/i3/config.tmpl`
- `~/.config/polybar/config.ini` (generated), `~/.config/polybar/theme.ini` (symlink)
- `~/.config/fastfetch/config.jsonc` (generated by `desktop-fastfetch-config`)
- `~/.config/picom/picom.conf` (generated)
- `~/.config/kitty/kitty.conf`, `~/.config/rofi/config.rasi`
- `~/.config/gtk-3.0/settings.ini`, `gtk.css` (theme symlink)
- `~/.config/desktop/settings.conf` (user preferences)
- `~/.local/bin/theme`, `theme-apply`, `windowctl`, `power-menu`, `screenshot`, `lock-screen`, `fix-audio`
- `~/.local/bin/start-menu`, `settings`, `guide`, `install-app`, `system-widget`, `theme-menu`
- `~/.local/bin/shell-ui`, `controls`, `controls-daemon`, `volume-icon`, `brightness-icon`, `workspace-icon`
- `desktop-*` names in `~/.local/bin` are compatibility links to the same tools
- `~/.local/share/desktop-themes/themes/<theme>/wallpapers/` (all user wallpapers; `wallpaper.png` is the active desktop image, `lock.jpg` is that theme's lock-screen image)
- `~/.local/share/desktop-themes/generate-lock.py` (renders the themed i3lock background into `$XDG_RUNTIME_DIR/desktop-lock.png`)
- `~/.local/bin/desktop-tap-to-click` (alias `tap-to-click`), launched from i3 startup to enable libinput tapping without using Sway-only config syntax
- `/etc/X11/xorg.conf.d/20-intel-tearfree.conf` (TearFree)
- `/etc/udev/rules.d/90-backlight-video.rules` (brightness for group `video`)
- `/etc/systemd/system/getty@tty1.service.d/autologin.conf`
- `~/Desktop/SHORTCUTS.md`

## Screenshots
Final themed screenshots are in `~/Pictures/screenshots/themes/<theme>.png`.

## Backups
- `/root/backup-root-config-20261127.tar.gz` — pre-project `/root/.config`
- `/root/backup-ui-phase2-20261127.tar.gz` — configs before the UI polish pass
- `/root/backup-ui-phase3-20261127.tar.gz` — configs before the animated desktop-shell pass
- `/root/backup-ui-phase4-20261127.tar.gz` — backup before conky removal and terminal polish
- `/root/backup-ui-phase5-20261127.tar.gz` — backup before the resident control-popup daemon
- `/root/backup-ui-phase6-20261127.tar.gz` — backup before the battery-hover/clock-click fix
- `/root/backup-ui-phase7-20261127.tar.gz` — backup before the themed Wi-Fi hover card
- `/root/backup-ui-phase8-20261127.tar.gz` — backup before bar spacing and the new power menu
- `/root/backup-ui-phase10-20261127.tar.gz` — backup before right-edge hover card alignment
- `/root/backup-ui-phase11-20261127.tar.gz` — backup before power-menu button fixes and the boot splash
- `/root/backup-ui-phase12-20261127.tar.gz` — backup before the power-button, resume and hover-zone pass
- `/root/desktop-project/i3-config.original` — original i3 config
- `/root/desktop-project/PROJECT_LOG.md` — change/install log

See `~/Desktop/SHORTCUTS.md` for keybindings.
