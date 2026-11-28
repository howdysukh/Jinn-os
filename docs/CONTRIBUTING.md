# Contributing

Jinn OS is GPL-3.0 and open source. Contributions are welcome.

---

## Areas

- Package manifests in `packages/`
- Installer UX in `installer/`
- Dotfiles in `dotfiles/`
- Built-in themes in `themes/`
- Documentation in `docs/`

Community themes do **not** need to be merged here. Publish your own repository using [the theme format](../themes/THEME_FORMAT.md) and users can install it with:

```bash
jinn theme install <url>
```

---

## Pull request checklist

- No hardware codenames or device model names anywhere.
- No secrets, SSH keys, browser profiles or personal data.
- Package names are data only; never shell-evaluated.
- Foreign-desktop cleanup stays opt-in, allowlisted, backed up, and never calls `autoremove`.
- Updated docs for user-visible changes.
- `python3 -m py_compile` and `bash -n` pass.

---

## Commit style

Use short imperative subjects:

```text
Add firmware prompt to installer
Refine Rofi theme picker
Document theme manifest
```
