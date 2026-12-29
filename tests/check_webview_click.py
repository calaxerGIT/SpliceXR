"""Real Windows only: a click reaches a program that draws its inside with WebView2, as Stremio does, and never what covers it."""
import ctypes
import subprocess
import sys
import tempfile
import time
import tkinter
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
APP = '''
import sys, webview
class Api:
    def hit(self, how): open(sys.argv[1], "a").write(how + "\\n")
webview.create_window("Splice web view test", html="""<body style="margin:0;background:#246;height:100vh"
 onclick="pywebview.api.hit('click')" oncontextmenu="pywebview.api.hit('right');return false">hello""",
 js_api=Api(), x=100, y=100, width=800, height=600)
webview.start(gui="edgechromium")
'''


def main():
    from splicesend.mouse import Mouse
    from splicesend.popout import OneWindow
    folder = Path(tempfile.mkdtemp())
    app, hits = folder / "app.py", folder / "hits.txt"
    app.write_text(APP)
    hits.touch()
    child = subprocess.Popen([sys.executable, str(app), str(hits)])
    u = ctypes.WinDLL("user32")
    u.FindWindowW.argtypes, u.FindWindowW.restype = [wintypes.LPCWSTR] * 2, wintypes.HWND
    try:
        hwnd = None
        for _ in range(100):
            hwnd = u.FindWindowW(None, "Splice web view test")
            if hwnd:
                break
            time.sleep(.3)
        assert hwnd, "the window did not open"
        time.sleep(8)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        window = OneWindow((hwnd, pid.value), "test", 6, lambda key: True)
        window.thin(True)
        mouse = Mouse({}, lambda: [], windows={6: window})
        place = window.monitor()
        inside = window._u.WindowFromPoint(wintypes.POINT(place.left + place.width // 2, place.top + place.height // 2))
        print("window:", window.program, " under the pointer:", window._program(inside))
        # Covered by something else: the click may only ever land on the chosen window, which comes forward.
        cover, stray = tkinter.Tk(), []
        cover.geometry("900x700+50+50")
        cover.bind("<Button>", stray.append)
        cover.update()
        time.sleep(1)
        print("move while covered moves nothing:", mouse.act(6, "move", .5, .5), mouse.where())
        results = [mouse.act(6, k, .5, .6) for k in ("click", "right")]
        for _ in range(30):
            cover.update()
            time.sleep(.1)
        got = hits.read_text().split()
        print("accepted:", results, " arrived:", got, " stray:", len(stray))
        assert results == [True, True] and got == ["click", "right"] and not stray
    finally:
        child.kill()


if __name__ == "__main__":
    main()
