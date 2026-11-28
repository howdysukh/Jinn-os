"""Mock test for touchpad discovery in the bundled gesture daemon."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCRIPT = ROOT / "dotfiles" / ".local" / "bin" / "gestures"
# SourceFileLoader is required because the bundled script has no .py suffix.
loader = importlib.machinery.SourceFileLoader("jinn_gestures_under_test", str(SCRIPT))
spec = importlib.util.spec_from_loader(loader.name, loader)
assert spec is not None and spec.loader is not None
gestures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gestures)


def main() -> int:
    original_run = gestures.subprocess.run
    original_read_text = Path.read_text
    try:
        gestures.subprocess.run = lambda *args, **kwargs: SimpleNamespace(  # type: ignore[assignment]
            stdout=(
                "Device:           Generic Touchpad\n"
                "Kernel:           /dev/input/event7\n"
                "Capabilities:     pointer gesture\n\n"
            ),
            stderr="",
            returncode=0,
        )
        found = gestures.touchpad_device()
        assert found == "/dev/input/event7", found
        print("[jinn-gestures-test] PASS libinput identifies the touchpad node")

        gestures.subprocess.run = lambda *args, **kwargs: SimpleNamespace(  # type: ignore[assignment]
            stdout="Device: USB Mouse\nKernel: /dev/input/event2\nCapabilities: pointer\n\n",
            stderr="",
            returncode=0,
        )
        Path.read_text = lambda self, *args, **kwargs: ""  # type: ignore[assignment]
        with tempfile.TemporaryDirectory() as tmp:
            gestures.CONFIG = Path(tmp) / "gestures.conf"  # type: ignore[assignment]
            found = gestures.touchpad_device()
        assert found == "", found
        print("[jinn-gestures-test] PASS no hard-coded event number when no pad is found")

        gestures.CONFIG_VALUES = dict(gestures.DEFAULT_CONFIG)
        assert gestures.gesture_key("swipe", 3, [4.0, 18.0]) == "swipe3_down"
        assert gestures.gesture_key("pinch", 4, [0.75, 1.30]) == "pinch_out"
        assert gestures.gesture_key("pinch", 4, [0.75, 1.00]) == "pinch_in"
        print("[jinn-gestures-test] PASS accumulated swipes and pinch ranges map to actions")
    finally:
        gestures.subprocess.run = original_run  # type: ignore[assignment]
        Path.read_text = original_read_text  # type: ignore[assignment]

    print("[jinn-gestures-test] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
