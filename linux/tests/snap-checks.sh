# Sourced by desktop.sh for the snap: what the sandbox could break.
pkill -f demo_phone.py; sleep 1
PYTHONPATH=$TESTS python3 - <<'PY'
import time
from fake_phone import Phone
p = Phone(48321); p.hello(token="demo"); p.until("welcome")
p.file("from-phone.txt", b"hello from the phone")
p.send(t="input", k="move", x=-4000, y=-4000); time.sleep(.5)
p.send(t="input", k="move", x=321, y=234); time.sleep(.5)
p.send(t="ring"); p.send(t="lock"); time.sleep(4)
PY
ok "a file from the phone lands in Downloads" "grep -q 'hello from the phone' ~/Downloads/Kavro/from-phone.txt"
eval $(xdotool getmouselocation --shell); echo "pointer at $X,$Y"
ok "the trackpad moves the pointer" "[ $X -gt 100 ] && [ $Y -gt 100 ] && [ $X -lt 1000 ]"
echo "copied outside the snap" | xclip -selection clipboard; sleep 2
ok "the clipboard is seen" "grep -q 'copied outside the snap' ~/snap/kavro/common/data/history.json"
ok "the tray icon is registered" "gdbus call --session --dest org.kde.StatusNotifierWatcher --object-path /StatusNotifierWatcher --method org.freedesktop.DBus.Properties.Get org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems | tee /dev/stderr | grep -q Item"
snap run --shell kavro -c 'cat $SNAP/usr/share/glib-2.0/schemas/*.xml | grep -c media-keys; echo data dirs $XDG_DATA_DIRS'
kavro pair; sleep 3; shot 12-pair; kavro; sleep 1

IP=$(ip -4 route get 1.1.1.1 | grep -oP 'src \K[0-9.]+')
HOSTS=$(snap run --shell kavro -c 'KAVRO_HOME=$SNAP_USER_COMMON PYTHONPATH=$SNAP/lib/kavro:$SNAP/usr/lib/python3/dist-packages python3 -B -c "from kavro.net import local_hosts; print(*local_hosts())"')
echo "this machine is $IP, the QR code says: $HOSTS"
ok "the QR code has this computer's address" "[[ ' $HOSTS ' == *' $IP '* ]]"
ok "a refused lock explains itself" "grep -q 'cannot lock:.*AccessDenied' $SHOTS/kavro.log"
sudo snap connect kavro:login-session-control; sudo snap connect kavro:avahi-control
PYTHONPATH=$TESTS python3 - <<'PY'
import time
from fake_phone import Phone
p = Phone(48321); p.hello(token="demo"); p.until("welcome"); p.send(t="lock"); time.sleep(2)
PY
grep "cannot lock" $SHOTS/kavro.log
ok "with the permission, the lock request gets through" "[ $(grep -c 'cannot lock:.*AccessDenied' $SHOTS/kavro.log) = 1 ]"
ok "still no errors in the log" "! grep -q Traceback $SHOTS/kavro.log"
ok "no layout warnings" "! grep -q 'Trying to measure' $SHOTS/kavro.log"
