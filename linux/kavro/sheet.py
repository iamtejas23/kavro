"""Two shapes cut from the same ink: the notch that peeks out of the top bar, and the panel it opens into."""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GObject, Graphene, Gsk, Gtk  # noqa: E402

SIDE = 44      # room beside the panel for the shoulders and the shadow
BELOW = 84     # room under it for the stretch and the shadow
BELLY = 9      # how far the resting bottom edge of the panel sags
NOTCH_W, NOTCH_H = 196, 32
NOTCH_WINDOW = (540, 76)

INK, GREEN = (0, 0, 0), (12 / 255, 206 / 255, 107 / 255)


def mix(a, b, t):
    return a + (b - a) * t


def spring(widget, fn, damping, stiffness):
    a = Adw.SpringAnimation.new(widget, 0, 1, Adw.SpringParams.new(damping, 1, stiffness), Adw.CallbackAnimationTarget.new(fn))
    a.set_epsilon(0.0006)
    return a


def outline(middle, width, h, shoulder, corner, belly, soft=0.0, grow=0.0):
    """Shoulders flare into the bar and the bottom is one soft curve.
    With soft at 1 (the notch) the sides lean and melt into both, like a droplet; at 0 (the panel) they run straight."""
    x0, x1, h = middle - width / 2 - grow, middle + width / 2 + grow, h + grow
    s, r = min(shoulder, h * .45), min(corner + grow, h * .55)
    b = Gsk.PathBuilder.new()
    reach, lean_in = s + 20 * soft, 9 * soft ** 4
    foot = h - r * .25 * soft + min(belly, BELLY)
    lean_out = lean_in * (foot - h + r) / (s * .6)  # same slope on both sides of the joint, so no corner shows
    b.move_to(x0 - reach, 0)
    b.cubic_to(x0 - reach * .45, 0, x0 - lean_in, s * .4, x0, s)
    b.line_to(x0, h - r)
    # One curve per half, level where they meet, so corner and belly never show a seam.
    # The faster it falls the more the weight gathers in the middle.
    low, lean = h + belly, r * .2 + max(0.0, belly - BELLY) * 4 + 22 * soft
    b.cubic_to(x0 + lean_out, foot, x0 + max(lean, lean_out), low, middle, low)
    b.cubic_to(x1 - max(lean, lean_out), low, x1 - lean_out, foot, x1, h - r)
    b.line_to(x1, s)
    b.cubic_to(x1 + lean_in, s * .4, x1 + reach * .45, 0, x1 + reach, 0)
    b.close()
    return b.to_path()


def clear(snap, width, height):
    """GTK skips a frame that holds nothing, which would leave old pixels on screen. An empty layer makes it draw."""
    snap.append_cairo(Graphene.Rect().init(0, 0, width, height))


def paint(snap, area, shape, shadow, edge=False):
    """Shadow and body share one Cairo layer, so each frame uploads a single image."""
    cr = snap.append_cairo(Graphene.Rect().init(0, 0, *area))
    middle, width, h, shoulder, corner, belly, soft = shape
    for grow in range(shadow, 0, -3):
        outline(middle, width, h + shadow / 3, shoulder, corner, belly, soft, grow).to_cairo(cr)
        cr.set_source_rgba(0, 0, 0, .018 + (shadow - grow) * .0024)
        cr.fill()
    outline(*shape).to_cairo(cr)
    cr.set_source_rgb(*INK)
    cr.fill_preserve()
    if edge:
        cr.set_source_rgb(*GREEN)
        cr.set_line_width(3)
        cr.stroke()
    else:
        # A faint rim keeps pure black readable over dark windows; none along the top, where it meets the bar
        edge_path = cr.copy_path()
        cr.new_path()
        cr.rectangle(0, 1, *area)
        cr.clip()
        cr.append_path(edge_path)
        cr.set_source_rgba(1, 1, 1, .13)
        cr.set_line_width(1)
        cr.stroke()
    cr.new_path()


class Sheet(Gtk.Widget):
    """The panel. Position 0 is the notch (or nothing, if it is hidden), 1 is open, above 1 is stretched."""
    __gsignals__ = {"closed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, child, width, height):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        self.w, self.h, self.child = width, height, child
        child.set_parent(self)
        self.pos = 0.0
        self.base = 0  # height at position 0
        self.dropping = False
        self.fall = spring(self, self._tick, 0.58, 230)
        self.rise = Adw.TimedAnimation.new(self, 1, 0, 230, Adw.CallbackAnimationTarget.new(self._tick))
        self.rise.set_easing(Adw.Easing.EASE_IN_OUT_CUBIC)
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
        self.child.allocate(self.w, self.h, -1, Gsk.Transform.new().translate(Graphene.Point().init(SIDE, 0)))

    def do_snapshot(self, snap):
        p = max(0.0, self.pos)
        t, over = min(1.0, p), p - 1
        # Past its resting point the body stretches less than it travelled, so the bounce feels elastic
        h = mix(self.base, self.h, p) if over < 0 else self.h * (1 + over * .55)
        if h < 1:
            clear(snap, self.w + 2 * SIDE, self.h + BELOW)
            return
        width = mix(NOTCH_W, self.w, 1 - (1 - t) ** 2.2)
        speed = self.fall.get_velocity() if self.fall.get_state() == Adw.AnimationState.PLAYING else 0
        belly = max(-16.0, min(40.0, BELLY + speed * 5 + max(0.0, over) * 90)) * min(1.0, max(0.0, h - NOTCH_H) / 160)
        middle = SIDE + self.w / 2
        paint(snap, (self.w + 2 * SIDE, h + BELOW), (middle, width, h, mix(24, 26, t), mix(28, 46, t), belly, 1 - t),
              int(mix(6, 20, t)), self.dropping)
        seen = max(0.0, min(1.0, (t - .3) / .45))
        if not seen:
            return
        clip = Gsk.RoundedRect()
        flat, soft = Graphene.Size().init(0, 0), Graphene.Size().init(36, 36)
        clip.init(Graphene.Rect().init(middle - width / 2, 0, width, h), flat, flat, soft, soft)
        snap.push_rounded_clip(clip)
        snap.push_opacity(seen)
        snap.save()
        snap.translate(Graphene.Point().init(0, (t - 1) * 70 if over < 0 else over * self.h * .3))
        self.snapshot_child(self.child, snap)
        snap.restore()
        snap.pop()
        snap.pop()


class NotchBody(Gtk.Widget):
    """Draws the notch and eases between its resting, hovered and talking sizes."""

    def __init__(self, child):
        super().__init__()
        self.child = child
        child.set_parent(self)
        self.size = self.start = self.goal = (NOTCH_W - 50, 0)
        self.edge = False
        self.anim = spring(self, self._tick, 0.55, 300)

    def _tick(self, v, *_):
        self.size = tuple(mix(a, b, v) for a, b in zip(self.start, self.goal))
        self.queue_allocate()
        self.queue_draw()

    def resize(self, width, height):
        if (width, height) != self.goal:
            self.start, self.goal = self.size, (width, height)
            self.anim.reset()
            self.anim.play()

    def set_edge(self, on):
        self.edge = on
        self.queue_draw()

    def do_measure(self, orientation, for_size):
        self.child.measure(orientation, -1)
        n = NOTCH_WINDOW[orientation == Gtk.Orientation.VERTICAL]
        return n, n, -1, -1

    def do_size_allocate(self, width, height, baseline):
        w, h = (max(1, round(n)) for n in self.size)
        w = max(w, self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
        h = max(h, self.child.measure(Gtk.Orientation.VERTICAL, w)[0])
        lift = min(0, self.size[1] - NOTCH_H)
        self.child.allocate(w, h, -1, Gsk.Transform.new().translate(Graphene.Point().init((width - w) / 2, lift)))

    def do_snapshot(self, snap):
        w, h = self.size
        if h < 1:
            clear(snap, *NOTCH_WINDOW)
            return
        paint(snap, NOTCH_WINDOW, (NOTCH_WINDOW[0] / 2, w, h, 24, 28, 2, 1), 6, self.edge)
        snap.push_clip(Graphene.Rect().init((NOTCH_WINDOW[0] - w) / 2, 0, w, h))
        self.snapshot_child(self.child, snap)
        snap.pop()
