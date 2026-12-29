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
from splicesend.popout import OneWindow  # noqa: E402
from splicesend.windows import ProgramWindow  # noqa: E402

PAGE = """<title>%s</title><body style="margin:0;background:%s;font:90px sans-serif;color:#fff"><p id=n></p><canvas id=c width=600 height=300></canvas>
<script>let i=0,x=c.getContext('2d');(function f(){n.textContent=++i;x.fillStyle=`hsl(${i*7%%360} 80%% 50%%)`;x.fillRect(i*5%%600,0,60,300);requestAnimationFrame(f)})()</script>"""
EXTENDED = -20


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
    def out(hwnd):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return OneWindow((hwnd, pid.value), "test", 6, lambda key: True)
    videos, chesses = out(video), out(chess)
    middle = lambda one: (lambda b: ((b.left + b.right) // 2, (b.top + b.bottom) // 2))(w._usable(one.key[0])[1])
    for big in (False, True):
        size = "maximized" if big else "chess larger"
        put(video, 0, 0, 900, 600)
        put(chess, 0, 0, 1000, 700)
        for h in (video, chess):
            u.ShowWindow(h, 3 if big else 9)
            time.sleep(1)
        print("a click reaches chess:", chesses.reach(*middle(chesses), True))
        say(f"{size}, before the fix")
        before = [u.GetWindowLongPtrW(h, EXTENDED) for h in (video, chess)], [str(w._usable(h)[1].top) for h in (video, chess)]
        print("thin", videos.thin(True), chesses.thin(True))
        say(f"{size}, both pulled out, nothing else touched")
        print("a click reaches the video:", videos.reach(*middle(videos), True))
        say(f"{size}, video clicked")
        print("a click reaches chess:", chesses.reach(*middle(chesses), True))
        say(f"{size}, chess clicked")
        print("back", videos.thin(False), chesses.thin(False))
        after = [u.GetWindowLongPtrW(h, EXTENDED) for h in (video, chess)], [str(w._usable(h)[1].top) for h in (video, chess)]
        print("styles and places as before:", before == after, "maximized:", bool(u.IsZoomed(video)), bool(u.IsZoomed(chess)), flush=True)
    subprocess.run(["taskkill", "/F", "/IM", Path(exe).name], capture_output=True)


if __name__ == "__main__":
    main()
