"""Windows only. Does a browser window go on drawing while another window covers it, and what keeps it awake?

Opens two windows of an installed browser with a moving test page, in a profile of its own.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
from splicesend.windows import ProgramWindow  # noqa: E402

PAGE = """<title>%s</title><body style="margin:0;background:%s;font:90px sans-serif;color:#fff"><p id=n></p><canvas id=c width=600 height=300></canvas>
<script>let i=0,x=c.getContext('2d');(function f(){n.textContent=++i;x.fillStyle=`hsl(${i*7%%360} 80%% 50%%)`;x.fillRect(i*5%%600,0,60,300);requestAnimationFrame(f)})()</script>"""
EXTENDED, LAYERED, ALPHA = -20, 0x80000, 2


def main():
    exe = next(p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
    folder = Path(tempfile.mkdtemp())
    w = ProgramWindow(Path(exe).name, "browser")
    u = w._u
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    u.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_ubyte, ctypes.c_uint32]
    u.FindWindowW.restype = ctypes.c_void_p
    u.FindWindowW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    found = {}
    for name, colour in (("splice-video", "#135"), ("splice-chess", "#531")):
        (folder / f"{name}.html").write_text(PAGE % (name, colour))
        subprocess.Popen([exe, f"--app={(folder / f'{name}.html').as_uri()}", f"--user-data-dir={folder / 'profile'}", "--no-first-run", "--no-default-browser-check",
                          "--window-size=1000,650", "--window-position=0,0"])
        for _ in range(100):
            time.sleep(.2)
            hwnd = u.FindWindowW(None, name)
            if hwnd:
                break
        found[name] = hwnd
        time.sleep(2)
    video, chess = found["splice-video"], found["splice-chess"]
    print("browser", Path(exe).name, "windows", bool(video), bool(chess), flush=True)
    put = lambda h, x, y, W, H, after=0: u.SetWindowPos(h, after, x, y, W, H, 0x10)

    def speed(hwnd, seconds=3):
        last, new, shots, spent = None, 0, 0, 0
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            bounds = w._usable(hwnd)
            t = time.monotonic()
            shot = w.capture(hwnd, *bounds[:2])
            spent += time.monotonic() - t
            shots += 1
            new += last is not None and shot != last
            last = shot
            time.sleep(.01)
        return f"{new / seconds:5.1f} new pictures/s ({spent / shots * 1000:.0f} ms each)"

    def say(what, wait=4):
        time.sleep(wait)                      # the browser looks at this about once a second
        print(f"{what:62} video {speed(video)}   chess {speed(chess)}", flush=True)
    def raise_(h):                            # as a click from the phone does
        for place in (-1, -2):
            u.SetWindowPos(h, place, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)

    def opaque(h, alpha):                     # None: as it was
        style = u.GetWindowLongPtrW(h, EXTENDED)
        if alpha is None:
            u.SetWindowLongPtrW(h, EXTENDED, style & ~LAYERED)
        else:
            u.SetWindowLongPtrW(h, EXTENDED, style | LAYERED)
            u.SetLayeredWindowAttributes(h, 0, alpha, ALPHA)
        u.SetWindowPos(h, None, 0, 0, 0, 0, 0x37)
    put(video, 0, 0, 900, 600)
    put(chess, 0, 0, 1000, 700)
    raise_(chess)
    say("chess covers all of it")
    opaque(chess, 254)
    raise_(chess)
    say("254 of 255 opaque, then raised again")
    opaque(chess, None)
    raise_(video)
    say("video raised")
    for h in (video, chess):
        u.ShowWindow(h, 3)
        time.sleep(1)
    raise_(chess)
    say("both maximized, chess on top")
    opaque(chess, 254)
    raise_(video)
    raise_(chess)
    say("both maximized, chess 254 and raised again")
    opaque(chess, None)
    raise_(video)
    say("both maximized, video raised")
    raise_(chess)
    say("both maximized, chess raised")
    r = wintypes.RECT()
    for strip in (1, 2, 4):
        u.ShowWindow(chess, 9)
        time.sleep(.5)
        u.ShowWindow(chess, 3)
        time.sleep(1)
        u.GetWindowRect(chess, ctypes.byref(r))
        u.SetWindowPos(chess, None, r.left, r.top, r.right - r.left, r.bottom - r.top - 8 - strip, 0x4 | 0x10)
        say(f"both maximized, chess {strip} shorter, still maximized: {bool(u.IsZoomed(chess))}")
    subprocess.run(["taskkill", "/F", "/IM", Path(exe).name], capture_output=True)


if __name__ == "__main__":
    main()
