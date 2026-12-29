"""JPEG encoding inside the relay limits."""
import io
from PIL import Image

MAX_EDGE = 1280
MAX_BYTES = 2_000_000
QUALITIES = (88, 78, 66, 54, 42)
MOVING = 74          # best quality while the picture keeps moving


def encode(width, height, bgrx, quality=QUALITIES[0], max_edge=MAX_EDGE, moving=False):
    """Scale to max_edge and return JPEG bytes no larger than MAX_BYTES.

    moving: less than half the size and time, for video. Coloured edges are a little softer.
    """
    im = Image.frombuffer("RGB", (width, height), bgrx, "raw", "BGRX", 0, 1)
    edge = min(max_edge, MAX_EDGE)
    if max(im.size) > edge:
        ratio = edge / max(im.size)
        size = (max(1, min(edge, round(width*ratio))), max(1, min(edge, round(height*ratio))))
        im = im.resize(size, Image.Resampling.HAMMING if moving else Image.Resampling.LANCZOS)
    quality = min(quality, MOVING) if moving else quality
    for q in [quality, *[x for x in QUALITIES if x < quality], 25]:
        out = io.BytesIO()
        # Full chroma resolution keeps coloured text edges legible.
        im.save(out, "JPEG", quality=q, subsampling=2 if moving else 0)
        if out.tell() <= MAX_BYTES:
            return out.getvalue()
    raise ValueError("frame exceeds the relay size limit at minimum quality")
