"""Whole-pipeline rate: fake moving 1080p desktops -> real encoder -> real relay on loopback.

Usage, from senders/: PYTHONPATH=.:tests:tools python tools/bench_sender.py
Capture cost is excluded because the frames are generated in memory.
"""
import resource, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"sim"))
from server import server
from helpers import mon
from sample_frames import frames
from splicesend.relay import Relay
from splicesend.stream import Stream

FRAMES = frames()


class Moving:
    def __init__(self, n):
        self.m, self.i = mon(n, width=1920, height=1080), 0
    def monitors(self):
        return [self.m]
    def grab(self, m):
        self.i += 1
        return 1920, 1080, FRAMES[self.i % len(FRAMES)]
    def close(self):
        pass


for count in (1, 4):
    for fps in (15, 30, 60):
        srv = server(0, share=True)
        threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True).start()
        streams = [Stream(i, f"mon-{i}", lambda i=i: Moving(i), Relay(srv.server_port), fps=fps) for i in range(count)]
        cpu, began = sum(resource.getrusage(resource.RUSAGE_SELF)[:2]), time.monotonic()
        for s in streams: s.start()
        time.sleep(6)
        for s in streams: s.stop()
        took = time.monotonic()-began
        cpu = sum(resource.getrusage(resource.RUSAGE_SELF)[:2])-cpu
        print(f"{count} screens, asked {fps:2} fps: got " + " ".join(f"{s.stats.sent/took:4.1f}" for s in streams)
              + f" fps, quality {min(s.stats.quality for s in streams)}, {sum(s.stats.bytes for s in streams)*8/took/1e6:5.1f} Mbit/s, {cpu/took:.2f} cores (relay included)", flush=True)
        srv.shutdown(); srv.server_close()
