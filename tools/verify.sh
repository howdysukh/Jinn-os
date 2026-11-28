#!/usr/bin/env bash
# Local verification for the Jinn OS repository.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FAIL=0

note() { printf '[jinn-verify] %s\n' "$1"; }
bad()  { printf '[jinn-verify] FAIL: %s\n' "$1" >&2; FAIL=1; }

shebang_is() {
    local file="$1" needle="$2"
    [ -f "$file" ] && [ ! -L "$file" ] || return 1
    head -n 1 "$file" 2>/dev/null | grep -q "$needle"
}

note "checking shell syntax"
while IFS= read -r f; do
    bash -n "$f" || bad "shell syntax: ${f#$ROOT/}"
done < <(
    {
        find "$ROOT" -type f \( -name '*.sh' -o -name 'install' \) -not -path '*/.git/*'
        find "$ROOT/dotfiles/.local/bin" -type f -not -type l 2>/dev/null
    } | sort -u | while IFS= read -r candidate; do
        if shebang_is "$candidate" 'bash' || [[ "$candidate" == *.sh || "$candidate" == */install ]]; then
            printf '%s\n' "$candidate"
        fi
    done
)

note "checking Python syntax"
while IFS= read -r f; do
    python3 -m py_compile "$f" || bad "python syntax: ${f#$ROOT/}"
done < <(
    {
        find "$ROOT" -type f -name '*.py' -not -path '*/.git/*'
        find "$ROOT/dotfiles/.local/bin" -type f 2>/dev/null
        printf '%s\n' "$ROOT/jinn"
    } | sort -u | while IFS= read -r candidate; do
        if shebang_is "$candidate" 'python' || [[ "$candidate" == *.py ]]; then
            printf '%s\n' "$candidate"
        fi
    done
)

note "checking installer mock tests"
for test_file in test_cleanup_mock.py test_session_mock.py test_i3_render_mock.py \
                 test_cursor_mock.py test_manifest_mock.py test_dry_run_mock.py \
                 test_fresh_user_smoke.py test_gui_nav.py test_gestures_mock.py; do
    python3 "$ROOT/tests/$test_file" || bad "$test_file"
done

note "checking install.sh dry-run bootstrap"
bootstrap_dir="$(mktemp -d)"
mkdir -p "$bootstrap_dir/bin"
: > "$bootstrap_dir/sudo.log"
cat > "$bootstrap_dir/bin/sudo" <<'SUDO'
#!/bin/sh
printf '%s\n' "$*" >> "$SUDO_LOG"
exit 99
SUDO
chmod +x "$bootstrap_dir/bin/sudo"
(
    cd "$ROOT"
    SUDO_LOG="$bootstrap_dir/sudo.log" \
    PATH="$bootstrap_dir/bin:$PATH" \
    HOME="$bootstrap_dir" \
    XDG_CONFIG_HOME="$bootstrap_dir/.config" \
    XDG_DATA_HOME="$bootstrap_dir/.local/share" \
    XDG_CACHE_HOME="$bootstrap_dir/.cache" \
    XDG_STATE_HOME="$bootstrap_dir/.local/state" \
        ./install.sh --cli --dry-run --yes >"$bootstrap_dir/out" 2>"$bootstrap_dir/err"
) || bad "install.sh dry-run bootstrap failed"
if [ -s "$bootstrap_dir/sudo.log" ]; then
    bad "install.sh dry run tried to use sudo"
fi
bootstrap_entries="$(find "$bootstrap_dir" -mindepth 1 \
    ! -path "$bootstrap_dir/bin" ! -path "$bootstrap_dir/bin/*" \
    ! -name sudo.log ! -name out ! -name err | wc -l)"
if [ "$bootstrap_entries" -ne 0 ]; then
    bad "install.sh dry run created $bootstrap_entries home entries"
fi
rm -rf -- "$bootstrap_dir"

note "checking YAML manifests"
python3 - "$ROOT" <<'PY' || bad "YAML manifests"
import sys
from pathlib import Path
root = Path(sys.argv[1])
try:
    import yaml
except ImportError as exc:
    raise SystemExit("PyYAML is required to verify package manifests") from exc
names = set()
for path in root.glob("packages/*.yml"):
    with path.open() as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict) or "packages" not in data:
        raise SystemExit(f"bad manifest: {path}")
    for item in data["packages"] or []:
        if isinstance(item, dict) and item.get("name"):
            names.add(str(item["name"]))
required = {
    "i3", "polybar", "rofi", "lightdm", "lightdm-gtk-greeter", "pcmanfm",
    "xfce4-settings", "network-manager", "wpasupplicant", "iw", "python3-gi-cairo",
    "libglib2.0-bin", "libdbus-glib-1-2", "gir1.2-notify-0.7",
    "gir1.2-polkit-1.0", "gir1.2-secret-1", "libgtk-layer-shell0",
    "fonts-dejavu", "fonts-dejavu-extra", "xdotool", "xinput",
}
missing = sorted(required - names)
if missing:
    raise SystemExit("missing required packages in manifests: " + ", ".join(missing))
# xfce4-settings is the single allowed exception: it is only the generic
# Settings app and XSettings daemon, not an XFCE login session.
if any("xfce" in name and name != "xfce4-settings" for name in names):
    raise SystemExit("XFCE session packages must not be installed by Jinn")
PY

note "checking i3 template has no Sway input block"
if grep -Eq '^[[:space:]]*input[[:space:]]+"type:' "$ROOT/dotfiles/.config/i3/config.tmpl"; then
    bad "config.tmpl contains an i3-invalid input block"
fi

note "checking installer never runs disk workflows"
if grep -RnlE 'execute_plan|build_erase_plan|build_dual_boot_plan' \
        --exclude-dir=__pycache__ "$ROOT/installer" "$ROOT/tests" 2>/dev/null | grep -q .; then
    bad "disk install workflow is still present"
fi

note "checking installer safety integration"
if ! grep -q 'enable_network_manager(dry_run=dry_run' "$ROOT/installer/files.py"; then
    bad "installer does not apply the NetworkManager Wi-Fi fix"
fi
if ! grep -q 'autologin-session=jinn' "$ROOT/installer/files.py"; then
    bad "LightDM drop-in does not pin the autologin session"
fi
if grep -q 'Touchpad gestures' "$ROOT/dotfiles/.local/bin/settings"; then
    bad "touchpad gestures are still listed in Start > Settings"
fi
if ! grep -q 'native-settings' "$ROOT/dotfiles/.local/bin/settings"; then
    bad "Start > Settings has no native settings app option"
fi
if ! grep -q 'exec xfce4-settings-manager' "$ROOT/dotfiles/.local/bin/native-settings"; then
    bad "native-settings does not open the generic settings manager"
fi
if ! grep -q 'exec --no-startup-id xfsettingsd' "$ROOT/dotfiles/.config/i3/config.tmpl"; then
    bad "i3 does not start the XSettings daemon for live settings changes"
fi
if grep -q '/dev/input/event3' "$ROOT/dotfiles/.local/bin/gestures"; then
    bad "gesture daemon still guesses a hard-coded input device"
fi
if ! grep -q 'values\[0\] += numbers\[0\]' "$ROOT/dotfiles/.local/bin/gestures"; then
    bad "gesture daemon does not accumulate swipe movement"
fi
if grep -Eq '^[[:space:]]*"xfce4-settings"' "$ROOT/installer/cleanup.py"; then
    bad "foreign-desktop cleanup would purge the Jinn settings manager"
fi
note "checking root/live invocation support"
if grep -q 'Run this script as your normal user' "$ROOT/install.sh"; then
    bad "install.sh still refuses root/live shells"
fi
if grep -q 'Run this as your normal user, not as root' "$ROOT/scripts/repair.sh"; then
    bad "repair.sh still refuses sudo/root"
fi
if ! grep -q 'scripts/lib/resolve-user.sh' "$ROOT/install.sh" \
        || ! grep -q 'scripts/lib/resolve-user.sh' "$ROOT/scripts/repair.sh" \
        || ! grep -q 'scripts/lib/resolve-user.sh' "$ROOT/uninstall.sh"; then
    bad "scripts do not share the target-user resolver"
fi
if ! JINN_TARGET_USER=root bash -c 'source "$1"; [[ "$(resolve_target_user)" == "root" ]]' \
        _ "$ROOT/scripts/lib/resolve-user.sh"; then
    bad "JINN_TARGET_USER override does not work"
fi
if JINN_TARGET_USER=jinn-no-such-user bash -c 'source "$1"; resolve_target_user >/dev/null' \
        _ "$ROOT/scripts/lib/resolve-user.sh"; then
    bad "resolver accepts a nonexistent user"
fi
if ! grep -q 'JINN_TARGET_USER' "$ROOT/README.md"; then
    bad "README does not document the target-user override"
fi
if grep -q 'remove_check.set_active(True)' "$ROOT/installer/app.py"; then
    bad "GUI other-desktop cleanup is enabled by default"
fi
if grep -A3 'def ask_yes' "$ROOT/installer/cli.py" | grep -q 'return True'; then
    bad "--yes silently opts into default-no choices"
fi
if grep -RniE 'disk wiping|device paths must come|destructive disk code|disk modes' \
        --include='*.md' "$ROOT" 2>/dev/null | grep -q .; then
    bad "documentation still describes removed disk workflows"
fi

note "checking mainstream GUI installer"
if grep -q 'NOTHING WILL BE INSTALLED' "$ROOT/installer/app.py"; then
    bad "GUI still shows the dry-run warning"
fi
if ! grep -q 'Dry-run is terminal-only' "$ROOT/install.sh"; then
    bad "install.sh does not reject GUI dry-run"
fi
if ! python3 - "$ROOT" <<'PY' >/dev/null 2>&1
import sys
sys.path.insert(0, sys.argv[1])
from installer.app import main
raise SystemExit(0 if main(["--dry-run"]) == 2 else 1)
PY
then
    bad "GUI dry-run is not rejected"
fi
if ! grep -q 'subtitle.set_halign(Gtk.Align.CENTER)' "$ROOT/installer/app.py"; then
    bad "install screen subtitle is not horizontally centred"
fi

note "checking documentation links"
if grep -Rnl 'DISK_SAFETY.md' "$ROOT/README.md" "$ROOT/docs" 2>/dev/null | grep -q .; then
    bad "documentation still links to the removed DISK_SAFETY.md"
fi

note "checking symlinks"
while IFS= read -r link; do
    target="$(readlink -f "$link" 2>/dev/null || true)"
    [ -e "$target" ] || bad "broken symlink: ${link#$ROOT/}"
done < <(find "$ROOT" -type l -not -path '*/.git/*')

note "checking portable home token"
if [ "$(grep -rIl '{{JINN_HOME}}' "$ROOT" --exclude-dir=.git 2>/dev/null | wc -l)" -eq 0 ]; then
    bad "no {{JINN_HOME}} placeholders found; installer must expand these"
fi

if command -v i3 >/dev/null 2>&1 && [ -f "$HOME/.config/i3/config" ]; then
    note "checking live i3 config with i3 -C"
    i3 -C -c "$HOME/.config/i3/config" >/dev/null 2>&1 || bad "live i3 config does not parse"
else
    note "skipping live i3 check (i3 or config not available here)"
fi

if [ "$FAIL" -eq 0 ]; then
    note "OK"
else
    note "completed with failures"
fi
exit "$FAIL"
