"""``jinn-update`` command implementation.

Guarantees:

* Sources are GitHub releases only.
* No apt commands are run; independently installed user packages are untouched.
* Files edited by the user are backed up and skipped, never overwritten.
* Files Jinn OS previously installed are replaced only when unchanged.
* A dry-run prints the plan without writing anything outside the cache.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Iterable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from installer import __version__
from installer.paths import cache_dir, home, state_dir
from installer.system import atomic_write, log
from installer.tokens import HOME_TOKEN, render_text

try:
    from . import github
    from .config import ConfigError, ensure_user_config, load_config
except ImportError:  # direct `python3 updater/cli.py` invocation
    import github
    from config import ConfigError, ensure_user_config, load_config

ALLOWED_PREFIXES = (
    # Jinn state and units.
    ".config/jinn-os/",
    ".config/systemd/user/jinn-",
    ".config/systemd/user/shell-ui.service",
    ".local/share/jinn-os/",
    # Bundled shell scripts and every dotfile the rice owns.
    ".local/bin/",
    ".config/i3/",
    ".config/polybar/",
    ".config/rofi/",
    ".config/kitty/",
    ".config/dunst/",
    ".config/picom/",
    ".config/gtk-3.0/",
    ".config/gtk-4.0/",
    ".config/desktop/",
    ".config/fastfetch/",
    ".local/share/desktop-themes/",
    ".local/share/desktop-gestures/",
    ".local/share/applications/jinn-",
    ".local/share/applications/chromium.desktop",
    ".Xresources",
    ".xinitrc",
    "ascii.txt",
)
VERSION_FILE_NAME = "version"
HASH_FILE_NAME = "installed-files.sha256"
USER_OWNED_FILE_NAME = "user-owned.txt"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_key(value: str) -> str:
    """Compare tags like v0.2.0 and 0.2.0 as the same version."""
    stripped = value.strip()
    return stripped.lstrip("vV") or stripped


def _current_version() -> str:
    path = state_dir() / VERSION_FILE_NAME
    if path.is_file():
        return path.read_text(encoding="utf-8").strip() or __version__
    return __version__


def _load_mapping(name: str) -> dict[str, str]:
    path = state_dir() / name
    result: dict[str, str] = {}
    if not path.is_file():
        return result
    for line in path.read_text(encoding="utf-8").splitlines():
        if "\t" not in line:
            continue
        key, value = line.split("\t", 1)
        result[key.strip()] = value.strip()
    return result


def _save_mapping(name: str, values: dict[str, str]) -> None:
    lines = [f"{key}\t{value}" for key, value in sorted(values.items())]
    atomic_write(state_dir() / name, "\n".join(lines) + ("\n" if lines else ""))


def _extract_archive(archive: Path, target: Path) -> list[Path]:
    """Extract regular files only, rejecting symlinks and path traversal."""
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []

    if archive.name.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(archive, "r:*") as bundle:
            for member in bundle.getmembers():
                if not member.isfile():
                    continue
                destination = (target / member.name).resolve()
                if target not in destination.parents:
                    raise github.ReleaseError(f"Unsafe archive member: {member.name}")
                source = bundle.extractfile(member)
                if source is None:
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(source.read())
                destination.chmod(member.mode & 0o777 or 0o644)
                extracted.append(destination)
    elif archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                if member.is_dir():
                    continue
                destination = (target / member.filename).resolve()
                if target not in destination.parents:
                    raise github.ReleaseError(f"Unsafe archive member: {member.filename}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(bundle.read(member))
                destination.chmod(((member.external_attr >> 16) & 0o777) or 0o644)
                extracted.append(destination)
    else:
        raise github.ReleaseError(f"Unsupported archive type: {archive.name}")
    return extracted


def _strip_common_root(files: Iterable[Path], payload: Path) -> dict[str, Path]:
    """Map archive files to home-relative paths, stripping one wrapper dir."""
    direct = {p.relative_to(payload).as_posix(): p for p in files}
    first_parts = {Path(name).parts[0] for name in direct if Path(name).parts}
    if len(first_parts) == 1 and any(len(Path(name).parts) > 1 for name in direct):
        only = next(iter(first_parts))
        stripped = {
            Path(name).relative_to(only).as_posix(): source
            for name, source in direct.items()
            if Path(name).parts and Path(name).parts[0] == only
        }
        if stripped:
            return stripped
    return direct


def _allowed(relative: str) -> bool:
    return any(relative.startswith(prefix) for prefix in ALLOWED_PREFIXES)


def _render_payload(source: Path, destination: Path) -> bytes:
    """Return payload bytes with portable home tokens rendered."""
    raw = source.read_bytes()
    if HOME_TOKEN.encode("utf-8") not in raw:
        return raw
    try:
        return render_text(raw.decode("utf-8"), destination).encode("utf-8")
    except UnicodeDecodeError:
        return raw


def _copy_atomic(source: Path, destination: Path) -> None:
    """Copy one payload file, rendering portable tokens when present."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".jinn-update.tmp")
    temporary.write_bytes(_render_payload(source, destination))
    os.chmod(temporary, (source.stat().st_mode & 0o777) or 0o644)
    os.replace(temporary, destination)


def _apply_actions(actions: list[tuple[str, str, Path, Path | None]]) -> None:
    for kind, relative, source, _ in actions:
        if kind not in ("new", "update"):
            continue
        destination = home() / relative
        _copy_atomic(source, destination)
        log(f"UPDATER {kind}: {relative}")
    # Backups are made during planning so a dry-run never touches user files.
    for kind, relative, _, backup in actions:
        if kind == "user-owned" and backup is not None:
            log(f"UPDATER preserved user file: {relative} (backup: {backup})")


def _run_quiet(argv: list[str], *, timeout: int = 30) -> None:
    """Best-effort desktop refresh; never fail an update when no X session."""
    try:
        subprocess.run(
            argv,
            check=False,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _process_running(name: str) -> bool:
    try:
        return subprocess.run(
            ["pgrep", "-x", name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _refresh_desktop() -> None:
    """Render the generated i3 config and reload the live rice after an update."""
    bin_dir = home() / ".local" / "bin"

    # ~/.config/i3/config is generated. Re-running startup renders it from the
    # updated template and current theme instead of shipping a themed copy.
    theme = bin_dir / "desktop-theme"
    if theme.is_file() and os.access(theme, os.X_OK):
        _run_quiet([str(theme), "startup"])

    if shutil.which("i3-msg"):
        _run_quiet(["i3-msg", "reload"])

    launcher = bin_dir / "desktop-polybar"
    if launcher.is_file() and os.access(launcher, os.X_OK) and not _process_running("polybar"):
        try:
            subprocess.Popen(
                [str(launcher), "desktop"],
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=os.environ.copy(),
            )
        except OSError:
            pass
    elif shutil.which("polybar-msg"):
        _run_quiet(["polybar-msg", "cmd", "restart"])

    fix_input = bin_dir / "desktop-fix-input"
    if fix_input.is_file() and os.access(fix_input, os.X_OK):
        _run_quiet([str(fix_input)])


def run_update(args: argparse.Namespace) -> int:
    """Check for and optionally apply the newest GitHub release."""
    ensure_user_config()
    config = load_config()
    if args.repo:
        from .config import repository_slug

        repository_slug(args.repo)
        config = replace(config, repository=args.repo)
    if args.channel:
        config = replace(config, channel=args.channel)

    log(f"Updater check started for {config.repository} ({config.channel})")
    releases = github.fetch_releases(config.slug, token=github.auth_token())
    release = github.select_release(releases, config.channel)
    if release is None:
        print(f"No {config.channel} release is available yet.")
        return 0

    current = _current_version()
    print(f"Current version: {current}")
    print(f"Available release: {release.tag_name} ({release.name})")
    if args.check:
        return 0
    if _version_key(release.tag_name) == _version_key(current) and not args.force:
        print("Already up to date.")
        return 0

    asset = github.select_asset(release, config.assets)
    cache = cache_dir() / "updates" / release.tag_name
    cache.mkdir(parents=True, exist_ok=True)
    archive = github.download_asset(
        asset,
        cache / str(asset.get("name", "release.tar.gz")),
        token=github.auth_token(),
        verify=config.verify_checksums,
    )

    payload = cache / "payload"
    if payload.exists():
        shutil.rmtree(payload)
    extracted = _extract_archive(archive, payload)
    mapping = _strip_common_root(extracted, payload)

    recorded = _load_mapping(HASH_FILE_NAME)
    user_owned = set(_load_mapping(USER_OWNED_FILE_NAME))
    new_recorded = dict(recorded)
    actions: list[tuple[str, str, Path, Path | None]] = []
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")

    for relative, source in sorted(mapping.items()):
        if not _allowed(relative):
            continue
        destination = home() / relative
        incoming = hashlib.sha256(_render_payload(source, destination)).hexdigest()
        if relative in user_owned:
            actions.append(("user-owned", relative, source, None))
            continue
        if destination.exists():
            local = _sha256(destination)
            if recorded.get(relative) != local:
                backup = state_dir() / "backups" / stamp / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
                user_owned.add(relative)
                actions.append(("user-owned", relative, source, backup))
                continue
        kind = "update" if destination.exists() else "new"
        actions.append((kind, relative, source, None))
        new_recorded[relative] = incoming

    if not actions:
        print("Nothing to update.")
        return 0

    for kind, relative, _, backup in actions:
        if kind == "user-owned":
            note = f" backup={backup}" if backup else ""
            print(f"PRESERVE {relative}{note}")
        else:
            print(f"{kind.upper():<6} {relative}")

    if args.dry_run:
        print("Dry run: no files were changed.")
        return 0

    if not args.yes:
        answer = input("Apply this update? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Update cancelled.")
            return 0

    _apply_actions(actions)
    _refresh_desktop()
    _save_mapping(HASH_FILE_NAME, new_recorded)
    _save_mapping(USER_OWNED_FILE_NAME, {name: "1" for name in sorted(user_owned)})
    atomic_write(state_dir() / VERSION_FILE_NAME, _version_key(release.tag_name) + "\n")
    print(f"Updated to {release.tag_name}.")
    log(f"Updater finished at {release.tag_name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Argument parser for the ``jinn-update`` executable."""
    parser = argparse.ArgumentParser(prog="jinn-update", description="Jinn OS updater")
    parser.add_argument("--check", action="store_true", help="Only check for a release")
    parser.add_argument("--dry-run", action="store_true", help="Show planned changes")
    parser.add_argument("--yes", action="store_true", help="Do not prompt for confirmation")
    parser.add_argument("--force", action="store_true", help="Allow reinstalling the current tag")
    parser.add_argument("--repo", help="Override the GitHub repository (owner/repo URL)")
    parser.add_argument(
        "--channel",
        choices=("stable", "prerelease"),
        help="Override the configured release channel",
    )
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        return run_update(args)
    except (ConfigError, github.ReleaseError) as exc:
        print(f"jinn-update: {exc}", file=sys.stderr)
        log(f"Updater error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
