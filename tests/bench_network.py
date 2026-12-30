"""Fault injection between a viewer and the real sender process: how soon new pictures come back, and what a slow way
does to them. Loopback on one computer, with made-up pictures. Not a phone, not Tailscale, not Windows.

    python tests/bench_network.py [recover] [quality] [relay]
"""
import http.client
import io
import json
import math
import os
import random
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import Mock

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE / "senders"), str(HERE / "senders" / "tests")]

import phone  # noqa: E402
from faults import Proxy, Viewer  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from server import Desk, server  # noqa: E402

LOGIN, FPS = "me@example.com", 30
TOKENS = "m" * 32 + " " + "t" * 32


def pictures(count=24):
    """Something like a desktop: text, edges and a photo-like part."""
    noise = random.Random(1)
    photo = Image.new("RGB", (80, 45))
    photo.putdata([tuple(noise.randrange(256) for _ in range(3)) for _ in range(80 * 45)])
    photo, made = photo.resize((640, 360), Image.Resampling.BICUBIC), []
    for n in range(count):
        im = Image.new("RGB", (1280, 720), "#f4f4f4")
        im.paste(photo, (20 + 24 * n, 40))
        d = ImageDraw.Draw(im)
        for y in range(420, 710, 14):
            d.text((20, y), "The quick brown fox jumps over the lazy dog. " * 4 + str(n * y), fill="#111")
        out = io.BytesIO()
        im.save(out, "JPEG", quality=88, subsampling=0)
        made.append(out.getvalue())
    return made


def serve(port):
    """The sender's own server, with moving pictures on three screens and stand-ins for Windows."""
    os.environ["LOCALAPPDATA"] = os.environ["BENCH_HOME"]
    from splicesend.halo import Halo
    mouse = Mock(admin=False)
    mouse.act.return_value, mouse.where.return_value = True, ""
    srv = phone.phone_server(Desk(), LOGIN, port, mouse=mouse, origin="https://my.pc")
    srv.halo = Halo(srv, media=Mock(), catalog=Mock())
    made = pictures()

    def film():
        n, due = 0, time.monotonic()
        while True:
            for slot in range(3):
                srv.desk.publish(slot, made[(n + slot) % len(made)])
            n, due = n + 1, due + 1 / FPS
            time.sleep(max(0, due - time.monotonic()))
    threading.Thread(target=film, daemon=True).start()
    srv.serve_forever()


class Sender:
    def __init__(self, port, home):
        self.port, self.home = port, home
        self.start()

    def start(self):
        self.process = subprocess.Popen([sys.executable, __file__, "--serve", str(self.port)],
                                        env={**os.environ, "SPLICE_TOKENS": TOKENS, "BENCH_HOME": self.home})
        end = time.monotonic() + 30
        while time.monotonic() < end:
            try:
                return self.ask("streams/report", viewer="viewer99", slot=0, measures=dict(rtt_ms=1, load_ms=1))
            except OSError:
                time.sleep(.02)
        raise SystemExit("the sender did not start")

    def ask(self, route, port=None, **body):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        try:
            c.request("POST", "/halo/v1/" + route, json.dumps(body),
                      {"Tailscale-User-Login": LOGIN, "Origin": "https://my.pc", "X-Splice-Control": TOKENS.split()[1]})
            return json.loads(c.getresponse().read())["data"]
        finally:
            c.close()

    def threads(self):
        return len(os.listdir(f"/proc/{self.process.pid}/task")), len(os.listdir(f"/proc/{self.process.pid}/fd"))

    def stop(self, how=signal.SIGKILL):
        self.process.send_signal(how)
        self.process.wait()


def free():
    import socket
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def recover(sender, rounds=4):
    print(f"Seconds from the end of the fault to the first new picture, {rounds} rounds each.")
    time.sleep(1)
    rest = sender.threads()
    for again in (.1, 1.5):
        rows = {}
        for _ in range(rounds):
            for name in ("cut", "blackhole 1 s", "blackhole 4 s", "blackhole 8 s", "sender killed"):
                p = Proxy(sender.port, delay=.02)
                v = Viewer(p.port, 0, LOGIN, again=again)
                if v.new_after(time.monotonic()) is None:
                    raise SystemExit("no pictures at all")
                time.sleep(.5)
                if name == "cut":
                    p.cut()
                elif name == "sender killed":
                    sender.stop()
                    sender.start()       # returns when it answers
                else:
                    p.hole = True
                    time.sleep(float(name.split()[1]))
                    p.hole = False
                took = v.new_after(time.monotonic())
                rows.setdefault(name, []).append(math.inf if took is None else took)
                v._over.set()
                p.close()
        for name, took in rows.items():
            print(f"  asks again after {again} s, {name:14} median {statistics.median(took):.2f}  worst {max(took):.2f}")
    time.sleep(1.5)
    print(f"  threads, open files of the sender: {rest} before, {sender.threads()} after")


def quality(sender):
    """A viewer that does what streams/report tells it, for the selected screen and two small ones."""
    print("Selected screen 0 and small screens 1 and 2 over one shared way, with 20 ms each way.")
    p = Proxy(sender.port, delay=.02)
    big = Viewer(p.port, 0, LOGIN, "full", lanes=4)
    small = [Viewer(p.port, slot, LOGIN, "preview", lanes=1, pause=.1) for slot in (1, 2)]
    sender.ask("input/select", viewer="viewer01", slot=0)
    for name, rate, seconds in (("free", None, 8), ("8 Mbit/s", 1e6, 14), ("2 Mbit/s", 2.5e5, 16), ("free again", None, 40)):
        p.rate, began, levels = rate, time.monotonic(), []
        while time.monotonic() - began < seconds:
            time.sleep(1)       # one report a second, so levels change at that pace
            sender.ask("input/select", viewer="viewer01", slot=0)
            for v in (*small, big):
                got = v.since(time.monotonic() - 1.5)
                if got:
                    told = sender.ask("streams/report", viewer="viewer01", slot=v.slot, measures=dict(
                        load_ms=min(60_000, 1000 * statistics.mean(g[3] for g in got)), rtt_ms=min(60_000, 1000 * statistics.mean(max(0, g[4]) for g in got))))
                    if v is big:
                        v.quality = told["quality"]
                        v.pause = max(0, len(v.threads) / told["fps"] - .03) if told["level"] > 1 else 0
                        levels.append((round(time.monotonic() - began), told["level"]))
                    else:
                        v.pause = 1 / told["background_fps"]
        end = time.monotonic()
        got, others = big.since(end - 5), [len(v.since(end - 5)) / 5 for v in small]
        changes = [x for x, y in zip(levels, [(0, None), *levels]) if x[1] != y[1]]
        print(f"  {name:10} selected {len(got) / 5:4.1f}/s of {statistics.mean([g[2] for g in got] or [0]) / 1000:4.0f} kB, others {others[0]:.1f} and "
              f"{others[1]:.1f}/s, (second, level): {changes}", flush=True)
    for v in (big, *small):
        v._over.set()
    p.close()


def relay():
    """Sender to relay: the JPEG quality of a Stream when the way to the relay is slow, and afterwards."""
    from helpers import Desktop
    from splicesend.relay import Relay
    from splicesend.stream import Stream
    srv = server(0, share=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    p, desk = Proxy(srv.server_address[1]), Desktop(1, width=640, height=360)
    noise = random.Random(2).randbytes(640 * 360 * 4)

    class Backend(type(desk.backend())):
        n = 0

        def grab(self, m):
            self.n += 4
            return m.width, m.height, noise[self.n:] + noise[:self.n]
    r = Relay(p.port)
    publish = r.publish

    def slowly(slot, jpeg):         # the proxy slows only answers, and here the pictures are the question
        if now := rate:
            time.sleep(min(1.2, len(jpeg) / now))
            if len(jpeg) / now > 1.2:
                from splicesend.relay import RelayError
                raise RelayError("timed out")
        publish(slot, jpeg)
    r.publish, rate = slowly, None
    s = Stream(0, "mon-0", lambda: Backend(desk), r, fps=15)
    s.start()
    print("Stream to relay, JPEG quality and pictures a second:")
    for name, rate, seconds in (("free", None, 4), ("slow", 3e6, 8), ("too slow for the best quality", 1.4e5, 20), ("free again", None, 40)):
        time.sleep(seconds - 2)
        was = s.stats.sent
        time.sleep(2)
        print(f"  {name:30} quality {s.control.quality}, {(s.stats.sent - was) / 2:.1f}/s", flush=True)
    s.stop()
    p.close()
    srv.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(int(sys.argv[2]))
    import tempfile
    wanted = sys.argv[1:] or ["recover", "quality", "relay"]
    if {"recover", "quality"} & set(wanted):
        with tempfile.TemporaryDirectory() as home:
            one = Sender(free(), home)
            try:
                if "recover" in wanted:
                    recover(one)
                if "quality" in wanted:
                    quality(one)
            finally:
                one.stop()
    if "relay" in wanted:
        relay()
