"""The few X11 calls GTK 4 no longer offers: placing a window, focusing it, and synthetic input (XTest)."""
import ctypes as C
import ctypes.util
import threading


class _ClientMessage(C.Structure):
    _fields_ = [("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int), ("display", C.c_void_p),
                ("window", C.c_ulong), ("message_type", C.c_ulong), ("format", C.c_int), ("data", C.c_long * 5)]


class _Event(C.Union):
    _fields_ = [("client", _ClientMessage), ("pad", C.c_long * 24)]


def _lib(name, fallback):
    return C.CDLL(ctypes.util.find_library(name) or fallback)


class Display:
    def __init__(self):
        self.lock = threading.Lock()
        x = self.x = _lib("X11", "libX11.so.6")
        x.XOpenDisplay.restype = C.c_void_p
        x.XOpenDisplay.argtypes = [C.c_char_p]
        x.XDefaultRootWindow.restype = C.c_ulong
        x.XDefaultRootWindow.argtypes = [C.c_void_p]
        x.XInternAtom.restype = C.c_ulong
        x.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
        x.XMoveWindow.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int]
        x.XSendEvent.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_long, C.c_void_p]
        x.XFlush.argtypes = [C.c_void_p]
        x.XSync.argtypes = [C.c_void_p, C.c_int]
        x.XQueryPointer.argtypes = [C.c_void_p, C.c_ulong] + [C.c_void_p] * 7
        x.XFree.argtypes = [C.c_void_p]
        x.XGetWindowProperty.argtypes = [C.c_void_p, C.c_ulong, C.c_ulong, C.c_long, C.c_long, C.c_int, C.c_ulong] + [C.c_void_p] * 5
        x.XChangeProperty.argtypes = [C.c_void_p, C.c_ulong, C.c_ulong, C.c_ulong, C.c_int, C.c_int, C.c_void_p, C.c_int]
        self.ext = _lib("Xext", "libXext.so.6")
        self.ext.XShapeCombineRectangles.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_int]
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise OSError("no X display")
        self.root = x.XDefaultRootWindow(self.d)

    def atom(self, name):
        return self.x.XInternAtom(self.d, name.encode(), 0)

    def _tell_wm(self, xid, kind, *data):
        ev = _Event()
        ev.client.type = 33
        ev.client.window = xid
        ev.client.message_type = self.atom(kind)
        ev.client.format = 32
        for i, v in enumerate(data):
            ev.client.data[i] = v
        self.x.XSendEvent(self.d, self.root, 0, (1 << 19) | (1 << 20), C.byref(ev))

    def make_dock(self, xid):
        """Call before the window is shown."""
        with self.lock:
            kind = (C.c_ulong * 1)(self.atom("_NET_WM_WINDOW_TYPE_DOCK"))
            self.x.XChangeProperty(self.d, xid, self.atom("_NET_WM_WINDOW_TYPE"), 4, 32, 0, kind, 1)
            self.x.XSync(self.d, 0)

    def pointer(self):
        root, child, rx, ry, wx, wy, mask = C.c_ulong(), C.c_ulong(), C.c_int(), C.c_int(), C.c_int(), C.c_int(), C.c_uint()
        with self.lock:
            self.x.XQueryPointer(self.d, self.root, *(C.byref(v) for v in (root, child, rx, ry, wx, wy, mask)))
        return rx.value, ry.value, bool(mask.value & 0x700)  # any mouse button held

    def _longs(self, xid, name):
        kind, size, count, rest, data = C.c_ulong(), C.c_int(), C.c_ulong(), C.c_ulong(), C.POINTER(C.c_ulong)()
        if self.x.XGetWindowProperty(self.d, xid, self.atom(name), 0, 64, 0, 0,
                                     *(C.byref(v) for v in (kind, size, count, rest, data))) or not data:
            return []
        out = data[:count.value] if size.value == 32 else []
        self.x.XFree(data)
        return out

    def fullscreen(self):
        """Is the window in use covering the whole screen?"""
        with self.lock:
            active = self._longs(self.root, "_NET_ACTIVE_WINDOW")
            return bool(active and active[0]) and self.atom("_NET_WM_STATE_FULLSCREEN") in self._longs(active[0], "_NET_WM_STATE")

    def clickable(self, xid, x, y, w, h, scale):
        rect = (C.c_short * 4)(*(int(n * scale) for n in (x, y, w, h)))  # XRectangle; the sizes are small and positive
        with self.lock:
            self.ext.XShapeCombineRectangles(self.d, xid, 2, 0, 0, rect, 1 if w and h else 0, 0, 0)
            self.x.XFlush(self.d)

    def place(self, xid, x, y, focus=True):
        with self.lock:
            self.x.XMoveWindow(self.d, xid, x, y)
            self._tell_wm(xid, "_NET_WM_STATE", 1, self.atom("_NET_WM_STATE_ABOVE"), 0, 1)
            self._tell_wm(xid, "_NET_WM_STATE", 1, self.atom("_NET_WM_STATE_SKIP_TASKBAR"),
                          self.atom("_NET_WM_STATE_SKIP_PAGER"), 1)
            if focus:
                self._tell_wm(xid, "_NET_ACTIVE_WINDOW", 2, 0, 0)
            self.x.XFlush(self.d)


class RemoteInput(Display):
    """Mouse and keyboard driven from the phone."""
    KEYS = {"enter": 0xFF0D, "backspace": 0xFF08, "esc": 0xFF1B, "tab": 0xFF09, "left": 0xFF51, "up": 0xFF52,
            "right": 0xFF53, "down": 0xFF54, "space": 0x20, "f5": 0xFFC2, "super": 0xFFEB}
    SHIFT = 0xFFE1

    def __init__(self):
        super().__init__()
        t = self.t = _lib("Xtst", "libXtst.so.6")
        t.XTestFakeRelativeMotionEvent.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_ulong]
        t.XTestFakeButtonEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        t.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        x = self.x
        x.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]
        x.XKeysymToKeycode.restype = C.c_ubyte
        x.XkbKeycodeToKeysym.argtypes = [C.c_void_p, C.c_ubyte, C.c_int, C.c_int]
        x.XkbKeycodeToKeysym.restype = C.c_ulong
        x.XChangeKeyboardMapping.argtypes = [C.c_void_p, C.c_int, C.c_int, C.POINTER(C.c_ulong), C.c_int]
        x.XDisplayKeycodes.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
        lo, hi = C.c_int(), C.c_int()
        x.XDisplayKeycodes(self.d, C.byref(lo), C.byref(hi))
        self.spare = [k for k in range(hi.value, lo.value, -1)
                      if not any(x.XkbKeycodeToKeysym(self.d, k, 0, s) for s in (0, 1))]
        self.borrowed = {}  # keysym -> keycode
        self.fx = self.fy = 0.0

    def _tap(self, code, shift=False):
        s = self.x.XKeysymToKeycode(self.d, self.SHIFT)
        if shift:
            self.t.XTestFakeKeyEvent(self.d, s, 1, 0)
        self.t.XTestFakeKeyEvent(self.d, code, 1, 0)
        self.t.XTestFakeKeyEvent(self.d, code, 0, 0)
        if shift:
            self.t.XTestFakeKeyEvent(self.d, s, 0, 0)

    def _sym(self, sym):
        code = self.x.XKeysymToKeycode(self.d, sym)
        for shift in (0, 1):
            if code and self.x.XkbKeycodeToKeysym(self.d, code, 0, shift) == sym:
                return self._tap(code, bool(shift))
        # Not on this layout (emoji, other scripts): borrow an unused key. Apps read the keymap late, so
        # cycle through all spare keys instead of remapping one that may still be in flight.
        if sym not in self.borrowed and self.spare:
            code = self.spare.pop(0)
            self.spare.append(code)
            self.borrowed = {k: c for k, c in self.borrowed.items() if c != code}
            self.borrowed[sym] = code
            self.x.XChangeKeyboardMapping(self.d, code, 2, (C.c_ulong * 2)(sym, sym), 1)
            self.x.XSync(self.d, 0)
        if sym in self.borrowed:
            self._tap(self.borrowed[sym])

    def handle(self, m):
        with self.lock:
            k = m.get("k")
            if k == "move":
                self.fx += max(-2000.0, min(2000.0, float(m["x"])))
                self.fy += max(-2000.0, min(2000.0, float(m["y"])))
                dx, dy = int(self.fx), int(self.fy)
                self.fx -= dx
                self.fy -= dy
                self.t.XTestFakeRelativeMotionEvent(self.d, dx, dy, 0)
            elif k in ("click", "down", "up"):
                b = int(m.get("b", 1))
                if b in (1, 2, 3):
                    for press in {"click": (1, 0), "down": (1,), "up": (0,)}[k]:
                        self.t.XTestFakeButtonEvent(self.d, b, press, 0)
            elif k == "scroll":
                n = max(-20, min(20, int(m["n"])))
                for _ in range(abs(n)):
                    for press in (1, 0):
                        self.t.XTestFakeButtonEvent(self.d, 5 if n > 0 else 4, press, 0)
            elif k == "text":
                for ch in str(m["s"])[:2000]:
                    cp = ord(ch)
                    self._sym(0xFF0D if ch == "\n" else cp if 0x20 <= cp <= 0xFF else 0x01000000 | cp)
            elif k == "key" and m.get("s") in self.KEYS:
                self._sym(self.KEYS[m["s"]])
            self.x.XFlush(self.d)
