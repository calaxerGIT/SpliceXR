"""H.264 for one live picture: small, quick and never waiting for a later picture. Needs PyAV.

The first encoder that really works on this PC is used: NVIDIA, AMD, Intel, any other through Windows,
then the processor. The settings follow Vibepollo (GPLv3, src/video.cpp and src/nvenc/nvenc_base.cpp):
an even bitrate with room for one picture, no B-frames, and key pictures only when somebody asks.
"""
import time
from collections import deque
from fractions import Fraction

import av
from av.codec.context import Flags
from av.video.frame import PictureType, VideoFrame

CLOCK = 90000        # RTP's clock for video
MAX_EDGE = 1920
LOW = dict(forced_idr="1", async_depth="1")
# (name, pixels, whether the bitrate can change while it runs, how many pictures its buffer holds, tries)
ENCODERS = [
    ("h264_nvenc", "nv12", True, 1, [dict(preset="p1", tune="ull", rc="cbr", delay="0", zerolatency="1", surfaces="1",
                                          profile="baseline", **{"forced-idr": "1"})]),
    ("h264_amf", "nv12", False, 1, [dict(LOW, usage=usage, rc="cbr", quality="speed", latency="1", filler_data="0",
                                         frame_skipping="0", profile="constrained_baseline")
                                    for usage in ("ultralowlatency", "lowlatency")]),
    ("h264_qsv", "nv12", True, 1, [dict(LOW, preset="veryfast", low_delay_brc="1", low_power=power, max_dec_frame_buffering="1",
                                        recovery_point_sei="0", pic_timing_sei="0", profile="baseline") for power in "10"]),
    # Without hw_encoding Windows quietly uses the processor, and x264 is better at that.
    ("h264_mf", "nv12", False, 1, [dict(hw_encoding="1", rate_control="cbr", scenario="display_remoting", profile="66")]),
    ("libx264", "yuv420p", True, 1.5, [dict(preset="ultrafast", tune="zerolatency", profile="baseline",
                                            **{"forced-idr": "1", "x264-params": "repeat-headers=1"})]),
]


SOFTWARE = "libx264"
SMALL = 256          # graphics cards refuse pictures with an edge below about this


class NoEncoder(Exception):
    pass


class Broken(NoEncoder):
    """This encoder stopped doing what it did in its test."""


def units(data):
    """The kinds of the NAL units in an Annex B stream: 7 and 8 are the headers, 5 is a key picture."""
    found, at = [], data.find(b"\0\0\1")
    while 0 <= at < len(data) - 3:
        found.append(data[at + 3] & 31)
        at = data.find(b"\0\0\1", at + 3)
    return found


def baseline(data):
    """True if the stream says it is H.264 baseline, the kind every phone can play."""
    at = data.find(b"\0\0\1")
    while 0 <= at < len(data) - 4:
        if data[at + 3] & 31 == 7:
            return data[at + 4] == 66
        at = data.find(b"\0\0\1", at + 3)
    return False


def fitted(width, height, edge=MAX_EDGE):
    """The size to send: no longer than edge, and even, as the colours are stored at half the detail."""
    w, h = width & ~1, height & ~1
    if max(w, h) > edge:
        k = edge / max(w, h)
        w, h = round(w * k / 2) * 2, round(h * k / 2) * 2
    if min(w, h) < 16:
        raise NoEncoder("the picture is too small")
    return w, h


class Encoder:
    """Use and close it on one thread. encode() gives (H.264, is it a key picture)."""

    def __init__(self, bitrate=6_000_000, fps=30, encoders=ENCODERS):
        self.bitrate, self.fps, self.name = bitrate, fps, None
        self._encoders, self._codec, self._raw, self._size = list(encoders), None, None, None
        self.tried = {}      # why an encoder was passed over
        self._small = False  # whether they were last tried with a small picture
        self._set, self._pts = (bitrate, fps), 0

    def close(self):
        self._codec = self._raw = self._size = None

    def rate(self, bitrate, fps=None):
        """Used from the next picture on. True if the encoder can do that without starting again."""
        self.bitrate, self.fps = int(bitrate), fps or self.fps
        return self._live() if self._codec else True

    def _live(self):
        return next(e[2] for e in self._encoders if e[0] == self.name)

    def _limit(self, codec, pictures):
        codec.bit_rate = codec.max_bit_rate = self.bitrate
        codec.rc_buffer_size = int(self.bitrate / self.fps * pictures)

    def _open(self, size):
        """The first encoder that turns out small pictures of the right kind, one for one and at once."""
        was, self._codec = self.name, None
        if was == SOFTWARE and self._small and min(size) >= SMALL:  # maybe only the size was in the way of a graphics card
            was = None
        self._small = min(size) < SMALL
        order = sorted(self._encoders, key=lambda e: e[0] != was)   # the one that worked before goes first
        for name, pixels, live, pictures, tries in order:
            for options in tries:
                try:
                    test = self._start(name, pixels, pictures, options, size)
                    blank = VideoFrame(*size, pixels)
                    for plane in blank.planes:
                        plane.update(bytes([128]) * plane.buffer_size)
                    first, second = self._run(test, blank, True), self._run(test, blank, False)
                    if not first or not second or not first[1] or not baseline(first[0]):
                        self.tried[name] = "it holds pictures back" if not first or not second else "it makes another kind of video"
                        continue
                    self._codec, self.name, self._pixels, self._pictures = test, name, pixels, pictures
                    self._size, self._set = size, (self.bitrate, self.fps)
                    return
                except (av.FFmpegError, ValueError, OSError, RuntimeError) as e:   # not on this PC, or not at this size
                    self.tried[name] = f"{type(e).__name__}: {e}"
        raise NoEncoder("no H.264 encoder works here")

    def _start(self, name, pixels, pictures, options, size):
        c = av.CodecContext.create(name, "w")
        c.width, c.height = size
        c.pix_fmt, c.framerate, c.time_base = pixels, Fraction(45), Fraction(1, CLOCK)
        c.max_b_frames, c.gop_size, c.thread_count = 0, 2**31 - 1 if name == "libx264" else 32767, 2
        c.flags |= Flags.low_delay
        c.color_range = c.colorspace = c.color_primaries = c.color_trc = 1     # BT.709, limited range
        self._limit(c, pictures)
        c.options = dict(options)
        c.open()
        return c

    def _run(self, codec, frame, key):
        self._pts = max(self._pts + 1, int(time.monotonic() * CLOCK))      # must always go up
        frame.pts, frame.time_base = self._pts, Fraction(1, CLOCK)
        frame.pict_type = PictureType.I if key else PictureType.NONE
        packets = codec.encode(frame)
        data = b"".join(map(bytes, packets))
        if not data:
            return None
        kinds = units(data)
        if 5 in kinds and 7 not in kinds and codec.extradata:      # some give the headers only once, at the start
            data = bytes(codec.extradata) + data
        return data, 5 in kinds

    def _picture(self, width, height, bgrx, size):
        """The picture as the encoder wants it. An odd last row or column is left out, not squeezed in."""
        w, h = width & ~1, height & ~1
        if len(bgrx) != width * height * 4:
            raise ValueError("not a BGRX picture of that size")
        if not self._raw or (self._raw.width, self._raw.height) != (w, h):
            self._raw = VideoFrame(w, h, "bgr0")
        plane, rows, step = self._raw.planes[0], memoryview(bgrx), width * 4
        if plane.line_size == step:
            plane.update(rows[:step * h])
        else:
            rest = bytes(plane.line_size - w * 4)
            plane.update(b"".join(x for y in range(h) for x in (rows[y*step:y*step + w*4], rest)))
        return self._raw.reformat(*size, self._pixels, dst_colorspace="ITU709", dst_color_range="MPEG",
                                  interpolation="FAST_BILINEAR" if size == (w, h) else "BILINEAR", threads=2)

    def encode(self, width, height, bgrx, key=False):
        while True:
            try:
                return self._encode(width, height, bgrx, key)
            except (av.FFmpegError, Broken) as e:    # a driver restarted, say. Go on with the next encoder
                if self.name is None:
                    raise
                self.tried[self.name] = f"it stopped working: {type(e).__name__}: {e}"
                self._encoders = [x for x in self._encoders if x[0] != self.name]
                self.close()
                self.name, key = None, True

    def _encode(self, width, height, bgrx, key):
        size = fitted(width, height)
        if self._codec is None or size != self._size:
            self._open(size)
            key = True
        elif self._set != (self.bitrate, self.fps):
            if self._live():
                self._limit(self._codec, self._pictures)
                self._set = self.bitrate, self.fps
            else:
                self._open(size)
                key = True
        frame = self._picture(width, height, bgrx, size)
        made = self._run(self._codec, frame, key)
        if key and not (made and made[1]):       # it cannot make a key picture on demand, so start it again
            self._open(size)
            made = self._run(self._codec, frame, True)
            if not (made and made[1]):
                raise Broken(f"{self.name} makes no key pictures")
        return made


class Rate:
    """The bitrate, from what the viewer reports. Kept apart from the network, so that it can be tested.

    remb is the most the viewer thinks the link can take. It says little while less than that is sent,
    so it only counts as trouble when it is under what is really being sent."""

    LEAST, MOST = 500_000, 16_000_000

    def __init__(self, now, target=6_000_000):
        self.target, self._calm, self._raised, self._cut = target, now, now, -1e9
        self._sent = deque()

    def sent(self, now, size):
        self._sent.append((now, size))

    def sending(self, now):
        while self._sent and now - self._sent[0][0] > 1:
            self._sent.popleft()
        return sum(n for _, n in self._sent) * 8

    def cut(self, now, by=.8):
        self.target, self._calm, self._cut = max(self.LEAST, self.target * by), now, now

    def heard(self, now, remb=None, loss=0.0, rough=False, bad=False, hold=False):
        """Returns the target. rough, bad: what latency.Path says. hold: others gave way first, so wait for what that does."""
        sending, want = self.sending(now), self.target
        if remb and remb < .9 * sending:
            want = min(want, remb * .95)
        if hold:
            self._calm = now
        elif (loss > .1 or rough) and now - self._cut > 1:
            want = min(want, self.target * (.5 if bad else .8))
        if want < self.target:
            self._calm = self._cut = now
        elif now - self._calm > 3 and now - self._raised > 1 and sending > .5 * self.target and loss < .02 and not rough:
            want, self._raised = self.target * 1.1, now
        self.target = max(self.LEAST, min(self.MOST, want))
        return self.target


def worth(old, new, live=True):
    """Whether a new bitrate is different enough to use. Without live, each change costs a key picture."""
    change = abs(new - old)
    return change >= old * (.05 if live else .25) and change >= (20_000 if new < old else 100_000)
