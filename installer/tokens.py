"""Portable home-directory token replacement.

Bundled dotfiles use ``{{JINN_HOME}}`` instead of absolute user paths. During
installation the token is rendered as:

* ``%h`` for systemd unit files, so systemd resolves the invoking user's home
  at runtime;
* the actual target user's home directory for every other text file, including
  ``.desktop`` launchers and shell helpers.

Symlinks are preserved: a symlink is never followed or flattened, but a token
inside its target string is rewritten in place.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Callable

from .paths import home

HOME_TOKEN = "{{JINN_HOME}}"
SYSTEMD_SUFFIXES = (
    ".service",
    ".timer",
    ".socket",
    ".target",
    ".path",
    ".mount",
    ".automount",
    ".slice",
    ".scope",
)

LogFn = Callable[[str], None]


def replacement_for(path: Path) -> str:
    """Return the correct replacement for a given destination path."""
    if str(path).endswith(SYSTEMD_SUFFIXES):
        return "%h"
    return str(home())


def render_text(text: str, destination: Path) -> str:
    """Replace the portable token in text destined for ``destination``."""
    return text.replace(HOME_TOKEN, replacement_for(destination))


def _log(message: str, log_fn: LogFn | None) -> None:
    from .system import log

    log(message)
    if log_fn:
        log_fn(message)


def _render_symlink(path: Path, log_fn: LogFn | None) -> bool:
    """Rewrite a token in a symlink target without dereferencing the link."""
    target = os.readlink(path)
    if HOME_TOKEN not in target:
        return False
    replacement = replacement_for(path)
    new_target = target.replace(HOME_TOKEN, replacement)
    path.unlink()
    os.symlink(new_target, path)
    _log(f"Rendered symlink token: {path} -> {new_target}", log_fn)
    return True


def _render_regular_file(path: Path, log_fn: LogFn | None) -> bool:
    """Rewrite a token in one text file, leaving binary files untouched."""
    token = HOME_TOKEN.encode("utf-8")
    raw = path.read_bytes()
    if token not in raw:
        return False
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        _log(f"SKIP token replacement in binary file: {path}", log_fn)
        return False

    rendered = render_text(text, path)
    if rendered == text:
        return False
    mode = stat.S_IMODE(path.stat().st_mode)
    temporary = path.with_name(path.name + ".jinn-token.tmp")
    temporary.write_text(rendered, encoding="utf-8")
    os.chmod(temporary, mode)
    os.replace(temporary, path)
    _log(f"Rendered home token in {path}", log_fn)
    return True


def rewrite_tree(root: Path, log_fn: LogFn | None = None) -> int:
    """Recursively render tokens in a copied tree while preserving symlinks."""
    root = Path(root)
    if not root.exists():
        return 0
    changes = 0
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in list(dirnames):
            candidate = base / name
            if candidate.is_symlink():
                changes += int(_render_symlink(candidate, log_fn))
                dirnames.remove(name)
        for name in filenames:
            candidate = base / name
            if candidate.is_symlink():
                changes += int(_render_symlink(candidate, log_fn))
            else:
                changes += int(_render_regular_file(candidate, log_fn))
    return changes
