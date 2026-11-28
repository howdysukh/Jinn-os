"""Offline tests for updater payload handling and desktop refresh.

No network is used and no real home directory is changed.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import stat
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from updater import cli  # noqa: E402


def make_bundle(root: Path) -> Path:
    stage = root / "stage"
    stage.mkdir()
    script = stage / "desktop-new"
    script.write_text("#!/bin/sh\necho {{JINN_HOME}}\n", encoding="utf-8")
    script.chmod(0o755)
    config = stage / "config.ini"
    config.write_text("monitor = ${env:MONITOR:}\n", encoding="utf-8")
    config.chmod(0o644)

    archive = root / "update.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        for source, arcname in (
            (script, ".local/bin/desktop-new"),
            (config, ".config/polybar/config.ini"),
        ):
            info = bundle.gettarinfo(str(source), arcname=arcname)
            info.mode = stat.S_IMODE(source.stat().st_mode)
            with source.open("rb") as handle:
                bundle.addfile(info, handle)
    return archive


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["HOME"] = str(root / "home")
        os.environ["XDG_CONFIG_HOME"] = str(root / "config")
        os.environ["XDG_STATE_HOME"] = str(root / "state")
        os.environ["XDG_CACHE_HOME"] = str(root / "cache")
        target_home = root / "home"
        target_home.mkdir()

        assert cli._allowed(".local/bin/desktop-polybar"), cli.ALLOWED_PREFIXES
        assert cli._allowed(".config/i3/config.tmpl"), cli.ALLOWED_PREFIXES
        assert cli._allowed(".config/polybar/config.ini"), cli.ALLOWED_PREFIXES
        assert not cli._allowed(".ssh/id_rsa"), cli.ALLOWED_PREFIXES
        print("[jinn-updater-test] PASS dotfile and script paths are allowed")

        extracted = cli._extract_archive(make_bundle(root), root / "payload")
        mapping = cli._strip_common_root(extracted, root / "payload")
        assert set(mapping) == {".local/bin/desktop-new", ".config/polybar/config.ini"}, mapping
        print("[jinn-updater-test] PASS archive maps to home-relative paths")

        script_dest = target_home / ".local/bin/desktop-new"
        cli._copy_atomic(mapping[".local/bin/desktop-new"], script_dest)
        assert script_dest.stat().st_mode & 0o777 == 0o755, oct(script_dest.stat().st_mode)
        assert "{{JINN_HOME}}" not in script_dest.read_text(encoding="utf-8")
        assert str(target_home) in script_dest.read_text(encoding="utf-8")
        print("[jinn-updater-test] PASS executable mode and home token are preserved")

        fix_input = target_home / ".local/bin/desktop-fix-input"
        fix_input.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fix_input.chmod(0o755)

        calls: list[list[str]] = []
        original_quiet = cli._run_quiet
        original_running = cli._process_running
        original_which = cli.shutil.which
        try:
            cli._run_quiet = lambda argv, **_kwargs: calls.append(list(argv))  # type: ignore[assignment]
            cli._process_running = lambda _name: True  # type: ignore[assignment]
            cli.shutil.which = lambda name: f"/usr/bin/{name}"  # type: ignore[assignment]
            cli._refresh_desktop()
        finally:
            cli._run_quiet = original_quiet  # type: ignore[assignment]
            cli._process_running = original_running  # type: ignore[assignment]
            cli.shutil.which = original_which  # type: ignore[assignment]

        assert ["i3-msg", "reload"] in calls, calls
        assert ["polybar-msg", "cmd", "restart"] in calls, calls
        assert any(call[0].endswith("desktop-fix-input") for call in calls), calls
        print("[jinn-updater-test] PASS refreshes i3, Polybar and keyboard input")

        assert cli._version_key("v0.2.0") == cli._version_key("0.2.0")
        print("[jinn-updater-test] PASS version tags compare without the v prefix")

        # Full offline update flow with GitHub calls stubbed.
        flow = root / "flow"
        flow.mkdir()
        os.environ["HOME"] = str(flow / "home")
        os.environ["XDG_CONFIG_HOME"] = str(flow / "config")
        os.environ["XDG_STATE_HOME"] = str(flow / "state")
        os.environ["XDG_CACHE_HOME"] = str(flow / "cache")
        (flow / "home").mkdir()

        release = cli.github.Release(
            tag_name="v0.2.0",
            name="Universal desktop update",
            prerelease=False,
            html_url="https://example.invalid/release",
            assets=(
                {
                    "name": "jinn-os.tar.gz",
                    "browser_download_url": "https://example.invalid/jinn-os.tar.gz",
                },
            ),
        )
        archive = make_bundle(flow)
        refreshed: list[bool] = []
        originals = (
            cli.github.fetch_releases,
            cli.github.download_asset,
            cli.github.auth_token,
            cli._current_version,
            cli._refresh_desktop,
        )
        try:
            cli.github.fetch_releases = lambda *_a, **_kw: [release]  # type: ignore[assignment]
            cli.github.download_asset = lambda *_a, **_kw: archive  # type: ignore[assignment]
            cli.github.auth_token = lambda: None  # type: ignore[assignment]
            cli._current_version = lambda: "0.1.0"  # type: ignore[assignment]
            cli._refresh_desktop = lambda: refreshed.append(True)  # type: ignore[assignment]
            args = argparse.Namespace(
                repo=None,
                channel=None,
                check=False,
                force=False,
                dry_run=False,
                yes=True,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                result = cli.run_update(args)
        finally:
            (
                cli.github.fetch_releases,
                cli.github.download_asset,
                cli.github.auth_token,
                cli._current_version,
                cli._refresh_desktop,
            ) = originals

        assert result == 0, result
        assert refreshed == [True], refreshed
        installed = flow / "home" / ".local/bin/desktop-new"
        assert installed.is_file(), installed
        assert installed.stat().st_mode & 0o777 == 0o755
        version_file = flow / "state" / "jinn-os" / "version"
        assert version_file.read_text(encoding="utf-8").strip() == "0.2.0"
        print("[jinn-updater-test] PASS offline release applies files and refreshes desktop")

    print("[jinn-updater-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
