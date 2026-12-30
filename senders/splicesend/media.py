"""Every player that tells Windows what it plays: Spotify, Apple Music, browser tabs with SoundCloud or YouTube, and others.

Uses the same optional packages as music.py. What a player offers differs, so each session says what it can do.
Nothing is fetched from the internet: the artwork is the one the player gave to Windows.
"""
import asyncio
import hashlib
import re
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone

from .music import _art

ACTIONS = ("play", "pause", "toggle", "stop", "next", "previous", "seek", "volume", "mute")
MOST = 8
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


def volume_of(name, mixer):
    """The mixer row of the same program, or None. Windows does not link the two, so this goes by name."""
    row = next((a for a in mixer.get("apps", []) if a["name"].casefold() == name.casefold()), None)
    return row and dict(id=row["id"], volume=row["volume"], muted=row["muted"])


class WindowsPlayers:
    """The part that needs Windows. Each call opens and leaves its own event loop, as music.py does."""

    @staticmethod
    async def _sessions():
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = await Manager.request_async()
        current = manager.get_current_session()
        found, seen = [], {}
        for s in list(manager.get_sessions())[:MOST]:
            source = s.source_app_user_model_id
            seen[source] = seen.get(source, 0) + 1      # two sessions of one program get numbers
            found.append((hashlib.sha256(f"{source}#{seen[source]}".encode()).hexdigest()[:12], source, s,
                          bool(current) and source == current.source_app_user_model_id and seen[source] == 1))
        return found

    async def _read(self, known):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
        made = []
        for key, source, s, current in await self._sessions():
            try:
                media = await asyncio.wait_for(s.try_get_media_properties_async(), 1)
                info, line = s.get_playback_info(), s.get_timeline_properties()
            except Exception:            # it closed meanwhile, or is still starting
                continue
            c, start = info.controls, line.start_time.total_seconds()
            playing, duration = info.playback_status == Status.PLAYING, max(0.0, line.end_time.total_seconds() - start)
            rate = info.playback_rate or 1.0
            since = (datetime.now(timezone.utc) - line.last_updated_time.replace(tzinfo=timezone.utc)).total_seconds()
            position = line.position.total_seconds() - start
            if playing and duration and 0 < since < 86400:
                position += since * rate
            track = hashlib.sha256("\0".join((source, media.title, media.artist, media.album_title)).encode()).hexdigest()[:16]
            art = known(track)
            if art is None and media.thumbnail:
                try:
                    art = await asyncio.wait_for(_art(media.thumbnail), .75)
                except Exception:
                    art = None
            made.append(dict(id=key, source=source, current=current, track=track, title=media.title[:256], artist=media.artist[:256],
                             album=media.album_title[:256], state="playing" if playing else
                             "paused" if info.playback_status == Status.PAUSED else "stopped",
                             position=min(max(0.0, position), duration) if duration else 0.0, duration=duration, rate=rate, art=art,
                             can=dict(play=c.is_play_enabled, pause=c.is_pause_enabled, toggle=c.is_play_pause_toggle_enabled,
                                      stop=c.is_stop_enabled, next=c.is_next_enabled, previous=c.is_previous_enabled,
                                      seek=bool(duration and c.is_playback_position_enabled))))
        return made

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
        self._lock, self._art, self._base = threading.Lock(), OrderedDict(), {}

    def _steady(self, s, now):
        """Position as {position, at}: where it was at a time. It is sent again only when it jumps, not each second."""
        was = self._base.get(s["id"])
        moving = s["rate"] if s["state"] == "playing" else 0.0
        if was and was["track"] == s["track"] and was["moving"] == moving and \
                abs(was["position"] + (now - was["at"]) * moving - s["position"]) < 1.5:
            return was
        return dict(track=s["track"], moving=moving, position=round(s["position"], 2), at=now)

    def read(self):
        """{sessions: [...]}, the one Windows prefers first."""
        with self._lock:
            try:
                found = self._players.read(self._art.get)
            except ImportError:
                raise MediaError("unavailable", "The optional media packages are not installed on the PC.") from None
            now, rows, base = time.time(), [], {}
            try:
                mixer = self._mixer.listing() if self._mixer else {}
            except Exception:            # no sound device: the players are still there
                mixer = {}
            for s in found:
                base[s["id"]] = b = self._steady(s, now)
                if s["art"]:
                    self._art[s["track"]] = s["art"]
                    self._art.move_to_end(s["track"])
                    while len(self._art) > 24:
                        self._art.popitem(last=False)
                name = friendly(s["source"])
                rows.append(dict(id=s["id"], app=name, current=s["current"], title=s["title"], artist=s["artist"], album=s["album"],
                                 state=s["state"], duration=round(s["duration"], 2), position=b["position"], at=round(b["at"] * 1000),
                                 rate=s["rate"], art=s["track"] if s["track"] in self._art else None, can=s["can"],
                                 volume=volume_of(name, mixer)))
            self._base = base
        return dict(sessions=sorted(rows, key=lambda r: (not r["current"], r["app"], r["id"])))

    def art(self, key):
        """A data: address, or None."""
        with self._lock:
            return self._art.get(key)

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
            if not self._players.command(key, action, value):
                raise MediaError("not_supported", "The player declined this.")
