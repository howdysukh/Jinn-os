#!/usr/bin/env python3
"""Build the GitHub release payload for ``jinn update``.

The archive contains home-relative paths only. Only files covered by
updater.cli.ALLOWED_PREFIXES are included, user edits are never read from the
live home, and executable modes are preserved so new helpers work after update.

Usage:
    python3 tools/package_update.py [output-directory]
"""

from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# source path -> destination relative to $HOME
MAPPINGS: tuple[tuple[str, str], ...] = (
    ("dotfiles/.local/bin", ".local/bin"),
    ("dotfiles/.config", ".config"),
    ("dotfiles/.local/share", ".local/share"),
    ("dotfiles/.Xresources", ".Xresources"),
    ("dotfiles/.xinitrc", ".xinitrc"),
    ("dotfiles/ascii.txt", "ascii.txt"),
    ("jinn", ".local/bin/jinn"),
    ("installer", ".local/share/jinn-os/installer"),
    ("updater", ".local/share/jinn-os/updater"),
    ("updater/config.yml", ".config/jinn-os/updater.yml"),
    ("updater/systemd/jinn-update.service", ".config/systemd/user/jinn-update.service"),
    ("updater/systemd/jinn-update.timer", ".config/systemd/user/jinn-update.timer"),
    ("installer/systemd/jinn-overlay.service", ".config/systemd/user/jinn-overlay.service"),
)

SKIP_PARTS = {"__pycache__"}
SKIP_NAMES = {"icon-theme.cache"}


def excluded(path: Path) -> bool:
    return (
        any(part in SKIP_PARTS for part in path.parts)
        or path.name in SKIP_NAMES
        or path.suffix == ".pyc"
    )


def collect() -> dict[str, Path]:
    payload: dict[str, Path] = {}
    for source_text, destination in MAPPINGS:
        source = ROOT / source_text
        if source.is_symlink():
            continue
        if source.is_file():
            if not excluded(source):
                payload[destination] = source
            continue
        if not source.is_dir():
            continue
        for path in sorted(source.rglob("*")):
            if path.is_symlink() or not path.is_file() or excluded(path):
                continue
            relative = path.relative_to(source).as_posix()
            arcname = f"{destination}/{relative}" if destination else relative
            payload[arcname] = path
    return dict(sorted(payload.items()))


def payload_mode(source: Path) -> int:
    """Normalise modes: executable helpers stay 755, data files become 644."""
    return 0o755 if source.stat().st_mode & 0o111 else 0o644


def write_archives(files: dict[str, Path], output: Path) -> tuple[Path, Path]:
    output.mkdir(parents=True, exist_ok=True)
    tar_path = output / "jinn-os.tar.gz"
    zip_path = output / "jinn-os.zip"

    with tarfile.open(tar_path, "w:gz") as bundle:
        for arcname, source in files.items():
            info = bundle.gettarinfo(str(source), arcname=arcname)
            info.mode = payload_mode(source)
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            with source.open("rb") as handle:
                bundle.addfile(info, handle)

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as bundle:
        for arcname, source in files.items():
            info = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = payload_mode(source) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with source.open("rb") as handle:
                bundle.writestr(info, handle.read())

    return tar_path, zip_path


def main(argv: list[str]) -> int:
    output = Path(argv[1]).expanduser().resolve() if len(argv) > 1 else ROOT / "dist"
    files = collect()
    if not files:
        print("package-update: no files found", file=sys.stderr)
        return 1

    tar_path, zip_path = write_archives(files, output)
    print(f"Packaged {len(files)} files:")
    for path in (tar_path, zip_path):
        print(f"  {path.relative_to(ROOT) if ROOT in path.parents else path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
