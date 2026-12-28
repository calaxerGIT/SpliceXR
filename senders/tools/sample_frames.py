"""Pre-rendered moving 1080p desktops in the BGRX layout that screen capture returns."""
from PIL import Image
from bench_codecs import page


def frames(count=20):
    out = []
    for i in range(count):
        r, g, b = page((1920, 1080), i).split()
        out.append(Image.merge("RGBX", (b, g, r, r)).tobytes())
    return out
