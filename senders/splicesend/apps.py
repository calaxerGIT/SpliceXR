"""Private, on-demand Windows app switcher for the phone control session."""
import ctypes
import io
import secrets
import threading
import time
from ctypes import wintypes

from PIL import Image

from .catalog import _Key
from .icons import code
from .monitors import CaptureError
from .sound import SoundError, _Com, _guid
from .windows import MIN_HEIGHT, MIN_WIDTH, ProgramWindow, _MonitorInfo

I_STORE = _guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")
APP_ID = _Key(_guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)      # System.AppUserModel.ID


class _Variant(ctypes.Structure):      # PROPVARIANT: 24 bytes on 64-bit Windows
    _fields_ = [("kind", ctypes.c_ushort), ("_", ctypes.c_ushort * 3), ("value", ctypes.c_void_p), ("more", ctypes.c_void_p)]


def window_id(hwnd):
    """The app id a window carries itself: Store apps' frames and web apps of a browser do. Or None."""
    ask = ctypes.WinDLL("shell32").SHGetPropertyStoreForWindow
    ask.argtypes, ask.restype = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p], ctypes.c_long
    store, found = ctypes.c_void_p(), _Variant()
    try:
        with _Com() as com:
            com.ole.PropVariantClear.argtypes, com.ole.PropVariantClear.restype = [ctypes.c_void_p], ctypes.c_long
            if ask(hwnd, ctypes.byref(I_STORE), ctypes.byref(store)):
                return None
            com.held.append(store)
            com.call(store, 5, (ctypes.c_void_p, ctypes.addressof(APP_ID)), (ctypes.c_void_p, ctypes.addressof(found)))
            try:
                return ctypes.wstring_at(found.value) if found.kind == 31 and found.value else None      # VT_LPWSTR
            finally:
                com.ole.PropVariantClear(ctypes.byref(found))
    except SoundError:
        return None


def shortcut(program, title):
    """Classify locally. Never expose the executable path to the page."""
    program = program.casefold()
    browser = program in {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
                          "opera.exe", "vivaldi.exe", "arc.exe", "browser.exe"}
    if browser and "youtube" in title.casefold():
        return "youtube", True
    if browser:
        return "browser", True
    if program in {"discord.exe", "discordptb.exe", "discordcanary.exe"}:
        return "discord", False
    if program.startswith("ableton live ") and program.endswith(".exe"):
        return "ableton", False
    if program in {"stremio-shell-ng.exe", "stremio.exe"}:
        return "stremio", False
    if program == "explorer.exe":
        return "explorer", False
    return None, False


class Desktop(ProgramWindow):
    def __init__(self):
        super().__init__("", "app")
        self.paths = {}   # code: program path, for its icon
        u, H = self._u, wintypes.HWND
        for fn, args, result in (
                (u.GetWindowTextW, [H, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
                (u.GetWindowLongW, [H, ctypes.c_int], wintypes.LONG),
                (u.GetWindow, [H, wintypes.UINT], H),
                (u.FindWindowExW, [H, H, wintypes.LPCWSTR, wintypes.LPCWSTR], H),
                (u.GetShellWindow, [], H),
                (u.GetForegroundWindow, [], H),
                (u.SetForegroundWindow, [H], wintypes.BOOL),
                (u.IsHungAppWindow, [H], wintypes.BOOL),
                (u.ShowWindowAsync, [H, ctypes.c_int], wintypes.BOOL)):
            fn.argtypes, fn.restype = args, result

    def _icon(self, pid):
        text, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        process = self._k.OpenProcess(0x1000, False, pid)
        if not process:
            return None
        ok = self._k.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size))
        self._k.CloseHandle(process)
        if not ok:
            return None
        if len(self.paths) > 300:
            self.paths.clear()
        self.paths[code(text.value)] = text.value
        return code(text.value)

    def aumid(self, hwnd, pid):
        """Windows' id for the app behind a window, if it has one. Only for matching on this PC."""
        inner, own = self._u.FindWindowExW(hwnd, None, "Windows.UI.Core.CoreWindow", None), wintypes.DWORD(pid)
        if inner:        # a Store app sits inside a frame that belongs to Windows
            self._u.GetWindowThreadProcessId(inner, ctypes.byref(own))
        ask = self._k.GetApplicationUserModelId
        ask.argtypes, ask.restype = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint32), wintypes.LPWSTR], wintypes.LONG
        process = self._k.OpenProcess(0x1000, False, own.value)
        if process:
            text, size = ctypes.create_unicode_buffer(256), ctypes.c_uint32(256)
            try:
                if ask(process, ctypes.byref(size), text) == 0:
                    return text.value
            finally:
                self._k.CloseHandle(process)
        return window_id(hwnd)

    def everything(self):
        """Every window the taskbar would show, on any monitor. Only for matching on this PC: see catalog.py for what may leave it."""
        found, front = [], self._u.GetForegroundWindow()
        for hwnd in self._all():
            about = self._open(hwnd)
            if about:
                minimized, r = bool(self._u.IsIconic(hwnd)), wintypes.RECT()
                self._u.GetWindowRect(hwnd, ctypes.byref(r))
                found.append(dict(key=(hwnd, about[1]), aumid=self.aumid(hwnd, about[1]), icon=self._icon(about[1]), minimized=minimized,
                                  front=hwnd == front, small=not minimized and (r.right - r.left < MIN_WIDTH or r.bottom - r.top < MIN_HEIGHT)))
        return found

    def _all(self):
        handles = []
        self._u.EnumWindows(self._u._each(lambda h, _: handles.append(h) or True), 0)
        return handles

    def windows(self):
        self._names.clear()
        return self._all()

    def owners(self):
        """The process behind each open window, on every monitor. Only for the volume mixer on this PC."""
        found = []
        for hwnd in self._all():
            about = self._open(hwnd)
            if about:
                # A Store app sits inside a frame that belongs to Windows. The app itself is the window within.
                inner, pid = self._u.FindWindowExW(hwnd, None, "Windows.UI.Core.CoreWindow", None), wintypes.DWORD()
                if inner:
                    self._u.GetWindowThreadProcessId(inner, ctypes.byref(pid))
                found.append(pid.value or about[1])
        return found

    def _open(self, hwnd):
        """(title, process) of a window the taskbar would show, or None."""
        u = self._u
        if not u.IsWindowVisible(hwnd) or hwnd == u.GetShellWindow():
            return
        style = u.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        if style & 0x80 or (u.GetWindow(hwnd, 4) and not style & 0x40000):
            return  # tool or owned popup without WS_EX_APPWINDOW
        hidden, pid = wintypes.DWORD(), wintypes.DWORD()
        if self._d.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(hidden), 4) or hidden.value:
            return
        title = ctypes.create_unicode_buffer(256)
        if not u.GetWindowTextW(hwnd, title, len(title)) or not title.value.strip():
            return
        if not u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
            return
        return title.value, pid.value

    def describe(self, hwnd, screens):
        u, about = self._u, self._open(hwnd)
        if not about:
            return
        title, pid = about
        # Windows uses the pre-minimize rectangle for minimized windows.
        info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
        if not u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 0), ctypes.byref(info)):
            return
        r = info.monitor
        slot = screens.get((r.left, r.top, r.right - r.left, r.bottom - r.top))
        if slot is not None:
            minimized = bool(u.IsIconic(hwnd))
            rect = wintypes.RECT()
            bounds = None
            if not minimized and u.GetWindowRect(hwnd, ctypes.byref(rect)):
                w, h = r.right - r.left, r.bottom - r.top
                bounds = [max(0, (rect.left-r.left)/w), max(0, (rect.top-r.top)/h),
                          min(1, (rect.right-r.left)/w), min(1, (rect.bottom-r.top)/h)]
            group, browser = shortcut(self._program(hwnd), title)
            return (hwnd, pid), dict(icon=self._icon(pid), group=group, browser=browser, title=title, slot=slot, minimized=minimized, bounds=bounds)

    def picture(self, hwnd):
        if self._u.IsHungAppWindow(hwnd):        # it would not answer, and we would wait with it
            raise CaptureError("The window does not respond")
        bounds = self._usable(hwnd)
        if not bounds:
            raise CaptureError("Window unavailable")
        return self.capture(hwnd, *bounds[:2])

    def restore(self, hwnd):
        """True once it is not minimized. It comes back at the size it had, also full size."""
        u = self._u
        if u.IsIconic(hwnd):
            u.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
            for _ in range(50):
                if not u.IsIconic(hwnd):
                    break
                time.sleep(.02)
        return not u.IsIconic(hwnd)

    def activate(self, hwnd, nudge=None):
        u = self._u
        self.restore(hwnd)
        for _ in range(3):   # Windows refuses a background program unless it made the latest input
            if nudge:
                nudge()
            u.SetForegroundWindow(hwnd)
            for _ in range(10):
                if u.GetForegroundWindow() == hwnd and not u.IsIconic(hwnd):
                    return True
                time.sleep(.02)
        return False


class Apps:
    def __init__(self, screens, monitors, desktop=None):
        self.slots, self.monitors = {v: k for k, v in screens.items()}, monitors
        self.desktop = desktop or Desktop()
        self.ids, self.nudge = {}, None
        self.lock = threading.Lock()
        self.captures = threading.BoundedSemaphore(2)

    def screens(self):
        return {m.rect: self.slots[m.id] for m in self.monitors() if m.id in self.slots}

    def listing(self):
        with self.lock:
            screens, current, cards = self.screens(), {}, []
            for hwnd in self.desktop.windows():
                item = self.desktop.describe(hwnd, screens)
                if item:
                    key, card = item
                    token = self.ids.get(key) or secrets.token_urlsafe(18)
                    current[key] = token
                    cards.append(dict(card, id=token))
            self.ids = current
            return cards

    def key(self, token):
        """(window, process) for a card's id, or None."""
        with self.lock:
            return next((k for k, v in self.ids.items() if v == token), None)

    def resolve(self, token):
        key = self.key(token)
        item = key and self.desktop.describe(key[0], self.screens())
        if not item or item[0] != key:
            raise CaptureError("Window changed")
        return key[0], item[1]

    def preview(self, token):
        if not self.captures.acquire(False):
            raise CaptureError("Busy")
        try:
            hwnd, card = self.resolve(token)
            if card["minimized"]:
                raise CaptureError("Minimized")
            w, h, pixels = self.desktop.picture(hwnd)
            self.resolve(token)
            image = Image.frombytes("RGB", (w, h), pixels, "raw", "BGRX")
            image.thumbnail((400, 240), Image.Resampling.BILINEAR)
            data = io.BytesIO()
            image.save(data, "JPEG", quality=68)
            return data.getvalue()
        finally:
            self.captures.release()

    def everything(self):
        """See Desktop.everything(). Never for the phone."""
        return self.desktop.everything()

    def restore(self, token):
        """Bring back exactly this window. Returns its card. Being in front is not needed to stream it."""
        hwnd, card = self.resolve(token)
        if card["minimized"] and not self.desktop.restore(hwnd):
            raise CaptureError("The window stays minimized")
        return dict(self.resolve(token)[1], id=token)

    def focus(self, token):
        hwnd, _ = self.resolve(token)
        if not self.desktop.activate(hwnd, self.nudge):
            raise CaptureError("Windows refused focus")
        return self.resolve(token)[1]["slot"]
