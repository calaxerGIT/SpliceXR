"""The programs installed on this PC, as its Start menu knows them, and which of their windows are open. Windows only.

The phone sees a name, an icon and a short code, never a path. It can only start programs that somebody at the
PC has approved, and nothing it sends becomes part of a command: a code either belongs to the list or it does not.
"""
import ctypes
import io
import os
import threading
import time
from ctypes import byref, c_int, c_uint32, c_void_p, wintypes

from PIL import Image

from .icons import code
from .sound import SoundError, _Com, _guid

I_ITEM, I_ITEM2 = _guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), _guid("7e9fb0d3-919f-4307-ab2e-9b1860310c93")
I_ENUM, I_IMAGE = _guid("70629033-e363-4a28-a567-0db78006e6d7"), _guid("bcc18b79-ba16-442f-80c4-8a59c30c463b")
ITEMS = _guid("94f60519-2850-4924-aa5a-d15e84868039")
APPS = "shell:AppsFolder"
FRESH = 60           # seconds before the list is read again
SIZE = 64
DOCUMENTS = (".url", ".htm", ".html", ".txt", ".chm", ".pdf", ".rtf", ".md")


class _Key(ctypes.Structure):
    _fields_ = [("set", type(ITEMS)), ("pid", c_uint32)]


class _Size(ctypes.Structure):
    _fields_ = [("cx", c_int), ("cy", c_int)]


TARGET = _Key(_guid("B9B4B3FC-2B51-4A42-B5D8-324146AFCF25"), 2)      # System.Link.TargetParsingPath


def _open(com, name, iid):
    make = ctypes.WinDLL("shell32").SHCreateItemFromParsingName
    make.argtypes, make.restype = [ctypes.c_wchar_p, c_void_p, c_void_p, c_void_p], ctypes.c_long
    out = c_void_p()
    if make(name, None, byref(iid), byref(out)):
        raise SoundError("not in the Start menu")
    com.held.append(out)
    return out


def _text(com, this, n, *args):
    out = c_void_p()
    com.call(this, n, *args, (c_void_p, ctypes.addressof(out)))
    try:
        return ctypes.wstring_at(out)
    finally:
        com.ole.CoTaskMemFree(out)


def installed():
    """[(name, Windows' id for it, its program or None)]"""
    found = []
    with _Com() as com:
        every = com.get(_open(com, APPS, I_ITEM), 3, (c_void_p, None), (c_void_p, ctypes.addressof(ITEMS)),
                        (c_void_p, ctypes.addressof(I_ENUM)))
        base = len(com.held)
        while len(found) < 2000:
            com.drop(base)
            item = c_void_p()
            if com.call(every, 3, (c_uint32, 1), (c_void_p, ctypes.addressof(item)), (c_void_p, None), ok=(0, 1)):
                break
            com.held.append(item)
            try:
                name = _text(com, item, 5, (c_uint32, 0))
                ident = _text(com, item, 5, (c_uint32, 0x80018001))      # its name within the folder: the app's id
            except SoundError:
                continue
            try:
                path = _text(com, com.cast(item, I_ITEM2), 17, (c_void_p, ctypes.addressof(TARGET)))
            except SoundError:           # Store apps have none
                path = None
            found.append((name, ident, path))
    return found


def draw(ident):
    """PNG bytes of the icon the Start menu shows, or None."""
    g, u = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    g.DeleteObject.argtypes = [c_void_p]
    g.GetDIBits.argtypes = [c_void_p, c_void_p, wintypes.UINT, wintypes.UINT, c_void_p, c_void_p, wintypes.UINT]
    u.GetDC.restype, u.ReleaseDC.argtypes = c_void_p, [c_void_p, c_void_p]
    from .windows import _Header
    bitmap = c_void_p()
    with _Com() as com:
        try:
            com.call(_open(com, APPS + "\\" + ident, I_IMAGE), 3, (_Size, _Size(SIZE, SIZE)), (c_int, 4),     # 4: the icon only
                     (c_void_p, ctypes.addressof(bitmap)))
        except SoundError:
            return None
        head, data = _Header(ctypes.sizeof(_Header), SIZE, -SIZE, 1, 32, 0, 0, 0, 0, 0, 0), ctypes.create_string_buffer(SIZE * SIZE * 4)
        screen = u.GetDC(None)
        try:
            rows = g.GetDIBits(screen, bitmap, 0, SIZE, data, byref(head), 0)
        finally:
            u.ReleaseDC(None, screen)
            g.DeleteObject(bitmap)
    if rows != SIZE or not any(data.raw):
        return None
    out, transparent = io.BytesIO(), any(data.raw[3::4])
    Image.frombuffer("RGBA" if transparent else "RGB", (SIZE, SIZE), data.raw, "raw", "BGRa" if transparent else "BGRX", 0, 1).save(out, "PNG")
    return out.getvalue()


def start(ident):
    os.startfile(APPS + "\\" + ident)


def useful(name, ident):
    """Manuals, links and uninstallers are in the Start menu too, but are not programs to open from a shortcut."""
    low = ident.lower()
    return bool(name.strip()) and not low.startswith(("http:", "https:")) and not low.endswith(DOCUMENTS) \
        and "uninstall" not in name.lower() and "deinstall" not in name.lower()


class NotApproved(Exception):
    """Nobody at the PC has said yes to this program."""


class Catalog:
    def __init__(self, store, find=installed, icon=draw, run=start):
        self._store, self._find, self._icon, self._run = store, find, icon, run
        self._lock, self._apps, self._read, self._icons = threading.Lock(), {}, -1e9, {}
        self._last = {}

    def _all(self, afresh=False):
        with self._lock:
            if afresh or time.monotonic() - self._read > FRESH:
                self._apps = {code("app:" + ident): (name.strip()[:80], ident, path) for name, ident, path in self._find()
                              if useful(name, ident)}
                self._read = time.monotonic()
            return self._apps

    def one(self, key):
        """(name, Windows' id, program). KeyError if it is not in the list."""
        if type(key) is not str:
            raise ValueError("id")
        return self._all()[key]

    def listing(self, windows=(), aumid=lambda card: None, afresh=False):
        """Every app with its open windows. windows: the cards of the app switcher."""
        apps, approved = self._all(afresh), set(self._store.get("approved"))
        by_path = {code(path): key for key, (_, _, path) in apps.items() if path}
        by_id = {ident.lower(): key for key, (_, ident, _) in apps.items()}
        open_, other = {}, []
        for w in windows:
            key = by_id.get((aumid(w) or "").lower()) or by_path.get(w.get("icon"))
            open_.setdefault(key, []).append(w["id"]) if key else other.append(w["id"])
        return dict(apps=[dict(id=key, name=name, approved=key in approved, windows=open_.get(key, []))
                          for key, (name, _, _) in sorted(apps.items(), key=lambda a: a[1][0].casefold())], other=other)

    def icon(self, key):
        ident = self.one(key)[1]
        with self._lock:
            if key not in self._icons:
                if len(self._icons) > 300:
                    self._icons.clear()
                self._icons[key] = self._icon(ident)
            return self._icons[key]

    def approve(self, key, on):
        if on:
            self.one(key)
        self._store.approve(key, on)

    def launch(self, key):
        """False if it was started a moment ago. NotApproved if nobody approved it."""
        name, ident, _ = self.one(key)
        if key not in self._store.get("approved"):
            raise NotApproved(name)
        with self._lock:
            now = time.monotonic()
            if now - self._last.get(key, -100) < 3:
                return False
            self._run(ident)
            self._last[key] = now
            return True
