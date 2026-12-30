# Optional local Ableton link

Install python-osc==1.9.3 with pip in the sender environment and enable
[AbletonOSC](https://github.com/ideoforms/AbletonOSC/tree/0ca68214bd62c9b5cb641ca34006cfd70ba94430)
in Live. Nothing starts automatically. From senders, import Link from
splicesend.ableton. Use one Link() on one dedicated worker. It reserves
127.0.0.1 UDP 11001 and sends only to 127.0.0.1 port 11000. Call close()
in finally. A busy port raises OSError. Reads return None on timeout
(350 ms per query). Each call retries communication independently.
Writes return local send success only. UDP provides no confirmation.
Indices start at zero. Avoid changing the set during reads or ramps.

* state() returns a dict with tempo, is_playing and selected_track.
* action(name) accepts play, stop, undo, redo, new_midi_track and
  new_audio_track (append). Pass a second boolean for record (Arrangement
  record mode), loop or metronome. Pass source track, source slot,
  target track and empty target slot for duplicate_clip. quantize raises
  NotImplementedError because the linked API has no clip quantize command.
* device() returns (track, device, rows) with (name, value, min, max)
  per parameter of the selected device.
* set_parameter(index, target, seconds=.1) blocks for a linear ramp
  of up to 60 seconds. Targets clamp to range. Zero requests one change.
* notes(track, slot, key, scale, notes) adds 1–32 unmuted notes to an
  existing MIDI clip. Supply a root pitch class (C=0), allowed semitone
  offsets such as [0,2,4,5,7,9,11] for major and tuples of MIDI pitch,
  start beat, duration in beats and velocity (1–127). An invalid note
  rejects the whole batch with ValueError.
