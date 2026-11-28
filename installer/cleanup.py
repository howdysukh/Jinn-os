"""Remove other desktop environments from a Debian system.

Jinn OS is a dotfiles/shell layer: it never installs an operating system and
never touches disks. If a machine already has another desktop, this module
removes its user configuration and (with consent) its packaged meta packages
so the Jinn shell is the only experience. Login-session files are handled by
:mod:`installer.files`, which points LightDM at a Jinn-only session directory.

Every external command is an argv list run with ``shell=False``. Only a fixed
allowlist of well-known desktop packages and config directories is considered.
"""

from __future__ import annotations

import configparser
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import paths
from .packages import is_valid_debian_package
from .system import CommandError, log, run

LogFn = Callable[[str], None]

# Debian meta/session packages that may safely be purged without ``autoremove``.
# Display managers other than LightDM are included because Jinn uses LightDM.
# xfce4-settings is deliberately absent: Jinn uses it as the generic settings
# manager behind Start > Settings, not as part of an XFCE session.
DESKTOP_PACKAGES: dict[str, str] = {
    "xfce4": "XFCE",
    "xfce4-desktop": "XFCE",
    "xfce4-goodies": "XFCE",
    "xfce4-terminal": "XFCE",
    "gnome": "GNOME",
    "gnome-shell": "GNOME",
    "gnome-session": "GNOME",
    "gdm3": "GNOME display manager",
    "kde-plasma-desktop": "KDE Plasma",
    "plasma-desktop": "KDE Plasma",
    "sddm": "KDE display manager",
    "cinnamon": "Cinnamon",
    "mate-desktop-environment": "MATE",
    "lxde": "LXDE",
    "lxde-core": "LXDE",
    "lxqt": "LXQt",
    "budgie-desktop": "Budgie",
    "ukui": "UKUI",
    "enlightenment": "Enlightenment",
}

# User configuration left behind by other desktops (relative to $HOME).
CONFIG_DIRS: dict[str, str] = {
    ".config/xfce4": "XFCE",
    ".config/Thunar": "XFCE",
    ".config/gnome-session": "GNOME",
    ".config/gnome-shell": "GNOME",
    ".config/plasma-workspace": "KDE Plasma",
    ".config/kdeglobals": "KDE Plasma",
    ".config/cinnamon": "Cinnamon",
    ".config/mate": "MATE",
    ".config/lxqt": "LXQt",
    ".config/lxpanel": "LXDE",
    ".config/budgie": "Budgie",
    ".config/deepin": "Deepin",
}

# Tokens in an autostart Exec line that mark it as another desktop's helper.
FOREIGN_AUTOSTART_TOKENS = (
    "xfce4-",
    "xfsettingsd",
    "thunar",
    "gnome-shell",
    "gnome-session",
    "gnome-settings-daemon",
    "plasma",
    "kde-",
    "cinnamon",
    "mate-",
    "lxqt",
    "lxpanel",
    "budgie",
)

APT_ENV = {
    "DEBIAN_FRONTEND": "noninteractive",
    "DEBIAN_PRIORITY": "critical",
    "APT_LISTCHANGES_FRONTEND": "none",
}


@dataclass
class ForeignDesktop:
    """What another desktop environment has left on this machine."""

    packages: list[str] = field(default_factory=list)
    config_dirs: list[Path] = field(default_factory=list)
    autostart_files: list[Path] = field(default_factory=list)

    def any(self) -> bool:
        return bool(self.packages or self.config_dirs or self.autostart_files)

    def display_lines(self) -> list[str]:
        """Short, user-readable lines for the installer UI."""
        lines: list[str] = []
        if self.packages:
            names = ", ".join(
                f"{name} ({DESKTOP_PACKAGES.get(name, 'desktop')})" for name in self.packages
            )
            lines.append(f"Packages: {names}")
        if self.config_dirs:
            dirs = ", ".join("~/" + path.as_posix() for path in self.config_dirs)
            lines.append(f"Configuration: {dirs}")
        if self.autostart_files:
            entries = ", ".join(path.name for path in self.autostart_files)
            lines.append(f"Autostart: {entries}")
        return lines


def _emit(message: str, log_fn: LogFn | None) -> None:
    log(message)
    if log_fn:
        log_fn(message)


def _installed_packages() -> list[str]:
    """Return only allowlisted desktop packages that dpkg says are installed."""
    try:
        result = run(
            ["dpkg-query", "-W", "-f=${db:Status-Status} ${binary:Package}\\n"],
            check=False,
            timeout=30,
        )
    except (CommandError, OSError) as exc:
        log(f"Could not query installed desktop packages: {exc}")
        return []
    found: set[str] = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "installed" and parts[1] in DESKTOP_PACKAGES:
            found.add(parts[1])
    return sorted(found)


def _foreign_autostart(path: Path) -> bool:
    """True when an autostart entry launches another desktop's helper."""
    try:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string(path.read_text(encoding="utf-8", errors="replace"))
        command = parser.get("Desktop Entry", "Exec", fallback="").lower()
    except (OSError, configparser.Error):
        return False
    return any(token in command for token in FOREIGN_AUTOSTART_TOKENS)


def detect() -> ForeignDesktop:
    """Find other desktops without changing anything."""
    home = paths.home()
    config_dirs = [
        Path(relative)
        for relative in CONFIG_DIRS
        if (home / relative).exists()
    ]
    autostart = sorted(
        path
        for path in (home / ".config" / "autostart").glob("*.desktop")
        if path.is_file() and _foreign_autostart(path)
    ) if (home / ".config" / "autostart").is_dir() else []
    return ForeignDesktop(
        packages=_installed_packages(),
        config_dirs=config_dirs,
        autostart_files=autostart,
    )


def _privileged(argv: list[str]) -> list[str]:
    """Prefix a command with cached passwordless sudo when not already root."""
    if os.geteuid() == 0:
        return argv
    assignments = [f"{key}={value}" for key, value in APT_ENV.items()]
    return ["sudo", "-n", "env", *assignments, *argv]


def clean(
    found: ForeignDesktop,
    *,
    remove_packages: bool = True,
    dry_run: bool = False,
    log_fn: LogFn | None = None,
) -> None:
    """Back up and remove the detected leftovers. Never calls ``autoremove``."""
    if not found.any():
        _emit("No other desktop environment to remove.", log_fn)
        return

    home = paths.home()
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    backup_root = paths.state_dir() / "backups" / stamp / "foreign-desktop"

    for relative in found.config_dirs:
        source = home / relative
        target = backup_root / relative
        _emit(f"DRY RUN: would back up and remove ~/{relative.as_posix()}" if dry_run
              else f"Removing other desktop configuration ~/{relative.as_posix()}", log_fn)
        if dry_run or not source.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            shutil.copy2(source, target, follow_symlinks=False)
            source.unlink()
        elif source.is_dir():
            shutil.copytree(source, target, symlinks=True)
            shutil.rmtree(source)
        else:
            shutil.copy2(source, target)
            source.unlink()

    for path in found.autostart_files:
        target = backup_root / ".config" / "autostart" / path.name
        _emit(f"DRY RUN: would remove autostart entry {path.name}" if dry_run
              else f"Removing autostart entry {path.name}", log_fn)
        if dry_run or not path.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        path.unlink()

    if remove_packages and found.packages:
        names = [name for name in found.packages if is_valid_debian_package(name)]
        argv = _privileged(["apt-get", "purge", "-y", "--", *names])
        if dry_run:
            _emit(f"DRY RUN: would purge {', '.join(names)} (no autoremove)", log_fn)
        else:
            _emit(f"Purging other desktop packages: {', '.join(names)}", log_fn)
            result = run(argv, check=True, timeout=1800, env=APT_ENV)
            output = ((result.stdout or "") + (result.stderr or "")).strip()
            if output:
                _emit(output, log_fn)
    elif found.packages:
        _emit("Other desktop packages left installed by user choice.", log_fn)

    if not dry_run:
        _emit(f"Backups of removed files are in {backup_root}", log_fn)
