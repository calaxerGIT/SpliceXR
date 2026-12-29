"""How evenly pictures appear on the phone page, over a simulated network. No PC, phone or real capture.

    python3 bench_pacing.py [--before OLDER_COPY] [--modes latency,balanced,smooth] [--runs 3] ...

What is real: the capture, encode and publish threads, the relay, phone.py's server and the page in Chrome.
What is simulated: a 1600x900 picture whose content moves every time, a grab that sleeps 29 to 33 ms
without the GIL, and a stand-in for Tailscale Serve that adds the way there and back, jitter and a shared
download speed. --switch shares three moving screens instead and selects them in turn: how long until the
newly selected one shows a full size picture. It does not simulate lost packets, Safari, Wi-Fi power saving or a busy PC.
"""
import argparse
import asyncio
import json
import logging
import multiprocessing
import os
import random
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

LOGIN = "bench@example.com"
# Runs inside the page: notes when each picture could first be seen, which is the display refresh after it was drawn.
WATCH = """
(()=>{
 const seen=window.seen=[],body=Response.prototype.blob,decode=window.createImageBitmap,draw=CanvasRenderingContext2D.prototype.drawImage,raf=window.requestAnimationFrame
 window.ready=[]
 Response.prototype.blob=async function(){const b=await body.call(this);b.n=Number(this.headers.get('Frame'));return b}
 window.createImageBitmap=async(b,...a)=>{const p=await decode(b,...a);if(b.n){p.n=b.n;ready.push([b.n,performance.timeOrigin+performance.now(),p.width])}return p}
 let at=0,waiting=0
 window.requestAnimationFrame=f=>raf(t=>{at=t;try{f(t)}finally{at=0}})
 CanvasRenderingContext2D.prototype.drawImage=function(p,...a){if(p.n&&this.canvas.parentNode?.id==='solo'){if(at)note(p.n,at);else waiting=p.n}return draw.call(this,p,...a)}
 const note=(n,t)=>{const last=seen.at(-1),w=performance.timeOrigin+t;if(last&&last[1]===w)last[0]=n;else seen.push([n,w])}
 const step=t=>{if(waiting){note(waiting,t);waiting=0}raf(step)};raf(step)
})()
"""

# Selects the next screen every 1.5 s. Answers with the ms until each showed a picture larger than a preview.
SWITCH = """async times=>{
 const took=[],next=()=>new Promise(requestAnimationFrame)
 for(let n=1;n<=times;n++){
  const s=T.S[n%3],start=performance.now();T.select(n%3)
  while(!(s.live?.width>640)&&performance.now()-start<4000)await next()
  took.push(performance.now()-start)
  while(performance.now()-start<1500)await next()}
 return took}"""


def pc(root, pipe, low, high, seconds, seed, fps, screens):
    """The PC: one moving screen, shared the way phone.py does it."""
    sys.path[:0] = [str(Path(root) / "senders"), str(Path(root) / "sim")]
    import phone
    from PIL import Image, ImageDraw
    from splicesend import stream
    from splicesend.monitors import Monitor
    from splicesend.relay import Relay
    rnd = random.Random(seed)
    wide = Image.effect_noise((110, 45), 45).resize((2200, 900), Image.Resampling.BICUBIC).convert("RGB")
    pen = ImageDraw.Draw(wide)
    for _ in range(70):       # about 95 KB as a moving JPEG, 50 KB as a smaller one
        pen.text((rnd.randrange(2200), rnd.randrange(900)), "Moving words and lines", fill=(255, 255, 80))
    # Different objects with different pixels, so that each JPEG can be traced to the grab it came from.
    pictures = [wide.crop((x * 9, 0, x * 9 + 1600, 900)).convert("RGBA").tobytes("raw", "BGRA") for x in range(48)]
    grabbed, stamps, numbers = {}, {}, {}
    screen = Monitor("m", "Fake", 0, 0, 1600, 900, True)

    class Backend:
        count = 0

        def monitors(self):
            return [screen]

        def grab(self, _):
            data = pictures[self.count % len(pictures)]
            Backend.count += 1
            grabbed[id(data)] = time.time() * 1000
            time.sleep(rnd.uniform(low, high))
            return 1600, 900, data

        def close(self):
            pass

    make = stream.encode

    def encode(w, h, data, **more):
        at = grabbed[id(data)]
        jpeg = make(w, h, data, **more)
        stamps[hash(bytes(jpeg))] = at
        return jpeg
    stream.encode = encode
    relay = phone.server(0, share=True)
    publish = relay.desk.publish

    def noted(i, data, *more):
        publish(i, data, *more)
        numbers[relay.desk.screens[i]["number"]] = stamps.get(hash(bytes(data)))
    relay.desk.publish = noted
    folder = Path(tempfile.mkdtemp())
    html = (Path(root) / "senders/room/index.html").read_text(encoding="utf-8")
    (folder / "index.html").write_text(html.replace("function watch(now){", "window.T={S,openOne,select};\nfunction watch(now){"), encoding="utf-8")
    phone.ROOM = folder
    srv = phone.phone_server(relay.desk, LOGIN, port=0, mirror=phone.Mirror())
    srv.origin, srv.screens = "http://x", screens
    hint = phone.Priority(relay.server_address[1])
    hint.asked = relay.desk.asked
    if hasattr(phone, "Budget"):
        relay.desk.asked.budget = phone.Budget(relay.desk.asked)
    workers = [stream.Stream(n, "m", Backend, Relay(relay.server_address[1]), fps=fps, background_fps=10, priority=hint) for n in range(screens)]
    for s in (relay, srv):
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
    for w in workers:
        w.start()
    pipe.send(srv.server_address[1])
    pipe.recv()
    for w in workers:
        w.stop()
    pipe.send((numbers, vars(workers[0].stats)))


class Link:
    """Tailscale Serve and the network behind it. Answers share one download speed."""

    def __init__(self, port, trip, jitter, mbit, seed):
        self.port, self.way, self.jitter, self.rate = port, trip / 2, jitter, mbit * 1e6 / 8
        self.free, self.rnd = 0, random.Random(seed)

    def late(self):   # usually a few ms, now and then a hiccup
        more = abs(self.rnd.gauss(0, self.jitter))
        return self.way + more + (self.jitter * 4 if self.rnd.random() < .02 else 0)

    async def serve(self, reader, writer):
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                lines = [x for x in head.split(b"\r\n") if not x.lower().startswith((b"connection:", b"tailscale-"))]
                size = next((int(x.split(b":")[1]) for x in lines if x.lower().startswith(b"content-length:")), 0)
                body = await reader.readexactly(size)
                await asyncio.sleep(self.late())
                r, w = await asyncio.open_connection("127.0.0.1", self.port)
                w.write(b"\r\n".join([lines[0], b"Tailscale-User-Login: " + LOGIN.encode(), b"Connection: close", *lines[1:]]) + body)
                answer = await r.read()
                w.close()
                top, _, rest = answer.partition(b"\r\n\r\n")
                top = top.replace(b"HTTP/1.0", b"HTTP/1.1", 1) + b"\r\n\r\n"
                late = self.late()
                for part in [top, *[rest[i:i + 12000] for i in range(0, len(rest), 12000)]]:
                    now = time.monotonic()
                    self.free = max(self.free, now) + len(part) / self.rate
                    asyncio.get_running_loop().call_at(self.free + late, writer.write, part)
                    if self.free - now > .004:          # lets other answers take turns on the link
                        await asyncio.sleep(self.free - now)
                await asyncio.sleep(max(0, self.free + late - time.monotonic()) + .001)
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            writer.close()


def network(port, pipe, *shape):
    logging.disable()      # requests that the page gave up
    async def main():
        link = Link(port, *shape)
        srv = await asyncio.start_server(link.serve, "127.0.0.1", 0, limit=1 << 22)
        pipe.send(srv.sockets[0].getsockname()[1])
        await srv.serve_forever()
    asyncio.run(main())


def judge(seen, ready, numbers, start):
    shown = [(n, t, numbers[n]) for n, t in seen if numbers.get(n) and t > start]
    came = {n: t for n, t, _ in ready if t > start}
    small = [w < 1280 for _, t, w in ready if t > start]
    gaps = [b[1] - a[1] for a, b in zip(shown, shown[1:])]
    middle = statistics.median(gaps)
    late = [t - taken for _, t, taken in shown]
    # The difference between how far apart two pictures were taken and how far apart they were shown.
    uneven = [abs(gap - (b[2] - a[2])) for gap, a, b in zip(gaps, shown, shown[1:])]
    hold = [t - came[n] for n, t, _ in shown if n in came]
    cut = lambda v, f: sorted(v)[int((len(v) - 1) * f)]
    made = [n for n in numbers if numbers[n] and start < numbers[n] < shown[-1][2]]
    return dict(fps=len(gaps) / (shown[-1][1] - shown[0][1]) * 1000, gap50=middle, gap95=cut(gaps, .95),
                long=100 * sum(g > 1.5 * middle + 2 for g in gaps) / len(gaps),
                uneven=statistics.mean(uneven), uneven95=cut(uneven, .95), delay=statistics.median(late), delay95=cut(late, .95),
                hold=statistics.mean(hold), hold_max=max(hold), small=100 * sum(small) / len(small), lost=100 * (1 - len(shown) / max(1, len(made))))


def busy():
    """(CPU seconds used by this benchmark, by everything) on Linux."""
    tick, parent, used = os.sysconf("SC_CLK_TCK"), {}, {}
    for d in Path("/proc").glob("[0-9]*"):
        try:
            v = (d / "stat").read_text().rpartition(")")[2].split()
        except OSError:
            continue
        parent[int(d.name)], used[int(d.name)] = int(v[1]), (int(v[11]) + int(v[12])) / tick
    mine = {os.getpid()}
    for _ in range(9):
        mine |= {n for n, up in parent.items() if up in mine}
    v = list(map(int, Path("/proc/stat").read_text().split("\n")[0].split()[1:9]))
    return sum(used.get(n, 0) for n in mine), (sum(v) - v[3] - v[4]) / tick


def quiet(a, *how):
    """Runs again while other programs took more than a tenth of this computer. That is not the network's doing."""
    for _ in range(a.tries):
        got, others = once(a, *how)
        if others < .1:
            return got
    print(f"  (other programs used {others:.0%} of this computer)", flush=True)
    return got


def once(a, mode, mbit, seed, play):
    ctx = multiprocessing.get_context("spawn")
    mine, theirs = ctx.Pipe()
    host = ctx.Process(target=pc, args=(a.before if mode == "before" else Path(__file__).resolve().parents[1], theirs, a.grab[0], a.grab[1], a.seconds, seed, a.fps, 3 if a.switch else 1), daemon=True)
    host.start()
    port = mine.recv()
    near, far = ctx.Pipe()
    net = ctx.Process(target=network, args=(port, far, a.trip / 1000, a.jitter / 1000, mbit, seed), daemon=True)
    net.start()
    browser = play.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/google-chrome"))
    try:
        page = browser.new_page(viewport={"width": 852, "height": 393})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(WATCH + f"localStorage.setItem('splice-screen-3','off');localStorage.setItem('splice-screen-4','off');localStorage.setItem('splice-motion','{mode.capitalize()}')")
        page.goto(f"http://127.0.0.1:{near.recv()}/")
        page.wait_for_function("window.T&&T.S[0].live", timeout=15000)
        if a.switch:
            page.wait_for_function("T.S.slice(0,3).every(s=>s.live)", timeout=15000)
            page.wait_for_timeout(3000)
            own, every = busy()
            began = time.monotonic()
            took = page.evaluate(SWITCH, a.switch)
            spent = time.monotonic() - began
            own2, every2 = busy()
            assert not errors, errors
            return dict(full=statistics.median(took), full_worst=max(took)), (every2 - every - own2 + own) / spent / os.cpu_count()
        page.evaluate("T.openOne(0)")
        page.wait_for_timeout(3000)
        start = time.time() * 1000
        own, every = busy()
        page.wait_for_timeout(a.seconds * 1000)
        seen, ready = page.evaluate("[seen,ready]")
        own2, every2 = busy()
        others = (every2 - every - own2 + own) / a.seconds / os.cpu_count()
        mine.send("stop")
        numbers, stats = mine.recv()
        assert not errors, errors
        if a.trace:
            with open(a.trace, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(mode=mode, mbit=mbit, start=start, seen=seen, ready=[[n, t, numbers.get(n)] for n, t, _ in ready])) + "\n")
        return judge(seen, ready, numbers, start), others
    finally:
        browser.close()
        net.terminate()
        host.terminate()
        net.join()
        host.join()


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--before", help="folder with an older copy, measured as the mode 'before'")
    p.add_argument("--modes", default="latency,balanced,smooth", help="which to measure")
    p.add_argument("--mbit", default="10,20,30")
    p.add_argument("--trip", type=float, default=60, help="ms there and back, without jitter")
    p.add_argument("--jitter", type=float, default=8, help="ms, standard deviation each way; 2%% of messages take 4 times this longer")
    p.add_argument("--grab", type=float, nargs=2, default=(.029, .033))
    p.add_argument("--fps", type=float, default=45)
    p.add_argument("--seconds", type=float, default=12)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--tries", type=int, default=6, help="how often to repeat a run that other programs disturbed")
    p.add_argument("--switch", type=int, default=0, metavar="TIMES", help="measure switching between screens instead")
    p.add_argument("--trace", help="add the raw times to this file")
    a = p.parse_args()
    with sync_playwright() as play:
        for mbit in map(float, a.mbit.split(",")):
            names = (["before"] if a.before else []) + a.modes.split(",")
            got = {m: [] for m in names}
            for seed in range(a.runs):          # taking turns, so that a busy moment does not hit only one of them
                for m in names:
                    got[m].append(quiet(a, m, mbit, seed, play))
            for m in names:
                print(f"{mbit:g} Mbit/s {m:9}", "  ".join(
                    f"{k} {statistics.median(v):.1f} ({min(v):.1f}-{max(v):.1f})" for k in got[m][0] for v in [[g[k] for g in got[m]]]), flush=True)
