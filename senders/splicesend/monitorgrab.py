"""Pictures of one monitor, chosen by Windows' own name for it. Windows only, with nothing extra to install.

Duplicator asks the graphics card for each new picture (DXGI desktop duplication). Blit copies the monitor's
own drawing surface, for PCs where that is refused. Neither can reach another monitor: both are opened by
device name, never by position or number.
"""
import ctypes
import sys
import time
import uuid
from ctypes import wintypes

from .monitors import CaptureError
from .windows import _Header, _blank

WAIT = 20            # milliseconds to wait for a new picture before saying that nothing changed
FIRST = .5           # seconds the first picture may take
_TIMEOUT, _LOST = 0x887A0027, 0x887A0026


class _Desc(ctypes.Structure):      # DXGI_OUTPUT_DESC
    _fields_ = [("name", wintypes.WCHAR * 32), ("rect", wintypes.RECT), ("attached", wintypes.BOOL),
                ("rotation", wintypes.UINT), ("monitor", wintypes.HANDLE)]


class _Info(ctypes.Structure):      # DXGI_OUTDUPL_FRAME_INFO
    _fields_ = [("present", ctypes.c_longlong), ("mouse", ctypes.c_longlong), ("frames", wintypes.UINT),
                ("coalesced", wintypes.BOOL), ("masked", wintypes.BOOL), ("x", wintypes.LONG), ("y", wintypes.LONG),
                ("visible", wintypes.BOOL), ("meta", wintypes.UINT), ("shape", wintypes.UINT)]


class _Texture(ctypes.Structure):   # D3D11_TEXTURE2D_DESC
    _fields_ = [(n, wintypes.UINT) for n in ("width", "height", "mips", "array", "format", "samples", "quality",
                                             "usage", "bind", "cpu", "misc")]


class _Mapped(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("row", wintypes.UINT), ("depth", wintypes.UINT)]


def _id(text):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _com(obj, index, *args, types=()):
    """Call one method of a COM object by its place in the table. Returns the code Windows gave."""
    return ctypes.WINFUNCTYPE(ctypes.c_long, *types)(index, "com")(obj, *args) & 0xffffffff


def _need(code, what):
    if code >= 0x80000000:
        raise CaptureError(f"{what}: {code:#x}")


def _rows(start, pitch, x, y, width, height):
    """Only the wanted part, as one block of bytes."""
    start += y * pitch + x * 4
    if pitch == width * 4:
        return ctypes.string_at(start, pitch * height)
    view = memoryview((ctypes.c_ubyte * (pitch * (height - 1) + width * 4)).from_address(start)).cast("B")
    return b"".join(view[i:i + width * 4] for i in range(0, pitch * height, pitch))


class Duplicator:
    """New pictures only: grab() returns the very same picture again while nothing on the monitor changed."""

    name = "duplication"

    def __init__(self, device):
        if not sys.platform.startswith("win"):
            raise CaptureError("Windows only")
        self._held, self._dup, self._last, self.taken = [], None, None, None
        self.work = 0.0      # seconds the last new picture took, without the wait for it
        self._clock = ctypes.WinDLL("kernel32")
        ticks = ctypes.c_longlong()
        self._clock.QueryPerformanceFrequency(ctypes.byref(ticks))
        self._rate = ticks.value
        try:
            self._open(device)
        except BaseException:
            self.close()
            raise

    def _new(self):
        return ctypes.c_void_p()

    def _keep(self, obj):
        self._held.append(obj)
        return obj

    def _open(self, device):
        V, P, U = ctypes.c_void_p, ctypes.POINTER, wintypes.UINT
        factory, by = self._new(), ctypes.byref
        make = ctypes.WinDLL("dxgi").CreateDXGIFactory1
        make.argtypes, make.restype = [V, P(V)], ctypes.c_long
        _need(make(_id("770aae78-f26f-4dba-a829-253c83d1b387"), by(factory)) & 0xffffffff, "graphics")
        self._keep(factory)
        output = adapter = None
        for a in range(16):
            one = self._new()
            if _com(factory, 12, a, by(one), types=(U, P(V))):
                break
            self._keep(one)
            for o in range(16):
                out, desc = self._new(), _Desc()
                if _com(one, 7, o, by(out), types=(U, P(V))):
                    break
                self._keep(out)
                if not _com(out, 7, by(desc), types=(P(_Desc),)) and desc.attached and desc.name == device:
                    adapter, output, turned = one, out, desc.rotation
        if output is None:
            raise CaptureError("that monitor is not there")
        if turned not in (0, 1):
            raise CaptureError("that monitor is turned")
        card, context, level = self._new(), self._new(), U()
        create = ctypes.WinDLL("d3d11").D3D11CreateDevice
        create.argtypes = [V, U, V, U, V, U, U, P(V), P(U), P(V)]
        create.restype = ctypes.c_long
        _need(create(adapter, 0, None, 0x20, None, 0, 7, by(card), by(level), by(context)) & 0xffffffff, "graphics card")
        self._card, self._context = self._keep(card), self._keep(context)
        newer = self._new()
        _need(_com(output, 0, _id("00cddea8-939b-4b83-a340-a685226666cc"), by(newer), types=(V, P(V))), "monitor")
        self._keep(newer)
        dup = self._new()
        _need(_com(newer, 22, card, by(dup), types=(V, P(V))), "duplication")
        self._dup, self._copy, self._size = self._keep(dup), None, None

    def _staging(self, picture):
        """A copy of the picture's kind that this program may read."""
        V, P = ctypes.c_void_p, ctypes.POINTER
        desc = _Texture()
        ctypes.WINFUNCTYPE(None, P(_Texture))(10, "com")(picture, ctypes.byref(desc))
        if desc.format != 87:                       # BGRA, eight bits each
            raise CaptureError("unexpected picture format")
        if self._copy is None or self._size != (desc.width, desc.height):
            self._size = desc.width, desc.height
            desc.mips = desc.array = desc.samples = 1
            desc.quality = desc.bind = desc.misc = 0
            desc.usage, desc.cpu = 3, 0x20000
            copy = self._new()
            _need(_com(self._card, 5, ctypes.byref(desc), None, ctypes.byref(copy), types=(P(_Texture), V, P(V))), "copy")
            self._copy = self._keep(copy)
        return self._copy

    def grab(self, size, area):
        """size: the monitor's own. area: the wanted part of it, as x, y, width, height."""
        V, P, U, by = ctypes.c_void_p, ctypes.POINTER, wintypes.UINT, ctypes.byref
        until = time.monotonic() + FIRST
        while True:
            info, found = _Info(), self._new()
            code = _com(self._dup, 8, WAIT, by(info), by(found), types=(U, P(_Info), P(V)))
            if code == _TIMEOUT:
                if self._last and self._last[0] == (size, area):
                    return self._last[1]
                if time.monotonic() > until:
                    raise CaptureError("no picture yet")
                continue
            began = time.monotonic()
            _need(code, "the monitor changed" if code == _LOST else "picture")
            picture = self._new()
            try:
                same = self._last and self._last[0] == (size, area)
                if not info.present and same:       # only the pointer moved
                    return self._last[1]
                _need(_com(found, 0, _id("6f15aaf2-d208-4e89-9ab4-489535d34f9c"), by(picture), types=(V, P(V))), "picture")
                copy = self._staging(picture)
                if self._size != tuple(size):
                    raise CaptureError("the monitor changed size")
                ctypes.WINFUNCTYPE(None, V, V)(47, "com")(self._context, copy, picture)
            finally:
                for one in (picture, found):
                    if one:
                        _com(one, 2)
                _com(self._dup, 14)
            mapped = _Mapped()
            _need(_com(self._context, 14, copy, 0, 1, 0, by(mapped), types=(V, U, U, U, P(_Mapped))), "reading")
            try:
                x, y, width, height = area
                data = _rows(mapped.data, mapped.row, x, y, width, height)
            finally:
                ctypes.WINFUNCTYPE(None, V, U)(15, "com")(self._context, copy, 0)
            if not info.present and _blank(data):   # a new duplication may begin with an empty picture
                if time.monotonic() > until:
                    raise CaptureError("no picture yet")
                continue
            self.taken = self._when(info.present if self._last else 0)   # the first one shows how it is now
            self._last, self.work = ((size, area), (width, height, data)), time.monotonic() - began
            return self._last[1]

    def _when(self, present):
        """Windows' own time for the picture, on time.monotonic()'s scale."""
        now, ticks = time.monotonic(), ctypes.c_longlong()
        self._clock.QueryPerformanceCounter(ctypes.byref(ticks))
        return now - max(0, ticks.value - present) / self._rate if present else now

    def close(self):
        held, self._held, self._dup, self._last = self._held, [], None, None
        for one in reversed(held):
            if one:
                _com(one, 2)


class Blit:
    """Copies whatever the monitor shows at that moment, whether or not it is new."""

    name = "copy"

    def __init__(self, device):
        if not sys.platform.startswith("win"):
            raise CaptureError("Windows only")
        g, H = ctypes.WinDLL("gdi32"), wintypes.HANDLE
        for f, args, res in (
                (g.CreateDCW, [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p], H),
                (g.CreateCompatibleDC, [H], H), (g.SelectObject, [H, H], H), (g.DeleteObject, [H], wintypes.BOOL),
                (g.CreateDIBSection, [H, ctypes.POINTER(_Header), wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD], H),
                (g.BitBlt, [H] + [ctypes.c_int] * 4 + [H, ctypes.c_int, ctypes.c_int, wintypes.DWORD], wintypes.BOOL),
                (g.DeleteDC, [H], wintypes.BOOL), (g.GdiFlush, [], wintypes.BOOL), (g.GetDeviceCaps, [H, ctypes.c_int], ctypes.c_int)):
            f.argtypes, f.restype = args, res
        self._g, self._size, self._bitmap, self._bits, self.taken = g, None, None, ctypes.c_void_p(), None
        self._memory = None
        self._screen = g.CreateDCW(device, device, None, None)
        if not self._screen:
            raise CaptureError("that monitor is not there")
        self._memory = g.CreateCompatibleDC(self._screen)

    def grab(self, size, area):
        g, (x, y, width, height) = self._g, area
        if (g.GetDeviceCaps(self._screen, 118), g.GetDeviceCaps(self._screen, 117)) != tuple(size):
            raise CaptureError("the monitor changed size")
        if self._size != (width, height):
            self._drop()
            head = _Header(ctypes.sizeof(_Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            self._bitmap = g.CreateDIBSection(self._screen, ctypes.byref(head), 0, ctypes.byref(self._bits), None, 0)
            if not self._bitmap:
                raise CaptureError("cannot copy that monitor")
            self._before, self._size = g.SelectObject(self._memory, self._bitmap), (width, height)
        began = time.monotonic()
        if not g.BitBlt(self._memory, 0, 0, width, height, self._screen, x, y, 0x00CC0020):
            raise CaptureError("cannot copy that monitor")
        g.GdiFlush()
        data = ctypes.string_at(self._bits, width * height * 4)
        if _blank(data):
            raise CaptureError("Empty picture")
        self.taken = began
        return width, height, data

    def _drop(self):
        if self._bitmap:
            self._g.SelectObject(self._memory, self._before)
            self._g.DeleteObject(self._bitmap)
        self._bitmap = self._size = None

    def close(self):
        self._drop()
        for one in (self._memory, self._screen):
            if one:
                self._g.DeleteDC(one)
        self._memory = self._screen = None


class MonitorGrab:
    """The best way that works for one monitor. Create, use and close it under one lock."""

    TRIES = 3        # failures in a row before the next way is used

    def __init__(self, device, ways=(Duplicator, Blit)):
        self._device, self._ways, self._way, self._failed = device, list(ways), None, 0

    def grab(self, size, area):
        try:
            if self._way is None:
                self._way = self._ways[0](self._device)
            shot = self._way.grab(size, area)
        except (CaptureError, OSError) as e:
            self.close()
            self._failed += 1
            if self._failed >= self.TRIES and len(self._ways) > 1:
                self._ways.pop(0)
                self._failed = 0
            raise e if isinstance(e, CaptureError) else CaptureError(f"cannot capture: {e}") from e
        self._failed = 0
        return shot

    @property
    def taken(self):
        """When the last picture was on the monitor, as time.monotonic() counts, or None."""
        return self._way and self._way.taken

    @property
    def method(self):
        return self._way and self._way.name

    def close(self):
        """Also the way to start over: the next grab() begins with a picture from after this moment."""
        way, self._way = self._way, None
        if way:
            way.close()
