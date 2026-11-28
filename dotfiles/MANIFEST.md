# Dotfiles manifest

Snapshot of the live desktop configuration bundled on **2026-11-27**.
Everything below is a **copy** (not a link to the live home directory) taken
from a user's `$HOME`. Targets are written relative to `$HOME` so the installer
can place them under any user's home. Portable placeholders such as
`{{JINN_HOME}}` are expanded during installation.

Repo root for this snapshot: `dotfiles/`.

## Source → repo path

| Source (relative to `$HOME`) | Repo path | Notes |
| --- | --- | --- |
| `.local/bin/*` | `dotfiles/.local/bin/*` | All scripts and all `desktop-*` compatibility links, including `native-settings`, `desktop-tap-to-click`, `desktop-tray-applets` and `desktop-lock`. `__pycache__` excluded. |
| `.config/i3/config.tmpl` | `dotfiles/.config/i3/config.tmpl` | Template only. The installer renders `.config/i3/config` from it with the active palette; theme apply can regenerate it later. |
| `.config/polybar/*` | `dotfiles/.config/polybar/*` | Includes `config.ini` and the `theme.ini` symlink (retargeted into the repo). |
| `.config/rofi/*` | `dotfiles/.config/rofi/*` | Includes `config.rasi` and `theme.rasi` symlink. |
| `.config/kitty/*` | `dotfiles/.config/kitty/*` | Includes `kitty.conf` and `theme.conf` symlink. |
| `.config/dunst/*` | `dotfiles/.config/dunst/*` | `dunstrc` symlink to the active theme. |
| `.config/picom/*` | `dotfiles/.config/picom/*` | `picom.conf`. |
| `.config/gtk-3.0/*` | `dotfiles/.config/gtk-3.0/*` | `settings.ini` plus the `gtk.css` theme symlink. |
| `.config/gtk-4.0/settings.ini` | `dotfiles/.config/gtk-4.0/settings.ini` | GTK 4 settings. |
| `.config/systemd/user/*.service` | `dotfiles/.config/systemd/user/` | `shell-ui.service`. |
| `.config/systemd/user/default.target.wants/*` | `dotfiles/.config/systemd/user/default.target.wants/` | Symlink preserved as `../shell-ui.service`. |
| `.config/desktop/*` | `dotfiles/.config/desktop/` | `settings.conf`, `gestures.conf`, `dark-mode`. |
| `.config/fastfetch/*` | `dotfiles/.config/fastfetch/` | `config.jsonc`. |
| `.Xresources` | `dotfiles/.Xresources` | Cursor theme and size. |
| `.xinitrc` | `dotfiles/.xinitrc` | X session entry point; puts `~/.local/bin` on `PATH` for i3's helpers. |
| `ascii.txt` | `dotfiles/ascii.txt` | Penguin glyph art read by `desktop-boot-animation`. |
| `.local/share/applications/*.desktop` | `dotfiles/.local/share/applications/` | `chromium.desktop` custom launcher. |
| `.local/share/desktop-gestures/*` | `dotfiles/.local/share/desktop-gestures/` | `actions.conf`. |
| `.local/share/desktop-themes/*` | `dotfiles/.local/share/desktop-themes/` | Generators, `current`, `templates/`, `lock-assets/` and all four themes with palettes, generated configs, wallpapers, `wallpaper.png` and `lock.jpg`. Structure preserved. `__pycache__` excluded. |
| `.local/share/icons/desktop-modern` | `dotfiles/.local/share/icons/desktop-modern` | Bundled Wi-Fi status icon theme. |
| `.icons/desktop-modern` (symlink) | `dotfiles/.icons/desktop-modern` | Retargeted to `../.local/share/icons/desktop-modern` inside the repo. |
| `.icons/default/index.theme` | `dotfiles/.icons/default/index.theme` | Cursor fallback config; inherits the bundled `macOS` cursor theme. |
| `README-DESKTOP.md` | `docs/CURRENT-DESKTOP.md` | Copied because `docs/` exists; owned by the docs agent. |

`desktop-modern-dark` was not present in the live home, so nothing was copied
for it.

## Symlink handling

Symlinks are kept as symlinks, but none points at the live home directory:

- `.local/bin/desktop-*` links keep their original relative targets (for example
  `desktop-settings -> theme-apply`), so they keep working after install.
- Active theme links in `.config/` were retargeted to
  `../../.local/share/desktop-themes/themes/tokyo-night/<file>` inside this
  repo. The live versions pointed at `$HOME/.local/share/desktop-themes/...`.
- `.icons/desktop-modern` points at the bundled icon theme.
- `default.target.wants/shell-ui.service` keeps its relative target.

All links resolve inside the repo (zero broken links).

## Intentionally excluded

- Runtime/user data: `.config/chromium/`, `.config/mozilla/` and all browser
  profiles, caches, logs, session and crash data.
- Secrets and local identity: SSH keys, `.Xauthority`, `.sudo_as_admin_successful`,
  `~/.pki`, keyring data, shell history (`.bash_history`), `.local/share/recently-used.xbel`,
  `.local/share/Trash`, `.local/share/zeitgeist`, `.local/share/gvfs-metadata`,
  `.local/share/nano`.
- Generated/runtime state: `.config/i3/config` (rendered from `config.tmpl` by
  theme apply), `.fehbg`, `.xsession-errors`, `.local/share/applications/mimeinfo.cache`.
- Python bytecode: `.local/bin/__pycache__`, `.local/share/desktop-themes/__pycache__`.
- XFCE/Thunar configuration (`.config/xfce4/`, `.config/Thunar/`) and their
  launchers were removed with the desktop leftovers; only the Jinn shell remains.
- Stale icon cache: `desktop-modern/icon-theme.cache` is regenerated locally by
  `desktop-wifi-icons`, not bundled.
- Legacy link: `.config/i3/theme.conf` pointed to a stale, pre-rebrand theme
  directory; only `config.tmpl` is bundled, and theme apply regenerates the
  active config.
- macOS cursor theme: bundled as `assets/macOS-cursors.tar.xz` (upstream
  `ful1e5/apple_cursor` v2.0.1) and extracted by the installer into
  `~/.local/share/icons/macOS` with a `~/.icons/macOS` link. The white variant
  (`macOS-White`) is not bundled.
- Unrelated personal files (`prompt-phase3.txt`, Documents, Downloads, Desktop
  contents, etc.) are not desktop configuration. `ascii.txt` is bundled because
  the boot splash reads it.

## Size and branding

- 141 regular files, 34 symlinks, 38 directories, excluding ignored
  `__pycache__` directories (plus the bundled cursor archive in `assets/`).
- About 35.6 MB on disk (~33.9 MiB); wallpapers are stored uncompressed in
  their original formats.
- Branding scan of the copied tree: zero textual, filename or symlink-target
  occurrences of the retired device codename (case-insensitive). Three
  JPEG/PNG files coincidentally contain those bytes inside compressed image
  data; they are not text and the images were left untouched.
