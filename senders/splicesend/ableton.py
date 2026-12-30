"""Optional synchronous AbletonOSC client. Use on one worker thread."""
import math
import socket
import time

from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.osc_packet import OscPacket, ParseError


class Link:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 11001))
        self.last = 0

    def close(self):
        self.sock.close()

    def _send(self, path, *args):
        msg = OscMessageBuilder(address="/live/" + path)
        for arg in args:
            msg.add_arg(arg)
        try:
            self.sock.sendto(msg.build().dgram, ("127.0.0.1", 11000))
            return True
        except OSError:
            return False

    def _get(self, path, *ids):
        if not self._send(path, *ids):
            return None
        end = time.monotonic() + .35
        while (remaining := end - time.monotonic()) > 0:
            try:
                self.sock.settimeout(remaining)
                packet, peer = self.sock.recvfrom(65535)
                if peer[0] != "127.0.0.1":
                    continue
                for item in OscPacket(packet).messages:
                    msg = item.message
                    if msg.address == "/live/" + path and tuple(msg.params[:len(ids)]) == ids:
                        return msg.params[len(ids):]
            except ParseError:
                continue
            except OSError:
                break
        return None

    def state(self):
        result = {}
        for field in ("song/get/tempo", "song/get/is_playing", "view/get/selected_track"):
            value = self._get(field)
            if not value:
                return None
            result[field.split("/")[-1]] = value[0]
        return result

    def action(self, name, *args):
        commands = {"play": "start_playing", "stop": "stop_playing",
                    "undo": "undo", "redo": "redo", "new_midi_track": "create_midi_track",
                    "new_audio_track": "create_audio_track"}
        if name in commands and not args:
            return self._send("song/" + commands[name], *([-1] if name.startswith("new_") else []))
        if name in ("record", "loop", "metronome") and len(args) == 1 and type(args[0]) is bool:
            return self._send("song/set/" + ("record_mode" if name == "record" else name), int(args[0]))
        if name == "duplicate_clip" and len(args) == 4:
            _indices(*args)
            return self._send("clip_slot/duplicate_clip_to", *args)
        if name == "quantize":
            raise NotImplementedError("quantize unsupported by AbletonOSC")
        raise ValueError("Unknown action or invalid arguments")

    def device(self):
        ids = self._get("view/get/selected_device")
        if not ids or len(ids) != 2:
            return None
        _indices(*ids)
        cols = [self._get("device/get/parameters/" + key, *ids)
                for key in ("name", "value", "min", "max")]
        if None in cols or len(set(map(len, cols))) != 1:
            return None
        return (*ids, list(zip(*cols)))

    def set_parameter(self, index, target, seconds=.1):
        _indices(index)
        if not math.isfinite(target) or not 0 <= seconds <= 60:
            raise ValueError("Invalid ramp")
        device = self.device()
        if not device:
            return False
        track, dev, rows = device
        _, start, low, high = rows[index]
        goal = min(high, max(low, target))
        steps = max(1, math.ceil(seconds * 60))
        for i in range(1, steps + 1):
            time.sleep(max(seconds / steps, self.last + 1/60 - time.monotonic()))
            value = start + (goal - start) * i / steps
            if not self._send("device/set/parameter/value", track, dev, index, float(value)):
                return False
            self.last = time.monotonic()
        return True

    def notes(self, track, slot, key, scale, notes):
        _indices(track, slot, key, *scale)
        if key > 11 or not scale or max(scale) > 11:
            raise ValueError("Invalid key or scale")
        args = []
        for pitch, beat, duration, velocity in notes:
            _indices(pitch, velocity)
            if (pitch > 127 or (pitch-key) % 12 not in scale or not 1 <= velocity <= 127
                    or not 0 <= beat < 1e9 or not 0 < duration < 1e9):
                raise ValueError("Invalid or out-of-scale note")
            args.extend((pitch, float(beat), float(duration), velocity, 0))
        if not 1 <= len(args) <= 160:
            raise ValueError("Supply 1 to 32 notes")
        return self._send("clip/add/notes", track, slot, *args)


def _indices(*values):
    if any(type(v) is not int or not 0 <= v < 2**31 for v in values):
        raise ValueError("Expected nonnegative integer")
