"""Community theme installation.

A theme is a directory containing a ``theme.yml`` manifest with these keys:

    name: example-theme
    description: A short human-readable description.
    colors:
      background: "#10131a"
      foreground: "#e6e9f0"
      accent: "#7aa2f7"
    wallpaper: wallpapers/space.png

Path safety is enforced: wallpaper paths must be relative and remain inside
the theme directory. Theme repositories are never executed; only their files
are copied. Sources may be a GitHub ``owner/repo`` shorthand, an https URL,
or a local directory path.
"""

from __future__ import annotations

import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import yaml

from .paths import cache_dir, config_dir, data_dir, state_dir
from .system import log, run

MANIFEST_NAME = "theme.yml"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
SHORTHAND_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REQUIRED_KEYS = ("name", "description", "colors", "wallpaper")


class ThemeError(ValueError):
    """Raised for malformed or unsafe theme data."""


@dataclass(frozen=True)
class ThemeManifest:
    """Validated contents of a theme.yml file."""

    name: str
    description: str
    colors: dict[str, Any]
    wallpaper: str
    source_dir: Path


def themes_root() -> Path:
    """Directory where installed themes live."""
    return data_dir() / "themes"


def parse_manifest(path: Path) -> ThemeManifest:
    """Parse and validate a theme manifest with yaml.safe_load."""
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ThemeError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ThemeError("theme.yml must be a mapping")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise ThemeError(f"theme.yml is missing required key: {key}")

    name = str(data["name"])
    if not NAME_RE.fullmatch(name):
        raise ThemeError(f"Unsafe theme name {name!r}; use lowercase letters, digits, '-' or '_'")

    colors = data["colors"]
    if not isinstance(colors, Mapping) or not colors:
        raise ThemeError("theme.yml colors must be a non-empty mapping")

    wallpaper = str(data["wallpaper"])
    if not wallpaper or Path(wallpaper).is_absolute() or ".." in Path(wallpaper).parts:
        raise ThemeError("wallpaper must be a relative path inside the theme directory")

    root = path.parent.resolve()
    resolved = (root / wallpaper).resolve()
    if root not in resolved.parents and resolved != root:
        raise ThemeError("wallpaper resolves outside the theme directory")

    return ThemeManifest(
        name=name,
        description=str(data["description"]),
        colors=dict(colors),
        wallpaper=wallpaper,
        source_dir=root,
    )


def _find_manifest(directory: Path) -> Path:
    direct = directory / MANIFEST_NAME
    if direct.is_file():
        return direct
    for child in sorted(directory.iterdir()):
        candidate = child / MANIFEST_NAME
        if child.is_dir() and candidate.is_file():
            return candidate
    raise ThemeError(f"No {MANIFEST_NAME} found in {directory}")


def _clone_source(source: str) -> Path:
    """Clone a GitHub/https theme source into a private cache directory."""
    source = source.strip()
    if SHORTHAND_RE.fullmatch(source):
        source = f"https://github.com/{source}.git"
    if not source.startswith(("https://", "http://")) or ".git" not in source:
        raise ThemeError(
            "Source must be a GitHub owner/repo shorthand or an https git URL"
        )
    destination = cache_dir() / "theme-clones" / uuid.uuid4().hex
    destination.parent.mkdir(parents=True, exist_ok=True)
    log(f"Cloning theme source with git: {source}")
    run(
        ["git", "clone", "--depth", "1", "--quiet", source, str(destination)],
        check=True,
        timeout=180,
    )
    return destination


def install_from_source(source: str, *, dry_run: bool = False) -> ThemeManifest:
    """Install one community theme from a local directory or GitHub source."""
    source = source.strip()
    if not source:
        raise ThemeError("Theme source is empty")

    local = Path(source).expanduser()
    temporary: Path | None = None
    if local.is_dir():
        manifest_path = _find_manifest(local.resolve())
    else:
        temporary = _clone_source(source)
        manifest_path = _find_manifest(temporary)

    manifest = parse_manifest(manifest_path)
    destination = themes_root() / manifest.name

    if dry_run:
        log(f"DRY RUN: would install theme {manifest.name} from {manifest_path.parent}")
        return manifest

    if destination.exists():
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
        backup = state_dir() / "backups" / stamp / "themes" / manifest.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(destination), str(backup))
        log(f"Backed up existing theme to {backup}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(manifest_path.parent, destination)
    log(f"Installed theme {manifest.name} into {destination}")
    if temporary is not None:
        shutil.rmtree(temporary, ignore_errors=True)
    return manifest


def list_themes() -> list[ThemeManifest]:
    """List installed themes that still have a valid manifest."""
    result: list[ThemeManifest] = []
    root = themes_root()
    if not root.is_dir():
        return result
    for child in sorted(root.iterdir()):
        manifest = child / MANIFEST_NAME
        if child.is_dir() and manifest.is_file():
            try:
                result.append(parse_manifest(manifest))
            except ThemeError:
                continue
    return result


def enable_theme(name: str) -> None:
    """Record the selected theme without modifying desktop dotfiles."""
    installed = {theme.name for theme in list_themes()}
    if name not in installed:
        raise ThemeError(f"Theme {name!r} is not installed")
    from .system import atomic_write

    atomic_write(config_dir() / "current-theme", name + "\n")
    log(f"Selected theme: {name}")
