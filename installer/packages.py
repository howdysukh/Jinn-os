"""Debian package manifest loading and validation.

The installer deliberately contains no large hardcoded package list. All
package data lives in YAML files under ``packages/``. Names are checked
against Debian package-name syntax before any apt command is constructed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import yaml

from .paths import repo_root

MANIFEST_FILES = (
    "core.yml",
    "applications.yml",
    "alternatives.yml",
    "optional.yml",
    "hardware.yml",
)

# Debian policy: lowercase letters, digits, '+', '-', '.'; at least two chars.
DEBIAN_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]{1,254}$")


class ManifestError(ValueError):
    """Raised when a package manifest is malformed or unsafe."""


@dataclass(frozen=True)
class Package:
    """One Debian package entry from a manifest."""

    name: str
    description: str = ""
    required: bool = False
    default: bool = False
    advanced_only: bool = False
    allowed_missing: bool = False
    role: str = ""
    when: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    manifest: str = ""


@dataclass(frozen=True)
class Manifest:
    """One parsed YAML manifest."""

    name: str
    title: str
    description: str
    packages: tuple[Package, ...] = ()
    components: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)


def is_valid_debian_package(name: object) -> bool:
    """Return True only for safe Debian package names.

    This rejects shell metacharacters, whitespace, paths, uppercase letters,
    and anything that could be mistaken for a command or option.
    """
    return isinstance(name, str) and bool(DEBIAN_NAME_RE.fullmatch(name))


def _as_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        result = []
        for item in value:
            if not isinstance(item, str):
                raise ManifestError("tags/when entries must be strings")
            result.append(item)
        return tuple(result)
    raise ManifestError("tags/when must be a string or a list of strings")


def _parse_package(raw: Any, manifest_name: str) -> Package:
    if not isinstance(raw, Mapping):
        raise ManifestError(f"{manifest_name}: package entries must be mappings")
    name = raw.get("name")
    if not is_valid_debian_package(name):
        raise ManifestError(
            f"{manifest_name}: invalid Debian package name {name!r}; "
            "only lowercase Debian package data is accepted"
        )
    return Package(
        name=str(name),
        description=str(raw.get("description", "")),
        required=bool(raw.get("required", False)),
        default=bool(raw.get("default", False)),
        advanced_only=bool(raw.get("advanced_only", False)),
        allowed_missing=bool(raw.get("allowed_missing", False)),
        role=str(raw.get("role", "")),
        when=_as_tuple(raw.get("when")),
        tags=_as_tuple(raw.get("tags")),
        manifest=manifest_name,
    )


def load_manifests(root: Path | None = None) -> dict[str, Manifest]:
    """Load and validate every manifest under ``packages/``."""
    base = Path(root) if root else repo_root()
    package_dir = base / "packages"
    manifests: dict[str, Manifest] = {}
    for filename in MANIFEST_FILES:
        path = package_dir / filename
        if not path.is_file():
            raise ManifestError(f"Missing package manifest: {path}")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ManifestError(f"Invalid YAML in {path}: {exc}") from exc
        if not isinstance(data, Mapping):
            raise ManifestError(f"{path}: top level must be a mapping")
        name = str(data.get("name", path.stem))
        packages = tuple(
            _parse_package(item, name) for item in (data.get("packages") or [])
        )
        components = tuple(
            dict(item)
            for item in (data.get("components") or [])
            if isinstance(item, Mapping)
        )
        manifests[name] = Manifest(
            name=name,
            title=str(data.get("title", name)),
            description=str(data.get("description", "")),
            packages=packages,
            components=components,
        )
    return manifests


def all_packages(manifests: Mapping[str, Manifest]) -> list[Package]:
    """Return every package entry in deterministic manifest order."""
    result: list[Package] = []
    for manifest in manifests.values():
        result.extend(manifest.packages)
    return result


def packages_for_tags(
    manifests: Mapping[str, Manifest], tags: set[str] | frozenset[str]
) -> list[Package]:
    """Return hardware packages whose ``when`` tags are all satisfied."""
    wanted = set(tags)
    result: list[Package] = []
    for package in all_packages(manifests):
        if not package.when:
            continue
        if set(package.when).issubset(wanted):
            result.append(package)
    return result
