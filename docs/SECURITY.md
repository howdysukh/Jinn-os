# Security policy

## Package input

- Debian package names are validated against a strict allowlist grammar.
- Package names are never interpolated into shell commands.
- All apt operations use argument lists and `shell=False`.

## Other-desktop cleanup

- Jinn never formats, mounts, wipes or resizes disks and never installs an OS.
- Only an allowlisted set of foreign desktop packages and config paths is considered.
- Cleanup is opt-in and backs up user config before removing it.
- Package purges use argv lists, never `autoremove`, and only happen with explicit consent.

## Updates

- GitHub Releases only.
- Checksums are verified before applying assets.
- No remote code is executed from release notes or untrusted metadata.
- User-installed packages and user-edited files are never silently removed.

## Reporting issues

Open a GitHub issue with:

- Debian version,
- installer log from `~/.local/state/jinn-os/install.log`,
- exact steps to reproduce,
- whether running from installed Debian or live media.

Do not paste secrets, SSH keys or browser data.
