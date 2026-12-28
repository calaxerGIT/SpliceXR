"""Text on this Windows PC's clipboard, read or replaced once per request.

Nothing here decides who may ask. phone.py does that. Text is never logged or kept, and what a
password manager marks as private is not handed out.
"""
import sys
import threading
import time

LONGEST = 100_000        # characters
MOST = 4*LONGEST + 2      # bytes they can take: an emoji or a Windows line end is 4, and the end mark 2
PRIVATE = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")   # set by password managers
HISTORY = "CanIncludeInClipboardHistory"      # 0 means the same
_TEXT, _MOVEABLE = 13, 2


class ClipError(Exception):
    pass


class WindowsClipboard:
    def __init__(self):
        if not sys.platform.startswith("win"):
            raise OSError("The clipboard works on Windows only.")
        import ctypes
        from ctypes import wintypes as w
        self._c, self._u, self._k = ctypes, ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        u, k, p = self._u, self._k, ctypes.c_void_p
        for lib, name, result, *takes in (
                (u, "OpenClipboard", w.BOOL, w.HWND), (u, "CloseClipboard", w.BOOL), (u, "EmptyClipboard", w.BOOL),
                (u, "GetClipboardData", p, w.UINT), (u, "SetClipboardData", p, w.UINT, p),
                (u, "IsClipboardFormatAvailable", w.BOOL, w.UINT), (u, "RegisterClipboardFormatW", w.UINT, w.LPCWSTR),
                (u, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, p, p, p, p),
                (u, "DestroyWindow", w.BOOL, w.HWND), (k, "GlobalAlloc", p, w.UINT, ctypes.c_size_t),
                (k, "GlobalLock", p, p), (k, "GlobalUnlock", w.BOOL, p), (k, "GlobalSize", ctypes.c_size_t, p),
                (k, "GlobalFree", p, p)):
            call = getattr(lib, name)
            call.restype, call.argtypes = result, takes
        self._private = [u.RegisterClipboardFormatW(n) for n in PRIVATE]
        self._history = u.RegisterClipboardFormatW(HISTORY)
        self._lock = threading.Lock()

    def _open(self, window=None):
        for _ in range(20):          # another program may have it open for a moment
            if self._u.OpenClipboard(window):
                return
            time.sleep(.02)
        raise ClipError("Another program is using the PC's clipboard. Try again.")

    def _bytes(self, kind):
        data = self._u.GetClipboardData(kind)
        at = data and self._k.GlobalLock(data)
        if not at:
            return None
        try:
            return self._c.string_at(at, min(self._k.GlobalSize(data), MOST + 2))
        finally:
            self._k.GlobalUnlock(data)

    def read(self):
        with self._lock:
            self._open()
            try:
                if any(self._u.IsClipboardFormatAvailable(f) for f in self._private) or (
                        self._u.IsClipboardFormatAvailable(self._history) and not any((self._bytes(self._history) or b"\0")[:4])):
                    raise ClipError("A password manager marked this as private, so it stays on the PC.")
                raw = self._bytes(_TEXT) if self._u.IsClipboardFormatAvailable(_TEXT) else None
            finally:
                self._u.CloseClipboard()
        text = (raw or b"")[:len(raw or b"") // 2 * 2].decode("utf-16-le", "replace").split("\0")[0]
        if not text:
            raise ClipError("There is no text on the PC's clipboard.")
        cut = len(raw) > MOST and len(text.encode("utf-16-le", "replace")) >= len(raw) // 2 * 2   # no end mark seen
        text = text.replace("\r\n", "\n")
        if cut or len(text) > LONGEST:
            raise ClipError("The text on the PC's clipboard is too long to send.")
        return text

    def write(self, text):
        if "\0" in text:
            raise ClipError("This text has a character that Windows cannot keep.")
        data = (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le")
        with self._lock:
            # Windows wants a window as the owner. This one is never shown.
            window = self._u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, -3, None, None, None)   # -3: only for messages
            memory = None
            if not window:       # without an owner Windows would empty the clipboard and then refuse the text
                raise ClipError("Windows could not take the text.")
            try:
                self._open(window)
                try:
                    memory = self._k.GlobalAlloc(_MOVEABLE, len(data))
                    at = memory and self._k.GlobalLock(memory)
                    if not at:
                        raise ClipError("Windows could not take the text.")
                    self._c.memmove(at, data, len(data))
                    self._k.GlobalUnlock(memory)
                    if not self._u.EmptyClipboard() or not self._u.SetClipboardData(_TEXT, memory):
                        raise ClipError("Windows could not take the text.")
                    memory = None            # Windows owns it now
                finally:
                    self._u.CloseClipboard()
            finally:
                if memory:
                    self._k.GlobalFree(memory)
                self._u.DestroyWindow(window)
