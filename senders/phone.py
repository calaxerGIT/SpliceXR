"""Share this PC's monitors and watch them from your own phone.

View only unless you type 'control' at the start, which also lets your phone use this PC's mouse
until this window closes. The only keys it can press are those for switching programs (Alt+Tab).
The clipboard and the PC's sound are separate questions, and stay off unless you say yes to them.

    python phone.py            share up to three monitors, left to right
    python phone.py --local    this PC only, no phone link
    python phone.py --video    also offer the opened screen as video (see docs/phone-view.md, Video)

The phone link uses Tailscale Serve: HTTPS, reachable only by devices signed in to your own
Tailscale account. Nothing listens on the local network or the public internet. With --video, one UDP port per
viewer is open on this PC's Tailscale address while video plays.
"""
import argparse
import atexit
import base64
import hashlib
import json
import os
import queue
import re
import secrets
import shutil
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))
sys.path.insert(0, str(HERE))

from server import Demand, Handler, server  # noqa: E402
from splicesend import cli  # noqa: E402
from splicesend.clipboard import LONGEST, ClipError, WindowsClipboard  # noqa: E402
from splicesend.friends import Friends  # noqa: E402
from splicesend import halo  # noqa: E402
from splicesend.page import assemble, files as page_files  # noqa: E402
from splicesend.agentrun import Crew, Refused  # noqa: E402
from splicesend.launch import Launcher
from splicesend.mouse import SWITCH, Mouse  # noqa: E402
from splicesend.monitors import CaptureError, ScreenBackend, unsupported_reason  # noqa: E402
from splicesend.popout import Feed as SideFeed  # noqa: E402
from splicesend.priority import Budget, Priority  # noqa: E402
from splicesend.music import Music
from splicesend.net import Careful, Link, Server  # noqa: E402
from splicesend.pairing import OPEN, Pairing  # noqa: E402
from splicesend.sound import Listener, Mixer, SoundError  # noqa: E402
from splicesend.stream import Stream  # noqa: E402

PHONE_PORT = 8767
WATCH_PORT = 8768      # a window on this PC that mirrors the phone, for showing friends
FRAMES = [f"/frame/{i}" for i in range(5)]
ROOM = HERE / "room"
SIDE = 5                                  # the slot after the relay's own five
POPS = {f"/frame/{i}": i for i in range(6, 11)}   # windows pulled out of the desktop
PROGRAM = ("Discord.exe", "Discord")      # gets a tall screen of its own while its window is open
TYPES = {"face_landmarker.task": "application/octet-stream", "vision.js": "text/javascript", "vision_wasm_internal.js": "text/javascript",
         "vision_wasm_internal.wasm": "application/wasm", "hand_landmarker.bin": "application/octet-stream",
         "LICENSE.txt": "text/plain; charset=utf-8", "NOTICE.txt": "text/plain; charset=utf-8"}


WAIT = .35              # seconds a request may wait for the next picture
UPDATED = 75            # exit code: new files are here, start again
REMEMBER = HERE / "remembered.txt"
EXTRAS = ("clipboard", "sound")     # what control does not include, so each is allowed by name


def remembered(text):
    """(control?, extras) from the remembered answer. One saved before the extras had a question of their
    own says only 'control', and that never meant them."""
    words = text.split()
    return words[:1] == ["control"], [x for x in EXTRAS if x in words[1:]]


def extras(answer):
    """The extras named in an answer. Anything unclear allows nothing."""
    words = answer.replace(",", " ").lower().split()
    if words == ["both"]:
        return list(EXTRAS)
    return [x for x in EXTRAS if x in words] if set(words) <= set(EXTRAS) else []


def program_files():
    return sorted([*HERE.glob("*.py"), *(HERE / "splicesend").glob("*.py"), *(HERE.parent / "sim").glob("*.py")])


def build_of(files):
    """A short name for the contents of these files. None while one of them cannot be read."""
    total = hashlib.sha256()
    try:
        for f in files:
            total.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    except OSError:
        return None
    return total.hexdigest()[:12]


def wait_for_update(stop, settle=3.0, every=1.0):
    """Return once the program's own files have changed, have stopped changing and all still parse."""
    first = last = build_of(program_files())
    since = time.monotonic()
    told = None
    while not stop.wait(every):
        now = build_of(program_files())
        if now != last:
            last, since = now, time.monotonic()
        elif now and now != first and now != told and time.monotonic() - since >= settle:
            try:
                for f in program_files():
                    compile(f.read_text(encoding="utf-8"), str(f), "exec")
                return True
            except (SyntaxError, ValueError, OSError) as e:
                told = now
                print(f"The new version has a mistake, so this one keeps running: {e}", flush=True)
    return False


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def keep_running(choice, extra):
    """Run the sharing part, and run it again when its files are updated. The answer given at the
    start, and the page's tokens, carry over, so the phone does not have to reload."""
    env = {**os.environ, "SPLICE_TOKENS": secrets.token_urlsafe(24) + " " + secrets.token_urlsafe(24)}
    fresh = False   # True for a version that has only just arrived
    while True:
        began = time.monotonic()
        child = subprocess.Popen([sys.executable, "phone.py", "--run", choice, *extra], cwd=HERE, env=env)
        while True:
            try:
                code = child.wait()
                break
            except KeyboardInterrupt:
                continue   # the sharing part got it too, and is stopping
        if code == UPDATED:
            print("\nUpdated. Starting the new version.\n", flush=True)
            fresh = True
            continue
        if code == 0 or not fresh or time.monotonic() - began > 30:
            return code
        print("This version stopped with an error. Waiting for a fixed one. Press Ctrl+C to quit.", flush=True)
        try:
            wait_for_update(threading.Event())
        except KeyboardInterrupt:
            return code


class Mirror:
    """The phone's latest view: where it looks, what is open, and the drawn hands. No camera picture."""

    def __init__(self):
        self._lock, self._now, self._asked = threading.Lock(), None, -1e9

    def put(self, state):
        with self._lock:
            self._now = time.monotonic(), state
            return time.monotonic() - self._asked < 3

    def get(self):
        with self._lock:
            self._asked = time.monotonic()
            return self._now[1] if self._now and time.monotonic() - self._now[0] < 4 else None


class ClickLog:
    """What happened to each click, in the window and in mouse-log.txt next to this file. It holds
    times, kinds, positions and results. It starts afresh each time and stops at 3000 lines."""

    def __init__(self, path):
        self._file, self._lock, self._last, self._lines = open(path, "w", encoding="utf-8"), threading.Lock(), {}, 0

    def note(self, kind, text, every=0.0):
        now = time.monotonic()
        with self._lock:
            if now - self._last.get(kind, -1e9) < every or self._lines >= 3000:
                return
            self._last[kind], self._lines = now, self._lines + 1
            line = f"{time.strftime('%H:%M:%S')} {kind}: {text}"
            try:
                self._file.write(line + "\n")
                self._file.flush()
            except OSError:
                pass
        if every == 0:
            print("mouse  " + line, flush=True)


class Speed:
    """How many pictures are taken, encoded and sent for each screen, and how long that takes. Also in
    speed-log.txt next to this file while somebody watches: numbers only, never names or pictures."""

    def __init__(self, sent, path=None, every=10.0):
        self.sources, self.sent, self._path, self._every, self._lines = [], sent, path, every, 0
        self.phone = None

    def now(self):
        return {str(s.slot): dict(taken=s.stats.captured, wgc=s.stats.wgc, made=s.stats.encoded, grab=round(s.stats.grab_time, 3),
                                  encode=round(s.stats.encode_time, 3), overlap=round(s.stats.overlap_time, 3),
                                  bytes=s.stats.bytes, sent=self.sent.get(s.slot, 0))
                for source in self.sources for s in source()}

    def heard(self, net):
        """What the phone measured itself: [pictures drawn so far, reply ms, load ms, asks for smaller pictures]."""
        if type(net) is list and len(net) == 4 and all(type(n) in (int, float) and 0 <= n < 1e9 for n in net):
            self.phone = net

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        try:
            file = open(self._path, "w", encoding="utf-8")
        except OSError:
            return
        before, drawn = self.now(), 0
        with file:
            while self._lines < 5000:
                time.sleep(self._every)
                now = self.now()
                for slot, n in now.items():
                    o = before.get(slot, {**dict.fromkeys(n, 0), "sent": n["sent"]})
                    if n["taken"] < o["taken"]:      # a different window on the same screen: it counts from zero
                        o = {**dict.fromkeys(n, 0), "sent": o["sent"]}
                    d = {k: n[k] - o[k] for k in n}
                    if d["sent"] > 0 and d["taken"] > 0:
                        self._lines += 1
                        overlap = 100*d['overlap']/d['encode'] if d['encode'] > 0 else 0
                        print(f"{time.strftime('%H:%M:%S')} screen {slot}: taken {d['taken']/self._every:.1f}/s in "
                              f"{d['grab']/d['taken']*1000:.0f} ms, made {d['made']/self._every:.1f}/s in "
                              f"{d['encode']/max(1, d['made'])*1000:.0f} ms, sent {d['sent']/self._every:.1f}/s, "
                              f"JPEG during grab {overlap:.0f}%, WGC {d['wgc']/self._every:.1f}/s", file=file, flush=True)
                before.update(now)
                if self.phone and self.phone[0] != drawn:
                    n, reply, load, small = self.phone
                    if n > drawn:
                        print(f"{time.strftime('%H:%M:%S')} phone: drew {(n-drawn)/self._every:.1f}/s, reply {reply:.0f} ms, "
                              f"load {load:.0f} ms{', smaller pictures' if small else ''}", file=file, flush=True)
                    drawn = n


class Phone(Careful, Handler):
    """What the phone sees. Tailscale adds the login header itself and strips any copy a client
    sends. Funnel (public) requests carry no login, so they are refused too."""

    def allowed(self):
        logins = self.headers.get_all("Tailscale-User-Login", [])
        return self.named(self.server.origin) and len(logins) == 1 and "Tailscale-Funnel-Request" not in self.headers and \
            secrets.compare_digest(logins[0].lower().encode(), self.server.login.lower().encode())

    def known(self):
        """Whether this device may do more than ask to be paired. Always, unless the owner wants paired devices only."""
        return self.server.pairing is None or self.server.pairing.lets(self.headers)

    def do_GET(self):
        if not self.allowed():
            return self.reply(status=403)
        if (self.path.startswith("/frame/") or self.path == "/speed") and not self.known():
            return self.reply(status=403)
        if self.path == "/":  # the five screens in space, with this PC's real pictures
            page = assemble(ROOM, bool(self.server.mouse and self.server.music))
            token = json.dumps(self.server.token) if self.server.mouse else "null"
            side = json.dumps(PROGRAM[1] if self.server.side else None)
            page = page.replace("<style>", f"<script>window.spliceLive=true;window.spliceControl={token};"
                                f"window.spliceApps={json.dumps(self.server.apps is not None)};window.spliceClip={json.dumps(self.server.clip is not None)};window.spliceFriends={json.dumps(self.server.friends is not None)};window.spliceSound={json.dumps(self.server.sound is not None)};window.spliceInstalled={json.dumps(self.server.installed is not None)};window.spliceAgents={json.dumps(self.server.agents is not None)};window.spliceScreens={json.dumps(self.server.screens)};window.spliceSide={side};window.spliceVideo={json.dumps(self.server.video is not None)};window.spliceHalo={json.dumps(halo.VERSION if self.server.halo else None)};window.spliceMirror="
                                f"{json.dumps(self.server.mirror_token if self.server.mirror else None)};window.spliceBuild="
                                f"{json.dumps(build_of(page_files(ROOM)))}</script><style>", 1)
            return self.reply(page.encode(), 200, "text/html; charset=utf-8")
        if self.path == "/halo/tracking.js":
            return self.reply((ROOM / "tracking.js").read_bytes(), 200, "text/javascript")
        if self.path == "/halo/bridge.js":
            return self.reply((ROOM / "halo-bridge.js").read_bytes(), 200, "text/javascript")
        if self.path == "/halo/rtc-stats.js":
            return self.reply((ROOM / "rtc-stats.js").read_bytes(), 200, "text/javascript")
        if self.path == "/speed":
            return self.reply(json.dumps(self.server.speed.now()).encode())
        if self.path.startswith("/hands/") and self.path[7:] in TYPES:
            file = ROOM / "hands" / self.path[7:]
            return self.reply(file.read_bytes(), 200, TYPES[file.name]) if file.exists() else self.reply(status=404)
        if self.path == "/lab":  # the plain viewer
            page = (HERE.parent / "sim" / "index.html").read_text(encoding="utf-8")
            page = page.replace("const remote=false", "const remote=true")
            # Tailscale has already identified the viewer, so skip the viewer key form.
            head, end, tail = page.rpartition("</script>")
            page = head + "\nunlock.querySelector('input').required=false;unlock.requestSubmit()\n" + end + tail
            return self.reply(page.encode(), 200, "text/html; charset=utf-8")
        if self.path == "/check":
            return self.reply(b"{}")
        if self.path.startswith("/frame/"):
            return self.picture()
        self.reply(status=404)

    def picture(self):
        self.connection.settimeout(min(8, self.timeout))       # a phone that vanished must not hold a thread and a picture for ever
        if self.server.apps and self.path in FRAMES[:3] and self.headers.get("X-Splice-Pin") == "1":
            self.server.apps.boost[int(self.path[-1])] = time.monotonic() + .5
        if "X-Splice-Viewer" in self.headers:
            slot = {**dict(zip(FRAMES, range(5))), f"/frame/{SIDE}": SIDE, **POPS}.get(self.path)
            if slot is None:
                return self.reply(status=404)
            if slot >= SIDE:
                feed = self.server.side if slot == SIDE else self.server.popouts and self.server.popouts.feed(slot)
                return self.flow(slot, feed) if feed else self.reply(status=404)
            if self.newest(slot):
                return self.flow(slot)
        if self.path == f"/frame/{SIDE}" and self.server.side:
            self.wanted(SIDE)
            return self.side_frame()
        if self.path in POPS and self.server.popouts:
            self.wanted(POPS[self.path])
            return self.pop_frame()
        if self.path in FRAMES:
            return self.frame(int(self.path[-1]))
        self.reply(status=404)

    def newest(self, slot):
        """(number, JPEG, when it was taken) of a real picture, or None. The number goes up with every change."""
        if slot < SIDE:
            s = self.server.desk.snapshot(slot)
            return (s["number"], s["live"][1], s["taken"]) if s["live"] else None

    def flow(self, slot, feed=None):
        """For a page that asks for several pictures at once, so that the way there and back does not
        limit how many arrive. Each picture is handed out once, and a request waits a moment for one."""
        viewer, tier = self.headers["X-Splice-Viewer"], self.headers.get("X-Five-Quality")
        if not re.fullmatch(r"[a-z0-9]{6,20}", viewer) or tier not in ("full", "swift", "mobile", "economy"):
            return self.reply(status=400)
        self.wanted(slot)
        with self.server.desk.lock:
            self.server.desk.priority = (slot, time.monotonic() + 5)
        began = time.monotonic()
        given, key, until = self.server.given, (viewer, slot), began + WAIT
        while True:
            now = feed.latest(False) if feed else self.newest(slot)
            if now is None:
                return self.reply(status=503)
            # A newer one may have been left as it was until somebody wants it. Then it is worth the few ms.
            better = feed is not None and time.monotonic() < until and feed.stale()
            with self.server.given_lock:
                if given.get(key, 0) < now[0] and not better:
                    given.pop(key, None)
                    given[key] = now[0]
                    while len(given) > 64:
                        given.pop(next(iter(given)))
                    if feed:
                        feed.latest()       # the next one can be made
                    break
            remaining = until - time.monotonic()
            if remaining <= 0:
                return self.reply(status=304, Mode="VIEW", Frame=now[0], Held=round((time.monotonic() - began) * 1000))
            # Subscribe outside the viewer lock. The version predicate also sees
            # pictures published between latest() and the start of the wait.
            if feed:
                feed.wait_for_frame(now[0], remaining)
            else:
                self.server.desk.wait_for_frame(slot, now[0], remaining)
        if slot > SIDE and self.server.popouts.feed(slot) is not feed:
            return self.reply(status=404)
        if self.reply(now[1], 200, "image/jpeg", Mode="VIEW", Frame=now[0], Held=round((time.monotonic() - began) * 1000),
                      Taken=round(now[2] * 1000, 1)):
            self.server.sent[slot] = self.server.sent.get(slot, 0) + 1     # handed to Tailscale, not yet seen on the phone
        else:
            with self.server.given_lock:    # it never left, so another request may have it. A still screen has no next one
                if given.get(key) == now[0]:
                    given[key] = now[0] - 1

    def film(self, e):
        """Start or stop this viewer's video. The offer and answer say how to connect, and are never logged."""
        if type(e) is not dict or type(e.get("viewer")) is not str or not re.fullmatch(r"[a-z0-9]{6,20}", e["viewer"]):
            raise ValueError
        if set(e) == {"viewer", "stop"} and e["stop"] is True:
            self.server.video.stop(e["viewer"])
            return self.reply(b"{}")
        if set(e) != {"viewer", "slot", "sdp"} or type(e["slot"]) is not int or type(e["sdp"]) is not str:
            raise ValueError
        try:
            return self.reply(json.dumps({"sdp": self.server.video.start(e["viewer"], e["slot"], e["sdp"])}).encode())
        except self.server.video.Refused as x:
            return self.reply(json.dumps({"why": str(x)}).encode(), x.status)

    def pop_frame(self):
        feed = self.server.popouts.feed(POPS[self.path])
        return self.side_frame(feed, POPS[self.path]) if feed else self.reply(status=404)

    def side_frame(self, feed=None, slot=SIDE):
        now, mode = (feed or self.server.side).latest(), self.headers.get("X-Five-Quality")
        if now is None:
            return self.reply(status=503)
        if mode == "full":
            with self.server.desk.lock:
                self.server.desk.priority = (slot, time.monotonic() + 5)
        tag = f'"{now[0]}-{mode if mode == "preview" else "full"}"'
        if self.headers.get("If-None-Match") == tag:
            return self.reply(status=304, ETag=tag, Mode="VIEW")
        return self.reply(now[1], 200, "image/jpeg", Mode="VIEW", ETag=tag, Frame=now[0])

    def play(self):
        """The PC's sound for as long as the page keeps this one request open. Each block is its length and its
        rate (4 bytes each), then 16-bit stereo. An empty block says that the PC is silent."""
        try:
            q = self.server.sound.open()
        except SoundError as x:
            return self.reply(json.dumps({"why": str(x)}).encode(), 409)
        log = self.server.log
        log and log.note("sound", "a page is listening", 0.001)
        try:
            self.connection.settimeout(8)
            self.send_response(200)
            for k, v in (("Content-Type", "application/octet-stream"), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            while True:
                try:
                    item = q.get(timeout=.5)
                except queue.Empty:
                    item = 0, b""
                if item is None or not self.known():
                    break
                rate, block = item
                self.wfile.write(struct.pack("<II", len(block), rate) + block)
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.close_connection = True
            self.server.sound.close(q)
            log and log.note("sound", "it stopped", 0.001)

    def do_POST(self):
        if self.path == "/mirror" and self.allowed() and self.known() and self.server.mirror and \
                (self.headers.get("Origin") or "").lower() == self.server.origin.lower() and secrets.compare_digest(
                    self.headers.get("X-Splice-Mirror", "").encode(), self.server.mirror_token.encode()):
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 16384:
                    raise ValueError
                body = self.body(size)
                state = json.loads(body)
                if type(state) is not dict:
                    raise ValueError
                self.server.speed.heard(state.get("net"))
            except (ValueError, TypeError):
                return self.reply(status=400)
            return self.reply(json.dumps({"watching": self.server.mirror.put(body), "build": build_of(page_files(ROOM))}).encode())
        """Mouse only, and only after 'control' was typed on this PC. The token comes from our own
        page and the origin must be ours, so another site open on the phone cannot send clicks."""
        log = self.server.log
        why, code = None, "forbidden"
        if not self.allowed():
            why = "not your Tailscale account"
        elif not self.server.mouse or not self.server.origin or not (self.path == "/mouse" or (self.server.music and self.path == "/music") or
                (self.server.apps and self.path in ("/apps", "/preview", "/focus", "/launch")) or (self.server.icons and self.path == "/icon") or
                (self.server.popouts and self.path in ("/popout", "/popin", "/popouts")) or (self.server.clip and self.path == "/clip") or
                (self.server.friends and self.path == "/friends") or (self.server.sound and self.path == "/sound") or (self.server.mixer and self.path == "/mixer") or
                (self.server.video and self.path == "/video") or (self.server.agents and self.path == "/agents") or (self.server.installed and self.path == "/installed") or (self.server.halo and self.path.startswith(halo.PREFIX))):
            why = "this was not allowed on the PC"
        elif len(self.headers.get_all("Origin", [])) != 1 or self.headers["Origin"].lower().rstrip("/") != self.server.origin.lower():
            why = "it came from another address"
            log and log.note("refused", f"origin {self.headers.get('Origin')!a} instead of {self.server.origin}", 5)
        elif len(self.headers.get_all("X-Splice-Control", [])) != 1 or not secrets.compare_digest(
                self.headers["X-Splice-Control"].encode(), self.server.token.encode()):
            why = "the page is from before the last restart, so reload it"
        elif not self.known() and self.path not in [halo.PREFIX + r for r in OPEN]:
            why, code = "this device is not paired with the PC", "not_paired"
        if why:
            log and log.note("refused", why, 5)
            if self.path.startswith(halo.PREFIX):
                return self.reply(json.dumps(halo.problem(code, why)[1]).encode(), 403)
            return self.reply(json.dumps({"why": why}).encode(), 403)
        if self.path.startswith(halo.PREFIX):
            return halo.handle(self, self.path)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= {"/clip": 6 * LONGEST + 64, "/video": 20000, "/agents": 2_500_000}.get(self.path, 512):
                raise ValueError
            e = json.loads(self.body(size))
            if self.path == "/agents":
                if type(e) is not dict:
                    raise ValueError
                try:
                    done = self.server.agents.ask(e)
                except Refused as x:
                    return self.reply(json.dumps({"why": str(x)}).encode(), 409)
                if e["do"] != "list":
                    log and log.note("agents", e["do"], .001)
                return self.reply(json.dumps(done).encode())
            if self.path == "/music":
                return self.reply(json.dumps(self.server.music.request(e)).encode())
            if self.path == "/video":
                return self.film(e)
            if self.path == "/clip":     # one request, one direction. The text is never logged
                try:
                    if e == {"get": True}:
                        text = self.server.clip.read()
                        log and log.note("clipboard", "sent to the phone", 0.001)
                        return self.reply(json.dumps({"text": text}).encode())
                    if type(e) is not dict or set(e) != {"text"} or type(e["text"]) is not str or not 0 < len(e["text"]) <= LONGEST:
                        raise ValueError
                    self.server.clip.write(e["text"])
                except ClipError as x:
                    return self.reply(json.dumps({"why": str(x)}).encode(), 409)
                log and log.note("clipboard", "replaced from the phone", 0.001)
                return self.reply(b"{}")
            if self.path == "/friends":      # opens our own live view on this PC. The phone chooses nothing
                if e != {"open": True}:
                    raise ValueError
                if self.server.mouse.admin or is_admin():
                    return self.reply(b'{"why":"Run the PC sender without administrator rights to open windows."}', 403)
                try:
                    return self.reply(json.dumps({"new": self.server.friends.show()}).encode())
                except OSError:
                    return self.reply(b'{"why":"The PC could not open the live view window."}', 409)
            if self.path == "/sound":
                if e != {"play": True}:
                    raise ValueError
                return self.play()
            if self.path == "/mixer":
                try:
                    if e == {"get": True}:
                        return self.reply(json.dumps(self.server.mixer.listing()).encode())
                    if type(e) is not dict or not {"id"} < set(e) <= {"id", "volume", "muted"} or type(e["id"]) is not str or \
                            type(e.get("muted", True)) is not bool or type(e.get("volume", 0)) not in (int, float) or \
                            not 0 <= e.get("volume", 0) <= 1:
                        raise ValueError
                    if not self.server.mixer.change(e["id"], e.get("volume"), e.get("muted")):
                        return self.reply(b'{"why":"That program has no sound any more."}', 409)
                except SoundError as x:
                    return self.reply(json.dumps({"why": str(x)}).encode(), 409)
                return self.reply(b"{}")
            if self.path == "/launch":
                if type(e) is not dict or set(e) != {"device", "id"} or e["device"] != "pc":
                    raise ValueError
                if self.server.mouse.admin or is_admin():
                    return self.reply(b'{"why":"Run the PC sender without administrator rights to launch apps."}', 403)
                try:
                    if self.server.installed and isinstance(e["id"], str) and e["id"].startswith("app:"):
                        self.server.installed.open(e["id"])
                    else:
                        self.server.launcher.request(e["id"], self.server.apps)
                except (OSError, KeyError):
                    return self.reply(b'{"why":"Could not open this app. Check its installation on the PC."}', 409)
                return self.reply(b"{}", 202)
            if self.path == "/installed":
                return self.reply(json.dumps(self.server.installed.listing()).encode())
            if self.path == "/apps":
                cards = self.server.apps.listing()
                return self.reply(json.dumps(self.server.popouts.mark(cards) if self.server.popouts else cards).encode())
            if self.path == "/icon":
                if not isinstance(e["id"], str):
                    raise ValueError
                png = self.server.icons.get(e["id"])
                return self.reply(json.dumps({"png": png and base64.b64encode(png).decode()}).encode())
            if self.path == "/popouts":
                return self.reply(json.dumps(self.server.popouts.listing()).encode())
            if self.path == "/popin":
                if type(e["id"]) is not int:
                    raise ValueError
                done = self.server.popouts.close(e["id"])
                log and log.note("send back", "done" if done else "it was already back")
                return self.reply(b"{}")
            if self.path == "/popout":
                if not isinstance(e["id"], str):
                    raise ValueError
                try:
                    out = self.server.popouts.open(e["id"])
                except CaptureError as x:
                    log and log.note("pull out", f"NOT done: {x}")
                    if str(x) == "full":
                        return self.reply(b'{"why":"Five windows are already out. Send one back first."}', 409)
                    raise
                log and log.note("pull out", f"done, screen {out['slot']}")
                return self.reply(json.dumps(out).encode())
            if self.path in ("/preview", "/focus"):
                token = e["id"]
                if not isinstance(token, str):
                    raise ValueError
                if self.path == "/preview":
                    jpeg = self.server.apps.preview(token)
                    tag = '"' + hashlib.sha256(jpeg).hexdigest() + '"'
                    if e.get("tag") == tag:
                        return self.reply(status=204)
                    return self.reply(jpeg, 200, "image/jpeg", ETag=tag)
                self.server.mouse.release()
                try:
                    slot = self.server.apps.focus(token)
                except CaptureError as x:
                    log and log.note("switch", f"NOT done: {x}")
                    raise
                log and log.note("switch", f"done, pc{slot + 1}")   # never the window's title
                return self.reply(json.dumps({"slot": slot}).encode())
            slot = e["slot"]
            if type(slot) is not int:
                raise ValueError
            viewer = self.headers.get("X-Splice-Viewer")

            def do():
                if self.server.halo:
                    self.server.halo.assist.owner_moved()
                if self.left():      # given up by the phone, so by now it would land on something else
                    raise ConnectionAbortedError
                if e["kind"] in SWITCH:
                    return self.server.mouse.switch(e["kind"], e.get("dx", 0))
                return self.server.mouse.act(slot, e["kind"], e["x"], e["y"], e.get("dx", 0), e.get("dy", 0))
            if viewer and self.server.halo:
                why, done = self.server.halo.lease.use(viewer, slot, self.headers.get("X-Splice-Hand"), do)
                if why:
                    return self.reply(json.dumps({"why": "That panel is not selected.", "code": why}).encode(), 409)
            else:
                done = do()
        except CaptureError as e:
            log and log.note("failed", f"{e}", 5)
            return self.reply(status=409)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            log and log.note("bad request", repr(e), 5)
            return self.reply(status=400)
        except (ConnectionError, TimeoutError):
            self.close_connection = True         # the request did not arrive whole
            return
        except Exception as e:
            log and log.note("failed", repr(e), 5)
            return self.reply(json.dumps({"why": "error on the PC: " + repr(e)}).encode(), 500)
        if log:
            result = {True: "done", False: "NOT accepted by Windows"}.get(done, "BLOCKED, that window runs as administrator")
            quiet = 2 if e["kind"] in ("move", "scroll", "tabstep") else 0
            position = "" if e["kind"] in SWITCH else f"{e['x']:.3f} {e['y']:.3f} "
            log.note(e["kind"], position + result + self.server.mouse.where(), quiet)
        if done is True:
            self.server.desk.asked.touch(slot)      # its answer is what the owner is waiting for
        if done == "admin":
            return self.reply(b'{"why":"admin"}', 409)
        self.reply(b"{}", 200 if done else 409)


class Watch(Phone):
    """The mirror window. Only this PC can open it, and it can only look."""

    def allowed(self):
        return self.local_host()

    def do_GET(self):
        if not self.allowed():
            return self.reply(status=403)
        if self.path == "/":
            page = (ROOM / "index.html").read_text(encoding="utf-8")
            side = json.dumps(PROGRAM[1] if self.server.side else None)
            page = page.replace("<style>", "<script>window.spliceLive=true;window.spliceWatch=true;window.spliceControl="
                                f"null;window.spliceSide={side}</script><style>", 1)
            page = page.replace("<title>Splice XR phone demo</title>", "<title>Splice XR live view</title>")
            return self.reply(page.encode(), 200, "text/html; charset=utf-8")
        if self.path == "/mirror":
            state = self.server.mirror.get()
            return self.reply(state) if state else self.reply(status=503)
        if self.path.startswith("/frame/"):
            return self.picture()
        self.reply(status=404)

    def do_POST(self):
        self.reply(status=403)


def watch_server(desk, side, mirror, port=WATCH_PORT, popouts=None):
    srv = Server(("127.0.0.1", port), Watch)
    srv.desk, srv.side, srv.mirror, srv.share, srv.popouts = desk, side, mirror, False, popouts
    srv.given, srv.given_lock, srv.sent, srv.apps = {}, threading.Lock(), {}, None
    return srv


def phone_server(desk, login, port=PHONE_PORT, mouse=None, origin="", side=None, mirror=None):
    srv = Server(("127.0.0.1", port), Phone)
    srv.launcher = Launcher()
    srv.music = srv.apps = srv.popouts = srv.icons = srv.clip = srv.sound = srv.mixer = srv.friends = srv.video = srv.halo = srv.pairing = srv.agents = srv.installed = None
    srv.desk, srv.login, srv.share, srv.screens = desk, login, False, None   # screens: how many monitors are shared
    srv.given, srv.given_lock, srv.sent = {}, threading.Lock(), {}
    srv.speed = Speed(srv.sent)
    srv.side, srv.mirror = side, mirror
    kept = os.environ.pop("SPLICE_TOKENS", "").split()   # the same after an update, so open pages keep working. Not for programs started from here
    tokens = kept if len(kept) == 2 and min(map(len, kept)) >= 32 else [secrets.token_urlsafe(24) for _ in range(2)]
    srv.mirror_token = tokens[0]
    srv.mouse, srv.origin, srv.token, srv.log = mouse, origin, tokens[1], None
    return srv


def find_tailscale():
    return shutil.which("tailscale") or next(
        (str(p) for p in [Path(r"C:\Program Files\Tailscale\tailscale.exe")] if p.exists()), None)


def account(status):
    """(login, address) of this PC, from `tailscale status --json`."""
    me = status.get("Self") or {}
    login = (status.get("User") or {}).get(str(me.get("UserID")), {}).get("LoginName", "")
    name = (me.get("DNSName") or "").rstrip(".")
    if status.get("BackendState") != "Running" or "@" not in login or not name:
        raise ValueError
    return login, name


def video_for(srv, status, sources):
    """Video over WebRTC, or None with the reason printed. It needs its own packages and a Tailscale address."""
    from splicesend import rtc
    why, address = rtc.missing(), rtc.own_address(status)
    if why or not address:
        print(f"Video is off: {why or 'this PC has no Tailscale address'}.")
        return None

    def feed(slot):
        return srv.side if slot == SIDE else srv.popouts.feed(slot) if slot > SIDE and srv.popouts else None
    video = rtc.Video(address, srv.desk.asked, sources, feed, srv.sent)
    atexit.register(video.close)
    print(f"Video: on. While your phone plays it, one UDP port is open on {address}, which only Tailscale can reach.")
    return video


def phone_link(desk, mouse=None, side=None, mirror=None, apps=None, popouts=None, screens=None, sources=(), allow=(), video=False, agents=None):
    """Start the phone link. Returns the running Tailscale process, or None."""
    exe = find_tailscale()
    if not exe:
        print("\nPhone link: Tailscale is not installed on this PC. Get it from https://tailscale.com/download,\n"
              "sign in with the same account here and on the phone, then start this again.")
        return None
    try:
        status = json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, timeout=15, check=True).stdout)
        login, name = account(status)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("\nPhone link: open Tailscale on this PC and sign in, then start this again.")
        return None
    try:
        srv = phone_server(desk, login, mouse=mouse, origin=f"https://{name}", side=side, mirror=mirror)
    except OSError:
        print(f"\nPhone link: port {PHONE_PORT} is used by another program. Close the other Splice XR window, then start this again.")
        return None
    srv.apps, srv.popouts, srv.icons, srv.screens, srv.agents = apps, popouts, apps and apps.icons, screens, agents
    if apps:
        from splicesend.installed import Installed
        srv.installed = Installed(apps.icons.installed)
        srv.installed.listing()   # start reading now
    if mouse:
        try:
            srv.clip = WindowsClipboard() if "clipboard" in allow else None
        except OSError as e:
            print(f"No clipboard: {e}")
        try:
            srv.log = ClickLog(HERE / "mouse-log.txt")
            srv.log.note("start", "administrator" if mouse.admin else "normal", 0.001)
        except OSError as e:
            print(f"No click log: {e}")
        srv.friends = Friends()
        if "sound" in allow:
            srv.music = Music()
            try:
                srv.sound = Listener(lambda text: srv.log and srv.log.note("sound", text, 0.001))
                srv.mixer = Mixer(apps and apps.desktop.owners)
            except OSError as e:
                print(f"No sound: {e}")
    srv.video = video_for(srv, status, sources) if video and mouse else None     # the page's token comes with control
    if mouse:
        try:
            srv.halo = halo.Halo(srv)
        except Exception as e:       # everything from before Halo works without it
            print(f"No Halo: {type(e).__name__}")
            srv.pairing = Pairing(halo.Store())      # who may come in does not depend on Halo
    else:
        srv.pairing = Pairing(halo.Store())      # view only cannot pair, but it does keep others out
    srv.speed._path, srv.speed.sources = HERE / "speed-log.txt", list(sources)
    srv.speed.start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"\nPhone link: https://{name}/  (only for {login})\n"
          "If Tailscale prints a link below, open it once to switch on HTTPS.", flush=True)
    # In the foreground, so the link ends with this program.
    return Link(lambda: subprocess.Popen([exe, "serve", str(PHONE_PORT)]))


def share(argv=None):
    p = argparse.ArgumentParser(description="Share this PC's monitors with your own phone.")
    p.add_argument("--local", action="store_true", help="no phone link")
    p.add_argument("--no-discord", action="store_true", help="do not give Discord a screen")
    p.add_argument("--video", action="store_true", help="with control, offer the opened screen as video. Opens a UDP port on Tailscale")
    p.add_argument("--ask", action="store_true", help="ask again, even if the answer is remembered")
    p.add_argument("--run", choices=("share", "control"), help=argparse.SUPPRESS)
    p.add_argument("--allow", choices=EXTRAS, action="append", default=[], help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    reason = unsupported_reason()
    if reason:
        raise SystemExit(reason)
    if sys.platform.startswith("win"):
        import ctypes
        ctypes.WinDLL("winmm").timeBeginPeriod(1)   # otherwise every pause is rounded up to 16 ms
    backend = ScreenBackend()
    try:
        found = sorted(backend.monitors(), key=lambda m: (m.left, m.top))[:3]
    except CaptureError as e:
        raise SystemExit(f"Error: {e}") from e
    finally:
        backend.close()
    found_ids = {i: m.id for i, m in enumerate(found)}
    maps = [x for i, m in enumerate(found, 1) for x in ("--map", f"pc{i}={m.id}")]
    print("\nThese screens will be visible to your phone, and to anyone holding it:")
    for i, m in enumerate(found, 1):
        print(f"  pc{i}  {m.label}, {m.width} x {m.height}")
    windows = sys.platform.startswith("win") and not args.local
    if windows:
        print("  Control also shares app titles and covered windows on these monitors and lets the phone switch apps,\n  give up to five of them a screen of their own, and open any app in its Start menu.")
    if windows and not args.no_discord:
        print(f"  {PROGRAM[1]}, on a screen of its own, whenever its window is open. It is made tall and narrow once.")
    if not args.run:
        print("\n  share    view only" + ("\n  control  view, and let your phone use this PC's mouse" if windows else ""))
        if windows:
            print("  always   the same as control, and remember all answers on this PC")
    if args.run:
        answer = args.run
    else:
        answer, allow = "", []
        if REMEMBER.exists() and not args.ask and windows:
            chosen, allow = remembered(REMEMBER.read_text(encoding="utf-8"))
            if chosen:
                answer = "control"
                print(f"\nStarting with control, as you chose before. To be asked again, delete {REMEMBER.name} in the senders folder.")
        if not answer:
            if not sys.stdin.isatty():
                raise SystemExit("Nothing was shared: nobody is here to confirm.")
            answer = input("Type one of these to start: ").strip().lower()
            if windows:
                REMEMBER.unlink(missing_ok=True)      # this answer replaces the old one, also when it allows less
            if windows and answer in ("control", "always"):
                print("\nTwo more things your phone could do. Both are off unless you name them:")
                print("  clipboard  read the text you copied on this PC, and replace it, each time you tap for it")
                print("  sound      play this PC's sound, change its volumes, and see and control the music that is playing")
                allow = extras(input("Type clipboard, sound or both, or press Enter for neither: "))
                if answer == "always":
                    REMEMBER.write_text(" ".join(["control", *allow]) + "\n", encoding="utf-8")
                answer = "control"
        if answer != "share" and not (windows and answer == "control"):
            raise SystemExit("Nothing was shared.")
        return keep_running(answer, [a for a, on in (("--local", args.local), ("--no-discord", args.no_discord), ("--video", args.video)) if on]
                            + [w for x in allow for w in ("--allow", x)])
    if windows and answer == "control":     # also said after an update, when an older version may have allowed them
        for x in EXTRAS:
            print(f"  {x.capitalize()}: " + ("allowed." if x in args.allow else "off. To allow it, run start-phone.bat --ask"))
    mouse, side, feed, window = None, None, None, None
    watched = Priority(8765).start()
    watched.asked = Demand()
    watched.asked.budget = Budget(watched.asked)
    if windows and not args.no_discord:
        from splicesend.windows import ProgramWindow, WindowBackend
        window, side = ProgramWindow(*PROGRAM), SideFeed()
        feed = Stream(SIDE, window.id, lambda: WindowBackend(*PROGRAM), side, fps=45, background_fps=10,
                      priority=watched)
    apps = popouts = agents = None
    if answer == "control":
        from splicesend.apps import Apps
        from splicesend.icons import Icons
        from splicesend.popout import Popouts

        def now_connected():
            with_backend = ScreenBackend()
            try:
                return with_backend.monitors()
            finally:
                with_backend.close()
        apps = Apps(found_ids, now_connected)
        apps.boost = {}
        apps.icons = Icons(apps.desktop.paths)
        mouse = Mouse(found_ids, now_connected, windows={SIDE: window} if window else None)
        apps.nudge = mouse.nudge
        popouts = Popouts(apps, mouse, watched)
        crew = Crew()
        try:
            folders = crew.store.read()
        except Refused as e:
            print(f"Agents are off: {e}")
            folders = None
        if folders and not mouse.admin:   # an agent must never get administrator rights
            agents = crew
            print("  Your phone can also start Claude Code agents in: " + ", ".join(folders))
    try:
        srv = server(share=True)
        srv.desk.asked = watched.asked
    except OSError as e:
        raise SystemExit("Port 8765 is busy. Close the other Splice XR window first.") from e
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("\nOn this PC: http://127.0.0.1:8765/")
    mirror, monitors = Mirror(), []
    link = None if args.local else phone_link(srv.desk, mouse, side, mirror, apps, popouts, len(found_ids),
                                                 [lambda: monitors, lambda: [feed] if feed else [], popouts.streams if popouts else list], args.allow, args.video, agents)
    if link:
        try:
            threading.Thread(target=watch_server(srv.desk, side, mirror, popouts=popouts).serve_forever, daemon=True).start()
            print("To show friends what your phone shows, open show-friends.bat and share its window.")
            if mouse and not mouse.admin:
                Friends().show_if_asked(HERE / "show-friends-once.txt")
        except OSError:
            print("The live view window is unavailable, because its port is busy.")
    if mouse and mouse.admin:
        print("Running as administrator, so your phone can also use administrator windows.")
    else:   # never start a browser with administrator rights
        webbrowser.open("http://127.0.0.1:8765/")
    if feed:
        feed.start()

        def tell():
            said = None
            while True:
                if feed.stats.state not in (said, "starting"):
                    said = feed.stats.state
                    print(f"{PROGRAM[1]}: {said}", flush=True)
                time.sleep(1)
        threading.Thread(target=tell, daemon=True).start()
    stop, updated = threading.Event(), []
    if is_admin():   # anything that can write to this folder would otherwise gain administrator rights
        print("Running as administrator, so updates wait until you start it again.")
    else:
        def watch():
            if wait_for_update(stop):
                updated.append(True)
                cli.halt()
        threading.Thread(target=watch, daemon=True).start()
    try:
        code = cli.run(cli.build_parser().parse_args(["run", "--yes", "--fps", "45", "--background-fps", "10", *maps]),
                       boost=apps.boost if apps else None, asked=watched.asked, started=monitors.extend,
                       banner="SHARING. " + ("YOUR PHONE CAN USE THE MOUSE." if mouse else "View only.")
                       + " Press Ctrl+C to stop.")
    except (cli.UsageError, CaptureError) as e:
        raise SystemExit(f"Error: {e}") from e
    else:
        return UPDATED if updated else code
    finally:
        stop.set()
        if feed:
            feed.stop()
        if agents:
            agents.stop()
        if popouts:
            popouts.stop()
        if mouse:
            mouse.release()
        if link:
            link.terminate()
            try:
                link.wait(5)   # so that the next one can open the same address
            except subprocess.TimeoutExpired:
                link.kill()


if __name__ == "__main__":
    sys.exit(share())
