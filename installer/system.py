"""Small, auditable helpers for commands and user files.

Every command runner in this module uses subprocess with ``shell=False``.
No string is ever handed to a shell, and no command is built with ``eval``.
"""

from __future__ import annotations

import datetime as _dt
import os
import subprocess
from pathlib import Path
from typing import Mapping, Sequence

from .paths import ensure_dirs, log_file


class CommandError(RuntimeError):
    """Raised when an external command fails."""


def run(
    argv: Sequence[str],
    *,
    check: bool = True,
    timeout: int = 60,
    env: Mapping[str, str] | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run an argv list safely.

    ``argv`` must be a sequence, not a string. This makes accidental shell
    interpretation impossible and keeps all package/disk data explicit.
    """
    if isinstance(argv, (str, bytes)):
        raise TypeError("argv must be a list/tuple of arguments, not a string")
    final_env = os.environ.copy()
    if env:
        final_env.update({str(k): str(v) for k, v in env.items()})
    try:
        return subprocess.run(
            list(argv),
            shell=False,
            check=check,
            timeout=timeout,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            env=final_env,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise CommandError(f"Command failed: {' '.join(argv)}: {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CommandError(f"Command timed out: {' '.join(argv)}") from exc


def log(message: str) -> None:
    """Append a timestamped line to the installer log."""
    ensure_dirs()
    stamp = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    with log_file().open("a", encoding="utf-8") as handle:
        handle.write(f"{stamp} {message}\n")


def atomic_write(path: Path, content: str, *, mode: int = 0o644) -> None:
    """Write a text file atomically inside the user's own directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def read_text(path: Path, default: str = "") -> str:
    """Read a text file, returning a default when it does not exist."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return default
