#!/usr/bin/env bash
# Hand Wi-Fi back to NetworkManager.
#
# Debian's /etc/network/interfaces can still contain an `auto wlp2s0` stanza.
# systemd starts ifup@wlp2s0.service from it, which runs a separate
# wpa_supplicant + dhcpcd pair. NetworkManager then sees the card as
# "unavailable" and the Wi-Fi menu has no scan options.
#
# Run with sudo:  sudo ./scripts/fix-wifi.sh [interface]
set -euo pipefail

if [[ $(id -u) -ne 0 ]]; then
  echo "Run this with sudo: sudo $0 ${1:-wlp2s0}" >&2
  exit 1
fi

iface="${1:-wlp2s0}"
unit="ifup@${iface}.service"

printf '[jinn-wifi] stopping %s\n' "$unit"
systemctl stop "$unit" >/dev/null 2>&1 || true
systemctl disable "$unit" >/dev/null 2>&1 || true
pkill -f "wpa_supplicant.*-i ${iface}" >/dev/null 2>&1 || true
pkill -f "dhcpcd.*${iface}" >/dev/null 2>&1 || true

interfaces=/etc/network/interfaces
if [[ -f "$interfaces" ]]; then
  backup="${interfaces}.jinn-backup-$(date +%Y%m%dT%H%M%S)"
  cp -a "$interfaces" "$backup"
  printf '[jinn-wifi] backed up %s -> %s\n' "$interfaces" "$backup"
fi

cat > "$interfaces" <<'EOF'
# Managed by Jinn OS - NetworkManager owns all interfaces.
auto lo
iface lo inet loopback
EOF

printf '[jinn-wifi] restarting NetworkManager\n'
systemctl restart NetworkManager

printf '[jinn-wifi] done. Check with: nmcli device status\n'
