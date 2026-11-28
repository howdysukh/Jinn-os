#!/bin/sh
# Desktop user X session
export LANG=en_IN.utf8
# i3 launches the bundled helpers by name; make them reachable.
export PATH="$HOME/.local/bin:$PATH"
export XDG_CURRENT_DESKTOP=i3
export XDG_SESSION_DESKTOP=i3
export XDG_MENU_PREFIX=gnome-

# Play the themed penguin boot splash before handing over to the window manager.
[ -x "$HOME/.local/bin/desktop-boot-animation" ] && "$HOME/.local/bin/desktop-boot-animation"

exec i3
