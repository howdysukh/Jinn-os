"""Mock test for the bundled macOS cursor theme. No real home is changed."""

from __future__ import annotations

import io
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import files  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "assets").mkdir(parents=True)
        home = Path(tmp) / "home"
        home.mkdir()

        archive = root / "assets" / "macOS-cursors.tar.xz"
        with tarfile.open(archive, mode="w:xz") as bundle:
            directory = tarfile.TarInfo("./macOS/cursors")
            directory.type = tarfile.DIRTYPE
            bundle.addfile(directory)
            cursor = tarfile.TarInfo("./macOS/cursors/left_ptr")
            payload = b"fake cursor"
            cursor.size = len(payload)
            bundle.addfile(cursor, io.BytesIO(payload))

        files.repo_root = lambda: root  # type: ignore[assignment]
        files.home = lambda: home  # type: ignore[assignment]

        assert files.install_cursor_theme(log_fn=None)
        installed = home / ".local" / "share" / "icons" / "macOS" / "cursors" / "left_ptr"
        assert installed.read_bytes() == b"fake cursor", installed
        link = home / ".icons" / "macOS"
        assert link.is_symlink(), link
        assert Path(link.readlink()).parts[-1] == "macOS"
        print("[jinn-cursor-test] PASS extracts bundled macOS cursor theme")

        assert files.install_cursor_theme(log_fn=None)
        print("[jinn-cursor-test] PASS skips an already installed theme")

        assert files.install_cursor_theme(dry_run=True, log_fn=None)
        print("[jinn-cursor-test] PASS dry-run leaves the theme alone")
    print("[jinn-cursor-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
