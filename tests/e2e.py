"""Drives the real Android app on an emulator against the real Linux link code. Meant for CI."""
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tmp = tempfile.mkdtemp()
os.environ.update(XDG_CONFIG_HOME=tmp + "/c", XDG_DATA_HOME=tmp + "/d")
sys.path.insert(0, str(ROOT / "linux"))
from kavro import net  # noqa: E402
from kavro.store import Config  # noqa: E402

net.downloads_dir = lambda: Path(tmp)
SHOTS = Path("shots")
SHOTS.mkdir(exist_ok=True)
q = queue.Queue()
failed = []


def adb(*a, **kw):
    return subprocess.run(["adb", *a], capture_output=True, timeout=60, **kw).stdout


def sh(cmd):
    return adb("shell", cmd).decode()


def shot(name):
    (SHOTS / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def find(text):
    raw = adb("exec-out", "uiautomator", "dump", "/dev/tty").decode()
    try:
        root = ET.fromstring(raw[:raw.rindex(">") + 1])
    except (ET.ParseError, ValueError):
        return None
    for n in root.iter("node"):
        if text in (n.get("text"), n.get("content-desc")):
            x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
            return (x1 + x2) // 2, (y1 + y2) // 2


def tap(text, tries=12):
    for _ in range(tries):
        at = find(text)
        if at:
            sh(f"input tap {at[0]} {at[1]}")
            return time.sleep(1)
        time.sleep(1)
    shot("missing")
    raise AssertionError(f"not on screen: {text}")


def event(t, want=lambda m: True, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        try:
            m = q.get(timeout=max(.1, end - time.time()))
        except queue.Empty:
            break
        if m["t"] == t and want(m):
            return m
    raise AssertionError(f"no {t} event")


def check(name, fn):
    try:
        fn()
        print("ok  ", name, flush=True)
    except Exception as e:
        failed.append(name)
        print("FAIL", name, repr(e), flush=True)
        shot("fail-" + name.replace(" ", "-"))


def greet():
    """Answers "hi" to anyone who connects, to see whether the phone can reach this computer."""
    s = socket.create_server(("", 48399))
    while True:
        c, _ = s.accept()
        with c:
            c.sendall(b"hi")


def wifi_works():
    return "Wifi is connected" in sh("cmd wifi status") and "hi" in sh("toybox nc -w 2 10.0.2.2 48399 </dev/null")


def join_wifi():
    """After a cold boot the emulator's Wi-Fi can stay idle, or connect and drop again: wait until it holds."""
    steady = 0
    for i in range(90):
        steady = steady + 1 if wifi_works() else 0
        if steady == 6:
            return
        if not steady and i % 30 == 5:
            sh("svc wifi disable; sleep 1; svc wifi enable; sleep 3; cmd wifi connect-network AndroidWifi open")
        time.sleep(1)
    print(sh("cmd wifi status"))
    sys.exit("the emulator never joined Wi-Fi, so nothing was tested")


def pair():
    sh("am start -n app.kavro/.MainActivity")
    for _ in range(30):
        if find("Pair your computer"):
            break
        time.sleep(1)
    time.sleep(1)
    shot("1-pair")
    join_wifi()
    n.set_pairing(True)
    sh("input swipe 500 1900 500 700")
    time.sleep(1)
    tap("Or type its IP address")
    sh("input text 10.0.2.2")
    sh("input keyevent 66")
    code = event("_code")["code"]
    for _ in range(10):
        if find(f"{code[:3]} {code[3:]}"):
            break
        time.sleep(1)
    else:
        raise AssertionError("codes differ")
    shot("2-code")
    tap("Yes, pair")
    n.decide(True)
    event("_up", lambda m: not m["new"])
    time.sleep(2)
    shot("3-home")


def clip_from_phone():
    n.send({"t": "clip", "text": "from linux"})
    time.sleep(2)
    tap("Send clipboard")  # reads back what we just put there, proving both directions
    assert event("clip")["text"] == "from linux"
    shot("4-clip")


def sms():
    adb("emu", "sms", "send", "5551234", "Your code is 482913")
    m = event("sms_new")
    assert "482913" in m["body"]
    for _ in range(4):  # the phone says when its SMS app has saved the message
        event("sms_changed", timeout=30)
        n.send({"t": "sms_list"})
        threads = event("sms_threads")["threads"]
        if threads:
            break
    t = threads[0]
    n.send({"t": "sms_open", "thread": t["id"], "addr": t["addr"]})
    assert "482913" in event("sms_msgs")["msgs"][-1]["body"]
    n.send({"t": "sms_send", "addr": "5551234", "thread": t["id"], "body": "Reply from Linux"})
    assert event("sms_result")["ok"]


def notifications():
    sh("cmd notification post -t Asha kavrotest 'Dinner at 8?'")
    key = event("notif", lambda m: m["title"] == "Asha")["key"]
    n.send({"t": "notif_dismiss", "key": key})
    event("notif_gone", lambda m: m["key"] == key)


def file_to_phone():
    data = os.urandom(3_000_000)
    p = Path(tmp) / "holiday.bin"
    p.write_bytes(data)
    n.send_file(p)
    event("_sent")
    got = b""
    for _ in range(15):  # "sent" means it left the computer; the phone may still be saving it
        got = adb("exec-out", "cat", "/sdcard/Download/Kavro/holiday.bin")
        if got == data:
            return
        time.sleep(1)
    raise AssertionError(f"phone has {len(got)} of {len(data)} bytes: {got[:80]!r}")


def photos():
    adb("push", str(SHOTS / "3-home.png"), "/sdcard/Pictures/shot.png")
    sh("content call --uri content://media --method scan_volume --arg external_primary")
    time.sleep(3)
    n.send({"t": "photos_list"})
    items = event("photos")["items"]
    i = next(i for i in items if i["name"] == "shot.png")
    n.send({"t": "photo_get", "id": i["id"]})
    got = Path(event("_file")["path"])
    assert got.read_bytes() == (SHOTS / "3-home.png").read_bytes()


def trackpad():
    tap("Trackpad")
    sh("input swipe 300 900 700 1100 400")
    event("input", lambda m: m["k"] == "move")
    sh("input tap 500 900")
    event("input", lambda m: m["k"] == "click" and m["b"] == 1)
    tap("Type on your computer")
    sh("input text hello")
    got = ""
    while got != "hello":
        got += event("input", lambda m: m["k"] == "text")["s"]
    shot("5-trackpad")
    sh("input keyevent 4")
    sh("input keyevent 4")


def disallow():
    sh("am start -n app.kavro/.MainActivity")
    time.sleep(1)
    sh("input swipe 500 1900 500 500")
    for what, cap in (("Messages", "sms"), ("Photos", "photos"), ("Notifications", "notif")):
        tap(f"Disallow {what}")
        event("state", lambda m: m["caps"][cap] is False)
    shot("8-disallowed")
    while not q.empty():
        q.get()
    n.send({"t": "sms_list"})
    n.send({"t": "photos_list"})
    adb("emu", "sms", "send", "5551234", "private")
    sh("cmd notification post -t Secret kavrotest2 hidden")
    time.sleep(5)
    leaked = {m["t"] for m in list(q.queue)} & {"sms_threads", "sms_new", "sms_changed", "photos", "notif"}
    assert not leaked, leaked
    for what, cap in (("Messages", "sms"), ("Photos", "photos"), ("Notifications", "notif")):
        tap(f"Allow {what}")
        event("state", lambda m: m["caps"][cap] is True)
    sh("input swipe 500 500 500 1900")


def reconnect():
    n.loop.call_soon_threadsafe(n.peer.close)
    event("_down")
    event("_up", timeout=40)


def media_and_scroll():
    n.send({"t": "cmedia", "title": "Weightless", "artist": "Marconi Union", "playing": True})
    sh("am start -n app.kavro/.MainActivity")
    time.sleep(2)
    shot("6-media")
    tap("Next")
    assert event("cmedia")["cmd"] == "next"
    sh("input swipe 500 1900 500 500")
    time.sleep(1)
    shot("7-bottom")


n = net.Net(Config(), q.put)
n.start()
sh("settings put global hide_error_dialogs 1")  # a slow emulator's launcher must not cover the app
print(adb("install", "-r", sys.argv[1]).decode())
for p in ("POST_NOTIFICATIONS", "READ_SMS", "SEND_SMS", "RECEIVE_SMS", "READ_CONTACTS", "READ_MEDIA_IMAGES"):
    sh(f"pm grant app.kavro android.permission.{p}")
sh("cmd notification allow_listener app.kavro/app.kavro.Notifications")
threading.Thread(target=greet, daemon=True).start()
join_wifi()
check("pair by code", pair)
if failed and not wifi_works():  # the emulator dropped its Wi-Fi, so that said nothing about Kavro
    print("the emulator lost its Wi-Fi while pairing; trying once more", flush=True)
    failed.clear()
    sh("am force-stop app.kavro")
    join_wifi()
    check("pair by code", pair)
if not failed:
    for name, fn in (("clipboard both ways", clip_from_phone), ("sms", sms), ("notifications", notifications), ("file to phone", file_to_phone),
                     ("photos", photos), ("trackpad", trackpad), ("disallow", disallow), ("reconnect", reconnect), ("media", media_and_scroll)):
        check(name, fn)
(SHOTS / "logcat.txt").write_bytes(adb("logcat", "-d", "-s", "Kavro", "AndroidRuntime"))
print("failed:", failed or "none")
sys.exit(bool(failed))
