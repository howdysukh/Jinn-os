# Jinn OS updater

Jinn OS updates from **GitHub Releases only**. This keeps updates predictable and avoids pulling unfinished commits.

```bash
jinn update
```

A user systemd timer checks for releases periodically. The installer places the
unit and enables it offline via `timers.target.wants`, so it also works on a bare
terminal install with no user bus available yet.

---

## Rules

1. **Never remove user packages.** Packages installed independently by the user are untouched.
2. **Never overwrite user edits silently.** If a managed file differs from the recorded hash, the updater backs it up and marks it user-owned instead of replacing it.
3. **Never execute downloaded content as shell input.** Release assets are verified, extracted and copied as data.
4. **No dev channel by default.** The default channel is `stable`.

---

## State

Installer state lives in:

```text
~/.local/state/jinn-os/
├── install.log
├── installed-files.sha256
└── backups/
```

Updater state lives in `~/.config/jinn-os/` (`root.path`, `updater.yml`,
`current-theme`, `previous-session`) and may add `version` and `user-owned.txt`
after the first update check. `installed-files.sha256` maps Jinn-managed files
to their hashes.

Since 0.2.0 the updater code is also copied to:

```text
~/.local/share/jinn-os/
├── installer/
└── updater/
```

`jinn-update` prefers this bundle over the repo checkout, so a release can
refresh the updater itself. `JINN_ROOT` still forces a particular checkout.

---

## Publishing a release

Build the payload from the repo:

```bash
python3 tools/package_update.py
```

Attach these two files to a GitHub Release tagged `0.2.1` (or newer):

```text
dist/jinn-os.tar.gz
dist/jinn-os.zip
```

The archives contain home-relative paths only, preserve executable modes and
contain no symlinks. GitHub's asset digest is verified before install.

After applying files, the updater re-renders `~/.config/i3/config` from the new
template and current theme, reloads i3, restarts Polybar on the connected
monitor(s) and runs `desktop-fix-input`. No apt command is run.

### One-time bootstrap for older installs

Systems installed before 0.2.0 have an older `jinn-update` launcher. Run
`jinn update` twice the first time you use the updater:

1. The first run refreshes the launcher and self-contained updater bundle.
2. The second run applies the new dotfiles, bar and keyboard fixes.

Installs made with 0.2.0 or newer need one update for 0.2.1.

---

## Local changes

If the user edited a managed config file:

- the edited file is left in place,
- a timestamped backup is written under `~/.local/state/jinn-os/backups/`,
- the path is recorded in `user-owned.txt` so future updates skip it.

The default is always **keep mine**.
