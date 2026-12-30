"""Chosen program windows, each on a screen of its own in the phone's room.

Only windows the app list offers can be chosen, so they must be on a shared monitor, and one that moves
to a monitor that is not shared stops sending. Nothing about the window itself is changed.
"""
import ctypes
import re
import threading
import time
from ctypes import wintypes

from .monitors import CaptureError
from .stream import Stream
from .windows import ProgramWindow
from .wgc import WindowCapture

EXSTYLE, LAYERED, ALPHA, NEARLY = -20, 0x80000, 2, 254     # for OneWindow.thin()
SLOTS = (6, 7, 8, 9, 10)   # after the relay's five and Discord's
LOOKING = 5         # seconds without a request before a window is no longer captured


def short(title, known=None, browser=False):
    """'notes.txt - Notepad' becomes 'Notepad', and a browser's window is called after its page."""
    if browser and not known:
        parts = [p.strip() for p in re.split(r" [-\u2014\u2013|\u00b7\u2022] ", re.sub(r"^\(\d+\+?\) ", "", title)) if p.strip()]
        if len(parts) > 1:
            known = parts[-2]
    name = known or title.replace(" \u2014 ", " - ").replace(" \u2013 ", " - ").rsplit(" - ", 1)[-1].strip() or title.strip()
    return name if len(name) <= 20 else name[:19].rstrip() + "\u2026"


class Feed:
    """The newest picture of one window, and when somebody last asked for it."""

    HIDDEN = 1.1        # seconds between pictures while it is out of sight. A page asks once a second then

    def __init__(self):
        self._lock, self._now, self._count = threading.Condition(), None, 0
        self.asked = time.monotonic()
        self._closed, self._taken = False, 0
        self.life = 1.5             # seconds that a picture counts as live
        self.behind = False         # a newer picture is there, but nobody has wanted it as a JPEG yet
        self._want = threading.Condition(self._lock)
        self._waiting, self._waited, self._polled, self._made = 0, -1e9, True, -1e9
        self._handed, self._every = -1e9, 0.        # when one was fetched, and usual seconds between that

    def publish(self, slot, jpeg):
        with self._lock:
            if self._closed:
                return
            if not self._now or self._now[2] != jpeg:   # the same one again only shows that it is still there
                self._count = max(self._count + 1, int(time.time() * 1000))   # goes up, even over a restart
                self._taken = getattr(jpeg, "taken", time.monotonic())
                self._lock.notify_all()
            self.behind = False
            self._made = time.monotonic()
            self._now = self._made + self.life, self._count, jpeg, self._taken

    def wait_for_frame(self, number, timeout):
        with self._lock:
            self._waiting += 1
            self._want.notify_all()
            try:
                self._lock.wait_for(lambda: self._closed or self._count != number, timeout)
            finally:
                self._waiting -= 1
                self._waited = time.monotonic()

    def wanted(self, timeout):
        """Wait until somebody could use a new JPEG. False if nobody could.

        That is when a request waits for one, or the last one has been fetched by a page that comes back for
        more. Pictures that change now and then are made at once, so that the first one after a rest is ready."""
        with self._lock:
            until = time.monotonic() + timeout
            while not (self._closed or self._waiting):
                now = time.monotonic()
                due = self._made + (.1 if now - self._waited < .5 else .6*self.life)     # .6: so that it stays live
                if self._polled:        # not at once, or it would be old when somebody comes for it
                    due = min(due, self._handed + .6*self._every)
                if now >= due:
                    break
                self.behind = True
                if now >= until:
                    return False
                self._want.wait(min(due, until) - now)
            self._polled = False
            return True

    def stale(self):
        """Whether waiting a few ms for a newer JPEG is better than taking this one."""
        with self._lock:
            return self.behind and time.monotonic() - self._taken > .1

    def look(self):
        """Somebody is here again, and has nothing yet."""
        with self._lock:
            self.asked, self._polled = time.monotonic(), True
            self._want.notify_all()

    def close(self):
        with self._lock:
            self._closed = True
            self._now = None
            self._lock.notify_all()
            self._want.notify_all()

    def latest(self, polled=True):
        """(number, JPEG, when it was taken), or None. polled: the caller comes back later instead of waiting."""
        with self._lock:
            self.asked = time.monotonic()
            if polled:
                if not self._polled:
                    self._every += .3*(min(.1, self.asked - self._handed) - self._every)
                    self._polled, self._handed = True, self.asked
                self._want.notify_all()
            return self._now[1:] if self._now and self._now[0] > self.asked else None

    def fresh(self):
        """Whether there is a picture now. Unlike latest() this does not count as somebody watching."""
        with self._lock:
            return bool(self._now and self._now[0] > time.monotonic())

    def watched(self):
        return not self._closed and time.monotonic() - self.asked < LOOKING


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

    def __init__(self, window, feed, selected=lambda: False, factory=WindowCapture):
        self._window, self._feed = window, feed
        self._selected, self._factory = selected, factory
        self._capture = None
        self.method = "PrintWindow"

    @property
    def event_driven(self):
        return self._capture is not None and self._capture.method == "WGC"

    def monitors(self):
        if not self._feed.watched():
            self.close()
            raise CaptureError("nobody is looking")
        at = self._window.monitor()
        if at is None:
            self.close()
            raise CaptureError("the window is minimized or not on a shared screen")
        return [at]

    def grab(self, monitor):
        if not self._selected():
            self.close()
            self.method = "PrintWindow"
            return self._window.grab()
        if self._capture is None:
            self._capture = self._factory(self._window)
        try:
            shot = self._capture.read(timeout=.3, expected_size=(monitor.width, monitor.height))
            self.method = self._capture.last_method
            return shot
        except Exception:
            self.close()
            raise

    def close(self):
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.close()


class Popouts:
    def __init__(self, apps, mouse, priority=None, window=OneWindow, fps=45):
        self._apps, self._mouse, self._priority, self._window, self._fps = apps, mouse, priority, window, fps
        self._lock, self._out = threading.RLock(), {}
        self.closed = lambda slot: None      # told before the slot can be given to another window
        self._opening = threading.RLock()       # Windows can take long over one window. The others go on meanwhile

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
        with self._opening:
            self._sweep()
            with self._lock:
                for slot, out in self._out.items():
                    if out["key"] == key:
                        return dict(slot=slot, label=out["label"], near=out["near"])
                slot = next((s for s in SLOTS if s not in self._out), None)
            if slot is None:
                raise CaptureError("full")
            label = short(card["title"], {"youtube": "YouTube", "discord": "Discord", "ableton": "Ableton",
                                               "stremio": "Stremio"}.get(card.get("group")),
                          card.get("browser"))
            if card["minimized"]:
                self._apps.desktop.activate(hwnd, self._apps.nudge)
            feed, window = Feed(), self._window(key, label, slot, self._welcome)
            def selected():
                asked = getattr(self._priority, "asked", None)
                return asked.selected(slot) if hasattr(asked, "selected") else getattr(self._priority, "slot", None) == slot

            stream = Stream(slot, window.id, lambda: Backend(window, feed, selected), feed,
                            fps=self._fps, background_fps=10, priority=self._priority)
            out = dict(key=key, label=label, near=card["slot"], feed=feed, window=window, stream=stream)
            with self._lock:
                self._out[slot] = out
            self._mouse.attach(slot, window)
            window.thin(True)
            stream.start()
            with self._lock:
                kept = self._out.get(slot) is out
                if not kept:        # sent back before it was ready
                    self._mouse.detach(slot)
            if not kept:
                self._end(out)
            return dict(slot=slot, label=label, near=card["slot"])   # near: the monitor it came from

    def _end(self, out):
        out["feed"].close()
        out["window"].thin(False)
        out["stream"].stop(0)

    def close(self, slot, only=None):
        """only: this window, not one that has taken its place meanwhile."""
        with self._lock:
            out = self._out.get(slot)
            if out is None or only is not None and out is not only:
                return False
            del self._out[slot]
            self._mouse.detach(slot)
            self.closed(slot)
        self._end(out)
        return True

    def stop(self):
        ready = self._opening.acquire(timeout=3)
        try:
            for slot in list(self._out):
                self.close(slot)
        finally:
            if ready:
                self._opening.release()

    def _sweep(self):
        with self._lock:
            now = list(self._out.items())
        for slot, out in now:
            if out["window"].gone():
                self.close(slot, out)

    def feed(self, slot):
        """The feed, or None once the window has been closed or sent back."""
        with self._lock:
            out = self._out.get(slot)
        if out and out["window"].gone():
            self.close(slot, out)
            return None
        return out and out["feed"]

    def streams(self):
        with self._lock:
            return [out["stream"] for out in self._out.values()]

    def listing(self):
        self._sweep()
        with self._lock:
            return [dict(slot=s, label=out["label"], near=out["near"]) for s, out in sorted(self._out.items())]

    def mark(self, cards):
        """Note on each card which screen it is on, if any."""
        with self._lock:
            at = {out["key"]: s for s, out in self._out.items()}
        return [dict(c, out=at.get(self._apps.key(c["id"]))) for c in cards]
