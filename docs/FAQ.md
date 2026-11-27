# FAQ

## Is Jinn OS a Linux distribution?

Not yet. Today it is a dotfiles distribution plus a GTK installer for Debian 13. A bootable ISO may come later.

## Does the installer wipe my disk?

No, not in normal mode. Disk tools are in Advanced only and need a red warning line to be ticked. See [DISK_SAFETY.md](DISK_SAFETY.md).

## Why Firefox ESR by default?

It was the selected default in the locked installer requirements. Chromium remains available as an optional checkbox for passkeys and compatibility.

## Can I use Niri?

It appears under Advanced Options in v1, but Debian 13 does not package it. Jinn will show a clear note and skip it rather than fail the whole install. The standard desktop remains X11/i3.

## Can I install arbitrary packages?

Yes. Enter a Debian package name in the installer. Jinn validates it with `apt-cache`, shows the description and dependencies, then installs it after confirmation.

## Will updates overwrite my dotfile edits?

No. Jinn backs up edited files, writes new versions beside them and defaults to keeping your version. See [UPDATER.md](UPDATER.md).

## Can I publish my own theme?

Yes. Use the [theme format](../themes/THEME_FORMAT.md), publish it in your own GitHub repo and users can install it with `jinn theme install <url>`.
