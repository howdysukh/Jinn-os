# Portable home token contract

Bundled dotfiles must not contain absolute paths such as a fixed developer
home. Use the token `{{JINN_HOME}}` instead.

The installer renders the token during installation:

- systemd units (`.service`, `.timer`, `.socket`, `.target`, `.path`, etc.):
  `{{JINN_HOME}}` becomes `%h`, for example
  `Environment=XAUTHORITY=%h/.Xauthority` and
  `ExecStart=%h/.local/bin/desktop-shell-ui`;
- all other text files, including `.desktop` launchers and copied dotfiles:
  `{{JINN_HOME}}` becomes the actual target user's home directory.

Symlinks are preserved. A token inside a symlink target is rewritten in place,
but the symlink is never followed or flattened into a regular file. Binary
files are left untouched.

The generated `~/.local/share/applications/chromium.desktop` uses the rendered
home path in its `Exec=` line. The updater applies the same rendering rules to
release payload files it installs.
