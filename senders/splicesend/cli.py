"""Command line. Nothing is captured until you name a monitor and confirm."""
import argparse
import json
import signal
import sys
import threading
import time
from pathlib import Path

from . import __version__
from .encoders import probe
from .locks import SlotBusy, acquire
from .monitors import CaptureError, ScreenBackend, unsupported_reason
from .priority import Priority
from .relay import Relay
from .stream import Stream

SLOTS = {"pc1": 0, "pc2": 1, "pc3": 2, "linux": 3}   # 4 is reserved for the iPhone
NAMES = {v: k for k, v in SLOTS.items()}


class UsageError(Exception):
    pass


def parse_mapping(pairs):
    mapping = {}
    for pair in pairs:
        name, sep, ident = pair.partition("=")
        name, ident = name.strip().lower(), ident.strip()
        if not sep or not ident:
            raise UsageError(f"'{pair}' should look like pc1=MONITOR_ID")
        if name not in SLOTS:
            raise UsageError(f"Unknown screen '{name}'. Use one of: {', '.join(SLOTS)}")
        if SLOTS[name] in mapping:
            raise UsageError(f"'{name}' was given twice")
        if ident in mapping.values():
            raise UsageError(f"Monitor {ident} was given to two screens")
        mapping[SLOTS[name]] = ident
    if not mapping:
        raise UsageError("Choose at least one monitor with --map, or use --config. Run 'list' to see them.")
    return mapping


def load_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return parse_mapping([f"{k}={v}" for k, v in data["map"].items()])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise UsageError(f"Cannot use config {path}: {e}") from e


def show(monitors, out=print):
    for m in sorted(monitors, key=lambda m: (m.left, m.top)):
        out(f"{m.id}\n    {m.label}, {m.width} x {m.height} at ({m.left}, {m.top})"
            + (", primary" if m.primary else "")
            + ("" if m.persistent else "\n    No hardware id: this id changes if the display moves"))


def confirm(mapping, monitors, yes, stdin=sys.stdin):
    known = {m.id: m for m in monitors}
    print("\nThese screens will be visible to anyone who can open your Splice XR viewer:")
    for slot, ident in sorted(mapping.items()):
        m = known.get(ident)
        print(f"  {NAMES[slot]:6} {ident}  " + (f"{m.label}, {m.width} x {m.height}" if m else
              "NOT CONNECTED, will start sharing by itself if it is plugged in"))
    if yes:
        return True
    if not stdin.isatty():
        print("Not a terminal, so nobody can confirm. Add --yes to allow it.", file=sys.stderr)
        return False
    return input("Type share to start: ").strip().lower() == "share"


def positive(kind, low, high):
    def check(text):
        v = kind(text)
        if not low <= v <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return v
    return check


_halt = threading.Event()


def halt():
    """End run() from another thread."""
    _halt.set()


def run(args, factory=ScreenBackend, banner="SHARING. View only. Press Ctrl+C to stop.", boost=None, started=None, asked=None):
    mapping = load_config(args.config) if args.config else parse_mapping(args.map or [])
    if args.save:
        Path(args.save).write_text(json.dumps(
            {"map": {NAMES[s]: i for s, i in sorted(mapping.items())}}, indent=2)+"\n", encoding="utf-8")
    backend = factory()
    try:
        monitors = backend.monitors()
    finally:
        backend.close()
    if not confirm(mapping, monitors, args.yes):
        print("Nothing was shared.")
        return 1
    held = []
    try:
        for slot in mapping:
            held.append(acquire(slot, args.port))
    except SlotBusy as e:
        for f in held:
            f.close()
        raise UsageError(f"Another sender on this computer already uses {NAMES[e.args[0]]}") from e
    halt = _halt
    halt.clear()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: halt.set())
    priority = Priority(args.port).start()
    if boost is not None:
        priority.boost = boost
    if asked is not None:
        priority.asked = asked
    streams = [Stream(slot, ident, factory, Relay(args.port), args.fps, args.idle_fps, args.max_edge,
                      args.background_fps, priority)
               for slot, ident in sorted(mapping.items())]
    if started:
        started(streams)
    print(banner, flush=True)
    for s in streams:
        s.start()
    began = time.monotonic()
    before = {s.slot: (0, 0) for s in streams}
    last = began
    while not halt.wait(.2):
        now = time.monotonic()
        if args.seconds and now-began >= args.seconds:
            break
        if now-last >= args.report:
            for s in streams:
                sent, size = s.stats.sent, s.stats.bytes
                d, b = sent-before[s.slot][0], size-before[s.slot][1]
                before[s.slot] = (sent, size)
                print(f"{NAMES[s.slot]:6} {s.stats.state:20} {d/(now-last):5.1f} fps  "
                      f"{b*8/(now-last)/1e6:6.2f} Mbit/s  quality {s.stats.quality}", flush=True)
            last = now
    clean = all([s.stop() for s in streams])
    priority.stop()
    for f in held:
        f.close()
    print("Stopped. The viewer drops these screens within 1.5 seconds." if clean
          else "Stopped, but a capture call did not return in time.", flush=True)
    return 0 if clean else 3


def build_parser():
    p = argparse.ArgumentParser(prog="splicesend", description="View-only monitor sender for Splice XR v0.4 and v0.5")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show monitors and their ids (captures nothing)")
    r = sub.add_parser("run", help="share the monitors you name")
    source = r.add_mutually_exclusive_group()
    source.add_argument("--map", action="append", metavar="SCREEN=ID", help="pc1, pc2, pc3 or linux; repeatable")
    source.add_argument("--config", help="file written earlier by --save")
    r.add_argument("--save", metavar="FILE", help="remember this mapping")
    r.add_argument("--yes", action="store_true", help="skip the confirmation question")
    r.add_argument("--port", type=positive(int, 1, 65535), default=8765, help="local relay port")
    r.add_argument("--fps", type=positive(float, 1, 60), default=15, help="limit while the screen changes")
    r.add_argument("--background-fps", type=positive(float, 1, 60), default=5,
                   help="limit for the other screens while the viewer favours one (relay v0.5)")
    r.add_argument("--idle-fps", type=positive(float, 1, 60), default=4, help="check rate while it is still")
    r.add_argument("--max-edge", type=positive(int, 320, 1280), default=1280)
    r.add_argument("--report", type=positive(float, .2, 3600), default=5, help="seconds between status lines")
    r.add_argument("--seconds", type=positive(float, .1, 1e6), help="stop by itself after this long")
    sub.add_parser("encoders", help="test which H.264, H.265 and AV1 encoders work (needs ffmpeg)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "encoders":
            for codec, maker, name, fps, note in probe():
                print(f"{codec:6} {maker:13} {name:12} " + (f"{fps:6.0f} fps at 1080p" if fps else f"unavailable: {note}"))
            return 0
        reason = unsupported_reason()
        if reason:
            raise UsageError(reason)
        if args.command == "list":
            backend = ScreenBackend()
            try:
                show(backend.monitors())
            finally:
                backend.close()
            return 0
        return run(args)
    except (UsageError, CaptureError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
