"""Is a Sunshine host (or a fork of it, such as Apollo) on this PC, for the low-latency panel? It only looks: it never
installs, starts, configures or pairs one, and it never opens the host's own files, where its login is kept."""
import os
import re
import shutil
import socket
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PORT = 47989                    # the default. A host moved to another port reads as not running
LONGEST = 64 * 1024
NAMES = "Sunshine", "Apollo"      # Vibeshine and Vibepollo install under the name of the one they come from
VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{0,39}")
UNKNOWN = dict(installed=None, running=None, name=None, version=None, protocol=None, busy=None, paired=None)


def _clean(value):
    return value if type(value) is str and VERSION.fullmatch(value) else None


def installed():
    """(name, version), each None when not found."""
    if not sys.platform.startswith("win"):
        return ("Sunshine" if shutil.which("sunshine") else None), None
    import winreg

    def key(path):
        return winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    programs = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
    for name in NAMES:
        version, found = None, bool(programs) and (Path(programs) / name / "sunshine.exe").is_file()
        try:
            key(rf"SYSTEM\CurrentControlSet\Services\{name}Service").Close()
            found = True
        except OSError:
            pass
        if found:
            try:
                with key(rf"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{name}") as k:
                    version = _clean(winreg.QueryValueEx(k, "DisplayVersion")[0])
            except OSError:
                pass
            return name, version
    return None, None


def fetch(port=PORT, seconds=1.0):
    """The host's public description, or None. `seconds` is for everything together, also for a host that drips."""
    end, got = time.monotonic() + seconds, b""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=seconds) as s:
            s.sendall(b"GET /serverinfo HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            while b"</root>" not in got:
                left = end - time.monotonic()
                if left <= 0 or len(got) > LONGEST:
                    return None
                s.settimeout(left)
                part = s.recv(8192)
                if not part:
                    break
                got += part
    except OSError:
        return None
    head, _, body = got.partition(b"\r\n\r\n")
    return body if re.match(rb"HTTP/1\.[01] 200\b", head) else None


def parse(body):
    """What the page may know. The answer also holds the PC's name and addresses: those stay here."""
    try:
        body = body.decode("utf-8")
        if len(body) > LONGEST or "<!" in body:         # no DOCTYPE, so no entities
            return None
        root = ET.fromstring(body)
    except (ValueError, LookupError, ET.ParseError):
        return None
    state = root.findtext("state") or ""
    # NVIDIA's own old host answers here too, as MJOLNIR.
    if root.tag != "root" or root.get("status_code") != "200" or not re.fullmatch(r"(?!MJOLNIR)[A-Z]+_SERVER_(FREE|BUSY)", state):
        return None
    # Pairing belongs to a client, and without that client's certificate a host always answers 0: that says nothing.
    return dict(protocol=_clean(root.findtext("appversion")), busy=state.endswith("BUSY"),
                paired=True if root.findtext("PairStatus") == "1" else None)


class Sunshine:
    """read() never waits: it gives the last answer and looks again in the background when that is old."""

    def __init__(self, find=installed, fetch=fetch, present=10, absent=60, clock=time.monotonic):
        self._find, self._fetch, self._clock = find, fetch, clock
        self._present, self._absent = present, absent
        self._lock, self._busy, self._next, self._now = threading.Lock(), False, None, UNKNOWN

    def look(self):
        try:
            name, version = self._find()
        except OSError:
            name = version = None
        body = self._fetch()
        said = parse(body) if body else None
        return dict(UNKNOWN, installed=bool(name or said), running=bool(said), name=name, version=version, **(said or {}))

    def _work(self):
        now = UNKNOWN
        try:
            now = self.look()
        finally:
            with self._lock:
                self._now, self._busy = now, False
                self._next = self._clock() + (self._present if now["installed"] else self._absent)

    def read(self):
        with self._lock:
            if not self._busy and (self._next is None or self._clock() >= self._next):
                self._busy = True
                threading.Thread(target=self._work, name="sunshine", daemon=True).start()
            return dict(self._now)
