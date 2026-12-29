"""Which H.264 encoders work on this computer, and whether they know the settings video.py gives them.

From senders run  python tools/check_encoders.py  with requirements-video.txt installed. No screen is read.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import av  # noqa: E402
from splicesend.video import ENCODERS, Encoder, NoEncoder  # noqa: E402

W, H, wrong = 1920, 1080, 0
shots = [bytes((i * 9, 80, 160, 0)) * (W * 200) + bytes((40, i * 5, 90, 0)) * (W * (H - 200)) for i in range(8)]
soft = ("h264_mf", "nv12", False, 1, [dict(hw_encoding="0", rate_control="cbr", scenario="display_remoting", profile="66")])
for entry, label in [*((e, e[0]) for e in ENCODERS), (soft, "h264_mf without a graphics card (not used)")]:
    name, _, _, _, tries = entry
    try:
        options = av.CodecContext.create(name, "w").supported_options
        known = {o.name for o in (*options.private, *options.generic)}
    except (av.codec.codec.UnknownCodecError, ValueError):
        print(f"{label:45} not in this PyAV")
        continue
    odd = sorted({k for t in tries for k in t} - known)
    if odd:
        wrong += 1
        print(f"{label:45} does not know: {', '.join(odd)}")
    e = Encoder(encoders=[entry])
    try:
        e.encode(W, H, shots[0])
        began, made = time.perf_counter(), [e.encode(W, H, shots[i % 8], key=i == 20) for i in range(40)]
        print(f"{label:45} works, {(time.perf_counter() - began) / 40 * 1000:.1f} ms a picture at {W}x{H}, "
              f"key pictures at {[i for i, m in enumerate(made) if m and m[1]]}, none missing: {all(made)}")
    except NoEncoder as x:
        print(f"{label:45} does not work here: {e.tried.get(name, x)}")
    finally:
        e.close()
try:
    e = Encoder()
    e.encode(W, H, shots[0])
    print("chosen here:", e.name)
except NoEncoder as x:
    print("chosen here: none,", x)
sys.exit(1 if wrong else 0)
