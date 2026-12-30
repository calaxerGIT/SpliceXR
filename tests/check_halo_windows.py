"""The Halo parts that only a real Windows can answer for. Run from the repository: python tests/check_halo_windows.py
Starts Notepad and closes it again. Prints counts and times, never the names of installed programs."""
import asyncio
import base64
import ctypes
import io
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import Mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / p) for p in ("senders", "sim")]
import phone  # noqa: E402
from server import Desk  # noqa: E402
from splicesend import catalog, consent, health  # noqa: E402
from splicesend.apps import Apps, _Variant, window_id  # noqa: E402
from splicesend.halo import Halo  # noqa: E402
from splicesend.monitors import ScreenBackend  # noqa: E402
from splicesend.store import Store  # noqa: E402

failed = []


def check(name, f):
    began = time.perf_counter()
    try:
        said = f()
        print(f"ok    {name}: {said} ({(time.perf_counter()-began)*1000:.0f} ms)", flush=True)
        return said
    except Exception as e:
        failed.append(name)
        print(f"FAIL  {name}: {type(e).__name__}: {e}", flush=True)


def until(f, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := f():
            return found
        time.sleep(.1)
    raise AssertionError("it did not happen in time")


def monitors():
    b = ScreenBackend()
    try:
        return b.monitors()
    finally:
        b.close()


u = ctypes.WinDLL("user32")
u.FindWindowW.restype = u.GetDlgItem.restype = ctypes.c_void_p
u.GetDlgItem.argtypes, u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_int], [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u.PostMessageW.argtypes, u.ShowWindow.argtypes = u.SendMessageW.argtypes, [ctypes.c_void_p, ctypes.c_int]
u.IsIconic.argtypes = [ctypes.c_void_p]


def press(button):
    """Click a button of the question, as somebody at the PC would."""
    box = until(lambda: u.FindWindowW("#32770", "Splice XR"))
    time.sleep(1.3)          # sooner is asked again
    u.PostMessageW(u.GetDlgItem(box, button), 0xF5, 0, 0)


def question(button):
    if button:
        threading.Thread(target=press, args=(button,), daemon=True).start()
    return consent.box("Splice XR", "A test question", 2 if not button else 10)


home = tempfile.TemporaryDirectory()
srv = phone.phone_server(Desk(), "me@example.com", 0, mouse=Mock(admin=False), origin="https://my.pc")
srv.apps = Apps({i: m.id for i, m in enumerate(monitors()[:3])}, monitors)
halo = srv.halo = Halo(srv, Store(Path(home.name) / "halo.json"))


def ask(route, **body):
    status, answer = halo.answer(route, body)
    assert status == 200, answer
    return answer["data"]


def installed():
    apps = catalog.installed()
    assert len(apps) > 5
    return f"{len(apps)} entries, {sum(1 for a in apps if a[2])} with a program path"


def icons():
    apps, shown = ask("apps")["apps"], 0
    for a in apps[:25]:
        shown += bool(ask("apps/icon", id=a["id"])["png"])
    assert shown > min(len(apps), 25) * .7
    return f"{shown} of {min(len(apps), 25)}"


def notepad():
    return next(a for a in ask("apps")["apps"] if a["name"] == "Notepad")


def approve():
    app = notepad()["id"]
    assert halo.answer("apps/launch", dict(id=app))[1]["error"]["code"] == "not_approved"
    threading.Thread(target=press, args=(6,), daemon=True).start()
    ask("apps/approve", id=app)
    until(lambda: notepad()["approved"])
    return "after Yes at the PC"


def launch():
    said = ask("apps/launch", id=notepad()["id"], wait=15)
    assert said["started"] and said["state"] == "open" and notepad()["windows"] == [said["window"]], said
    assert halo.hub.item("launch")["data"]["window"] == said["window"]
    return "the answer names its window"


def thumbnail():
    from PIL import Image
    window = notepad()["windows"][0]
    first = ask("windows/thumbnail", id=window)
    with Image.open(io.BytesIO(base64.b64decode(first["jpeg"]))) as im:
        size, shades = im.size, len(im.convert("L").getcolors(256))
    assert max(size) <= 320 and shades > 5, (size, shades)
    began = time.perf_counter()
    again = ask("windows/thumbnail", id=window, tag=first["tag"])
    assert again["jpeg"] is None
    return f"{size[0]}x{size[1]}, {len(first['jpeg']) * 3 // 4} bytes, a kept one in {(time.perf_counter()-began)*1000:.0f} ms"


def elsewhere():
    """With no monitor shared, only the yes or no is left, also for a minimized window."""
    away = Apps({}, monitors)
    assert away.listing() == []
    app, hwnd = notepad(), srv.apps.key(notepad()["windows"][0])[0]
    look = lambda: next(a for a in halo.catalog.listing(everything=away.everything())["apps"] if a["id"] == app["id"])  # noqa: E731
    assert look()["running"] and look()["windows"] == []
    u.ShowWindow(hwnd, 6)
    until(lambda: u.IsIconic(hwnd))
    assert look()["running"]
    assert ask("windows/thumbnail", id=app["windows"][0])["jpeg"]        # the one from before
    ask("windows/restore", id=app["windows"][0])
    assert not u.IsIconic(hwnd)
    began = time.perf_counter()
    n = len(away.everything())
    return f"running without a window, {n} windows in {(time.perf_counter()-began)*1000:.0f} ms"


def exact():
    """Two windows of one app, both minimized: only the chosen one comes back."""
    subprocess.Popen(["notepad.exe"])
    until(lambda: len(notepad()["windows"]) > 1)
    windows = {w: srv.apps.key(w)[0] for w in notepad()["windows"]}
    for hwnd in windows.values():
        u.ShowWindow(hwnd, 6)
    until(lambda: all(u.IsIconic(h) for h in windows.values()))
    chosen = list(windows)[-1]
    assert ask("windows/restore", id=chosen)["window"]["id"] == chosen
    assert [w for w, h in windows.items() if not u.IsIconic(h)] == [chosen]
    return f"1 of {len(windows)}"


def handles():
    """Asking windows for their ids and programs leaves nothing open."""
    assert ctypes.sizeof(_Variant) == 24
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype, k.GetProcessHandleCount.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_void_p]
    def count():        # noqa: E306
        n = ctypes.c_uint32()
        assert k.GetProcessHandleCount(k.GetCurrentProcess(), ctypes.byref(n))
        return n.value
    hwnd = srv.apps.key(notepad()["windows"][0])[0]
    [(srv.apps.everything(), window_id(hwnd)) for _ in range(5)]
    before = count()
    [(srv.apps.everything(), window_id(hwnd)) for _ in range(50)]
    assert count() - before < 20, (before, count())
    return f"{before} before, {count()} after"


def restore():
    window = notepad()["windows"][0]
    hwnd = srv.apps.key(window)[0]
    u.ShowWindow(hwnd, 6)
    until(lambda: u.IsIconic(hwnd))
    assert next(w for w in ask("windows")["windows"] if w["id"] == window)["minimized"]
    srv.apps.nudge = None
    status, answer = halo.answer("windows/focus", dict(id=window))
    until(lambda: not u.IsIconic(hwnd))
    return f"restored, focus answer {status} {'' if answer['ok'] else answer['error']['message']}"


def media():
    """A player of our own that tells Windows about a made-up track."""
    from datetime import timedelta
    from winrt.windows.media import MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsTimelineProperties
    from winrt.windows.media.playback import MediaPlayer
    from splicesend.media import Media
    player, pressed = MediaPlayer(), []
    player.command_manager.is_enabled = False
    c = player.system_media_transport_controls
    c.is_enabled = c.is_play_enabled = c.is_pause_enabled = c.is_next_enabled = True
    c.playback_status = MediaPlaybackStatus.PLAYING
    c.add_button_pressed(lambda _, e: pressed.append(int(e.button)))
    d = c.display_updater
    d.type = MediaPlaybackType.MUSIC
    d.music_properties.title, d.music_properties.artist, d.music_properties.album_title = "Test tone", "Nobody", "Checks"
    d.update()
    line = SystemMediaTransportControlsTimelineProperties()
    line.end_time = line.max_seek_time = timedelta(seconds=120)
    line.position = timedelta(seconds=30)
    c.update_timeline_properties(line)

    async def artwork():
        from PIL import Image
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream, RandomAccessStreamReference
        out = io.BytesIO()
        Image.new("RGB", (900, 900), "red").save(out, "PNG")
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(out.getvalue())
        await writer.store_async()
        writer.detach_stream()
        d.thumbnail = RandomAccessStreamReference.create_from_stream(stream)
        d.update()
        return stream
    kept = asyncio.run(artwork())
    halo.media, heard = Media(), threading.Event()
    halo.media.on_change(heard.set)
    s = until(lambda: next((s for s in ask("media")["sessions"] if s["title"] == "Test tone"), None))
    assert (s["artist"], s["album"], s["state"]) == ("Nobody", "Checks", "playing"), s
    began = time.perf_counter()
    for _ in range(5):
        halo.media.read()
    each = (time.perf_counter() - began) * 200
    halo.media.command(s["id"], "next")
    until(lambda: pressed)
    halo.media.command(s["id"], "pause")
    until(lambda: len(pressed) > 1)
    art = until(lambda: next((s["art"] for s in ask("media")["sessions"] if s["title"] == "Test tone"), None))
    assert ask("media/art", id=art)["url"].startswith("data:image/jpeg;base64,") and kept
    from splicesend.media import SLOW
    assert halo.media.every() == SLOW, "Windows' events are not in use"
    time.sleep(.5)
    heard.clear()
    c.playback_status = MediaPlaybackStatus.PAUSED
    began = time.perf_counter()
    assert heard.wait(2), "no event for the pause"
    told = (time.perf_counter() - began) * 1000
    until(lambda: ask("media")["sessions"][0]["state"] == "paused")
    return f"seen, position {s['position']:.0f} of {s['duration']:.0f} s, next and pause arrived, {each:.0f} ms a look, an event after {told:.0f} ms"


m = health.Machine()
m.read()
time.sleep(.5)
check("processor and memory", lambda: {k: v for k, v in m.read().items()} if m._was and 0 <= (m.read()["memory"] or -1) <= 1 else 1 / 0)
check("a question nobody answers is a no", lambda: 1 / 0 if question(None) else "no")
check("Cancel", lambda: 1 / 0 if question(2) else "no")
check("OK", lambda: "yes" if question(1) else 1 / 0)
check("installed programs", installed)
check("icons", icons)
try:
    if check("approve", approve):
        if check("launch", launch):
            check("restore", restore)
            check("thumbnail", thumbnail)
            check("monitors that are not shared", elsewhere)
            check("handles", handles)
            check("exactly one of two", exact)
finally:
    subprocess.run(["taskkill", "/im", "notepad.exe", "/f"], capture_output=True)
check("media sessions", media)
print("FAILED: " + ", ".join(failed) if failed else "all passed", flush=True)
sys.exit(bool(failed))
