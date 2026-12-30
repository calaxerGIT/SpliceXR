"""Windows only. How old is what the real app-window backend hands over, and does switching screens bring old pictures?

Uses the moving card of capture_bench.py in its own process. A picture's age comes from the number drawn in it.
"""
import multiprocessing as mp
import sys
import time
from collections import Counter

import capture_bench as cb


def main():
    import ctypes
    from ctypes import wintypes
    from splicesend import wgc
    from splicesend.popout import Backend, Feed
    from splicesend.windows import ProgramWindow

    class Card(ProgramWindow):
        def find(self):
            pid = wintypes.DWORD()
            self._u.GetWindowThreadProcessId(self.key[0], ctypes.byref(pid))
            bounds = self._usable(self.key[0]) if pid.value == self.key[1] else None
            return bounds and (self.key[0], *bounds[:2])

    stamps = []

    def factory(**options):             # note when Windows says that each picture was made
        capture = wgc_factory(**options)
        real = capture.event

        def event(handler):
            if handler.__name__ != "on_frame_arrived":
                return real(handler)

            def on_frame_arrived(frame, control):
                stamps.append((time.perf_counter(), frame.timespan))
                handler(frame, control)
            return real(on_frame_arrived)
        capture.event = event
        return capture
    wgc_factory = wgc._factory
    size = sys.argv[1] if len(sys.argv) > 1 else "1600x900"
    ctx = mp.get_context("spawn")
    times, cancel = ctx.RawArray("d", 1 << cb.BITS), ctx.Event()
    reader, writer = ctx.Pipe(duplex=False)
    child = ctx.Process(target=cb.card, args=(*map(int, size.split("x")), times, writer, cancel), daemon=True)
    child.start()
    hwnd, _ = reader.recv()
    window = Card("", "card")
    window.key = (hwnd, child.pid)
    feed, on = Feed(), [True]
    backend = Backend(window, feed, lambda: on[0], lambda w: wgc.WindowCapture(w, factory=factory))
    for turn in range(10):
        on[0] = True
        feed.latest()
        stamps.clear()
        ages, how, wrong, odd = [], Counter(), 0, []
        start = time.perf_counter()
        while time.perf_counter() - start < 3:
            feed.latest()
            try:
                w, h, data = backend.grab(backend.monitors()[0])
            except Exception as e:
                how[type(e).__name__ + ": " + str(e)[:50]] += 1
                time.sleep(.02)
                continue
            now, n = time.perf_counter(), cb.marker(data, w, h)
            how[backend.method] += 1
            newest = next(i for i in range(len(times)) if times[i] == 0) - 1 if turn < 0 else None
            if n is None or not times[n]:
                wrong += 1
                if len(odd) < 3:
                    odd.append((n, [data[(h//2*w + (2*i+1)*w//(2*(cb.BITS+2)))*4] for i in range(cb.BITS+2)]))
                continue
            ages.append((now - times[n], n))
        lag = [a - t/1e7 for a, t in stamps if t]
        old = [x for x in ages if x[0] > .2]
        print(f"turn {turn}: {dict(how)} new {len({n for _, n in ages})/3:.1f}/s, age median {sorted(ages)[len(ages)//2][0]*1000 if ages else -1:.0f} ms, "
              f"oldest {max(ages)[0]*1000 if ages else -1:.0f} ms, older than 200 ms: {len(old)} {[(round(a, 2), n) for a, n in old[:3]]}, unreadable {wrong} {odd}, "
              f"Windows' own stamp: median {sorted(lag)[len(lag)//2]*1000 if lag else -1:.0f}, most {max(lag)*1000 if lag else -1:.0f} ms, numbers {min(n for _, n in ages) if ages else 0}..{max(n for _, n in ages) if ages else 0}", flush=True)
        on[0] = False                   # another screen is selected for a moment
        backend.grab(backend.monitors()[0])
        time.sleep(.3)
    backend.close()
    cancel.set()
    child.join(3)


if __name__ == "__main__":
    main()
