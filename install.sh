#!/usr/bin/env bash
# Jinn OS runtime installer bootstrap.
# Asks for GUI or terminal mode, prepares the right Python dependencies, then
# launches the chosen installer as the invoking (target) user. CLI mode works
# on a bare machine with no desktop running.
set -euo pipefail

log() { printf '[jinn-os] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

usage() {
  cat <<'EOF'
Jinn OS installer

Usage: ./install.sh [options]

Options:
  --cli       Terminal installer. Works without a desktop.
  --gui       Graphical installer. Needs an X11 session.
  --dry-run   Terminal-only simulation. Installs nothing and writes no files.
  -h, --help  Show this help.

If you do not choose, the installer asks you first.
EOF
}

mode=""
want_help=0
dry_run=0
for arg in "$@"; do
  case "$arg" in
    --cli) mode="cli" ;;
    --gui) mode="gui" ;;
    --dry-run) dry_run=1 ;;
    -h|--help) want_help=1 ;;
  esac
done

if (( want_help )); then
  usage
  exit 0
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=/dev/null
source "$script_dir/scripts/lib/resolve-user.sh"

[[ -r /etc/os-release ]] || die "Cannot read /etc/os-release."
# shellcheck source=/dev/null
. /etc/os-release
[[ "${ID:-}" == "debian" ]] || die "The Jinn OS installer supports Debian only."
if [[ "${VERSION_ID:-}" != "13" && "${VERSION_CODENAME:-}" != "trixie" ]]; then
  die "Jinn OS targets Debian 13 (trixie); detected: ${PRETTY_NAME:-unknown}."
fi

command -v python3 >/dev/null 2>&1 || die "python3 is required."

if (( EUID == 0 )); then
  target_user="$(resolve_target_user)" || die "Cannot find a user to configure. Set JINN_TARGET_USER=username and retry."
  target_home="$(target_home_for "$target_user")"
  [[ -n "$target_home" && -d "$target_home" ]] || die "Cannot resolve the home directory for $target_user."
  if [[ -z "${SUDO_USER:-}" && "$target_user" != "root" ]]; then
    log "Running as root; configuring $target_user. Override with JINN_TARGET_USER=username."
  fi
  if [[ "$target_user" == "$(id -un)" ]]; then
    run_as=()
  else
    command -v runuser >/dev/null 2>&1 || die "runuser is required to configure $target_user from root."
    run_as=(runuser -u "$target_user" --)
  fi
  sudo_cmd=()
else
  target_user="$(id -un)"
  target_home="${HOME:-$(getent passwd "$target_user" | cut -d: -f6)}"
  command -v sudo >/dev/null 2>&1 || die "sudo is required for apt package installation."
  run_as=()
  sudo_cmd=(sudo)
  if (( dry_run == 0 )); then
    "${sudo_cmd[@]}" -v || die "sudo authentication failed."
  fi
fi

# libinput debug-events can only read /dev/input as a member of the input
# group on Debian. Without this, the gesture daemon silently sees no pad.
if (( dry_run == 0 )) && getent group input >/dev/null 2>&1; then
  if ! id -nG "$target_user" 2>/dev/null | tr ' ' '\n' | grep -qx input; then
    log "Adding $target_user to the input group for touchpad gestures"
    if ! "${sudo_cmd[@]}" usermod -aG input "$target_user"; then
      log "Could not add $target_user to input; gestures may need a logout/login."
    fi
  fi
fi

if [[ -z "$mode" ]]; then
  tty_ready=0
  if exec 3<>/dev/tty 2>/dev/null; then
    tty_ready=1
  fi
  if (( tty_ready )); then
    printf '\n[jinn-os] How do you want to install?\n' >&3
    printf '  1) Graphical installer  - nicer, needs a desktop\n' >&3
    printf '  2) Terminal installer   - bare metal, no desktop needed\n' >&3
    printf 'Choose 1 or 2 [1]: ' >&3
    IFS= read -r choice <&3 || choice=""
    exec 3<&- 3>&-
    case "$choice" in
      1|"") mode="gui" ;;
      2) mode="cli" ;;
      *) die "Unknown choice. Use --gui or --cli." ;;
    esac
  else
    mode="gui"
  fi
fi

if [[ "$mode" == "gui" && "$dry_run" -eq 1 ]]; then
  die "Dry-run is terminal-only. Use ./install.sh --cli --dry-run."
fi

if (( dry_run )); then
  log "TEST MODE: nothing will be installed. Remove --dry-run for a real install."
fi

required_packages=(python3-yaml)
if [[ "$mode" == "gui" ]]; then
  required_packages+=(python3-gi gir1.2-gtk-3.0)
fi

missing=()
for pkg in "${required_packages[@]}"; do
  status="$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true)"
  [[ "$status" == "install ok installed" ]] || missing+=("$pkg")
done

if (( ${#missing[@]} > 0 )); then
  if (( dry_run )); then
    die "TEST MODE installs nothing, but installer dependencies are missing (${missing[*]}). Run a real install once or install them manually."
  fi
  log "Installing installer dependencies: ${missing[*]}"
  "${sudo_cmd[@]}" apt-get update
  "${sudo_cmd[@]}" env \
    DEBIAN_FRONTEND=noninteractive \
    DEBIAN_PRIORITY=critical \
    apt-get install -y -- "${missing[@]}"
fi

target_uid="$(id -u "$target_user")"
runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$target_uid}"
[[ -d "$runtime_dir" ]] || runtime_dir=""
dbus_address="${DBUS_SESSION_BUS_ADDRESS:-}"
if [[ -z "$dbus_address" && -n "$runtime_dir" && -S "$runtime_dir/bus" ]]; then
  dbus_address="unix:path=$runtime_dir/bus"
fi
display="${DISPLAY:-:0}"
xauthority="${XAUTHORITY:-}"
if [[ -z "$xauthority" ]]; then
  for candidate in \
    "$target_home/.Xauthority" \
    "$runtime_dir/gdm/Xauthority" \
    "$runtime_dir/xauth"; do
    if [[ -f "$candidate" ]]; then
      xauthority="$candidate"
      break
    fi
  done
fi

env_args=(
  "HOME=$target_home"
  "USER=$target_user"
  "LOGNAME=$target_user"
  "DISPLAY=$display"
  "PYTHONPATH=$script_dir${PYTHONPATH:+:$PYTHONPATH}"
)
if [[ "$mode" == "gui" ]]; then
  env_args+=("XDG_SESSION_TYPE=x11")
fi
[[ -n "$runtime_dir" ]] && env_args+=("XDG_RUNTIME_DIR=$runtime_dir")
[[ -n "$dbus_address" ]] && env_args+=("DBUS_SESSION_BUS_ADDRESS=$dbus_address")
[[ -n "$xauthority" ]] && env_args+=("XAUTHORITY=$xauthority")

if [[ "$mode" == "gui" && -z "${DISPLAY:-}" && ! -S /tmp/.X11-unix/X0 ]]; then
  die "No graphical X11 session found. Use --cli for a bare machine."
fi

run_args=()
for arg in "$@"; do
  case "$arg" in
    --cli|--gui) ;;
    *) run_args+=("$arg") ;;
  esac
done

if [[ "$mode" == "cli" ]]; then
  log "Starting Jinn OS terminal installer as $target_user"
  exec "${run_as[@]}" env "${env_args[@]}" python3 -m installer.cli "${run_args[@]}"
fi

log "Starting Jinn OS graphical installer as $target_user"
exec "${run_as[@]}" env "${env_args[@]}" python3 -m installer.app "${run_args[@]}"
