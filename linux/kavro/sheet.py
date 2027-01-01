"""The panel's body: a drop of ink that falls from the top bar, stretches, and settles like jelly."""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GObject, Graphene, Gsk, Gtk  # noqa: E402

SIDE = 44      # room beside the body for the shoulders and the shadow
BELOW = 84     # room under it for the stretch and the shadow
SHOULDER = 26  # concave curve where the body pours out of the bar
CORNER = 46
BELLY = 9      # how far the resting bottom edge sags


def rgba(text):
    c = Gdk.RGBA()
    c.parse(text)
    return c


INK, GREEN = rgba("#0c0d17"), rgba("#0cce6b")


class Sheet(Gtk.Widget):
    __gsignals__ = {"closed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, child, width, height):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        self.w, self.h, self.child = width, height, child
        child.set_parent(self)
        self.pos = 0.0  # 0 hidden, 1 at rest, above 1 stretched
        self.dropping = False
        target = Adw.CallbackAnimationTarget.new(self._tick)
        self.fall = Adw.SpringAnimation.new(self, 0, 1, Adw.SpringParams.new(0.58, 1, 230), target)
        self.fall.set_epsilon(0.0006)
        self.rise = Adw.TimedAnimation.new(self, 1, 0, 190, Adw.CallbackAnimationTarget.new(self._tick))
        self.rise.set_easing(Adw.Easing.EASE_IN_CUBIC)
        self.rise.connect("done", lambda *_: self.pos < 0.01 and self.emit("closed"))

    def _tick(self, value, *_):
        self.pos = value
        self.queue_draw()

    def open(self):
        self.rise.pause()
        self.fall.set_value_from(self.pos)
        self.fall.play()

    def close(self):
        self.fall.pause()
        self.rise.set_value_from(self.pos)
        self.rise.play()

    def set_dropping(self, on):
        self.dropping = on
        self.queue_draw()

    def do_measure(self, orientation, for_size):
        # Measuring the child is required before allocating it
        self.child.measure(orientation, -1)
        n = self.w + 2 * SIDE if orientation == Gtk.Orientation.HORIZONTAL else self.h + BELOW
        return n, n, -1, -1

    def do_size_allocate(self, width, height, baseline):
        move = Gsk.Transform.new().translate(Graphene.Point().init(SIDE, 0))
        self.child.allocate(self.w, self.h, -1, move)

    def _outline(self, h, belly, grow=0.0):
        """Shoulders flare into the bar, sides run straight, and the bottom is one soft curve."""
        x0, x1, h = SIDE - grow, SIDE + self.w + grow, h + grow
        s = min(SHOULDER, h * .45)
        r = min(CORNER + grow, h * .5)
        b = Gsk.PathBuilder.new()
        b.move_to(x0 - s, 0)
        b.cubic_to(x0 - s * .4, 0, x0, s * .4, x0, s)
        b.line_to(x0, h - r)
        b.cubic_to(x0, h - r * .35, x0 + r * .35, h, x0 + r, h)
        b.cubic_to(x0 + self.w * .34, h + belly, x1 - self.w * .34, h + belly, x1 - r, h)
        b.cubic_to(x1 - r * .35, h, x1, h - r * .35, x1, h - r)
        b.line_to(x1, s)
        b.cubic_to(x1, s * .4, x1 + s * .4, 0, x1 + s, 0)
        b.close()
        return b.to_path()

    def do_snapshot(self, snap):
        p = self.pos
        if p <= 0.004:
            return
        over = p - 1
        # Past its resting point the body stretches less than it travelled, so the bounce feels elastic
        h = self.h * (p if over < 0 else 1 + over * .55)
        playing = self.fall.get_state() == Adw.AnimationState.PLAYING
        speed = self.fall.get_velocity() if playing else 0
        belly = max(-16.0, min(40.0, BELLY + speed * 5 + max(0.0, over) * 90)) * min(1.0, h / 160)
        for grow in range(20, 0, -2):
            snap.append_fill(self._outline(h + 7, belly, grow), Gsk.FillRule.WINDING, rgba(f"rgba(0,0,0,{.012 + (20 - grow) * .0016:.4f})"))
        body = self._outline(h, belly)
        snap.append_fill(body, Gsk.FillRule.WINDING, INK)
        if self.dropping:
            snap.append_stroke(body, Gsk.Stroke.new(3), GREEN)
        clip = Gsk.RoundedRect()
        flat, soft = Graphene.Size().init(0, 0), Graphene.Size().init(CORNER * .8, CORNER * .8)
        clip.init(Graphene.Rect().init(SIDE, 0, self.w, h), flat, flat, soft, soft)
        snap.push_rounded_clip(clip)
        snap.save()
        snap.translate(Graphene.Point().init(0, h - self.h if over < 0 else over * self.h * .3))
        self.snapshot_child(self.child, snap)
        snap.restore()
        snap.pop()
