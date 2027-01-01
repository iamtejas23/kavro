#!/bin/bash
# Installs a locally built snap and runs the desktop test inside its sandbox. Meant for CI.
set -e
sudo snap install --dangerous "$1"
for c in gnome-46-2404:gnome-46-2404 gpu-2404:mesa-2404 gtk-3-themes:gtk-common-themes icon-themes:gtk-common-themes sound-themes:gtk-common-themes; do
  snap list ${c#*:} >/dev/null 2>&1 || sudo snap install ${c#*:}
  sudo snap connect kavro:${c%:*} ${c#*:} || true   # the store does this by itself
done
snap connections kavro
sudo loginctl enable-linger "$USER"; sleep 3
export XDG_RUNTIME_DIR=/run/user/$(id -u) KAVRO_SNAP=1 PATH=/snap/bin:$PATH
export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
mkdir -p ~/Downloads
r=0; bash "$(dirname "$0")/desktop.sh" || r=$?
sudo journalctl -k --no-pager | grep -E 'apparmor="DENIED"' | grep kavro | sed 's/.*apparmor=/apparmor=/' | sort | uniq -c | sort -rn > shots/denied.txt || true
sudo journalctl --no-pager | grep -E 'USER_AVC|apparmor="DENIED".*dbus' | grep kavro | sed 's/.*apparmor=/apparmor=/' | sort | uniq -c >> shots/denied.txt || true
head -40 shots/denied.txt
exit $r
