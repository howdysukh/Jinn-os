#!/usr/bin/env bash
# Remove Jinn OS user launchers, user units and Jinn-managed dotfiles.
# This script never removes Debian packages or independently installed files.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=/dev/null
source "$script_dir/scripts/lib/resolve-user.sh"

log() { printf '[jinn-os] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

as_root() {
  if (( EUID == 0 )); then
    "$@"
  else
    sudo -n "$@"
  fi
}

readonly PHRASE="UNINSTALL JINN OS"
if (( EUID == 0 )); then
  target_user="$(resolve_target_user)" || die "Cannot find a user to uninstall. Set JINN_TARGET_USER=username and retry."
  home_dir="$(target_home_for "$target_user")"
  [[ -n "$home_dir" && -d "$home_dir" ]] || die "Cannot resolve the home directory for $target_user."
  config_dir="$home_dir/.config/jinn-os"
  systemd_dir="$home_dir/.config/systemd/user"
  state_dir="$home_dir/.local/state/jinn-os"
  log "Running as root; removing files from $home_dir"
else
  home_dir="${HOME:-$(getent passwd "$(id -un)" | cut -d: -f6)}"
  config_dir="${XDG_CONFIG_HOME:-$home_dir/.config}/jinn-os"
  systemd_dir="${XDG_CONFIG_HOME:-$home_dir/.config}/systemd/user"
  state_dir="${XDG_STATE_HOME:-$home_dir/.local/state}/jinn-os"
fi
bin_dir="$home_dir/.local/bin"

if [[ "${1:-}" != "--yes" ]]; then
  printf 'Type %s to continue: ' "$PHRASE" >&2
  read -r reply || die "No confirmation was provided."
  [[ "$reply" == "$PHRASE" ]] || die "Confirmation did not match; nothing was removed."
fi

for name in jinn jinn-update jinn-dark-mode jinn-chromium jinn-overlay; do
  if [[ -L "$bin_dir/$name" || -f "$bin_dir/$name" ]]; then
    rm -f -- "$bin_dir/$name"
    log "Removed launcher $bin_dir/$name"
  fi
done

for unit in jinn-update.service jinn-update.timer jinn-overlay.service; do
  if [[ -f "$systemd_dir/$unit" ]]; then
    rm -f -- "$systemd_dir/$unit"
    log "Removed user unit $systemd_dir/$unit"
  fi
done

manifest="$state_dir/installed-files.sha256"
if [[ -f "$manifest" ]]; then
  stamp="$(date +%Y%m%dT%H%M%S)"
  backup_dir="$state_dir/uninstall-backups/$stamp"
  removed=0
  while IFS=$'\t' read -r relative _digest || [[ -n "${relative:-}" ]]; do
    [[ -n "$relative" ]] || continue
    case "$relative" in
      /*|../*|*/../*) continue ;;
    esac
    target="$home_dir/$relative"
    if [[ -L "$target" || -f "$target" ]]; then
      mkdir -p -- "$backup_dir/$(dirname -- "$relative")"
      cp -a -- "$target" "$backup_dir/$relative"
      rm -f -- "$target"
      removed=$((removed + 1))
    fi
  done < "$manifest"
  log "Removed $removed managed file(s); backups are in $backup_dir"
fi

for marker in root.path updater.yml current-theme; do
  if [[ -f "$config_dir/$marker" ]]; then
    rm -f -- "$config_dir/$marker"
    log "Removed marker $config_dir/$marker"
  fi
done

# Restore distro session entries that Jinn moved aside.
disabled_dir=/var/lib/jinn-os/disabled-sessions
for original in \
  /usr/share/xsessions/xfce.desktop \
  /usr/share/xsessions/xfce-wayland.desktop \
  /usr/share/xsessions/i3.desktop \
  /usr/share/xsessions/i3-with-shmlog.desktop \
  /usr/share/xsessions/lightdm-xsession.desktop \
  /usr/share/wayland-sessions/xfce-wayland.desktop; do
  stored="$disabled_dir/$(basename "$(dirname "$original")")-$(basename "$original")"
  [[ -f "$stored" ]] || continue
  if (( EUID == 0 )); then
    mkdir -p -- "$(dirname "$original")"
    mv -f -- "$stored" "$original"
  elif sudo -n mkdir -p -- "$(dirname "$original")" && sudo -n mv -f -- "$stored" "$original"; then
    :
  else
    log "Could not restore $original without sudo"
    continue
  fi
  log "Restored login session $original"
done

# Put the login session back to whatever was selected before Jinn OS.
previous_session_file="$config_dir/previous-session"
if [[ -f "$previous_session_file" ]]; then
  previous_session="$(<"$previous_session_file")"
  dmrc="$home_dir/.dmrc"
  if [[ "$previous_session" == "__none__" && -f "$dmrc" ]]; then
    # No foreign session existed before Jinn; remove only Jinn's own setting.
    cp -a -- "$dmrc" "$dmrc.jinn-backup"
    awk '
      /^\[/ { in_desktop = ($0 == "[Desktop]"); print; next }
      in_desktop && tolower($0) ~ /^session=[[:space:]]*jinn[[:space:]]*$/ { next }
      { print }
    ' "$dmrc" > "$dmrc.jinn-new" && mv -- "$dmrc.jinn-new" "$dmrc"
    if [[ ! -s "$dmrc" ]] || ! grep -qve '^[[:space:]]*$' "$dmrc"; then
      rm -f -- "$dmrc"
    fi
    log "Removed the Jinn session setting from $dmrc"
  elif [[ -n "$previous_session" && -f "$dmrc" ]]; then
    cp -a -- "$dmrc" "$dmrc.jinn-backup"
    awk -v session="$previous_session" '
      /^\[/ {
        if (in_desktop && !done) { print "Session=" session; done = 1 }
        in_desktop = ($0 == "[Desktop]")
        print
        next
      }
      in_desktop && tolower($0) ~ /^session=/ {
        if (!done) { print "Session=" session; done = 1 }
        next
      }
      { print }
      END { if (in_desktop && !done) print "Session=" session }
    ' "$dmrc" > "$dmrc.jinn-new" && mv -- "$dmrc.jinn-new" "$dmrc"
    log "Restored default session '$previous_session' in $dmrc"
  fi
  rm -f -- "$previous_session_file"
fi

for system_file in \
  /usr/local/bin/jinn-session \
  /usr/share/xsessions/jinn.desktop \
  /usr/local/share/jinn-os/sessions/jinn.desktop \
  /etc/lightdm/lightdm.conf.d/50-jinn-os.conf \
  /etc/NetworkManager/conf.d/50-jinn-network.conf; do
  if [[ -f "$system_file" ]] && grep -q 'Managed by Jinn OS' "$system_file" 2>/dev/null; then
    if (( EUID == 0 )); then
      rm -f -- "$system_file"
      log "Removed session file $system_file"
    elif sudo -n rm -f -- "$system_file" 2>/dev/null; then
      log "Removed session file $system_file"
    else
      log "Could not remove $system_file without sudo"
    fi
  fi
done

# Restore /etc/network/interfaces if fix-wifi.sh left its Jinn-owned copy.
interfaces=/etc/network/interfaces
if [[ -f "$interfaces" ]] && grep -q 'Managed by Jinn OS' "$interfaces" 2>/dev/null; then
  shopt -s nullglob
  backups=("$interfaces".jinn-backup-*)
  shopt -u nullglob
  if (( ${#backups[@]} > 0 )); then
    newest="${backups[0]}"
    for candidate in "${backups[@]}"; do
      [[ "$candidate" > "$newest" ]] && newest="$candidate"
    done
    if as_root cp -a -- "$newest" "$interfaces"; then
      log "Restored $interfaces from $newest"
    else
      log "Could not restore $interfaces without sudo"
    fi
  fi
fi

if command -v systemctl >/dev/null 2>&1 && [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then
  systemctl --user daemon-reload || log "Could not reload user systemd units."
fi

log "Jinn OS files removed. Debian packages were not touched by this script."
