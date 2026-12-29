"""Private typing route. No body, exception or target goes through the mouse log."""
import ctypes
import json
import secrets
import sys
import time

from .keyboard import Keyboard, _Windows

ROUTES = ("/typing-target", "/type")
LEASE = 10       # seconds a chosen window stays chosen without word from the open panel, which asks every 1.5 s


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
        self.until = self.last = 0      # when the choice runs out, and the number of the newest request to type
        self.recent = []

    def act(self, srv, path, data):
        now = time.monotonic()
        self.recent = [t for t in self.recent if now - t < 1]
        if now >= self.until:
            self.token = None
        if path == "/typing-target" and set(data) == {"target", "close"}:     # never held up by the rate limit
            if data["close"] is not True or type(data["target"]) is not str:
                raise ValueError
            if data["target"] == self.token:       # an old panel cannot close a newer one
                self.token = None
            return 200, {}
        if len(self.recent) >= 10:
            return 429, {"why": "Slow down."}
        self.recent.append(now)
        if path == "/typing-target" and not data:
            self.token = None
            self.card = self.target.bind(srv.apps)
            self.token, self.last = secrets.token_urlsafe(24), 0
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
            self.until = time.monotonic() + LEASE
            return 200, {"target": self.token, "title": card["title"]}
        what = set(data) - {"target", "n"}
        if len(data) != 3 or type(data.get("n")) is not int or what not in ({"text"}, {"key"}) or type(data[what.pop()]) is not str:
            raise ValueError
        # Each request has a higher number than the one before. One that comes twice, or late, types nothing.
        if not self.last < data["n"] <= 2**31:
            return 409, {"why": "This was already sent, or came too late."}
        self.last = data["n"]
        result = self.keyboard.text(window, data["text"]) if "text" in data else self.keyboard.key(window, data["key"])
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
