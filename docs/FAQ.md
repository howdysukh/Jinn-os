# FAQ

## Is Jinn OS a Linux distribution?

Not yet. Today it is a dotfiles/shell layer plus a GTK or terminal installer for
Debian 13. A bootable ISO may come later. We recommend installing Debian on
bare metal first, then running Jinn; no OS is installed by Jinn.

## Does the installer wipe my disk?

No. Jinn never formats, resizes or mounts disks and never installs a base
system. It only installs Debian packages, places dotfiles and registers a login
session.

## Why Firefox ESR by default?

Firefox ESR was the selected default. Chromium remains available as an optional
checkbox for passkeys and compatibility.

## Can I use Niri?

Not in this version. Jinn ships the X11/i3 shell only. Niri is not packaged in
Debian 13, so the old Advanced option was removed to keep the install focused
on the desktop that is actually supported.

## Can I install arbitrary packages?

Yes. Enter a Debian package name in the installer. Jinn validates it with
`apt-cache`, shows the description and dependencies, then installs it after
confirmation.

## Why does the login menu still show XFCE and i3?

It shouldn't after a fresh install. The installer points LightDM at a private
sessions directory containing only `jinn.desktop`, sets `user-session=jinn`,
and moves distro session files to `/var/lib/jinn-os/disabled-sessions`.
If you installed an older revision or skipped the privileged step, run:

```bash
sudo -v
./scripts/repair.sh
```

Then log out and back in. `./uninstall.sh` restores the previous session.

## What if another desktop such as XFCE is already installed?

Advanced detects it. Removal is opt-in: Jinn backs up the identified user
configuration and, if you confirm, purges only an allowlisted set of desktop
meta packages (without `autoremove`). Packages Jinn itself needs, such as
`nm-applet`, PCManFM, LightDM, Polybar support, fonts and the GIR/DBus packages,
are kept.
