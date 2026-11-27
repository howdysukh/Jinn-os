# Security policy

## Package input

- Debian package names are validated against a strict allowlist grammar.
- Package names are never interpolated into shell commands.
- All apt operations use argument lists and `shell=False`.

## Disk input

- Device paths must come from detected `lsblk` output, not free-form user strings.
- Destructive operations require a clear red acknowledgement and an optional action preview.
- The running root device is protected unless running from live media.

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
