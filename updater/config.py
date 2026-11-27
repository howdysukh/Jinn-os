"""Updater configuration loading and validation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from installer.paths import config_dir, repo_root

DEFAULT_REPOSITORY = "https://github.com/howdysukh/Jinn-os"
CHANNELS = ("stable", "prerelease")


class ConfigError(ValueError):
    """Raised for invalid updater configuration."""


@dataclass(frozen=True)
class UpdaterConfig:
    """Validated updater settings."""

    repository: str
    channel: str
    verify_checksums: bool
    assets: tuple[str, ...]

    @property
    def slug(self) -> str:
        """Return the owner/repo part of the GitHub URL."""
        return repository_slug(self.repository)


def config_path() -> Path:
    """Per-user updater config path."""
    return config_dir() / "updater.yml"


def repository_slug(repository: str) -> str:
    """Validate a GitHub repository URL and return ``owner/repo``."""
    value = repository.strip().rstrip("/")
    prefix = "https://github.com/"
    if not value.startswith(prefix):
        raise ConfigError("Only https://github.com/... repositories are supported")
    slug = value[len(prefix) :]
    parts = slug.split("/")
    if len(parts) != 2 or not all(parts):
        raise ConfigError(f"Expected owner/repo after GitHub URL, got {slug!r}")
    if any(part in (".", "..") for part in parts):
        raise ConfigError("Invalid repository path")
    return slug


def load_config(path: Path | None = None) -> UpdaterConfig:
    """Load YAML config, falling back to safe defaults."""
    source = Path(path) if path else config_path()
    data: dict[str, Any] = {
        "repository": DEFAULT_REPOSITORY,
        "channel": "stable",
        "verify_checksums": True,
        "assets": ("jinn-os.tar.gz", "jinn-os.zip"),
    }
    if source.is_file():
        try:
            loaded = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in {source}: {exc}") from exc
        if not isinstance(loaded, Mapping):
            raise ConfigError(f"{source} must contain a mapping")
        data.update(dict(loaded))

    repository = str(data.get("repository", DEFAULT_REPOSITORY))
    slug = repository_slug(repository)
    channel = str(data.get("channel", "stable"))
    if channel not in CHANNELS:
        raise ConfigError(f"channel must be one of {', '.join(CHANNELS)}")
    assets = data.get("assets") or ("jinn-os.tar.gz", "jinn-os.zip")
    if isinstance(assets, str):
        assets = (assets,)
    if not isinstance(assets, (list, tuple)) or not all(
        isinstance(item, str) for item in assets
    ):
        raise ConfigError("assets must be a list of file names")

    return UpdaterConfig(
        repository=f"https://github.com/{slug}",
        channel=channel,
        verify_checksums=bool(data.get("verify_checksums", True)),
        assets=tuple(assets),
    )


def ensure_user_config() -> Path:
    """Copy the repository default config into the user config if missing."""
    destination = config_path()
    if destination.exists():
        return destination
    source = repo_root() / "updater" / "config.yml"
    if source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return destination
