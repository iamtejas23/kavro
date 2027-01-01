#!/bin/bash
# Photographs the installed app on a real GNOME desktop filled with demo data. shoot.sh stills|film
MODE=$1; [ "$MODE" = film ] && K=1 || K=2
W=$((1200*K)); H=$((760*K))
mkdir -p shots; export HOME=$(mktemp -d) DISPLAY=:77 XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=ubuntu:GNOME LIBGL_ALWAYS_SOFTWARE=1
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_STATE_HOME XDG_CACHE_HOME
export XDG_RUNTIME_DIR=$HOME/run OUT=$PWD/shots ROOT=$PWD MODE K W H; mkdir -m700 "$XDG_RUNTIME_DIR"; mkdir -p ~/.config/kavro
python3 -c "
import json,hashlib,os
json.dump({'devices':{'test-phone':{'name':'Pixel 9','token':hashlib.sha256(b'demo').hexdigest(),'paired':1}}},open(os.path.expanduser('~/.config/kavro/config.json'),'w'))"
python3 docs/tools/art.py wallpaper "$HOME/wall.png" $W $H
Xvfb :77 -screen 0 ${W}x${H}x24 +extension GLX >/dev/null 2>&1 &
sleep 1
cat > ~/go.sh <<'EOF'
gsettings set org.gnome.shell welcome-dialog-last-shown-version 99
gsettings set org.gnome.desktop.background picture-uri "file://$HOME/wall.png"
gsettings set org.gnome.desktop.background picture-uri-dark "file://$HOME/wall.png"
gsettings set org.gnome.desktop.background picture-options zoom
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
gsettings set org.gnome.desktop.interface scaling-factor $K
gsettings set org.gnome.desktop.notifications show-banners false
gnome-shell --x11 >$OUT/shell.log 2>&1 &
for i in $(seq 60); do xprop -root _NET_WORKAREA 2>/dev/null | grep -q "= 0, [1-9]" && break; sleep 1; done; sleep 4
xdotool key Escape; sleep 1
export GDK_SCALE=$K
kavro --background >$OUT/kavro.log 2>&1 &
sleep 5
echo -n "ssh garden@192.168.1.20" | xclip -selection clipboard; sleep 1
python3 docs/tools/demo.py >$OUT/demo.log 2>&1 &
for i in $(seq 20); do [ -e /tmp/demo-ready ] && break; sleep .5; done
sleep 1; echo -n "https://example.org/rooftop-garden" | xclip -selection clipboard; sleep 5
at() { xdotool mousemove $(($1*K)) $(($2*K)); }
go() { at $1 $2; xdotool click 1; sleep 1.2; }
shot() { import -window root "$OUT/$1.png"; }
if [ $MODE = stills ]; then
  at 1100 700; sleep 1
  at 600 50; sleep 1; shot notch; at 1100 700; sleep 1
  touch /tmp/demo-say; sleep 1.8; shot says; sleep 3
  at 600 45; sleep .8; xdotool click 1; sleep 2; at 1100 700; sleep .5; shot clipboard
  go 477 143; at 1100 700; sleep .5; shot messages
  go 560 200; sleep .5; at 1100 700; sleep .5; shot chat
  xdotool key Escape; sleep 1; xdotool search --onlyvisible --name '^Kavro$' >/dev/null || { at 600 45; sleep .8; xdotool click 1; sleep 2; }
  go 584 143; at 1100 700; sleep .5; shot notifications
  go 681 143; sleep .5; at 1100 700; sleep .5; shot photos
  go 847 61; at 1100 700; sleep .5; shot settings
else
  at 800 420; sleep 1
  ffmpeg -loglevel error -y -f x11grab -framerate 25 -video_size ${W}x${H} -i :77 -t 11 -c:v libx264 -qp 0 -preset ultrafast $OUT/film.mkv & F=$!
  sleep .8
  for i in $(seq 0 12); do at $((800-i*16)) $((420-i*31)); sleep .025; done
  sleep .9; xdotool click 1; sleep 1.8
  for i in $(seq 0 8); do at $((600-i*15)) $((48+i*12)); sleep .025; done; xdotool click 1; sleep 1.6
  for i in $(seq 0 8); do at $((480+i*25)) 143; sleep .025; done; xdotool click 1; sleep 1.9
  for i in $(seq 0 10); do at $((680+i*35)) $((143+i*45)); sleep .025; done; xdotool mousedown 1; sleep .09; xdotool mouseup 1
  wait $F
  ffmpeg -loglevel error -y -i $OUT/film.mkv -vf "crop=800:640:200:0,fps=20,split[a][b];[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" $OUT/kavro.gif
  ffmpeg -loglevel error -y -i $OUT/film.mkv -vf "fps=2,scale=300:-1,tile=6x4" -frames:v 1 $OUT/sheet.png
fi
EOF
dbus-run-session -- bash ~/go.sh </dev/null; r=$?; kill %1 2>/dev/null; exit $r
