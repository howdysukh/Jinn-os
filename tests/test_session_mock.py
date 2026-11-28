"""Mock test for login-session registration. No system file is changed."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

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

        installs: list[tuple[Path, str, int]] = []
        real_installer = files._install_system_file

        def record(destination: Path, content: str, mode: int, log_fn) -> None:
            installs.append((Path(destination), content, mode))

        files._install_system_file = record  # type: ignore[assignment]
        try:
            files.install_session_files(dry_run=False, log_fn=None)
        finally:
            files._install_system_file = real_installer  # type: ignore[assignment]
        destinations = {destination for destination, _content, _mode in installs}
        assert files.JINN_SESSIONS_DIR / "jinn.desktop" in destinations, destinations
        assert files.LIGHTDM_DROPIN in destinations, destinations
        assert installs[0][1] == files.JINN_SESSION_SCRIPT and installs[0][2] == 0o755
        assert all(mode == 0o644 for _path, _content, mode in installs[1:]), installs
        general, seat = files.LIGHTDM_DROPIN_CONTENT.split("[Seat:*]")
        assert "sessions-directory=/usr/local/share/jinn-os/sessions" in general
        assert "user-session=jinn" in seat
        print("[jinn-session-test] PASS installs private session dir and LightDM drop-in")
    print("[jinn-session-test] OK")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        dmrc = home / ".dmrc"
        dmrc.write_text(
            "[Desktop]\nSession=xfce\nLanguage=en_IN\n\n[Other]\nKey=value\n",
            encoding="utf-8",
        )
        files.home = lambda: home  # type: ignore[assignment]
        files.state_dir = lambda: root / "state"  # type: ignore[assignment]
        files.config_dir = lambda: root / "config"  # type: ignore[assignment]

        files.set_default_session(log_fn=None)
        updated = dmrc.read_text(encoding="utf-8")
        assert "Session=jinn" in updated, updated
        assert "Language=en_IN" in updated and "[Other]" in updated, updated
        previous = (root / "config" / "previous-session").read_text(encoding="utf-8")
        assert previous == "xfce\n", previous
        print("[jinn-session-test] PASS sets Jinn default and saves previous session")

        files.set_default_session(dry_run=True, log_fn=None)
        assert dmrc.read_text(encoding="utf-8") == updated
        print("[jinn-session-test] PASS dry-run leaves .dmrc alone")

        dmrc.unlink()
        files.set_default_session(log_fn=None)
        assert dmrc.read_text(encoding="utf-8") == "[Desktop]\nSession=jinn\n"
        no_previous = (root / "config" / "previous-session").read_text(encoding="utf-8")
        assert no_previous == "__none__\n", no_previous
        print("[jinn-session-test] PASS creates .dmrc when missing")

        marker = root / "config" / "previous-session"
        marker.write_text("", encoding="utf-8")
        dmrc.write_text("[Desktop]\nSession=xfce\n", encoding="utf-8")
        files.set_default_session(log_fn=None)
        assert marker.read_text(encoding="utf-8") == "xfce\n", marker.read_text()
        print("[jinn-session-test] PASS fills an empty previous-session marker")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
