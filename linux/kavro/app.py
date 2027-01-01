"""Kavro for Linux: the panel, and the glue between the desktop and the phone."""
import base64
import ctypes
import ctypes.util
import os
import re
import sys
import time
from pathlib import Path

# GNOME on Wayland lets only X11 (XWayland) clients place a window or watch the clipboard in the background.
if os.environ.get("DISPLAY"):
    os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkX11", "4.0")
from gi.repository import Adw, Gdk, GdkX11, Gio, GLib, Gtk, Pango  # noqa: E402

from . import __version__, desktop  # noqa: E402
from .net import PORT, Net  # noqa: E402
from .notch import Notch  # noqa: E402
from .qrcodegen import QrCode  # noqa: E402
from .sheet import BELOW, NOTCH_H, SIDE, Sheet  # noqa: E402
from .store import Config, History  # noqa: E402
from .x11 import Display, RemoteInput  # noqa: E402

ASSETS = Path(__file__).parent / "assets"
WIDTH, HEIGHT = 560, 520
OTP_HINT = re.compile(r"\b(otp|code|passcode|verification|verify|one.time|2fa|pin)\b", re.I)
OTP = re.compile(r"(?<![\d.,₹$€£*-])\d{4,8}(?![\d.,-]*\d)")
URL = re.compile(r"^https?://\S+$")
PHONE = re.compile(r"^\+?[\d\s()-]{5,}$")


def find_otp(text):
    m = OTP.search(text) if OTP_HINT.search(text) else None
    return m and m.group()


def ago(ts):
    d = time.time() - ts
    if d < 60:
        return "now"
    if d < 3600:
        return f"{int(d // 60)}m"
    if d < 86400:
        return f"{int(d // 3600)}h"
    return time.strftime("%a" if d < 6 * 86400 else "%-d %b", time.localtime(ts))


def label(text, *css, wrap=False, lines=1, x=0.0, **kw):
    w = Gtk.Label(label=text, xalign=x, css_classes=list(css), **kw)
    if wrap:
        w.set_wrap(True)
        w.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        w.set_natural_wrap_mode(Gtk.NaturalWrapMode.WORD)
    if lines:
        w.set_lines(lines)
        w.set_ellipsize(Pango.EllipsizeMode.END)
    return w


def box(*kids, v=False, gap=8, css=(), **kw):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if v else Gtk.Orientation.HORIZONTAL, spacing=gap,
                css_classes=list(css), **kw)
    for k in kids:
        b.append(k)
    return b


def icon_button(icon, tip, fn, toggle=False, **kw):
    b = (Gtk.ToggleButton if toggle else Gtk.Button)(icon_name=icon, tooltip_text=tip, css_classes=["icon"],
                                                     valign=Gtk.Align.CENTER, **kw)
    b.update_property([Gtk.AccessibleProperty.LABEL], [tip])
    b.connect("toggled" if toggle else "clicked", lambda *_: fn())
    return b


def pill(text, fn, *css):
    b = Gtk.Button(label=text, css_classes=["pill", *css], valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
    b.connect("clicked", lambda *_: fn())
    return b


def texture(data):
    try:
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
    except GLib.Error:
        return None


def thumb(tex, w, h):
    p = Gtk.Picture(paintable=tex, content_fit=Gtk.ContentFit.COVER, can_shrink=True, css_classes=["thumb"],
                    overflow=Gtk.Overflow.HIDDEN)
    p.set_size_request(w, h)
    return p


def clear(w):
    while c := w.get_first_child():
        w.remove(c)


class Panel(Gtk.ApplicationWindow):
    TABS = [("clips", "Clipboard"), ("sms", "Messages"), ("notifs", "Notifications"), ("photos", "Photos")]

    def __init__(self, app):
        super().__init__(application=app, decorated=False, resizable=False, title="Kavro", css_classes=["kavro"])
        self.app = app
        self.open = self.was_active = self.busy = False
        self.conversation = None
        self.set_default_size(WIDTH + 2 * SIDE, HEIGHT + BELOW)

        self.status = label("", "device")
        self.ring_btn = icon_button("find-location-symbolic", "Ring phone", app.ring_phone)
        self.file_btn = icon_button("mail-attachment-symbolic", "Send files", self.choose_files)
        self.pin_btn = icon_button("view-pin-symbolic", "Keep panel open", self._pin, toggle=True)
        self.pin_btn.set_active(app.config["pinned_open"])
        self.back_btn = icon_button("go-previous-symbolic", "Back", self.back)
        self.gear_btn = icon_button("emblem-system-symbolic", "Settings", lambda: self.show_page("settings"))
        self.face = Gtk.Image(pixel_size=30, margin_end=8)
        header = box(self.face, self.back_btn, self.status, self.ring_btn, self.file_btn, self.pin_btn, self.gear_btn, gap=2,
                     margin_top=12, margin_start=24, margin_end=16)
        self.status.set_hexpand(True)

        self.search = Gtk.Entry(placeholder_text="Search", css_classes=["search"], hexpand=True)
        self.search.connect("changed", lambda *_: self.refresh())
        self.search.connect("activate", lambda *_: self._activate_first())
        mag = Gtk.Image(icon_name="system-search-symbolic", css_classes=["muted"], pixel_size=18)
        self.tab_buttons, tabs = {}, box(gap=4, css=["tabs"], margin_start=18, margin_bottom=8, margin_top=6)
        for key, name in self.TABS:
            b = Gtk.ToggleButton(label=name, group=next(iter(self.tab_buttons.values()), None))
            b.connect("toggled", lambda b, k=key: b.get_active() and self._tab(k))
            self.tab_buttons[key] = b
            tabs.append(b)
        self.top = box(box(mag, self.search, gap=12, margin_start=24, margin_end=24, margin_top=2), tabs, v=True, gap=0)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140, vexpand=True)
        self.lists = {}
        for key in ("clips", "sms", "notifs"):
            self.lists[key] = lst = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, margin_start=10, margin_end=10,
                                                margin_bottom=10)
            lst.connect("row-activated", lambda _, row: row.fn and row.fn())
            self._page(key, lst)
        self.lists["photos"] = self.grid = Gtk.FlowBox(
            max_children_per_line=4, min_children_per_line=4, row_spacing=8, column_spacing=8, homogeneous=True,
            selection_mode=Gtk.SelectionMode.NONE, margin_start=20, margin_end=20, margin_bottom=16, margin_top=4,
            valign=Gtk.Align.START)
        self.grid.connect("child-activated", lambda _, c: app.get_photo(c.photo))
        self._page("photos", self.grid)

        self.chat = box(v=True, gap=6, margin_start=20, margin_end=20, margin_top=8, margin_bottom=8, valign=Gtk.Align.END)
        self.chat_scroll = Gtk.ScrolledWindow(child=self.chat, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        adj = self.chat_scroll.get_vadjustment()
        adj.connect("changed", lambda a: a.set_value(a.get_upper()))
        self.reply = Gtk.Entry(placeholder_text="Text message", css_classes=["field"], hexpand=True)
        self.reply.connect("activate", lambda *_: self._send_sms())
        self.stack.add_named(box(self.chat_scroll, box(self.reply, pill("Send", self._send_sms, "go"), margin_start=16,
                                                       margin_end=16, margin_bottom=16), v=True), "chat")
        self.settings_box = box(v=True, gap=0, margin_start=10, margin_end=10, margin_bottom=14)
        self.stack.add_named(Gtk.ScrolledWindow(child=self.settings_box, hscrollbar_policy=Gtk.PolicyType.NEVER), "settings")
        self.pair_box = box(v=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.stack.add_named(self.pair_box, "pair")

        self.media_text = label("", hexpand=True)
        self.media_play = icon_button("media-playback-start-symbolic", "Play or pause on phone", lambda: app.phone_media("toggle"))
        self.media = box(self.media_text,
                         icon_button("media-skip-backward-symbolic", "Previous", lambda: app.phone_media("prev")), self.media_play,
                         icon_button("media-skip-forward-symbolic", "Next", lambda: app.phone_media("next")),
                         gap=2, css=["media"], visible=False)
        self.progress = Gtk.ProgressBar(opacity=0, margin_start=28, margin_end=28)

        body = box(header, self.top, self.progress, self.stack, self.media, v=True, gap=0)
        self.toasts = Adw.ToastOverlay(child=body)
        self.toasts.set_overflow(Gtk.Overflow.HIDDEN)
        self.sheet = Sheet(self.toasts, WIDTH, HEIGHT)
        self.sheet.connect("closed", self._revealed)
        self.set_child(self.sheet)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("enter", lambda *_: self.sheet.set_dropping(True) or Gdk.DragAction.COPY)
        drop.connect("leave", lambda *_: self.sheet.set_dropping(False))
        drop.connect("drop", self._dropped)
        self.add_controller(drop)
        self.connect("notify::is-active", self._focus_changed)
        self.connect("close-request", lambda *_: self.hide_panel() or True)
        self.page = None
        self.show_page("clips")

    # Opening and closing
    def toggle(self):
        self.hide_panel() if self.open and self.is_active() else self.show_panel()

    def show_panel(self, page=None):
        if page:
            self.show_page(page)
        elif not self.app.config["devices"] and not self.app.history.items and self.page != "pair":
            self.show_page("pair")
        self.open, self.was_active = True, False
        self.refresh()
        self.present()
        GLib.timeout_add(20, self._place)

    def _place(self):
        surface = self.get_surface()
        if not self.open or not surface:
            return False
        if isinstance(surface, GdkX11.X11Surface) and self.app.xdisplay:
            x, y, k = self.app.top_centre()
            self.app.xdisplay.place(surface.get_xid(), int((x - WIDTH / 2 - SIDE) * k), y * k)
            # The shadow around the panel lets clicks through to whatever is behind it
            self.app.xdisplay.clickable(surface.get_xid(), SIDE, 0, WIDTH, self.sheet.h + 12, k)
        self.sheet.base = NOTCH_H if self.app.notch.showing else 0
        self.sheet.open()
        if self.page in dict(self.TABS):
            self.search.grab_focus()
        return False

    def hide_panel(self):
        self.open = False
        self.sheet.base = NOTCH_H if self.app.notch.showing else 0
        self.sheet.close()

    def _revealed(self, *_):
        if not self.open:
            self.set_visible(False)
            self.search.set_text("")
            if self.page != "clips":
                self.show_page("clips")

    def _focus_changed(self, *_):
        if self.is_active():
            self.was_active = True
        else:
            self.left()

    def clicked_at(self, dx, dy):
        """Clicking bare desktop moves no focus, so the panel would not notice on its own."""
        if abs(dx) > WIDTH / 2 or dy > self.sheet.h:
            self.left()

    def left(self):
        if self.was_active and self.open and not self.busy and self.page != "pair" and not self.app.config["pinned_open"]:
            self.hide_panel()

    def _pin(self):
        self.app.config["pinned_open"] = self.pin_btn.get_active()

    def _key(self, _, key, code, mods):
        ctrl = mods & Gdk.ModifierType.CONTROL_MASK
        if key == Gdk.KEY_Escape:
            if self.page in dict(self.TABS):
                self.hide_panel()
            else:
                self.back()
            return True
        if ctrl and Gdk.KEY_1 <= key <= Gdk.KEY_4:
            self.show_page(self.TABS[key - Gdk.KEY_1][0])
            return True
        if key == Gdk.KEY_Down and self.search.get_focus_child():
            row = self.lists.get(self.page) and self.lists[self.page].get_first_child()
            if row:
                row.grab_focus()
                return True
        return False

    def _dropped(self, _, files, x, y):
        self.sheet.set_dropping(False)
        self.app.send_files([f.get_path() for f in files.get_files()])
        return True

    def choose_files(self):
        def done(d, res):
            self.busy = False
            try:
                self.app.send_files([f.get_path() for f in d.open_multiple_finish(res)])
            except GLib.Error:
                pass
        self.busy = True
        Gtk.FileDialog(title="Send to phone").open_multiple(self, None, done)

    # Pages
    def _page(self, key, content):
        inner = Gtk.Stack()
        inner.add_named(Gtk.ScrolledWindow(child=content, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True), "list")
        cat, title, text = Gtk.Image(pixel_size=96), label("", "title", x=.5), label("", "muted", x=.5, wrap=True, lines=0)
        text.set_justify(Gtk.Justification.CENTER)
        text.set_max_width_chars(44)
        inner.add_named(box(cat, title, text, v=True, gap=5, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER,
                            margin_bottom=44), "empty")
        inner.cat, inner.title, inner.text = cat, title, text
        content.holder = inner
        self.stack.add_named(inner, key)

    def _tab(self, key):
        if self.page != key:
            self.show_page(key)

    def show_page(self, page):
        if self.page == "pair" and page != "pair":
            self.app.net.set_pairing(False)
        self.page = page
        tab = page in self.tab_buttons
        if tab:
            self.tab_buttons[page].set_active(True)
        self.top.set_visible(tab)
        self.back_btn.set_visible(not tab)
        self.face.set_visible(tab)
        for b in (self.ring_btn, self.file_btn, self.pin_btn, self.gear_btn):
            b.set_visible(tab)
        self.stack.set_visible_child_name(page)
        if page == "pair":
            self.app.net.set_pairing(True)
            self._show_qr()
        elif page == "settings":
            self._build_settings()
        elif page == "sms":
            self.app.request({"t": "sms_list"})
        elif page == "photos":
            self.app.request({"t": "photos_list"})
        self.refresh()
        if tab and self.open:
            self.search.grab_focus()

    def back(self):
        self.show_page({"chat": "sms", "pair": "settings" if self.app.config["devices"] else "clips"}.get(self.page, "clips"))

    def update_header(self):
        a, s = self.app, self.app.phone
        name = a.phone_name or a.config.last_device_name()
        if self.page in ("settings", "pair"):
            text = {"settings": "Settings", "pair": "Pair a phone"}[self.page]
        elif self.page == "chat":
            text = self.conversation["name"]
        elif a.phone_name:
            bat = s.get("battery")
            text = name + (f" · {bat}%{' · charging' if s.get('charging') else ''}" if bat is not None else "")
        else:
            text = f"{name} is away" if name else "No phone yet"
        self.status.set_label(text)
        self.face.set_from_paintable(a.cats["head" if a.phone_name or not name else "head-away"])
        for b in (self.ring_btn, self.file_btn):
            b.set_sensitive(bool(a.phone_name))
        m = a.phone_playing
        self.media.set_visible(bool(m) and self.page in self.tab_buttons)
        if m:
            self.media_text.set_label(m["title"] + (f" · {m['artist']}" if m.get("artist") else ""))
            self.media_play.set_icon_name(f"media-playback-{'pause' if m['playing'] else 'start'}-symbolic")

    def refresh(self):
        self.update_header()
        if not self.open and self.page != "chat":
            return
        q = self.search.get_text()
        if self.page == "clips":
            self._fill("clips", [self._clip_row(i) for i in self.app.history.search(q)], "Nothing here yet",
                       "What you copy shows up here", q)
        elif self.page == "sms":
            ql = q.lower().strip()
            rows = [self._thread_row(t) for t in self.app.threads
                    if ql in t["name"].lower() or ql in t["addr"] or ql in t["snippet"].lower()]
            if PHONE.match(q.strip()) and self.app.phone_name:
                rows.insert(0, self._row([label(f"Message {q.strip()}", "pinned")],
                                         lambda: self.open_chat({"id": 0, "addr": q.strip(), "name": q.strip()})))
            self._phone_page("sms", rows, "No messages", "Texts on your phone show up here", q)
        elif self.page == "notifs":
            rows = [self._notif_row(n) for n in reversed(self.app.notifs.values())
                    if q.lower() in (n["app"] + n["title"] + n["text"]).lower()]
            self._phone_page("notifs", rows, "All quiet", "Your phone's notifications show up here", q)
        elif self.page == "photos":
            cells = []
            for p in self.app.photos:
                tex = q.lower() in p["name"].lower() and texture(base64.b64decode(p["thumb"]))
                if tex:
                    c = Gtk.FlowBoxChild(child=thumb(tex, 120, 120), tooltip_text=f"Save {p['name']}")
                    c.photo = p
                    cells.append(c)
            self._phone_page("photos", cells, "No photos", "Recent shots from your phone show up here", q)
        elif self.page == "chat":
            self._fill_chat()

    def _phone_page(self, key, rows, title, text, q):
        cap = {"sms": "sms", "notifs": "notif", "photos": "photos"}[key]
        if not self.app.phone_name:
            title, text = "Your phone is away", "Kavro reconnects by itself on the same Wi-Fi"
            rows = rows if key != "photos" else []
        elif not self.app.phone.get("caps", {}).get(cap, True):
            title, text, q = "Turned off on your phone", f"Open Kavro on {self.app.phone_name} and allow access", ""
            rows = []
        self._fill(key, rows, title, text, q if self.app.phone_name else "")

    def _fill(self, key, rows, title, text, q):
        w = self.lists[key]
        clear(w)
        for r in rows:
            w.append(r)
        h = w.holder
        if not rows:
            h.title.set_label("No matches" if q else title)
            h.text.set_label("Try another word" if q else text)
            h.cat.set_from_paintable(self.app.cats[self.app.mood()])
        h.set_visible_child_name("list" if rows else "empty")

    def _activate_first(self):
        row = self.lists.get(self.page) and self.lists[self.page].get_first_child()
        if row and self.page != "photos" and row.fn:
            row.fn()

    def _row(self, kids, fn, actions=()):
        line = box(*kids, gap=12)
        if actions:
            tail = box(*actions, gap=0, opacity=0)
            line.append(tail)
        row = Gtk.ListBoxRow(child=line, activatable=bool(fn))
        row.fn = fn
        if actions:
            hover = Gtk.EventControllerMotion()
            focus = Gtk.EventControllerFocus()
            for c, on, off in ((hover, "enter", "leave"), (focus, "enter", "leave")):
                c.connect(on, lambda *_: tail.set_opacity(1))
                c.connect(off, lambda *_: tail.set_opacity(0))
                row.add_controller(c)
        return row

    def _clip_row(self, i):
        a = self.app
        meta = label(f"{'Pinned · ' if i['pin'] else ''}{i['from']} · {ago(i['ts'])}", "small", "pinned" if i["pin"] else "muted")
        if i["kind"] == "image":
            try:
                pic = thumb(Gdk.Texture.new_from_filename(i["file"]), 92, 56)
            except GLib.Error:
                pic = label("Image", "clip")
            kids = [box(pic, box(label("Image", "clip"), meta, v=True, gap=2, valign=Gtk.Align.CENTER), gap=14, hexpand=True)]
        else:
            text = label(re.sub(r"\s*\n\s*", "\n", i["text"].strip())[:400], "clip", wrap=True, lines=2)
            kids = [box(text, meta, v=True, gap=2, hexpand=True)]
        acts = []
        if i["kind"] == "text" and URL.match(i["text"].strip()) and a.phone_name:
            acts.append(icon_button("phone-symbolic", "Open on phone", lambda: a.open_on_phone(i["text"].strip())))
        acts += [icon_button("view-pin-symbolic", "Unpin" if i["pin"] else "Pin",
                             lambda: (a.history.toggle_pin(i), self.refresh())),
                 icon_button("user-trash-symbolic", "Delete", lambda: (a.history.remove(i), self.refresh()))]
        return self._row(kids, lambda: a.use_clip(i), acts)

    def _thread_row(self, t):
        top = box(label(t["name"], "device", hexpand=True), label(ago(t["date"] / 1000), "small", "muted"))
        if t.get("unread"):
            top.insert_child_after(box(css=["unread"], valign=Gtk.Align.CENTER), top.get_first_child())
        return self._row([box(top, label(t["snippet"].replace("\n", " "), "muted"), v=True, gap=1, hexpand=True)],
                         lambda: self.open_chat(t))

    def _notif_row(self, n):
        a, key = self.app, n["key"]
        kids = []
        tex = n.get("icon") and texture(base64.b64decode(n["icon"]))
        if tex:
            img = Gtk.Image(paintable=tex, pixel_size=34, valign=Gtk.Align.START, margin_top=2)
            kids.append(img)
        col = box(label(f"{n['app']} · {ago(n['when'] / 1000)}", "small", "muted"), label(n["title"], "device"), v=True, gap=1,
                  hexpand=True)
        if n["text"]:
            col.append(label(n["text"], "muted", wrap=True, lines=3))
        code = find_otp(n["title"] + " " + n["text"])
        if code:
            p = pill(f"Copy {code}", lambda: a.copy_text(code), "go", "tiny")
            p.set_halign(Gtk.Align.START)
            p.set_margin_top(6)
            col.append(p)
        if n.get("reply"):
            e = Gtk.Entry(placeholder_text="Reply", css_classes=["field"], margin_top=6)

            def send(*_):
                if e.get_text().strip():
                    a.net.send({"t": "notif_reply", "key": key, "text": e.get_text().strip()})
                    e.set_text("")
                    self.toast("Reply sent")
            e.connect("activate", send)
            col.append(e)
        kids.append(col)
        return self._row(kids, None, [icon_button("window-close-symbolic", "Dismiss on phone", lambda: a.dismiss(key))])

    # Messages
    def open_chat(self, t):
        self.conversation = t
        self.app.messages = []
        self.show_page("chat")
        self.app.request({"t": "sms_open", "thread": t["id"], "addr": t["addr"]})
        self.reply.grab_focus()

    def _fill_chat(self):
        clear(self.chat)
        day = None
        for m in self.app.messages:
            d = time.strftime("%-d %B", time.localtime(m["date"] / 1000))
            if d != day:
                self.chat.append(label(d, "small", "muted", x=.5, margin_top=8))
                day = d
            b = label(m["body"], "bubble", *(["me"] if m["me"] else []), wrap=True, lines=0, selectable=True,
                      halign=Gtk.Align.END if m["me"] else Gtk.Align.START, max_width_chars=44)
            b.set_tooltip_text(time.strftime("%H:%M", time.localtime(m["date"] / 1000)))
            self.chat.append(b)

    def _send_sms(self):
        text, c = self.reply.get_text().strip(), self.conversation
        if not text:
            return
        if not self.app.phone_name:
            return self.toast("Your phone is away")
        self.app.net.send({"t": "sms_send", "addr": c["addr"], "thread": c["id"], "body": text})
        self.app.messages.append({"me": True, "body": text, "date": time.time() * 1000})
        self.reply.set_text("")
        self._fill_chat()

    # Settings and pairing
    def _build_settings(self):
        b, c, a = self.settings_box, self.app.config, self.app
        clear(b)

        def row(title, sub, tail):
            b.append(box(box(label(title, "device"), label(sub, "small", "muted", wrap=True, lines=0), v=True, gap=1,
                             hexpand=True), tail, gap=16, css=["setting"]))

        def switch(title, sub, on, fn):
            s = Gtk.Switch(active=on, valign=Gtk.Align.CENTER)
            s.update_property([Gtk.AccessibleProperty.LABEL], [title])
            s.connect("notify::active", lambda *_: fn(s.get_active()))
            row(title, sub, s)

        for did, d in c["devices"].items():
            here = a.net.peer and a.net.peer.id == did
            row(d["name"], "Connected" if here else "Away",
                pill("Unpair", lambda did=did: (a.net.forget(did), self._build_settings()), "danger"))
        row("Add a phone", "Scan a code with the Kavro app", pill("Pair", lambda: self.show_page("pair"), "go"))
        if desktop.Shortcut.available():
            switch(f"Open with {desktop.Shortcut.LABEL}", "From any app", desktop.Shortcut.enabled(), desktop.Shortcut.set)
        switch("Start at login", "Keeps your clipboard history and phone connected", desktop.Autostart.enabled(),
               desktop.Autostart.set)
        switch("Notch", "Move the mouse to the top centre. Click to open, drop files to send", c["notch"], a.show_notch)
        switch("Share clipboard", "Copy here, paste on your phone", c["clipboard"], lambda v: c.__setitem__("clipboard", v))
        switch("Show phone notifications", "As desktop notifications", c["notifications"],
               lambda v: c.__setitem__("notifications", v))
        switch("Phone as trackpad", "Lets your phone move the pointer and type here", c["remote_input"],
               lambda v: c.__setitem__("remote_input", v))
        row("Clipboard history", "Pinned items stay",
            pill("Clear", lambda: (a.history.clear(), self.toast("History cleared")), "danger"))
        b.append(label(f"Kavro {__version__}", "small", "muted", margin_start=14, margin_top=10))

    def _show_qr(self):
        clear(self.pair_box)
        qr = QrCode.encode_text(self.app.net.pair_uri(), QrCode.Ecc.LOW)
        n = qr.get_size()
        area = Gtk.DrawingArea(content_width=216, content_height=216, css_classes=["qr"])

        def draw(_, cr, w, h):
            cell = min(w, h) / n
            cr.set_source_rgb(.047, .05, .09)
            cr.set_antialias(1)
            for y in range(n):
                for x in range(n):
                    if qr.get_module(x, y):
                        cr.rectangle(x * cell, y * cell, cell, cell)
            cr.fill()
        area.set_draw_func(draw)
        area.update_property([Gtk.AccessibleProperty.LABEL], ["Pairing QR code"])
        steps = box(label("Scan with your phone", "title"),
                    label("Open Kavro on your phone and point it at this code. Both need to be on the same Wi-Fi.", "muted",
                          wrap=True, lines=0, max_width_chars=26),
                    label(f"No camera? Choose {self.app.config.name} from the list on your phone.", "muted", wrap=True,
                          lines=0, max_width_chars=26, margin_top=10), v=True, gap=6, valign=Gtk.Align.CENTER)
        self.pair_box.append(box(area, steps, gap=28))

    def show_code(self, code, name):
        clear(self.pair_box)
        self.pair_box.append(box(
            label(f"Does {name} show this code?", "title", x=.5), label(f"{code[:3]} {code[3:]}", "code", x=.5),
            label("If the codes differ, someone else may be on your network.", "muted", x=.5),
            box(pill("No", lambda: self.app.net.decide(False)), pill("Yes, pair", lambda: self._accept(), "go"),
                gap=10, halign=Gtk.Align.CENTER, margin_top=14), v=True, gap=8))

    def _accept(self):
        self.app.net.decide(True)
        clear(self.pair_box)
        self.pair_box.append(label("Now confirm on your phone", "title", x=.5))

    def toast(self, text, button=None, fn=None):
        t = Adw.Toast(title=GLib.markup_escape_text(text), timeout=3)
        if button:
            t.set_button_label(button)
            t.connect("button-clicked", lambda *_: fn())
        self.toasts.add_toast(t)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id="app.kavro.Kavro", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.panel = None
        self.phone_name = None
        self.phone, self.threads, self.messages, self.photos, self.notifs = {}, [], [], [], {}
        self.phone_playing = self.playing = None
        self.happy_until = 0
        self.ringing = False

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.hold()
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        fc = ctypes.CDLL(ctypes.util.find_library("fontconfig") or "libfontconfig.so.1")
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fc.FcConfigAppFontAddFile(None, str(ASSETS / "Figtree.ttf").encode())
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).parent / "style.css"))
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.cats = {m: Gdk.Texture.new_from_filename(str(ASSETS / f"cat-{m}.png")) for m in ("awake", "asleep", "happy")}
        self.cats |= {k: Gdk.Texture.new_from_filename(str(ASSETS / f)) for k, f in (("head", "tray.png"), ("head-away", "tray-away.png"))}
        try:
            self.xdisplay = Display()
        except OSError:
            self.xdisplay = None
        self.remote = None
        self.config, self.history = Config(), History()
        self.net = Net(self.config, lambda m: GLib.idle_add(self._handle, m))
        self.panel = Panel(self)
        self.net.start()
        self.discovery = desktop.Discovery(self.config.name, PORT, self.net.fp)
        self.notifier = desktop.Notifier()
        self.players = desktop.Players(self._players_changed)
        self.tray = desktop.Tray(self.panel.toggle, [
            ("Open Kavro", self.panel.show_panel), ("Ring phone", self.ring_phone),
            ("Settings", lambda: self.panel.show_panel("settings")), ("Quit", self.quit)])
        self.notch = Notch(self)
        if self.config["notch"]:
            self.notch.appear()
        self.clipboard = display.get_clipboard()
        self.clipboard.connect("changed", self._clipboard_changed)

    def do_command_line(self, cl):
        args = cl.get_arguments()[1:]
        if args[:1] == ["--background"]:
            pass
        elif args[:1] == ["--version"]:
            cl.print_literal(f"Kavro {__version__}\n")
        elif args[:1] == ["pair"]:
            self.panel.show_panel("pair")
        elif args[:1] == ["send"]:
            self.send_files([cl.create_file_for_arg(a).get_path() for a in args[1:]])
        elif args:
            cl.printerr_literal("Usage: kavro [pair | send FILE… | --background | --version]\n")
            return 2
        else:
            self.panel.toggle()
        return 0

    def top_centre(self):
        """Middle of the main screen, just under the top bar: (x, y, scale)."""
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitors().get_item(0)
        geo = mon.get_geometry()
        return geo.x + geo.width / 2, mon.get_workarea().y, mon.get_scale_factor()

    def show_notch(self, on):
        self.config["notch"] = on
        if on:
            self.notch.appear()
        else:
            self.notch.set_visible(False)

    def mood(self):
        if time.time() < self.happy_until:
            return "happy"
        return "awake" if self.phone_name or not self.config["devices"] else "asleep"

    def request(self, m):
        if self.phone_name:
            self.net.send(m)

    # Clipboard
    def _clipboard_changed(self, cb):
        if cb.is_local():
            return
        f = cb.get_formats()
        if f.contain_mime_type("x-kde-passwordManagerHint"):
            return  # a password manager asked us to look away
        if f.contain_gtype(Gdk.Texture) and not f.contain_mime_type("text/plain"):
            cb.read_texture_async(None, self._got_texture)
        elif f.contain_gtype(str) or f.contain_mime_type("text/plain"):
            cb.read_text_async(None, self._got_text)

    def _got_text(self, cb, res):
        try:
            text = cb.read_text_finish(res)
        except GLib.Error:
            return
        if text and self.history.add_text(text, "This computer"):
            if self.config["clipboard"]:
                self.request({"t": "clip", "text": text})
            self.panel.refresh()

    def _got_texture(self, cb, res):
        try:
            tex = cb.read_texture_finish(res)
        except GLib.Error:
            return
        if tex:
            item = self.history.add_image(tex.save_to_png_bytes().get_data(), "This computer")
            if self.config["clipboard"] and self.phone_name:
                self.net.send_file(item["file"], "clip")
            self.panel.refresh()

    def set_clipboard(self, text):
        self.clipboard.set_content(Gdk.ContentProvider.new_for_value(text))

    def copy_text(self, text):
        self.set_clipboard(text)
        self.panel.toast(f"Copied {text}")

    def use_clip(self, item):
        if item["kind"] == "image":
            try:
                self.clipboard.set_content(Gdk.ContentProvider.new_for_value(Gdk.Texture.new_from_filename(item["file"])))
            except GLib.Error:
                return self.panel.toast("That image is gone")
        else:
            self.set_clipboard(item["text"])
            if self.config["clipboard"]:
                self.request({"t": "clip", "text": item["text"]})
        self.happy_until = time.time() + 3
        if self.config["pinned_open"]:
            self.panel.toast("Copied")
        else:
            self.panel.hide_panel()

    def open_on_phone(self, url):
        self.net.send({"t": "url", "url": url})
        self.panel.toast("Sent to phone")

    # Phone actions
    def send_files(self, paths):
        paths = [p for p in paths if p]
        files = [p for p in paths if os.path.isfile(p)]
        if len(files) < len(paths):
            self.panel.toast("Folders can't be sent yet. Zip them first.")
        for p in files:
            self.net.send_file(p)

    def ring_phone(self):
        if not self.phone_name:
            return self.panel.toast("Your phone is away")
        self.ringing = not self.ringing
        self.net.send({"t": "ring", "on": self.ringing})
        self.panel.toast("Ringing your phone" if self.ringing else "Stopped ringing")

    def phone_media(self, cmd):
        self.request({"t": "pmedia", "cmd": cmd})

    def get_photo(self, p):
        self.net.send({"t": "photo_get", "id": p["id"]})
        self.panel.toast(f"Saving {p['name']}")

    def dismiss(self, key):
        self.request({"t": "notif_dismiss", "key": key})
        self.notifs.pop(key, None)
        self.panel.refresh()

    def _players_changed(self, state):
        self.playing = state
        self.request({"t": "cmedia", **(state or {"title": None})})

    # Events from the network thread
    def _handle(self, m):
        fn = getattr(self, "on_" + m["t"].lstrip("_"), None)
        if fn:
            try:
                fn(m)
            except (KeyError, TypeError, ValueError, AttributeError) as e:
                print("Kavro: ignored a malformed message:", m.get("t"), repr(e), file=sys.stderr)
        return False

    def on_up(self, m):
        self.phone_name = m["name"]
        self.ringing = False
        self.tray.set_away(False)
        self.notch.refresh()
        self._players_changed(self.playing)
        if m["new"]:
            self.happy_until = time.time() + 5
            self.panel.show_page("clips")
            self.panel.toast(f"{m['name']} is paired")
        if self.panel.page in ("sms", "photos"):
            self.request({"t": "sms_list" if self.panel.page == "sms" else "photos_list"})
        elif self.panel.page == "settings":
            self.panel._build_settings()
        self.panel.refresh()

    def on_down(self, m):
        self.phone_name, self.phone, self.phone_playing = None, {}, None
        self.notifs.clear()
        self.tray.set_away(True)
        self.notch.refresh()
        if self.panel.page == "settings":
            self.panel._build_settings()
        self.panel.refresh()

    def on_code(self, m):
        if self.panel.page == "pair":
            self.panel.show_code(m["code"], m["name"])

    def on_code_done(self, m):
        if self.panel.page == "pair" and not self.phone_name:
            self.panel._show_qr()

    def on_error(self, m):
        self._tell(m["text"])

    def _tell(self, text, *actions):
        if self.panel.open:
            b = actions[0] if actions else (None, None)
            self.panel.toast(text, *b)
        else:
            self.notifier.show(text, actions=actions)

    def on_progress(self, m):
        self.panel.progress.set_opacity(1)
        self.panel.progress.set_fraction(min(1, m["part"]))
        self.notch.say(f"{'Sending' if m['sending'] else 'Receiving'} {int(m['part'] * 100)}%")

    def on_sent(self, m):
        self.panel.progress.set_opacity(0)
        self.notch.say(f"Sent {m['name']}")
        if self.panel.open or not self.config["notch"]:
            self._tell(f"Sent {m['name']}")

    def on_file(self, m):
        self.panel.progress.set_opacity(0)
        path = Path(m["path"])
        if m["for"] == "clip":
            try:
                tex = Gdk.Texture.new_from_filename(str(path))
            except GLib.Error:
                return
            finally:
                path.unlink(missing_ok=True)
            self.clipboard.set_content(Gdk.ContentProvider.new_for_value(tex))
            self.history.add_image(tex.save_to_png_bytes().get_data(), self.phone_name or "Phone")
            self.notch.say(f"Copied from {self.phone_name}")
            return self.panel.refresh()
        folder = path.parent.as_uri()
        self._tell(f"Saved {path.name}", ("Show", lambda: Gio.AppInfo.launch_default_for_uri(folder, None)))

    def on_clip(self, m):
        text = str(m["text"])
        self.set_clipboard(text)
        if not m.get("secret"):
            self.history.add_text(text, self.phone_name or "Phone")
        self.happy_until = time.time() + 3
        self.notch.say(f"Copied from {self.phone_name}")
        self.panel.refresh()

    def on_url(self, m):
        if URL.match(str(m["url"])):
            Gio.AppInfo.launch_default_for_uri(m["url"], None)

    def on_state(self, m):
        self.phone = m
        caps = m.get("caps", {})
        if not caps.get("sms", True):  # the user turned it off on the phone, so keep nothing here either
            self.threads, self.messages = [], []
            if self.panel.page == "chat":
                self.panel.show_page("sms")
        if not caps.get("photos", True):
            self.photos = []
        if not caps.get("notif", True):
            self.notifs.clear()
        if self.panel.page in ("sms", "photos") and caps.get(self.panel.page):
            self.request({"t": "sms_list" if self.panel.page == "sms" else "photos_list"})
        self.panel.refresh() if self.panel.page in ("sms", "notifs", "photos") else self.panel.update_header()

    def on_pmedia(self, m):
        self.phone_playing = m if m.get("title") else None
        self.panel.update_header()

    def on_cmedia(self, m):
        self.players.command(m.get("cmd"))

    def on_notif(self, m):
        n = {"key": str(m["key"]), "app": str(m["app"]), "title": str(m["title"]), "text": str(m["text"]),
             "when": int(m["when"]), "icon": m.get("icon"), "reply": bool(m.get("reply"))}
        self.notifs.pop(n["key"], None)
        self.notifs[n["key"]] = n
        if self.panel.page == "notifs":
            self.panel.refresh()
        if self.config["notifications"] and not m.get("old"):
            code = find_otp(n["title"] + " " + n["text"])
            acts = [(None, lambda: self.panel.show_panel("notifs"))]
            if code:
                acts.append((f"Copy {code}", lambda: self.set_clipboard(code)))
            self.notifier.show(n["title"] or n["app"], n["text"], acts, key=n["key"], app=n["app"], urgent=bool(m.get("call")))

    def on_notif_gone(self, m):
        self.notifs.pop(m["key"], None)
        self.notifier.close(m["key"])
        if self.panel.page == "notifs":
            self.panel.refresh()

    def on_sms_threads(self, m):
        self.threads = m["threads"]
        if self.panel.page == "sms":
            self.panel.refresh()

    def on_sms_msgs(self, m):
        c = self.panel.conversation
        if self.panel.page == "chat" and c and (c["id"] == m["thread"] or c["addr"] == m.get("addr")):
            c["id"] = m["thread"]
            self.messages = m["msgs"]
            self.panel.refresh()

    def on_sms_changed(self, m):
        if self.panel.page in ("sms", "chat"):
            self.request({"t": "sms_list"})
        c = self.panel.conversation
        if self.panel.page == "chat" and c:
            self.request({"t": "sms_open", "thread": c["id"], "addr": c["addr"]})

    def on_sms_new(self, m):
        self.on_sms_changed(m)
        # Android 15 hides one-time codes from notification listeners, so those always come this way.
        code = find_otp(m["body"])
        if self.config["notifications"] and (code or not self.phone.get("caps", {}).get("notif")):
            self.notifier.show(m["name"], m["body"], [(None, lambda: self.panel.show_panel("sms"))]
                               + ([(f"Copy {code}", lambda: self.set_clipboard(code))] if code else []))

    def on_sms_result(self, m):
        if not m["ok"]:
            self._tell(f"Message not sent. {m.get('why', '')}".strip())

    def on_photos(self, m):
        self.photos = m["items"]
        if self.panel.page == "photos":
            self.panel.refresh()

    def on_ring(self, m):
        if m.get("on") is False:
            self.ringing = False
            return
        def show(sound=None):
            self.notifier.show("Here I am", "Your phone is looking for this computer", key="ring", urgent=True, sound=sound)
        if desktop.ring():
            return show()
        for s in range(3):  # let the desktop play it
            GLib.timeout_add(1 + s * 2500, lambda: show("alarm-clock-elapsed"))

    def on_lock(self, m):
        if not desktop.lock_screen():
            self.notifier.show("Could not lock this computer", "To allow it, run: sudo snap connect kavro:login-session-control"
                               if desktop.SNAP_HOME else "The system refused the request")

    def on_input(self, m):
        if not self.config["remote_input"]:
            return
        if self.remote is None:
            try:
                self.remote = RemoteInput()
            except (OSError, AttributeError) as e:
                print("Kavro: remote input unavailable:", e, file=sys.stderr)
                self.remote = False
        if self.remote:
            self.remote.handle(m)


def main():
    GLib.set_prgname("app.kavro.Kavro")
    GLib.set_application_name("Kavro")
    return App().run(sys.argv)
