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
import re
import shutil
import tarfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Mapping

from . import packages as pkgmod
from .paths import (
    bin_dir,
    config_dir,
    data_dir,
    home,
    no_write_logging,
    repo_root,
    state_dir,
    systemd_user_dir,
)
from .system import atomic_write, log, run
from .tokens import HOME_TOKEN, render_text, rewrite_tree

LogFn = Callable[[str], None]

JINN_UPDATE_LAUNCHER = """#!/usr/bin/env python3
\"\"\"Launcher for the Jinn OS updater.

Prefer the self-contained updater bundle under ~/.local/share/jinn-os so a
release can refresh the updater itself. JINN_ROOT still forces a repo checkout.
\"\"\"
import os
import sys
from pathlib import Path

bundle = Path.home() / ".local" / "share" / "jinn-os"
config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "jinn-os" / "root.path"
repo = os.environ.get("JINN_ROOT")
if not repo and config.is_file():
    repo = config.read_text(encoding="utf-8").strip()

if repo and (Path(repo) / "updater" / "cli.py").is_file():
    root = repo
elif (bundle / "updater" / "cli.py").is_file():
    root = str(bundle)
elif repo:
    root = repo
else:
    root = str(Path(__file__).resolve().parent.parent)

sys.path.insert(0, root)
from updater.cli import main

raise SystemExit(main(sys.argv[1:]))
"""

DARK_MODE_WRAPPER = """#!/usr/bin/env bash
# Jinn OS dark-mode toggle. Delegates to the bundled desktop command so GTK,
# GNOME-style apps and Chromium all follow the same state file.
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

JINN_SESSION_NAME = "jinn"
JINN_SESSIONS_DIR = Path("/usr/local/share/jinn-os/sessions")
LIGHTDM_DROPIN = Path("/etc/lightdm/lightdm.conf.d/50-jinn-os.conf")
NM_DROPIN = Path("/etc/NetworkManager/conf.d/50-jinn-network.conf")
NM_DROPIN_CONTENT = """# Managed by Jinn OS
# Debian's ifupdown plugin leaves interfaces listed in /etc/network/interfaces
# unmanaged by default. Jinn owns Wi-Fi, so let NetworkManager manage it.
[ifupdown]
managed=true
"""
LIGHTDM_DROPIN_CONTENT = """# Managed by Jinn OS
# Show one login session only: the riced Jinn desktop.
[LightDM]
sessions-directory=/usr/local/share/jinn-os/sessions

[Seat:*]
user-session=jinn
autologin-session=jinn
"""
PREVIOUS_SESSION_FILE = "previous-session"
DISABLED_SESSIONS_DIR = Path("/var/lib/jinn-os/disabled-sessions")
FOREIGN_SESSIONS = (
    Path("/usr/share/xsessions/xfce.desktop"),
    Path("/usr/share/xsessions/xfce-wayland.desktop"),
    Path("/usr/share/xsessions/i3.desktop"),
    Path("/usr/share/xsessions/i3-with-shmlog.desktop"),
    Path("/usr/share/xsessions/lightdm-xsession.desktop"),
    Path("/usr/share/wayland-sessions/xfce-wayland.desktop"),
)


def _emit(message: str, log_fn: LogFn | None) -> None:
    log(message)
    if log_fn:
        log_fn(message)


def _privileged_prefix() -> list[str]:
    return [] if os.geteuid() == 0 else ["sudo", "-n"]


def _install_system_file(
    destination: Path, content: str, mode: int, log_fn: LogFn | None
) -> bool:
    """Install one Jinn-managed system file without overwriting foreign files.

    Returns True when the desired file is present (either newly installed or
    already identical), so callers can avoid disabling other login sessions
    unless the Jinn session is actually ready.
    """
    marker = "# Managed by Jinn OS"
    if destination.is_file():
        try:
            current = destination.read_text(encoding="utf-8")
        except OSError as exc:
            _emit(f"SKIP: cannot read {destination}: {exc}", log_fn)
            return False
        if marker not in current:
            _emit(f"SKIP: {destination} is not managed by Jinn OS", log_fn)
            return False
        if current == content:
            _emit(f"Unchanged: {destination}", log_fn)
            return True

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
            return False
        _emit(f"Installed {destination}", log_fn)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def install_session_files(*, dry_run: bool = False, log_fn: LogFn | None = None) -> None:
    """Register Jinn OS and make it the only session at the login screen.

    LightDM is pointed at a private sessions directory that contains just
    ``jinn.desktop``. Distribution entries such as XFCE and i3 stay on disk
    (so package upgrades and uninstalls remain safe) but are no longer shown
    in the session menu. ``user-session`` provides the same default for users
    without a ``.dmrc``.
    """
    targets = (
        (Path("/usr/local/bin/jinn-session"), JINN_SESSION_SCRIPT, 0o755),
        (Path("/usr/share/xsessions/jinn.desktop"), JINN_SESSION_DESKTOP, 0o644),
        (JINN_SESSIONS_DIR / "jinn.desktop", JINN_SESSION_DESKTOP, 0o644),
        # Install the drop-in last: if any earlier file fails, the user keeps
        # the old login menu instead of being left with no visible session.
        (LIGHTDM_DROPIN, LIGHTDM_DROPIN_CONTENT, 0o644),
    )
    installed_all = True
    for destination, content, mode in targets:
        if dry_run:
            _emit(f"DRY RUN: would install session file {destination}", log_fn)
            continue
        installed_all = (
            _install_system_file(destination, content, mode, log_fn) and installed_all
        )
    if not installed_all:
        _emit(
            "SKIP: hiding other sessions because the Jinn session is not ready; "
            "run scripts/repair.sh with sudo once permissions are available.",
            log_fn,
        )
        return
    disable_foreign_sessions(dry_run=dry_run, log_fn=log_fn)


def enable_network_manager(*, dry_run: bool = False, log_fn: LogFn | None = None) -> None:
    """Let NetworkManager control Wi-Fi instead of Debian's ifupdown plugin."""
    if dry_run:
        _emit(f"DRY RUN: would install {NM_DROPIN}", log_fn)
        return
    before = None
    if NM_DROPIN.is_file():
        try:
            before = NM_DROPIN.read_text(encoding="utf-8")
        except OSError:
            before = None
    _install_system_file(NM_DROPIN, NM_DROPIN_CONTENT, 0o644, log_fn)
    after = NM_DROPIN.read_text(encoding="utf-8") if NM_DROPIN.is_file() else None
    if after != before:
        prefix = _privileged_prefix()
        try:
            result = run(
                [*prefix, "systemctl", "restart", "NetworkManager"],
                check=False,
                timeout=30,
            )
        except OSError as exc:
            _emit(f"SKIP: could not restart NetworkManager: {exc}", log_fn)
        else:
            if result.returncode == 0:
                _emit("Restarted NetworkManager so Wi-Fi is managed.", log_fn)
            else:
                _emit("SKIP: could not restart NetworkManager (sudo unavailable)", log_fn)


def disable_foreign_sessions(*, dry_run: bool = False, log_fn: LogFn | None = None) -> None:
    """Move distro session entries aside so only Jinn OS remains.

    The files are kept in ``/var/lib/jinn-os/disabled-sessions`` and restored
    by the uninstaller; nothing is permanently deleted.
    """
    prefix = _privileged_prefix()
    for source in FOREIGN_SESSIONS:
        if not source.is_file():
            continue
        destination = DISABLED_SESSIONS_DIR / f"{source.parent.name}-{source.name}"
        if dry_run:
            _emit(f"DRY RUN: would disable session {source}", log_fn)
            continue
        for argv in (
            [*prefix, "install", "-d", "-m", "755", str(DISABLED_SESSIONS_DIR)],
            [*prefix, "mv", "-f", str(source), str(destination)],
        ):
            try:
                result = run(argv, check=False, timeout=30)
            except OSError as exc:
                _emit(f"SKIP: could not disable {source}: {exc}", log_fn)
                break
            if result.returncode != 0:
                _emit(f"SKIP: could not disable {source} (sudo unavailable)", log_fn)
                break
        else:
            _emit(f"Disabled session {source} -> {destination}", log_fn)


def _session_from_dmrc(text: str) -> str:
    """Return the Session value from a ``.dmrc`` file, if present."""
    in_desktop = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_desktop = stripped == "[Desktop]"
            continue
        if in_desktop and stripped.lower().startswith("session="):
            return stripped.split("=", 1)[1].strip()
    return ""


def _dmrc_with_jinn(text: str) -> str:
    """Set ``Session=jinn`` in a .dmrc while keeping all other settings."""
    lines = text.splitlines()
    result: list[str] = []
    in_desktop = False
    patched = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_desktop and not patched:
                result.append(f"Session={JINN_SESSION_NAME}")
                patched = True
            in_desktop = stripped == "[Desktop]"
            result.append(line)
            continue
        if in_desktop and stripped.lower().startswith("session="):
            result.append(f"Session={JINN_SESSION_NAME}")
            patched = True
            continue
        result.append(line)
    if in_desktop and not patched:
        result.append(f"Session={JINN_SESSION_NAME}")
        patched = True
    if not patched:
        if result and result[-1]:
            result.append("")
        result.extend(("[Desktop]", f"Session={JINN_SESSION_NAME}"))
    return "\n".join(result).rstrip() + "\n"


def set_default_session(*, dry_run: bool = False, log_fn: LogFn | None = None) -> None:
    """Point this user's login at Jinn OS via ``~/.dmrc``.

    The previous session is saved once so the uninstaller can put it back.
    """
    dmrc = home() / ".dmrc"
    previous_file = config_dir() / PREVIOUS_SESSION_FILE
    original = dmrc.read_text(encoding="utf-8") if dmrc.is_file() else ""
    updated = _dmrc_with_jinn(original)
    if original == updated and dmrc.is_file():
        _emit(f"Unchanged: {dmrc}", log_fn)
    elif dry_run:
        _emit(f"DRY RUN: would set Session={JINN_SESSION_NAME} in {dmrc}", log_fn)
    else:
        if dmrc.is_file():
            backup = _backup_existing(dmrc, datetime.now().astimezone().strftime("%Y%m%dT%H%M%S"))
            _emit(f"Backed up {dmrc} to {backup}", log_fn)
        atomic_write(dmrc, updated)
        _emit(f"Set default session to Jinn OS in {dmrc}", log_fn)

    previous = _session_from_dmrc(original)
    record = (
        previous
        if previous and previous.lower() != JINN_SESSION_NAME
        else "__none__"
    )
    marked = (
        previous_file.read_text(encoding="utf-8").strip()
        if previous_file.exists()
        else None
    )
    if dry_run:
        _emit(f"DRY RUN: would remember previous session in {previous_file}", log_fn)
    elif marked != record:
        previous_file.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(previous_file, record + "\n")
        if record == "__none__":
            _emit("Recorded that no foreign login session needs restoring.", log_fn)
        else:
            _emit(f"Remembered previous session '{previous}'", log_fn)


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

    Files that already match the bundled copy (after token rendering) are
    left alone. Existing files that differ are backed up before replacement;
    user data outside the bundled tree is never touched. Symlinks stay
    symlinks and portable home tokens are rendered per destination file.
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
            if destination.is_symlink() and os.readlink(destination) == target:
                managed.append(destination)
                continue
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

        rendered_bytes = (
            render_text(content, destination).encode("utf-8")
            if content is not None
            else item.read_bytes()
        )
        if (
            destination.is_file()
            and not destination.is_symlink()
            and destination.read_bytes() == rendered_bytes
        ):
            managed.append(destination)
            continue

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

    if dry_run:
        _emit(f"DRY RUN: would install bundled dotfiles from {source} ({len(managed)} paths)", log_fn)
    else:
        _emit(f"Installed bundled dotfiles from {source} ({len(managed)} paths)", log_fn)
    return managed


def _read_palette(path: Path) -> dict[str, str]:
    """Read the simple ``KEY="value"`` palette files used by desktop themes."""
    palette: dict[str, str] = {}
    pattern = re.compile(r'^([A-Z][A-Z0-9_]*)\s*=\s*["\']?([^"\'\s]+)["\']?\s*$')
    for line in path.read_text(encoding="utf-8").splitlines():
        match = pattern.match(line.strip())
        if match:
            palette[match.group(1)] = match.group(2)
    return palette


def render_i3_config(*, dry_run: bool = False, log_fn: LogFn | None = None) -> bool:
    """Render ``config.tmpl`` into the live i3 config for the active theme.

    The theme switcher normally does this at i3 startup, but i3 cannot start a
    rice config until one exists. Rendering it here breaks that chicken-and-egg
    problem so the bar, compositor, wallpaper and theme are present on the very
    first login.
    """
    theme_root = home() / ".local" / "share" / "desktop-themes"
    template = home() / ".config" / "i3" / "config.tmpl"
    destination = home() / ".config" / "i3" / "config"
    if not template.is_file():
        _emit(f"SKIP: no i3 template at {template}", log_fn)
        return False

    current = theme_root / "current"
    theme = current.read_text(encoding="utf-8").strip() if current.is_file() else "minimal-dark"
    palette_file = theme_root / "themes" / theme / "i3.conf"
    if not palette_file.is_file():
        theme = "minimal-dark"
        palette_file = theme_root / "themes" / theme / "i3.conf"
    if not palette_file.is_file():
        _emit(f"SKIP: no theme palette found for {theme}", log_fn)
        return False

    palette = _read_palette(palette_file)
    rendered = re.sub(
        r"__([A-Z][A-Z0-9_]*)__",
        lambda match: palette.get(match.group(1), match.group(0)),
        template.read_text(encoding="utf-8"),
    )
    rendered = render_text(rendered, destination)
    leftovers = set(re.findall(r"__[A-Z][A-Z0-9_]*__", rendered))
    if leftovers:
        _emit(f"NOTE: unrendered i3 placeholders: {', '.join(sorted(leftovers))}", log_fn)

    if destination.is_file() and not destination.is_symlink() and destination.read_text(encoding="utf-8") == rendered:
        _emit(f"Unchanged: {destination}", log_fn)
        return False
    if dry_run:
        _emit(f"DRY RUN: would render i3 config for theme {theme} at {destination}", log_fn)
        return True

    if destination.is_symlink() or destination.exists():
        backup = _backup_existing(destination, datetime.now().astimezone().strftime("%Y%m%dT%H%M%S"))
        _emit(f"Backed up {destination} to {backup}", log_fn)
        if destination.is_dir() and not destination.is_symlink():
            shutil.rmtree(destination)
        else:
            destination.unlink()
    atomic_write(destination, rendered)
    _emit(f"Rendered i3 config for theme {theme} at {destination}", log_fn)
    return True


def install_cursor_theme(*, dry_run: bool = False, log_fn: LogFn | None = None) -> bool:
    """Install the bundled macOS cursor theme into the target user's home."""
    archive = repo_root() / "assets" / "macOS-cursors.tar.xz"
    icons = home() / ".local" / "share" / "icons"
    theme = icons / "macOS"
    if not archive.is_file():
        _emit(f"SKIP: cursor theme archive not found at {archive}", log_fn)
        return False
    if theme.is_dir() and (theme / "cursors").is_dir():
        _emit(f"Unchanged: {theme}", log_fn)
    elif dry_run:
        _emit(f"DRY RUN: would extract cursor theme to {theme}", log_fn)
    else:
        theme.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, mode="r:xz") as bundle:
            members = []
            for member in bundle.getmembers():
                name = member.name[2:] if member.name.startswith("./") else member.name
                parts = Path(name).parts
                if not parts or parts[0] != "macOS" or ".." in parts or name.startswith("/"):
                    continue
                member.name = name
                members.append(member)
            try:
                bundle.extractall(path=icons, members=members, filter="data")
            except TypeError:  # Python < 3.12 has no extraction filter
                bundle.extractall(path=icons, members=members)
        _emit(f"Installed macOS cursor theme at {theme}", log_fn)

    link = home() / ".icons" / "macOS"
    target = "../.local/share/icons/macOS"
    if link.is_symlink() and os.readlink(link) == target:
        return True
    if dry_run:
        _emit(f"DRY RUN: would link {link} -> {target}", log_fn)
        return True
    if link.is_symlink() or link.exists():
        backup = _backup_existing(link, datetime.now().astimezone().strftime("%Y%m%dT%H%M%S"))
        _emit(f"Backed up {link} to {backup}", log_fn)
        if link.is_dir() and not link.is_symlink():
            shutil.rmtree(link)
        else:
            link.unlink()
    link.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, link)
    _emit(f"Linked {link} -> {target}", log_fn)
    return True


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


def _install_updater_bundle(
    *, dry_run: bool, log_fn: LogFn | None
) -> list[Path]:
    """Copy updater code into ~/.local/share/jinn-os.

    This makes `jinn update` independent of the checkout it was installed from
    and lets a release update the updater itself.
    """
    from .paths import data_dir

    root = repo_root()
    bundle = data_dir()
    sources: list[Path] = []
    for package in ("installer", "updater"):
        sources.extend(sorted((root / package).rglob("*.py")))
    config_source = root / "updater" / "config.yml"
    if config_source.is_file():
        sources.append(config_source)

    managed: list[Path] = []
    for source in sources:
        if "__pycache__" in source.parts or not source.is_file():
            continue
        destination = bundle / source.relative_to(root)
        if dry_run:
            _emit(f"DRY RUN: would install updater bundle {destination}", log_fn)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(
                destination,
                render_text(source.read_text(encoding="utf-8"), destination),
                mode=0o644,
            )
        managed.append(destination)
    return managed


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
        candidates = [path] if (path.is_file() or path.is_symlink()) else path.rglob("*")
        for candidate in candidates:
            if candidate in seen:
                continue
            seen.add(candidate)
            if candidate.is_symlink():
                # Record links too: uninstall.sh removes anything listed here.
                digest = hashlib.sha256(os.readlink(candidate).encode("utf-8")).hexdigest()
                try:
                    relative = candidate.relative_to(root)
                except ValueError:
                    relative = candidate
            elif candidate.is_file():
                digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
                try:
                    relative = candidate.resolve().relative_to(root)
                except ValueError:
                    relative = candidate
            else:
                continue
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
    """Install all per-user Jinn OS files. Safe and read-only in dry-run mode."""
    if dry_run:
        with no_write_logging():
            _install_user_files(
                dry_run=True,
                include_chromium=include_chromium,
                manifests=manifests,
                log_fn=log_fn,
            )
    else:
        _install_user_files(
            dry_run=False,
            include_chromium=include_chromium,
            manifests=manifests,
            log_fn=log_fn,
        )


def _install_user_files(
    *,
    dry_run: bool,
    include_chromium: bool,
    manifests: Mapping[str, pkgmod.Manifest] | None,
    log_fn: LogFn | None,
) -> None:
    from .paths import ensure_dirs

    if not dry_run:
        ensure_dirs()
    root = repo_root()
    managed: list[Path] = []

    managed.extend(install_dotfiles(dry_run=dry_run, log_fn=log_fn))
    managed.extend(_install_updater_bundle(dry_run=dry_run, log_fn=log_fn))
    install_cursor_theme(dry_run=dry_run, log_fn=log_fn)
    managed.append(home() / ".local" / "share" / "icons" / "macOS")
    managed.append(home() / ".icons" / "macOS")
    render_i3_config(dry_run=dry_run, log_fn=log_fn)
    managed.append(home() / ".config" / "i3" / "config")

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
            managed.append(updater_config)
            _emit(f"Created {updater_config}", log_fn)

    theme_state = config_dir() / "current-theme"
    if dry_run:
        _emit(f"DRY RUN: would ensure {theme_state}", log_fn)
    elif not theme_state.exists():
        atomic_write(theme_state, "default\n")
        managed.append(theme_state)

    # Always install the tuned wrapper: the bundled desktop entry points at it
    # even when Chromium itself is not selected.
    scripts: list[tuple[str, str]] = [
        ("jinn-update", JINN_UPDATE_LAUNCHER),
        ("jinn-dark-mode", DARK_MODE_WRAPPER),
        ("jinn-overlay", OVERLAY_WRAPPER),
        ("jinn-chromium", CHROMIUM_WRAPPER),
    ]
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

    # Enable the units offline too. A bare CLI install has no user bus yet, so
    # systemctl --user cannot create these wants links until after first login.
    wants = (
        (
            systemd_user_dir() / "default.target.wants" / "jinn-overlay.service",
            "../jinn-overlay.service",
        ),
        (
            systemd_user_dir() / "timers.target.wants" / "jinn-update.timer",
            "../jinn-update.timer",
        ),
    )
    for link, target in wants:
        if dry_run:
            _emit(f"DRY RUN: would enable unit {link}", log_fn)
            continue
        if link.is_symlink() or link.exists():
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, link)
        managed.append(link)
        _emit(f"Enabled unit {link}", log_fn)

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
    enable_network_manager(dry_run=dry_run, log_fn=log_fn)
    set_default_session(dry_run=dry_run, log_fn=log_fn)
    _record_manifest(managed, dry_run, log_fn)
    _enable_user_units(dry_run, log_fn)
