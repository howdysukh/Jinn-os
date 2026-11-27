#!/usr/bin/env bash
# Local verification for the Jinn OS repository.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FAIL=0

note() { printf '[jinn-verify] %s\n' "$1"; }
bad()  { printf '[jinn-verify] FAIL: %s\n' "$1" >&2; FAIL=1; }

note "checking shell syntax"
while IFS= read -r f; do
    bash -n "$f" || bad "shell syntax: ${f#$ROOT/}"
done < <(find "$ROOT" -type f \( -name '*.sh' -o -name 'install' \) -not -path '*/.git/*')

note "checking Python syntax"
while IFS= read -r f; do
    python3 -m py_compile "$f" || bad "python syntax: ${f#$ROOT/}"
done < <(find "$ROOT" -type f -name '*.py' -not -path '*/.git/*')

note "checking disk workflow with mock commands"
python3 "$ROOT/tests/test_disks_mock.py" || bad "disk workflow mock tests"

note "checking GUI navigation"
python3 "$ROOT/tests/test_gui_nav.py" || bad "GUI navigation tests"

note "checking login session registration"
python3 "$ROOT/tests/test_session_mock.py" || bad "login session tests"

note "checking YAML manifests"
python3 - "$ROOT" <<'PY' || bad "YAML manifests"
import sys
from pathlib import Path
root = Path(sys.argv[1])
try:
    import yaml
except ImportError:
    print("PyYAML not installed; skipping manifest parse")
    raise SystemExit(0)
for path in root.glob("packages/*.yml"):
    with path.open() as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict) or "packages" not in data:
        raise SystemExit(f"bad manifest: {path}")
PY

note "checking symlinks"
while IFS= read -r link; do
    target="$(readlink -f "$link" 2>/dev/null || true)"
    [ -e "$target" ] || bad "broken symlink: ${link#$ROOT/}"
done < <(find "$ROOT" -type l -not -path '*/.git/*')

note "checking portable home token"
if [ "$(grep -rIl '{{JINN_HOME}}' "$ROOT" --exclude-dir=.git 2>/dev/null | wc -l)" -eq 0 ]; then
    bad "no {{JINN_HOME}} placeholders found; installer must expand these"
fi

if [ "$FAIL" -eq 0 ]; then
    note "OK"
else
    note "completed with failures"
fi
exit "$FAIL"
