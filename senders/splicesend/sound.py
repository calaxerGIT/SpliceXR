"""What this Windows PC is playing, and the volume of each program. Windows only, no extra packages.

Listener hands out the sound of the default output device while somebody listens, and stops recording
when nobody does. It never touches a microphone. Sound is not stored and not logged.
Mixer is the PC's own volume mixer. The phone sees a program's name and a short code, never its path.
Nothing here decides who may ask. phone.py does that.
"""
import array
import ctypes
import queue
import secrets
import sys
import threading
import time
from collections import Counter
from ctypes import POINTER, byref, c_float, c_int, c_int64, c_long, c_uint32, c_void_p, c_wchar_p

RATE = 48000
BLOCK = RATE // 50 * 4          # 20 ms of 16-bit stereo
KEPT = 25                       # blocks a slow listener may be behind, then the oldest go
MOST = 3                        # listeners at once


class SoundError(Exception):
    pass


class _Guid(ctypes.Structure):
    _fields_ = [("a", c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", c_uint32), ("bytes", c_uint32),
                ("align", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("extra", ctypes.c_uint16)]


class _Entry(ctypes.Structure):
    _fields_ = [("size", c_uint32), ("usage", c_uint32), ("pid", c_uint32), ("heap", ctypes.c_size_t), ("module", c_uint32),
                ("threads", c_uint32), ("parent", c_uint32), ("priority", c_long), ("flags", c_uint32), ("exe", ctypes.c_wchar * 260)]


def _guid(text):
    h = text.replace("-", "")
    return _Guid(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16), (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:])))


ENUMERATOR, I_ENUMERATOR = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
I_CLIENT, I_CAPTURE = _guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), _guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
I_SESSIONS, I_CONTROL = _guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), _guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
I_VOLUME, I_ENDPOINT = _guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"), _guid("5CDF2C82-841E-4546-9722-0CF74078229A")


class _Com:
    """Just enough COM: call method number n of an object, and let go of everything at the end."""

    def __init__(self):
        if not sys.platform.startswith("win"):
            raise OSError("Sound works on Windows only.")
        self.ole = ctypes.WinDLL("ole32")
        self.ole.CoTaskMemFree.argtypes = [c_void_p]
        self.held = []

    def __enter__(self):
        self.began = self.ole.CoInitializeEx(None, 0) >= 0      # 0: usable from this thread without a message loop
        return self

    def __exit__(self, *_):
        self.drop(0)
        if self.began:
            self.ole.CoUninitialize()

    def drop(self, down_to):
        while len(self.held) > down_to:
            ctypes.WINFUNCTYPE(c_uint32, c_void_p)(self._method(self.held[-1], 2))(self.held[-1])
            self.held.pop()

    @staticmethod
    def _method(this, n):
        return ctypes.cast(ctypes.cast(this, POINTER(c_void_p))[0], POINTER(c_void_p))[n]

    def call(self, this, n, *args, ok=(0,)):
        """args: (type, value) pairs."""
        run = ctypes.WINFUNCTYPE(c_long, c_void_p, *[t for t, _ in args])(self._method(this, n))
        result = run(this, *[v for _, v in args])
        if result not in ok:
            raise SoundError(f"Windows sound error {result & 0xffffffff:08x}")
        return result

    def get(self, this, n, *args):
        """The object a method returns through its last argument."""
        out = c_void_p()
        self.call(this, n, *args, (c_void_p, ctypes.addressof(out)))
        self.held.append(out)
        return out

    def number(self, this, n, kind):
        out = kind()
        self.call(this, n, (c_void_p, ctypes.addressof(out)))
        return out.value

    def cast(self, this, iid):
        return self.get(this, 0, (c_void_p, ctypes.addressof(iid)))

    def device(self):
        out = c_void_p()
        result = self.ole.CoCreateInstance(byref(ENUMERATOR), None, 23, byref(I_ENUMERATOR), byref(out))
        if result:
            raise SoundError(f"Windows sound error {result & 0xffffffff:08x}")
        self.held.append(out)
        try:
            return self.get(out, 4, (c_int, 0), (c_int, 0))      # playback, the default device
        except SoundError:
            raise SoundError("This PC has no speakers or headphones to listen to.") from None

    def name(self, device):
        text = c_void_p()
        self.call(device, 5, (c_void_p, ctypes.addressof(text)))
        try:
            return ctypes.wstring_at(text)
        finally:
            self.ole.CoTaskMemFree(text)

    def part(self, device, iid):
        return self.get(device, 3, (c_void_p, ctypes.addressof(iid)), (c_uint32, 23), (c_void_p, None))


def _plain(data, channels, bits):
    """Any shared Windows format as 16-bit stereo. Only for drivers that refuse to convert by themselves."""
    if bits == 32:
        a = array.array("f", data)
        left, right = a[0::channels], a[1::channels] if channels > 1 else a[0::channels]
        out = array.array("h", bytes(len(left) * 4))
        out[0::2] = array.array("h", [int(max(-1.0, min(1.0, v)) * 32767) for v in left])
        out[1::2] = array.array("h", [int(max(-1.0, min(1.0, v)) * 32767) for v in right])
        return out.tobytes()
    a = array.array("h", data)
    out = array.array("h", bytes(len(a) // channels * 4))
    out[0::2], out[1::2] = a[0::channels], a[1::channels] if channels > 1 else a[0::channels]
    return out.tobytes()


class Listener:
    def __init__(self, note=None):
        _Com()                       # raises OSError where there is no Windows
        self._lock, self._out, self._thread = threading.Lock(), [], None
        self.rate, self.trouble, self._note = RATE, None, note or (lambda text: None)

    def open(self):
        """A queue of (rate, 16-bit stereo) blocks. None in it means that recording failed; see trouble."""
        q = queue.Queue(KEPT)
        with self._lock:
            if len(self._out) >= MOST:
                if time.monotonic() - self._out[0].began < 30:
                    raise SoundError("Too many pages are listening already.")
                old = self._out.pop(0)       # its phone may be long gone without a word
                with old.mutex:
                    old.queue.clear()
                old.put_nowait(None)
            q.began = time.monotonic()
            self._out.append(q)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="sound", daemon=True)
                self._thread.start()
        return q

    def close(self, q):
        with self._lock:
            if q in self._out:
                self._out.remove(q)

    def _give(self, item):
        with self._lock:
            for q in self._out:
                while True:
                    try:
                        q.put_nowait(item)
                        break
                    except queue.Full:
                        try:
                            q.get_nowait()
                        except queue.Empty:
                            pass

    def _run(self):
        failed = 0
        while True:
            with self._lock:
                if not self._out:
                    self._thread = None
                    return
            try:
                with _Com() as com:
                    self._record(com)
                failed = 0
            except SoundError as e:      # the device was unplugged or changed: look for the new one
                failed += 1
                self.trouble = str(e)
                self._note(f"trouble: {e}")
                if failed > 3:
                    self._give(None)
                time.sleep(min(2, .2 * failed))

    def _start(self, com, device):
        """(client, rate, channels, bits), recording what the device plays."""
        want = _Format(1, 2, RATE, RATE * 4, 4, 16, 0)
        client = com.part(device, I_CLIENT)
        begin = lambda c, flags, form: com.call(c, 3, (c_int, 0), (c_uint32, 0x20000 | flags), (c_int64, 2_000_000),  # noqa: E731
                                                (c_int64, 0), (c_void_p, form), (c_void_p, None))
        try:
            begin(client, 0x88000000, ctypes.addressof(want))    # Windows converts to our format
            return client, RATE, 2, 16
        except SoundError:
            client = com.part(device, I_CLIENT)
            form = c_void_p()
            com.call(client, 8, (c_void_p, ctypes.addressof(form)))
            try:
                own = ctypes.cast(form, POINTER(_Format)).contents
                shape = own.rate, own.channels, own.bits
                if own.bits not in (16, 32) or not own.channels:
                    raise SoundError("This PC uses a sound format that is not supported.") from None
                begin(client, 0, form.value)
            finally:
                com.ole.CoTaskMemFree(form)
            return (client, *shape)

    def _record(self, com):
        device = com.device()
        ident, base = com.name(device), len(com.held)
        client, rate, channels, bits = self._start(com, device)
        capture = com.get(client, 14, (c_void_p, ctypes.addressof(I_CAPTURE)))
        com.call(client, 10)
        self.rate, self.trouble = rate, None
        self._note(f"recording at {rate} Hz, {channels} channels")
        data, frames, flags = c_void_p(), c_uint32(), c_uint32()
        step, kept, looked, size = rate // 50 * 4, bytearray(), time.monotonic(), channels * bits // 8
        loudest, told, heard = 0, looked, False
        try:
            while self._out:
                while com.number(capture, 5, c_uint32):
                    com.call(capture, 3, (c_void_p, ctypes.addressof(data)), (c_void_p, ctypes.addressof(frames)),
                             (c_void_p, ctypes.addressof(flags)), (c_void_p, None), (c_void_p, None))
                    n = frames.value
                    raw = None if flags.value & 2 or not n else ctypes.string_at(data, n * size)
                    com.call(capture, 4, (c_uint32, n))
                    kept += bytes(n * 4) if raw is None else raw if (channels, bits) == (2, 16) else _plain(raw, channels, bits)
                while len(kept) >= step:
                    block = bytes(kept[:step])
                    del kept[:step]
                    if not heard:
                        loudest = max(array.array("h", block))
                        if loudest > 60:
                            heard = True
                            self._note("sound is coming in")
                    self._give((rate, block))
                now = time.monotonic()
                if not heard and now - told > 10:
                    told = now
                    self._note("only silence so far")
                if now - looked > 2:                 # headphones plugged in or out
                    looked = now
                    if com.name(com.device()) != ident:
                        self._note("the output device changed")
                        return
                    com.drop(base + 2)
                time.sleep(.008)
        finally:
            try:
                com.call(client, 11, ok=(0, 1))
            except SoundError:
                pass


NAMES = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "opera": "Opera", "discord": "Discord",
         "stremio": "Stremio", "stremio-shell-ng": "Stremio", "spotify": "Spotify", "vlc": "VLC", "steam": "Steam"}
INNER = ("msedgewebview2", "qtwebengineprocess", "stremio-runtime")      # the program that started them is the one people know


def _processes():
    k = ctypes.WinDLL("kernel32")
    k.CreateToolhelp32Snapshot.restype, k.CreateToolhelp32Snapshot.argtypes = c_void_p, [c_uint32, c_uint32]
    k.CloseHandle.argtypes = [c_void_p]
    for f in (k.Process32FirstW, k.Process32NextW):
        f.argtypes = [c_void_p, c_void_p]
    shot, entry, found = k.CreateToolhelp32Snapshot(2, 0), _Entry(), {}
    entry.size = ctypes.sizeof(entry)
    more = k.Process32FirstW(shot, byref(entry))
    while more:
        found[entry.pid] = entry.exe.lower().removesuffix(".exe"), entry.parent
        more = k.Process32NextW(shot, byref(entry))
    k.CloseHandle(shot)
    return found


def program(pid, processes):
    """The name of the program people know behind a process, or None."""
    for _ in range(8):
        exe, parent = processes.get(pid, (None, 0))
        if exe not in INNER or parent == pid or processes.get(parent, (None,))[0] in (None, "explorer", "svchost"):
            break
        pid = parent
    if not exe:
        return None
    if exe.startswith("ableton live"):
        return "Ableton Live"
    return NAMES.get(exe) or exe[:1].upper() + exe[1:40]


class Mixer:
    """The volume of the PC and of each program that has sound, as in Windows' own volume mixer.

    owners: gives the process behind each open window. A program's row then says how many windows it has. Windows keeps
    one volume per program, so they share it. Both sides get their name from program(), so they always fit together.
    """

    def __init__(self, owners=None):
        _Com()
        self._owners = owners
        self._lock, self._codes = threading.Lock(), {}

    def _windows(self, processes):
        """{name: open windows}, or None when that is not known."""
        try:
            return self._owners and Counter(program(pid, processes) for pid in self._owners())
        except OSError:
            return None

    def _sessions(self, com, processes):
        """{name: [volume objects]} and whether each one is playing now."""
        device, found, playing = com.device(), {}, set()
        listed = com.get(com.part(device, I_SESSIONS), 5)
        for i in range(com.number(listed, 3, c_int)):
            try:
                control = com.cast(com.get(listed, 4, (c_int, i)), I_CONTROL)
                state = com.number(control, 3, c_int)
                if state == 2:           # its program has ended
                    continue
                if com.call(control, 15, ok=(0, 1)) == 0:
                    name = "System sounds"
                else:
                    pid = c_uint32()
                    com.call(control, 14, (c_void_p, ctypes.addressof(pid)), ok=(0, 0x889000D))   # also fine: several processes
                    name = program(pid.value, processes)
                if name:
                    found.setdefault(name, []).append(com.cast(control, I_VOLUME))
                    if state == 1:
                        playing.add(name)
            except SoundError:
                continue
        return device, found, playing

    def listing(self):
        with self._lock, _Com() as com:
            processes = _processes()
            device, found, playing = self._sessions(com, processes)
            windows = self._windows(processes)
            whole = com.part(device, I_ENDPOINT)
            apps = [dict(id=self._codes.setdefault(name, secrets.token_hex(6)), name=name,
                         volume=round(max(com.number(v, 4, c_float) for v in volumes), 3),
                         muted=all(com.number(v, 6, c_int) for v in volumes), playing=name in playing,
                         **({} if windows is None else {"windows": windows[name]}))
                    for name, volumes in sorted(found.items(), key=lambda f: (f[0] == "System sounds", f[0].lower()))]
            return dict(pc=dict(volume=round(com.number(whole, 9, c_float), 3), muted=bool(com.number(whole, 15, c_int))), apps=apps)

    def change(self, ident, volume=None, muted=None):
        """ident: "pc" or a code from listing(). False if that program has no sound any more."""
        with self._lock, _Com() as com:
            device, found, _ = self._sessions(com, _processes())
            if ident == "pc":
                targets, at = [com.part(device, I_ENDPOINT)], (7, 14)
            else:
                targets, at = found.get(next((n for n, c in self._codes.items() if c == ident), None), []), (3, 5)
            for v in targets:
                if volume is not None:
                    com.call(v, at[0], (c_float, volume), (c_void_p, None))
                if muted is not None:
                    com.call(v, at[1], (c_int, int(muted)), (c_void_p, None), ok=(0, 1))
            return bool(targets)
