#!/usr/bin/env bash
# Restore the bundled rice and make Jinn OS the only login session.
#
# Run as your normal user:
#   ./scripts/repair.sh
#
# The user part (dotfiles + ~/.dmrc) always runs. The display-manager part
# needs sudo; if sudo was not unlocked yet, the script tells you the one-line
# command to rerun. No packages are installed and no disks are touched.
set -euo pipefail

log() { printf '[jinn-repair] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ -d "$repo/dotfiles" ]] || die "Bundled dotfiles not found in $repo/dotfiles"
[[ $(id -u) -ne 0 ]] || die "Run this as your normal user, not as root."

have_sudo=0
if sudo -n true 2>/dev/null; then
  have_sudo=1
fi

JINN_REPAIR_SYSTEM="$have_sudo" PYPATH="$repo" python3 - <<'PY'
import os
import sys

sys.path.insert(0, os.environ["PYPATH"])
from installer.files import (
    enable_network_manager,
    install_cursor_theme,
    install_dotfiles,
    install_session_files,
    render_i3_config,
    set_default_session,
)

def note(message):
    print(f"[jinn-repair] {message}", file=sys.stderr)

install_dotfiles(log_fn=note)
install_cursor_theme(log_fn=note)
render_i3_config(log_fn=note)
set_default_session(log_fn=note)
if os.environ.get("JINN_REPAIR_SYSTEM") == "1":
    install_session_files(log_fn=note)
    enable_network_manager(log_fn=note)
PY

if command -v i3-msg >/dev/null 2>&1 && i3-msg -t get_version >/dev/null 2>&1; then
  i3-msg restart >/dev/null 2>&1 || true
  log "Restarted i3 so the bar, compositor and theme load now."
  # i3 `exec` lines only run on a cold start, so start the bar here when the
  # session was restarted in place.
  if command -v polybar >/dev/null 2>&1 && ! pgrep -x polybar >/dev/null 2>&1; then
    setsid polybar desktop >/dev/null 2>&1 < /dev/null &
    log "Started Polybar."
  fi
fi

if (( have_sudo )); then
  log "Login menu now offers Jinn OS only."
else
  log "User files restored. To hide XFCE/i3 from the login menu too, run:"
  log "  sudo -v && cd '$repo' && ./scripts/repair.sh"
fi

if [[ -d "$HOME/.local/share/icons/macOS/cursors" ]]; then
  xrdb -merge "$HOME/.Xresources" >/dev/null 2>&1 || true
  gsettings set org.gnome.desktop.interface cursor-theme macOS >/dev/null 2>&1 || true
  gsettings set org.gnome.desktop.interface icon-theme desktop-modern >/dev/null 2>&1 || true
  xsetroot -cursor_name left_ptr >/dev/null 2>&1 || true
  log "Applied macOS cursor theme."
fi

# Regenerate the modern themed Wi-Fi icons in the user-owned icon theme.
if command -v desktop-wifi-icons >/dev/null 2>&1; then
  desktop-wifi-icons >/dev/null 2>&1 || true
  log "Restored the modern themed Wi-Fi icon."
fi

if ! python3 -c 'import gi; gi.require_foreign("cairo")' >/dev/null 2>&1; then
  log "Note: python3-gi-cairo is missing; shell overlays will loop. Install it with:"
  log "  sudo apt install python3-gi-cairo"
fi

log "Done. Log out and back in to start the riced Jinn desktop."
