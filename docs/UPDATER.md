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
2. **Never overwrite user edits silently.** If a managed file differs from the packaged version, the updater writes a `.bak` copy and asks how to proceed.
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

---

## Release assets

A release should include a manifest similar to:

```yaml
version: 1.0.0
checksums:
  dotfiles.tar.gz: sha256:...
  themes.tar.gz: sha256:...
```

The updater verifies checksums before applying an update.

---

## Local changes

If the user edited a managed config file:

- the new version is written alongside the old one as `file.jinn-new`,
- the old file is preserved as `file.bak`,
- the user chooses: keep mine, use new, or open a diff.

The default is always **keep mine**.
