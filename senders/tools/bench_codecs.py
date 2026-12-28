"""Bandwidth of v0.4-style JPEG against video codecs on synthetic desktop text.

Each codec uses the highest CRF whose luma SSIM is at least that of the JPEG frames, so
sizes are compared at similar measured quality. Software encoders, low-delay settings,
no B-frames. Usage: PYTHONPATH=. python tools/bench_codecs.py   (needs ffmpeg)
"""
import io, random, re, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from splicesend.encode import QUALITIES

FPS, SECONDS = 15, 8
random.seed(5)
FONT = ImageFont.load_default(15)
WORDS = "def return import self frame relay monitor capture encode slot 0x7f == != ( ) [ ] { } : 1280 True None".split()
INK = ["#d4d4d4", "#9cdcfe", "#ce9178", "#6a9955", "#c586c0"]
LINES = [[(random.choice(WORDS), random.choice(INK)) for _ in range(random.randint(2, 14))] for _ in range(400)]


def page(size, top, typed=0):
    im = Image.new("RGB", size, "#1e1e1e")
    d = ImageDraw.Draw(im)
    for row in range(size[1]//20):
        x = 12
        for word, ink in LINES[(top+row) % len(LINES)]:
            d.text((x, row*20), word, font=FONT, fill=ink)
            x += d.textlength(word+" ", font=FONT)
    if typed:
        d.rectangle((0, 200, size[0], 220), fill="#2a2d2e")
        d.text((12, 200), "".join("capture_and_encode "[i % 19] for i in range(typed)), font=FONT, fill="#ffffff")
    return im


SCENES = {
    "still": lambda s, i: page(s, 0),
    "typing": lambda s, i: page(s, 0, 1+i//2),
    "scrolling": lambda s, i: page(s, i),
    "switching": lambda s, i: page(s, i//5*61),      # a whole new page three times a second
}
CODECS = {
    "H.264": ("libx264", ["-preset", "veryfast", "-tune", "zerolatency"], range(34, 9, -3)),
    "H.265": ("libx265", ["-preset", "ultrafast", "-tune", "zerolatency", "-x265-params", "log-level=none"], range(34, 6, -3)),
    "AV1": ("libsvtav1", ["-preset", "10", "-svtav1-params", "pred-struct=1:scm=1"], range(50, 9, -5)),
}


def ff(*a):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, a)], capture_output=True, text=True, check=True).stderr


def lossless(size, path):
    return subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % size,
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264rgb", "-preset", "ultrafast", "-qp", "0", path],
                            stdin=subprocess.PIPE)


def ssim(a, ref):
    # Number the frames: containers round timestamps, which would compare different frames.
    n = f"setpts=N/{FPS}/TB,format=yuv420p"
    text = ff("-i", a, "-i", ref, "-lavfi", f"[0:v]{n}[a];[1:v]{n}[b];[a][b]ssim", "-f", "null", "-")
    return float(re.findall(r"SSIM Y:([\d.]+)", text)[-1])


def main():
    print(f"{'size':10} {'scene':10} {'codec':6} {'Mbit/s':>7} {'vs JPEG':>8} {'SSIM':>7}  setting")
    for size in ((1280, 720), (1920, 1080)):
        for scene, draw in SCENES.items():
            with tempfile.TemporaryDirectory() as d:
                d, last, total = Path(d), None, 0
                ref, jpg = d/"ref.mkv", d/"jpg.mkv"
                raw, seen = lossless(size, ref), lossless(size, jpg)
                sent = -99
                for i in range(FPS*SECONDS):
                    im = draw(size, i)
                    pixels = im.tobytes()
                    raw.stdin.write(pixels)
                    if pixels != last:
                        b = io.BytesIO()
                        im.save(b, "JPEG", quality=QUALITIES[0], subsampling=0)
                        data = b.getvalue()
                        shown = Image.open(io.BytesIO(data)).convert("RGB").tobytes()
                    if pixels != last or i-sent >= FPS/2:   # same rule as the sender
                        total, sent = total+len(data), i
                    last = pixels
                    seen.stdin.write(shown)
                for p in (raw, seen):
                    p.stdin.close()
                    p.wait()
                base, target = total*8/SECONDS/1e6, ssim(jpg, ref)
                print(f"{size[1]}p{'':5} {scene:10} {'JPEG':6} {base:7.2f} {'':8} {target:7.4f}  quality {QUALITIES[0]}", flush=True)
                for name, (enc, opts, crfs) in CODECS.items():
                    for crf in crfs:
                        f = d/f"{name}{crf}.mkv"
                        ff("-i", ref, "-pix_fmt", "yuv420p", "-c:v", enc, *opts, "-bf", 0, "-g", FPS*SECONDS, "-crf", crf, f) if enc != "libsvtav1" \
                            else ff("-i", ref, "-pix_fmt", "yuv420p", "-c:v", enc, *opts, "-g", FPS*SECONDS, "-crf", crf, f)
                        q = ssim(f, ref)
                        if q >= target:
                            break
                    rate = f.stat().st_size*8/SECONDS/1e6
                    print(f"{size[1]}p{'':5} {scene:10} {name:6} {rate:7.2f} {rate/base:7.0%} {q:8.4f}  {enc} crf {crf}" + ("" if q >= target else "  (target not reached)"), flush=True)


if __name__ == "__main__":
    main()
