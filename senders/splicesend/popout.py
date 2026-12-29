"""Chosen program windows, each on a screen of its own in the phone's room.

Only windows the app list offers can be chosen, so they must be on a shared monitor, and one that moves
to a monitor that is not shared stops sending. Nothing about the window itself is changed, unless the owner
has switched on app monitors (appmonitor.py).
"""
import ctypes
import threading
import time
from ctypes import wintypes

from .monitors import CaptureError
from .stream import Stream
from .windows import ProgramWindow

EXSTYLE, LAYERED, ALPHA, NEARLY = -20, 0x80000, 2, 254     # for OneWindow.thin()
SLOTS = (6, 7, 8, 9, 10)   # after the relay's five and Discord's
LOOKING = 5         # seconds without a request before a window is no longer captured


def short(title, known=None):
    """'notes.txt - Notepad' becomes 'Notepad'."""
    name = known or title.replace(" \u2014 ", " - ").replace(" \u2013 ", " - ").rsplit(" - ", 1)[-1].strip() or title.strip()
    return name if len(name) <= 20 else name[:19].rstrip() + "\u2026"


class Feed:
    """The newest picture of one window, and when somebody last asked for it."""

    def __init__(self):
        self._lock, self._now, self._count = threading.Condition(), None, 0
        self.asked = time.monotonic()
        self._closed = False

    def publish(self, slot, jpeg):
        with self._lock:
            if self._closed:
                return
            if not self._now or self._now[2] != jpeg:   # the same one again only shows that it is still there
                self._count = max(self._count + 1, int(time.time() * 1000))   # goes up, even over a restart
                self._lock.notify_all()
            self._now = time.monotonic() + 1.5, self._count, jpeg

    def wait_for_frame(self, number, timeout):
        with self._lock:
            self._lock.wait_for(lambda: self._closed or self._count != number, timeout)

    def close(self):
        with self._lock:
            self._closed = True
            self._now = None
            self._lock.notify_all()

    def latest(self):
        with self._lock:
            self.asked = time.monotonic()
            return self._now[1:] if self._now and self._now[0] > self.asked else None

    def watched(self):
        return time.monotonic() - self.asked < LOOKING


class OneWindow(ProgramWindow):
    """One particular window, never another one of the same program."""

    def __init__(self, key, label, slot, welcome):
        super().__init__("", label)
        self.key, self.id, self._welcome = key, f"window-{slot}", welcome
        self.program, self._ok = self._program(key[0]), (-1e9, False)

    def gone(self):
        pid = wintypes.DWORD()
        return not self._u.GetWindowThreadProcessId(self.key[0], ctypes.byref(pid)) or pid.value != self.key[1]

    def find(self):
        if self.gone():
            return None
        if time.monotonic() - self._ok[0] > 1:   # still a normal window on a shared monitor?
            self._ok = time.monotonic(), self._welcome(self.key)
        seen = self._usable(self.key[0]) if self._ok[1] else None
        return seen and (self.key[0], seen[0], seen[1])

    def thin(self, on):
        """Keep this window from putting others to sleep. Browsers stop drawing a window that a solid one
        covers completely. So while this one is out it is 254 parts of 255 solid, which nobody can see.
        off: as it was. A window with a transparency of its own is left alone."""
        if self.gone():
            return False
        u, hwnd, alpha, flags = self._u, self.key[0], ctypes.c_ubyte(), wintypes.DWORD()
        style = u.GetWindowLongPtrW(hwnd, EXSTYLE)
        ours = bool(style & LAYERED and u.GetLayeredWindowAttributes(hwnd, None, ctypes.byref(alpha), ctypes.byref(flags))
                    and (alpha.value, flags.value) == (NEARLY, ALPHA))   # also after a Splice XR that was ended by force
        if on and not style & LAYERED:
            u.SetWindowLongPtrW(hwnd, EXSTYLE, style | LAYERED)
            if not u.SetLayeredWindowAttributes(hwnd, 0, NEARLY, ALPHA):
                u.SetWindowLongPtrW(hwnd, EXSTYLE, style)       # Windows does not draw a half-made one
                return False
        elif not on and ours:
            u.SetWindowLongPtrW(hwnd, EXSTYLE, style & ~LAYERED)
        else:
            return ours
        r = wintypes.RECT()
        if u.GetWindowRect(hwnd, ctypes.byref(r)) and not u.IsIconic(hwnd):
            for y in (r.top + 1, r.top):       # browsers look again only when a window has moved
                u.SetWindowPos(hwnd, None, r.left, y, 0, 0, 0x1 | 0x4 | 0x10)
        return True


class Backend:
    """The same interface as ScreenBackend, for one chosen window."""

    def __init__(self, window, feed):
        self._window, self._feed = window, feed

    def monitors(self):
        if not self._feed.watched():
            raise CaptureError("nobody is looking")
        at = self._window.monitor()
        if at is None:
            raise CaptureError("the window is minimized or not on a shared screen")
        return [at]

    def grab(self, monitor):
        return self._window.grab()

    @property
    def taken(self):
        """When Windows showed the last picture, by time.monotonic(), or None if it does not say."""
        return getattr(self._window, "taken", None)

    def close(self):
        pass


class Popouts:
    def __init__(self, apps, mouse, priority=None, window=OneWindow, fps=45, monitors=None):
        self._apps, self._mouse, self._priority, self._window, self._fps = apps, mouse, priority, window, fps
        self._lock, self._out = threading.RLock(), {}
        self.monitors = monitors   # appmonitor.AppMonitors, or None
        if monitors:
            apps.away, monitors.leave = monitors.away, self.stop

    def _welcome(self, key):
        try:
            item = self._apps.desktop.describe(key[0], self._apps.screens())
        except CaptureError:
            return False
        return bool(item) and item[0] == key

    def open(self, token):
        """Give the window a screen. Returns its slot and short name."""
        hwnd, card = self._apps.resolve(token)
        key = self._apps.key(token)
        with self._lock:
            self._sweep()
            for slot, out in self._out.items():
                if out["key"] == key:
                    return dict(slot=slot, label=out["label"], near=out["near"])
            slot = next((s for s in SLOTS if s not in self._out), None)
            if slot is None:
                raise CaptureError("full")
            label = short(card["title"], {"youtube": "YouTube", "discord": "Discord", "ableton": "Ableton"}.get(card.get("group")))
            if card["minimized"]:
                self._apps.desktop.activate(hwnd, self._apps.nudge)
            feed, window = Feed(), self._window(key, label, slot, self._welcome)
            if self.monitors:
                window = self.monitors.screen(window, card["slot"])
            stream = Stream(slot, window.id, lambda: Backend(window, feed), feed, fps=self._fps, background_fps=10, priority=self._priority)
            self._out[slot] = dict(key=key, label=label, near=card["slot"], feed=feed, window=window, stream=stream)
            self._mouse.attach(slot, window)
            window.thin(True)
            stream.start()
            got = dict(slot=slot, label=label, near=card["slot"])   # near: the monitor it came from
        why = self.monitors.pull(window) if self.monitors else ""   # not under the lock: the other windows go on
        return dict(got, why=why) if why else got

    def close(self, slot):
        with self._lock:
            out = self._out.pop(slot, None)
        if out:
            out["feed"].close()
            self._mouse.detach(slot)
            out["window"].thin(False)
            out["stream"].stop(0)
            if hasattr(out["window"], "end"):
                out["window"].end()   # back to its place on the PC
        return bool(out)

    def stop(self):
        if self.monitors:
            self.monitors.close()
        for slot in list(self._out):
            self.close(slot)

    def _sweep(self):
        for slot in [s for s, out in self._out.items() if out["window"].gone()]:
            self.close(slot)

    def feed(self, slot):
        """The feed, or None once the window has been closed or sent back."""
        with self._lock:
            self._sweep()
            return self._out[slot]["feed"] if slot in self._out else None

    def streams(self):
        with self._lock:
            return [out["stream"] for out in self._out.values()]

    def listing(self):
        with self._lock:
            self._sweep()
            return [dict(slot=s, label=out["label"], near=out["near"]) for s, out in sorted(self._out.items())]

    def mark(self, cards):
        """Note on each card which screen it is on, if any."""
        with self._lock:
            at = {out["key"]: s for s, out in self._out.items()}
        return [dict(c, out=at.get(self._apps.key(c["id"]))) for c in cards]
