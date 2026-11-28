"""Fresh-user end-to-end simulation for Jinn OS.

Runs the real CLI installer against a temporary HOME with apt, dpkg and system
commands stubbed. No package, system file or live desktop is changed.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class FakeResult:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


def fake_run(argv, **_kwargs):
    argv = [str(part) for part in argv]
    if "apt-cache" in argv and "policy" in argv:
        name = argv[-1]
        return FakeResult(
            f"{name}:\n  Candidate: 1.0\n  Version table:\n    1.0 100 /debian stable\n"
        )
    if "apt-cache" in argv and "show" in argv:
        return FakeResult(
            "Package: test\nVersion: 1.0\nDepends: libc6\nDescription-en: Simulated package\n"
        )
    if "dpkg-query" in argv:
        return FakeResult()
    if "apt-get" in argv or "lscpu" in argv or "lspci" in argv or "lsusb" in argv:
        return FakeResult("Simulated output\n")
    if "findmnt" in argv:
        return FakeResult("/dev/sda1\n")
    if "systemctl" in argv:
        return FakeResult()
    return FakeResult()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[jinn-fresh-user] PASS {message}")


def text_files(root: Path):
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if path.stat().st_size > 2_000_000:
                continue
            yield path, path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="jinn-fresh-") as tmp:
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        env = {
            "HOME": str(home),
            "USER": "freshuser",
            "LOGNAME": "freshuser",
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_STATE_HOME": str(home / ".local" / "state"),
            "PYTHONPATH": str(ROOT),
            "PATH": os.environ["PATH"],
        }
        os.environ.update(env)
        for key in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR"):
            os.environ.pop(key, None)

        from installer import apt as aptmod, cli, cleanup, files, hardware, system

        # Stub package/system commands; keep all user-file logic real.
        for module in (system, aptmod, files, cleanup, hardware):
            module.run = fake_run  # type: ignore[assignment]
        files._install_system_file = (  # type: ignore[assignment]
            lambda destination, content, mode, log_fn: True
        )
        files.FOREIGN_SESSIONS = ()
        files.JINN_SESSIONS_DIR = root / "system" / "sessions"
        files.LIGHTDM_DROPIN = root / "system" / "lightdm.conf"
        files.NM_DROPIN = root / "system" / "networkmanager.conf"
        files.DISABLED_SESSIONS_DIR = root / "system" / "disabled-sessions"

        print("[jinn-fresh-user] Running full CLI flow as a new user (packages stubbed)")
        installer = cli.TerminalInstaller(dry_run=False, auto_yes=True)
        check(installer.run() == 0, "full CLI install flow completed")

        expected = [
            home / ".dmrc",
            home / ".xinitrc",
            home / ".config/i3/config",
            home / ".config/polybar/config.ini",
            home / ".config/rofi/config.rasi",
            home / ".local/bin/desktop-theme",
            home / ".local/bin/desktop-tap-to-click",
            home / ".local/bin/desktop-tray-applets",
            home / ".local/bin/jinn-chromium",
            home / ".local/share/icons/macOS",
            home / ".icons/macOS",
            home / ".config/systemd/user/default.target.wants/jinn-overlay.service",
            home / ".config/systemd/user/timers.target.wants/jinn-update.timer",
            home / ".local/state/jinn-os/installed-files.sha256",
            home / ".local/state/jinn-os/install.log",
        ]
        for path in expected:
            check(
                path.exists() or path.is_symlink(),
                f"created {path.relative_to(home)}",
            )

        dmrc = (home / ".dmrc").read_text(encoding="utf-8")
        check("Session=jinn" in dmrc, "default login session is Jinn")
        marker = (home / ".config/jinn-os/previous-session").read_text(encoding="utf-8")
        check(marker == "__none__\n", "fresh user has a reversible no-session marker")

        i3_config = (home / ".config/i3/config").read_text(encoding="utf-8")
        check("desktop-polybar desktop" in i3_config, "rendered i3 config starts portable Polybar")
        check("desktop-fix-input" in i3_config, "rendered i3 config resets keyboard input")
        check("output eDP-1" not in i3_config, "rendered i3 config has no laptop-only monitor")
        check('input "type:touchpad"' not in i3_config, "no Sway-only i3 syntax")
        check("__BG__" not in i3_config, "i3 theme placeholders were expanded")
        if shutil.which("i3"):
            parsed = subprocess.run(
                ["i3", "-C", "-c", str(home / ".config/i3/config")],
                capture_output=True,
                text=True,
            )
            check(parsed.returncode == 0, "fresh-user i3 config parses with i3 -C")
        else:
            print("[jinn-fresh-user] SKIP i3 -C (i3 not installed)")

        leaky = [
            path.relative_to(home).as_posix()
            for path, content in text_files(home)
            if "{{JINN_HOME}}" in content or "__JINN" in content
        ]
        check(not leaky, f"no unrendered tokens (found: {leaky})")

        broken = [
            path.relative_to(home).as_posix()
            for path in home.rglob("*")
            if path.is_symlink() and not path.exists()
        ]
        check(not broken, f"no broken symlinks (found: {broken})")

        executables = [
            path for path in (home / ".local/bin").iterdir()
            if path.is_file() and not path.is_symlink()
        ]
        non_exec = [p.name for p in executables if not os.access(p, os.X_OK)]
        check(not non_exec, f"all bundled launchers are executable (bad: {non_exec})")

        for path in (home / ".local/bin").iterdir():
            if path.is_symlink() or not path.is_file():
                continue
            first = path.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
            if first and "python" in first[0]:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        check(True, "all Python launchers parse")

        check(not (home / ".config/xfce4").exists(), "no XFCE config copied")
        check(not (home / ".config/Thunar").exists(), "no Thunar config copied")

        chromium_desktop = (home / ".local/share/applications/chromium.desktop").read_text(
            encoding="utf-8"
        )
        check("jinn-chromium" in chromium_desktop, "Chromium launcher uses jinn-chromium")
        check("TryExec=/usr/bin/chromium" in chromium_desktop, "Chromium entry is hidden when absent")

        manifest = (home / ".local/state/jinn-os/installed-files.sha256").read_text(
            encoding="utf-8"
        ).splitlines()
        missing = []
        for line in manifest:
            relative = line.split("\t", 1)[0]
            target = home / relative
            if not (target.is_file() or target.is_symlink()):
                missing.append(relative)
        check(not missing, f"uninstall manifest covers existing paths (missing: {missing})")

        # Reversibility: run a path-rewritten uninstall.sh in the same sandbox.
        sandbox_root = root / "sandbox"
        sandbox_root.mkdir()
        uninstall = sandbox_root / "uninstall.sh"
        content = (ROOT / "uninstall.sh").read_text(encoding="utf-8")
        replacements = {
            "/usr/local/bin/jinn-session": str(root / "system/usr/local/bin/jinn-session"),
            "/usr/share/xsessions/jinn.desktop": str(root / "system/usr/share/xsessions/jinn.desktop"),
            "/usr/local/share/jinn-os/sessions/jinn.desktop": str(
                root / "system/usr/local/share/jinn-os/sessions/jinn.desktop"
            ),
            "/etc/lightdm/lightdm.conf.d/50-jinn-os.conf": str(
                root / "system/etc/lightdm/lightdm.conf.d/50-jinn-os.conf"
            ),
            "/etc/NetworkManager/conf.d/50-jinn-network.conf": str(
                root / "system/etc/NetworkManager/conf.d/50-jinn-network.conf"
            ),
            "/var/lib/jinn-os/disabled-sessions": str(root / "system/var/lib/jinn-os/disabled-sessions"),
            "/etc/network/interfaces": str(root / "system/etc/network/interfaces"),
        }
        for old, new in replacements.items():
            content = content.replace(old, new)
        uninstall.write_text(content, encoding="utf-8")
        uninstall.chmod(0o755)
        helper_dir = sandbox_root / "scripts" / "lib"
        helper_dir.mkdir(parents=True, exist_ok=True)
        (helper_dir / "resolve-user.sh").write_text(
            (ROOT / "scripts" / "lib" / "resolve-user.sh").read_text(encoding="utf-8"),
            encoding="utf-8",
        )

        for path in replacements.values():
            candidate = Path(path)
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.write_text("# Managed by Jinn OS\n", encoding="utf-8")

        fake_bin = root / "fake-bin"
        fake_bin.mkdir()
        fake_sudo = fake_bin / "sudo"
        fake_sudo.write_text(
            '#!/bin/sh\nif [ "$1" = "-n" ]; then shift; fi\nexec "$@"\n',
            encoding="utf-8",
        )
        fake_sudo.chmod(0o755)
        os.environ["PATH"] = f"{fake_bin}:{env['PATH']}"
        os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
        uninstalled = subprocess.run(
            ["bash", str(uninstall), "--yes"],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
        )
        check(uninstalled.returncode == 0, "sandboxed uninstall completed")

        check(not (home / ".icons/macOS").is_symlink(), "uninstall removed cursor symlink")
        check(
            not (home / ".config/jinn-os/previous-session").exists(),
            "uninstall removed session marker",
        )
        final_dmrc = (home / ".dmrc").read_text(encoding="utf-8")
        check("Session=jinn" not in final_dmrc, "uninstall cleared the Jinn session setting")
        check(not (home / ".config/i3/config").exists(), "uninstall removed managed i3 config")
        backups = list((home / ".local/state/jinn-os/uninstall-backups").rglob("*"))
        check(bool(backups), "uninstall kept backups of removed files")

    print("[jinn-fresh-user] ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
