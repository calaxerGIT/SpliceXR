"""How the PC, each stream and the way to the viewer are doing. Numbers only: no names, titles or pictures."""
import ctypes
import re
import sys
import threading
import time
from collections import deque

# What a viewer should ask for, best first: the X-Five-Quality to use and the most pictures a second
LEVELS = (dict(quality="full", fps=45, background_fps=10), dict(quality="swift", fps=45, background_fps=8),
          dict(quality="swift", fps=30, background_fps=4), dict(quality="mobile", fps=20, background_fps=2),
          dict(quality="economy", fps=12, background_fps=1))
NAMES = ("excellent", "good", "fair", "poor", "bad")
VIEWER = re.compile(r"[a-z0-9]{6,20}")
MEASURES = dict(rtt_ms=60_000, load_ms=60_000, decode_ms=10_000, draw_ms=10_000, fps=240, dropped=1_000_000)


class Adapt:
    """Which level a link can carry. Down after two bad reports, up after a run of good ones, and each step up that
    fails soon makes the next try wait twice as long, so that the picture does not keep changing. Each that lasts
    halves the wait again, and a link with room to spare gets there twice as fast."""

    def __init__(self):
        self.level = self.bad = self.good = 0
        self.need, self.raised, self.lasted = 6, -1e9, False

    def heard(self, now, load, rtt):
        """load: ms for one picture to arrive once it began, rtt: ms there and back."""
        budget = 1000 / LEVELS[self.level]["fps"]
        # Several requests are on their way at once, so a picture may take longer than one frame, but not much.
        if load > 2.5 * budget or rtt > 600:
            self.bad, self.good = self.bad + 1, 0
            if self.bad >= 2 and self.level < len(LEVELS) - 1:
                if now - self.raised < 15:
                    self.need = min(48, self.need * 2)
                self.level, self.bad, self.lasted = self.level + 1, 0, False
        elif load < 1.2 * budget and rtt < 300:
            self.good, self.bad = self.good + (2 if load < .3 * budget else 1), 0
            if self.good >= self.need and self.level:
                if self.lasted:          # the step before this one held
                    self.need = max(6, self.need // 2)
                self.level, self.good, self.raised, self.lasted = self.level - 1, 0, now, True
        else:
            self.good = self.bad = 0
        if self.raised > 0 and now - self.raised > 120:
            self.need = 6
        return self.level


class Machine:
    """Processor, memory and battery of this PC. None for what Windows will not say."""

    def __init__(self):
        self._was = None

    def read(self):
        if not sys.platform.startswith("win"):
            return dict(cpu=None, memory=None, battery=None, charging=None)
        k = ctypes.WinDLL("kernel32")
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        cpu = None
        if k.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            now = idle.value, kernel.value + user.value          # the kernel's time includes the idle time
            if self._was and now[1] > self._was[1]:
                cpu = round(1 - (now[0] - self._was[0]) / (now[1] - self._was[1]), 3)
            self._was = now

        class Memory(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"n{i}", ctypes.c_ulonglong) for i in range(7)]

        class Power(ctypes.Structure):
            _fields_ = [("line", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                        ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        m, p = Memory(ctypes.sizeof(Memory)), Power()
        memory = m.load / 100 if k.GlobalMemoryStatusEx(ctypes.byref(m)) else None
        power = k.GetSystemPowerStatus(ctypes.byref(p))
        return dict(cpu=cpu, memory=memory, battery=p.percent / 100 if power and p.percent <= 100 else None,
                    charging=bool(p.line) if power and p.line in (0, 1) else None)


class Health:
    def __init__(self, counts, streams=lambda: [], machine=None):
        """counts(): the totals per slot from phone.Speed. streams(): the running Streams, for their state."""
        self._counts, self._streams, self._machine = counts, streams, machine or Machine()
        self._lock, self._past, self._viewers = threading.Lock(), deque(maxlen=8), {}
        self._began = time.monotonic()

    def report(self, viewer, slot, measures, chosen=lambda slot: False):
        """What a viewer measured itself. Returns what it should ask for from now on.
        Each screen is judged by itself, or small pictures that arrive well would hide that the large one does not.
        One that is not chosen(slot) never gets more than the one that is, as they share the way to the viewer."""
        if type(viewer) is not str or not VIEWER.fullmatch(viewer):
            raise ValueError("viewer")
        if type(measures) is not dict or not {"rtt_ms", "load_ms"} <= set(measures) <= set(MEASURES) or \
                not all(type(v) in (int, float) and 0 <= v <= MEASURES[k] for k, v in measures.items()):
            raise ValueError("measures")
        now = time.monotonic()
        with self._lock:
            self._viewers = {k: v for k, v in self._viewers.items() if now - v["at"] < 30}
            if viewer not in self._viewers and len(self._viewers) >= 16:
                raise ValueError("too many viewers")
            v = self._viewers.setdefault(viewer, dict(screens={}))
            v.update(at=now, slot=slot, measures={k: round(n, 1) for k, n in measures.items()})
            screens = v["screens"] = {k: s for k, s in v["screens"].items() if now - s[1] < 30}
            adapt = screens.get(slot, (Adapt(),))[0]
            level = adapt.heard(now, measures["load_ms"], measures["rtt_ms"])
            screens[slot] = adapt, now
            if not chosen(slot):
                level = max([level, *(a.level for k, (a, at) in screens.items() if now - at < 10 and chosen(k))])
            v["level"] = level
        return dict(LEVELS[level], level=level, link=NAMES[level])

    def rates(self):
        """Per slot, over about the last two seconds."""
        now, counts = time.monotonic(), self._counts()
        with self._lock:
            while self._past and now - self._past[0][0] > 2.6:
                self._past.popleft()
            old = self._past[0] if self._past else None
            if not self._past or now - self._past[-1][0] > .4:
                self._past.append((now, counts))
        state, made = {}, {}
        for s in self._streams():
            state[str(s.slot)] = s.stats.state
        for slot, n in counts.items():
            o = (old[1].get(slot) if old else None) or n
            if any(n[k] < o[k] for k in ("taken", "made")):      # another window on the same screen: it counts from zero
                o = n
            d, span = {k: n[k] - o[k] for k in n}, max(.001, now - old[0]) if old else 1
            each = lambda part, count: round(1000 * d[part] / d[count], 1) if d[count] else None        # noqa: E731
            made[slot] = dict(
                state=state.get(slot, "unknown"), captured_fps=round(d["taken"] / span, 1), unique_fps=round(d["made"] / span, 1),
                sent_fps=round(d["sent"] / span, 1), mbps=round(d["bytes"] * 8 / span / 1e6, 2),
                capture_ms=each("grab", "taken"), encode_ms=each("encode", "made"),
                method=("wgc" if d.get("wgc", 0) * 2 > d["taken"] else "printwindow") if int(slot) >= 5 else "screen")
        return made

    def read(self):
        streams, now = self.rates(), time.monotonic()
        with self._lock:
            viewers = {k: dict(v["measures"], slot=v["slot"], level=v["level"], link=NAMES[v["level"]])
                       for k, v in self._viewers.items() if now - v["at"] < 10}
        for v in viewers.values():
            s = streams.get(str(v["slot"]))
            parts = s and [s["capture_ms"], s["encode_ms"], v["rtt_ms"] / 2, v["load_ms"], v.get("decode_ms")]
            # A sum of averages from two clocks. It leaves out waiting between the steps, so it is a lower limit.
            v["latency_estimate_ms"] = round(sum(parts), 1) if parts and None not in parts else None
        return dict(pc=dict(self._machine.read(), uptime_s=round(now - self._began)), streams=streams, viewers=viewers)
