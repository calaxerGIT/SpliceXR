"""Typing for an already authorized viewer. Never include input in a diagnostic."""
import ntpath
import sys
import threading
import unicodedata

from .mouse import WindowsPointer

KEYS = {"Enter": 13, "Backspace": 8, "Tab": 9, "Escape": 27,
        "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40}
LIMIT = 2000
_PARTIAL = "Some text may already have been typed. Check the PC before retrying."
_LOCK = threading.Lock()
_DESKTOP = "PC locked, security prompt open or desktop unavailable."
_FOCUS = "The selected window is no longer in front."
_BLOCKED = "Windows refused input. Check the PC before retrying."


class _Windows(WindowsPointer):
    def __init__(self):
        super().__init__()
        u, w, c = self._user, self._wintypes, self._c
        u.OpenInputDesktop.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        u.OpenInputDesktop.restype = w.HANDLE
        u.GetUserObjectInformationW.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
        u.CloseDesktop.argtypes = [w.HANDLE]
        u.GetAsyncKeyState.restype = c.c_short
        self._kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]

    def _default_desktop(self):
        u, w, c = self._user, self._wintypes, self._c
        desktop = u.OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS
        if not desktop:
            return False
        try:
            name, size = c.create_unicode_buffer(256), w.DWORD()
            return (u.GetUserObjectInformationW(desktop, 2, name, c.sizeof(name), c.byref(size))
                    and name.value.lower() == "default")
        finally:
            u.CloseDesktop(desktop)

    def _check(self, window):
        u, k, w, c = self._user, self._kernel, self._wintypes, self._c
        if not self._default_desktop():
            return _DESKTOP
        if u.GetForegroundWindow() != window:
            return _FOCUS
        pid = w.DWORD()
        if not u.GetWindowThreadProcessId(window, c.byref(pid)):
            return _FOCUS
        process = k.OpenProcess(0x1000, False, pid.value)
        if not process:
            return "Cannot verify window permissions."
        try:
            # Recheck even if the sender itself runs elevated. Do not cache PIDs.
            elevated = self._elevated(process)
            if elevated is None:
                return "Cannot verify window permissions."
            if elevated:
                return "Administrator or protected window."
            path = c.create_unicode_buffer(32768)
            size = w.DWORD(len(path))
            if not k.QueryFullProcessImageNameW(process, 0, path, c.byref(size)):
                return "Cannot identify window."
            if ntpath.basename(path.value).lower() in (
                    "consent.exe", "lockapp.exe", "logonui.exe", "credentialuibroker.exe", "winlogon.exe"):
                return _DESKTOP
        finally:
            k.CloseHandle(process)
        if any(u.GetAsyncKeyState(key) & 0x8000 for key in (16, 17, 18, 91, 92)):
            return "Release Shift, Ctrl, Alt and Windows keys first."

    def send(self, window, units, key):
        events = (self._input * (2 * len(units)))()
        flags = 1 if 37 <= key <= 40 else 0  # extended arrows
        if not key:
            flags = 4  # KEYEVENTF_UNICODE
        for i, event in enumerate(events):
            event.type = 1
            event.ki.key = key
            event.ki.scan = units[i // 2]
            event.ki.flags = flags | (2 if i % 2 else 0)
        why = self._check(window)
        if why:
            return why
        if self._user.GetForegroundWindow() != window:
            return _FOCUS
        size = self._c.sizeof(self._input)
        accepted = self._user.SendInput(len(events), events, size)
        if accepted != len(events):
            if accepted % 2:
                # Only the down half of the last pair was accepted.
                self._user.SendInput(1, self._c.byref(events[accepted]), size)
            return _BLOCKED
        return True


def _units(chunk):
    data = chunk.encode("utf-16-le")
    return [lo + (hi << 8) for lo, hi in zip(data[::2], data[1::2])]


class Keyboard:
    """Return True on acceptance, otherwise a fixed reason. Never retry a partial send."""

    def __init__(self, backend=None):
        self._backend = backend

    def text(self, window, text, *, keep_lines=False):
        if type(text) is not str or type(keep_lines) is not bool:
            return "Invalid text request."
        if len(text) > LIMIT:
            return "Use at most 2,000 characters."
        chars = []
        for ch in text.replace("\r\n", "\n"):
            if ch in "\r\n\x85\u2028\u2029":
                chars.append("\r" if keep_lines else " ")
            elif "\u202a" <= ch <= "\u202e" or "\u2066" <= ch <= "\u2069" \
                    or ch in "\u200b\u2060\ufeff\u200e\u200f\u061c\u00ad" or "\U000e0000" <= ch <= "\U000e007f":
                # Unicode tag sequences (including subdivision flags) lose their tags.
                continue
            elif unicodedata.category(ch) == "Cs":
                return "Invalid Unicode."
            elif unicodedata.category(ch) != "Cc":
                chars.append(ch)
        clean = "".join(chars)
        if not clean:
            return "Nothing to type."
        return self._send(window, clean, 0)

    def key(self, window, name):
        if type(name) is not str or name not in KEYS:
            return "Unknown key."
        return self._send(window, "", KEYS[name])

    def _send(self, window, text, key):
        if type(window) is not int or window <= 0:
            return "Select a window first."
        sent = False
        with _LOCK:
            try:
                if self._backend is None:
                    if sys.platform != "win32":
                        return "Typing works on Windows only."
                    self._backend = _Windows()
                if key:
                    return self._backend.send(window, [0], key)
                for offset in range(0, len(text), 32):
                    result = self._backend.send(window, _units(text[offset:offset + 32]), 0)
                    if result is not True:
                        return _PARTIAL + " " + result if sent else result
                    sent = True
                return True
            except Exception:
                return _PARTIAL if sent else _BLOCKED
