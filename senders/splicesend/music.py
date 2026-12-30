"""Optional Windows system media session remote. Install in the sender venv:

python -m pip install winrt-Windows.Media.Control winrt-Windows.Media winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Storage.Streams

Uses the current Windows media session, including supported browser tabs.
No service tokens, network artwork fetches or simulated key presses.
"""
import asyncio
import base64
import threading
from datetime import datetime, timezone

_ACTIONS = ("state", "toggle", "previous", "next", "seek")


async def _art(ref):
    if not ref:
        return ""
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    stream = await ref.open_read_async()
    try:
        size = stream.size
        if not 0 < size <= 512 * 1024:
            return ""
        buf = await stream.read_async(Buffer(size), size, InputStreamOptions.NONE)
        data = bytes(buf)[:size]
        for signature, mime in ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png")):
            if data.startswith(signature):
                return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")
        return ""
    finally:
        stream.close()


async def _session(action, target):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    manager = await Manager.request_async()
    session = manager.get_current_session()
    if not session:
        return {"error": "Start playback in a Windows media app first."}
    if action != "state":
        if action == "seek":
            timeline = session.get_timeline_properties()
            start = timeline.start_time.total_seconds()
            if (not session.get_playback_info().controls.is_playback_position_enabled
                    or target + start > timeline.end_time.total_seconds()):
                return {"error": "Seeking unavailable for this track."}
            accepted = await session.try_change_playback_position_async(round((start + target) * 10_000_000))
        else:
            command = {"next": session.try_skip_next_async,
                       "previous": session.try_skip_previous_async,
                       "toggle": session.try_toggle_play_pause_async}[action]
            accepted = await command()
        if not accepted:
            return {"error": "Player declined this control."}

    media = await session.try_get_media_properties_async()
    info = session.get_playback_info()
    timeline = session.get_timeline_properties()
    playing = info.playback_status == Status.PLAYING
    duration = max(0, (timeline.end_time - timeline.start_time).total_seconds())
    position = (timeline.position - timeline.start_time).total_seconds()
    if playing and duration:
        stamp = timeline.last_updated_time
        age = (datetime.now(timezone.utc) - stamp.replace(tzinfo=timezone.utc)).total_seconds()
        if 0 < age < duration:
            position += age * (1 if info.playback_rate is None else info.playback_rate)
    try:
        art = await asyncio.wait_for(_art(media.thumbnail), 0.75)
    except Exception:
        art = ""
    return dict(title=media.title[:256], artist=media.artist[:256],
                source=session.source_app_user_model_id[:256], playing=playing,
                position=max(0, min(position, duration)), duration=duration, art=art,
                canSeek=bool(duration and info.controls.is_playback_position_enabled))


class Music:
    def __init__(self):
        self.lock = threading.Lock()

    def request(self, body):
        if not isinstance(body, dict) or body.get("action") not in _ACTIONS:
            return {"error": "Unknown media action."}
        action = body["action"]
        target = body.get("position")
        if action == "seek":
            if (set(body) != {"action", "position"} or type(target) not in (int, float)
                    or not 0 <= target <= 31_536_000):
                return {"error": "Invalid seek position."}
        elif set(body) != {"action"}:
            return {"error": "Unexpected media arguments."}
        if not self.lock.acquire(blocking=False):
            return {"error": "Media player busy."}
        try:
            return asyncio.run(asyncio.wait_for(_session(action, target), 4))
        except ImportError:
            return {"error": "Install the optional Windows media packages on the PC."}
        except (Exception, asyncio.CancelledError):
            return {"error": "Could not read the Windows player. Refresh before retrying."}
        finally:
            self.lock.release()
