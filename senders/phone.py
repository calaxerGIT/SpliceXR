"""Share this PC's monitors and watch them from your own phone. View only.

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
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))
sys.path.insert(0, str(HERE))

from server import Handler, server  # noqa: E402
from splicesend import cli  # noqa: E402
from splicesend.monitors import CaptureError, ScreenBackend, unsupported_reason  # noqa: E402

PHONE_PORT = 8767
FRAMES = [f"/frame/{i}" for i in range(5)]
ROOM = HERE / "room"
TYPES = {"vision.js": "text/javascript", "vision_wasm_internal.js": "text/javascript",
         "vision_wasm_internal.wasm": "application/wasm", "hand_landmarker.bin": "application/octet-stream",
         "LICENSE.txt": "text/plain; charset=utf-8", "NOTICE.txt": "text/plain; charset=utf-8"}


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
            page = page.replace("<style>", "<script>window.spliceLive=true</script><style>", 1)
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
        self.reply(status=403)  # view only


def phone_server(desk, login, port=PHONE_PORT):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Phone)
    srv.desk, srv.login, srv.share = desk, login, False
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


def phone_link(desk):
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
    srv = phone_server(desk, login)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"\nPhone link: https://{name}/  (only for {login})\n"
          "If Tailscale prints a link below, open it once to switch on HTTPS.", flush=True)
    # In the foreground, so the link ends with this program.
    return subprocess.Popen([exe, "serve", str(PHONE_PORT)])


def main():
    p = argparse.ArgumentParser(description="Share this PC's monitors with your own phone. View only.")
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
    maps = [x for i, m in enumerate(found, 1) for x in ("--map", f"pc{i}={m.id}")]
    if not cli.confirm(cli.parse_mapping(maps[1::2]), found, False):
        raise SystemExit("Nothing was shared.")
    try:
        srv = server(share=True)
    except OSError as e:
        raise SystemExit("Port 8765 is busy. Close the other Splice XR window first.") from e
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("\nOn this PC: http://127.0.0.1:8765/")
    link = None if args.local else phone_link(srv.desk)
    webbrowser.open("http://127.0.0.1:8765/")
    try:
        return cli.main(["run", "--yes", "--fps", "30", *maps])
    finally:
        if link:
            link.terminate()


if __name__ == "__main__":
    sys.exit(main())
