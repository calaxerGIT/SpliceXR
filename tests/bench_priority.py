"""How the PC divides its time between screens. No PC, phone or real capture.

    python3 bench_priority.py [--before OLDER_COPY] [--others 4] [--seconds 10]

What is real: the capture, encode and publish threads, Demand and Budget.
What is simulated: 1600x900 pictures that all keep moving, no JPEG encoding, a grab that sleeps 29 to 33 ms without the
GIL, and a viewer that asks the way the phone page does. "together" means that Windows takes only one
picture at a time, the worst case. "partly" means that each other grab under way makes one 30% slower.
"apart" means that grabs do not slow each other at all. cuts: how often a minute the others had to give way.
The real PC is somewhere in between, and where is not known.
"""
import argparse
import multiprocessing
import os
import random
import statistics
import sys
import threading
import time
from pathlib import Path


def pc(root, world, others, seconds, pipe):
    sys.path[:0] = [str(Path(root) / "senders"), str(Path(root) / "sim")]
    from server import Demand
    from splicesend import priority, stream
    from splicesend.monitors import Monitor
    from splicesend.popout import Feed
    noise = os.urandom(1600 * 4) * 900
    pictures = [bytes([i]) + noise[1:] for i in range(24)]
    screen, one = Monitor("m", "Fake", 0, 0, 1600, 900, True), threading.Lock()
    asked = Demand()
    if hasattr(priority, "Budget"):
        asked.budget = priority.Budget(asked)

    class Hint:
        slot = None
    Hint.asked = asked

    under_way = []

    class Backend:
        def __init__(self):
            self.n, self.rnd = 0, random.Random(id(self))

        def monitors(self):
            return [screen]

        def grab(self, _):
            pause = self.rnd.uniform(.029, .033)
            if world == "together":
                with one:
                    time.sleep(pause)
            else:
                under_way.append(1)
                time.sleep(pause * (1 + .3 * (len(under_way) - 1) * (world == "partly")))
                under_way.pop()
            self.n += 1
            return 1600, 900, pictures[self.n % 24]

        def close(self):
            pass
    stream.encode = lambda w, h, data, **more: b"%020d" % time.monotonic_ns()    # the shared cores are too few for real ones
    slots = list(range(6, 7 + others))
    feeds = {s: Feed() for s in slots}
    came = {s: [] for s in slots}
    for s, feed in feeds.items():
        def publish(slot, jpeg, was=feed.publish):
            came[slot].append((getattr(jpeg, "taken", time.monotonic() - .04), time.monotonic()))
            was(slot, jpeg)
        feed.publish = publish
    workers = [stream.Stream(s, "m", Backend, feeds[s], fps=45, background_fps=10, priority=Hint) for s in slots]
    chosen, steer, halt = [6], [None], threading.Event()
    newer = "size" in Demand.record.__code__.co_varnames

    def look(slot):
        while not halt.is_set():
            front = chosen[0] == slot
            asked.record(slot, front, *(["phone123", .3 if front else .12] if newer else []))
            time.sleep(.035 if front else .1)
    for work in [*[w.start for w in workers], *[threading.Thread(target=look, args=(s,), daemon=True).start for s in slots]]:
        work()

    def rates(begin, end):
        return [sum(begin < t < end for _, t in came[s]) / (end - begin) for s in slots]
    time.sleep(4)
    cuts, budget = [], getattr(asked, "budget", None)

    def note():
        was = 0
        while not halt.wait(.1):
            if budget and budget._cut != was:
                was = budget._cut
                cuts.append(was)
    threading.Thread(target=note, daemon=True).start()
    time.sleep(.3)
    begin = time.monotonic()
    time.sleep(seconds)
    steady, swings = rates(begin, time.monotonic()), sum(t > begin for t in cuts) * 60 / seconds
    gaps = [b[0] - a[0] for a, b in zip(came[6], came[6][1:]) if a[1] > begin]
    first, back = [], []
    for turn in range(8):     # another screen is chosen: how long until a picture taken after that, and until it runs
        chosen[0] = slot = slots[1 + turn % others] if turn % 2 == 0 else 6
        at = time.monotonic()
        time.sleep(1.5)
        fresh = [t for taken, t in came[slot] if taken >= at]
        first.append((fresh[0] - at) * 1000)
        back.append(sum(at < t < at + 1 for _, t in came[slot]))
    halt.set()
    for w in workers:
        w.stop()
    pipe.send(dict(selected=steady[0], others=statistics.mean(steady[1:]), cuts=swings, gap50=statistics.median(gaps) * 1000, gap95=sorted(gaps)[int(len(gaps) * .95)] * 1000,
                   switch=statistics.median(first), switch_worst=max(first), first_second=statistics.mean(back)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--before")
    p.add_argument("--others", type=int, default=4)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--worlds", default="together,partly,apart")
    a = p.parse_args()
    ctx = multiprocessing.get_context("spawn")
    for world in a.worlds.split(","):
        for name, root in [*([("before", a.before)] if a.before else []), ("now", Path(__file__).resolve().parents[1])]:
            got = []
            for _ in range(a.runs):
                mine, theirs = ctx.Pipe()
                job = ctx.Process(target=pc, args=(root, world, a.others, a.seconds, theirs), daemon=True)
                job.start()
                got.append(mine.recv())
                job.join()
            print(f"{world:8} {name:6}", "  ".join(
                f"{k} {statistics.median(v):.1f} ({min(v):.1f}-{max(v):.1f})" for k in got[0] for v in [[g[k] for g in got]]), flush=True)
