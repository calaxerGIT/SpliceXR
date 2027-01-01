"""The PC's own icons for programs, as small PNG pictures. Windows only.

The phone only ever sees a short code for a program, never its path, and can ask only for programs
whose windows are in the app list and for the preset shortcuts.
YouTube is a site, so its icon is the site's own, fetched the way a browser does for a bookmark.
"""
import ctypes
import hashlib
import io
import os
import threading
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

from PIL import Image

from .windows import _Header, _load

SIZE = 64
SITES = {"youtube": "https://www.google.com/s2/favicons?domain=youtube.com&sz=128"}     # fixed. The phone cannot name one


def site(key):
    """PNG bytes of a site's own icon, or None."""
    try:
        with urllib.request.urlopen(SITES[key], timeout=4) as answer:
            data = answer.read(100_001)
        if len(data) > 100_000:
            return None
        with Image.open(io.BytesIO(data), formats=("PNG", "ICO")) as im:
            if max(im.size) > 512:
                return None
            out = io.BytesIO()
            im.convert("RGBA").save(out, "PNG")
        return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def code(path):
    return hashlib.sha256(path.lower().encode()).hexdigest()[:16]


def preset(key):
    """The program behind a preset shortcut, or None."""
    if key == "explorer":
        return str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "explorer.exe")
    if key == "browser":
        text, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ask = ctypes.WinDLL("shlwapi").AssocQueryStringW
        ask.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPWSTR,
                        ctypes.POINTER(wintypes.DWORD)]
        return text.value if ask(0, 2, "https", "open", text, ctypes.byref(size)) == 0 else None
    if key == "discord" and "LOCALAPPDATA" in os.environ:
        found = list((Path(os.environ["LOCALAPPDATA"]) / "Discord").glob("app-*/Discord.exe"))
    elif key == "ableton":
        found = [p for k in ("ProgramData", "ProgramFiles") if k in os.environ
                 for p in (Path(os.environ[k]) / "Ableton").glob("Live */Program/Ableton Live *.exe")]
    elif key == "stremio" and "LOCALAPPDATA" in os.environ:      # version 5, then 4
        programs = Path(os.environ["LOCALAPPDATA"]) / "Programs"
        found = [p for p in (programs / "Stremio" / "stremio-shell-ng.exe", programs / "Stremio" / "stremio.exe",
                             programs / "LNV" / "Stremio-4" / "stremio.exe") if p.is_file()][:1]
    else:
        return None
    return str(max(found, key=lambda p: p.stat().st_mtime)) if found else None


def picture(path):
    """PNG bytes, or None if the program has no icon."""
    u, g, _, _ = _load()
    icon, H = wintypes.HANDLE(), wintypes.HANDLE
    u.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       ctypes.POINTER(H), ctypes.POINTER(wintypes.UINT), wintypes.UINT, wintypes.UINT]
    u.DrawIconEx.argtypes = [H, ctypes.c_int, ctypes.c_int, H, ctypes.c_int, ctypes.c_int, wintypes.UINT, H, wintypes.UINT]
    u.DestroyIcon.argtypes = [H]
    if len(path) >= 260 or u.PrivateExtractIconsW(path, 0, SIZE, SIZE, ctypes.byref(icon), None, 1, 0) in (0, 0xffffffff, -1) or not icon.value:
        return None
    screen = u.GetDC(None)
    dc, bits = g.CreateCompatibleDC(screen), ctypes.c_void_p()
    head = _Header(ctypes.sizeof(_Header), SIZE, -SIZE, 1, 32, 0, 0, 0, 0, 0, 0)
    bitmap = g.CreateDIBSection(dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
    try:
        if not bitmap:
            return None
        old = g.SelectObject(dc, bitmap)
        ctypes.memset(bits, 0, SIZE * SIZE * 4)
        drawn = u.DrawIconEx(dc, 0, 0, icon, SIZE, SIZE, 0, None, 3)
        g.GdiFlush()
        data = ctypes.string_at(bits, SIZE * SIZE * 4)
        g.SelectObject(dc, old)
    finally:
        if bitmap:
            g.DeleteObject(bitmap)
        g.DeleteDC(dc)
        u.ReleaseDC(None, screen)
        u.DestroyIcon(icon)
    if not drawn or data == bytes(len(data)):
        return None
    if not any(data[3::4]):   # an old icon without transparency of its own
        data = b"".join(data[i:i + 3] + (b"\xff" if any(data[i:i + 3]) else b"\0") for i in range(0, len(data), 4))
    out = io.BytesIO()
    Image.frombytes("RGBA", (SIZE, SIZE), data, "raw", "BGRa").save(out, "PNG")
    return out.getvalue()


class Icons:
    def __init__(self, paths, presets=("discord", "ableton", "stremio", "browser", "explorer"), find=preset, draw=picture, fetch=site):
        """paths: {code: program path}, filled by the app list."""
        self._paths, self._presets, self._find, self._draw = paths, presets, find, draw
        self._lock, self._done = threading.Lock(), {}
        self._fetch, self._sites, self._online = fetch, {}, threading.Lock()
        self.installed = {}   # the same for the Start menu's apps

    def get(self, name):
        """PNG bytes, or None."""
        if name in SITES:
            with self._online:      # apart from the others, which need not wait for the internet
                png, again = self._sites.get(name, (None, 0))
                if not png and time.monotonic() >= again:
                    png = self._fetch(name)
                    self._sites[name] = png, time.monotonic()+60
                return png
        with self._lock:
            path = self._find(name) if name in self._presets else self._paths.get(name) or self.installed.get(name)
            if not path:
                return None
            if path not in self._done:
                if len(self._done) > 200:
                    self._done.clear()
                self._done[path] = self._draw(path)
            return self._done[path]
