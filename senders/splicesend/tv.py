"""A TV that shows this PC's screens, and the pairing that lets it.

Three doors, all closed unless the owner starts phone.py with --tv or --tv-network:

* This PC only (127.0.0.1): the page where the owner types a TV's code, removes TVs, and can open the TV view.
* The home network, only with --tv-network: a TV that has been paired can look. Nothing on this door can
  move the mouse, start a program, approve a TV or change what is shown. It is plain HTTP, NOT encrypted.
* The owner's phone, through the phone page's existing Tailscale link and its checks: the hand points.
"""
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOCAL_PORT, NETWORK_PORT = 8770, 8769
HOME = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
COOKIE = "splice_tv"
SHARED = "const HAND=", "/* wrist-player */"      # the part of the phone page that judges hands


def home_address(address):
    """An IPv4 address of a private network. Tailscale's 100.64.0.0/10 and public ones do not count."""
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return any(ip in n for n in HOME)


def same_home(client, own):
    """The same private /24, which is what home routers hand out."""
    return home_address(client) and home_address(own) and \
        ipaddress.ip_address(client) in ipaddress.ip_network(own + "/24", strict=False)


def category(address, run=subprocess.run, platform=sys.platform):
    """What Windows calls the network of this address: "Private", "Public", ... or None when it does not say."""
    if not platform.startswith("win"):
        return None
    ask = f"(Get-NetConnectionProfile -InterfaceIndex (Get-NetIPAddress -IPAddress '{ipaddress.IPv4Address(address)}').InterfaceIndex).NetworkCategory"
    try:
        return run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ask], capture_output=True, timeout=15, check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("ascii", "replace").strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def find_address(kind=category):
    """This PC's address on the network its default route uses, or None. Sends nothing. A network that Windows
    treats as public, such as a cafe's, does not count."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            found = s.getsockname()[0]
        except OSError:
            return None
    return found if home_address(found) and kind(found) != "Public" else None


class Pairing:
    """Codes that a TV shows and the owner types on the PC, and the TVs that were let in.

    The code never lets anybody in by itself: it only names the TV the owner is looking at. What the TV keeps is
    a long random key, of which this PC stores a hash. The key works only from the address it was given to."""
    LIFE, WAITING, WRONG, PAUSE, TVS, DAYS = 120, 3, 5, 60, 4, 30

    def __init__(self, path=None, clock=time.time):
        self._path, self._clock, self._lock = path and Path(path), clock, threading.Lock()
        self._asking, self._starts, self._wrong, self._paused = {}, [], 0, 0
        self._tvs, latest = {}, clock() + self.DAYS * 86400
        try:
            for t in json.loads(self._path.read_text(encoding="utf-8")) if self._path else []:
                if re.fullmatch("[0-9a-f]{8}", t["id"]) and re.fullmatch("[0-9a-f]{64}", t["key"]) and \
                        type(t["address"]) is str and home_address(t["address"]) and type(t["until"]) in (int, float) and \
                        t["until"] <= latest and len(self._tvs) < self.TVS:
                    self._tvs[t["id"]] = {k: t[k] for k in ("id", "key", "address", "until")}
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self._tvs = {}      # a broken file lets nobody in

    def _save(self):
        """False if the file could not be written. It then no longer lets anybody in after a restart, if that can be helped."""
        if not self._path:
            return True
        fresh = self._path.with_suffix(".new")
        try:
            fresh.write_text(json.dumps(list(self._tvs.values())), encoding="utf-8")
            fresh.replace(self._path)
            return True
        except OSError:
            try:
                self._path.unlink(missing_ok=True)
            except OSError:
                return False
            return True

    def _tidy(self):
        now = self._clock()
        self._asking = {k: a for k, a in self._asking.items() if now < a["until"]}
        self._starts = [s for s in self._starts if now - s[0] < 600]
        self._tvs = {k: t for k, t in self._tvs.items() if now < t["until"]}
        return now

    def start(self, address):
        """(secret, code) for a TV that wants in, or None when there are too many."""
        with self._lock:
            now = self._tidy()
            self._asking = {k: a for k, a in self._asking.items() if a["address"] != address}   # one per device
            if len(self._asking) >= self.WAITING or len(self._starts) >= 40 or \
                    sum(a == address for _, a in self._starts) >= 12:
                return None
            used = {a["code"] for a in self._asking.values()}
            code = next(c for c in iter(lambda: f"{secrets.randbelow(10**6):06}", None) if c not in used)
            secret = secrets.token_urlsafe(32)
            self._starts.append((now, address))
            self._asking[secret] = dict(code=code, address=address, until=now + self.LIFE, yes=False)
            return secret, code

    def approve(self, code):
        """The owner typed this on the PC. "yes", "wrong", "paused" or "full"."""
        with self._lock:
            now = self._tidy()
            if now < self._paused:
                return "paused"
            if type(code) is str and re.fullmatch("[0-9]{6}", code):
                for a in self._asking.values():
                    if not a["yes"] and hmac.compare_digest(a["code"].encode(), code.encode()):
                        if len(self._tvs) >= self.TVS:
                            return "full"
                        a["yes"], self._wrong = True, 0
                        return "yes"
            self._wrong += 1
            if self._wrong >= self.WRONG:   # every code on show is spent, so guesses never add up
                self._wrong, self._paused, self._asking = 0, now + self.PAUSE, {}
                return "paused"
            return "wrong"

    def collect(self, secret, address):
        """The TV asks how it went: "waiting", None when its code is over, or its key, once."""
        with self._lock:
            now = self._tidy()
            a = self._asking.get(secret) if type(secret) is str else None
            if not a or a["address"] != address:
                return None
            if not a["yes"]:
                return "waiting"
            del self._asking[secret]
            if len(self._tvs) >= self.TVS:
                return None
            key, name = secrets.token_urlsafe(32), secrets.token_hex(4)
            self._tvs[name] = dict(id=name, key=hashlib.sha256(key.encode()).hexdigest(), address=address,
                                   until=now + self.DAYS * 86400)
            self._save()
            return key

    def check(self, key, address):
        """The id of the TV this key belongs to, or None."""
        if type(key) is not str or not 20 < len(key) < 100:
            return None
        found, given = None, hashlib.sha256(key.encode()).hexdigest()
        with self._lock:
            now = self._clock()
            for t in self._tvs.values():
                if hmac.compare_digest(t["key"], given) and t["address"] == address and now < t["until"]:
                    found = t["id"]
        return found

    def known(self, address):
        """Whether a TV was let in at this address. Only for sharing out connections, never for letting in."""
        with self._lock:
            return any(t["address"] == address for t in self._tvs.values())

    def remove(self, name):
        """Stops the TV at once. "unsaved" if it could come back after a restart, because the file cannot be changed."""
        with self._lock:
            if type(name) is not str or not self._tvs.pop(name, None):
                return "gone"
            return "removed" if self._save() else "unsaved"

    def listing(self):
        with self._lock:
            now = self._tidy()
            return dict(waiting=sum(not a["yes"] for a in self._asking.values()), paused=max(0, round(self._paused - now)),
                        tvs=[dict(id=t["id"], address=t["address"], days=round((t["until"] - now) / 86400))
                             for t in self._tvs.values()])


class Doors(ThreadingHTTPServer):
    """At most so many connections at once, few of them for devices that were not let in, and none that takes long
    to ask its question. So a stranger cannot use up the PC, or keep a paired TV out."""
    daemon_threads, allow_reuse_address = True, False
    MOST, EACH, STRANGERS, SLOW = 40, 10, 12, 20

    def __init__(self, *args):
        super().__init__(*args)
        self._open, self._open_lock = {}, threading.Lock()

    def process_request(self, request, client):
        known = self.tv.pairing.known(client[0])
        with self._open_lock:
            here = list(self._open.values())
            full = len(here) >= self.MOST or sum(c["at"] == client[0] for c in here) >= self.EACH or \
                not known and sum(not c["known"] for c in here) >= self.STRANGERS
            if not full:
                self._open[request] = dict(at=client[0], known=known, asking=time.monotonic())
        if full:
            return self.shutdown_request(request)
        super().process_request(request, client)

    def shutdown_request(self, request):
        with self._open_lock:
            self._open.pop(request, None)
        super().shutdown_request(request)

    def asking(self, request, since):
        """since: when this connection began to wait for a question, or None while it is being answered."""
        with self._open_lock:
            if request in self._open:
                self._open[request]["asking"] = since

    def service_actions(self):
        now = time.monotonic()
        with self._open_lock:       # one that sends a letter now and then would never time out by itself
            for request, c in self._open.items():
                if c["asking"] and now - c["asking"] > self.SLOW:
                    try:
                        request.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

    def handle_error(self, request, client):
        pass    # a TV that went away in the middle of a picture


class View(BaseHTTPRequestHandler):
    """What both doors share: looking at the TV view."""
    protocol_version, timeout = "HTTP/1.1", 20
    server_version, sys_version = "Splice", ""

    def log_message(self, *args):
        pass

    def handle_one_request(self):
        self.server.asking(self.connection, time.monotonic())
        super().handle_one_request()

    def send_error(self, code, *args):      # Python's own error page says more than a stranger needs
        self.close_connection = True
        self.answer(status=code)

    def viewer(self):
        """A name for whoever is looking, or None."""
        return None

    def answer(self, data=b"", status=200, mime="application/json", **headers):
        self.server.asking(self.connection, None)
        self.send_response(status)
        if self.close_connection:
            headers["Connection"] = "close"
        for k, v in {"Content-Type": mime, "Content-Length": str(len(data)), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                     "Cross-Origin-Resource-Policy": "same-origin",
                     "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                     "img-src blob: 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                     **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            self.send_header(k, str(v))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            self.close_connection = True

    def page(self, name, **words):
        try:
            text = (self.server.tv.room_files / name).read_text(encoding="utf-8")
        except OSError:
            return self.answer(status=404)
        for k, v in words.items():
            text = text.replace(f'"{k}"', json.dumps(v))
        self.answer(text.encode(), mime="text/html; charset=utf-8")

    def body(self, most=256):
        """The request's JSON object. Raises ValueError."""
        size = int(self.headers.get("Content-Length") or "")
        if not 0 < size <= most:
            raise ValueError
        found = json.loads(self.rfile.read(size))
        if type(found) is not dict:
            raise ValueError
        return found

    def look(self, who):
        """The TV view's own addresses. True if this was one. The header is one that another web page cannot send."""
        room = self.server.tv.room
        if self.path.startswith("/tv/") and self.headers.get("X-Splice-TV") != "1":
            self.answer(status=403)
            return True
        state = re.fullmatch(r"/tv/state\?v=(\d{1,12})", self.path)
        if state:
            data = room.state(int(state[1]), 1.0)
        else:
            frame = re.fullmatch(r"/tv/frame/(\d{1,2})\?n=(\d{1,16})", self.path)
            if not frame:
                return False
            data = room.picture(who, int(frame[1]), int(frame[2]))
        if self.viewer() != who:    # removed while it waited
            self.answer(status=403)
        elif state:
            self.answer(data)
        elif data is None:
            self.answer(status=204)
        else:
            self.answer(data[1], mime="image/jpeg", Frame=data[0])
        return True

    def do_POST(self):
        self.close_connection = True
        self.answer(status=403)


class Network(View):
    """The home network's door. It looks, and never touches."""

    def here(self):
        own = self.server.server_address
        return same_home(self.client_address[0], self.server.own) and \
            self.headers.get_all("Host", []) == [f"{self.server.own}:{own[1]}"]

    def viewer(self):
        found = re.findall(rf"(?:^|;\s*){COOKIE}=([A-Za-z0-9_-]+)", self.headers.get("Cookie", ""))
        return self.server.tv.pairing.check(found[0], self.client_address[0]) if len(found) == 1 else None

    def do_GET(self):
        if not self.here():
            self.close_connection = True
            return self.answer(status=403)
        who = self.viewer()
        if self.path == "/":
            return self.page("tv.html" if who else "tv-pair.html")
        if not who:
            return self.answer(status=403)
        self.look(who) or self.answer(status=404)

    def do_POST(self):
        """Only a TV asking to be let in. The header keeps other web pages from asking in its place."""
        pairing = self.server.tv.pairing
        if not self.here() or self.headers.get("X-Splice-TV") != "1" or self.path not in ("/pair", "/paired"):
            return super().do_POST()
        try:
            asked = self.body()
        except (ValueError, OSError):
            self.close_connection = True
            return self.answer(status=400)
        address = self.client_address[0]
        if self.path == "/pair":
            got = pairing.start(address)
            return self.answer(json.dumps(dict(secret=got[0], code=got[1], seconds=pairing.LIFE)).encode()) if got \
                else self.answer(status=429)
        got = pairing.collect(asked.get("secret"), address)
        if got in (None, "waiting"):
            return self.answer(json.dumps({"state": got or "over"}).encode())
        self.answer(b'{"state":"yes"}', Set_Cookie=f"{COOKIE}={got}; Path=/; Max-Age={pairing.DAYS * 86400}; HttpOnly; SameSite=Strict")


class Local(View):
    """This PC's own page. The owner approves and removes TVs here, and nowhere else."""

    def here(self):
        name, _, port = (self.headers.get_all("Host", []) or [""])[0].partition(":")
        return self.client_address[0] == "127.0.0.1" and len(self.headers.get_all("Host", [])) == 1 and \
            name in ("127.0.0.1", "localhost") and port == str(self.server.server_address[1])

    def viewer(self):
        return "this-pc" if self.here() else None

    def do_GET(self):
        if not self.here():
            self.close_connection = True
            return self.answer(status=403)
        if self.path == "/":
            return self.page("tv-approve.html", SPLICE_TOKEN=self.server.token, SPLICE_ADDRESS=self.server.tv.address)
        if self.path == "/tv":
            return self.page("tv.html")
        self.look("this-pc") or self.answer(status=404)

    def do_POST(self):
        tv = self.server.tv
        if not self.here() or self.headers.get_all("Origin", []) != [f"http://{self.headers['Host']}"] or \
                not hmac.compare_digest(self.headers.get("X-Splice-Local", "").encode(), self.server.token.encode()):
            return super().do_POST()
        try:
            asked = self.body()
        except (ValueError, OSError):
            self.close_connection = True
            return self.answer(status=400)
        said = {}
        if self.path == "/approve":
            said["said"] = tv.pairing.approve(asked.get("code"))
        elif self.path == "/remove":
            said["said"] = tv.pairing.remove(asked.get("id"))
            tv.room.wake()
        elif self.path == "/dark" and type(asked.get("on")) is bool:
            tv.room.darken(asked["on"])
        elif self.path != "/list":
            return self.answer(status=404)
        self.answer(json.dumps(dict(tv.pairing.listing(), dark=tv.room.dark, **said)).encode())


class TV:
    """Everything the TV mode needs, for phone.py to hold on to."""

    def __init__(self, room, room_files, store=None, size=None):
        self.room, self.room_files, self.size = room, Path(room_files), size or (lambda: [])
        self.pairing, self.address, self._servers = Pairing(store), None, []
        if store:
            room.keep(Path(store).with_suffix(".dark"))

    def _open(self, server):
        server.tv = self
        self._servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def open_local(self, port=LOCAL_PORT):
        server = Doors(("127.0.0.1", port), Local)
        server.token = secrets.token_urlsafe(24)
        return self._open(server)

    def open_network(self, own, port=NETWORK_PORT, bind=None):
        """bind is for tests only. Anywhere else it is the address itself, never every address."""
        if not home_address(own):
            raise ValueError("not a home network address")
        server = Doors((bind or own, port), Network)
        server.own = own
        self.address = f"http://{own}:{server.server_address[1]}/"
        return self._open(server)

    def close(self):
        self.room.close()
        for s in self._servers:
            s.shutdown()
            s.server_close()

    # The phone's side. h is phone.py's own handler, which has already checked the owner's Tailscale login.
    def get(self, h):
        """Answer the camera page's addresses. True if this was one."""
        if h.path in ("/camera", "/tv-setup.js") and not all((self.room_files / n).is_file() for n in ("camera.html", "tv-setup.js")):
            h.reply(status=404)
        elif h.path == "/camera":
            page = (self.room_files / "camera.html").read_text(encoding="utf-8")
            hands = (self.room_files / "index.html").read_text(encoding="utf-8")
            start = hands.index(SHARED[0])
            page = page.replace("/* shared-hands */", hands[start:hands.index(SHARED[1], start)])
            page = page.replace('"SPLICE_TOKEN"', json.dumps(h.server.token if h.server.mouse else None))
            h.reply(page.encode(), 200, "text/html; charset=utf-8")
        elif h.path == "/tv-setup.js":
            h.reply((self.room_files / "tv-setup.js").read_bytes(), 200, "text/javascript")
        else:
            return False
        return True

    def post(self, h):
        """Hand points and setup. The same demands as /mouse, because a pinch here becomes a click."""
        s = h.server
        if not h.allowed() or not s.mouse or not s.origin or \
                [o.lower().rstrip("/") for o in h.headers.get_all("Origin", [])] != [s.origin.lower()] or \
                len(h.headers.get_all("X-Splice-Control", [])) != 1 or \
                not hmac.compare_digest(h.headers["X-Splice-Control"].encode(), s.token.encode()):
            return h.reply(status=403)
        try:
            size = int(h.headers["Content-Length"])
            if not 0 < size <= 512:
                raise ValueError
            e = json.loads(h.rfile.read(size))
            if type(e) is not dict:
                raise ValueError
            if h.path == "/tv/camera" and e == {"open": True}:
                out = self.room.camera()
            elif h.path == "/tv/hands":
                out = self.room.hands(e)
            elif h.path == "/tv/setup":
                out = self.room.setup(e)
            elif h.path == "/tv/size" and e == {"get": True}:
                out = {"tvs": self.size()}
            elif h.path == "/tv/dark" and set(e) == {"on"} and type(e["on"]) is bool:
                self.room.darken(e["on"])
                out = {}
            else:
                return h.reply(status=404)
        except (ValueError, KeyError, TypeError):
            return h.reply(status=400)
        h.reply(json.dumps(out).encode(), 200 if out is not None else 409)
