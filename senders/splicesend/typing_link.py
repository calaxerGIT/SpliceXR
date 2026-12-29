"""Private typing route. No body, exception or target goes through the mouse log."""
import ctypes
import json
import secrets
import sys
import time

from .keyboard import Keyboard, _Windows

ROUTES = ("/typing-target", "/type")


def ask():
    if not sys.stdin.isatty():
        return False
    try:
        return input("Allow typing into the PC this session? Type typing, or Enter for no: ").strip() == "typing"
    except EOFError:
        return False


class Target(_Windows):
    """A window property disappears on destruction, even when HWND and PID are reused."""

    def __init__(self):
        super().__init__()
        w, u = self._wintypes, self._user
        u.GetPropW.argtypes = u.RemovePropW.argtypes = [w.HWND, w.LPCWSTR]
        u.GetPropW.restype = u.RemovePropW.restype = w.HANDLE
        u.SetPropW.argtypes = [w.HWND, w.LPCWSTR, w.HANDLE]
        self.name = "SpliceTyping-" + secrets.token_hex(12)
        self.mark = self.window = None

    def bind(self, apps):
        if self.window:
            self._user.RemovePropW(self.window, self.name)
        self.window = hwnd = self._user.GetForegroundWindow()
        if not hwnd or self._check(hwnd):
            raise ValueError
        self.mark = secrets.randbelow(0x7ffffffe) + 1
        if not self._user.SetPropW(hwnd, self.name, self.mark):
            raise ValueError
        return next(card["id"] for card in apps.listing() if apps.key(card["id"])[0] == hwnd)

    def valid(self, hwnd):
        return (hwnd == self.window == self._user.GetForegroundWindow()
                and self._user.GetPropW(hwnd, self.name) == self.mark)

    def send(self, window, units, key):
        if not self.valid(window):
            return "Window changed."
        return super().send(window, units, key)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


class Typing:
    def __init__(self, target=None):
        self.target = target or Target()
        self.keyboard = Keyboard(self.target)
        self.token = self.card = None
        self.recent = []

    def act(self, srv, path, data):
        now = time.monotonic()
        self.recent = [t for t in self.recent if now - t < 1]
        if len(self.recent) >= 10:
            return 429, {"why": "Slow down."}
        self.recent.append(now)
        if path == "/typing-target" and not data:
            self.token = None
            self.card = self.target.bind(srv.apps)
            self.token = secrets.token_urlsafe(24)
        elif type(data.get("target")) is not str or data["target"] != self.token:
            return 409, {"why": "Choose the window again."}
        try:
            window, card = srv.apps.resolve(self.card)
            if not self.target.valid(window):
                raise ValueError
        except Exception:
            self.token = None
            return 409, {"why": "Window changed."}
        if path == "/typing-target":
            if set(data) - {"target"}:
                raise ValueError
            return 200, {"target": self.token, "title": card["title"]}
        if set(data) == {"target", "text"} and type(data["text"]) is str:
            result = self.keyboard.text(window, data["text"])
        elif set(data) == {"target", "key"} and type(data["key"]) is str:
            result = self.keyboard.key(window, data["key"])
        else:
            raise ValueError
        return (200, {"ok": True}) if result is True else (422, {"why": result})


def handle(request):
    srv, h = request.server, request.headers
    request.close_connection = True
    denied = b'{"why":"Typing unavailable."}'
    if (not request.allowed() or not srv.typing or not srv.mouse or srv.mouse.admin or not srv.origin
            or len(h.get_all("Origin", [])) != 1 or h["Origin"].lower() != srv.origin.lower()
            or len(h.get_all("X-Splice-Control", [])) != 1
            or not secrets.compare_digest(h["X-Splice-Control"].encode(), srv.token.encode())):
        return request.reply(denied, 403)
    try:
        limit = 32768 if request.path == "/type" else 512
        if ("Transfer-Encoding" in h or len(h.get_all("Content-Length", [])) != 1
                or len(h.get_all("Content-Type", [])) != 1 or h.get_content_type() != "application/json"
                or not h["Content-Length"].isascii() or not h["Content-Length"].isdigit()
                or not 0 < int(h["Content-Length"]) <= limit):
            raise ValueError
        request.connection.settimeout(5)
        size = int(h["Content-Length"])
        body = request.rfile.read(size)
        if len(body) != size:
            raise ValueError
        data = json.loads(body.decode(), object_pairs_hook=unique)
        if type(data) is not dict:
            raise ValueError
        with srv.input_lock:
            if not srv.typing or not srv.mouse or srv.mouse.admin:
                return request.reply(denied, 403)
            status, body = srv.typing.act(srv, request.path, data)
    except Exception:
        status, body = 400, {"why": "Cannot use this request or window."}
    return request.reply(json.dumps(body).encode(), status)
