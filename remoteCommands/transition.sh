#!/bin/sh

ACTIVE_TTY=$(cat /sys/class/tty/tty0/active)
export DISPLAY=$(ps -eo tty,args | grep -E "^${ACTIVE_TTY}\b.*(Xorg|Xwayland)" | grep -oE ":[0-9]+")

xdotool search --name "Mixxx" | tail -1 | xargs -I {} sh -c 'xdotool key --window {} "shift+F11"'
