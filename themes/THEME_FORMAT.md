# Community theme format

Jinn themes are small, self-contained directories. A theme can be as simple as a
`theme.yml`, a colour palette and one wallpaper. Everything else is optional.

The four built-in themes (`minimal-dark`, `cyberpunk`, `tokyo-night`, `forest`)
use the same layout and are good examples. They live in
`dotfiles/.local/share/desktop-themes/themes/`.

### Built-in theme screenshots

| Minimal Dark | Cyberpunk |
| --- | --- |
| ![Minimal Dark](../assets/screenshots/themes/minimal-dark.jpg) | ![Cyberpunk](../assets/screenshots/themes/cyberpunk.jpg) |

| Tokyo Night | Forest |
| --- | --- |
| ![Tokyo Night](../assets/screenshots/themes/tokyo-night.jpg) | ![Forest](../assets/screenshots/themes/forest.jpg) |

> The `jinn theme ...` commands described here are the expected installer UX.
> The installer agent implements them; this document is the contract.

---

## Directory layout

```
my-jinn-theme/
├── theme.yml            # required manifest
├── wallpaper.png        # required (or any .png/.jpg referenced by the manifest)
├── lock.jpg             # optional lock-screen image
├── kitty.conf           # optional Kitty override
├── rofi.rasi            # optional Rofi override
├── polybar.ini          # optional Polybar override
├── dunstrc              # optional Dunst override
└── gtk.css              # optional GTK override
```

Paths in the manifest are relative to the directory that contains `theme.yml`.
A theme never needs to write outside its own directory to be validated.

---

## `theme.yml`

```yaml
# Required
name: Quiet Dusk
description: A warm, low-contrast evening palette.
author: Your Name <you@example.com>

colors:
  accent: "#7aa2f7"
  background: "#1a1b26"
  foreground: "#c0caf5"

wallpaper: wallpaper.png

# Optional
lock: lock.jpg
overrides:
  kitty: kitty.conf
  rofi: rofi.rasi
  polybar: polybar.ini
  dunst: dunstrc
  gtk: gtk.css
```

### Fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `name` | yes | string | Human-readable theme name; shown in the theme picker. |
| `description` | yes | string | One short sentence. |
| `author` | yes | string | Name, handle or email. Credit matters. |
| `colors.accent` | yes | hex colour | Used by the bar, launcher, window borders and widgets. |
| `colors.background` | yes | hex colour | Base surface colour. |
| `colors.foreground` | yes | hex colour | Primary text colour. |
| `wallpaper` | yes | path | Image file inside the theme directory. |
| `lock` | no | path | Lock-screen image; defaults to `wallpaper`. |
| `overrides.kitty` | no | path | Appended to/used as the active Kitty config. |
| `overrides.rofi` | no | path | Active Rofi theme. |
| `overrides.polybar` | no | path | Active Polybar theme include. |
| `overrides.dunst` | no | path | Active Dunst config. |
| `overrides.gtk` | no | path | Active GTK 3 stylesheet. |

Colours must be `#rrggbb` or `#rgb`. The installer derives secondary surfaces
and dimmed text from `background`/`foreground`, so a theme only needs the three
core colours.

Override files are copied verbatim. Keep them small: only set the keys that
differ from the Jinn defaults, so future desktop updates still flow through.

---

## Publishing your theme

1. Create a GitHub repository containing a directory with the layout above,
   with `theme.yml` at that directory's root. A repo containing only one theme
   is simplest:

   ```
   https://github.com/you/jinn-theme-quiet-dusk
   ├── theme.yml
   └── wallpaper.png
   ```

2. Commit and push. Use a permissive licence for your artwork if you want
   others to remix it, and say so in your README.

3. Install it on a Jinn desktop:

   ```bash
   jinn theme install https://github.com/you/jinn-theme-quiet-dusk
   ```

   Expected UX:

   - Jinn clones/fetches the URL into a temporary location and reads `theme.yml`.
   - It shows the name, author, description and a wallpaper preview.
   - It asks for confirmation before copying anything into
     `~/.local/share/desktop-themes/themes/`.
   - It never overwrites an installed theme of the same name without asking.
   - After install, the theme appears in the theme picker (`desktop-theme menu`).
     Apply it with `jinn theme apply <name>` or the menu.

   GitHub shorthand (`you/jinn-theme-quiet-dusk`) and direct `.git` URLs are
   accepted as well as full HTTPS URLs.

---

## Validating locally

```bash
jinn theme validate /path/to/my-jinn-theme
```

Expected UX: a non-destructive check that reports one line per problem and
finishes with a verdict:

- `theme.yml` exists, parses, and has all required fields.
- `name`, `description` and `author` are non-empty.
- All three colours are valid hex values.
- `wallpaper` (and `lock`, if set) exists and is a readable image.
- Every path in `overrides:` exists inside the theme directory.
- No path escapes the theme directory (`../` is rejected).
- Exit code `0` when valid, non-zero when problems were found.

Example output:

```
OK      theme.yml
OK      colors (accent, background, foreground)
OK      wallpaper: wallpaper.png
OK      lock: lock.jpg
WARN    overrides.rofi missing; defaults will be used
Valid theme: Quiet Dusk
```

Run `jinn theme validate .` from inside your theme directory before publishing.

---

## Optional: macOS cursor theme

The bundled desktop uses the **macOS cursor theme** from
[ful1e5/apple_cursor](https://github.com/ful1e5/apple_cursor). The archive is
in `assets/macOS-cursors.tar.xz` and is extracted automatically by the installer
into `~/.local/share/icons/macOS`, with `~/.icons/macOS` linked to it. See
[docs/CURRENT-DESKTOP.md](../docs/CURRENT-DESKTOP.md) for the current cursor
settings (`.Xresources`, `.icons/default/index.theme`).

Only the `macOS` variant is bundled. Jinn works fine with any X11 cursor theme;
the built-in `desktop-modern` icon theme is bundled separately.
