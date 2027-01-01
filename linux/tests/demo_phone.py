"""Keeps a scripted phone connected so the desktop test has something to show."""
import os
import sys
import time

from fake_phone import Phone

p = Phone(int(os.environ.get("KAVRO_PORT", 48321)))
p.hello(token="demo")
p.until("welcome")
p.send(t="state", battery=82, charging=True, caps={"sms": True, "notif": True, "photos": True})
p.send(t="pmedia", title="Weightless", artist="Marconi Union", playing=True)
p.s.settimeout(1)
end = time.time() + 200
while time.time() < end:
    if os.path.exists("/tmp/say"):
        os.unlink("/tmp/say")
        p.send(t="clip", text="https://developer.gnome.org/hig/")
    try:
        p.recv()
    except TimeoutError:
        p.send(t="ping")
    except EOFError:
        sys.exit()
