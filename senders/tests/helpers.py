"""Fakes. No real screen is read by the tests that use only this file."""
import io
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image
from splicesend.monitors import CaptureError, Monitor

COLORS = [(200, 30, 30), (30, 170, 40), (40, 60, 210), (190, 180, 30)]


def mon(i, left=None, width=640, height=360):
    return Monitor(f"mon-{i}", f"Fake {i}", 640*i if left is None else left, 0, width, height, i == 0)


class Desktop:
    """A shared fake desktop. Every rectangle is filled with its monitor's colour."""

    def __init__(self, count=4, **size):
        self.list = [mon(i, **size) for i in range(count)]
        self.color = {f"mon-{i}": COLORS[i] for i in range(count)}
        self.broken = set()
        self.during_grab = None
        self.animate = True
        self.tick = 0

    def backend(self):
        return Backend(self)


class Backend:
    def __init__(self, desk):
        self.desk = desk

    def monitors(self):
        return list(self.desk.list)

    def grab(self, m):
        if self.desk.during_grab:
            self.desk.during_grab(m)
        if m.id in self.desk.broken:
            raise CaptureError("simulated capture failure")
        # Look up what is at those coordinates now, as a real desktop would.
        now = next((x for x in self.desk.list if x.rect == m.rect), None)
        r, g, b = self.desk.color[now.id] if now else (0, 0, 0)
        data = bytearray(bytes((b, g, r, 0))*(m.width*m.height))
        if self.desk.animate:
            self.desk.tick += 1
            data[0] = self.desk.tick % 251
        return m.width, m.height, data

    def close(self):
        pass


def color_of(jpeg):
    with Image.open(io.BytesIO(jpeg)) as im:
        return im.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))


def near(a, b, tolerance=12):
    return all(abs(x-y) <= tolerance for x, y in zip(a, b))


class StubRelay:
    """Enforces the documented v0.4 sender contract and records every frame."""

    def __init__(self, port=0, delay=0, status=200):
        self.frames = {i: [] for i in range(5)}
        self.problems = []
        self.delay, self.status = delay, status
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                size = int(self.headers["Content-Length"])
                body = self.rfile.read(size)
                if self.headers.get("Origin") != "http://"+self.headers["Host"]:
                    outer.problems.append("origin")
                if self.headers.get("Content-Type") != "image/jpeg":
                    outer.problems.append("type")
                with Image.open(io.BytesIO(body), formats=["JPEG"]) as im:
                    if max(im.size) > 1280 or size > 2_000_000:
                        outer.problems.append("limit")
                time.sleep(outer.delay)
                if outer.status == 200:
                    outer.frames[int(self.path.removeprefix("/share/"))].append((time.monotonic(), body))
                self.send_response(outer.status)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.srv = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, args=(.05,), daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def wait(check, timeout=8):
    end = time.monotonic()+timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.02)
    return False
