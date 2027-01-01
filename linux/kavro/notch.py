"""The notch: slides out of the top bar when the mouse comes near, or when there is something to say. Click to open, drop files to send."""
import time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("GdkX11", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .sheet import NOTCH_H, NOTCH_W, NOTCH_WINDOW, NotchBody  # noqa: E402


class Notch(Gtk.Window):
    def __init__(self, app):
        super().__init__(application=app, decorated=False, resizable=False, title="Kavro notch", css_classes=["kavro"],
                         focusable=False, can_focus=False)
        self.app, self.timer, self.hover = app, 0, False
        self.near, self.left = False, 0.0
        self.face = Gtk.Image(pixel_size=20)
        self.slot = Gtk.Box(css_classes=["slot"], hexpand=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.text = Gtk.Label(css_classes=["said"], hexpand=True, visible=False, ellipsize=Pango.EllipsizeMode.END)
        self.dot = Gtk.Box(css_classes=["dot"], valign=Gtk.Align.CENTER)
        row = Gtk.Box(spacing=8, margin_start=26, margin_end=28)
        for w in (self.face, self.slot, self.text, self.dot):
            row.append(w)
        self.body = NotchBody(row)
        self.set_child(self.body)
        self.set_default_size(*NOTCH_WINDOW)

        click = Gtk.GestureClick()
        click.connect("released", lambda *_: app.panel.toggle())
        self.body.add_controller(click)
        over = Gtk.EventControllerMotion()
        over.connect("enter", lambda *_: self._hover(True))
        over.connect("leave", lambda *_: self._hover(False))
        self.body.add_controller(over)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("enter", self._drag_in)
        drop.connect("leave", lambda *_: self._drag_out())
        drop.connect("drop", self._dropped)
        self.body.add_controller(drop)
        self.connect("close-request", lambda *_: True)
        GLib.timeout_add(40, self._watch)
        self.connect("map", lambda *_: GLib.timeout_add(30, self.place))
        self.get_display().get_monitors().connect("items-changed", lambda *_: GLib.timeout_add(500, self.place))

    def appear(self):
        """A dock window sits on every workspace, never takes focus, and steps aside for fullscreen video."""
        if not self.app.xdisplay:
            return
        self.refresh()
        self.realize()
        self.app.xdisplay.make_dock(self.get_surface().get_xid())
        self.set_visible(True)

    def place(self):
        if self.get_mapped():
            self._shape()
            x, y, k = self.app.top_centre()
            self.app.xdisplay.place(self.get_surface().get_xid(), int((x - NOTCH_WINDOW[0] / 2) * k), y * k, focus=False)
        return False

    def _watch(self):
        """Asking where the pointer is costs next to nothing and, unlike a hidden hot corner, never swallows a click."""
        if not self.get_mapped():
            return True
        x, y, k = self.app.top_centre()
        px, py, pressed = self.app.xdisplay.pointer()
        if pressed and py / k >= y:  # the top bar is left alone: the tray icon there toggles the panel itself
            self.app.panel.clicked_at(px / k - x, py / k - y)
        room = 70 if self.near else 30  # leaving takes a little more than arriving, so it never flickers
        inside = abs(px / k - x) < NOTCH_W / 2 + room and y - 40 <= py / k < y + NOTCH_H + room
        now = time.monotonic()
        if inside and not self.near and self.app.xdisplay.fullscreen():
            inside = False  # leave films and games alone
        if inside:
            self.left = now
        if inside != self.near and (inside or now - self.left > .3):
            self.near = inside
            self._fit()
        return True

    @property
    def showing(self):
        return self.get_mapped() and (self.near or self.text.get_visible())

    def _shape(self):
        """Only the visible notch takes clicks; the clear area around it belongs to whatever is below."""
        surface = self.get_surface()
        if surface:
            w, h = self.body.goal
            self.app.xdisplay.clickable(surface.get_xid(), int((NOTCH_WINDOW[0] - w) / 2), 0, int(w), int(h), self.get_scale_factor())

    def refresh(self):
        a = self.app
        self.face.set_from_paintable(a.cats["head" if a.phone_name or not a.config["devices"] else "head-away"])
        (self.dot.add_css_class if a.phone_name else self.dot.remove_css_class)("on")

    def _fit(self):
        grow = 10 if self.hover else 0
        if self.text.get_visible():
            need = self.text.measure(Gtk.Orientation.HORIZONTAL, -1)[1] + 20 + 7 + 54 + 16 + 14
            self.body.resize(max(NOTCH_W, min(NOTCH_WINDOW[0] - 110, need)) + grow, NOTCH_H + 8)
        elif not self.near:
            self.body.resize(NOTCH_W - 50, 0)
        else:
            self.body.resize(NOTCH_W + grow, NOTCH_H + (5 if self.hover else 0))
        self._shape()

    def _hover(self, on):
        self.hover = on
        self._fit()

    def say(self, text, seconds=2.4):
        """Widen, show a line, and shrink back."""
        if not self.get_mapped() or self.app.xdisplay.fullscreen():
            return
        if self.timer:
            GLib.source_remove(self.timer)
        self.text.set_label(text)
        self.text.set_visible(True)
        self.slot.set_visible(False)
        self._fit()
        self.timer = GLib.timeout_add(int(seconds * 1000), self._quiet)

    def _quiet(self):
        self.timer = 0
        self.text.set_visible(False)
        self.slot.set_visible(True)
        self._fit()
        return False

    def _drag_in(self, *_):
        self.body.set_edge(True)
        self.say("Drop to send" if self.app.phone_name else "Your phone is away", 30)
        return Gdk.DragAction.COPY

    def _drag_out(self):
        self.body.set_edge(False)
        self.say("Drop to send" if self.app.phone_name else "Your phone is away", .2)

    def _dropped(self, _, files, x, y):
        self.body.set_edge(False)
        self.say("Sending" if self.app.phone_name else "Your phone is away")
        self.app.send_files([f.get_path() for f in files.get_files()])
        return True
