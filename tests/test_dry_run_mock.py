"""Mock test proving the installer dry run is completely read-only."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import files  # noqa: E402
from installer import packages as pkgmod  # noqa: E402


def snapshot(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
    }


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / "home"
        home.mkdir()
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
            os.environ.pop(name, None)
        os.environ["HOME"] = str(home)

        def forbidden(*_args, **_kwargs):
            raise AssertionError("dry run tried to run an external command")

        original_run = files.run
        files.run = forbidden  # type: ignore[assignment]
        try:
            before = snapshot(home)
            files.install_user_files(
                dry_run=True,
                include_chromium=True,
                manifests=pkgmod.load_manifests(),
                log_fn=lambda _message: None,
            )
            after = snapshot(home)
        finally:
            files.run = original_run  # type: ignore[assignment]

        assert before == after, sorted(after - before)
        assert before == set(), sorted(before)

    print("[jinn-dry-run-test] PASS dry run creates no files, directories or log entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
