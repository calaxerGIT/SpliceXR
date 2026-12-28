# Phone view, hand control and the PC starter

For anyone picking this up, Codex included. It describes what is in `senders/` beyond the plain screen senders.

## What it does

`senders/start-phone.bat` (Windows) runs `phone.py`, which starts the relay, shares up to three monitors, and serves a phone page showing them as screens in space. The page is opened in Safari over Tailscale Serve. With permission given on the PC, hands or touch on the phone work the PC's mouse.

```
monitors -> splicesend -> relay (sim/server.py, 8765) -+-> phone page (phone.py, 8767) <- Tailscale Serve <- iPhone
Discord window -> windows.py -> SideFeed --------------+-> live view window (8768, this PC only)
phone hands or touch -> POST /mouse -> mouse.py -> Windows
```

| File | Purpose |
| --- | --- |
| `phone.py` | Starter, phone server, live view server, click log, self-update |
| `room/index.html` | The whole phone page: room, gestures, touch, live view |
| `get_hands.py` | Downloads the MediaPipe hand-tracking files into `room/hands` (not in Git) |
| `splicesend/mouse.py` | Mouse, and Alt+Tab, on Windows. No typing |
| `splicesend/windows.py` | One program's window as a screen, used for Discord |
| `install-windows.bat`, `show-friends.bat` | Install Python and Tailscale; open the live view |

`sim/` is unchanged. Side screen 5 is served by `phone.py`, because the relay has slots 0 to 4.

## Running it

1. `install-windows.bat`, then sign in to Tailscale on the PC and the phone with the same account.
2. `python get_hands.py` in `senders`, once.
3. `start-phone.bat`. Answer `share` (view only), `control` (also the mouse) or `always` (control, and do not ask again).
4. Open the printed `https://...ts.net/` address in Safari.

Restart by running it again: it replaces the running copy. While it runs, it restarts itself when its own `.py` files change and still parse. This is off when run as administrator, since anything able to write to the folder would gain those rights.

## Who may do what

- Every server listens on 127.0.0.1. Tailscale Serve adds HTTPS and the `Tailscale-User-Login` header, which must be the PC owner's. Funnel requests are refused.
- `POST /mouse` also needs `control` chosen on the PC, an `Origin` equal to the PC's address, and a random token from the page.
- Points are fractions of one shared screen, so nothing outside it can be reached. A held button or Alt is let go 1.5 s after the last message.
- Windows ignores input to administrator windows from a normal program. This is detected and reported to the phone.
- Clicks on the Discord screen bring it to the front first, and are dropped if anything still covers it.
- `mouse-log.txt` records the time, kind, position and result of each action.

## Gestures

Hand control starts off. A raised middle finger turns it on and off. On an opened PC screen it swaps hands and touch.

| Gesture | In the room | On an opened PC screen |
| --- | --- | --- |
| Index pinch | Open a screen | Click. Hold: right click. Move: drag |
| Right thumb to pinky | Fit all screens | 1h: back to the room. 2h: undo the zoom |
| Left thumb to pinky | Fit all screens | Alt+Tab: move sideways to choose, let go to switch |
| Both hands pinched (2h) | Zoom | Apart or together: zoom. Side by side: scroll |
| Clap (2h) | Fit all screens | Back to the room |

**1h** follows one hand only, and moving the phone turns the view. **2h** ignores the phone's movement. The lock button shuts out all hands and gives the mouse to touch: tap, hold, drag, two fingers to scroll or zoom.

## What has been checked

- **On the owner's Windows PC and iPhone:** installing, screen sharing (about 14 fps), the phone page, the camera and hand drawing, clicks, drags and scrolls accepted by Windows, and the Discord window being captured.
- **Automated tests:** `tests/test_phone.py` and `tests/test_mouse.py`.
- **Simulated hands and touches in Chrome, or Windows calls under Wine:** all gestures, the live view, self-update, Alt+Tab. Self-update and Alt+Tab have not been confirmed on the real PC.
- **Real hand model on a photo:** both hands found and labelled correctly.

## Known limits

- JPEG frames over HTTP: fine for looking, not smooth. Moonlight in a native app remains the plan for that.
- No typing and no sound.
- A quick pinch with a moving hand becomes a drag instead of a click. Seen on the real PC.
- Browsers and Discord may stop drawing when their window is fully covered.
- iPhone Safari allows one camera at a time and asks again after each reload.
