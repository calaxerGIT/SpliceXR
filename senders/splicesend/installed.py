"""The apps in this PC's Start menu and on its taskbar, so the phone can open any of them. Windows only.

The phone sees a name and a short code. It can only ask for a code from this list, never for a path,
a command or arguments. The list stays in memory.
"""
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from .icons import code

# Windows gives programs in these folders as {code}\\rest.
FOLDERS = {"{6D809377-6AF0-444B-8957-A3773F02200E}": "ProgramW6432", "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": "ProgramFiles(x86)",
           "{905E63B6-C1BF-494E-B29C-65B732D3D21A}": "ProgramFiles", "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": "WINDIR"}
SYSTEM = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}"
NOT_APPS = re.compile(r"\b(uninstall|readme|read me|release notes|licen[cs]e)\b", re.I)
FILES = (".url", ".chm", ".txt", ".htm", ".html", ".pdf", ".rtf")
FRESH = 120      # seconds before the list is read again


def ask(command):
    shell = Path(os.environ["WINDIR"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    out = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command",
                          "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json -Compress @(" + command + ")"],
                         capture_output=True, timeout=30, check=True, creationflags=0x08000000).stdout   # no window
    found = json.loads(out.decode("utf-8-sig") or "[]")
    return found if isinstance(found, list) else [found]


def read():
    """[(name, Windows' own ID)], from the command behind the Start menu's list."""
    return [(a["Name"], a["AppID"]) for a in ask("Get-StartApps | Select-Object Name,AppID")]


def read_pins():
    """[(name, shortcut file, its program or None)] for what is pinned to the taskbar."""
    # A program started with arguments may be a browser or Python running something else, so it is not a match.
    return [(a["Name"], a["File"], a["Target"] or None) for a in ask(
        "$s=New-Object -ComObject WScript.Shell; "
        "Get-ChildItem -LiteralPath (Join-Path $env:APPDATA 'Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar') "
        "-Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object { $l=$s.CreateShortcut($_.FullName); "
        "[pscustomobject]@{Name=$_.BaseName; File=$_.FullName; Target=$(if ($l.Arguments) {''} else {$l.TargetPath})} }")]


def program(app, env=os.environ):
    """The program file behind an ID, or None for Store apps and others that do not say."""
    head, _, rest = app.partition("\\")
    if head.upper() == SYSTEM and "WINDIR" in env:
        app = env["WINDIR"] + "\\System32\\" + rest
    elif head.upper() in FOLDERS:
        root = env.get(FOLDERS[head.upper()])
        app = root + "\\" + rest if root else ""
    return app if re.fullmatch(r"[A-Za-z]:\\.+\.exe", app, re.I) else None


def start(app):
    os.startfile(app if app.lower().endswith(".lnk") else "shell:AppsFolder\\" + app)


class Installed:
    def __init__(self, paths=None, read=read, start=start, pins=read_pins, clock=time.monotonic):
        self.paths = {} if paths is None else paths     # code: program, for the icons
        self._read, self._start, self._pins, self._clock = read, start, pins, clock
        self._lock, self._last = threading.Lock(), {}
        self._ids, self._cards, self._when, self._busy, self.failed = {}, [], None, False, False

    def _pinned(self):
        try:
            return self._pins()
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return []       # the Start menu is still worth showing

    def refresh(self):
        try:
            ids, cards, paths = {}, [], {}
            for name, app in self._read():
                if not isinstance(name, str) or not isinstance(app, str) or not name.strip() or NOT_APPS.search(name) \
                        or app.lower().startswith(("http:", "https:")) or app.lower().endswith(FILES):
                    continue
                key = "app:" + hashlib.sha256(app.lower().encode()).hexdigest()[:16]
                if key in ids:
                    continue
                path = program(app)
                if path:
                    paths[code(path)] = path
                ids[key] = app
                cards.append({"id": key, "name": name.strip()[:80], "icon": code(path) if path else None})
            names = {c["name"].casefold(): c for c in cards}
            for name, file, target in self._pinned():
                card = names.get(name.casefold())
                if not card:
                    path = program(target) if target else None
                    if path:
                        paths[code(path)] = path
                    key = "app:" + hashlib.sha256(file.lower().encode()).hexdigest()[:16]
                    ids[key], card = file, {"id": key, "name": name[:80], "icon": code(path) if path else None}
                    cards.append(card)
                card["pinned"] = True
            cards.sort(key=lambda c: (not c.get("pinned"), c["name"].casefold()))
            with self._lock:
                self._ids, self._cards, self.failed = ids, cards, False
                self.paths.update(paths)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self.failed = True
        finally:
            with self._lock:
                self._when, self._busy = self._clock(), False

    def listing(self):
        """What is known now. Reading takes a few seconds, so it happens in the background."""
        with self._lock:
            if not self._busy and (self._when is None or self._clock() - self._when > FRESH):
                self._busy = True
                threading.Thread(target=self.refresh, daemon=True).start()
            return {"ready": self._when is not None, "failed": self.failed, "apps": self._cards}

    def open(self, key):
        with self._lock:
            app = self._ids[key]
            now = self._clock()
            if now - self._last.get(key, -100) < 8:
                return
            self._start(app)
            self._last[key] = now
