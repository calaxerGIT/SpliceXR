"""JPEG encoding inside the relay limits."""
import io
import os
import sys
import threading
from PIL import Image

MAX_EDGE = 1280
MAX_BYTES = 2_000_000
QUALITIES = (88, 78, 66, 54, 42)
MOVING = 74          # best quality while the picture keeps moving


def _jpeg(im, **options):
    """im as JPEG bytes. Pillow keeps every other thread waiting while it writes to memory, but not while it
    writes to a file. A pipe is a file to it, and unlike a real one leaves no picture on the disk."""
    r, w = os.pipe()
    parts = []

    def collect():
        with open(r, "rb", 0) as f:
            while part := f.read(1 << 20):
                parts.append(part)
    reader = threading.Thread(target=collect, name="jpeg", daemon=True)
    try:
        reader.start()
    except RuntimeError:        # no more threads
        os.close(r)
        os.close(w)
        raise
    try:
        with open(w, "wb", 0) as f:
            im.save(f, "JPEG", **options)
    finally:
        reader.join()
    return b"".join(parts)


def _shrunk(width, height, bgrx, size):
    """A moving picture made smaller by OpenCV, or None. It takes a third of the time and nobody sees a difference.
    Only if Windows Graphics Capture has loaded it anyway, and not below half, where it would skip pixels."""
    cv, np = sys.modules.get("cv2"), sys.modules.get("numpy")
    if cv is None or np is None or width > 2*size[0] or height > 2*size[1]:
        return None
    try:
        small = cv.resize(np.frombuffer(bgrx, np.uint8).reshape(height, width, 4), size, interpolation=cv.INTER_LINEAR)
        return Image.frombuffer("RGB", size, small.tobytes(), "raw", "BGRX", 0, 1)
    except Exception:       # still being loaded, say
        return None


def encode(width, height, bgrx, quality=QUALITIES[0], max_edge=MAX_EDGE, moving=False):
    """Scale to max_edge and return JPEG bytes no larger than MAX_BYTES.

    moving: less than half the size and time, for video. Coloured edges are a little softer.
    """
    edge, im = min(max_edge, MAX_EDGE), None
    if max(width, height) > edge:
        ratio = edge / max(width, height)
        size = (max(1, min(edge, round(width*ratio))), max(1, min(edge, round(height*ratio))))
        im = _shrunk(width, height, bgrx, size) if moving else None
    if im is None:
        im = Image.frombuffer("RGB", (width, height), bgrx, "raw", "BGRX", 0, 1)
        if max(im.size) > edge:
            im = im.resize(size, Image.Resampling.HAMMING if moving else Image.Resampling.LANCZOS)
    quality = min(quality, MOVING) if moving else quality
    for q in [quality, *[x for x in QUALITIES if x < quality], 25]:
        # Full chroma resolution keeps coloured text edges legible.
        options = dict(quality=q, subsampling=2 if moving else 0)
        try:
            out = _jpeg(im, **options)
        except (OSError, RuntimeError):         # no pipe or thread to be had
            memory = io.BytesIO()
            im.save(memory, "JPEG", **options)
            out = memory.getvalue()
        if len(out) <= MAX_BYTES:
            return out
    raise ValueError("frame exceeds the relay size limit at minimum quality")
