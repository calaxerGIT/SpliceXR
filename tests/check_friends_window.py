"""Real Windows check: the live view window opens, has its title, and goes on drawing while another window covers it.
From the repository: python tests/check_friends_window.py"""
import ctypes
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
from splicesend.friends import Friends, browser  # noqa: E402

frames = []


class Page(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/tick":
            frames.append(time.monotonic())
            body = b"{}"
        else:
            body = b"""<title>Splice XR live view</title><script>let n=0;const f=()=>{document.title='Splice XR live view';if(++n%10==0)fetch('/tick');requestAnimationFrame(f)};f()</script>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 8768), Page).serve_forever, daemon=True).start()
print("browser", browser())
user = ctypes.WinDLL("user32")


def windows():
    found = []
    each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def one(h, _):
        text = ctypes.create_unicode_buffer(200)
        user.GetWindowTextW(h, text, 200)
        if user.IsWindowVisible(h) and "Splice XR live view" in text.value:
            found.append((h, text.value))
        return True
    user.EnumWindows(each(one), 0)
    return found


friends = Friends(home=Path(tempfile.mkdtemp()))
assert friends.show() is True
end = time.monotonic() + 40
while not (windows() and len(frames) > 5) and time.monotonic() < end:
    time.sleep(.3)
print("windows", windows(), "ticks", len(frames))
assert len(windows()) == 1
assert friends.show() is False
cover = tkinter.Tk()
cover.attributes("-topmost", True)
cover.overrideredirect(True)
cover.geometry(f"{cover.winfo_screenwidth()}x{cover.winfo_screenheight()}+0+0")
until = time.monotonic() + 4
while time.monotonic() < until:
    cover.update()
    time.sleep(.02)
before = len(frames)
until = time.monotonic() + 4
while time.monotonic() < until:
    cover.update()
    time.sleep(.02)
print("frames a second while covered", (len(frames)-before)*10/4)
assert (len(frames)-before)*10/4 > 15, "it stopped drawing"
cover.destroy()
friends._open.terminate()
print("OK")
