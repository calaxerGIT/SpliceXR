"""Stand-ins for the TV mode's tests: a PC with three monitors, some program windows, a TV on the home network and the
owner's phone. The pairing, the doors, the room, the phone server, the mouse logic and the pull-out feature are the real ones."""
import http.client
import io
import json
import threading
import time
from contextlib import contextmanager

from PIL import Image, ImageDraw, ImageFont

import phone
from server import Desk
from splicesend.apps import Apps, shortcut
from splicesend.monitors import Monitor
from splicesend.mouse import Mouse
from splicesend.popout import Popouts
from splicesend.tv import TV
from splicesend.tvroom import Hides, Room

PC, TELLY, OTHER = "192.168.7.2", "192.168.7.50", "192.168.7.66"     # made up
LOGIN, ORIGIN = "me@example.com", "https://my.pc"
SCREENS = [Monitor(f"m{i}", f"M{i}", i * 1920, 0, 1920, 1080, i == 0) for i in range(3)]


def jpeg(picture):
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=80)
    return out.getvalue()


def screen(i, n=0, size=(1280, 720)):
    """A picture of a made-up monitor that changes with n."""
    p = Image.new("RGB", size, ("#2d5f8a", "#6b4a86", "#8a5a2d")[i % 3])
    d = ImageDraw.Draw(p)
    d.rectangle((0, size[1] - 50, size[0], size[1]), "#10141c")
    d.rectangle((90, 80, size[0] - 260, size[1] - 130), "#f4f5f8")
    d.text((130, 110), f"Made-up PC {i + 1}, picture {n}", "#20242c", ImageFont.load_default(44))
    for k in range(8):
        d.rectangle((130, 200 + k * 34, 130 + (n * 13 + k * 97) % 640 + 120, 214 + k * 34), "#aab2c2")
    return p


def receiver(size=(900, 700), phone=(300, 640), bright=True, bar=True):
    """The window of a program that shows an iPhone: a light title bar, black, and the phone's picture in the middle."""
    p = Image.new("RGB", size, "#000")
    d = ImageDraw.Draw(p)
    if bar:
        d.rectangle((0, 0, size[0], 30), "#eee")
    left, top = (size[0] - phone[0]) // 2, 30 + (size[1] - 30 - phone[1]) // 2
    if bright:
        d.rectangle((left, top, left + phone[0] - 1, top + phone[1] - 1), "#d8e4f0")
    d.rectangle((left + 40, top + 90, left + phone[0] - 40, top + 200), "#5570a0")
    return p


class Pointer:
    """Windows' side of the mouse."""
    admin = False

    def __init__(self):
        self.log, self.held, self.accept, self.above = [], False, True, False

    def refused(self, x, y):
        return self.above

    keys_refused = lambda self: self.above

    def keys(self, *presses):
        return True

    def nudge(self):
        return True

    def move(self, x, y):
        self.log.append(("move", x, y))
        return self.accept

    def button(self, down, right=False):
        self.log.append(("right" if right else "left", down))
        if not right:
            self.held = down
        return True

    def wheel(self, dx, dy):
        self.log.append(("wheel", dx, dy))
        return True

    def buttons(self):
        return [e for e in self.log if e[0] in ("left", "right")]


class Desktop:
    """Windows' side of the app list. windows: {hwnd: dict(title, program, picture)}."""

    def __init__(self, windows=None):
        self.open, self.paths = dict(windows or {}), {}

    def windows(self):
        return list(self.open)

    def describe(self, hwnd, screens):
        w = self.open.get(hwnd)
        if not w:
            return None
        group, browser = shortcut(w["program"], w["title"])
        icon = None if w.get("silent") else f"icon{hwnd}"
        if icon:
            self.paths[icon] = "C:\\Program Files\\Some\\" + w["program"]
        return (hwnd, hwnd * 10), dict(icon=icon, group=group, browser=browser, title=w["title"], slot=0,
                                       minimized=w.get("minimized", False), bounds=[0, 0, 1, 1])

    def activate(self, hwnd, nudge=None):
        return True


class Window:
    """Stands in for popout.OneWindow."""

    def __init__(self, desktop, key, label, slot, welcome):
        self.desktop, self.key, self.id, self.label = desktop, key, f"window-{slot}", label

    def thin(self, on):
        return True

    def gone(self):
        return self.key[0] not in self.desktop.open

    def _picture(self):
        return self.desktop.open[self.key[0]]["picture"]

    def monitor(self):
        return None if self.gone() else Monitor(self.id, self.label, 0, 0, *self._picture().size)

    def reach(self, x, y, front):
        return True

    def grab(self):
        p = self._picture()
        return (*p.size, p.convert("RGB").tobytes("raw", "BGRX"))


class House:
    """Everything together. h.paint() must be called now and then, as a sender would, or h.keep_painting()."""

    def __init__(self, room_files=phone.ROOM, store=None, windows=None, control=True, count=3, watch=True, clock=time.monotonic):
        self.desk, self.pointer, self.desktop = Desk(), Pointer(), Desktop(windows)
        screens = {i: m.id for i, m in enumerate(SCREENS[:count])}
        self.mouse = Mouse(screens, lambda: SCREENS, self.pointer) if control else None
        self.apps = Apps(screens, lambda: SCREENS, self.desktop) if control else None
        self.popouts = Popouts(self.apps, self.mouse, window=lambda *a: Window(self.desktop, *a), fps=10) if control else None
        self.mirror, self.count, self.painted, self.halt = phone.Mirror(), count, 0, threading.Event()
        self.paint()
        self.room = Room(self.desk, count, None, self.mouse, self.popouts, self.apps, Hides(self.mirror), clock, watch)
        self.tv = TV(self.room, room_files, store)
        self.srv = phone.phone_server(self.desk, LOGIN, 0, self.mouse, ORIGIN, mirror=self.mirror)
        self.srv.tv, self.srv.apps, self.srv.popouts = self.tv, self.apps, self.popouts
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.local = self.tv.open_local(0)
        self.net = self.tv.open_network(PC, 0, "127.0.0.1")
        self.comes_from = TELLY         # the address the network door believes the next connection has
        real = self.net.get_request

        def arrive():
            sock, (_, port) = real()
            return sock, (self.comes_from, port)
        self.net.get_request = arrive

    def paint(self, only=None):
        self.painted += 1
        for i in range(self.count) if only is None else [only]:
            self.desk.publish(i, jpeg(screen(i, self.painted)))

    def keep_painting(self, every=.15):
        def go():
            while not self.halt.wait(every):
                self.paint()
        threading.Thread(target=go, daemon=True).start()

    def close(self):
        self.halt.set()
        self.room.close()
        if self.popouts:
            self.popouts.stop()

        def doors():            # each takes half a second to notice, and every test has its own
            self.tv.close()
            self.srv.shutdown()
            self.srv.server_close()
        threading.Thread(target=doors, daemon=True).start()

    def ask(self, server, path, body=None, **headers):
        """(status, headers, body) from one of the three doors: "net", "local" or "phone"."""
        srv = {"net": self.net, "local": self.local, "phone": self.srv}[server]
        port = srv.server_address[1]
        base = dict(net={"Host": f"{PC}:{port}", "X-Splice-TV": "1"}, local={
            "Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "X-Splice-TV": "1", "X-Splice-Local": self.local.token},
            phone={"Tailscale-User-Login": LOGIN, "Origin": ORIGIN, "X-Splice-Control": self.srv.token})[server]
        base.update({k.replace("_", "-"): v for k, v in headers.items()})
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            c.request("GET" if body is None else "POST", path, None if body is None else body if type(body) in (str, bytes) else json.dumps(body),
                      {k: v for k, v in base.items() if v is not None})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()

    def pair(self):
        """Let the TV in the way it really happens. Returns its cookie."""
        asked = json.loads(self.ask("net", "/pair", {"tv": 1})[2])
        assert json.loads(self.ask("local", "/approve", {"code": asked["code"]})[2])["said"] == "yes"
        return self.ask("net", "/paired", {"secret": asked["secret"]})[1]["Set-Cookie"].split(";")[0]


class Camera:
    """The phone on its stand, as far as the PC can tell: it posts points."""

    def __init__(self, house):
        self.house, self.n = house, 0
        self.id = json.loads(house.ask("phone", "/tv/camera", {"open": True})[2])["id"]

    def post(self, *hands, **more):
        self.n += 1
        return self.house.ask("phone", "/tv/hands", dict(id=self.id, n=self.n, h=[list(h) for h in hands], **more))[0]

    def show(self, *hands, seconds=.1, **more):
        """Keep the hands there for so long, about 25 times a second."""
        until = time.monotonic() + seconds
        while True:
            assert self.post(*hands, **more) == 200
            if time.monotonic() >= until:
                return
            time.sleep(.04)

    def pinch(self, x, y, seconds=.12):
        self.show((x, y, False), seconds=.12)
        self.show((x, y, True), seconds=seconds)
        self.show((x, y, False), seconds=.08)

    def slide(self, start, end, seconds=.5, let_go=True):
        self.show((*start, False), seconds=.12)
        self.show((*start, True), seconds=.32)
        steps = max(2, int(seconds / .04))
        for i in range(1, steps + 1):
            self.show(tuple(a + (b - a) * i / steps for a, b in zip(start, end)) + (True,), seconds=.03)
        if let_go:
            self.show((*end, False), seconds=.08)


@contextmanager
def house(**settings):
    h = House(**settings)
    try:
        yield h
    finally:
        h.close()
