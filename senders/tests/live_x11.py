"""Real capture through the real command line and the real relay on a dummy X server.

Not run by test discovery. Needs xrandr, python-xlib and a DISPLAY whose three outputs
DUMMY0..2 may be rearranged freely. NEVER point it at a desktop you are using.
"""
import json, os, re, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"sim"), str(ROOT/"senders")]
from server import server
from helpers import color_of, near, wait

# Each area of the desktop has its own colour, so a frame proves which area was read.
AREAS = {0: (200, 30, 30), 1920: (30, 170, 40), 3840: (40, 60, 210)}


def sh(*a):
    subprocess.run(a, check=True)


def layout(*args):
    sh("xrandr", *args)
    time.sleep(.3)


NORMAL = "--output DUMMY0 --mode 1920x1080 --pos 0x0 --output DUMMY1 --mode f1 --pos 1920x0 --output DUMMY2 --mode t2 --pos 3840x0".split()
layout(*NORMAL)
from Xlib import X, display as xdisplay
xd = xdisplay.Display()
for x, (r, g, b) in AREAS.items():
    xd.screen().root.create_window(x, 0, 1920 if x < 3840 else 1280, 1440, 0, xd.screen().root_depth,
                                   background_pixel=r << 16 | g << 8 | b, override_redirect=1).map()
xd.sync()
srv = server(0, share=True)
seen = {i: [] for i in range(5)}
publish = srv.desk.publish
srv.desk.publish = lambda i, d: (seen[i].append((time.monotonic(), d)), publish(i, d))
threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True).start()
snap = srv.desk.snapshot
live = lambda i: bool(snap(i)["live"])
shows = lambda i, x: wait(lambda: live(i) and near(color_of(snap(i)["live"][1]), AREAS[x], 25), 6)
results = []


def check(name, ok):
    results.append(ok)
    print("PASS" if ok else "FAIL", name, flush=True)


listing = subprocess.run([sys.executable, "-m", "splicesend", "list"], capture_output=True, text=True, check=True).stdout
ids = dict(re.findall(r"^(\S+)\n    .*?(DUMMY\d)", listing, re.M)[i][::-1] for i in range(3))
config = os.path.join(tempfile.mkdtemp(), "splice.json")
json.dump({"map": {"pc1": ids["DUMMY0"], "pc2": ids["DUMMY1"], "linux": ids["DUMMY2"]}}, open(config, "w"))
cmd = [sys.executable, "-m", "splicesend", "run", "--config", config, "--yes", "--port", str(srv.server_port), "--report", "2"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
try:
    check("three real monitors reach slots 0, 1 and 3", shows(0, 0) and shows(1, 1920) and shows(3, 3840))
    check("unused slots stay simulated", not live(2) and not live(4))
    second = subprocess.run(cmd, capture_output=True, text=True)
    check("a second sender for the same slots is refused", second.returncode == 2 and "already uses" in second.stderr)
    layout(*"--output DUMMY0 --pos 1920x0 --output DUMMY1 --pos 0x0".split())
    check("after swapping two monitors each slot follows its own monitor", shows(0, 1920) and shows(1, 0) and shows(3, 3840))
    layout(*NORMAL)      # removing the leftmost output would make xrandr shift the rest
    layout("--output", "DUMMY1", "--off")
    check("an unplugged monitor goes away", wait(lambda: not live(1), 3))
    check("the others keep running", shows(0, 0) and shows(3, 3840))
    layout(*NORMAL)
    check("it returns when plugged back in", shows(1, 1920) and shows(0, 0))
    layout(*"--output DUMMY2 --mode x3".split())
    from PIL import Image
    import io
    size = lambda i: Image.open(io.BytesIO(snap(i)["live"][1])).size
    check("a resolution change is followed", wait(lambda: live(3) and size(3) == (1024, 768), 5))
    pure = all(any(near(color_of(f), c, 25) for c in AREAS.values()) for i in (0, 1) for _, f in seen[i])
    check(f"none of {len(seen[0])+len(seen[1])} frames mixed two monitors", pure)
    proc.send_signal(signal.SIGINT)
    out = proc.communicate(timeout=6)[0]
    mark = time.monotonic()
    time.sleep(1.8)
    check("Ctrl+C exits cleanly and every feed expires", proc.returncode == 0 and not any(map(live, range(5)))
          and not any(t > mark for s in seen.values() for t, _ in s))
    print(out)
finally:
    proc.kill()
    layout(*NORMAL)
sys.exit(not all(results))
