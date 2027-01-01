"""Desktop services over D-Bus: discovery, tray icon, notifications, media players, shortcut, autostart."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from gi.repository import Gio, GLib

from .store import SNAP_HOME

V = GLib.Variant
ASSETS = Path(__file__).parent / "assets"
DESKTOP_ID = "kavro_kavro" if SNAP_HOME else "app.kavro.Kavro"


def call(bus, dest, path, iface, method, args=None, timeout=1500):
    return bus.call_sync(dest, path, iface, method, args, None, Gio.DBusCallFlags.NONE, timeout, None)


class Discovery:
    """Announces _kavro._tcp through the Avahi daemon Ubuntu already runs."""
    def __init__(self, name, port, fp):
        self.group, self.on = None, False
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            A = "org.freedesktop.Avahi"
            self.group = call(self.bus, A, "/", A + ".Server", "EntryGroupNew").unpack()[0]
            txt = [f"fp={fp[:16]}".encode()]
            call(self.bus, A, self.group, A + ".EntryGroup", "AddService",
                 V("(iiussssqaay)", (-1, 0, 0, name, "_kavro._tcp", "", "", port, txt)))
            call(self.bus, A, self.group, A + ".EntryGroup", "Commit")
            self.on = True
        except GLib.Error as e:
            print("Kavro: network discovery unavailable, QR pairing still works:", e.message, file=sys.stderr)


class Notifier:
    IFACE = "org.freedesktop.Notifications"

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.actions, self.by_key = {}, {}
        self.bus.signal_subscribe(None, self.IFACE, "ActionInvoked", None, None, 0, self._invoked)
        self.bus.signal_subscribe(None, self.IFACE, "NotificationClosed", None, None, 0,
                                  lambda *a: self.actions.pop(a[5].unpack()[0], None))

    def _invoked(self, *a):
        nid, action = a[5].unpack()
        fn = self.actions.get(nid, {}).get(action)
        if fn:
            fn()

    def show(self, title, body="", actions=(), key=None, app="Kavro", urgent=False, sound=None):
        """actions: [(label, callback)]; a label of None is a click on the notification itself."""
        flat, fns = [], {}
        for i, (label, fn) in enumerate(actions):
            aid = "default" if label is None else f"a{i}"
            flat += [aid, label or "Open"]
            fns[aid] = fn
        hints = {"desktop-entry": V("s", DESKTOP_ID), "urgency": V("y", 2 if urgent else 1)}
        if sound:
            hints["sound-name"] = V("s", sound)
        args = V("(susssasa{sv}i)", (app, self.by_key.get(key, 0), str(ASSETS / "kavro.png"), title,
                                     GLib.markup_escape_text(body), flat,
                                     hints, -1))

        def done(bus, res):
            try:
                nid = bus.call_finish(res).unpack()[0]
            except GLib.Error:
                return
            self.actions[nid] = fns
            if key:
                self.by_key[key] = nid
        self.bus.call(self.IFACE, "/org/freedesktop/Notifications", self.IFACE, "Notify", args, None, 0, 3000, None, done)

    def close(self, key):
        nid = self.by_key.pop(key, None)
        if nid:
            self.bus.call(self.IFACE, "/org/freedesktop/Notifications", self.IFACE, "CloseNotification",
                          V("(u)", (nid,)), None, 0, 1000, None, None)


class Players:
    """Follows whichever MPRIS player on the computer is active."""
    P = "org.mpris.MediaPlayer2"

    def __init__(self, on_change):
        self.on_change, self.last, self.current = on_change, None, None
        self.wake = threading.Event()
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                  "/org/mpris/MediaPlayer2", None, 0, lambda *a: self.wake.set())
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", None, self.P,
                                  Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, lambda *a: self.wake.set())
        threading.Thread(target=self._watch, daemon=True).start()
        self.wake.set()

    def _watch(self):
        while True:
            self.wake.wait()
            time.sleep(0.15)
            self.wake.clear()
            try:
                state = self._read()
            except GLib.Error:
                state = None
            if state != self.last:
                self.last = state
                GLib.idle_add(self.on_change, state)

    def _read(self):
        names = call(self.bus, "org.freedesktop.DBus", "/", "org.freedesktop.DBus", "ListNames").unpack()[0]
        best = None
        for n in (n for n in names if n.startswith(self.P + ".")):
            try:
                p = call(self.bus, n, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll",
                         V("(s)", (self.P + ".Player",)), 500).unpack()[0]
            except GLib.Error:
                continue
            meta, status = p.get("Metadata", {}), p.get("PlaybackStatus")
            if status not in ("Playing", "Paused") or not meta.get("xesam:title"):
                continue
            s = {"title": str(meta["xesam:title"])[:200], "artist": ", ".join(meta.get("xesam:artist") or [])[:200],
                 "playing": status == "Playing"}
            if best is None or (s["playing"] and not best[1]["playing"]):
                best = (n, s)
        self.current = best and best[0]
        return best and best[1]

    def command(self, cmd):
        method = {"toggle": "PlayPause", "next": "Next", "prev": "Previous"}.get(cmd)
        if method and self.current:
            self.bus.call(self.current, "/org/mpris/MediaPlayer2", self.P + ".Player", method, None, None, 0, 1000, None, None)


SNI = """<node><interface name="org.kde.StatusNotifierItem">
<property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="IconName" type="s" access="read"/><property name="ItemIsMenu" type="b" access="read"/>
<property name="Menu" type="o" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<signal name="NewIcon"/><signal name="NewTitle"/></interface></node>"""
MENU = """<node><interface name="com.canonical.dbusmenu">
<property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
<arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/>
<arg type="a(ia{sv})" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/>
<arg type="u" direction="in"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal></interface></node>"""

MENU_PATH = "/com/canonical/dbusmenu"  # one of the few paths a snap may use


class Tray:
    def __init__(self, on_activate, items):
        """items: [(label, callback)]"""
        self.activate, self.items, self.away = on_activate, items, True
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        for xml, path, method, prop in ((SNI, "/StatusNotifierItem", self._item_call, self._item_prop),
                                        (MENU, MENU_PATH, self._menu_call, self._menu_prop)):
            self.bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], method, prop, None)
        Gio.bus_watch_name_on_connection(self.bus, "org.kde.StatusNotifierWatcher", 0, self._register, None)

    def _register(self, bus, *_):
        bus.call("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                 "RegisterStatusNotifierItem", V("(s)", (bus.get_unique_name(),)), None, 0, 2000, None, None)

    def set_away(self, away):
        if away != self.away:
            self.away = away
            self.bus.emit_signal(None, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewIcon", None)

    def _item_prop(self, conn, sender, path, iface, name):
        return {"Category": V("s", "Communications"), "Id": V("s", "kavro"), "Title": V("s", "Kavro"),
                "Status": V("s", "Active"), "ItemIsMenu": V("b", False), "Menu": V("o", MENU_PATH),
                "IconName": V("s", str(ASSETS / ("tray-away.png" if self.away else "tray.png")))}[name]

    def _item_call(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        self.activate()

    def _menu_prop(self, conn, sender, path, iface, name):
        return {"Version": V("u", 3), "Status": V("s", "normal")}[name]

    def _props(self, i):
        if i == 0:
            return {"children-display": V("s", "submenu")}
        return {"label": V("s", self.items[i - 1][0]), "enabled": V("b", True), "visible": V("b", True)}

    def _menu_call(self, conn, sender, path, iface, method, params, inv):
        if method == "GetLayout":
            parent = params.unpack()[0]
            kids = [V("(ia{sv}av)", (i + 1, self._props(i + 1), [])) for i in range(len(self.items))] if parent == 0 else []
            inv.return_value(V("(u(ia{sv}av))", (1, (parent, self._props(parent), kids))))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0] or range(len(self.items) + 1)
            inv.return_value(V("(a(ia{sv}))", ([(i, self._props(i)) for i in ids if 0 <= i <= len(self.items)],)))
        elif method == "AboutToShow":
            inv.return_value(V("(b)", (False,)))
        else:
            inv.return_value(None)
            i, kind = params.unpack()[:2]
            if kind == "clicked" and 1 <= i <= len(self.items):
                GLib.idle_add(lambda: self.items[i - 1][1]() and False)


class Shortcut:
    """A GNOME custom shortcut; works the same on X11 and Wayland."""
    BASE = "org.gnome.settings-daemon.plugins.media-keys"
    PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/kavro/"
    KEYS, LABEL = "<Super>c", "Super + C"

    @classmethod
    def available(cls):
        src = Gio.SettingsSchemaSource.get_default()
        return bool(src and src.lookup(cls.BASE, True))

    @classmethod
    def enabled(cls):
        return cls.available() and cls.PATH in Gio.Settings.new(cls.BASE).get_strv("custom-keybindings")

    @classmethod
    def set(cls, on):
        s = Gio.Settings.new(cls.BASE)
        paths = [p for p in s.get_strv("custom-keybindings") if p != cls.PATH]
        if on:
            k = Gio.Settings.new_with_path(cls.BASE + ".custom-keybinding", cls.PATH)
            k.set_string("name", "Open Kavro")
            k.set_string("command", "kavro")
            k.set_string("binding", cls.KEYS)
            paths.append(cls.PATH)
        s.set_strv("custom-keybindings", paths)
        Gio.Settings.sync()


class Autostart:
    FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart/app.kavro.Kavro.desktop"

    @classmethod
    def enabled(cls):
        return cls.FILE.exists()

    @classmethod
    def set(cls, on):
        if not on:
            return cls.FILE.unlink(missing_ok=True)
        cls.FILE.parent.mkdir(parents=True, exist_ok=True)
        cls.FILE.write_text("[Desktop Entry]\nType=Application\nName=Kavro\nExec=kavro --background\n"
                            "Icon=app.kavro.Kavro\nX-GNOME-Autostart-enabled=true\n")


def lock_screen():
    """Returns None, or why it failed."""
    if not SNAP_HOME:
        return None if subprocess.run(["loginctl", "lock-session"], timeout=5).returncode == 0 else "The system refused the request"
    try:
        call(Gio.bus_get_sync(Gio.BusType.SYSTEM), "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
             "org.freedesktop.login1.Session", "Lock")
    except GLib.Error as e:
        print("Kavro: cannot lock:", e.message, file=sys.stderr)
        if "AccessDenied" in e.message:
            return "To allow it, run: sudo snap connect kavro:login-session-control"
        return "The system refused the request"


def ring():
    """Finds the computer: plays the alarm sound a few times. False if there is no player, as in the snap."""
    for player, f in (("paplay", "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"),
                      ("pw-play", "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga")):
        if GLib.find_program_in_path(player) and os.path.exists(f):
            threading.Thread(target=lambda: [subprocess.run([player, f]) for _ in range(3)], daemon=True).start()
            return True
    return False
