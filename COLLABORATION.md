# Work with us

Jinn OS is open source. You can help.

Keep it simple. Keep it calm. Do not add noise.

---

## Before you start

- Use clear, normal English.
- Do not write like a robot.
- Do not add device names or hardware codenames.
- Do not add secrets, keys or browser profiles.
- Do not break the desktop for normal users.

---

## What you can help with

### Installer

Make the GTK installer clearer.  
Fix bugs. Improve the package list. Make errors easier to understand.

Files: `installer/`

### Packages

Add or fix package lists.

Files: `packages/*.yml`

Rules:

- names must be real Debian package names
- nothing is ever passed to a shell
- extra packages must be checked with `apt-cache`

### Dotfiles

Fix i3, Polybar, Rofi, Kitty, Dunst or the shell scripts.

Files: `dotfiles/`

Use `{{JINN_HOME}}` instead of a real home path.  
Use `%h` inside systemd units.

### Themes

You do not need to send a pull request for your theme.

Make your own GitHub repo.  
Use `theme.yml`.  
Users install it with:

```bash
jinn theme install https://github.com/you/your-theme
```

Read [themes/THEME_FORMAT.md](themes/THEME_FORMAT.md).

### Docs

Fix words. Add clear steps. Remove confusing text.

Files: `README.md`, `docs/`, `COLLABORATION.md`

---

## Pull requests

Small pull requests are better.

Good titles:

```text
Fix Rofi theme path
Add firmware note to installer
Make update message clearer
```

Before you open a pull request, run:

```bash
./tools/verify.sh
```

It checks shell files, Python files, YAML files and links.

---

## Bug reports

Tell us:

1. what you did
2. what happened
3. what you expected
4. the log from `~/.local/state/jinn-os/install.log`

Do not paste secrets.

---

## unsafe things

Do not add:

- shell evaluation
- hidden downloads
- any OS/disk installer path
- edits to other users’ homes
- package removal on update
- branding with hardware names

If it can delete data, it must be opt-in, allowlisted, backed up, and explained
before it runs. Jinn only configures dotfiles, packages and the login session on
an existing Debian system.

---

## Git rules

Fork the repo. Make a branch. Open a pull request.

```bash
git checkout -b my-change
git commit -m "Fix something small"
git push origin my-change
```

Be kind. Be clear. Ship small things often.
