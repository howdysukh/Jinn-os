#!/usr/bin/env bash
# Remove Jinn OS user launchers, user units and Jinn-managed dotfiles.
# This script never removes Debian packages or independently installed files.
set -euo pipefail

log() { printf '[jinn-os] %s\n' "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

readonly PHRASE="UNINSTALL JINN OS"
home_dir="${HOME:-$(getent passwd "$(id -un)" | cut -d: -f6)}"
bin_dir="$home_dir/.local/bin"
config_dir="${XDG_CONFIG_HOME:-$home_dir/.config}/jinn-os"
systemd_dir="${XDG_CONFIG_HOME:-$home_dir/.config}/systemd/user"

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

state_dir="${XDG_STATE_HOME:-$home_dir/.local/state}/jinn-os"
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

for system_file in /usr/local/bin/jinn-session /usr/share/xsessions/jinn.desktop; do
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

if command -v systemctl >/dev/null 2>&1 && [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then
  systemctl --user daemon-reload || log "Could not reload user systemd units."
fi

log "Jinn OS files removed. Debian packages were not touched."
