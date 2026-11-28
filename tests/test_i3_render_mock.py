"""Mock test for rendering the riced i3 config. No real home is changed."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import files  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / "home"
        i3 = home / ".config" / "i3"
        themes = home / ".local" / "share" / "desktop-themes"
        (i3).mkdir(parents=True)
        theme_dir = themes / "themes" / "tokyo-night"
        theme_dir.mkdir(parents=True)
        (themes / "current").write_text("tokyo-night\n", encoding="utf-8")

        bundled = ROOT / "dotfiles" / ".config" / "i3" / "config.tmpl"
        (i3 / "config.tmpl").write_text(bundled.read_text(encoding="utf-8"), encoding="utf-8")
        (theme_dir / "i3.conf").write_text(
            'NAME="tokyo-night"\nBG="#1a1b26"\nSURFACE="#24283b"\nFG="#c0caf5"\n'
            'DIM="#8a93b5"\nACCENT="#7aa2f7"\nACCENT2="#bb9af7"\nURGENT="#f7768e"\n',
            encoding="utf-8",
        )
        (i3 / "config").write_text("# default i3-config-wizard output\n", encoding="utf-8")

        files.home = lambda: home  # type: ignore[assignment]
        files.state_dir = lambda: root / "state"  # type: ignore[assignment]
        files.log = lambda _message: None  # type: ignore[assignment]

        changed = files.render_i3_config(log_fn=None)
        assert changed, "expected the default config to be replaced"
        rendered = (i3 / "config").read_text(encoding="utf-8")
        assert "exec --no-startup-id desktop-polybar desktop" in rendered, rendered
        assert "output eDP-1" not in rendered, rendered
        assert "client.focused          #7aa2f7 #1a1b26 #c0caf5" in rendered, rendered
        assert "__ACCENT__" not in rendered and "{{JINN_HOME}}" not in rendered, rendered
        print("[jinn-i3-render-test] PASS renders the riced config from the active theme")

        assert not files.render_i3_config(log_fn=None), "second render should be a no-op"
        print("[jinn-i3-render-test] PASS skips an identical config")

        assert files.render_i3_config(dry_run=True, log_fn=None) is False
        print("[jinn-i3-render-test] PASS dry-run leaves the config alone")
    print("[jinn-i3-render-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
