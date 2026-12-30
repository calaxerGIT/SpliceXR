"""The opened screen as video for the phone: WebRTC, over Tailscale only. Needs aiortc and PyAV.

THIS OPENS A NETWORK SOCKET, which nothing else in Splice XR does outside 127.0.0.1. While a phone watches
video there is one UDP port, chosen by Windows, on this PC's Tailscale address and on no other. No outside
server is asked for anything (no STUN or TURN), and only Tailscale addresses are offered or answered.
Whoever sends to that port needs the password made for that one viewer, which the phone gets over the
private HTTPS link, and the pictures are encrypted for the phone's own certificate.

Pictures are thrown away before they are encoded, never after: every H.264 picture builds on the last one.
That, the limits on key pictures and sending with the time it leaves follow Vibepollo (GPLv3, webrtc_stream.cpp).
"""
import asyncio
import ipaddress
import re
import threading
import time
from collections import deque
from fractions import Fraction

from .latency import Frames, Path, Stages

try:
    import aioice
    import aiortc
    import av
    from aioice import ice
    from aiortc.mediastreams import MediaStreamTrack
    from aiortc.rtp import RTCP_PSFB_APP, RtcpPsfbPacket, RtcpRrPacket, RtcpSrPacket, unpack_remb_fci
    from .video import CLOCK, SOFTWARE, Encoder, NoEncoder, Rate, worth
except ImportError:
    aiortc, MediaStreamTrack = None, object

PINNED = {"aiortc": "1.18.0", "aioice": "0.15.1"}   # this file reaches inside these two, so only these versions
TAILNET = ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48")
LONGEST_OFFER = 16384
MOST = 2             # viewers at once
WAITING = 2          # encoded pictures that may wait to be sent. While they do, new ones are not encoded
ALIVE = .4           # a still screen is sent this often, so that the phone knows it is not stuck
SHARPEN = 5          # and this many times quickly after it stops, as each one adds detail
CONNECT, SILENT = 8, 6   # seconds to connect, and without a word from the phone, before giving up


class Refused(Exception):
    def __init__(self, status, why):
        super().__init__(why)
        self.status = status


def tailnet(address):
    """Whether this is an address that only Tailscale hands out."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip.version == net.version and ip in net for net in TAILNET)


def own_address(status):
    """This PC's Tailscale address from `tailscale status --json`, or None."""
    found = [a for a in (status.get("Self") or {}).get("TailscaleIPs") or [] if isinstance(a, str) and tailnet(a)]
    return next((a for a in found if ":" not in a), found[0] if found else None)


def missing():
    """Why video cannot be used here, or None."""
    if aiortc is None:
        return "its extra packages are not installed (requirements-video.txt)"
    for module, version in ((aiortc, PINNED["aiortc"]), (aioice, PINNED["aioice"])):
        if module.__version__ != version:
            return f"{module.__name__} has to be version {version}"


def clean_offer(sdp, welcome=tailnet):
    """The phone's offer with only what is needed here: one video to receive, and Tailscale addresses.

    Other addresses are left out, so that this PC never sends anything to them. A .local name would also
    open a second socket to look it up. The phone's own first message shows where it is."""
    if type(sdp) is not str or not 0 < len(sdp) <= LONGEST_OFFER or not re.fullmatch(r"[\x20-\x7e\r\n]+", sdp):
        raise ValueError("not an offer")
    lines, kept = [x for x in re.split(r"\r?\n", sdp) if x], []
    media = [x for x in lines if x.startswith("m=")]
    if lines[0] != "v=0" or len(media) != 1 or not re.fullmatch(r"m=video \d{1,5} UDP/TLS/RTP/SAVPF( \d{1,3}){1,64}", media[0]) \
            or "a=recvonly" not in lines or not any(re.match(r"a=rtpmap:\d+ H264/90000$", x) for x in lines) \
            or sum(x.startswith("a=ice-ufrag:") for x in lines) != 1 or sum(x.startswith("a=ice-pwd:") for x in lines) != 1 \
            or not any(re.fullmatch(r"a=fingerprint:sha-(256|384|512) [0-9A-Fa-f:]{95,191}", x) for x in lines):
        raise ValueError("not an offer to receive one H.264 video")
    for x in lines:
        if x.startswith("a=candidate:"):
            part = x.split()
            if len(part) < 8 or part[1] != "1" or part[2].lower() != "udp" or part[7] != "host" or not welcome(part[4]) \
                    or sum(k.startswith("a=candidate:") for k in kept) >= 4:
                continue
        elif x.startswith("a=end-of-candidates") or x.startswith("a=remote-candidates"):
            continue             # left open, because the address that counts may still have to show itself
        kept.append(x)
    return "\r\n".join(kept) + "\r\n"


class Tap:
    """Sees every picture a Stream takes, before it is made into a JPEG.

    While video is watched and nobody asks for JPEGs of the same screen, only enough of them are made to
    keep it alive for others. HOOK: this stands in for stream.shots.put, whose items are (time taken,
    (width, height, BGRX), moving, valid). A stream that offers its pictures itself would replace it."""

    def __init__(self, stream, asked):
        self.stream, self._asked, self.viewers, self._made = stream, asked, set(), -1e9
        self._put = stream.shots.put
        stream.shots.put = self.put

    def put(self, item):
        for v in tuple(self.viewers):
            v.offer(item)
        now = time.monotonic()
        if any(v.playing for v in tuple(self.viewers)) and now - self._asked() > 1 and now - self._made < ALIVE * .9:
            return False
        self._made = now
        return self._put(item)

    def off(self):
        self.stream.shots.__dict__.pop("put", None)


class Track(MediaStreamTrack):
    """Hands pictures that are already H.264 to aiortc, each stamped with the time it leaves."""

    kind = "video"

    def __init__(self, session):
        super().__init__()
        self._session = session

    async def recv(self):
        data, key, made = await self._session.next_picture()
        wait = self._session.pace and self._session.pace(len(data), key)
        if wait:
            await asyncio.sleep(min(wait, .1))
        now = time.monotonic()
        self._session.stages.left(now, now - made)
        packet = av.Packet(data)
        packet.pts, packet.time_base = self._session.stamp(), Fraction(1, CLOCK)
        return packet


class Session:
    """One viewer, one screen, one encoder. The encoder has a thread of its own."""

    pace = None      # HOOK: pace(bytes, is it a key picture) gives the seconds to wait before it is sent

    def __init__(self, owner, viewer, slot, stream):
        self.owner, self.viewer, self.slot, self.stream = owner, viewer, slot, stream
        self.pc = self.encoder_name = None
        self.playing, self.frames, self.size = False, 0, 0
        self._cond, self._new, self._last = threading.Condition(), None, None
        self._over = threading.Event()
        self._key, self._keyed = True, -1e9
        self._waited = False
        self._out, self._ready, self._stamp = deque(), asyncio.Event(), 0
        self._began = self._heard = time.monotonic()
        self._rate, self._held = Rate(self._began), False
        self.stages, self.path, self.pictures = Stages(self._began), Path(), Frames(self._began)
        self._after, self._fresh = 0, False
        self._thread = threading.Thread(target=self._work, name=f"video{slot}", daemon=True)

    # From the thread that takes the pictures
    def offer(self, item):
        with self._cond:
            self._new = item         # the newest one only
            self._cond.notify()

    # On the network's thread
    async def connect(self, offer):
        self.pc = pc = aiortc.RTCPeerConnection(aiortc.RTCConfiguration(iceServers=[]))
        way = pc.addTransceiver(Track(self), direction="sendonly")
        way.setCodecPreferences([c for c in aiortc.RTCRtpSender.getCapabilities("video").codecs
                                 if c.mimeType.lower() in ("video/h264", "video/rtx")])
        self._listen(way.sender)

        @pc.on("connectionstatechange")
        def changed():
            if pc.connectionState == "connected":
                self._heard = time.monotonic()
                self.playing = True
                with self._cond:
                    self._cond.notify()
            elif pc.connectionState in ("failed", "closed", "disconnected"):
                self.end()
        try:
            await pc.setRemoteDescription(aiortc.RTCSessionDescription(offer, "offer"))
            await pc.setLocalDescription(await pc.createAnswer())
        except Exception as e:           # whatever the parser makes of it, it was not an offer we can use
            raise ValueError(f"offer not usable: {type(e).__name__}") from e
        self._check(way)
        link = way.sender.transport
        link.on("statechange", lambda: link.state in ("closed", "failed") and self.end())     # the phone said goodbye
        return pc.localDescription.sdp

    def _check(self, way):
        """The sockets that are really open, and what the answer says about them."""
        connection = way.sender.transport.transport.iceGatherer._connection
        ours = ipaddress.ip_address(self.owner.address)
        open_ = [p.transport.get_extra_info("sockname")[0] for p in connection._protocols]
        said = re.findall(r"^a=candidate:\S+ \d+ \S+ \d+ (\S+) ", self.pc.localDescription.sdp, re.M)
        if not open_ or any(ipaddress.ip_address(a) != ours for a in open_ + said) or connection.stun_server or connection.turn_server:
            raise RuntimeError("video would use another address than Tailscale's")

    def _listen(self, sender):
        pass_on = sender._handle_rtcp_packet

        async def heard(packet):
            now = self._heard = time.monotonic()
            remb = None
            about = next((r for r in packet.reports if r.ssrc == sender._ssrc), None) \
                if isinstance(packet, (RtcpRrPacket, RtcpSrPacket)) else None        # not the one about what was sent again
            if about:
                self._report(now, about, sender)
            elif isinstance(packet, RtcpPsfbPacket) and packet.fmt == RTCP_PSFB_APP:
                try:
                    remb = unpack_remb_fci(packet.fci)[0]
                except ValueError:
                    pass
            if remb or about:
                self._rate.heard(now, remb, self.path.loss, self.path.rough, self.path.bad, self._held)
                self.pictures.fit(now, self._rate.target)
            await pass_on(packet)
        sender._handle_rtcp_packet = heard
        sender._send_keyframe = self.key          # the phone lost something

    def _report(self, now, r, sender):
        """A receiver report. aiortc's own round trip is an average over many seconds, which is too slow to steer by."""
        rtt = None
        if r.dlsr and r.lsr == sender._RTCRtpSender__lsr:
            rtt = max(0., now - sender._RTCRtpSender__lsr_time - r.dlsr / 65536)
        self.path.heard(now, r.fraction_lost / 256, r.jitter / CLOCK, rtt)
        # The screen in use gives way last: at the first sign of trouble the others do, at the second it does too.
        self._held = self.path.rough and not self.path.bad and not self._waited and self.owner.others_first(self, now)
        self._waited = self.path.rough and (self._waited or self._held)

    def give_way(self, now):
        self._rate.cut(now)
        self.pictures.fit(now, self._rate.target)

    def viewed(self, measures):
        """What the viewer measured. On the network's thread, like all that steers."""
        self.pictures.viewed(time.monotonic(), measures)

    def measured(self):
        now = time.monotonic()
        return dict(self.stages.read(now), **self.path.read(now), viewer=self.viewer, slot=self.slot, encoder=self.encoder_name,
                    hardware=self.encoder_name and self.encoder_name != SOFTWARE, target_mbps=round(self._rate.target / 1e6, 2),
                    fps_limit=self.pictures.limit)

    def key(self):
        """Ask for a key picture, at most one a second."""
        with self._cond:
            if time.monotonic() - self._keyed >= 1:
                self._key = True
                self._cond.notify()

    async def next_picture(self):
        while not self._out:
            self._ready.clear()
            await self._ready.wait()
        made = self._out.popleft()
        with self._cond:
            self._cond.notify()
        return made

    def stamp(self):
        self._stamp = max(self._stamp + 1, int(time.monotonic() * CLOCK))
        return self._stamp

    def _push(self, made):
        self._out.append(made)
        self._ready.set()

    # On its own thread
    def _due(self, now):
        """What to encode now: a new picture, or the last one again."""
        if not self.playing or len(self._out) >= WAITING:
            return None
        item, gap = self._new, 1 / self.pictures.limit if self.pictures.step else 0
        self._fresh = False
        if item and now < self._after - gap / 3:     # too soon after the last one. A newer one may still replace it
            item = None
        if item:
            self._after = max(self._after + gap, now)
            self._new, still = None, self._last and self._last[1] is item[1]
            self._last, self._again = item, self._again if still else 0
            self._next, self._fresh = now + .1, not still
            return item
        if self._last and (self._key or self._again < SHARPEN and now >= self._next):
            self._again, self._next = self._again + 1, now + .1
            return self._last

    def _work(self):
        encoder, used, changed, self._again, self._next = Encoder(self._rate.target), self._rate.target, 0, 0, 0
        times, looked = deque(maxlen=20), -1e9
        try:
            while not self._over.is_set():
                now = time.monotonic()
                if self.owner.find(self.slot) is not self.stream or \
                        now - (self._heard if self.playing else self._began) > (SILENT if self.playing else CONNECT):
                    break
                if self.playing and now - looked > .25:
                    looked = now
                    self.owner.watching(self.slot)
                with self._cond:
                    item = self._due(now)
                    if item is None:
                        self._cond.wait(self._after - now if self._new and 0 < self._after - now < .05 else .05)
                        continue
                    key = self._key
                if item[3] != self.stream._valid:       # taken before the screens changed, so it must not be shown
                    self._last = None
                    continue
                times.append(now)
                rate = self._rate.target
                live = encoder.name is None or encoder.rate(used)
                if worth(used, rate, live) and (live or now - changed > 3):
                    used, changed = rate, now
                    fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) == times.maxlen and times[-1] > times[0] else 30
                    encoder.rate(used, max(15, min(45, fps)))
                began = time.monotonic()
                made = encoder.encode(*item[1], key=key)
                if made is None:
                    continue
                ended = time.monotonic()
                self.stages.made(ended, began - getattr(item[1], "taken", item[0]) if self._fresh else None, ended - began, len(made[0]))
                if made[1]:
                    with self._cond:
                        self._key, self._keyed = False, now
                if self.encoder_name != encoder.name:
                    self.encoder_name = encoder.name
                    print(f"Video: screen {self.slot} with {encoder.name}", flush=True)
                self.frames, self.size = self.frames + 1, self.size + len(made[0])
                self._rate.sent(now, len(made[0]))
                self.owner.sent[self.slot] = self.owner.sent.get(self.slot, 0) + 1
                self.owner.call(self._push, (*made, ended))
        except NoEncoder as e:
            print(f"Video: {e}. Pictures are used instead.", flush=True)
        except Exception as e:           # video must never take the rest down
            print(f"Video stopped: {type(e).__name__}: {e}", flush=True)
        finally:
            encoder.close()
            self.owner.forget(self)

    def start(self):
        self._thread.start()

    def end(self):
        self._over.set()
        with self._cond:
            self._cond.notify()


class Video:
    """All viewers. streams: functions that give the running Streams. feed(slot): the window's Feed, if any."""

    Refused = Refused
    chosen = staticmethod(lambda: None)      # the slot that input goes to, if somebody knows

    def __init__(self, address, asked, streams, feed=lambda slot: None, sent=None, welcome=tailnet):
        if why := missing():
            raise RuntimeError(why)
        if not welcome(address):
            raise RuntimeError("this PC has no Tailscale address")
        self.address, self.welcome = address, welcome
        self._asked, self._streams, self._feed = asked, streams, feed
        self.sent = {} if sent is None else sent
        self._lock, self._sessions, self._taps, self._closed = threading.RLock(), {}, {}, False
        ice.get_host_addresses = lambda use_ipv4, use_ipv6: [address]      # the only place aioice looks for addresses
        self._loop = asyncio.new_event_loop()
        self._runner = threading.Thread(target=self._loop.run_forever, name="video network", daemon=True)
        self._runner.start()

    def call(self, f, *a):
        try:
            self._loop.call_soon_threadsafe(f, *a)
        except RuntimeError:             # already closed
            pass

    def find(self, slot):
        return next((s for source in self._streams for s in list(source()) if s.slot == slot), None)

    def watching(self, slot):
        """Keep the screen at full speed, as asking for its pictures would."""
        self._asked.hold(slot)
        feed = self._feed(slot)
        if feed:
            feed.asked = time.monotonic()

    def sessions(self):
        with self._lock:
            return list(self._sessions.values())

    def measured(self):
        return [s.measured() for s in self.sessions() if s.playing]

    def heard(self, viewer, slot, measures):
        """A viewer's own numbers. Returns how its video does, or None if it has none of this screen."""
        with self._lock:
            s = self._sessions.get(viewer)
        if s is None or s.slot != slot or not s.playing:
            return None
        self.call(s.viewed, measures)
        now = time.monotonic()
        return dict(rough=s.path.rough or s.pictures.busy(now), fps=s.pictures.limit)

    def in_use(self, session):
        """Video of any screen counts as looked at, so what tells them apart is where the owner's hand is."""
        return session.slot in (self.chosen(), getattr(session.stream.priority, "slot", None)) or self._asked.touched(session.slot)

    def others_first(self, session, now):
        """If this is the screen in use, let the others send less. False if there is nothing to gain that way."""
        if not self.in_use(session):
            return False
        others = [s for s in self.sessions() if s.playing and s.slot != session.slot and s._rate.target > Rate.LEAST and not self.in_use(s)]
        for s in others:
            s.give_way(now)
        return bool(others)

    def start(self, viewer, slot, offer):
        """Answer a viewer's offer. The same viewer's earlier video ends first."""
        offer = clean_offer(offer, self.welcome)
        self.stop(viewer)
        with self._lock:
            stream = self.find(slot)
            if self._closed or stream is None:
                raise Refused(404, "This screen is not shared.")
            if len(self._sessions) >= MOST:
                raise Refused(409, "Too many viewers use video already.")
            session = self._sessions[viewer] = Session(self, viewer, slot, stream)
            tap = self._taps.get(stream) or self._taps.setdefault(stream, Tap(stream, lambda: self._asked.get(slot, (-1e9,))[0]))
            tap.viewers.add(session)
        try:
            answer = asyncio.run_coroutine_threadsafe(asyncio.wait_for(session.connect(offer), 4), self._loop).result(6)
        except BaseException:
            self.forget(session)
            raise
        session.start()
        return answer

    def stop(self, viewer):
        with self._lock:
            session = self._sessions.get(viewer)
        if session:
            session.end()
            self.forget(session)

    def forget(self, session):
        """Close its socket and leave the stream as it was."""
        session.end()
        with self._lock:
            if self._sessions.get(session.viewer) is session:
                del self._sessions[session.viewer]
            tap = self._taps.get(session.stream)
            if tap:
                tap.viewers.discard(session)
                if not tap.viewers:
                    del self._taps[session.stream]
                    tap.off()
            pc, session.pc = session.pc, None
        if pc and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(pc.close(), self._loop)

    def close(self):
        """End every session and close every socket. It cannot be used again."""
        with self._lock:
            self._closed = True
        for s in self.sessions():
            s.end()
            self.forget(s)
            if s._thread.is_alive():
                s._thread.join(2)

        async def finish():
            rest = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            await asyncio.wait(rest, timeout=1.5) if rest else None
        if self._runner.is_alive():
            try:
                asyncio.run_coroutine_threadsafe(finish(), self._loop).result(3)
            except Exception:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._runner.join(2)
            self._loop.close()
