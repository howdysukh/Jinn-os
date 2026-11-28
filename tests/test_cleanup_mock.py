"""Mock test for other-desktop detection and cleanup.

Uses a temporary HOME and fake dpkg/apt commands; nothing is purged for real.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import cleanup  # noqa: E402


class FakeResult:
    def __init__(self, stdout: str = "") -> None:
        self.stdout = stdout
        self.stderr = ""
        self.returncode = 0


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.environ["HOME"] = str(home)

        xfce = home / ".config" / "xfce4"
        xfce.mkdir(parents=True)
        (xfce / "xfconf").write_text("<channel/>", encoding="utf-8")
        thunar = home / ".config" / "Thunar"
        thunar.mkdir(parents=True)
        (thunar / "uca.xml").write_text("<config/>", encoding="utf-8")
        autostart = home / ".config" / "autostart"
        autostart.mkdir(parents=True)
        foreign_entry = autostart / "xfce-settings.desktop"
        foreign_entry.write_text(
            "[Desktop Entry]\nName=Settings\nExec=xfce4-settings-manager\n",
            encoding="utf-8",
        )
        own_entry = autostart / "jinn.desktop"
        own_entry.write_text(
            "[Desktop Entry]\nName=Jinn\nExec=desktop-theme apply\n",
            encoding="utf-8",
        )
        jinn_config = home / ".config" / "i3"
        jinn_config.mkdir(parents=True)
        (jinn_config / "config").write_text("exec desktop-polybar desktop\n", encoding="utf-8")

        calls: list[list[str]] = []

        def fake_run(argv, **_kwargs):  # type: ignore[no-untyped-def]
            calls.append(list(argv))
            if argv[0] == "dpkg-query":
                return FakeResult(
                    "installed xfce4\n"
                    "installed xfce4-desktop\n"
                    "installed i3\n"
                    "deinstall lightdm\n"
                )
            return FakeResult("purged\n")

        original_run = cleanup.run
        cleanup.run = fake_run  # type: ignore[assignment]
        try:
            found = cleanup.detect()
            assert found.packages == ["xfce4", "xfce4-desktop"], found.packages
            assert [p.as_posix() for p in found.config_dirs] == [
                ".config/xfce4", ".config/Thunar"
            ], found.config_dirs
            assert [p.name for p in found.autostart_files] == [
                "xfce-settings.desktop"
            ], found.autostart_files
            assert found.any()
            lines = "\n".join(found.display_lines())
            assert "xfce4 (XFCE)" in lines
            assert "Configuration" in lines

            cleanup.clean(found, dry_run=True, log_fn=lambda _msg: None)
            assert xfce.exists() and thunar.exists() and foreign_entry.exists()
            assert not any("apt-get" in call for call in calls), calls

            cleanup.clean(found, remove_packages=True, dry_run=False, log_fn=lambda _msg: None)
        finally:
            cleanup.run = original_run  # type: ignore[assignment]

        assert not xfce.exists(), "XFCE config was not removed"
        assert not thunar.exists(), "Thunar config was not removed"
        assert not foreign_entry.exists(), "foreign autostart was not removed"
        assert own_entry.exists(), "Jinn autostart was removed"
        assert (jinn_config / "config").read_text().startswith("exec desktop-polybar")

        backups = list((home / ".local" / "state" / "jinn-os" / "backups").rglob("*"))
        assert any(path.name == "xfconf" for path in backups), "no config backup"
        assert any(path.name == "xfce-settings.desktop" for path in backups), "no autostart backup"

        purge = [call for call in calls if "purge" in call]
        assert len(purge) == 1, purge
        assert purge[0][-3:] == ["--", "xfce4", "xfce4-desktop"], purge[0]
        assert "autoremove" not in " ".join(purge[0]), purge[0]
        assert "sudo" in purge[0] and "-n" in purge[0], purge[0]

    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.environ["HOME"] = str(home)
        os.environ["XDG_STATE_HOME"] = str(home / ".local" / "state")
        kdeglobals = home / ".config" / "kdeglobals"
        kdeglobals.parent.mkdir(parents=True)
        kdeglobals.write_text("[General]\n", encoding="utf-8")
        found = cleanup.ForeignDesktop(config_dirs=[Path(".config/kdeglobals")])
        cleanup.clean(found, remove_packages=False, dry_run=False, log_fn=lambda _msg: None)
        assert not kdeglobals.exists(), "single-file KDE config was not removed"
        backups = list((home / ".local" / "state" / "jinn-os" / "backups").rglob("kdeglobals"))
        assert backups, "single-file KDE config was not backed up"

    print("[jinn-cleanup-test] PASS detection, dry run, backups and purge safety")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
