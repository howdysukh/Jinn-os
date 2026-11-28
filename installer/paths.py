"""XDG path helpers for Jinn OS.

All paths are resolved for the user running the installer. The installer must
never write into another user's home or into system configuration directly;
privileged package operations go through apt with an explicit argv list.
"""

from __future__ import annotations

import os
import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

APP_NAME = "jinn-os"

_LOG_STATE = threading.local()


def repo_root() -> Path:
    """Return the repository root (parent of the installer package)."""
    return Path(__file__).resolve().parent.parent


def home() -> Path:
    """Return the target user's home directory."""
    value = os.environ.get("HOME")
    if value:
        return Path(value).expanduser().resolve()
    return Path.home().resolve()


def xdg_dir(env_name: str, fallback: str) -> Path:
    """Resolve one XDG base directory."""
    value = os.environ.get(env_name)
    if value:
        return Path(value).expanduser().resolve()
    return (home() / fallback).resolve()


def config_dir() -> Path:
    """Per-user Jinn OS configuration directory."""
    return xdg_dir("XDG_CONFIG_HOME", ".config") / APP_NAME


def state_dir() -> Path:
    """Per-user Jinn OS mutable state directory."""
    return xdg_dir("XDG_STATE_HOME", ".local/state") / APP_NAME


def data_dir() -> Path:
    """Per-user Jinn OS data directory."""
    return xdg_dir("XDG_DATA_HOME", ".local/share") / APP_NAME


def cache_dir() -> Path:
    """Per-user Jinn OS cache directory."""
    return xdg_dir("XDG_CACHE_HOME", ".cache") / APP_NAME


def bin_dir() -> Path:
    """Per-user executable directory."""
    return home() / ".local" / "bin"


def systemd_user_dir() -> Path:
    """Per-user systemd unit directory."""
    return config_dir().parent / "systemd" / "user"


def log_file() -> Path:
    """Installer log file, as required by the desktop safety policy."""
    return state_dir() / "install.log"


def set_no_write_logging(enabled: bool) -> None:
    """Keep installer messages off disk, for read-only dry runs."""
    _LOG_STATE.no_write = bool(enabled)


@contextmanager
def no_write_logging() -> Iterator[None]:
    """Temporarily route all installer log messages to stderr only."""
    previous = getattr(_LOG_STATE, "no_write", False)
    set_no_write_logging(True)
    try:
        yield
    finally:
        set_no_write_logging(previous)


def log(message: str) -> None:
    """Append a timestamped installer message to the user log.

    Dry runs use stderr instead, so they never create the state directory or
    the log file in the target home.
    """
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    line = f"[{stamp}] {message}\n"
    if getattr(_LOG_STATE, "no_write", False):
        print(f"[jinn-os] {message}", file=sys.stderr)
        return
    try:
        path = log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        print(line, end="", file=sys.stderr)


def ensure_dirs() -> None:
    """Create the Jinn OS user directories. Never touches system paths."""
    for path in (config_dir(), state_dir(), data_dir(), cache_dir(), bin_dir()):
        path.mkdir(parents=True, exist_ok=True)
