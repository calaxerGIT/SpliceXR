"""Windows only: move a real window onto "its own monitor" and back, with the real window calls.
There is no virtual monitor here, so a part of the PC's only monitor plays that part. No driver, no input.
"""
import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "senders"))


def card(pipe, full):
    import tkinter as tk
    root = tk.Tk()
    root.title("Splice XR app monitor test")
    root.geometry("700x450+120+90")
    root.configure(background="#336699")
    root.attributes("-topmost", True)
    root.update()
    if full:
        root.state("zoomed")
        root.update()
    n = 0

    def tick():
        nonlocal n
        n += 1
        root.configure(background=f"#33{n % 200 + 30:02x}99")
        if pipe.poll():
            root.destroy()
        else:
            root.after(30, tick)
    from splicesend.windows import _load
    pipe.send(_load()[0].GetAncestor(root.winfo_id(), 2))
    tick()
    root.mainloop()


def monitors(journal):
    """AppMonitors with a pretended monitor of its own, 1280 x 720 in the middle of the real one."""
    from splicesend.appmonitor import AppMonitors, Screen, Shell
    from splicesend.monitorgrab import MonitorGrab
    from splicesend.vdisplay import Display

    class Both(Shell):
        own = ()

        def screens(self):
            return [*super().screens(), *self.own]
    shell = Both()
    real = next(s for s in shell.screens() if s.primary)
    left, top = (real.rect[2] - 1280) // 2, (real.work[3] - 720) // 2
    spot = left, top, left + 1280, top + 720

    class Part(MonitorGrab):
        def __init__(self, device):
            super().__init__(real.device)

        def grab(self, size, area):
            assert size == (1280, 720)
            return super().grab(real.rect[2:], (area[0] + left, area[1] + top, *area[2:]))

    class Displays:
        gone = 0

        def available(self):
            return True, ""

        def add(self, w, h, hz=60):
            shell.own = Screen("OWN", spot, spot),
            return Display(1, "OWN", *spot[:2], 1280, 720, 60)

        def remove(self, key):
            self.gone += bool(shell.own)
            shell.own = ()

        def close(self):
            self.remove(1)
    m = AppMonitors(Displays(), journal, None, shell, Part, lambda k, t: print("  ", k, t, flush=True))
    m.on = True
    return m


def pull(m, hwnd, pid):
    from splicesend.popout import OneWindow
    s = m.screen(OneWindow((hwnd, pid), "Card", 6, lambda key: True), 0)
    assert s.thin(True)
    began = time.monotonic()
    why = m.pull(s)
    print(f"pull {time.monotonic() - began:.2f} s, state {s.state}, {why!r}, frame {m.shell.frame(hwnd)}", flush=True)
    assert s.state == "monitor", why
    return s


def watch(s):
    """Three seconds of pictures, and a point that belongs to the app."""
    pictures, paused, at, end = 0, 0, None, time.monotonic() + 3
    while time.monotonic() < end:
        now = s.monitor()
        if now is None:
            paused += 1
            time.sleep(.05)
            continue
        at, shot = now, s.grab()
        assert len(shot[2]) == shot[0] * shot[1] * 4 and shot[:2] == (at.width, at.height)
        pictures += 1
    print(f"pictures {pictures}, paused {paused}, way {s._grab and s._grab.method}, seen {s.look()[2]}", flush=True)
    assert pictures > 10
    assert s.reach(at.left + at.width // 2, at.top + at.height // 2, True)


def away(hwnd, pid, folder, end):
    """In a program of its own: pull the window out, and then be ended."""
    import ctypes
    import signal
    signal.signal(signal.SIGBREAK, lambda *_: None)
    m = monitors(Path(folder) / "app-monitors.json")
    pull(m, hwnd, pid)
    where = m.shell.frame(hwnd)
    (Path(folder) / "out.json").write_text(json.dumps(where))
    if end == "killed":
        os._exit(9)
    ctypes.WinDLL("user32").PostMessageW(ctypes.c_void_p(ctypes.WinDLL("kernel32").GetConsoleWindow()), 0x10, 0, 0)
    time.sleep(20)


def run(full, end):
    from splicesend.appmonitor import Journal, Shell, recover
    from splicesend.popout import OneWindow
    shell = Shell()
    ours, theirs = mp.Pipe()
    child = mp.Process(target=card, args=(theirs, full), daemon=True)
    child.start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        journal = Path(folder) / "app-monitors.json"
        try:
            assert ours.poll(20)
            hwnd = ours.recv()
            time.sleep(.7)
            before = shell.placement(hwnd)
            print("before", before, shell.frame(hwnd), flush=True)
            assert before["full"] == full and before["top"]
            if end == "sent back":
                m = monitors(journal)
                s = pull(m, hwnd, child.pid)
                time.sleep(.5)
                watch(s)
                assert Journal(journal).windows
                s.thin(False)
                began = time.monotonic()
                s.end()
                print(f"back in {time.monotonic() - began:.2f} s", flush=True)
                assert m.displays.gone == 1
                m.close()
            else:
                p = subprocess.Popen(["conhost.exe", sys.executable, __file__, "away", str(hwnd), str(child.pid), folder, end],
                                     creationflags=subprocess.CREATE_NEW_CONSOLE)
                limit = time.monotonic() + 15
                while p.poll() is None and time.monotonic() < limit:
                    time.sleep(.1)
                print("the other program has ended:", p.poll(), flush=True)
                was = json.loads((Path(folder) / "out.json").read_text())
                print("the window was at", was, flush=True)
                if end == "killed":        # and nothing but the file knows about it
                    assert Journal(journal).windows and shell.placement(hwnd) != before
                    recover(journal, shell)
                else:
                    p.kill()
            time.sleep(.5)
            after = shell.placement(hwnd)
            print("after ", after, shell.frame(hwnd), flush=True)
            assert after == before, "not where it was"
            assert not journal.exists()
            if end != "sent back":         # still thin, as after any forced end. The next time out puts that right
                assert OneWindow((hwnd, child.pid), "Card", 6, None).thin(False)
            assert not shell._u.GetWindowLongW(hwnd, -20) & 0x80000
            ours.send("bye")
            child.join(5)
            assert shell.identity(hwnd) is None or shell.identity(hwnd)[0] != child.pid
        finally:
            if child.is_alive():
                child.terminate()


if __name__ == "__main__":
    if sys.argv[1:2] == ["away"]:
        away(int(sys.argv[2]), int(sys.argv[3]), *sys.argv[4:])
    failed = 0
    for full in (False, True):
        for end in ("sent back", "killed", "console closed"):
            print(f"--- maximized {full}, {end}", flush=True)
            try:
                run(full, end)
                print("PASSED", flush=True)
            except Exception as e:
                failed += 1
                print("FAILED", repr(e), flush=True)
    sys.exit(failed)
