"""Windows-only, local capture A/B on a moving test card owned by a child process.
Run python tests/capture_bench.py in a disposable environment with windows-capture 2.0.1.
Four pairs alternate which method goes first. No network or input injection. Add a size such as 1920x1080 for a
bigger card, and a file name to add the same result lines, which hold numbers only, to that file.
"""
import json
import math
from pathlib import Path
import sys
import multiprocessing as mp
from time import perf_counter as clock

BITS = 16


def marker(data, width, height):
    """Decode the central row of a BGRA test card. Ignore borders and incomplete repaints."""
    if width < 400 or height < 300 or len(data) != width * height * 4:
        return None
    value = 0
    for i in range(BITS + 2):
        x = (2*i + 1)*width // (2*(BITS + 2))
        v = data[(height//2 * width + x)*4]
        if 45 < v < 210:
            return None
        value |= int(v >= 210) << i
    if value & 1 == 0 or value >> (BITS+1):
        return None
    gray = value >> 1
    number = 0
    while gray:
        number ^= gray
        gray >>= 1
    return number


def percentile(values, fraction):
    return round(1000 * sorted(values)[math.ceil(len(values)*fraction)-1], 2) if values else None


def report(times, samples, start, end):
    source = {i: t for i, t in enumerate(times) if start <= t < end}
    arrivals, ages, seen = [], [], set()
    invalid = repeated = 0
    for number, at in samples:
        if not start <= at < end:
            continue
        if number not in source or at < source[number]:
            invalid += 1
        elif number in seen:
            repeated += 1
        else:
            seen.add(number)
            arrivals.append(at)
            ages.append(at-source[number])
    gaps = [b-a for a, b in zip(arrivals, arrivals[1:])]
    return dict(source_fps=round(len(source)/(end-start), 2),
                unique_fps=round(len(seen)/(end-start), 2),
                unseen=len(source)-len(seen), repeats=repeated, invalid_or_boundary=invalid,
                age_ms_p50=percentile(ages, .5), age_ms_p95=percentile(ages, .95),
                gap_ms_p95=percentile(gaps, .95))


here = Path(__file__).resolve().parent     # the copy on the owner's PC has splicesend beside this file
sys.path.insert(0, str(here if (here / "splicesend").is_dir() else here.parent / "senders"))

def order(trials=4):
    for trial in range(1, trials+1):
        pair = ("PrintWindow", "WGC")
        for name in (pair if trial % 2 else reversed(pair)):
            yield trial, name


def card(wide, high, times, ready, cancel):
    """Own the GUI and its timer in a different interpreter from the capture callbacks."""
    import ctypes
    import tkinter as tk
    from splicesend.windows import ProgramWindow
    window = ProgramWindow("", "test card")
    root = tk.Tk()
    root.title("Splice XR capture test")
    root.geometry(f"{wide}x{high}+0+0")
    root.resizable(False, False)
    # Windows does not repaint what lies beyond the screen. A bar out there keeps its old colour, and once its bit
    # changes at picture 1024 every later number reads as an old one: 1024+k as 1023-k. That looked like stale frames.
    if wide > root.winfo_screenwidth() or high > root.winfo_screenheight():
        raise SystemExit(f"A {wide}x{high} card does not fit on this {root.winfo_screenwidth()}x{root.winfo_screenheight()} screen")
    canvas = tk.Canvas(root, highlightthickness=0, background="#253858")
    canvas.pack(fill="both", expand=True)
    tile = canvas.create_rectangle(0, 0, 1, 1, outline="", fill="#6195aa")
    bars = [canvas.create_rectangle(0, 0, 1, 1, outline="") for _ in range(BITS+2)]
    root.update()
    hwnd = window._u.GetAncestor(root.winfo_id(), 2)
    if not hwnd or not window._usable(hwnd):
        raise SystemExit("Test window unavailable")

    canvas_size = canvas.winfo_width(), canvas.winfo_height()
    ready.send((hwnd, canvas_size))
    ready.close()
    number = 0
    root.protocol("WM_DELETE_WINDOW", cancel.set)
    origin = clock()

    def animate():
        nonlocal number
        if cancel.is_set() or number == len(times):
            root.destroy()
            return
        code = ((number ^ (number >> 1)) << 1) | 1  # only one bar changes each tick
        width, height = canvas.winfo_width(), canvas.winfo_height()
        left = abs((number*5) % (2*(width-120)) - (width-120))
        canvas.coords(tile, left, 0, left+120, height)
        for i, bar in enumerate(bars):
            canvas.coords(bar, i*width/len(bars), height*.42, (i+1)*width/len(bars), height*.58)
            canvas.itemconfigure(bar, fill="white" if code & (1 << i) else "black")
        times[number] = clock()
        number += 1
        # Skip missed deadlines instead of trying to catch up in a burst.
        now = clock()
        target = origin + (int((now-origin)*60)+1)/60
        root.after(max(1, math.ceil((target-now)*1000)), animate)

    timer = ctypes.windll.winmm.timeBeginPeriod(1) == 0
    try:
        animate()
        root.mainloop()
    finally:
        if timer:
            ctypes.windll.winmm.timeEndPeriod(1)
        cancel.set()


def run_trials(ctx, wide, high, measure, source=card):
    """One isolated producer per size. Transfer identity once and only share timestamps."""
    times = ctx.RawArray("d", 1 << BITS)
    cancel = ctx.Event()
    reader, writer = ctx.Pipe(duplex=False)
    process = ctx.Process(target=source, args=(wide, high, times, writer, cancel), daemon=True)
    process.start()
    writer.close()
    try:
        if not reader.poll(15):
            raise RuntimeError("Timed out waiting for test card")
        hwnd, canvas_size = reader.recv()
        for trial, name in order():
            if cancel.is_set() or not process.is_alive():
                raise RuntimeError("Card closed")
            measure(name, trial, (hwnd, process.pid), canvas_size, times, cancel)
        if cancel.is_set():
            raise RuntimeError("Cancelled")
    finally:
        reader.close()
        cancel.set()
        process.join(3)
        if process.is_alive():
            process.terminate()
            process.join()


def main():
    if sys.platform != "win32":
        raise SystemExit("Requires Windows and a local graphical session.")
    import ctypes
    from ctypes import wintypes
    sizes = [a for a in sys.argv[1:] if a.replace("x", "", 1).isdigit()]
    logs = [a for a in sys.argv[1:] if a not in sizes]
    wide, high = map(int, (sizes or ["960x540"])[0].split("x"))
    from splicesend.windows import ProgramWindow
    from splicesend.wgc import WindowCapture

    class TestCard(ProgramWindow):
        def find(self):
            handle, process = self.key
            pid = wintypes.DWORD()
            self._u.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if pid.value != process:
                return None
            bounds = self._usable(handle)
            return bounds and (handle, *bounds[:2])

    window = TestCard("", "test card")
    failures = []

    def measure(name, trial, key, canvas_size, times, cancel):
        window.key = key
        samples = []
        capture = WindowCapture(window, method=name)
        start = clock() + 1
        end = start + 6
        costs = []
        try:
            while not cancel.is_set() and clock() < end:
                began = clock()
                shot = capture.read()
                at = clock()
                if shot is None:
                    continue
                width, height, data = shot
                if start <= at < end:
                    costs.append(at-began)
                samples.append((marker(data, width, height), at))
        finally:
            capture.close()
        if not cancel.is_set():
            stats = report(times[:], samples, start, end)
            stats.update(read_ms_p50=percentile(costs, .5), read_ms_p95=percentile(costs, .95))
            line = json.dumps(dict(trial=trial, method=name, size=f"{canvas_size[0]}x{canvas_size[1]}", **stats))
            print(line, flush=True)
            for log in logs:
                with open(log, "a", encoding="utf-8") as file:
                    file.write(line + "\n")
            if not stats["unique_fps"]:
                failures.append(name + " returned no valid frames")

    run_trials(mp.get_context("spawn"), wide, high, measure)
    if failures:
        raise SystemExit("; ".join(failures))


if __name__ == "__main__":
    main()
