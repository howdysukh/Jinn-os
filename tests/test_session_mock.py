"""Mock test for login-session registration. No system file is changed."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import files  # noqa: E402


class FakeResult:
    returncode = 0
    stdout = ""
    stderr = ""


def main() -> int:
    calls: list[tuple[str, ...]] = []
    files.run = lambda argv, **_kwargs: calls.append(tuple(argv)) or FakeResult()  # type: ignore[assignment]
    files.log = lambda _message: None  # type: ignore[assignment]

    with tempfile.TemporaryDirectory() as tmp:
        destination = Path(tmp) / "jinn.desktop"
        files._install_system_file(destination, files.JINN_SESSION_DESKTOP, 0o644, None)
        assert calls and calls[-1][-1] == str(destination), calls
        assert "install" in calls[-1] and "-D" in calls[-1], calls
        print("[jinn-session-test] PASS installs Jinn session entry")

        calls.clear()
        destination.write_text("[Desktop Entry]\nName=Other Desktop\n", encoding="utf-8")
        files._install_system_file(destination, files.JINN_SESSION_DESKTOP, 0o644, None)
        assert not calls, calls
        assert "Other Desktop" in destination.read_text(encoding="utf-8")
        print("[jinn-session-test] PASS never overwrites a foreign session file")

    calls.clear()
    files.install_session_files(dry_run=True, log_fn=None)
    assert not calls, calls
    print("[jinn-session-test] PASS dry-run writes nothing")
    print("[jinn-session-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
