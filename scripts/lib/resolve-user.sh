#!/usr/bin/env bash
# Resolve which user's home Jinn should configure.
#
# Running through `sudo` already tells us the real user. A root shell on a live
# USB often does not, so fall back to the first regular user with a home and a
# login shell. JINN_TARGET_USER always wins when set.

target_home_for() {
  getent passwd "$1" | cut -d: -f6
}

resolve_target_user() {
  local candidate="" name="" uid="" home="" shell=""

  if [[ -n "${JINN_TARGET_USER:-}" ]]; then
    candidate="$JINN_TARGET_USER"
  elif [[ -n "${SUDO_USER:-}" && "${SUDO_USER:-}" != "root" ]]; then
    candidate="$SUDO_USER"
  elif [[ -n "${PKEXEC_UID:-}" && "${PKEXEC_UID:-}" != "0" ]]; then
    candidate="$(getent passwd "${PKEXEC_UID}" | cut -d: -f1)"
  elif (( EUID == 0 )); then
    while IFS=: read -r name _ uid _ _ home shell; do
      [[ "$uid" =~ ^[0-9]+$ ]] || continue
      (( uid >= 1000 )) || continue
      [[ "$name" == "nobody" ]] && continue
      [[ -d "$home" ]] || continue
      case "$shell" in
        */nologin|*/false) continue ;;
      esac
      candidate="$name"
      break
    done < /etc/passwd
    [[ -n "$candidate" ]] || candidate="root"
  else
    candidate="$(id -un)"
  fi

  home="$(target_home_for "$candidate")"
  [[ -n "$home" && -d "$home" ]] || return 1
  printf '%s\n' "$candidate"
}
