"""Real Windows check of splicesend/sound.py: record what the PC plays, and move its volumes.
Needs a playback device. From the repository: python tests/check_sound.py"""
import array
import io
import math
from pathlib import Path
import queue
import sys
import tempfile
import time
import wave
import winsound

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
from splicesend.sound import Listener, Mixer, SoundError  # noqa: E402


def hear(q, seconds):
    while not q.empty():
        q.get()
    end, got, rate = time.monotonic() + seconds, array.array("h"), 0
    while time.monotonic() < end:
        try:
            item = q.get(timeout=.3)
        except queue.Empty:
            continue
        assert item, "recording failed"
        rate = item[0]
        got.frombytes(item[1])
    ups = sum(1 for i in range(2, len(got)-2, 2) if got[i] < 0 <= got[i+2])
    jumps = [i//2 for i in range(2, len(got), 2) if abs(got[i]-got[i-2]) > 1200]
    return dict(jumps=(len(jumps), jumps[:6]), rate=rate, frames=round(len(got)/2/seconds), peak=max(got, default=0), hz=round(ups/max(1, len(got)/2)*rate))


tone = io.BytesIO()
with wave.open(tone, "wb") as w:
    w.setparams((2, 2, 44100, 0, "NONE", ""))
    w.writeframes(array.array("h", [int(12000*math.sin(2*math.pi*440*(i//2)/44100)) for i in range(2*44100*25)]).tobytes())
file = Path(tempfile.gettempdir()) / "splice-tone.wav"
file.write_bytes(tone.getvalue())
listener, mixer = Listener(note=lambda t: print("  note:", t)), Mixer()
print("before", mixer.listing())
mixer.change("pc", volume=1, muted=False)
winsound.PlaySound(str(file), winsound.SND_ASYNC | winsound.SND_FILENAME)
time.sleep(.7)
q = listener.open()
full = hear(q, 3)
print("tone", full)
assert abs(full["hz"]-440) < 6 and full["peak"] > 6000 and abs(full["frames"]-full["rate"]) < full["rate"]*.08
print("while it plays", mixer.listing())
mine = [a for a in mixer.listing()["apps"] if a["playing"] and a["name"].lower().startswith("python")]
assert len(mine) == 1, "this program is not in the mixer"
ident = mine[0]["id"]
now = lambda: next(a for a in mixer.listing()["apps"] if a["id"] == ident)  # noqa: E731
assert mixer.change(ident, volume=.25) and abs(now()["volume"]-.25) < .01
time.sleep(.3)
quiet = hear(q, 1)
print("at 25%", quiet)
assert quiet["peak"] < full["peak"]*.4
assert mixer.change(ident, muted=True) and now()["muted"]
time.sleep(.3)
print("muted", hear(q, 1))
assert mixer.change(ident, volume=1, muted=False) and not mixer.change("nothing", volume=0)
mixer.change("pc", volume=.3)
time.sleep(.3)
print("PC volume at 30%", mixer.listing()["pc"], hear(q, 1))
mixer.change("pc", muted=True)
time.sleep(.3)
print("PC muted", mixer.listing()["pc"], hear(q, 1))
mixer.change("pc", volume=1, muted=False)
more = [listener.open(), listener.open()]
try:
    listener.open()
    raise AssertionError("a fourth listener was let in")
except SoundError as e:
    print("fourth:", e)
for one in [q, *more]:
    listener.close(one)
time.sleep(.5)
assert listener._thread is None, "still recording with nobody listening"
q = listener.open()
for _ in range(4):
    print("again", hear(q, 1))
listener.close(q)
began = time.perf_counter()
for _ in range(20):
    mixer.listing()
print(f"listing takes {(time.perf_counter()-began)*50:.0f} ms")
winsound.PlaySound(None, 0)
print("OK")
