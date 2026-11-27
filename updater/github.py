"""Minimal GitHub releases client using only the Python standard library."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_ROOT = "https://api.github.com"
USER_AGENT = "jinn-os-updater/0.1"


class ReleaseError(RuntimeError):
    """Raised when GitHub cannot be reached or returns invalid data."""


@dataclass(frozen=True)
class Release:
    """A small view of a GitHub release."""

    tag_name: str
    name: str
    prerelease: bool
    html_url: str
    assets: tuple[dict[str, Any], ...]


def _headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_releases(slug: str, *, token: str | None = None, timeout: int = 30) -> list[Release]:
    """Fetch releases for ``owner/repo`` from the GitHub API."""
    url = f"{API_ROOT}/repos/{slug}/releases"
    request = Request(url, headers=_headers(token))
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"Could not fetch GitHub releases: {exc}") from exc
    if not isinstance(payload, list):
        raise ReleaseError("GitHub releases response was not a list")

    releases: list[Release] = []
    for item in payload:
        if not isinstance(item, dict) or not item.get("tag_name"):
            continue
        releases.append(
            Release(
                tag_name=str(item["tag_name"]),
                name=str(item.get("name") or item["tag_name"]),
                prerelease=bool(item.get("prerelease", False)),
                html_url=str(item.get("html_url") or ""),
                assets=tuple(a for a in (item.get("assets") or []) if isinstance(a, dict)),
            )
        )
    return releases


def select_release(releases: list[Release], channel: str) -> Release | None:
    """Choose the newest release allowed by the configured channel."""
    candidates = [r for r in releases if channel == "prerelease" or not r.prerelease]
    return candidates[0] if candidates else None


def select_asset(release: Release, preferred_names: tuple[str, ...]) -> dict[str, Any]:
    """Choose a release asset by configured name, then by archive suffix."""
    by_name = {str(asset.get("name", "")): asset for asset in release.assets}
    for name in preferred_names:
        if name in by_name:
            return by_name[name]
    for asset in release.assets:
        name = str(asset.get("name", ""))
        if name.endswith((".tar.gz", ".tgz", ".zip")):
            return asset
    raise ReleaseError(f"No usable archive asset found in release {release.tag_name}")


def download_asset(
    asset: dict[str, Any],
    destination: Path,
    *,
    token: str | None = None,
    verify: bool = True,
    timeout: int = 180,
) -> Path:
    """Download one asset and optionally verify its GitHub sha256 digest."""
    url = str(asset.get("browser_download_url") or "")
    if not url.startswith("https://"):
        raise ReleaseError("Release asset URL must use https")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    digest = str(asset.get("digest") or "")
    expected = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
    hasher = hashlib.sha256()

    request = Request(url, headers=_headers(token) | {"Accept": "application/octet-stream"})
    try:
        with urlopen(request, timeout=timeout) as response, destination.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
                handle.write(chunk)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise ReleaseError(f"Could not download release asset: {exc}") from exc

    if verify and expected and hasher.hexdigest() != expected.lower():
        destination.unlink(missing_ok=True)
        raise ReleaseError("Release asset checksum did not match GitHub metadata")
    return destination


def auth_token() -> str | None:
    """Return an optional token from the environment for rate-limited use."""
    return os.environ.get("GITHUB_TOKEN") or None


def copy_file(source: Path, destination: Path) -> None:
    """Small helper kept here so cli.py does not need urllib internals."""
    shutil.copy2(source, destination)
