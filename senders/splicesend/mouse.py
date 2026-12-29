"""Move this Windows PC's mouse for an already authorized viewer.

Nothing here decides who may use it. phone.py does that, and only creates a Mouse after the person
at the PC has typed 'control'. The only keys it can press are Alt, Tab, Shift and Escape, to switch
between open programs. It cannot type.
"""
import sys
import threading
import time

HOLD = 1.5            # seconds without news before a held button is let go
RETURN = .7           # seconds without news before the pointer leaves a monitor that only the phone can see
KINDS = ("move", "down", "up", "click", "right", "scroll")
SWITCH = ("tabstart", "tabstep", "tabend", "tabcancel")   # Alt+Tab, held open while choosing
_ALT, _TAB, _SHIFT, _ESC = 0x12, 0x09, 0x10, 0x1B
_MOVE, _DOWN, _UP, _RDOWN, _RUP, _WHEEL, _HWHEEL = 0x1, 0x2, 0x4, 0x8, 0x10, 0x800, 0x1000


class WindowsPointer:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._c = ctypes

        class MouseInput(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class KeyInput(ctypes.Structure):
            _fields_ = [("key", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class Either(ctypes.Union):
            _fields_ = [("mi", MouseInput), ("ki", KeyInput)]

        class Input(ctypes.Structure):
            _anonymous_ = ("either",)
            _fields_ = [("type", wintypes.DWORD), ("either", Either)]
        self._mi, self._input = MouseInput, Input
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._user.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
        self._user.SendInput.restype = wintypes.UINT
        self._user.GetForegroundWindow.restype = wintypes.HWND
        self._user.MapVirtualKeyW.argtypes, self._user.MapVirtualKeyW.restype = [wintypes.UINT] * 2, wintypes.UINT
        self._user.GetSystemMetrics.argtypes = [ctypes.c_int]
        self._user.GetSystemMetrics.restype = ctypes.c_int

        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        self._user.WindowFromPoint.argtypes, self._user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
        self._user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.GetCurrentProcess.restype = wintypes.HANDLE
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        self._advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                     wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        self._wintypes = wintypes
        self.admin = bool(self._elevated(self._kernel.GetCurrentProcess()))
        self._known = {}

    def _elevated(self, process):
        """True, False, or None if Windows will not say."""
        c, w = self._c, self._wintypes
        token, value, size = w.HANDLE(), w.DWORD(), w.DWORD()
        if not self._advapi.OpenProcessToken(process, 8, c.byref(token)):
            return True if c.get_last_error() == 5 else None   # refused: it outranks us
        try:
            ok = self._advapi.GetTokenInformation(token, 20, c.byref(value), 4, c.byref(size))
            return bool(value.value) if ok else None
        finally:
            self._kernel.CloseHandle(token)

    def refused(self, x, y):
        """Windows drops our clicks on administrator windows without telling us, so look first."""
        return self._outranks(self._user.WindowFromPoint(self._wintypes.POINT(x, y)))

    def keys_refused(self):
        """The same for keys, which go to the window in front."""
        return self._outranks(self._user.GetForegroundWindow())

    def _outranks(self, window):
        if self.admin:
            return False
        w, c = self._wintypes, self._c
        pid = w.DWORD()
        if not window or not self._user.GetWindowThreadProcessId(window, c.byref(pid)):
            return False
        now = time.monotonic()
        answer, when = self._known.get(pid.value, (None, -1e9))
        if now - when > 5:
            process = self._kernel.OpenProcess(0x1000, False, pid.value)
            answer = self._elevated(process) if process else c.get_last_error() == 5
            if process:
                self._kernel.CloseHandle(process)
            self._known = {k: v for k, v in self._known.items() if now - v[1] < 60}
            self._known[pid.value] = answer, now
        return bool(answer)

    def _send(self, *events):
        made = (self._input * len(events))()
        for one, (flags, x, y, data) in zip(made, events):
            one.type, one.mi = 0, self._mi(x, y, data & 0xffffffff, flags, 0, 0)
        # Fewer accepted than sent means Windows refused, for example on the lock screen.
        return self._user.SendInput(len(events), made, self._c.sizeof(self._input)) == len(events)

    def move(self, x, y):
        left, top, width, height = [self._user.GetSystemMetrics(i) for i in (76, 77, 78, 79)]
        scaled = [int(((v - o) * 65536 + 32768) // max(1, n)) for v, o, n in ((x, left, width), (y, top, height))]
        return self._send((_MOVE | 0x8000 | 0x4000, *scaled, 0))   # absolute, whole desktop

    def keys(self, *presses):
        """presses: (key, down) pairs."""
        made = (self._input * len(presses))()
        for one, (key, down) in zip(made, presses):
            one.type = 1
            one.ki.key, one.ki.scan = key, self._user.MapVirtualKeyW(key, 0)
            one.ki.flags = 0 if down else 2
        return self._user.SendInput(len(presses), made, self._c.sizeof(self._input)) == len(presses)

    def where(self):
        spot = self._wintypes.POINT()
        return (spot.x, spot.y) if self._user.GetCursorPos(self._c.byref(spot)) else None

    def button(self, down, right=False):
        right ^= bool(self._user.GetSystemMetrics(23))   # buttons swapped for a left-handed mouse
        return self._send(((_RDOWN if down else _RUP) if right else (_DOWN if down else _UP), 0, 0, 0))

    def nudge(self):
        """An empty mouse event. Windows lets the program behind the latest input bring a window forward."""
        return self._send((0, 0, 0, 0))

    def wheel(self, dx, dy):
        events = [(f, 0, 0, v) for f, v in ((_WHEEL, dy), (_HWHEEL, dx)) if v]
        return self._send(*events) if events else True


class Mouse:
    """Points are fractions of one shared monitor, so nothing outside it can be reached."""

    def __init__(self, screens, monitors, pointer=None, windows=None):
        """screens: {slot: monitor id}. monitors: function returning the current Monitors.
        windows: {slot: ProgramWindow}."""
        if pointer is None:
            if not sys.platform.startswith("win"):
                raise OSError("Mouse control works on Windows only.")
            pointer = WindowsPointer()
        self._screens, self._monitors, self._pointer = dict(screens), monitors, pointer
        self._lock, self._windows = threading.Lock(), dict(windows or {})
        self.admin = getattr(pointer, "admin", False)
        self._sent, self._alt, self._home = None, False, None
        self._held, self._news, self._found, self._at = False, 0, {}, -1e9
        threading.Thread(target=self._watch, daemon=True).start()

    def attach(self, slot, window):
        with self._lock:
            self._windows[slot] = window

    def detach(self, slot):
        with self._lock:
            self._let_go()
            self._come_home()
            self._windows.pop(slot, None)

    def nudge(self):
        with self._lock:
            return self._pointer.nudge()

    def _place(self, slot, x, y):
        if slot in self._windows:
            m = self._windows[slot].monitor()
            return m and (m.left + min(m.width - 1, int(x * m.width)), m.top + min(m.height - 1, int(y * m.height)))
        now = time.monotonic()
        if now - self._at > 1:   # monitors can move or be unplugged
            self._found, self._at = {m.id: m for m in self._monitors()}, now
        m = self._found.get(self._screens.get(slot))
        if m is None:
            return None
        return m.left + min(m.width - 1, int(x * m.width)), m.top + min(m.height - 1, int(y * m.height))

    def act(self, slot, kind, x, y, dx=0, dy=0):
        """True if Windows took it, False if not, or "admin" if that window outranks us."""
        if kind not in KINDS or not all(type(v) in (int, float) and 0 <= v <= 1 for v in (x, y)):
            raise ValueError
        if not all(type(v) is int and abs(v) <= 2400 for v in (dx, dy)):
            raise ValueError
        with self._lock:
            spot = self._place(slot, x, y)
            if spot is None:
                self._let_go()
                return False
            self._news, self._sent = time.monotonic(), spot
            if slot in self._windows and not self._held and not self._windows[slot].reach(*spot, kind != "move"):
                return kind == "move"   # never point at or click something else that covers the window
            if not self._held and self._pointer.refused(*spot):
                return "admin"
            self._come_home(False)
            ok = self._pointer.move(*spot)
            if not ok:
                self._let_go()
                return False
            if kind == "down" and not self._held:
                self._held = ok = self._pointer.button(True)
            elif kind == "up":
                ok = self._let_go()
            elif kind in ("click", "right"):
                self._let_go()
                right = kind == "right"
                ok = self._pointer.button(True, right)
                ok = self._pointer.button(False, right) and ok
            elif kind == "scroll":
                ok = self._pointer.wheel(dx, dy)
            return ok

    def switch(self, kind, steps=0):
        """Alt+Tab. Alt stays down between tabstart and tabend, and is let go if the phone disappears."""
        if kind not in SWITCH or type(steps) is not int or abs(steps) > 20:
            raise ValueError
        tab = [(_TAB, True), (_TAB, False)]
        with self._lock:
            self._news, self._sent = time.monotonic(), None
            if kind == "tabstart":
                self._let_go()
                if self._pointer.keys_refused():
                    return "admin"
                if self._alt:
                    return True
                self._alt = True
                ok = self._pointer.keys((_ALT, True), *tab)
                if not ok:
                    self._release_alt()
                return ok
            if not self._alt:
                return False
            if kind == "tabstep":
                if not steps:
                    return True
                back = steps < 0
                return self._pointer.keys(*([(_SHIFT, True)] if back else []), *(tab * abs(steps)),
                                          *([(_SHIFT, False)] if back else []))
            return self._release_alt(kind == "tabcancel")

    def _release_alt(self, cancel=False):
        if not self._alt:
            return True
        self._alt = False
        return self._pointer.keys(*([(_ESC, True), (_ESC, False)] if cancel else []), (_ALT, False))

    def _let_go(self):
        if not self._held:
            return True
        self._held = False
        return self._pointer.button(False)

    def _come_home(self, move=True):
        """Remember where the PC's pointer is, or bring it back from an app's own monitor (appmonitor.py),
        where the person at the PC could not find it. Programs may ask for it after a click, so not at once."""
        away = [w for w in self._windows.values() if hasattr(w, "holds")]
        here = away and getattr(self._pointer, "where", lambda: None)()
        if not here:
            return
        lost = next((w for w in away if w.holds(*here)), None)
        if not lost:
            self._home = here
        elif move:
            spot = self._home or lost.way_out()
            if spot:
                self._pointer.move(*spot)

    def where(self):
        """For the click log: where the PC's pointer really is, beside where it was sent."""
        ask = getattr(self._pointer, "where", None)
        return f", sent to {self._sent}, pointer now at {ask()}" if ask else ""

    def release(self):
        with self._lock:
            self._let_go()
            self._release_alt(True)

    def _watch(self):   # a phone that drops off mid-drag must not leave the button down
        while True:
            time.sleep(.2)
            with self._lock:
                quiet = time.monotonic() - self._news
                if quiet > HOLD:
                    self._let_go()
                    self._release_alt(True)
                if quiet > RETURN and not self._held:
                    try:
                        self._come_home()
                    except Exception:   # this loop also lets go of held buttons, so it has to go on
                        pass
