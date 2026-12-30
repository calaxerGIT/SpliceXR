"""What streaming several windows or monitors costs this PC, and what a viewer gets. No real capture, phone or Windows.

    python tests/bench_load.py [--before OLDER_COPY] [--runs 3] [--seconds 5] [--only TEXT] [--opencv]

Real: the capture, encode and publish threads, Demand and Budget, the feeds, the relay and the HTTP server.
Synthetic: 1600x900 pictures drawn beforehand, a grab that sleeps 12 ms and copies them, and a viewer in a process
of its own that asks the way the phone page does: 3 requests on their way for the active screen, a small picture
every 100 ms for a visible one and every second for a hidden one. "slow" is a link that takes 150 ms per picture.
"away" is a phone in a pocket: nobody asks. age: from the start of the grab until the picture has arrived.
cpu: of the sender process, per second and per different picture delivered on any screen.
--opencv: with OpenCV loaded, as it is once Windows Graphics Capture has run.
"""
import argparse
import http.client
import multiprocessing
import resource
import statistics
import sys
import threading
import time
from pathlib import Path

W, H, TICK = 1600, 900, 60         # the sources change 60 times a second


def pictures(kind):
    from PIL import Image, ImageDraw
    if kind == "video":
        big = Image.effect_noise((W // 8, H // 8), 70).resize((W + 240, H), Image.Resampling.BICUBIC).convert("RGBA")
        made = [big.crop((n * 10, 0, n * 10 + W, H)) for n in range(24)]
    else:
        page = Image.new("RGBA", (W, H * 2), "#101925")
        d = ImageDraw.Draw(page)
        for y in range(0, H * 2, 18):
            d.text((20, y), f"{y:05}  The quick brown fox jumps over the lazy dog. " * 4, fill="#dfe6ff")
        made = [page.crop((0, n * 18, W, n * 18 + H)) for n in range(24 if kind == "text" else 1)]
    return [m.tobytes("raw", "BGRA") for m in made]


def viewer(port, roles, slow, seconds, pipe):
    """roles: slot -> active, visible or hidden."""
    got, ages, size, stop = {s: set() for s in roles}, [], [0], threading.Event()

    def ask(slot, headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            c.request("GET", f"/frame/{slot}", headers=headers)
            r = c.getresponse()
            data = r.read()
            if r.status == 200 and not stop.is_set():
                if slow:
                    time.sleep(.15)
                n = r.headers.get("Frame")
                if n and n not in got[slot]:
                    got[slot].add(n)
                    if r.headers.get("Taken"):
                        ages.append(time.monotonic() * 1000 - float(r.headers["Taken"]))
                size[0] += len(data)
            return r.headers.get("ETag")
        except OSError:
            time.sleep(.15)
        finally:
            c.close()

    def watch(slot, role):
        tag, base = None, {"X-Splice-Page": "bench0001"}
        while not stop.is_set():
            began = time.monotonic()
            if role == "active":
                ask(slot, {**base, "X-Splice-Size": ".5", "X-Five-Quality": "full", "X-Splice-Viewer": "bench0001"})
                continue
            tag = ask(slot, {**base, "X-Splice-Size": ".12" if role == "visible" else "0", "X-Five-Quality": "preview",
                             **({"If-None-Match": tag} if tag else {})})
            stop.wait(max(.01, (.1 if role == "visible" else 1) - (time.monotonic() - began)))
    for s, role in roles.items():
        for _ in range(3 if role == "active" else 1):
            threading.Thread(target=watch, args=(s, role), daemon=True).start()
    pipe.recv()                 # warm
    for g in got.values():
        g.clear()
    ages.clear()
    size[0] = 0
    pipe.send(1)
    time.sleep(seconds)
    stop.set()
    pipe.send(({s: len(g) / seconds for s, g in got.items()}, ages, size[0] / seconds))


def pc(root, kind, roles, slow, seconds, opencv, pipe):
    if opencv:
        import cv2  # noqa: F401
    sys.path[:0] = [str(Path(root) / "senders"), str(Path(root) / "sim")]
    import phone
    from server import server
    from splicesend.monitors import Monitor
    from splicesend.popout import Backend, Feed
    from splicesend.priority import Budget
    from splicesend.relay import Relay
    from splicesend.stream import Stream
    source, at = pictures(kind), Monitor("m", "Fake", 0, 0, W, H, True)
    relay = server(0, share=True)
    asked = relay.desk.asked
    asked.budget = Budget(asked)

    class Hint:
        slot = None
    Hint.asked = asked

    class Window:
        def __init__(self, n):
            self.n = n

        def monitor(self):
            return at

        def monitors(self):
            return [at]

        def grab(self, _=None):
            time.sleep(.012)
            now = int(time.monotonic() * TICK) + self.n * 7
            return W, H, bytes(bytearray(source[now % len(source)]))

        def close(self):
            pass
    feeds, streams = {}, []
    for s in roles:
        if s < 5:
            streams.append(Stream(s, "m", lambda s=s: Window(s), Relay(relay.server_address[1]), 45, 4, 1280, 10, Hint))
        else:
            feed = feeds[s] = Feed()
            streams.append(Stream(s, "m", lambda s=s, feed=feed: Backend(Window(s), feed), feed, fps=45, background_fps=10, priority=Hint))

    class Out:
        def feed(self, slot):
            return feeds.get(slot)
    srv = phone.watch_server(relay.desk, feeds.get(5), None, 0, Out())
    for x in (relay, srv):
        x.daemon_threads = True
        threading.Thread(target=x.serve_forever, daemon=True).start()
    for s in streams:
        s.start()
    ctx = multiprocessing.get_context("spawn")
    mine, theirs = ctx.Pipe()
    away = "away" in roles.values()
    if not away:
        job = ctx.Process(target=viewer, args=(srv.server_address[1], roles, slow, seconds, theirs), daemon=True)
        job.start()
    time.sleep(7 if away else 3)

    def rss():
        return int(Path("/proc/self/statm").read_text().split()[1]) * resource.getpagesize() / 1e6

    def counts():
        return [sum(getattr(s.stats, k) for s in streams) for k in ("captured", "encoded")]
    if not away:
        mine.send(1)
        mine.recv()
    cpu, grown, was, began = time.process_time(), rss(), counts(), time.monotonic()
    if away:
        time.sleep(seconds)
        rates, ages, size = {}, [], 0
    else:
        rates, ages, size = mine.recv()
    spent, cpu = time.monotonic() - began, time.process_time() - cpu
    taken, made = [(b - a) / spent for a, b in zip(was, counts())]
    ages.sort()

    def of(role):
        v = [rates[s] for s, r in roles.items() if r == role and rates]
        return statistics.mean(v) if v else 0
    pipe.send(dict(active_fps=of("active"), visible_fps=of("visible"), age50=ages[len(ages) // 2] if ages else 0,
                   age95=ages[int(len(ages) * .95)] if ages else 0, cpu_ms_s=cpu * 1000 / spent,
                   cpu_ms_pic=cpu * 1000 / spent / max(.01, sum(rates.values())) if rates else 0, grabs=taken, jpegs=made,
                   mbit=size * 8 / 1e6, grew_mb=rss() - grown))


def slots(*roles, first=5):
    return {first + n: r for n, r in enumerate(roles)}


CASES = {
    "1 static": ("static", slots("active"), False),
    "1 text": ("text", slots("active"), False),
    "1 video": ("video", slots("active"), False),
    "1 text slow": ("text", slots("active"), True),
    "3 text": ("text", slots("active", "visible", "visible"), False),
    "3 video": ("video", slots("active", "visible", "visible"), False),
    "3 video all active": ("video", slots("active", "active", "active"), False),
    "6 static": ("static", slots("active", *["visible"] * 2, *["hidden"] * 3), False),
    "6 text": ("text", slots("active", *["visible"] * 2, *["hidden"] * 3), False),
    "6 video": ("video", slots("active", *["visible"] * 2, *["hidden"] * 3), False),
    "3 windows hidden video": ("video", slots(*["hidden"] * 3), False),
    "3 windows away video": ("video", slots(*["away"] * 3), False),
    "3 monitors hidden video": ("video", slots(*["hidden"] * 3, first=0), False),
    "3 monitors away video": ("video", slots(*["away"] * 3, first=0), False),
    "3 monitors away static": ("static", slots(*["away"] * 3, first=0), False),
}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--before")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--seconds", type=float, default=5)
    p.add_argument("--only", default="")
    p.add_argument("--opencv", action="store_true")
    a = p.parse_args()
    ctx = multiprocessing.get_context("spawn")
    roots = [*([("before", a.before)] if a.before else []), ("now", Path(__file__).resolve().parents[1])]
    for case, (kind, roles, slow) in CASES.items():
        if a.only not in case:
            continue
        got = {name: [] for name, _ in roots}
        for _ in range(a.runs):             # in turns, so that other work on this PC disturbs both alike
            for name, root in roots:
                mine, theirs = ctx.Pipe()
                job = ctx.Process(target=pc, args=(root, kind, roles, slow, a.seconds, a.opencv, theirs))
                job.start()
                got[name].append(mine.recv())
                job.terminate()
                job.join()
        for name, runs in got.items():
            print(f"{case:24} {name:6}", "  ".join(
                f"{k} {statistics.median(v):.1f} ({min(v):.1f}-{max(v):.1f})" for k in runs[0] for v in [[r[k] for r in runs]]), flush=True)
