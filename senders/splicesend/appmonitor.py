"""A monitor of its own for each pulled-out app, streamed instead of the window.

The chosen window is moved to a virtual monitor (vdisplay.py) and fills it. Only that monitor is read, and
only while the chosen window is on it and no other program's window can be seen there. Whatever goes wrong,
the window goes back to where it was, the monitor is removed, and the window itself is captured as before.

Before a window is moved, its old place is written to a small file, so that the next start can put it
back after a crash. The file holds window and process numbers and places, never titles.
"""
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from .monitorgrab import MonitorGrab
from .monitors import CaptureError, Monitor
from .vdisplay import DisplayError
from .windows import _load

MOST = 3             # app monitors at once
PATIENCE = 2.5       # seconds to get a window onto its monitor before giving up. Going back needs time too
BACK = 1.0           # seconds a window gets to arrive at its old place
SLACK = 20           # pixels of the monitor a window may leave free. Consoles only grow in whole letters
SETTLE = .15         # seconds without another program's window before the picture goes on
OVERSTAY = 6.0       # seconds without a usable picture before the window is captured the old way
SLEPT = 6.0          # a gap this long between two looks means that the PC was asleep
EVERY = .15
RETRY = 2.0          # seconds between attempts to put back a window that would not go
MISSING = 60.0       # seconds to wait for a window's old monitor, which may need a while after sleep
WIDE, TALL = ((1280, 720), (1600, 900), (1920, 1080)), ((720, 1280), (900, 1600), (1080, 1920))
TRAYS = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")
DESKS = ("Progman", "WorkerW")
STORE = "ApplicationFrameWindow"   # every Store app's window belongs to the same process


@dataclass(frozen=True)
class Screen:
    device: str
    rect: tuple          # left, top, right, bottom, like every rectangle in this file
    work: tuple          # without the taskbar
    primary: bool = False


@dataclass(frozen=True)
class Seen:
    hwnd: int
    pid: int
    kind: str            # window class
    owner: int           # the window at the root of its owners, itself if it has none
    rect: tuple          # its visible edge


def meet(a, b):
    """The part two rectangles share, or None."""
    r = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return r if r[2] > r[0] and r[3] > r[1] else None


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1]) if r else 0


def covers(outer, inner, slack=0):
    return (outer[0] <= inner[0] + slack and outer[1] <= inner[1] + slack
            and outer[2] >= inner[2] - slack and outer[3] >= inner[3] - slack)


def alike(a, b, slack=2):
    return all(abs(x - y) <= slack for x, y in zip(a, b))


def size_for(rect):
    """The smallest usual size that the window fits in, lying or standing like the window."""
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    sizes = TALL if w < .8 * h else WIDE
    return next((s for s in sizes if s[0] >= w and s[1] >= h), sizes[-1])


def fit(rect, screens, home=None):
    """rect, or the nearest place on a real monitor if too little of it would be seen."""
    if not screens or sum(area(meet(rect, s.rect)) for s in screens) >= .6 * max(1, area(rect)) and \
            any(area(meet((rect[0], rect[1], rect[2], rect[1] + 30), s.rect)) for s in screens):
        return tuple(rect)
    on = next((s for s in screens if s.device == home), None) or next((s for s in screens if s.primary), screens[0])
    return into(rect, on)


def into(rect, screen):
    """Wholly on that monitor, smaller if it has to be."""
    left, top, right, bottom = screen.work
    w, h = min(rect[2] - rect[0], right - left), min(rect[3] - rect[1], bottom - top)
    x, y = max(left, min(rect[0], right - w)), max(top, min(rect[1], bottom - h))
    return x, y, x + w, y + h


class _Placement(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT), ("min", wintypes.POINT),
                ("max", wintypes.POINT), ("normal", wintypes.RECT)]


class _Named(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 32)]


def _four(r):
    return r.left, r.top, r.right, r.bottom


class Shell:
    """Windows' own windows and monitors. Everything that moves a window is only asked for, so that a
    program that hangs cannot hold us up. The caller looks whether it happened."""

    def __init__(self):
        self._u, _, self._k, self._d = _load()
        u, k, H, P = self._u, self._k, wintypes.HANDLE, ctypes.POINTER
        self._each = ctypes.WINFUNCTYPE(wintypes.BOOL, H, H, P(wintypes.RECT), wintypes.LPARAM)
        for f, args, res in (
                (u.EnumDisplayMonitors, [H, H, self._each, wintypes.LPARAM], wintypes.BOOL),
                (u.FindWindowExW, [H, H, wintypes.LPCWSTR, wintypes.LPCWSTR], H),
                (u.GetClassNameW, [H, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
                (u.GetWindowLongW, [H, ctypes.c_int], wintypes.LONG), (u.IsHungAppWindow, [H], wintypes.BOOL),
                (u.GetLayeredWindowAttributes, [H, P(wintypes.DWORD), P(ctypes.c_ubyte), P(wintypes.DWORD)], wintypes.BOOL),
                (u.GetWindowPlacement, [H, P(_Placement)], wintypes.BOOL), (u.SetWindowPlacement, [H, P(_Placement)], wintypes.BOOL),
                (u.ShowWindowAsync, [H, ctypes.c_int], wintypes.BOOL),
                (u.OpenInputDesktop, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], H), (u.CloseDesktop, [H], wintypes.BOOL),
                (u.GetUserObjectInformationW, [H, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, P(wintypes.DWORD)], wintypes.BOOL),
                (k.GetProcessTimes, [H] + [P(wintypes.FILETIME)] * 4, wintypes.BOOL)):
            f.argtypes, f.restype = args, res
        self._w = ctypes.WinDLL("wtsapi32")
        self._w.WTSQuerySessionInformationW.argtypes = [H, wintypes.DWORD, ctypes.c_int, P(ctypes.c_void_p), P(wintypes.DWORD)]
        self._w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            pass

    def screens(self):
        found = []

        def each(handle, *_):
            info = _Named(ctypes.sizeof(_Named))
            if self._u.GetMonitorInfoW(handle, ctypes.cast(ctypes.byref(info), self._u.GetMonitorInfoW.argtypes[1])):
                if info.name.startswith("\\\\.\\"):   # with every monitor off, Windows makes one up, by another name
                    found.append(Screen(info.name, _four(info.monitor), _four(info.work), bool(info.flags & 1)))
            return True
        self._u.EnumDisplayMonitors(None, None, self._each(each), 0)
        return found

    def identity(self, hwnd):
        """(process, when it started), or None. Window and process numbers are used again, start times are not."""
        pid, times = wintypes.DWORD(), [wintypes.FILETIME() for _ in range(4)]
        if not self._u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
            return None
        started, process = 0, self._k.OpenProcess(0x1000, False, pid.value)
        if process:
            if self._k.GetProcessTimes(process, *map(ctypes.byref, times)):
                started = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
            self._k.CloseHandle(process)
        return pid.value, started

    def hung(self, hwnd):
        return bool(self._u.IsHungAppWindow(hwnd))

    def hidden(self, hwnd):
        """Closed to the notification area, for example. Such a window must not be made to appear."""
        return not self._u.IsWindowVisible(hwnd)

    def minimized(self, hwnd):
        return bool(self._u.IsIconic(hwnd))

    def _outer(self, hwnd):
        r = wintypes.RECT()
        return _four(r) if self._u.GetWindowRect(hwnd, ctypes.byref(r)) else None

    def frame(self, hwnd):
        """The visible edge, without the invisible border for resizing. None once the window is gone."""
        r = wintypes.RECT()
        if not self._d.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) and r.right > r.left:
            return _four(r)
        return self._outer(hwnd)

    def windows(self, inside, always=0):
        """Every window that can be seen inside that rectangle, front to back, and `always` wherever it is."""
        for _ in range(4):
            found = self._walk(inside, always)
            if found is not None:
                return found
        raise CaptureError("the windows keep changing")   # so nobody can say what is on the monitor

    def _walk(self, inside, always):
        u, found, hwnd, hidden, known = self._u, [], None, wintypes.DWORD(), set()
        while True:
            ctypes.set_last_error(0)
            hwnd = u.FindWindowExW(None, hwnd, None, None)   # EnumWindows leaves out pop-ups of the system
            if not hwnd:
                return None if ctypes.get_last_error() == 1400 else found   # 1400: the one before it has just closed
            if hwnd in known:
                return None
            known.add(hwnd)
            if not u.IsWindowVisible(hwnd):
                continue
            outer = self._outer(hwnd)
            if hwnd != always and not (outer and meet(outer, inside)) or u.IsIconic(hwnd):
                continue
            if not self._d.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(hidden), 4) and hidden.value:
                continue
            if u.GetWindowLongW(hwnd, -20) & 0x80000:
                alpha, flags = ctypes.c_ubyte(255), wintypes.DWORD()
                if u.GetLayeredWindowAttributes(hwnd, None, ctypes.byref(alpha), ctypes.byref(flags)) and flags.value & 2 and not alpha.value:
                    continue   # fully see-through
            rect = self.frame(hwnd)
            if rect and u.IsZoomed(hwnd):   # its edges hang over, but are not drawn on the next monitor
                info = _Named(ctypes.sizeof(_Named))
                if u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.cast(ctypes.byref(info), u.GetMonitorInfoW.argtypes[1])):
                    rect = meet(rect, _four(info.monitor))
            if not rect or hwnd != always and not meet(rect, inside):
                continue
            found.append(self._seen(hwnd, rect))

    def _seen(self, hwnd, rect):
        pid, kind = wintypes.DWORD(), ctypes.create_unicode_buffer(256)
        self._u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        self._u.GetClassNameW(hwnd, kind, 256)
        return Seen(hwnd, pid.value, kind.value, self._u.GetAncestor(hwnd, 3) or hwnd, rect)

    def under(self, x, y):
        """The whole window at that point, or None."""
        hit = self._u.WindowFromPoint(wintypes.POINT(x, y))
        root = hit and self._u.GetAncestor(hit, 2)
        return self._seen(root, self.frame(root)) if root else None

    def lift(self, hwnd):
        """In front of everything, then back to a normal window that is on top."""
        top = self._u.GetWindowLongW(hwnd, -20) & 8
        for place in (-1,) if top else (-1, -2):
            self._u.SetWindowPos(hwnd, wintypes.HANDLE(place), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x4000)

    def placement(self, hwnd):
        """Everything needed to put the window back, as plain values, or None."""
        p, outer = _Placement(ctypes.sizeof(_Placement)), self._outer(hwnd)
        if not outer or not self._u.GetWindowPlacement(hwnd, ctypes.byref(p)):
            return None
        info = _Named(ctypes.sizeof(_Named))
        self._u.GetMonitorInfoW(self._u.MonitorFromWindow(hwnd, 2), ctypes.cast(ctypes.byref(info), self._u.GetMonitorInfoW.argtypes[1]))
        return dict(rect=list(outer), normal=list(_four(p.normal)), full=bool(self._u.IsZoomed(hwnd)),
                    top=bool(self._u.GetWindowLongW(hwnd, -20) & 8), home=info.name, at=[info.monitor.left, info.monitor.top])

    def move(self, hwnd, rect, edge=False):
        """edge: rect is where the visible edge should be, not the whole window."""
        if self._u.IsZoomed(hwnd) or self._u.IsIconic(hwnd):
            self._u.ShowWindowAsync(hwnd, 4)   # its normal size, without taking the keyboard
        left, top, right, bottom = rect
        if edge:
            o, f = self._outer(hwnd), self.frame(hwnd)
            if o and f:
                left, top, right, bottom = left + o[0] - f[0], top + o[1] - f[1], right + o[2] - f[2], bottom + o[3] - f[3]
        return bool(self._u.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, 0x4 | 0x10 | 0x4000))

    def restore(self, hwnd, place, rect):
        """Ask for the old place. rect: where the window goes at its normal size, already on a real monitor."""
        hidden = self.hidden(hwnd)
        p = _Placement(ctypes.sizeof(_Placement), 4, 0 if hidden else 4)
        p.min.x = p.min.y = p.max.x = p.max.y = -1
        p.normal = wintypes.RECT(*place["normal"])
        self._u.SetWindowPlacement(hwnd, ctypes.byref(p))
        self._u.SetWindowPos(hwnd, None, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1], 0x4 | 0x10 | 0x4000)
        if place["full"] and not hidden:
            self._u.ShowWindowAsync(hwnd, 3)
        if place["top"] != bool(self._u.GetWindowLongW(hwnd, -20) & 8):
            self._u.SetWindowPos(hwnd, wintypes.HANDLE(-1 if place["top"] else -2), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x4000)

    def full(self, hwnd):
        return bool(self._u.IsZoomed(hwnd))

    def locked(self):
        data, size = ctypes.c_void_p(), wintypes.DWORD()
        if not self._w.WTSQuerySessionInformationW(None, 0xffffffff, 25, ctypes.byref(data), ctypes.byref(size)) or not data:
            return False
        try:
            return size.value >= 20 and ctypes.c_long.from_address(data.value + 16).value == 0
        finally:
            self._w.WTSFreeMemory(data)

    def aside(self):
        """True while Windows shows its own desktop instead of the owner's, as when it asks for permission."""
        desk = self._u.OpenInputDesktop(0, False, 1)
        if not desk:
            return True
        name = ctypes.create_unicode_buffer(64)
        self._u.GetUserObjectInformationW(desk, 2, name, ctypes.sizeof(name), None)
        self._u.CloseDesktop(desk)
        return name.value.lower() != "default"


class Journal:
    """Which windows are away from their place, and which monitors are ours. Written before anything moves."""

    def __init__(self, path):
        self._path, self._lock = Path(path), threading.RLock()
        self.windows, self.monitors = {}, {}
        try:
            kept = json.loads(self._path.read_text(encoding="utf-8"))
            for w in kept["windows"]:
                p = w["place"]
                if not all(type(n) is int for n in (w["hwnd"], w["pid"], w["started"], *p["rect"], *p["normal"], *p["at"])) or \
                        [len(p[k]) for k in ("rect", "normal", "at")] != [4, 4, 2] or not {"full", "top", "home"} <= set(p):
                    raise ValueError
                self.windows[w["hwnd"]] = w
            self.monitors = {str(d): tuple(r) for d, r in kept["monitors"].items() if len(r) == 4}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.windows, self.monitors = {}, {}   # half a file is worth nothing

    def _save(self):
        if not self.windows and not self.monitors:
            self._path.unlink(missing_ok=True)
            return
        new = self._path.with_suffix(".new")
        with open(new, "w", encoding="utf-8") as f:
            json.dump(dict(windows=list(self.windows.values()), monitors=self.monitors), f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, self._path)

    def add(self, hwnd, who, place):
        with self._lock:
            self.windows[hwnd] = dict(hwnd=hwnd, pid=who[0], started=who[1], place=place)
            self._save()

    def made(self, device, rect):
        with self._lock:
            self.monitors[device] = rect
            self._save()

    def drop(self, hwnd=None, device=None):
        with self._lock:
            if self.windows.pop(hwnd, None) or self.monitors.pop(device, None):
                try:
                    self._save()
                except OSError:
                    pass   # at worst the next start puts a window where it already is


def real(screens, ours):
    """The monitors somebody can see. While every real one is off, one of ours may even be the primary one."""
    return [s for s in screens if s.device not in ours]


def shifted(place, home):
    """The same place on its old monitor, if that one is somewhere else on the desktop now."""
    dx, dy = home.rect[0] - place["at"][0], home.rect[1] - place["at"][1]
    return {**place, **{k: [n + (dy if i % 2 else dx) for i, n in enumerate(place[k])] for k in ("rect", "normal")}}


def put_back(shell, hwnd, place, ours, seconds=BACK, sleep=time.sleep, sure=False):
    """Return the window to where it was, or as near as today's monitors allow. True once it is on a real one.
    sure: ask at least once, even if it is there. A program that hangs may still have our move waiting."""
    end, asked = time.monotonic() + seconds, -1e9
    while True:
        screens, full = real(shell.screens(), ours), place["full"]
        if not screens:
            return False
        home = next((s for s in screens if s.device == place["home"]), None)
        spot = shifted(place, home) if home else place
        if full:            # it fills whichever monitor its normal place is on
            goal = fit(spot["normal"], [home] if home else screens)
        else:
            goal = fit(spot["rect"], screens, place["home"])
        at = shell.frame(hwnd)
        if at is None:
            return False
        seen = sum(area(meet(at, s.rect)) for s in screens) >= .5 * max(1, area(at)) and not shell.minimized(hwnd)
        if full and not shell.hidden(hwnd):
            there = shell.full(hwnd) and bool(home is None or meet(at, home.rect))
        else:
            now = shell.placement(hwnd)
            there = bool(now) and alike(now["rect"], goal)
        if seen and there and not sure:
            return True
        if time.monotonic() >= end:
            return seen
        if time.monotonic() - asked > .3:   # a window that changes to another monitor's scale resizes itself once more
            asked, sure = time.monotonic(), False
            shell.restore(hwnd, spot, goal)
        sleep(.03)


def recover(path, shell=None, sleep=time.sleep):
    """After a crash: put every window of the last run back. Returns our monitors that are still there, as
    (left, top, width, height), so that nobody shares them as if they were real."""
    journal = Journal(path)
    if not journal.windows and not journal.monitors:
        return []
    if shell is None:
        if not sys.platform.startswith("win"):
            return []
        shell = Shell()
    for hwnd, w in list(journal.windows.items()):
        # The file may be old, so a monitor in it is ours only if nothing speaks against it.
        ours = {s.device for s in shell.screens() if journal.monitors.get(s.device) == s.rect and not s.primary}
        if shell.identity(hwnd) != (w["pid"], w["started"]) or put_back(shell, hwnd, w["place"], ours, sleep=sleep):
            journal.drop(hwnd)
    left = []
    for _ in range(20):   # they go away by themselves with the program that made them
        left = [(d, s.rect) for s in shell.screens() for d, r in journal.monitors.items()
                if s.device == d and s.rect == r and not s.primary]
        if not left:
            break
        sleep(.1)
    for device in set(journal.monitors) - {d for d, _ in left}:
        journal.drop(device=device)
    return [(r[0], r[1], r[2] - r[0], r[3] - r[1]) for _, r in left]


class AppScreen:
    """Stands in for popout.OneWindow. It is the window itself until it has a monitor, and again afterwards."""

    def __init__(self, owner, window, near):
        self._owner, self._window, self.near = owner, window, near
        self.key, self.id, self.label = window.key, window.id, window.label
        self.state = "window"          # or moving, monitor, ended
        self.lock, self._pictures = threading.RLock(), threading.Lock()
        self.display = self.place = self._grab = self._who = None
        self._screen = self._shown = None   # the monitor as Windows last described it, and the part to send
        self._kind, self._ended, self._failed = "", False, -1e9
        self._blocked = -1e9           # when something else was last seen on the monitor
        self._good = self._asked = 0.0
        self._dirty = True

    # What a Backend and the Mouse use

    def gone(self):
        return self._window.gone()

    def monitor(self):
        """The monitor, or None whenever its picture must not leave this PC."""
        if self.state == "window":
            return self._window.monitor()
        if self.state != "monitor" or self._owner.paused:
            return None
        ok, shown, _ = self.look()
        if not ok:
            self._blocked, self._dirty = time.monotonic(), True
            return None
        if time.monotonic() - self._blocked < SETTLE:
            return None
        return Monitor(self.id, self.label, shown[0], shown[1], shown[2] - shown[0], shown[3] - shown[1], False, True)

    def grab(self):
        if self.state == "window":
            return self._window.grab()
        with self._pictures:
            screen, display = self._screen, self.display
            if self.state != "monitor" or not screen or not display:
                raise CaptureError("the window is on its way")
            if self._dirty:            # nothing from before the interruption
                self._dirty = False
                self._let_go_of_pictures()
            if self._grab is None:
                self._grab = self._owner.grabber(display.device)
            (l, t, r, b), shown = screen.rect, self._shown
            try:
                shot = self._grab.grab((r - l, b - t), (shown[0] - l, shown[1] - t, shown[2] - shown[0], shown[3] - shown[1]))
            except CaptureError:
                self._failed = time.monotonic()
                raise
            self._failed = -1e9
            return shot

    def thin(self, on):
        return self._window.thin(on)

    @property
    def taken(self):
        """When the last picture was on the monitor, on time.monotonic()'s scale, or None if unknown."""
        grab = self._grab
        return grab.taken if grab and self.state == "monitor" else None

    def reach(self, x, y, front):
        """True if (x, y) lands on the app. front: bring it to the front first."""
        if self.state == "window":
            return self._window.reach(x, y, front)
        shell = self._owner.shell

        def there():
            hit = shell.under(x, y)
            return bool(hit) and self._mine(hit)
        if self.state != "monitor" or there() or not front:
            return self.state == "monitor" and there()
        shell.lift(self.key[0])
        for _ in range(10):
            if there():
                return True
            time.sleep(.02)
        return False

    def holds(self, x, y):
        """Is that point on a monitor nobody at the PC can see?"""
        s = self._screen
        return bool(self.display and s) and s.rect[0] <= x < s.rect[2] and s.rect[1] <= y < s.rect[3]

    def way_out(self):
        """A point on a real monitor, for a pointer that has nowhere to go back to."""
        screens = real(self._owner.shell.screens(), self._owner.ours())
        s = next((s for s in screens if self.place and s.device == self.place["home"]), None) or next(iter(screens), None)
        return s and ((s.rect[0] + s.rect[2]) // 2, (s.rect[1] + s.rect[3]) // 2)

    # What may be seen

    def _mine(self, seen):
        """The chosen window, its own dialogs, and other windows of the same program."""
        if (seen.hwnd, seen.pid) == self.key:
            return True
        if seen.pid != self.key[1] or seen.kind in TRAYS or seen.kind in DESKS:
            return False
        return seen.kind != STORE and self._kind != STORE or seen.owner == self.key[0]

    def look(self):
        """(may the picture be sent, the part of the monitor to send, other programs' windows on it)."""
        shell, hwnd = self._owner.shell, self.key[0]
        try:
            screen = next((s for s in shell.screens() if self.display and s.device == self.display.device), None)
            if screen is None:
                return False, None, []
            self._screen = screen
            seen = shell.windows(screen.rect, hwnd)
        except (CaptureError, OSError):
            return False, None, []
        me = next((w for w in seen if (w.hwnd, w.pid) == self.key), None)
        frame = me and me.rect
        # A video that fills the whole monitor covers the taskbar too. Otherwise the taskbar is left out.
        shown = screen.rect if frame and covers(frame, screen.rect) else screen.work
        self._shown = shown
        ok = bool(frame) and covers(frame, shown, SLACK) and covers(screen.rect, frame, SLACK)
        strangers, behind = [], False
        for w in seen:
            if w is me:
                behind = True
                continue
            part = meet(w.rect, shown)
            if not part or w.kind in DESKS or self._mine(w):
                continue
            hidden = behind and covers(frame, part)
            if w.kind in TRAYS:        # one that hides itself leaves a line of two pixels
                ok = ok and (hidden or min(part[2] - part[0], part[3] - part[1]) <= 4)
                continue
            strangers.append(w)
            ok = ok and hidden
        return ok, shown, strangers

    # Going there and coming back

    def pull(self, until):
        """Move to a monitor of its own by then. Returns "" or why not, for the phone."""
        with self.lock:
            if self.state != "window" or self._ended:
                return ""
            owner, shell, hwnd = self._owner, self._owner.shell, self.key[0]
            who, frame, place = shell.identity(hwnd), shell.frame(hwnd), shell.placement(hwnd)
            if not who or who[0] != self.key[1] or not frame or not place or shell.hung(hwnd):
                return "Windows would not move this app, so it is shown the usual way."
            self._who, self.place, self.state = who, place, "moving"
            why = "The app monitor did not work, so this app is shown the usual way."
            try:
                self._kind = next((w.kind for w in shell.windows(frame, hwnd) if w.hwnd == hwnd), "")
                owner.journal.add(hwnd, who, place)
                self.display = owner.make(size_for(frame), until, self._unwanted)
                if self.display and self._arrive(until):
                    self._good, self._blocked, self._dirty = time.monotonic(), time.monotonic() - SETTLE, True
                    self.state = "monitor"
                    owner.tell("app monitor", f"{self.display.width} x {self.display.height}")
                    return ""
                if self.display:
                    why = "This app does not fit a monitor of its own, so it is shown the usual way."
            except (DisplayError, CaptureError, OSError) as e:
                owner.tell("app monitor", f"NOT done: {e}")
            except Exception as e:     # a fault in here must not leave the window behind
                owner.tell("app monitor", f"NOT done: {e!r}")
            self._return()
            return why

    def _unwanted(self):
        return self._ended or self._owner.closing or not self._owner.on

    def _arrive(self, until):
        shell, hwnd, asked = self._owner.shell, self.key[0], -1e9
        while time.monotonic() < until and not self._unwanted():
            if shell.identity(hwnd) != self._who:
                return False
            screen = next((s for s in shell.screens() if s.device == self.display.device), None)
            if screen:
                self._screen = screen
                frame = shell.frame(hwnd)
                if frame and not shell.minimized(hwnd) and covers(frame, screen.work, SLACK) and covers(screen.rect, frame, SLACK):
                    return True
                if time.monotonic() - asked > .3:
                    asked = time.monotonic()
                    shell.move(hwnd, screen.work, edge=True)
            time.sleep(.03)
        return False

    def _return(self, leave=False):
        """Put the window back first, and only then take the monitor away. leave: the owner has moved it himself."""
        owner, shell, hwnd, display = self._owner, self._owner.shell, self.key[0], self.display
        self.state = "moving"
        with self._pictures:
            self._let_go_of_pictures()
        done = alive = True
        try:
            alive = shell.identity(hwnd) == self._who
            done = not alive or leave or put_back(shell, hwnd, self.place, owner.ours(), sure=bool(display))
            if display:
                self._clear_out()
        except Exception as e:
            done = False
            owner.tell("app monitor", f"putting back failed: {e!r}")
        if display:
            owner.unmake(display)      # Windows itself moves whatever is still on it to another monitor
        self.display = self._screen = None
        try:
            if not done and shell.identity(hwnd) == self._who:
                done = put_back(shell, hwnd, self.place, owner.ours(), .5)
            if done and alive and not leave:
                owner.arrived(hwnd, self.place)
            elif done:
                owner.journal.drop(hwnd)
        except Exception:
            done = False
        if not done:
            owner.later[hwnd] = None   # tried again until it works or the window is gone
        self.state = "ended" if self._ended else "window"

    def _clear_out(self):
        """Everything else on the monitor goes to a real one too: dialogs, second windows, visitors."""
        s, shell = self._screen, self._owner.shell
        for w in shell.windows(s.rect) if s else ():
            if w.hwnd != self.key[0] and w.kind not in TRAYS + DESKS:
                self._send_away(w)

    def _send_away(self, w):
        screens = real(self._owner.shell.screens(), self._owner.ours())
        if screens:
            home = next((s for s in screens if s.device == self.place["home"]), screens[0])
            on = max(screens, key=lambda s: area(meet(w.rect, s.rect)))
            self._owner.shell.move(w.hwnd, into(w.rect, on if meet(w.rect, on.rect) else home), edge=True)

    def fall_back(self, why, leave=False):
        with self.lock:
            if self.state == "monitor":
                self._owner.tell("app monitor", why)
                self._return(leave)

    def end(self):
        """The screen was closed or sent back, or Splice XR stops."""
        self._ended = True
        with self.lock:                # a pull that is still going on notices and puts the window back itself
            if self.state == "monitor":
                self._return()
            self.state = "ended"

    def _let_go_of_pictures(self):
        if self._grab:
            self._grab.close()
        self._grab = None

    def tend(self):
        """Called a few times a second while the window has a monitor."""
        if not self.lock.acquire(False):
            return                     # on its way there or back
        try:
            if self.state != "monitor":
                return
            shell, hwnd, now = self._owner.shell, self.key[0], time.monotonic()
            if shell.identity(hwnd) != self._who:
                return self.fall_back("the app was closed")
            screens = shell.screens()
            screen = next((s for s in screens if s.device == self.display.device), None)
            if screen is None:
                return self.fall_back("its monitor went away")
            if shell.hidden(hwnd):
                return self.fall_back("the app closed its window")
            ok, shown, strangers = self.look()
            for w in strangers:
                self._send_away(w)
            if self._owner.paused:
                self._good = now
                return
            if not ok:
                self._blocked, self._dirty = now, True
            if shell.minimized(hwnd):  # keeps its place without a picture, as before
                self._good = now
                return
            frame = shell.frame(hwnd)
            if frame and not area(meet(frame, screen.rect)):
                if now - self._good > 1:
                    self.fall_back("the window was moved to another monitor", leave=True)
                return
            if ok:
                if now - self._failed > 2:   # nobody asks, or the pictures come
                    self._good = now
            elif frame and not (covers(frame, shown or screen.work, SLACK) and covers(screen.rect, frame, SLACK)) and now - self._asked > .3:
                self._asked = now
                shell.move(hwnd, screen.work, edge=True)
            if now - self._good > OVERSTAY:
                self.fall_back("its monitor could not be used")
        finally:
            self.lock.release()


class AppMonitors:
    def __init__(self, displays, journal, choice=None, shell=None, grabber=MonitorGrab, tell=None):
        """displays: a vdisplay.Displays. journal, choice: files. The choice is the owner's on or off."""
        self.displays, self.shell, self.grabber = displays, shell or Shell(), grabber
        self.journal, self._choice = Journal(journal), choice and Path(choice)
        self.tell = tell or (lambda kind, text: None)
        self.closing = self.paused = False
        # Windows that still have to go back. Those that only wait for their old monitor: until when, and where they are.
        self.later = dict.fromkeys(self.journal.windows)
        old = set(self.journal.monitors) - {s.device for s in self.shell.screens() if s.primary}
        self._out, self._lock, self._made, self._gone = [], threading.RLock(), set(old), set(old)
        self._pulling = threading.Lock()
        self._able, self._locked, self._woke = (-1e9, False), False, time.time()
        self._checked = self._retried = -1e9
        self.leave = self.close        # what to do when the PC's owner closes our window
        self._thread, self._stop = None, threading.Event()
        try:
            self.on = bool(self._choice) and self._choice.read_text(encoding="utf-8").strip() == "on"
        except (OSError, ValueError):
            self.on = False

    def start(self):
        """Put back what an earlier run could not. Only once no other copy of this program can be running."""
        if self.later:
            self._begin()

    def _begin(self):
        """Nothing runs, and Windows is told nothing, before the first window needs it."""
        with self._lock:
            if self._thread is None:
                self._woke, self._told = time.time(), on_close(lambda: self.leave())
                self._thread = threading.Thread(target=self._watch, daemon=True)
                self._thread.start()

    def available(self):
        now = time.monotonic()
        if now - self._able[0] > 10:
            try:
                self._able = now, bool(self.displays.available()[0])
            except Exception:
                self._able = now, False
        return self._able[1]

    def turn(self, on):
        """The owner's choice, kept for the next start. Off also puts every app back at once."""
        if on and not self.available():
            raise CaptureError("no virtual monitors")
        self.on = on
        if self._choice:
            try:
                self._choice.write_text("on\n" if on else "off\n", encoding="utf-8")
            except OSError:
                pass
        if not on:
            for s in self._screens():
                s.fall_back("switched off")
        return self.on

    def screen(self, window, near):
        """Wrap a chosen window if it is to get a monitor. Nothing moves before pull()."""
        return AppScreen(self, window, near) if self.on and self.available() else window

    def pull(self, screen):
        """"" if the app has its monitor or the owner does not want that, or why not. Takes a few seconds at most."""
        if not self.on or self.closing:
            return ""
        if not isinstance(screen, AppScreen):
            return "" if self.available() else "App monitors are not available on the PC, so this app is shown the usual way."
        until = time.monotonic() + PATIENCE
        if not self._pulling.acquire(timeout=PATIENCE):
            return "Another app is still on its way, so this one is shown the usual way."
        try:
            if len(self._screens()) >= MOST:
                return "Three apps already have a monitor, so this one is shown the usual way."
            if self.shell.locked():
                return "The PC is locked, so this app is shown the usual way."
            with self._lock:
                self._out.append(screen)
            self.later.pop(screen.key[0], None)
            self._begin()
            why = screen.pull(until)
            self._forget()
            return why
        finally:
            self._pulling.release()

    def arrived(self, hwnd, place):
        """That window is on a real monitor again. If its old one is missing, it may still come back."""
        if self.closing or any(s.device == place["home"] for s in self.shell.screens()):
            self.later.pop(hwnd, None)
            self.journal.drop(hwnd)
        else:
            self.later[hwnd] = time.monotonic() + MISSING, self.shell.frame(hwnd)

    def _bring_back(self, hwnd):
        w, waits = self.journal.windows.get(hwnd), self.later.get(hwnd)
        if w and self.shell.identity(hwnd) == (w["pid"], w["started"]):
            if waits and time.monotonic() < waits[0] and self.shell.frame(hwnd) == waits[1]:
                if all(s.device != w["place"]["home"] for s in self.shell.screens()):
                    return
                waits = None
            if not waits:
                if put_back(self.shell, hwnd, w["place"], self.ours(), .1):
                    self.arrived(hwnd, w["place"])
                return
        self.later.pop(hwnd, None)     # gone, or somebody has moved it since, or its monitor stays away
        self.journal.drop(hwnd)

    def _screens(self):
        with self._lock:
            return list(self._out)

    def _forget(self):
        with self._lock:
            self._out = [s for s in self._out if s.state in ("moving", "monitor") or s.display]

    def ours(self):
        """Our monitors, also for as long as Windows still shows one that was taken away."""
        with self._lock:
            if self._gone:
                for device in self._gone - {s.device for s in self.shell.screens()}:
                    self._gone.discard(device)
                    self._made.discard(device)
                    self.journal.drop(device=device)
            return set(self._made)

    def away(self):
        """{window: {its monitor: the shared monitor it came from}}, so that the app list still shows it."""
        found = {}
        for s in self._screens():
            at = s._screen
            if at and s.display and s.state in ("moving", "monitor"):
                l, t, r, b = at.rect
                found[s.key[0]] = {(l, t, r - l, b - t): s.near}
        return found

    def make(self, size, until, unwanted):
        """A monitor of that size in time, or DisplayError. One that comes too late is taken away again."""
        got, lock, gave_up = [], threading.Lock(), []

        def work():
            try:
                one = self.displays.add(*size)
            except Exception as e:
                one = e
            with lock:
                if not gave_up:
                    got.append(one)
                    return
            if not isinstance(one, Exception):
                self.displays.remove(one.key)
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        while thread.is_alive() and time.monotonic() < until and not unwanted():
            thread.join(.05)
        with lock:
            if not got:
                gave_up.append(True)
                raise DisplayError("the virtual monitor took too long")
        if isinstance(got[0], Exception):
            raise got[0] if isinstance(got[0], DisplayError) else DisplayError(repr(got[0]))
        d = got[0]
        with self._lock:
            self._made.add(d.device)
            self._gone.discard(d.device)
        try:
            self.journal.made(d.device, (d.left, d.top, d.left + d.width, d.top + d.height))
        except OSError:
            self.unmake(d)
            raise
        return d

    def unmake(self, display):
        try:
            self.displays.remove(display.key)
        except Exception as e:
            self.tell("app monitor", f"removing failed: {e!r}")
        with self._lock:
            self._gone.add(display.device)
        try:
            self.ours()                # forgets it, if Windows was that quick
        except Exception:
            pass

    def _watch(self):
        while not self._stop.wait(EVERY):
            try:
                self.tick()
            except Exception as e:     # it has to go on, or nobody would put the windows back
                self.tell("app monitor", f"check failed: {e!r}")

    def tick(self, now=None):
        """now: the wall clock, which goes on while the PC sleeps."""
        now = time.time() if now is None else now
        slept, self._woke = now - self._woke > SLEPT, now
        out = self._screens()
        if out:
            self.paused = self.shell.aside()
            if self.paused or now - self._checked > 1 or now < self._checked:
                self._checked, self._locked = now, self.shell.locked()
            if slept or self._locked:
                for s in out:
                    s.fall_back("the PC was locked" if self._locked else "the PC was asleep")
            for s in out:
                s.tend()
            self._forget()
        if self._gone:
            self.ours()
        if self.later and not 0 <= now - self._retried <= RETRY and self._pulling.acquire(False):
            try:                       # not while one of them may be pulled out again
                self._retried = now
                for hwnd in list(self.later):
                    self._bring_back(hwnd)
            finally:
                self._pulling.release()

    def close(self):
        """Every window back, then every monitor away. Safe to call twice and from any thread."""
        self.closing = True
        ends = [threading.Thread(target=s.end, daemon=True) for s in self._screens()]
        for t in ends:                 # side by side, because Windows gives a closed window five seconds
            t.start()
        end = time.monotonic() + 4
        for t in ends:
            t.join(max(0, end - time.monotonic()))
        self._forget()
        self._stop.set()
        try:
            self.displays.close()
        except Exception as e:
            self.tell("app monitor", f"closing failed: {e!r}")
        try:
            self.ours()                # forget the ones that are gone
        except Exception:
            pass


def on_close(work):
    """Do that before Windows ends this program because its window was closed or the owner signs out.
    Python itself gets no time for it. Keep what this returns."""
    if not sys.platform.startswith("win"):
        return None
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

    def told(event):
        if event in (2, 5, 6):
            try:
                work()
            except Exception:
                pass
        return False
    kept = kind(told)
    k = ctypes.WinDLL("kernel32")
    k.SetConsoleCtrlHandler.argtypes = [kind, wintypes.BOOL]
    k.SetConsoleCtrlHandler(kept, True)
    return kept
