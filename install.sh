#!/usr/bin/env bash
# Jinn OS runtime installer bootstrap.
# Checks Debian, prepares an sudo timestamp, installs GTK/Python dependencies,
# then launches the GTK app as the invoking (target) user with a correct
# X11/DBus environment. Package and disk changes are performed only by the
# GTK app, through explicit argv lists and with explicit confirmations.
set -euo pipefail

log() { printf '[jinn-os] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

[[ -r /etc/os-release ]] || die "Cannot read /etc/os-release."
# shellcheck source=/dev/null
. /etc/os-release
[[ "${ID:-}" == "debian" ]] || die "The Jinn OS installer supports Debian only."
if [[ "${VERSION_ID:-}" != "13" && "${VERSION_CODENAME:-}" != "trixie" ]]; then
  die "Jinn OS targets Debian 13 (trixie); detected: ${PRETTY_NAME:-unknown}."
fi

command -v python3 >/dev/null 2>&1 || die "python3 is required."

if (( EUID == 0 )); then
  [[ -n "${SUDO_USER:-}" ]] || die "Run this script as your normal user; sudo will be requested when needed."
  command -v runuser >/dev/null 2>&1 || die "runuser is required when invoked through sudo."
  target_user="$SUDO_USER"
  target_home="$(getent passwd "$target_user" | cut -d: -f6)"
  [[ -n "$target_home" && -d "$target_home" ]] || die "Cannot resolve the home directory for $target_user."
  run_as=(runuser -u "$target_user" --)
  sudo_cmd=()
else
  target_user="$(id -un)"
  target_home="${HOME:-$(getent passwd "$target_user" | cut -d: -f6)}"
  command -v sudo >/dev/null 2>&1 || die "sudo is required for apt package installation."
  run_as=()
  sudo_cmd=(sudo)
  "${sudo_cmd[@]}" -v || die "sudo authentication failed."
fi

required_packages=(python3-gi python3-yaml gir1.2-gtk-3.0)
missing=()
for pkg in "${required_packages[@]}"; do
  status="$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true)"
  [[ "$status" == "install ok installed" ]] || missing+=("$pkg")
done

if (( ${#missing[@]} > 0 )); then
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
  "XDG_SESSION_TYPE=x11"
  "PYTHONPATH=$script_dir${PYTHONPATH:+:$PYTHONPATH}"
)
[[ -n "$runtime_dir" ]] && env_args+=("XDG_RUNTIME_DIR=$runtime_dir")
[[ -n "$dbus_address" ]] && env_args+=("DBUS_SESSION_BUS_ADDRESS=$dbus_address")
[[ -n "$xauthority" ]] && env_args+=("XAUTHORITY=$xauthority")

if [[ " $* " != *" --help "* && " $* " != *" -h "* ]]; then
  if [[ -z "${DISPLAY:-}" && ! -S /tmp/.X11-unix/X0 ]]; then
    die "No graphical X11 session found. Boot the VM into a desktop session first, or pass --help to see options."
  fi
fi

log "Starting Jinn OS installer as $target_user"
exec "${run_as[@]}" env "${env_args[@]}" python3 -m installer.app "$@"
