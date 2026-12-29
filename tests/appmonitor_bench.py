"""Windows only: ways to capture one monitor, on a moving test card in another process, and what looking costs.
Run python tests/appmonitor_bench.py 1600x900 in a disposable environment. It may change the screen's resolution.
Numbers only. They say nothing about another PC, or about a virtual monitor.
"""
import ctypes
import json
import multiprocessing as mp
import sys
import time
from ctypes import wintypes
from time import perf_counter as clock

import capture_bench as bench
from capture_bench import marker, percentile, report


def resolution(width, height):
    class Mode(ctypes.Structure):
        _fields_ = [("name", wintypes.WCHAR * 32), ("spec", wintypes.WORD), ("driver", wintypes.WORD), ("size", wintypes.WORD),
                    ("extra", wintypes.WORD), ("fields", wintypes.DWORD), ("union", ctypes.c_byte * 16), ("a", ctypes.c_short * 5),
                    ("form", wintypes.WCHAR * 32), ("log", wintypes.WORD), ("bits", wintypes.DWORD), ("width", wintypes.DWORD),
                    ("height", wintypes.DWORD), ("flags", wintypes.DWORD), ("hz", wintypes.DWORD), ("rest", wintypes.DWORD * 8)]
    m = Mode(size=ctypes.sizeof(Mode), width=width, height=height, fields=0x180000)
    return ctypes.WinDLL("user32").ChangeDisplaySettingsW(ctypes.byref(m), 0)


def timeit(size):
    data = bytearray(size[0] * size[1] * 4)
    began = clock()
    bytes(data)
    return clock() - began


class Whole:
    """windows-capture's own duplication, if it is installed. It takes a number, not a name."""
    taken = None

    def __init__(self, device):
        from windows_capture import DxgiDuplicationSession
        self.s, self.last = DxgiDuplicationSession(), None

    def grab(self, size, area):
        frame = self.s.acquire_frame(20)
        if frame is not None:
            x, y, w, h = area
            self.last = w, h, frame.to_numpy()[y:y+h, x:x+w].tobytes()
        return self.last

    def close(self):
        self.s = None


def main():
    from splicesend.appmonitor import Shell
    from splicesend import monitorgrab
    from splicesend.monitorgrab import Blit, Duplicator
    spent = {}

    def timed(work, name):
        def run(*args, **more):
            began = clock()
            try:
                return work(*args, **more)
            finally:
                spent.setdefault(name(args), []).append(clock() - began)
        return run
    names = {8: "wait", 0: "query", 2: "release", 5: "make copy"}
    monitorgrab._com = timed(monitorgrab._com, lambda a: names.get(a[1], ("map" if len(a) > 3 else "release frame") if a[1] == 14 else "other"))
    monitorgrab._rows = timed(monitorgrab._rows, lambda a: "read")
    from splicesend.monitors import CaptureError, Monitor, ScreenBackend
    from splicesend.windows import ProgramWindow

    class Mss:
        taken = None

        def __init__(self, device):
            self.b = ScreenBackend()

        def grab(self, size, area):
            return self.b.grab(Monitor("m", "m", *area))

        def close(self):
            self.b.close()

    class Print:
        taken = None

        def __init__(self, device):
            self.w = ProgramWindow("", "card")

        def grab(self, size, area):
            seen = self.w._usable(self.hwnd)
            return self.w.capture(self.hwnd, *seen[:2])

        def close(self):
            pass

    wide, high = map(int, (sys.argv[1:] or ["1600x900"])[0].split("x"))
    shell = Shell()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)      # as phone.py does
    print("resolution change:", resolution(wide, high), flush=True)
    time.sleep(2)
    screen = next(s for s in shell.screens() if s.primary)
    print("monitor", screen, "locked", shell.locked(), "aside", shell.aside(), flush=True)
    costs = []
    for _ in range(200):
        began = clock()
        n = len(shell.windows(screen.rect))
        costs.append(clock() - began)
    print(json.dumps(dict(look_ms_p50=percentile(costs, .5), look_ms_p95=percentile(costs, .95), windows_seen=n)), flush=True)
    size = screen.rect[2] - screen.rect[0], screen.rect[3] - screen.rect[1]
    ways = dict(duplication=Duplicator, copy=Blit, mss=Mss, PrintWindow=Print, windows_capture=Whole)
    bench.order = lambda trials=2: ((t, n) for t in range(1, trials + 1) for n in (ways if t % 2 else reversed(ways)))

    def measure(name, trial, key, canvas, times, cancel):
        f = shell.frame(key[0])
        area = max(0, f[0]), max(0, f[1]), min(size[0], f[2]) - max(0, f[0]), min(size[1], f[3]) - max(0, f[1])
        samples, cost, work, late, same, errors, last = [], [], [], [], 0, 0, None
        spent.clear()
        start = clock() + 1
        end = start + 5
        try:
            way = ways[name](screen.device)
        except (CaptureError, OSError, ImportError, RuntimeError) as e:
            print(json.dumps(dict(method=name, failed=repr(e))), flush=True)
            return
        way.hwnd = key[0]
        try:
            while clock() < end and not cancel.is_set():
                began = clock()
                try:
                    shot = way.grab(size, area)
                except CaptureError as e:
                    errors += 1
                    if errors < 3:
                        print(name, e, flush=True)
                    time.sleep(.05)
                    continue
                at = clock()
                if shot is None or shot is last:
                    same += 1
                    continue
                last = shot
                number = marker(shot[2], shot[0], shot[1])
                if start <= at < end:
                    cost.append(at - began)
                    if hasattr(way, "work"):
                        work.append(way.work)
                    if way.taken and number is not None and times[number]:
                        late.append(at - (time.monotonic() - way.taken) - times[number])
                samples.append((number, at))
                time.sleep(max(0, 1/60 - (clock() - began)))
        finally:
            way.close()
        if spent:
            print("  each step, ms p50", {k: percentile(v, .5) for k, v in spent.items()}, flush=True)
        stats = report(times[:], samples, start, end)
        print(json.dumps(dict(trial=trial, method=name, size=f"{area[2]}x{area[3]}", grab_ms_p50=percentile(cost, .5),
                              grab_ms_p95=percentile(cost, .95), work_ms_p50=percentile(work, .5),
                              work_ms_p95=percentile(work, .95), told_time_minus_drawn_ms_p50=percentile(late, .5), unchanged=same,
                              errors=errors, **stats)), flush=True)
    still = 0, 0, *size
    for name in ("copy", "mss"):                   # on a still screen, so without waiting for Windows to draw
        way, costs = ways[name](screen.device), []
        for _ in range(60):
            began = clock()
            way.grab(size, still)
            costs.append(clock() - began)
            time.sleep(.01)
        way.close()
        print(json.dumps(dict(method=name, still=True, size=f"{size[0]}x{size[1]}", grab_ms_p50=percentile(costs, .5),
                              grab_ms_p95=percentile(costs, .95))), flush=True)
    print("a copy of that many bytes in memory, ms p50", percentile([timeit(size) for _ in range(30)], .5), flush=True)
    bench.run_trials(mp.get_context("spawn"), size[0] - 16, size[1] - 90, measure)


if __name__ == "__main__":
    main()
