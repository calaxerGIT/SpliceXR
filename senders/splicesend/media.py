"""Every player that tells Windows what it plays: Spotify, Apple Music, browser tabs with SoundCloud or YouTube, and others.

Uses the same optional packages as music.py. What a player offers differs, so each session says what it can do.
Nothing is fetched from the internet: the artwork is the one the player gave to Windows.

Windows tells when something changes, and then it is read. A slow look every few seconds finds what no event told.
"""
import asyncio
import base64
import hashlib
import io
import re
import threading
import time
from collections import OrderedDict
from datetime import timezone

from PIL import Image

ACTIONS = ("play", "pause", "toggle", "stop", "next", "previous", "seek", "volume", "mute")
MOST = 8
SLOW, FAST = 3, .5              # seconds between looks, with and without Windows' events
ART_BYTES, ART_SIDE, ART_SIZE = 8_000_000, 4096, 512         # the largest that is read, its longest side, and what the page gets
SETTLES = 5                     # seconds in which a new track may still get its right artwork
KNOWN = (("spotify", "Spotify"), ("applemusic", "Apple Music"), ("appleinc.itunes", "iTunes"), ("soundcloud", "SoundCloud"),
         ("chrome", "Chrome"), ("msedge", "Edge"), ("microsoftedge", "Edge"), ("firefox", "Firefox"), ("brave", "Brave"), ("opera", "Opera"),
         ("308046b0af4a39cb", "Firefox"), ("vlc", "VLC"), ("stremio", "Stremio"), ("zunemusic", "Media Player"), ("tidal", "TIDAL"), ("discord", "Discord"))


class MediaError(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


def friendly(source):
    """The player's name from Windows' id for it, such as 'SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify'."""
    low = source.lower()
    for part, name in KNOWN:
        if part in low:
            return name
    last = re.split(r"[\\/!]", source)[-1]
    return re.sub(r"\.exe$", "", last, flags=re.I)[:40] or "Player"


def small(raw):
    """A data: address of a picture that is not too large, or None. Never the bytes that came in."""
    if not 0 < len(raw) <= ART_BYTES:
        return None
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "BMP", "WEBP", "GIF")) as im:
            if max(im.size) > ART_SIDE:
                return None
            im.draft("RGB", (ART_SIZE, ART_SIZE))
            clear = im.convert("RGBA")
        clear.thumbnail((ART_SIZE, ART_SIZE))
        out = io.BytesIO()
        flat = Image.new("RGB", clear.size)
        flat.paste(clear, mask=clear.getchannel("A"))
        flat.save(out, "JPEG", quality=82)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


async def _artwork(ref):
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    stream = await ref.open_read_async()
    try:
        size = stream.size
        if not 0 < size <= ART_BYTES:
            return None
        return small(bytes(await stream.read_async(Buffer(size), size, InputStreamOptions.NONE))[:size])
    finally:
        stream.close()


def _plain(name):
    name = re.sub(r"[\W_]+", "", name.casefold())
    return {"microsoftmediaplayer": "mediaplayer", "applemusicwin": "applemusic"}.get(name, name)


def volume_of(name, mixer):
    """The mixer row of the same program, or None. Windows does not link the two, so this goes by name."""
    row = next((a for a in mixer.get("apps", []) if _plain(a["name"]) == _plain(name)), None)
    return row and dict(id=row["id"], volume=row["volume"], muted=row["muted"])


class WindowsPlayers:
    """The part that needs Windows. Each call opens and leaves its own event loop, as music.py does.

    The events come on threads of Windows. They only call changed(), and the next read() does the work.
    """

    def __init__(self):
        self.changed = None                  # set it before the first read to hear of changes
        self.live = False                    # whether every session told about its changes at the last read
        self._manager, self._ends, self._heard, self._stale = None, [], None, True

    def _tell(self, *_):
        if self.changed:
            self.changed()

    def _others(self, *_):
        self._stale = True
        self._tell()

    def _follow(self, manager, found):
        """Ask for the events of these sessions, once each. The objects must be kept, or the events end."""
        keys = [key for key, *_ in found]
        try:
            if self._manager is None:
                manager.add_sessions_changed(self._others)
                manager.add_current_session_changed(self._tell)
                self._manager = manager
            if self._stale or keys != self._heard:
                self._stale = False          # before asking, so that a change meanwhile counts
                self._let_go()
                for _, _, s, _ in found:
                    for what in ("media_properties", "playback_info", "timeline_properties"):
                        token = getattr(s, f"add_{what}_changed")(self._tell)
                        self._ends.append((getattr(s, f"remove_{what}_changed"), token))
                self._heard = keys
            self.live = True
        except Exception:                    # a session closed meanwhile: look often, and try again
            self._stale, self.live = True, False

    def _let_go(self):
        ends, self._ends = self._ends, []
        for end, token in ends:
            try:
                end(token)
            except Exception:                # its player has closed
                pass

    @staticmethod
    async def _sessions(follow=lambda manager, found: None):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = await Manager.request_async()
        current = manager.get_current_session()
        found, seen = [], {}
        listed = list(manager.get_sessions())
        if current:              # among the first, however many there are
            listed.sort(key=lambda s: s.source_app_user_model_id != current.source_app_user_model_id)
        for s in listed[:MOST]:
            source = s.source_app_user_model_id
            seen[source] = seen.get(source, 0) + 1      # two sessions of one program get numbers
            found.append((hashlib.sha256(f"{source}#{seen[source]}".encode()).hexdigest()[:12], source, s,
                          bool(current) and source == current.source_app_user_model_id and seen[source] == 1))
        follow(manager, found)
        return found

    async def _one(self, known, key, source, s, current):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
        media = await asyncio.wait_for(s.try_get_media_properties_async(), 1)
        info, line = s.get_playback_info(), s.get_timeline_properties()
        c, start = info.controls, line.start_time.total_seconds()
        playing, duration = info.playback_status == Status.PLAYING, max(0.0, line.end_time.total_seconds() - start)
        stamp = line.last_updated_time
        stamp = (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
        track = hashlib.sha256("\0".join((source, media.title, media.artist, media.album_title)).encode()).hexdigest()[:16]
        art = known(track)
        if art is None and media.thumbnail:
            try:
                art = await asyncio.wait_for(_artwork(media.thumbnail), .75)
            except Exception:
                art = None
        return dict(id=key, source=source, current=current, track=track, title=media.title[:256], artist=media.artist[:256],
                    album=media.album_title[:256], state="playing" if playing else
                    "paused" if info.playback_status == Status.PAUSED else "stopped",
                    position=line.position.total_seconds() - start, stamp=stamp, duration=duration,
                    rate=1.0 if info.playback_rate is None else info.playback_rate, art=art,
                    can=dict(play=c.is_play_enabled, pause=c.is_pause_enabled, toggle=c.is_play_pause_toggle_enabled,
                             stop=c.is_stop_enabled, next=c.is_next_enabled, previous=c.is_previous_enabled,
                             seek=bool(duration and c.is_playback_position_enabled)))

    async def _read(self, known):
        made = await asyncio.gather(*(self._one(known, *s) for s in await self._sessions(self._follow)), return_exceptions=True)
        return [m for m in made if type(m) is dict]       # not one that closed meanwhile, or is still starting

    def read(self, known):
        return asyncio.run(asyncio.wait_for(self._read(known), 5))

    async def _command(self, key, action, position):
        s = next((s for k, _, s, _ in await self._sessions() if k == key), None)
        if s is None:
            raise MediaError("not_found", "That player has closed.")
        if action == "seek":
            line = s.get_timeline_properties()
            if position + line.start_time.total_seconds() > line.end_time.total_seconds():
                raise MediaError("bad_request", "That is past the end.")
            return await s.try_change_playback_position_async(round((line.start_time.total_seconds() + position) * 1e7))
        return await dict(play=s.try_play_async, pause=s.try_pause_async, toggle=s.try_toggle_play_pause_async, stop=s.try_stop_async,
                          next=s.try_skip_next_async, previous=s.try_skip_previous_async)[action]()

    def command(self, key, action, position=None):
        return asyncio.run(asyncio.wait_for(self._command(key, action, position), 4))


class Media:
    def __init__(self, players=None, mixer=None):
        self._players, self._mixer = players or WindowsPlayers(), mixer
        self._lock, self._art, self._base, self._first = threading.Lock(), OrderedDict(), {}, {}

    def on_change(self, tell):
        """tell() is called when a player changed something, if Windows says so."""
        self._players.changed = tell

    def every(self):
        """Seconds until the next look, if nothing is heard before."""
        return SLOW if getattr(self._players, "live", False) is True else FAST

    @staticmethod
    def _place(s, was, now, moving):
        """Where the track is now. A player says where it was at a moment ("stamp"), often only when it starts, stops or seeks."""
        stamp, at = s.get("stamp"), s["position"]
        if stamp is None:                        # it is from now
            return at
        if was and (was["stamp"], was["said"]) == (stamp, at):       # nothing new was said, so go on from what we know
            if was["track"] != s["track"]:
                return at + (now - stamp) * moving if 0 <= now - stamp < 3 else 0.0      # older words were about the track before
            return was["position"] + (now - was["at"]) * was["moving"]
        gone = at + max(0, now - stamp) * moving
        return at if s["duration"] and gone > s["duration"] + 2 else gone    # it cannot have played on all that time

    def _steady(self, s, now):
        """Position as {position, at}: where it was at a time. It is sent again only when it jumps, not each second."""
        was, moving = self._base.get(s["id"]), s["rate"] if s["state"] == "playing" else 0.0
        place = min(max(0.0, self._place(s, was, now, moving)), s["duration"]) if s["duration"] else 0.0
        said = dict(track=s["track"], moving=moving, stamp=s.get("stamp"), said=s["position"])
        if was and was["track"] == s["track"] and was["moving"] == moving and \
                abs(was["position"] + (now - was["at"]) * moving - place) < 1:
            return {**was, **said}
        return dict(said, position=round(place, 2), at=now)

    def _known(self, track):
        """Its artwork, once that is settled: a player often sends the title first and the picture of the track before."""
        return self._art[track][1] if track in self._art and time.monotonic() - self._first.get(track, 0) > SETTLES else None

    def _keep(self, s):
        """The artwork's id for the page, or None. Another picture gets another id."""
        track, url = s["track"], s["art"]
        have = self._art.get(track)
        if url and not (have and have[1] == url):
            have = self._art[track] = (track if not have else track + "." + hashlib.sha256(url.encode()).hexdigest()[:8]), url
        if have:
            self._art.move_to_end(track)
        while len(self._art) > 24:
            self._art.popitem(last=False)
        return have and have[0]

    def read(self):
        """{sessions: [...]}, the one Windows prefers first."""
        with self._lock:
            try:
                found = self._players.read(self._known)
            except ImportError:
                raise MediaError("unavailable", "The optional media packages are not installed on the PC.") from None
            now, rows, base = time.time(), [], {}
            self._first = {s["track"]: self._first.get(s["track"], time.monotonic()) for s in found}
            try:
                mixer = self._mixer.listing() if self._mixer else {}
            except Exception:            # no sound device: the players are still there
                mixer = {}
            for s in found:
                base[s["id"]] = b = self._steady(s, now)
                name = friendly(s["source"])
                rows.append(dict(id=s["id"], app=name, current=s["current"], title=s["title"], artist=s["artist"], album=s["album"],
                                 state=s["state"], duration=round(s["duration"], 2), position=b["position"], at=round(b["at"] * 1000),
                                 rate=s["rate"], art=self._keep(s), can=s["can"],
                                 volume=volume_of(name, mixer)))
            self._base = base
        return dict(sessions=sorted(rows, key=lambda r: (not r["current"], r["app"], r["id"])))

    def art(self, key):
        """A data: address, or None."""
        with self._lock:
            return next((url for name, url in self._art.values() if name == key), None)

    def command(self, key, action, value=None):
        if action not in ACTIONS or type(key) is not str:
            raise ValueError("action")
        if action in ("volume", "mute"):
            if action == "volume" and (type(value) not in (int, float) or not 0 <= value <= 1) or action == "mute" and type(value) is not bool:
                raise ValueError("value")
            row = next((s for s in self.read()["sessions"] if s["id"] == key), None)
            if row is None:
                raise MediaError("not_found", "That player has closed.")
            if not row["volume"] or not self._mixer.change(row["volume"]["id"], *((value, None) if action == "volume" else (None, value))):
                raise MediaError("not_supported", "Windows has no separate volume for that player now.")
            return
        if action == "seek":
            if type(value) not in (int, float) or not 0 <= value <= 31_536_000:
                raise ValueError("value")
        elif value is not None:
            raise ValueError("value")
        with self._lock:
            try:
                done = self._players.command(key, action, value)
            except ImportError:
                raise MediaError("unavailable", "The optional media packages are not installed on the PC.") from None
            if not done:
                raise MediaError("not_supported", "The player declined this.")
