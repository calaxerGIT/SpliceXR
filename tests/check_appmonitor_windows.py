"""Windows only: move a real window onto "its own monitor" and back, with the real window calls.
There is no virtual monitor here, so the PC's only monitor plays that part. No driver, no input.
"""
import multiprocessing as mp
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


def run(full, crash):
    from splicesend.appmonitor import AppMonitors, Shell, recover
    from splicesend.monitors import Monitor
    from splicesend.popout import OneWindow
    from splicesend.vdisplay import Display
    shell = Shell()

    class Displays:
        gone = 0

        def available(self):
            return True, ""

        def add(self, w, h, hz=60):
            s = next(s for s in shell.screens() if s.primary)
            return Display(1, s.device, s.rect[0], s.rect[1], s.rect[2] - s.rect[0], s.rect[3] - s.rect[1], 60)

        def remove(self, key):
            self.gone += 1

        def close(self):
            pass
    ours, theirs = mp.Pipe()
    child = mp.Process(target=card, args=(theirs, full), daemon=True)
    child.start()
    with tempfile.TemporaryDirectory() as folder:
        journal = Path(folder) / "app-monitors.json"
        try:
            assert ours.poll(20)
            hwnd = ours.recv()
            time.sleep(.7)
            before, looks = shell.placement(hwnd), shell.frame(hwnd)
            print("before", before, looks, flush=True)
            assert before["full"] == full and before["top"]
            m = AppMonitors(Displays(), journal, None, shell, tell=lambda k, t: print("  ", k, t, flush=True))
            m.on = True
            s = m.screen(OneWindow((hwnd, child.pid), "Card", 6, lambda key: True), 0)
            began = time.monotonic()
            why = m.pull(s)
            print(f"pull {time.monotonic() - began:.2f} s, state {s.state}, {why!r}, frame {shell.frame(hwnd)}", flush=True)
            assert s.state == "monitor", why
            time.sleep(.5)
            at, pictures, reasons = None, 0, 0
            end = time.monotonic() + 3
            while time.monotonic() < end:
                at = s.monitor()
                if at is None:
                    reasons += 1
                    time.sleep(.05)
                    continue
                assert isinstance(at, Monitor)
                shot = s.grab()
                assert len(shot[2]) == shot[0] * shot[1] * 4 and shot[:2] == (at.width, at.height)
                pictures += 1
            print(f"pictures {pictures}, paused {reasons}, way {s._grab and s._grab.method}, seen {s.look()[2]}", flush=True)
            assert pictures > 10
            x, y = at.left + at.width // 2, at.top + at.height // 2
            assert s.reach(x, y, True)
            if crash:                      # forget everything, as a new start would
                m._stop.set()
                s._let_go_of_pictures()    # one program may duplicate a monitor only once
                recover(journal, shell)
            else:
                began = time.monotonic()
                s.end()
                print(f"back in {time.monotonic() - began:.2f} s", flush=True)
                assert m.displays.gone == 1
            time.sleep(.5)
            after = shell.placement(hwnd)
            print("after ", after, shell.frame(hwnd), flush=True)
            assert after == before, "not where it was"
            assert not Journal_windows(journal)
            ours.send("bye")
            child.join(5)
            assert shell.identity(hwnd) is None or shell.identity(hwnd)[0] != child.pid
        finally:
            if child.is_alive():
                child.terminate()


def Journal_windows(path):
    from splicesend.appmonitor import Journal
    return Journal(path).windows


def closing():
    """Does on_close get its time when the console window is closed?"""
    with tempfile.TemporaryDirectory() as folder:
        mark = Path(folder) / "done"
        code = ("import sys,time,ctypes,threading;sys.path.insert(0,sys.argv[1])\n"
                "import signal;signal.signal(signal.SIGBREAK,lambda *_:None)\n"
                "from splicesend.appmonitor import on_close\n"
                "def work():\n time.sleep(1.5);open(sys.argv[2],'w').write('ok')\n"
                "k=on_close(work)\n"
                "hwnd=ctypes.windll.kernel32.GetConsoleWindow()\n"
                "threading.Timer(1,lambda:ctypes.windll.user32.PostMessageW(hwnd,0x10,0,0)).start()\n"
                "time.sleep(20)")
        p = subprocess.Popen(["conhost.exe", sys.executable, "-c", code, str(Path(__file__).resolve().parent.parent / "senders"), str(mark)],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        end = time.monotonic() + 15
        while not mark.exists() and time.monotonic() < end:
            time.sleep(.1)
        print("window closed: the work was finished" if mark.exists() else "window closed: NOT finished", flush=True)
        p.kill()
        return mark.exists()


if __name__ == "__main__":
    failed = 0
    for full in (False, True):
        for crash in (False, True):
            print(f"--- maximized {full}, crash {crash}", flush=True)
            try:
                run(full, crash)
                print("PASSED", flush=True)
            except Exception as e:
                failed += 1
                print("FAILED", repr(e), flush=True)
    failed += not closing()
    sys.exit(failed)
