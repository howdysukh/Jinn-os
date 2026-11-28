"""Mock test for the installed-file manifest.

The uninstaller removes every path listed in this manifest, so symlinks must
be recorded as well as regular files.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer.files import _record_manifest  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.environ["HOME"] = str(home)
        bin_dir = home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        real = bin_dir / "theme"
        real.write_text("#!/bin/sh\n", encoding="utf-8")
        link = bin_dir / "desktop-theme"
        link.symlink_to("theme")

        manifest = _record_manifest([bin_dir], dry_run=False, log_fn=None)
        lines = manifest.read_text(encoding="utf-8").splitlines()
        entries = {line.split("\t", 1)[0] for line in lines}
        assert ".local/bin/theme" in entries, entries
        assert ".local/bin/desktop-theme" in entries, entries
        assert all(len(line.split("\t")) == 2 for line in lines), lines

    print("[jinn-manifest-test] PASS regular files and symlinks are uninstallable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
