"""Real Stream and Pillow JPEG, synthetic moving BGRA and GIL-releasing capture delay."""
import argparse
import ctypes
import json
from pathlib import Path
import random
import sys
from time import perf_counter as clock, sleep
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'senders'))
from splicesend import stream, windows

W, H = 1920, 1080


def legacy(ptr, width, height, x, y, w, h):
    data = ctypes.string_at(ptr, width*height*4)
    if data == bytes(len(data)):
        raise ValueError
    return b''.join(data[(r*width+x)*4:(r*width+x+w)*4] for r in range(y, y+h))


def run(ms, seconds, crop, letterbox=False):
    grabs, encodes, received = [], [], []
    # Different changing blocks amid a fixed background. No screenshots.
    rng = random.Random(7)
    pitch = W+16 if crop else W
    source = bytearray(b'\x52\x81\xaa\0' * pitch * H)
    source[:pitch*4*300] = rng.randbytes(pitch*4*300)
    offset = 32
    if letterbox:
        source[:pitch*4*80] = bytes(pitch*4*80)
        offset += pitch*4*(H-100)
    raw = (ctypes.c_char * len(source)).from_buffer(source)
    pictures = [bytes(source), bytes(source[4:])+bytes(4)]
    jpeg = stream.encode

    class Backend:
        id = 'test'

        def monitors(self):
            return [self]

        def grab(self, _):
            t = clock()
            sleep(ms / 1000)
            if crop:
                source[offset:offset+4064] = bytes([(len(grabs)*23) % 256])*4064
                data = crop(raw, pitch, H, 8, 0, W, H)
            else:
                data = pictures[len(grabs) % 2]
            grabs.append((t, clock()))
            return W, H, data

        def close(self):
            pass

        last = None

        def publish(self, slot, data):
            if data != self.last:
                received.append(clock())
                self.last = data

    def timed(*args, **kwargs):
        t = clock()
        result = jpeg(*args, **kwargs)
        encodes.append((t, clock()))
        return result

    pipe = stream.Stream(6, 'test', Backend, Backend(), fps=45)
    with patch.object(stream, 'encode', timed):
        pipe.start()
        sleep(.7)
        start = clock()
        sleep(seconds)
        end = clock()
        assert pipe.stop() and not pipe.stats.errors
    encodes = [(a,b) for a,b in encodes if start <= a < end]
    overlap = sum(max(0, min(b,d)-max(a,c)) for a,b in encodes for c,d in grabs)
    runtime = sum(b-a for a,b in encodes)
    work = [b-a for a,b in grabs if start <= a < end]
    if not runtime or not work:
        raise RuntimeError('No samples')
    print(json.dumps(dict(crop=crop.__name__ if crop else 'none', delay_ms=ms,
                          grab_ms=round(1000*sum(work)/len(work), 2),
                          jpeg_ms=round(1000*runtime/len(encodes), 2),
                          jpeg_during_grab_pct=round(100*overlap/runtime, 1),
                          new_jpegs_per_s=round(sum(start <= t < end for t in received)/(end-start), 2))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ms', type=float, default=37)
    parser.add_argument('--seconds', type=float, default=4)
    parser.add_argument('--letterbox', action='store_true',
                        help='Black top edge and motion near the bottom of a cropped frame')
    args = parser.parse_args()
    for fn in [None, legacy] + ([windows._pixels] if hasattr(windows, '_pixels') else []):
        if not args.letterbox or fn and fn is not legacy:
            run(args.ms, args.seconds, fn, args.letterbox)
