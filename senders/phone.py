"""Share this PC's monitors and watch them from your own phone.

View only unless you type 'control' at the start, which also lets your phone use this PC's mouse
until this window closes. There is no keyboard control.

    python phone.py            share up to three monitors, left to right
    python phone.py --local    this PC only, no phone link

The phone link uses Tailscale Serve: HTTPS, reachable only by devices signed in to your own
Tailscale account. Nothing listens on the local network or the public internet.
"""
import argparse
import json
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))
sys.path.insert(0, str(HERE))

from server import Handler, server  # noqa: E402
from splicesend import cli  # noqa: E402
from splicesend.mouse import Mouse  # noqa: E402
from splicesend.monitors import CaptureError, ScreenBackend, unsupported_reason  # noqa: E402

PHONE_PORT = 8767
FRAMES = [f"/frame/{i}" for i in range(5)]
ROOM = HERE / "room"
TYPES = {"vision.js": "text/javascript", "vision_wasm_internal.js": "text/javascript",
         "vision_wasm_internal.wasm": "application/wasm", "hand_landmarker.bin": "application/octet-stream",
         "LICENSE.txt": "text/plain; charset=utf-8", "NOTICE.txt": "text/plain; charset=utf-8"}


class ClickLog:
    """What happened to each click, in the window and in mouse-log.txt next to this file. It holds
    times, kinds, positions and results. It starts afresh each time and stops at 3000 lines."""

    def __init__(self, path):
        self._file, self._lock, self._last, self._lines = open(path, "w", encoding="utf-8"), threading.Lock(), {}, 0

    def note(self, kind, text, every=0.0):
        now = time.monotonic()
        with self._lock:
            if now - self._last.get(kind, -1e9) < every or self._lines >= 3000:
                return
            self._last[kind], self._lines = now, self._lines + 1
            line = f"{time.strftime('%H:%M:%S')} {kind}: {text}"
            try:
                self._file.write(line + "\n")
                self._file.flush()
            except OSError:
                pass
        if every == 0:
            print("mouse  " + line, flush=True)


class Phone(Handler):
    """What the phone sees. Tailscale adds the login header itself and strips any copy a client
    sends. Funnel (public) requests carry no login, so they are refused too."""

    def allowed(self):
        logins = self.headers.get_all("Tailscale-User-Login", [])
        return len(logins) == 1 and "Tailscale-Funnel-Request" not in self.headers and \
            secrets.compare_digest(logins[0].lower().encode(), self.server.login.lower().encode())

    def do_GET(self):
        if not self.allowed():
            return self.reply(status=403)
        if self.path == "/":  # the five screens in space, with this PC's real pictures
            page = (ROOM / "index.html").read_text(encoding="utf-8")
            token = json.dumps(self.server.token) if self.server.mouse else "null"
            page = page.replace("<style>", f"<script>window.spliceLive=true;window.spliceControl={token}</script><style>", 1)
            return self.reply(page.encode(), 200, "text/html; charset=utf-8")
        if self.path.startswith("/hands/") and self.path[7:] in TYPES:
            file = ROOM / "hands" / self.path[7:]
            return self.reply(file.read_bytes(), 200, TYPES[file.name]) if file.exists() else self.reply(status=404)
        if self.path == "/lab":  # the plain viewer
            page = (HERE.parent / "sim" / "index.html").read_text(encoding="utf-8")
            page = page.replace("const remote=false", "const remote=true")
            # Tailscale has already identified the viewer, so skip the viewer key form.
            head, end, tail = page.rpartition("</script>")
            page = head + "\nunlock.querySelector('input').required=false;unlock.requestSubmit()\n" + end + tail
            return self.reply(page.encode(), 200, "text/html; charset=utf-8")
        if self.path == "/check":
            return self.reply(b"{}")
        if self.path in FRAMES:
            return self.frame(int(self.path[-1]))
        self.reply(status=404)

    def do_POST(self):
        """Mouse only, and only after 'control' was typed on this PC. The token comes from our own
        page and the origin must be ours, so another site open on the phone cannot send clicks."""
        log = self.server.log
        why = None
        if not self.allowed():
            why = "not your Tailscale account"
        elif not self.server.mouse or self.path != "/mouse":
            why = "mouse control was not chosen on this PC"
        elif (self.headers.get("Origin") or "").lower().rstrip("/") != self.server.origin.lower():
            why = "it came from another address"
            log and log.note("refused", f"origin {self.headers.get('Origin')!a} instead of {self.server.origin}", 5)
        elif not secrets.compare_digest(self.headers.get("X-Splice-Control", "").encode(), self.server.token.encode()):
            why = "the page is from before the last restart, so reload it"
        if why:
            log and log.note("refused", why, 5)
            return self.reply(json.dumps({"why": why}).encode(), 403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 512:
                raise ValueError
            e = json.loads(self.rfile.read(size))
            slot = e["slot"]
            if type(slot) is not int:
                raise ValueError
            done = self.server.mouse.act(slot, e["kind"], e["x"], e["y"], e.get("dx", 0), e.get("dy", 0))
        except CaptureError as e:
            log and log.note("failed", f"{e}", 5)
            return self.reply(status=409)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            log and log.note("bad request", repr(e), 5)
            return self.reply(status=400)
        except Exception as e:
            log and log.note("failed", repr(e), 5)
            return self.reply(json.dumps({"why": "error on the PC: " + repr(e)}).encode(), 500)
        if log:
            result = {True: "done", False: "NOT accepted by Windows"}.get(done, "BLOCKED, that window runs as administrator")
            quiet = 2 if e["kind"] in ("move", "scroll") else 0
            log.note(e["kind"], f"{e['x']:.3f} {e['y']:.3f} {result}" + self.server.mouse.where(), quiet)
        if done == "admin":
            return self.reply(b'{"why":"admin"}', 409)
        self.reply(b"{}", 200 if done else 409)


def phone_server(desk, login, port=PHONE_PORT, mouse=None, origin=""):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Phone)
    srv.desk, srv.login, srv.share = desk, login, False
    srv.mouse, srv.origin, srv.token, srv.log = mouse, origin, secrets.token_urlsafe(24), None
    return srv


def find_tailscale():
    return shutil.which("tailscale") or next(
        (str(p) for p in [Path(r"C:\Program Files\Tailscale\tailscale.exe")] if p.exists()), None)


def account(status):
    """(login, address) of this PC, from `tailscale status --json`."""
    me = status.get("Self") or {}
    login = (status.get("User") or {}).get(str(me.get("UserID")), {}).get("LoginName", "")
    name = (me.get("DNSName") or "").rstrip(".")
    if status.get("BackendState") != "Running" or "@" not in login or not name:
        raise ValueError
    return login, name


def phone_link(desk, mouse=None):
    """Start the phone link. Returns the running Tailscale process, or None."""
    exe = find_tailscale()
    if not exe:
        print("\nPhone link: Tailscale is not installed on this PC. Get it from https://tailscale.com/download,\n"
              "sign in with the same account here and on the phone, then start this again.")
        return None
    try:
        login, name = account(json.loads(subprocess.run(
            [exe, "status", "--json"], capture_output=True, timeout=15, check=True).stdout))
    except (OSError, ValueError, subprocess.SubprocessError):
        print("\nPhone link: open Tailscale on this PC and sign in, then start this again.")
        return None
    srv = phone_server(desk, login, mouse=mouse, origin=f"https://{name}")
    if mouse:
        try:
            srv.log = ClickLog(HERE / "mouse-log.txt")
            srv.log.note("start", "administrator" if mouse.admin else "normal", 0.001)
        except OSError as e:
            print(f"No click log: {e}")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"\nPhone link: https://{name}/  (only for {login})\n"
          "If Tailscale prints a link below, open it once to switch on HTTPS.", flush=True)
    # In the foreground, so the link ends with this program.
    return subprocess.Popen([exe, "serve", str(PHONE_PORT)])


def main():
    p = argparse.ArgumentParser(description="Share this PC's monitors with your own phone.")
    p.add_argument("--local", action="store_true", help="no phone link")
    args = p.parse_args()
    reason = unsupported_reason()
    if reason:
        raise SystemExit(reason)
    backend = ScreenBackend()
    try:
        found = sorted(backend.monitors(), key=lambda m: (m.left, m.top))[:3]
    except CaptureError as e:
        raise SystemExit(f"Error: {e}") from e
    finally:
        backend.close()
    found_ids = {i: m.id for i, m in enumerate(found)}
    maps = [x for i, m in enumerate(found, 1) for x in ("--map", f"pc{i}={m.id}")]
    print("\nThese screens will be visible to your phone, and to anyone holding it:")
    for i, m in enumerate(found, 1):
        print(f"  pc{i}  {m.label}, {m.width} x {m.height}")
    windows = sys.platform.startswith("win") and not args.local
    print("\n  share    view only" + ("\n  control  view, and let your phone use this PC's mouse" if windows else ""))
    if not sys.stdin.isatty():
        raise SystemExit("Nothing was shared: nobody is here to confirm.")
    answer = input("Type one of these to start: ").strip().lower()
    if answer != "share" and not (windows and answer == "control"):
        raise SystemExit("Nothing was shared.")
    mouse = None
    if answer == "control":
        def now_connected():
            with_backend = ScreenBackend()
            try:
                return with_backend.monitors()
            finally:
                with_backend.close()
        mouse = Mouse(found_ids, now_connected)
    try:
        srv = server(share=True)
    except OSError as e:
        raise SystemExit("Port 8765 is busy. Close the other Splice XR window first.") from e
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("\nOn this PC: http://127.0.0.1:8765/")
    link = None if args.local else phone_link(srv.desk, mouse)
    if mouse and mouse.admin:
        print("Running as administrator, so your phone can also use administrator windows.")
    else:   # never start a browser with administrator rights
        webbrowser.open("http://127.0.0.1:8765/")
    try:
        return cli.run(cli.build_parser().parse_args(["run", "--yes", "--fps", "30", *maps]),
                       banner="SHARING. " + ("YOUR PHONE CAN USE THE MOUSE." if mouse else "View only.")
                       + " Press Ctrl+C to stop.")
    except (cli.UsageError, CaptureError) as e:
        raise SystemExit(f"Error: {e}") from e
    finally:
        if mouse:
            mouse.release()
        if link:
            link.terminate()


if __name__ == "__main__":
    sys.exit(main())
