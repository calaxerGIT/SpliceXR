"""Five fake displays. Bind only to loopback. All input stays in memory."""
import argparse, io, json, math, re, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

names = ["PC / 01", "PC / 02", "PC / 03", "Linux", "iPhone"]
colors = ["#66e3cb", "#92acff", "#ffbb77", "#d3a1ff", "#ff93ac"]


class Demand:
    """What all viewers together want to see, per slot. Only hints. Never used to route input."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests, self.until, self.events = {}, {}, {}
        self.sizes, self.busy = {}, {}
        self.resting = {}       # slot: an event for whoever waits for its first picture

    def wakeup(self, slot):
        with self.lock:
            return self.events.setdefault(slot, threading.Event())

    def _wake(self, slot):
        if slot in self.events:
            self.events[slot].set()

    def _selected(self, slot, now):
        return any(s == slot and now < t for (_, s), t in self.until.items())

    def record(self, slot, foreground, viewer=None, size=None):
        """size: the share of the viewer's window that this screen covers, 0 while it is out of sight."""
        with self.lock:
            now = time.monotonic()
            previous = self.requests.get(slot, (-1e9,))[0]
            self.requests[slot] = now, now - previous
            # The largest that any viewer reported lately counts, so that one cannot hide it for another.
            when, was = self.sizes.get(slot, (-1e9, None))
            if size is not None and (now - when > 2 or size >= was):
                self.sizes[slot] = now, size
                if size and was == 0:
                    self._wake(slot)    # it has just come into view
        if foreground:
            self.hold(slot, viewer)

    def hold(self, slot, viewer=None):
        """Somebody watches this screen closely. Video uses this alone, as it asks for no pictures."""
        with self.lock:
            now = time.monotonic()
            if not self._selected(slot, now):
                self._wake(slot)
            # A viewer that names itself has one selected screen, so its previous one makes room at once.
            self.until = {k: t for k, t in self.until.items() if now < t and (viewer is None or k[0] != viewer)}
            self.until[viewer, slot] = now + 1.25  # survives several long polls from another viewer

    def rest(self, slot, unasked):
        """Its sender wants to stop until somebody asks. False if somebody did within so many seconds."""
        with self.lock:
            now = time.monotonic()
            if now - self.requests.get(slot, (-1e9,))[0] < unasked or self._selected(slot, now) or now < self.busy.get(slot, 0):
                return False
            self.resting.setdefault(slot, threading.Event())
            return True

    def risen(self, slot):
        """It sends again, or says why it cannot."""
        with self.lock:
            event = self.resting.pop(slot, None)
        if event:
            event.set()

    def rouse(self, slot, timeout=.8):
        """Wake a sender that rests, and wait for its picture, so that nobody gets none or an old one."""
        with self.lock:
            event = self.resting.get(slot)
            if event:
                self._wake(slot)
        if event:
            event.wait(timeout)

    def get(self, slot, default):
        with self.lock:
            return self.requests.get(slot, default)

    def selected(self, slot):
        with self.lock:
            return self._selected(slot, time.monotonic())

    def size(self, slot):
        """As reported, or a quarter for viewers that do not say."""
        with self.lock:
            when, size = self.sizes.get(slot, (-1e9, .25))
            return size if time.monotonic() - when < 3 else .25

    def touch(self, slot):
        """The mouse was used here from the phone, so its answer is what the owner is waiting for."""
        with self.lock:
            now = time.monotonic()
            if now >= self.busy.get(slot, -1e9):
                self._wake(slot)
            self.busy[slot] = now + .8

    def touched(self, slot=None):
        """Whether this screen, or any, was used a moment ago."""
        with self.lock:
            now = time.monotonic()
            return any(now < t for s, t in self.busy.items() if slot in (None, s))


class Desk:
    def __init__(self):
        self.lock = threading.Lock()
        self.frames = [threading.Condition(self.lock) for _ in names]
        self.focus = None
        self.priority = (None,0)
        self.asked = Demand()
        self.token = ""
        self.screens = [dict(log=[], count=0, text="", scroll=0, point=None,
                             live=None, was_live=False, number=0, taken=0, until=0, generation=0) for _ in names]

    def event(self, i, kind, value=None, token=""):
        with self.lock:
            s = self.screens[i]
            if kind == "drop":
                s["until"] = time.monotonic() + 2
                s["generation"] += 1
                if self.focus == i:
                    self.focus, self.token = None, ""
                return {}
            if s["until"] > time.monotonic() or s["was_live"]:
                return None
            if kind == "focus":
                self.focus, self.token = i, secrets.token_hex(16)
            elif self.focus != i or token != self.token:
                return None
            elif kind == "click":
                x, y = map(float, value.split(","))
                if not (0 <= x <= 1 and 0 <= y <= 1):
                    raise ValueError
                s["point"] = (x, y)
                value = f"{x:.2f}, {y:.2f}"
            elif kind == "type" and isinstance(value, str):
                s["text"] = (s["text"] + value)[-32:]
            elif kind == "backspace":
                s["text"] = s["text"][:-1]
            elif kind == "scroll":
                s["scroll"] += max(-100, min(100, int(value)))
            else:
                raise ValueError
            s["count"] += 1
            s["log"] = (s["log"] + [f'{s["count"]:03}  {kind} {value or ""}'])[-8:]
            return {"token": self.token}

    def publish(self, i, data, taken=None):
        with self.lock:
            if self.focus == i:
                self.focus, self.token = None, ""
            prior = self.screens[i]["live"]
            if not prior or data != prior[1]:
                self.frames[i].notify_all()
                self.screens[i]["version"] = secrets.token_hex(12)
                self.screens[i]["number"] = max(self.screens[i]["number"]+1, int(time.time()*1000))
                self.screens[i]["taken"] = taken or time.monotonic()
            self.screens[i]["was_live"] = True
            self.screens[i]["live"] = (int(time.time()*1000), data)

    def wait_for_frame(self, i, number, timeout):
        with self.frames[i]:
            self.frames[i].wait_for(lambda: self.screens[i]["number"] != number, timeout)

    def snapshot(self, i):
        with self.lock:
            live = self.screens[i]["live"]
            if live and time.time()*1000-live[0] > 1500:
                self.screens[i]["live"] = None
            return dict(self.screens[i], active=self.focus == i)


def render(i, s):
    w, h = (360, 704) if i == 4 else (768, 432)
    im = Image.new("RGB", (w, h), "#101925")
    d = ImageDraw.Draw(im)
    color = colors[i]
    t = time.monotonic()
    def label(x, y, msg, size=20, ink="#ecf1ff"):
        d.text((x,y), msg, fill=ink, font=ImageFont.load_default(size))
    label(24, 17, names[i], 32, color)
    label(w-123, 25, "FOCUSED" if s["active"] else "STANDBY", 19, color)
    base = 260 if i == 4 else 131
    for x in range(24,w-24,11):
        a = 0.55 + .23*math.sin(x*.04+t*3+i)+.19*math.sin(t*5-x*.02)
        d.rounded_rectangle((x,base-int(a*(base-64)),x+6,base),3,color)
    label(24,base+14,"SCROLL  " + str(s["scroll"]),17,color)
    label(w-130,base+14, time.strftime("%H:%M:%S"),18)
    d.rounded_rectangle((20,base+49,w-20,base+99),10,"#213047")
    label(32,base+58,s["text"][-(20 if i==4 else 32):] or "Type here…",23)
    label(24,base+115,"INPUT HISTORY",15,color)
    for k, line in enumerate(reversed(s["log"])):
        label(24,base+141+27*k,line[:29 if i==4 else 55],18)
    if s["point"]:
        x,y = (int(n*f) for n,f in zip((w,h),s["point"]))
        d.ellipse((x-13,y-13,x+13,y+13),outline="white",width=3)
    buf = io.BytesIO()
    im.save(buf,"JPEG",quality=87)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data=b"", status=200, mime="application/json", **headers):
        mode = self.headers.get("X-Five-Quality")
        sizes = {"mobile": (640,55), "economy": (512,50), "swift": (960,60), "preview": (400,45)}
        if mime == "image/jpeg" and mode in sizes:
            edge, quality = sizes[mode]
            with Image.open(io.BytesIO(data)) as picture:
                picture.draft("RGB", (edge,edge))   # skips detail that would be thrown away, so much quicker
                picture.thumbnail((edge,edge))
                out = io.BytesIO()
                picture.convert("RGB").save(out, "JPEG", quality=quality)
                data = out.getvalue()
        self.send_response(status)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Type", mime)
        if status != 304:
            self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k,v in headers.items():
            self.send_header(k, str(v))
        self.end_headers()
        try:
            self.wfile.write(data)
            return True
        except OSError:
            return False

    def local_host(self):
        hosts = self.headers.get_all("Host", [])
        if len(hosts)!=1:
            return False
        name, sep, port = hosts[0].lower().partition(":")
        return name in ("localhost","127.0.0.1","10.0.2.2") and (not sep or port.isdecimal())

    def do_GET(self):
        if not self.local_host():
            return self.reply(status=403)
        if self.path == "/priority":
            with self.server.desk.lock:
                slot, expiry = self.server.desk.priority
            return self.reply(json.dumps({"slot": slot if time.monotonic()<expiry else None}).encode())
        if self.path == "/sender" and self.server.share:
            return self.reply(Path(__file__).with_name("sender.html").read_bytes(),200,"text/html; charset=utf-8")
        if self.path == "/":
            return self.reply(Path(__file__).with_name("index.html").read_bytes(),200,"text/html; charset=utf-8")
        if self.path not in [f"/frame/{i}" for i in range(5)]:
            return self.reply(status=404)
        self.frame(int(self.path[-1]))

    def wanted(self, slot):
        """Remember that somebody looks at this screen, so that the sender need not work for screens nobody sees."""
        quality = self.headers.get("X-Five-Quality")
        viewer, size = self.headers.get("X-Splice-Page") or "", None
        try:
            size = min(1., max(0., float(self.headers.get("X-Splice-Size") or "")))
            size = size if size == size else None
        except ValueError:
            pass
        self.server.desk.asked.record(slot, quality in ("mobile", "economy", "swift", "full"),
                                      viewer if re.fullmatch("[a-z0-9]{6,20}", viewer) else None, size)
        self.server.desk.asked.rouse(slot)

    def frame(self, i):
        self.wanted(i)
        quality = self.headers.get("X-Five-Quality")
        if quality in ("mobile","economy","swift","full"):
            with self.server.desk.lock:
                self.server.desk.priority = (i,time.monotonic()+5)
        s = self.server.desk.snapshot(i)
        if s["until"] > time.monotonic() or (s["was_live"] and not s["live"]):
            return self.reply(status=503)
        if s["live"]:
            stamp, data = s["live"]
            tier = quality if quality in ("preview","mobile","economy","swift") else "full"
            tag = f'"{s["version"]}-{tier}"'
            if self.headers.get("If-None-Match") == tag:
                return self.reply(status=304,ETag=tag,Mode="VIEW")
            return self.reply(data,200,"image/jpeg",Stamp=stamp,Mode="VIEW",ETag=tag,Frame=s["number"])
        stamp = int(time.time()*1000)
        self.reply(render(i,s),200,"image/jpeg",Stamp=stamp,Generation=s["generation"])

    def do_POST(self):
        if not self.local_host():
            return self.reply(status=403)
        self.accept_post()

    def accept_post(self):
        if self.server.share and self.path in [f"/share/{i}" for i in range(5)]:
            if self.headers.get("Origin") != "http://" + self.headers.get("Host",""):
                return self.reply(status=403)
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 2_000_000:
                    raise ValueError
                data = self.rfile.read(size)
                with Image.open(io.BytesIO(data), formats=["JPEG"]) as im:
                    if max(im.size) > 1280:
                        raise ValueError
                    im.verify()
            except (ValueError, TypeError, OSError, Image.DecompressionBombError):
                return self.reply(status=400)
            try:    # when a sender on this PC took it. Anything else than just now is not that clock
                taken = float(self.headers.get("X-Splice-Taken", ""))
                taken = taken if 0 <= time.monotonic()-taken < 5 else None
            except ValueError:
                taken = None
            self.server.desk.publish(int(self.path[-1]),data,taken)
            return self.reply(b"{}")
        if self.path != "/input" or self.headers.get_content_type() != "application/json":
            return self.reply(status=400)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 4096:
                raise ValueError
            e = json.loads(self.rfile.read(n))
            if type(e["id"]) != int or not 0 <= e["id"] < 5:
                raise ValueError
            if hasattr(self.server, "viewer_key") and self.server.desk.snapshot(e["id"])["was_live"]:
                return self.reply(status=409)
            result = self.server.desk.event(e["id"],e["kind"],e.get("value"),e.get("token"))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return self.reply(status=400)
        self.reply(json.dumps(result).encode(),409 if result is None else 200)


def server(port=8765, share=False):
    srv = ThreadingHTTPServer(("127.0.0.1",port),Handler)
    srv.share = share
    srv.desk = Desk()
    return srv


if __name__ == "__main__":
    print("Splice XR • http://127.0.0.1:8765",flush=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", action="store_true", help="Enable the optional desktop sender at /sender")
    server(share=parser.parse_args().share).serve_forever()
