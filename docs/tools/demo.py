"""A phone full of made-up content, for screenshots. Nobody here is real."""
import base64
import io
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "linux/tests"), str(ROOT / "docs/tools")]
from PIL import Image  # noqa: E402
from art import ICONS, big, city, icon  # noqa: E402
from fake_phone import Phone  # noqa: E402

now = lambda minutes=0: int((time.time() - minutes * 60) * 1000)  # noqa: E731


def b64(im, kind="JPEG"):
    b = io.BytesIO()
    im.save(b, kind, **({"quality": 92} if kind == "JPEG" else {}))
    return base64.b64encode(b.getvalue()).decode()


THREADS = [("Asha", "Booked a table for 8. Window side!", 2, 1), ("Ravi", "The train gets in at 18:40", 24, 0),
           ("Mum", "Call me when you reach", 70, 0), ("City Library", "Your book is ready to collect", 300, 0),
           ("Neel", "Sent you the slides", 1500, 0)]
CHAT = [("Are we still on for dinner?", 0, 40), ("Yes! Somewhere near the station?", 1, 36),
        ("There's that noodle place on Canal Street", 0, 33), ("Perfect. Can you book it?", 1, 30),
        ("Booked a table for 8. Window side!", 0, 2)]
NOTIFS = [("Weather", "Rain from 5 pm", "Take an umbrella on the way home.", "photos", 50, False),
          ("Calendar", "Design review", "Today, 15:00 to 15:30", "clipboard", 21, False),
          ("Bank", "Sign in", "Your code is 482913. It works for 5 minutes.", "lock", 4, False),
          ("Chat", "Asha", "Shall I invite Neel too?", "messages", 1, True)]

p = Phone(48321)
p.hello(token="demo")
p.until("welcome")
p.send(t="state", battery=82, charging=True, caps={"sms": True, "notif": True, "photos": True})
p.send(t="pmedia", title="Rooftops at Night", artist="The Alley Cats", playing=True)
pic = io.BytesIO()
big(city(120, 70, "day", 5), 6).save(pic, "PNG")
p.send(t="clip", text="Lantern Hotel, 14 Canal Street, Room 306")
time.sleep(.6)
p.file("view.png", pic.getvalue(), "clip")
time.sleep(.6)
p.send(t="clip", text="Dinner on Friday: Asha, Ravi, Neel and me. 8 pm.")
for app, title, text, ic, ago, reply in NOTIFS:
    p.send(t="notif", key=title, app=app, title=title, text=text, when=now(ago), icon=b64(icon(ICONS[ic]), "PNG"), reply=reply, old=True)
hours = ["dusk", "day", "dawn", "night"]
photos = [{"id": i, "name": f"IMG_{2040 - i}.jpg", "thumb": b64(big(city(60, 60, hours[i % 4], 11 + i * 5, .5), 4))} for i in range(12)]
open("/tmp/demo-ready", "w").close()
p.s.settimeout(1)
while True:
    try:
        m = p.recv()
        t = m["t"] if isinstance(m, dict) else None
        if t == "sms_list":
            p.send(t="sms_threads", threads=[{"id": i, "name": n, "addr": f"555010{i}", "snippet": s, "date": now(a), "unread": u}
                                             for i, (n, s, a, u) in enumerate(THREADS)])
        elif t == "sms_open":
            p.send(t="sms_msgs", thread=m["thread"], addr=m.get("addr"), msgs=[{"body": b, "me": bool(me), "date": now(a)} for b, me, a in CHAT])
        elif t == "photos_list":
            p.send(t="photos", items=photos)
    except TimeoutError:
        if os.path.exists("/tmp/demo-say"):
            os.unlink("/tmp/demo-say")
            p.send(t="clip", text="https://example.org/noodles")
        p.send(t="ping")
    except EOFError:
        break
