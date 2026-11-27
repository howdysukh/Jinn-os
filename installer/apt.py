"""APT validation and installation.

Security policy:

* All commands are argv lists executed with ``shell=False``.
* User input is accepted only after strict Debian package-name validation.
* No ``eval``, no shell string building, no third-party repositories, and no
  ``.deb`` file handling in v1.
* APT always runs with a noninteractive frontend and conffile preservation.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Iterable, Sequence

from .packages import is_valid_debian_package
from .system import CommandError, log, run

APT_ENV = {
    "DEBIAN_FRONTEND": "noninteractive",
    "DEBIAN_PRIORITY": "critical",
    "APT_LISTCHANGES_FRONTEND": "none",
}

LogFn = Callable[[str], None]


@dataclass(frozen=True)
class PackageInfo:
    """Read-only metadata returned by ``apt-cache``."""

    name: str
    candidate: str
    version: str
    description: str
    depends: str


def _privileged(argv: Sequence[str]) -> list[str]:
    """Prefix a command with passwordless sudo when not already root.

    ``install.sh`` primes the sudo timestamp before launching the graphical
    installer. Using ``sudo -n`` means the GTK process never blocks waiting
    for a password and never prompts on a hidden terminal.
    """
    argv = list(argv)
    if os.geteuid() == 0:
        return argv
    assignments = [f"{key}={value}" for key, value in APT_ENV.items()]
    return ["sudo", "-n", "env", *assignments, *argv]


def _emit(message: str, log_fn: LogFn | None) -> None:
    log(message)
    if log_fn:
        log_fn(message)


def validate_package(name: str) -> PackageInfo | None:
    """Validate a Debian package name and describe it via apt-cache.

    Returns ``None`` when the name is valid but unavailable in the configured
    apt sources. Raises ``ValueError`` for invalid/non-package input.
    """
    if not is_valid_debian_package(name):
        raise ValueError(
            f"Refusing unsafe input {name!r}: expected a Debian package name only"
        )

    policy = run(
        ["apt-cache", "policy", name],
        check=True,
        timeout=30,
        env=APT_ENV,
    )
    if "Candidate: (none)" in policy.stdout:
        return None

    candidate = ""
    for line in policy.stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("Candidate:"):
            candidate = stripped.split(":", 1)[1].strip()
            break

    show = run(
        ["apt-cache", "show", name],
        check=False,
        timeout=30,
        env=APT_ENV,
    )
    description = ""
    depends = ""
    version = ""
    for line in show.stdout.splitlines():
        if line.startswith("Version:") and not version:
            version = line.split(":", 1)[1].strip()
        elif line.startswith("Depends:") and not depends:
            depends = line.split(":", 1)[1].strip()
        elif line.startswith("Description:") and not description:
            description = line.split(":", 1)[1].strip()
        elif line.startswith("Description-en:") and not description:
            description = line.split(":", 1)[1].strip()
    return PackageInfo(
        name=name,
        candidate=candidate or version,
        version=version,
        description=description or "(No description provided by apt-cache.)",
        depends=depends or "(none recorded)",
    )


def validate_many(names: Iterable[str]) -> tuple[list[str], list[str]]:
    """Split names into available and missing package lists."""
    available: list[str] = []
    missing: list[str] = []
    for name in dict.fromkeys(names):
        info = validate_package(name)
        (available if info is not None else missing).append(name)
    return available, missing


def install_packages(
    names: Iterable[str],
    *,
    dry_run: bool = False,
    refresh: bool = True,
    log_fn: LogFn | None = None,
    timeout: int = 1800,
) -> str:
    """Install (or simulate installing) Debian packages.

    ``dry_run=True`` uses apt-get's simulation mode and never needs sudo.
    Real installs use one explicit argv list with no shell interpolation.
    """
    ordered = list(dict.fromkeys(names))
    for name in ordered:
        if not is_valid_debian_package(name):
            raise ValueError(f"Invalid Debian package name: {name!r}")
    if not ordered:
        _emit("No packages selected for installation.", log_fn)
        return ""

    if refresh:
        if dry_run:
            _emit("DRY RUN: would run apt-get update.", log_fn)
        else:
            _emit("Refreshing apt package lists.", log_fn)
            run(_privileged(["apt-get", "update"]), check=True, timeout=600, env=APT_ENV)

    base = [
        "apt-get",
        "install",
        "-y",
        "--option",
        "Dpkg::Options::=--force-confdef",
        "--option",
        "Dpkg::Options::=--force-confold",
    ]
    if dry_run:
        argv = ["apt-get", "install", "-s", *ordered]
    else:
        argv = _privileged([*base, "--", *ordered])

    rendered = " ".join(argv)
    _emit(f"apt command: {rendered}", log_fn)
    result = run(argv, check=not dry_run, timeout=timeout, env=APT_ENV)
    output = (result.stdout or "") + (result.stderr or "")
    if output.strip():
        _emit(output.strip(), log_fn)
    return rendered
