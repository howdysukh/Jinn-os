#!/usr/bin/env bash
# Restore the bundled rice and make Jinn OS the only login session.
#
# Run as your normal user, with sudo, or as root:
#   ./scripts/repair.sh
#   sudo ./scripts/repair.sh
#
# The user part always configures the target user's home. The display-manager
# part needs root; when sudo is unavailable the script prints the one command
# to rerun. No packages are installed and no disks are touched.
set -euo pipefail

log() { printf '[jinn-repair] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ -d "$repo/dotfiles" ]] || die "Bundled dotfiles not found in $repo/dotfiles"
# shellcheck source=/dev/null
source "$repo/scripts/lib/resolve-user.sh"

if (( EUID == 0 )); then
  target_user="$(resolve_target_user)" || die "Cannot find a user to repair. Set JINN_TARGET_USER=username and retry."
  target_home="$(target_home_for "$target_user")"
  [[ -n "$target_home" && -d "$target_home" ]] || die "Cannot resolve the home directory for $target_user."
  if [[ "$target_user" == "root" ]]; then
    user_run=()
  else
    command -v runuser >/dev/null 2>&1 || die "runuser is required to repair $target_user from root."
    user_run=(runuser -u "$target_user" --)
  fi
  user_system=0
  root_system=1
  log "Running as root; restoring files for $target_user."
else
  target_user="$(id -un)"
  target_home="${HOME:-$(target_home_for "$target_user")}"
  user_run=()
  user_system=0
  root_system=0
  if sudo -n true 2>/dev/null; then
    user_system=1
  fi
fi

# Gestures need read access to libinput devices; repair restores that too.
if getent group input >/dev/null 2>&1; then
  if ! id -nG "$target_user" 2>/dev/null | tr ' ' '\n' | grep -qx input; then
    if (( EUID == 0 )); then
      usermod -aG input "$target_user" 2>/dev/null \
        || log "Could not add $target_user to input; gestures may need a logout/login."
    elif (( user_system )); then
      sudo -n usermod -aG input "$target_user" 2>/dev/null \
        || log "Could not add $target_user to input; gestures may need a logout/login."
    fi
  fi
fi

target_env=(
  env
  "HOME=$target_home"
  "USER=$target_user"
  "LOGNAME=$target_user"
  "PATH=$target_home/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/local/games:/usr/games"
  "PYTHONPATH=$repo${PYTHONPATH:+:$PYTHONPATH}"
)
[[ -n "${DISPLAY:-}" ]] && target_env+=("DISPLAY=$DISPLAY")
[[ -n "${XDG_RUNTIME_DIR:-}" ]] && target_env+=("XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR")
[[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]] && target_env+=("DBUS_SESSION_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS")

as_target() {
  "${user_run[@]}" "${target_env[@]}" "$@"
}

JINN_REPAIR_USER_SYSTEM="$user_system" as_target python3 - <<'PY'
import os
import sys

sys.path.insert(0, os.environ["PYTHONPATH"])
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
if os.environ.get("JINN_REPAIR_USER_SYSTEM") == "1":
    install_session_files(log_fn=note)
    enable_network_manager(log_fn=note)
PY

if (( root_system )); then
  PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" python3 - <<'PY'
import os
import sys

sys.path.insert(0, os.environ["PYTHONPATH"])
from installer.files import enable_network_manager, install_session_files

def note(message):
    print(f"[jinn-repair] {message}", file=sys.stderr)

install_session_files(log_fn=note)
enable_network_manager(log_fn=note)
PY
fi

if as_target i3-msg -t get_version >/dev/null 2>&1; then
  as_target i3-msg restart >/dev/null 2>&1 || true
  log "Restarted i3 so the bar, compositor and theme load now."
  # i3 `exec` lines only run on a cold start, so start the bar here when the
  # session was restarted in place.
  polybar_launcher="$target_home/.local/bin/desktop-polybar"
  input_fixer="$target_home/.local/bin/desktop-fix-input"
  if as_target sh -c 'command -v polybar' >/dev/null 2>&1 && ! as_target pgrep -x polybar >/dev/null 2>&1; then
    if [[ -x "$polybar_launcher" ]]; then
      as_target setsid "$polybar_launcher" desktop >/dev/null 2>&1 < /dev/null &
      log "Started Polybar on the connected monitor."
    else
      log "Warning: $polybar_launcher is missing; run the installer first."
    fi
  fi
  if [[ -x "$input_fixer" ]]; then
    as_target "$input_fixer" >/dev/null 2>&1 || true
    log "Reset keyboard layout and freed any stuck modifiers."
  fi
fi

if (( root_system )); then
  log "Login menu now offers Jinn OS only."
else
  log "User files restored. To hide XFCE/i3 from the login menu too, run:"
  log "  sudo -v && '$repo/scripts/repair.sh'"
fi

if [[ -d "$target_home/.local/share/icons/macOS/cursors" ]]; then
  as_target xrdb -merge "$target_home/.Xresources" >/dev/null 2>&1 || true
  as_target gsettings set org.gnome.desktop.interface cursor-theme macOS >/dev/null 2>&1 || true
  as_target gsettings set org.gnome.desktop.interface icon-theme desktop-modern >/dev/null 2>&1 || true
  as_target xsetroot -cursor_name left_ptr >/dev/null 2>&1 || true
  log "Applied macOS cursor theme."
fi

# Regenerate the modern themed Wi-Fi icons in the user-owned icon theme.
wifi_icons="$target_home/.local/bin/desktop-wifi-icons"
if [[ -x "$wifi_icons" ]]; then
  as_target "$wifi_icons" >/dev/null 2>&1 || true
  log "Restored the modern themed Wi-Fi icon."
fi

if ! as_target python3 -c 'import gi; gi.require_foreign("cairo")' >/dev/null 2>&1; then
  log "Note: python3-gi-cairo is missing; shell overlays will loop. Install it with:"
  log "  sudo apt install python3-gi-cairo"
fi

log "Done. Log out and back in to start the riced Jinn desktop."
