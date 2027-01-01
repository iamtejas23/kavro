#!/bin/bash
# Runs the installed package on GNOME Shell inside a virtual screen and checks the notch. Meant for CI.
# With KAVRO_SNAP=1 it uses the real home and the user's own D-Bus session, because snaps work nowhere else.
[ -n "$KAVRO_SNAP" ] || export HOME=$(mktemp -d) XDG_RUNTIME_DIR=
mkdir -p shots; export DISPLAY=:77 XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=ubuntu:GNOME LIBGL_ALWAYS_SOFTWARE=1
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_STATE_HOME XDG_CACHE_HOME
[ -n "$KAVRO_SNAP" ] || { export XDG_RUNTIME_DIR=$HOME/run; mkdir -m700 "$XDG_RUNTIME_DIR"; }
export SHOTS=$PWD/shots TESTS=$PWD/linux/tests
CONF=~/.config/kavro; [ -z "$KAVRO_SNAP" ] || CONF=~/snap/kavro/common/config
mkdir -p $CONF
python3 -c "
import json,hashlib,os
json.dump({'devices':{'test-phone':{'name':'Pixel 9','token':hashlib.sha256(b'demo').hexdigest(),'paired':1}}},open('$CONF/config.json','w'))"
Xvfb :77 -screen 0 1400x860x24 +extension GLX >/dev/null 2>&1 &
sleep 1
cat > ~/go.sh <<'EOF'
gsettings set org.gnome.shell welcome-dialog-last-shown-version 99
gsettings set org.gnome.desktop.background picture-options none
gsettings set org.gnome.desktop.background primary-color '#dff7ea'
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
gsettings set org.gnome.desktop.notifications show-banners false
[ -z "$KAVRO_SNAP" ] || gsettings set org.gnome.shell enabled-extensions "['ubuntu-appindicators@ubuntu.com']"
gnome-shell --x11 >$SHOTS/shell.log 2>&1 &
for i in $(seq 60); do xprop -root _NET_WORKAREA 2>/dev/null | grep -q "= 0, [1-9]" && break; sleep 1; done; sleep 4
xdotool key Escape; sleep 1
dark() { import -window root -crop 1x1+660+$((TOP+12)) -depth 8 txt:- | grep -qiE "#000000|gray\(0\)"; }
clear_now() { [ "$(import -window root -crop 540x70+430+$((TOP+1)) +repage -format %k info:-)" = 1 ]; }
fail=0; ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
shot() { import -window root "$SHOTS/$1.png"; }
kavro --background >$SHOTS/kavro.log 2>&1 &
for i in $(seq 90); do ss -ltn | grep -q :48321 && break; sleep 1; done; sleep 4; PYTHONPATH=$TESTS python3 $TESTS/demo_phone.py & sleep 3; shot 1-hidden
N=$(xdotool search --name "^Kavro notch$" | tail -1); eval $(xdotool getwindowgeometry --shell $N); echo "notch at $X,$Y"
TOP=$(xprop -root _NET_WORKAREA | grep -oE "[0-9]+" | sed -n 2p)
ok "notch is centred under the bar" "[ $X = 430 ] && [ $Y = $TOP ]"
ok "no trace of it before the first use" clear_now
xdotool mousemove 700 $((TOP+45)); sleep 1; shot 2-near; ok "appears when the mouse is near" dark
xdotool mousemove 1000 600; sleep 1.3; ok "hides without a trace" clear_now
xterm -geometry 120x40+300+60 & sleep 2; xdotool mousemove 1000 600 click 1; sleep 1
A=$(xdotool getactivewindow); wmctrl -s 1; sleep 1; xdotool mousemove 700 $((TOP+10)); sleep 1; shot 3-other-workspace; ok "works on another workspace" dark; wmctrl -s 0; sleep 1.5
xdotool mousemove 700 $((TOP+10)); sleep .7; shot 4-hover
xdotool click 1; for i in 1 2 3 4 5 6; do shot 5-open-$i; done; sleep 1; shot 6-open
ok "click opens the panel with focus" "[ \"\$(xdotool getactivewindow getwindowname)\" = Kavro ]"
xdotool type hig; sleep .6; shot 7-typed
xdotool mousemove 1010 300 click 1; sleep 1
ok "clicking another window closes it" "! xdotool search --onlyvisible --name '^Kavro$' >/dev/null"
xdotool mousemove 700 $((TOP+10)); sleep .8; xdotool click 1; sleep 1.5
xdotool mousemove 1100 740 mousedown 1; sleep .09; xdotool mouseup 1; sleep .15; shot 8-closing; sleep 1.2; shot 9-closed
ok "clicking bare desktop closes it" "! xdotool search --onlyvisible --name '^Kavro$' >/dev/null"
ok "and nothing is left behind" "! dark"
touch /tmp/say; sleep 2; shot 10-says
xdotool mousemove 480 $((TOP+40)) click 1; sleep .8
ok "clear area beside the notch does not open it" "! xdotool search --onlyvisible --name '^Kavro$' >/dev/null"
W=$(xdotool search --class xterm | tail -1); xdotool windowactivate $W; sleep .5; wmctrl -r :ACTIVE: -b add,fullscreen; sleep 1; xdotool mousemove 700 $((TOP+10)); sleep 1; shot 11-fullscreen; ok "stays away from fullscreen apps" "! dark"
wmctrl -r :ACTIVE: -b remove,fullscreen; sleep 1
grep -E "Traceback|Error|CRITICAL" $SHOTS/kavro.log
ok "no errors in the log" "! grep -v GDBus.Error $SHOTS/kavro.log | grep -qE 'Traceback|Error:'"
[ -z "$KAVRO_SNAP" ] || . $TESTS/snap-checks.sh
exit $fail
EOF
RUN="dbus-run-session --"; [ -z "$KAVRO_SNAP" ] || RUN=
$RUN bash ~/go.sh </dev/null; r=$?; kill %1 2>/dev/null; exit $r
