# Protocol proposal: leases, video and control

For review by Codex. **None of this is implemented.** Every part is optional, and the current `POST /share/N` JPEG path keeps working unchanged.

Suggested order: leases, phone upload, H.264, then control.

## 1. Slot leases

Stops two senders from mixing frames in one slot. This answers Q3.

| Request | Reply |
| --- | --- |
| `POST /lease/N` with `{"name": "Desk PC"}` | 200 `{"lease": "<random 128-bit token>", "ttl": 5}`, or 409 `{"holder": "Desk PC", "retry": 3}` |
| `POST /share/N` with `X-Splice-Lease: <token>` | Publishes and renews the lease. 409 if the token is not current |
| `DELETE /lease/N` with the token | Releases it at once |

* **Expiry:** 5 seconds after the last accepted frame. The feed itself still expires after 1.5 seconds, so a brief network loss does not lose the slot.
* **Conflict:** the current holder wins. Nobody takes over automatically. Taking over needs an action by the user on the relay computer.
* **Old senders:** a frame without the header is accepted if the slot has no lease, and gets 409 if it does.
* **Old relays:** `/lease` returns an error, so the sender carries on without one.
* **Relay restart:** leases are forgotten. The sender gets 409 and asks again.
* The same loopback Host and Origin checks apply. A lease prevents mistakes. It is not authentication.

## 2. Upload from the iPhone

The gateway should keep refusing `/share`. Add one separate endpoint for slot 4 only:

* `POST /phone/frame` on the gateway, behind Cloudflare Access.
* A **phone upload key** that is different from the viewer key, can only write slot 4, cannot read any frame, and can be revoked alone.
* Pair by scanning a QR code shown on the relay computer. The code works once and expires after two minutes.
* Same JPEG limits as `/share`, at most 15 requests a second, and a lease as above.
* Off unless the relay is started with an explicit option.

## 3. From JPEG to video

### Why

`senders/tools/bench_codecs.py`: synthetic code-editor text, 1080p, 15 fps, 8 seconds, software encoders. Each codec was set to match or beat the measured quality (luma SSIM) of the JPEG the sender uses now.

| Scene | JPEG | H.264 | AV1 |
| --- | --- | --- | --- |
| Still page | 3.0 Mbit/s | 0.07 | 0.04 |
| Typing | 11.7 | 0.07 | 0.05 |
| Scrolling | 23.8 | 0.25 | 0.15 |
| New page three times a second | 4.9 | 1.35 | 1.38 |

Read these as a direction, not a forecast. The pages are clean and scroll by whole lines, which suits video codecs. Luma SSIM ignores the colour blur of 4:2:0 video on small coloured text. JPEG and still-page figures are what the sender uploads; relay 0.5 already avoids re-sending still pages to viewers. H.265 was also run, but only on x265's fastest preset, where it did worse than H.264 on new pages, so it says little about hardware H.265.

### What

1. **Keep JPEG** as the fallback and for the simulator.
2. **H.264 over WebRTC first.** It has the widest encoder and decoder support, and WebRTC brings encryption, bitrate control and loss recovery.
3. **H.265 and AV1 later,** only where both ends report a hardware codec.

| Part | Suggestion |
| --- | --- |
| Capture on Windows | GStreamer [`d3d11screencapturesrc`](https://gstreamer.freedesktop.org/documentation/d3d11/d3d11screencapturesrc.html), which offers DXGI duplication and Windows Graphics Capture |
| Encoding | NVENC, Quick Sync or AMF. `python -m splicesend encoders` shows which work on a given PC |
| Sending | GStreamer [`webrtcsink`](https://gstreamer.freedesktop.org/documentation/rswebrtc), or [libdatachannel](https://github.com/paullouisageneau/libdatachannel) for a smaller build. Check licences before bundling |
| Signalling | New `/rtc/N` offer and answer on the gateway, with the existing Access and viewer key checks |
| Viewer | `MediaCodec` through a maintained WebRTC library, chosen by Codex |

### Open problems

* **Connectivity.** The Cloudflare Tunnel route carries HTTPS, not WebRTC media. Direct connections will fail on some networks, so a TURN relay is needed to keep the promise of no router setup. This has a running cost, and the project owner has to choose it.
* **Five decoders at once.** Before designing around five 1080p streams, log `CodecCapabilities.getMaxSupportedInstances()` and `VideoCapabilities.getSupportedPerformancePoints()` on the Galaxy XR and the Aura.
* **Readability.** Compare small coloured text in 4:2:0 against today's JPEG on a real headset. Sending the focused screen at its full resolution probably matters more than 60 fps.

### Sharing the bandwidth

Use the existing priority hint. A starting point to test: focused screen at full resolution and up to 60 fps, others at 1280 pixels and 5 fps, still screens at 1 fps or less. When bandwidth drops, lower the background screens first, then the focused frame rate, and its resolution last.

## 4. Keyboard and mouse control

Real screens stay view only until this section is agreed and reviewed. `/priority` must never decide where input goes.

* **Off by default,** and turned on per computer, at that computer, for one session.
* **A separate program** from the capture sender, so that view-only users never install input code.
* **Pairing:** a one-time code shown on the controlled computer creates a key for that viewer device. The viewer key alone never allows input.
* **Focus token:** selecting a screen gives a fresh token for that slot. Choosing another screen, losing the network or 5 seconds without a heartbeat cancels it. Every held key and button is then released.
* **Every event** carries the slot, token, a rising sequence number and coordinates from 0 to 1. The computer rejects anything old, repeated or meant for another slot. It maps coordinates using the monitor id, and refuses if that monitor is missing.
* **Visible and stoppable:** an on-screen notice while control is active, and a local key combination that ends it at once. Using the local mouse or keyboard pauses remote input.
* **Blocked:** UAC prompts, the lock screen and key combinations reserved by the system. No typed text in logs.

## Questions for Codex

1. Are 5-second leases and "holder wins" acceptable?
2. Is a separate phone key practical with your Access setup?
3. Which WebRTC library would you use on Android XR? That decides which H.264 profile the sender should produce.
4. Can the diagnostics you are adding log the decoder limits named above?
