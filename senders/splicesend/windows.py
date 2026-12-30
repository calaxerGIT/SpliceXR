"""One program's window as its own screen, for example Discord. Windows only.

The window's own pixels are read, so other windows on top of it are never included. A click first
brings the window to the front, and is dropped if anything else is still in the way.
"""
import ctypes
import sys
import time
from ctypes import wintypes

from .monitors import CaptureError, Monitor

MIN_WIDTH, MIN_HEIGHT = 400, 300   # smaller ones are splash screens and pop-ups


class _Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image", wintypes.DWORD), ("xppm", wintypes.LONG), ("yppm", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def _load():
    if not sys.platform.startswith("win"):
        raise OSError("Program windows can be shared on Windows only.")
    u, g, k = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "gdi32", "kernel32"))
    d = ctypes.WinDLL("dwmapi")
    H, P = wintypes.HANDLE, ctypes.POINTER
    u._each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    for f, args, res in (
            (u.EnumWindows, [u._each, wintypes.LPARAM], wintypes.BOOL), (u.IsWindowVisible, [H], wintypes.BOOL),
            (u.IsIconic, [H], wintypes.BOOL), (u.IsZoomed, [H], wintypes.BOOL), (u.GetWindowTextLengthW, [H], ctypes.c_int),
            (u.GetWindowRect, [H, P(wintypes.RECT)], wintypes.BOOL), (u.GetWindowThreadProcessId, [H, P(wintypes.DWORD)], wintypes.DWORD),
            (u.WindowFromPoint, [wintypes.POINT], H), (u.GetAncestor, [H, wintypes.UINT], H),
            (u.SetWindowPos, [H, H] + [ctypes.c_int] * 4 + [wintypes.UINT], wintypes.BOOL), (u.ShowWindow, [H, ctypes.c_int], wintypes.BOOL),
            (u.GetWindowLongPtrW, [H, ctypes.c_int], ctypes.c_ssize_t), (u.SetWindowLongPtrW, [H, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t),
            (u.SetLayeredWindowAttributes, [H, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD], wintypes.BOOL),
            (u.GetLayeredWindowAttributes, [H, P(wintypes.DWORD), P(ctypes.c_ubyte), P(wintypes.DWORD)], wintypes.BOOL),
            (u.GetDC, [H], H), (u.ReleaseDC, [H, H], ctypes.c_int), (u.PrintWindow, [H, H, wintypes.UINT], wintypes.BOOL),
            (u.MonitorFromWindow, [H, wintypes.DWORD], H), (u.GetMonitorInfoW, [H, P(_MonitorInfo)], wintypes.BOOL),
            (g.CreateCompatibleDC, [H], H), (g.CreateDIBSection, [H, P(_Header), wintypes.UINT, P(ctypes.c_void_p), H, wintypes.DWORD], H),
            (g.SelectObject, [H, H], H), (g.DeleteObject, [H], wintypes.BOOL), (g.DeleteDC, [H], wintypes.BOOL),
            (k.OpenProcess, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], H), (k.CloseHandle, [H], wintypes.BOOL),
            (k.QueryFullProcessImageNameW, [H, wintypes.DWORD, wintypes.LPWSTR, P(wintypes.DWORD)], wintypes.BOOL),
            (d.DwmGetWindowAttribute, [H, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD], ctypes.c_long)):
        f.argtypes, f.restype = args, res
    return u, g, k, d


_ZERO_BLOCK = bytes(65536)


def _blank(data):
    # A letterbox bar can begin with thousands of zeroes. Compare in C without
    # allocating another full frame. Overlap the final block for a partial tail.
    size = len(_ZERO_BLOCK)
    if len(data) < size:
        return data == bytes(len(data))
    return data.startswith(_ZERO_BLOCK) and data.endswith(_ZERO_BLOCK) and all(
        data.startswith(_ZERO_BLOCK, offset) for offset in range(size, len(data)-size, size))


def _pixels(bits, width, height, x, y, w, h):
    """Copy just the visible BGRA rows while the DIB is still alive."""
    if min(x, y) < 0 or min(w, h) <= 0 or x+w > width or y+h > height:
        raise CaptureError("Window bounds changed")
    ptr = ctypes.cast(bits, ctypes.c_void_p).value
    if not ptr:
        raise CaptureError("Missing window pixels")
    start = ptr + (y*width+x)*4
    if w == width:
        data = ctypes.string_at(start, w*h*4)
    else:
        rows = memoryview((ctypes.c_ubyte * (width*h*4)).from_address(ptr+y*width*4)).cast("B")
        data = b"".join(rows[i:i+w*4] for i in range(x*4, width*h*4, width*4))
    if _blank(data):
        raise CaptureError("Empty window picture")
    return data


WEBVIEW = "msedgewebview2.exe"     # what draws the inside of programs like Stremio


class ProgramWindow:
    """Finds the main window of one program, whenever it is open."""

    def __init__(self, program, label):
        self.program, self.label, self.id = program.lower(), label, "app-" + program.lower()
        self._u, self._g, self._k, self._d = _load()
        self._names, self._hwnd, self._looked = {}, None, -1e9
        # Physical pixels, the same as the monitors. mss asks for this too, and the first one wins.
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            pass

    def _program(self, hwnd):
        pid = wintypes.DWORD()
        self._u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in self._names:
            name, process = "", self._k.OpenProcess(0x1000, False, pid.value)
            if process:
                text, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
                if self._k.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size)):
                    name = text.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
                self._k.CloseHandle(process)
            if len(self._names) > 500:
                self._names.clear()
            self._names[pid.value] = name
            return name
        return self._names.get(pid.value, "")       # another thread may have cleared it just now

    def _usable(self, hwnd):
        if not self._u.IsWindowVisible(hwnd) or self._u.IsIconic(hwnd) or not self._u.GetWindowTextLengthW(hwnd):
            return None
        hidden = wintypes.DWORD()
        self._d.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(hidden), 4)   # on another virtual desktop, or suspended
        if hidden.value:
            return None
        frame, outer = wintypes.RECT(), wintypes.RECT()
        if not self._u.GetWindowRect(hwnd, ctypes.byref(outer)):
            return None
        if self._d.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(frame), ctypes.sizeof(frame)) or frame.right <= frame.left:
            frame = outer   # the visible edge, without the invisible resize border
        size = frame.right - frame.left, frame.bottom - frame.top
        return (frame, outer, *size) if size[0] >= MIN_WIDTH and size[1] >= MIN_HEIGHT else None

    def find(self):
        """(hwnd, visible rectangle, whole rectangle) or None."""
        seen = self._hwnd and self._program(self._hwnd) == self.program and self._usable(self._hwnd)
        if not seen:
            self._hwnd = None
            if time.monotonic() - self._looked < .4:
                return None
            self._looked = time.monotonic()
            best = []

            def each(hwnd, _):
                u = self._usable(hwnd)
                if u and self._program(hwnd) == self.program:
                    best.append((u[2] * u[3], hwnd, u))
                return True
            self._names.clear()   # process numbers are reused
            self._u.EnumWindows(self._u._each(each), 0)
            if not best:
                return None
            _, self._hwnd, seen = max(best, key=lambda b: b[0])
        return self._hwnd, seen[0], seen[1]

    def monitor(self):
        """The window described like a monitor, or None."""
        at = self.find()
        if not at:
            return None
        r = at[1]
        return Monitor(self.id, self.label, r.left, r.top, r.right - r.left, r.bottom - r.top, False, True)

    def stand_up(self):
        """Make the window as tall as its monitor allows and as narrow as the program accepts."""
        at = self.find()
        if not at:
            return
        hwnd, frame, outer = at
        info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
        if not self._u.GetMonitorInfoW(self._u.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
            return
        if self._u.IsZoomed(hwnd):
            self._u.ShowWindow(hwnd, 4)   # leave full size without taking the keyboard
            time.sleep(.3)
            at = self.find()
            if not at:
                return
            hwnd, frame, outer = at
        w, left, below = info.work, frame.left - outer.left, outer.bottom - frame.bottom
        height = w.bottom - w.top
        width = height * 9 // 16
        self._u.SetWindowPos(hwnd, None, w.left - left, w.top, width + left + outer.right - frame.right,
                             height + below, 0x4 | 0x10)   # keep its place in the stack and do not activate it

    def reach(self, x, y, front):
        """True if (x, y) lands on this window. front: bring it to the front first."""
        at = self.find()
        if not at:
            return False
        hwnd = at[0]

        def there():
            hit = self._u.WindowFromPoint(wintypes.POINT(x, y))
            if not hit:
                return False
            if self._u.GetAncestor(hit, 2) == hwnd:     # it, or a part of it. A part can be another program's: a web view
                return True
            return self._u.GetAncestor(hit, 3) == hwnd and self._program(hit) in (self.program, WEBVIEW)   # its menus
        if there() or not front:
            return there()
        for place in (-1, -2):   # above everything, then back to a normal window that is on top
            self._u.SetWindowPos(hwnd, wintypes.HANDLE(place), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
        for _ in range(10):
            if there():
                return True
            time.sleep(.02)
        return False

    def grab(self):
        at = self.find()
        if not at:
            raise CaptureError(f"{self.label} is not open, or it is minimized")
        hwnd, frame, outer = at
        return self.capture(hwnd, frame, outer)

    def capture(self, hwnd, frame, outer):
        width, height = outer.right - outer.left, outer.bottom - outer.top
        if width <= 0 or height <= 0 or width * height > 34_000_000:
            raise CaptureError("Unexpected window size")
        screen = self._u.GetDC(None)
        dc = self._g.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        head = _Header(ctypes.sizeof(_Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bitmap = self._g.CreateDIBSection(dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
        try:
            if not bitmap:
                raise CaptureError(f"cannot capture {self.label}")
            old = self._g.SelectObject(dc, bitmap)
            drawn = self._u.PrintWindow(hwnd, dc, 2)   # 2: include content drawn by the graphics card
            self._g.SelectObject(dc, old)
            if not drawn:
                raise CaptureError(f"cannot capture {self.label}")
            x, y = frame.left - outer.left, frame.top - outer.top
            w, h = frame.right - frame.left, frame.bottom - frame.top
            data = _pixels(bits, width, height, x, y, w, h)
        finally:
            if bitmap:
                self._g.DeleteObject(bitmap)
            self._g.DeleteDC(dc)
            self._u.ReleaseDC(None, screen)
        return w, h, data


class WindowBackend:
    """The same interface as ScreenBackend, for one program."""

    def __init__(self, program, label, upright=True):
        self._window, self._upright, self._stood = ProgramWindow(program, label), upright, None

    def monitors(self):
        at = self._window.find()
        if at and self._upright and at[0] != self._stood:   # once per window, so it can be resized afterwards
            self._stood = at[0]
            self._window.stand_up()
        m = self._window.monitor()
        if m is None:
            raise CaptureError(f"{self._window.label} is not open, or it is minimized")
        return [m]

    def grab(self, monitor):
        return self._window.grab()

    def close(self):
        pass
