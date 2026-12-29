"""Launch only fixed shortcuts on the local Windows sender."""
import os
from pathlib import Path
import subprocess
import threading
import time

from .icons import preset

SHORTCUTS = frozenset(("youtube", "browser", "explorer", "discord", "ableton", "stremio"))


def open_local(key):
    if key == "youtube":
        os.startfile("https://www.youtube.com/")
    elif key == "browser":
        os.startfile("https://www.google.com/")
    elif key == "explorer":
        os.startfile(str(Path.home()))
    elif key == "discord":
        updater = Path(os.environ["LOCALAPPDATA"]) / "Discord" / "Update.exe"
        if updater.is_file():
            subprocess.Popen([str(updater), "--processStart", "Discord.exe"], cwd=updater.parent)
        else:
            os.startfile("discord://-/channels/@me")
    elif key == "ableton":
        roots = [Path(os.environ[k]) / "Ableton" for k in ("ProgramData", "ProgramFiles") if k in os.environ]
        programs = [p for root in roots for p in root.glob("Live */Program/Ableton Live *.exe") if p.is_file()]
        if not programs:
            raise FileNotFoundError
        app = max(programs, key=lambda p: p.stat().st_mtime)
        subprocess.Popen([str(app)], cwd=app.parent)
    elif key == "stremio":
        app = preset(key)
        if not app:
            raise FileNotFoundError
        subprocess.Popen([app], cwd=Path(app).parent)   # also brings it back from the tray
    else:
        raise ValueError


class Launcher:
    def __init__(self):
        self.lock = threading.Lock()
        self.last = {}

    def request(self, key, apps):
        if not isinstance(key, str) or key not in SHORTCUTS:
            raise ValueError
        with self.lock:
            # The page's last snapshot may predate an app opening.
            if any(w.get("group") == key or (key == "browser" and w.get("browser"))
                   for w in apps.listing()):
                return
            now = time.monotonic()
            if now - self.last.get(key, -100) < 8:
                return
            open_local(key)
            self.last[key] = now
