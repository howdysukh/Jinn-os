"""Install Jinn OS user files, launchers, services, and the login session.

User files live under ``$HOME/.config``, ``$HOME/.local``, and ``$HOME/.cache``.
Two small system files are added for the display manager: a session script and
``/usr/share/xsessions/jinn.desktop``. Both are marked as Jinn-managed and are
never installed over a file that is not ours. The hash manifest lets the
updater recognize user-edited files.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Mapping

from . import packages as pkgmod
from .paths import (
    bin_dir,
    config_dir,
    data_dir,
    home,
    repo_root,
    state_dir,
    systemd_user_dir,
)
from .system import atomic_write, log, run
from .tokens import HOME_TOKEN, render_text, rewrite_tree

LogFn = Callable[[str], None]

JINN_UPDATE_LAUNCHER = """#!/usr/bin/env python3
\"\"\"Launcher for the Jinn OS updater.\"\"\"
import os
import sys
from pathlib import Path

config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "jinn-os" / "root.path"
root = os.environ.get("JINN_ROOT")
if not root and config.is_file():
    root = config.read_text(encoding="utf-8").strip()
if not root:
    root = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, root)
from updater.cli import main

raise SystemExit(main(sys.argv[1:]))
"""

DARK_MODE_WRAPPER = """#!/usr/bin/env bash
# Jinn OS dark-mode toggle. Delegates to the bundled desktop command so GTK,
# XFCE, GNOME-style apps and Chromium all follow the same state file.
set -euo pipefail
exec "$HOME/.local/bin/darkmode" "${1:-toggle}"
"""

CHROMIUM_WRAPPER = """#!/usr/bin/env bash
# Jinn OS Chromium launcher, tuned for low-power machines.
# Flags are passed directly because Debian's launcher resets CHROMIUM_FLAGS.
set -euo pipefail
flags=(
  --process-per-site
  --disable-gpu-rasterization
  --disable-background-networking
  --disable-domain-reliability
  --disable-sync
  --disable-features=Translate,OptimizationHints,InterestFeedContentSuggestions
  --no-first-run
)
state="$HOME/.config/desktop/dark-mode"
if [[ ! -f "$state" ]] || grep -qx 'on' "$state"; then
  flags+=(--force-dark-mode)
fi
exec /usr/bin/chromium "${flags[@]}" "$@"
"""

OVERLAY_WRAPPER = """#!/usr/bin/env bash
# Start the Jinn OS overlay state service from the installed repository.
set -euo pipefail
root_file="${XDG_CONFIG_HOME:-$HOME/.config}/jinn-os/root.path"
root="${JINN_ROOT:-}"
if [[ -z "$root" && -f "$root_file" ]]; then
  root="$(<"$root_file")"
fi
export PYTHONPATH="${root:-$HOME/.local/share/jinn-os/root}${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m installer.overlay_service
"""

CHROMIUM_DESKTOP = """[Desktop Entry]
Type=Application
Version=1.0
Name=Chromium
GenericName=Web Browser
Comment=Chromium with Jinn OS tuning
Exec={{JINN_HOME}}/.local/bin/jinn-chromium %U
TryExec=/usr/bin/chromium
Icon=chromium
Terminal=false
MimeType=text/html;text/xml;application/xhtml+xml;x-scheme-handler/http;x-scheme-handler/https;
Categories=Network;WebBrowser;
StartupNotify=true
"""

JINN_SESSION_SCRIPT = """#!/bin/sh
# Managed by Jinn OS. Starts the logged-in user's Jinn desktop.
if [ ! -r "$HOME/.xinitrc" ]; then
  echo "Jinn OS: $HOME/.xinitrc is missing. Run the Jinn installer as this user." >&2
  exit 1
fi
exec /bin/sh "$HOME/.xinitrc"
"""

JINN_SESSION_DESKTOP = """[Desktop Entry]
# Managed by Jinn OS
Type=Application
Version=1.0
Name=Jinn OS
Comment=Jinn desktop for Debian 13
Exec=/usr/local/bin/jinn-session
TryExec=/usr/local/bin/jinn-session
DesktopNames=i3
"""


def _emit(message: str, log_fn: LogFn | None) -> None:
    log(message)
    if log_fn:
        log_fn(message)


def _privileged_prefix() -> list[str]:
    return [] if os.geteuid() == 0 else ["sudo", "-n"]


def _install_system_file(
    destination: Path, content: str, mode: int, log_fn: LogFn | None
) -> None:
    """Install one Jinn-managed system file without overwriting foreign files."""
    marker = "# Managed by Jinn OS"
    if destination.is_file():
        try:
            current = destination.read_text(encoding="utf-8")
        except OSError as exc:
            _emit(f"SKIP: cannot read {destination}: {exc}", log_fn)
            return
        if marker not in current:
            _emit(f"SKIP: {destination} is not managed by Jinn OS", log_fn)
            return
        if current == content:
            _emit(f"Unchanged: {destination}", log_fn)
            return

    temporary = Path("/tmp") / f"jinn-system-{destination.name}-{os.getpid()}.tmp"
    temporary.write_text(content, encoding="utf-8")
    os.chmod(temporary, mode)
    argv = [
        *_privileged_prefix(),
        "install",
        "-D",
        "-m",
        f"{mode:o}",
        str(temporary),
        str(destination),
    ]
    try:
        result = run(argv, check=False, timeout=30)
        if result.returncode != 0:
            _emit(f"SKIP: could not install {destination}: sudo was unavailable", log_fn)
        else:
            _emit(f"Installed {destination}", log_fn)
    finally:
        temporary.unlink(missing_ok=True)


def install_session_files(*, dry_run: bool = False, log_fn: LogFn | None = None) -> None:
    """Register the Jinn desktop with the display manager."""
    targets = (
        (Path("/usr/local/bin/jinn-session"), JINN_SESSION_SCRIPT, 0o755),
        (Path("/usr/share/xsessions/jinn.desktop"), JINN_SESSION_DESKTOP, 0o644),
    )
    for destination, content, mode in targets:
        if dry_run:
            _emit(f"DRY RUN: would install session file {destination}", log_fn)
            continue
        _install_system_file(destination, content, mode, log_fn)


def _write_script(name: str, content: str, dry_run: bool, log_fn: LogFn | None) -> Path:
    path = bin_dir() / name
    if dry_run:
        _emit(f"DRY RUN: would write launcher {path}", log_fn)
        return path
    atomic_write(path, render_text(content, path), mode=0o755)
    _emit(f"Wrote launcher {path}", log_fn)
    return path


def _backup_directory(path: Path) -> Path:
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    backup = state_dir() / "backups" / stamp / path.name
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(backup))
    return backup


def _backup_existing(path: Path, stamp: str) -> Path:
    """Back up a destination file or symlink before replacing it."""
    relative = path.relative_to(home())
    backup = state_dir() / "backups" / stamp / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        os.symlink(os.readlink(path), backup)
    elif path.is_dir():
        shutil.copytree(path, backup, symlinks=True)
    else:
        shutil.copy2(path, backup)
    return backup


def install_dotfiles(*, dry_run: bool = False, log_fn: LogFn | None = None) -> list[Path]:
    """Copy the bundled dotfiles tree into the target user's home.

    Existing files are backed up before replacement; user data outside the
    bundled tree is never touched. Symlinks stay symlinks and portable home
    tokens are rendered per destination file.
    """
    source = repo_root() / "dotfiles"
    if not source.is_dir():
        _emit(f"SKIP: bundled dotfiles not found at {source}", log_fn)
        return []

    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    managed: list[Path] = []
    entries = sorted(source.rglob("*"), key=lambda p: len(p.parts))

    for item in entries:
        relative = item.relative_to(source)
        if relative.parts[0] in {"MANIFEST.md"} or "__pycache__" in relative.parts:
            continue
        destination = home() / relative

        if item.is_dir() and not item.is_symlink():
            if not dry_run:
                destination.mkdir(parents=True, exist_ok=True)
            continue

        if item.is_symlink():
            target = render_text(os.readlink(item), destination)
            if dry_run:
                _emit(f"DRY RUN: would link {destination} -> {target}", log_fn)
            else:
                if destination.is_symlink() or destination.exists():
                    backup = _backup_existing(destination, stamp)
                    _emit(f"Backed up {destination} to {backup}", log_fn)
                    if destination.is_dir() and not destination.is_symlink():
                        shutil.rmtree(destination)
                    else:
                        destination.unlink()
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(target, destination)
            managed.append(destination)
            continue

        if not item.is_file():
            continue

        try:
            content = item.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = None

        if dry_run:
            _emit(f"DRY RUN: would write {destination}", log_fn)
        else:
            if destination.is_symlink() or destination.exists():
                backup = _backup_existing(destination, stamp)
                _emit(f"Backed up {destination} to {backup}", log_fn)
                if destination.is_dir() and not destination.is_symlink():
                    shutil.rmtree(destination)
                else:
                    destination.unlink()
            destination.parent.mkdir(parents=True, exist_ok=True)
            if content is None:
                shutil.copy2(item, destination)
            else:
                atomic_write(
                    destination,
                    render_text(content, destination),
                    mode=item.stat().st_mode & 0o777,
                )
        managed.append(destination)

    _emit(f"Installed bundled dotfiles from {source} ({len(managed)} paths)", log_fn)
    return managed


def _copy_component(source: Path, destination: Path, dry_run: bool, log_fn: LogFn | None) -> None:
    if not source.is_dir():
        _emit(f"SKIP: component source is not present: {source}", log_fn)
        return
    if dry_run:
        _emit(f"DRY RUN: would copy component {source} -> {destination}", log_fn)
        return
    if destination.exists():
        backup = _backup_directory(destination)
        _emit(f"Backed up existing component to {backup}", log_fn)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # symlinks=True keeps dotfile symlinks as symlinks instead of flattening
    # them into regular files. Token rendering happens after the copy.
    shutil.copytree(source, destination, symlinks=True)
    changed = rewrite_tree(destination, log_fn)
    _emit(f"Installed component {destination} (rendered {changed} token(s))", log_fn)


def _install_desktop_file(
    name: str,
    template: str,
    *,
    dry_run: bool,
    log_fn: LogFn | None,
) -> Path:
    """Write a .desktop launcher with the target home path substituted."""
    destination = home() / ".local" / "share" / "applications" / name
    rendered = render_text(template, destination)
    if HOME_TOKEN in rendered:
        raise RuntimeError(f"Unrendered home token in {destination}")
    if dry_run:
        _emit(f"DRY RUN: would write desktop entry {destination}", log_fn)
        return destination
    atomic_write(destination, rendered, mode=0o644)
    _emit(f"Wrote desktop entry {destination}", log_fn)
    return destination


def _record_manifest(paths: Iterable[Path], dry_run: bool, log_fn: LogFn | None) -> Path:
    """Record hashes of installer-managed files for the updater."""
    manifest = state_dir() / "installed-files.sha256"
    if dry_run:
        _emit(f"DRY RUN: would write hash manifest {manifest}", log_fn)
        return manifest
    lines: list[str] = []
    root = home()
    seen: set[Path] = set()
    for path in paths:
        for candidate in ([path] if path.is_file() else path.rglob("*")):
            if candidate.is_symlink() or not candidate.is_file() or candidate in seen:
                continue
            seen.add(candidate)
            digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
            try:
                relative = candidate.resolve().relative_to(root)
            except ValueError:
                relative = candidate
            lines.append(f"{relative.as_posix()}\t{digest}")
    atomic_write(manifest, "\n".join(sorted(lines)) + "\n")
    _emit(f"Recorded {len(lines)} managed files in {manifest}", log_fn)
    return manifest


def _enable_user_units(dry_run: bool, log_fn: LogFn | None) -> None:
    if dry_run:
        _emit("DRY RUN: would reload user systemd and enable Jinn OS units.", log_fn)
        return
    if not shutil.which("systemctl") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        _emit("User systemd bus unavailable; units were installed but not enabled.", log_fn)
        return
    commands = (
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", "jinn-update.timer"],
        ["systemctl", "--user", "enable", "--now", "jinn-overlay.service"],
    )
    for argv in commands:
        _emit(f"Running: {' '.join(argv)}", log_fn)
        result = run(argv, check=False, timeout=30)
        if result.returncode != 0:
            _emit(f"NOTE: {' '.join(argv)} returned {result.returncode}", log_fn)


def install_user_files(
    *,
    dry_run: bool = False,
    include_chromium: bool = False,
    manifests: Mapping[str, pkgmod.Manifest] | None = None,
    log_fn: LogFn | None = None,
) -> None:
    """Install all per-user Jinn OS files. Safe in dry-run mode."""
    from .paths import ensure_dirs

    ensure_dirs()
    root = repo_root()
    managed: list[Path] = []

    managed.extend(install_dotfiles(dry_run=dry_run, log_fn=log_fn))

    if dry_run:
        _emit(f"DRY RUN: would record repository root in {config_dir() / 'root.path'}", log_fn)
    else:
        atomic_write(config_dir() / "root.path", str(root) + "\n")
        managed.append(config_dir() / "root.path")

    updater_source = root / "updater" / "config.yml"
    updater_config = config_dir() / "updater.yml"
    if updater_source.is_file():
        if dry_run:
            _emit(f"DRY RUN: would ensure {updater_config}", log_fn)
        elif not updater_config.exists():
            atomic_write(
                updater_config,
                render_text(updater_source.read_text(encoding="utf-8"), updater_config),
            )
            _emit(f"Created {updater_config}", log_fn)
        managed.append(updater_config)

    theme_state = config_dir() / "current-theme"
    if dry_run:
        _emit(f"DRY RUN: would ensure {theme_state}", log_fn)
    elif not theme_state.exists():
        atomic_write(theme_state, "default\n")
    managed.append(theme_state)

    scripts: list[tuple[str, str]] = [
        ("jinn-update", JINN_UPDATE_LAUNCHER),
        ("jinn-dark-mode", DARK_MODE_WRAPPER),
        ("jinn-overlay", OVERLAY_WRAPPER),
    ]
    if include_chromium:
        scripts.append(("jinn-chromium", CHROMIUM_WRAPPER))
    for name, content in scripts:
        managed.append(_write_script(name, content, dry_run, log_fn))

    if include_chromium:
        managed.append(
            _install_desktop_file(
                "chromium.desktop",
                CHROMIUM_DESKTOP,
                dry_run=dry_run,
                log_fn=log_fn,
            )
        )

    launcher_source = root / "jinn"
    if launcher_source.is_file():
        launcher_dest = bin_dir() / "jinn"
        if dry_run:
            _emit(f"DRY RUN: would install launcher {launcher_dest}", log_fn)
        else:
            atomic_write(
                launcher_dest,
                render_text(launcher_source.read_text(encoding="utf-8"), launcher_dest),
                mode=0o755,
            )
            _emit(f"Installed launcher {launcher_dest}", log_fn)
        managed.append(launcher_dest)

    unit_sources = [
        root / "updater" / "systemd" / "jinn-update.service",
        root / "updater" / "systemd" / "jinn-update.timer",
        root / "installer" / "systemd" / "jinn-overlay.service",
    ]
    for source in unit_sources:
        destination = systemd_user_dir() / source.name
        if not source.is_file():
            _emit(f"SKIP: missing unit {source}", log_fn)
            continue
        if dry_run:
            _emit(f"DRY RUN: would install unit {destination}", log_fn)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(destination, render_text(source.read_text(encoding="utf-8"), destination))
            _emit(f"Installed unit {destination}", log_fn)
        managed.append(destination)

    if manifests:
        for manifest in manifests.values():
            for component in manifest.components:
                name = str(component.get("name", ""))
                source_value = str(component.get("source", ""))
                if not name or not source_value:
                    continue
                source = root / source_value
                if name == "themes":
                    destination = data_dir() / "themes"
                else:
                    destination = data_dir() / "components" / name
                _copy_component(source, destination, dry_run, log_fn)
                managed.append(destination)

    install_session_files(dry_run=dry_run, log_fn=log_fn)
    _record_manifest(managed, dry_run, log_fn)
    _enable_user_units(dry_run, log_fn)
