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
3. `start-phone.bat`. Answer `share` (view only), `control` (mouse and app switching) or `always` (control, and remember all answers). With control, the PC then asks about the clipboard and its sound. Both stay off unless you name them.
4. Open the printed `https://...ts.net/` address in Safari.

Restart by running it again: it replaces the running copy. While it runs, it restarts itself when its own `.py` files change and still parse. This is off when run as administrator, since anything able to write to the folder would gain those rights.

## Screen streams

Below the phone room, switch each monitor, Linux, iPhone or the optional Discord feed on or off. Disabled screens are hidden and this viewer stops fetching their frames. The camera, other viewers and PC capture remain independent. Linux and iPhone are simulated here. Switching off the selected panel moves selection to another enabled panel. You can disable every panel. Opening a shortcut explicitly re-enables its destination. The browser remembers these preferences on this device when local storage is available.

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

## Eye highlight experiment on the phone

This optional outline is independent of **By looking**, which still follows the centre of the view and can change selection. Use **By tapping** if you want selection to stay fixed while you move. The amber outline never chooses a typing target or steers the mouse. Pinch on a screen to act on it. A pinch in empty space has no gaze target.

1. From senders run `python get_hands.py --face` using the sender environment. The usual starter downloads only the hand assets. The extra model is checked against its SHA-256 before installation. Restart the sender and reload the phone page.
2. Turn the phone sideways, fit all screens and start the front camera. Camera passthrough can stay hidden. Choose **Eye highlight · experiment**. The model loads locally from the sender only after opt-in. Hide everything cancels eye tracking. After showing screens again, opt in and recalibrate.
3. Keep the phone still. Look at each of nine dots, then four check dots. The result reports the worst horizontal and vertical misses in screen pixels. A sideways miss of half the estimated column spacing or more turns the experiment off. If only vertical separation fails, ambiguous stacked targets stay unmarked.
4. Hold your gaze for about 300 ms. A blink, lost face or uncertain target clears the outline. Locking, opening a screen, switching away from the front camera or opening Apps pauses detection. Turning the phone clears calibration. Toggle off and back on to recalibrate if it drifts.

The local fit uses head direction, position and eye blendshapes. It stays in memory. Face samples, gaze coordinates, calibration and the outline are absent from the mirror payload and logs. Face inference targets 10 Hz between hand frames. With hands running the first two seconds establish a baseline. The experiment stops on a subsequent two-second window more than 20% slower. This conservative check can also trip under unrelated device load.

**Simulation and browser checks.** From senders run `python tools/check_eyes.py` with Playwright Chromium. It exercises synthetic calibration and rejection, pause states, a lost face, dwell, an empty pinch, a simulated hand slowdown, missing model and disabled downloads. With the optional model installed it loads both real MediaPipe tasks. This test measures no human gaze accuracy.

**Real-device checks remaining.** Try iPhone Safari with 1h and 2h. Check the reported errors, the lock, face loss, quick pinches and camera rotation. Check drift over several minutes and whether hands remain responsive. If columns cannot be separated on this phone, leave the experiment off and retain the independent pointer change. Native Galaxy XR work is deferred.

## Switch Windows apps without the taskbar

Start the Windows phone sender with **control**. This permission (including remembered **always**) lets your signed-in phone see app titles and covered windows on the shared monitors. Use **share** for view only. The local friends viewer has no access to the picker, although it will see the resulting desktop when you switch.

Tap the bottom-centre chevron in the room or on a full PC monitor. The floating shortcuts list keeps the desktop live and requests no app previews. Tap the chevron again, tap outside or press Escape to close it. Ordinary taps in an unlocked desktop still toggle controls. Mouse lock still lets taps work the PC.

Expand **Windows PC** to see the icon grid for all three monitors. The **Linux** and **iPhone** groups open those simulated screens locally. They have no remote launcher. The PC group shows the monitor number for an open window, **Restore** for a minimized one and **Open** for a closed preset. Tap an icon once. Splice checks for a matching window for up to 30 seconds and follows it to its monitor. If an app opens slowly, check All windows before retrying.

| Preset | When closed |
| --- | --- |
| YouTube | Opens youtube.com in the default browser. An inactive tab may result in a second tab. |
| Discord | Uses the standard per-user Discord updater or installed Discord URI handler. |
| Ableton | Starts the most recently modified Live executable in a standard Ableton installation under ProgramData or Program Files. |
| Stremio | Starts the installed Stremio (version 5 or 4) from the user's own Programs folder. |
| Browser | Opens google.com with the Windows default browser. |
| File Explorer | Opens the Windows user's home folder. |

Use **All windows** for other programs or multiple windows. A star pins an existing window and prioritizes its visible desktop. Custom stars last while the window remains available in this session. Only the six named presets can start closed apps.

**All installed apps.** The grid button in the shortcuts lists what is pinned to the PC's taskbar, then what is in its Start menu, except uninstallers, help files and web links. Tap an app to open it. Taskbar apps are in the shortcuts by themselves, apart from browsers and others that already have one; the star adds or removes any app on this phone. A program in neither place, such as a portable one, is not listed. With **control** this lets the phone open any of those apps, including a command prompt. The PC sends names and short codes (POST /installed), never paths, and opens only a code from its own list. The list stays in memory.

POST /launch requires the same owner, origin and control token as /mouse, plus the PC device ID and a preset ID or a code from /installed. No remote paths, commands, arguments or URLs are accepted. The sender suppresses duplicate starts for eight seconds. Use a non-administrator sender for launching. Elevated senders still support switching to existing windows. Windows may refuse focus or open a window on an unshared monitor.

A pin follows its window in two independent views. In full desktop view the visible area is the selected monitor after zoom, pan and rotation. In the spatial phone room the window's projected area must intersect the room viewport, even when another monitor has focus. Either case requests up to 36 polls/s for the containing desktop with a 30 fps capture target, without starting another app stream. The sender temporarily lifts its background and idle capture limits for that monitor. This hint never changes input focus.

The phone samples visibility every 100 ms and refreshes window positions roughly every 1.5 seconds. The sender hint expires after 500 ms. The projection uses a bounding rectangle on the primary containing monitor and cannot detect another window covering the video. A minimized window loses priority. This is a best-effort target, limited by source cadence, Windows, network and decoding. The native XR test panel does not use these phone view controls.

Without a visible pin, the selected desktop targets 30 polls/s while changing and 4 when still. Input wakes it immediately. Other desktops target 5 while changing or recently selected and 1 while idle. These are polling ceilings. Actual frame rate depends on PC capture, the link and browser decoding. No extra frames queue up behind a slow response.

**Checks.** From senders run `python tools/check_apps.py` with Playwright Chromium. On Windows and iPhone, verify real window recognition, switching across monitors, minimizing and restoring, and locked mouse taps after a switch.

**Older preview-grid clients only**

Windows can refuse foreground changes, particularly across privilege levels. Minimized windows have a restore card. Small, protected or GPU-rendered windows may return no preview or black pixels. Background processes, hidden desktops and tool windows are excluded. Verify on Windows with two windows from the same app, a minimized window, and windows on different displays. Close a window during preview and verify its card disappears.

## Fit to my hand

Settings, Hands, "Fit to my hand". Hold one hand open and still, then pinch five times. It changes the pinch limits in `HAND` (`close`, `open`, `clear`, `still`) and the calmness in `STEADY` (`rest`, `behind`) only as far as that hand needs, so the standard values stay for most hands. Shake is measured as it would be on a full screen. While it runs no hand can press anything, and what was held is let go first. Stop, a lost hand, the lock or 25 seconds without success change nothing. The numbers are kept on the phone as `splice-hand-fit`, and "Use standard" removes them.

**Simulation only.** From senders run `python tools/check_fit.py` with Playwright Chromium. Simulated shaking at 6 px: about 40% less pointer movement at rest, and no measurable delay on large moves. Not yet tried on a real hand or iPhone.

## Reconnecting

When the page is hidden, the phone goes offline or the PC stops answering, everything held is let go, queued clicks are dropped and "Reconnecting" shows. After a lost mouse message nothing is sent for 2.5 s, longer than the PC holds on by itself. Then `/check` is asked until it answers. If the PC refuses instead, the reason shows, with the reload arrow when only a reload helps. A camera that stands still for 2 to 4 s is started again.

## Hand tracking at rest

A hand that is still for 0.6 s, or no hand, is looked at less often. Any pinch, drag, tab slide, open wrist card, dark-room light or Fit to my hand keeps full speed. In simulation: 38% fewer looks with a still hand, 47% with none, and at most 50 ms more before the first movement is seen.

## Recording hands

Open the page with `#hand-replay` at the end of the address to record up to 600 pictures' worth of hand points, never camera pictures. The file stays on the phone until you export it. From senders, `python tools/check_replay.py hands.json --click 900 --drag 1800 2600` plays it back and counts missed clicks, accidental clicks and dropped drags.

## Pointer tuning and verification

Each hand has its own time-based filter, described under Steadier hands below. In an open PC screen a pinch takes its target from the previous 400 ms of open-hand aiming, with recent samples weighted more heavily. Only samples within 14 px of where the hand ended up count, so a pinch straight after a sweep is not pulled back along the way. Moving during the first 250 ms still clicks once on release. After that, moving beyond 60 px in 1h or 22 px in 2h starts dragging. Holding still for 750 ms right-clicks. The visible ring follows the fingertip midpoint and fills briefly when a click fires.

**Steadier hands.** Shaking goes back and forth, so within a quarter of a second it gets nowhere, while a real movement does. The pointer and, when moving the phone turns the view, the view follow real movement quickly and shaking only slowly. 1h is calmer than 2h, because there the hand with the phone shakes too. Nothing is ignored, so a small slow movement still arrives. All the values are in `STEADY` in `senders/room/index.html`, with what each does: lower `rest` for a calmer pointer, raise `behind` if small movements feel slow. From `senders`, `tools/check_steady.py` compares shake and delay with the earlier filters on simulated tremor. The values still need a real hand on a real phone.

**Simulation.** Run `node tools/check_pointer.cjs` from senders. With alternating 46/54 ms frames and 3 px sinusoidal noise, mean absolute still error fell from 0.79 to 0.24 px. At 500 px/s the moving error fell from 20.47 to 11.42 px, roughly 41 to 23 ms of equivalent lag. This measures filter response only. The test also checks the three gestures in each mode.

**Physical checks remaining.** On iPhone, verify hand identity after occlusion, fingertip alignment, drag thresholds, small targets and actual end-to-end latency. Try two-hand zoom, Alt+Tab, a disconnect mid-drag, the lock and the app grid.

## App windows

Tap a shortcut, or any window under **All**, to give that program a screen of its own next to the PC monitor it is on: to the right if there is room, then left, above or below. A closed preset is started first. Up to five can be out at once, as well as Discord. Tap the shortcut again to open that screen. You can also drag a shortcut out of the row, by finger or with a held pinch, and let go where the screen should be. While you carry it, a live picture of the window shows the exact place and size it will have. To put a window back, tap the ✕ next to it under **All**, use **Send back** on the opened window, or carry it by hand onto a PC monitor. The window itself is not moved or resized on the PC, and clicking it brings it to the front there. Monitors the PC does not have are left out of the room.

- `popout.py` captures only the chosen window (`POST /popout`, `/popin`, `/popouts`, pictures on `/frame/6` to `/frame/10`). The routes have the same checks as `/mouse`, and exist only when control was chosen on the PC. Friends watching the live view see these windows too.
- The shortcuts use the programs' own icons, read from the PC by `icons.py` (`POST /icon`). The phone gets a short code for each program, never its path. YouTube is a web page, so it keeps a drawn icon.
- A window is captured only while it is on a shared monitor and a page has asked for it in the last 5 seconds. A minimized window keeps its place without a picture.
- The page remembers where each window was last put, by its short name, on that phone only.

The shortcuts are one row that slides sideways. With hand control on, pinch a shortcut to use it, hold a pinch and move to slide the row, and pinch outside to close it. The typing bar appears only after tapping **Type**, on the simulated screens.

The row can be rearranged. Hold anything in it still, about half a second with a finger or a little longer with a pinch, until it is lifted and lit, then slide it along and let go. Nothing opens when you drop it. The order is kept on this phone, and **Put screens back** resets it. Until you move something, the **All windows** button stands in the middle. Pulling a held program clearly out of the row still gives it a screen, as a quick pull upward does. Pinned windows can be moved too, but their places last only until the page is closed.

**Checked:** unit tests, a simulated run in Chrome with simulated hands, and choosing and clicking a covered window under Wine. **Not checked:** window pictures from real programs, and any of this on an iPhone.

## Screen sizes

Drag any corner of a screen in the room to make it bigger or smaller, from 0.4 to 3 times its usual size. It works with a finger or a pinch, and the opposite corner stays where it is. The corner a pinch would take lights up. Places and sizes are remembered on that phone, and **Put screens back** resets them. This changes only the view in the room, never the window or the resolution on the PC. Checked in Chrome with simulated touches and hands, not on an iPhone.

## Hidden thumb

When the hand turns so that the index finger hides the thumb, the tracker tends to put the two fingertips together, which used to click. A pinch is now ignored if the hand turned a lot in the last 0.45 s, or turned a little in the last 1.5 s while the index finger stayed straight, until the fingers open again. With a simple simulated hand whose hidden thumb snaps to the finger, false clicks fell from 100% of twists to 10% or less, and all simulated real pinches still clicked. It has not been measured with a real hand.

## Closing screens

Bring a hand near the top right corner of a screen in the room, or touch there, and a small ✕ appears. Hold a finger or a pinch on it for one second to close the screen. A shorter press does nothing, and moving off it cancels. An app window goes back to the PC's desktop, and any other screen is switched off on that phone. A closed monitor, Linux or iPhone screen waits, dimmed, in the shortcuts row. Tap it there to bring it back. The coloured outline shows briefly when a screen is chosen and while it is being resized.

## Vertical

With the phone upright, the screens can stand in one column that fills the phone. In 1h this comes by itself, because one hand holds the phone. The button above 1h switches it on or off, and the page remembers that choice. Each layout keeps its own places and sizes. With the page sideways the usual layout is used.

An opened screen then follows how you hold the phone: upright while you hold it upright, on its side once you turn the phone, even when the iPhone's rotation is locked. This uses the movement sensor, so it needs 1h or **Move my phone**. Lying flat or in between changes nothing, and nothing turns while you pinch. The rotate button overrules it until you close that screen.

Checked in Chrome with simulated hands and movement, not on an iPhone.

## Controls

The controls over the room are small round icons in clear glass, 34 points across with a larger touch area. Each has a spoken name for VoiceOver. A filled white one is on. In the shortcuts row a dot under an icon means the program is open, and a short bar means it has its own screen.

## Smooth video

Before December 28, 2026 the page asked for one picture, waited for it, and asked again, so the network's delay set the pace. With a 60 ms round trip over Tailscale that gave about 11 pictures a second. Now:

- An open screen has two to six requests on their way at once, depending on the measured delay. The PC hands out each picture once and holds a request for up to 350 ms until there is a new one. Late pictures are dropped, never shown out of order.
- While a picture keeps moving it is sent as a lighter JPEG, less than half the size. 0.25 seconds after it stops, it is sent again sharp. Typing does not count as moving.
- Taking a picture and encoding it run side by side on the PC, and its timer no longer rounds short pauses up to 16 ms.
- If a picture takes longer than about 55 ms to arrive, the page asks for smaller ones (960 pixels) until the link is faster.
- Screens that are visible but not selected update up to 10 times a second.

Measured in Chrome with a simulated 30 fps window and network:

| Round trip | Link | Before | Now |
| --- | --- | --- | --- |
| 20 ms | 100 Mbit/s | 23/s | 30/s |
| 60 ms | 40 Mbit/s | 11/s | 29/s |
| 60 ms | 15 Mbit/s | 10/s | 29/s |
| 200 ms | 30 Mbit/s | not measured | 24/s |

These are simulated, not measured on the real iPhone. While somebody watches, the PC writes its real speeds to `senders/speed-log.txt`: numbers only, no names or pictures.

## Layouts, hiding everything and the speed readout

All three are in the shortcuts row.

**Layouts.** A layout holds which screens are on, where they stand, how big they are and which apps are out. Until you save your own, the five names do this:

| Name | What you get |
| --- | --- |
| Productivity | All PC monitors and Discord in their usual places. Apps that are out stay out |
| Music | Ableton large, PC 1 beside it |
| Entertainment | YouTube large, Discord beside it |
| Travel | PC 1 only, with smaller pictures for a weak connection |
| Focus | Only the screen you had selected |

To keep your own arrangement, tap **Save**, then a name. The ✕ beside a saved name brings the standard one back. A layout never starts a program: it says which ones are not open. Apps that are not part of it go back to the PC's desktop. Layouts are stored on the phone only.

**Workspace spheres.** A sphere holds the same things as a layout, but no place in the room. Tap **Save**, then **New sphere**, to keep the screens that are out, their sizes and how they stand around each other. Then, in Layouts:

- Drag a sphere into the room. Outlines show where each screen will land. Let go and they open around that spot, with the same angles between them.
- Tap it to open it in the middle of the view. Tap again to put its screens away.
- To change one, arrange the screens and choose it under **Save**. All screens that are on are saved. The ✎ there renames it and the ✕ deletes it.

Screens outside the sphere stay out. Near an edge the whole group moves over. Windows that are closed on the PC are named, not started. Spheres are stored on the phone only, under `splice-spheres`: per screen `y` and `p` in degrees from the group's middle, `k` for size, and its `w` and `h`. `node tools/check_spheres.cjs` checks the geometry.

**Agent screen.** `python agents.py` in `senders` serves a page on this PC, http://127.0.0.1:8769/, listing your Claude Code sessions: working, needs you, or finished. Open it in its own browser window, pull that window out in Splice XR, and it can be saved in a sphere like any other. `python agents.py setup` prints the hooks to add to Claude Code's settings. This screen only watches. It cannot start, answer or stop an agent. It shows folder names, tool names and file names, never prompts, commands or file contents, and keeps them in memory only. Anyone you share that screen with can see them.

**Start agents.** Off until you allow a folder on the PC. In `senders`: `python -m pip install -r requirements-agents.txt`, then `python agents.py allow FOLDER`, then start sharing again with **control**. Claude Code must already be signed in on that PC. The arrow menu then has **Agents**: pick a folder, say what to do, and answer its questions. An **An agent needs you** button appears over the room when one is waiting. If it makes a web page, **Open on the PC** opens it in the PC's browser, where you can pull it out and save it in a sphere.

**Point and speak.** Tap **Point at a screen** when starting an agent or replying to one, pick a screen, then tap a spot or draw across something larger. Say what should change with the microphone on your keyboard. The screen is frozen while you point, and the small picture shown beside your message is exactly what is sent: the part around the ring, to Claude through Claude Code. Nothing else on your screens is sent, and Splice does not write the picture to disk, though Claude Code's own session history may keep it.

**PS5 controller.** Pair it with the phone: hold Create and PS until the light flashes, then pick it in the phone's Bluetooth settings. Open the page and press a button. Other controllers with the standard layout should work too.

| Control | In the room | On an opened PC screen, with **control** | In a menu |
| --- | --- | --- | --- |
| Left stick | Look around | Move the pointer | Choose |
| Right stick | | Scroll | Scroll |
| Cross | Open the screen you look at | Click, or hold and move to drag | Select |
| Square | | Right click | |
| Circle | Show all screens | Back to the room | Close |
| Triangle | Shortcuts | Shortcuts | Close the shortcuts |
| L1, R1 | Previous, next screen | Previous, next screen | |
| L2, R2 | Zoom | Zoom | |
| D-pad | | | Choose |
| Options | Hide or show everything | Hide or show everything | Hide or show everything |

It works this page and the PC's pointer. It is not passed on to games on the PC. A controller paired with the PC itself works in its games without Splice.

**Reference board.** **Board**, at the top of **Agents**, collects up to 24 pictures from your phone or from a screen, each with a note. Tick up to six, say what to build, and choose one to three directions: each direction is its own agent and its own new `component-….html` in the folder. The main colours of the ticked pictures are shown with their contrast against black or white text and sent along. Agents are asked to add an Adjust panel with sliders to the component. The board is kept in this phone's browser; only ticked pictures and their notes are sent, when you tap **Build it**. Several directions use more of your Claude allowance.

**Undo.** **Undo last change** puts back the files an agent changed for its latest message, and again for the one before. Nothing is undone if one of those files was changed since. What commands did cannot be undone, and the steps are forgotten when the agent is closed or sharing stops.

- **Folders.** Only the PC can add one. `python agents.py folders` lists them and `python agents.py remove FOLDER` takes one away, at once. Your home folder and the running copy of Splice XR are refused.
- **Approval.** The first time a kind of action comes up in a folder you are asked; after that it runs without asking there, also for later agents. Reading files is one kind and changing files another. For commands it is the same command again, or the same `git`, `npm`, `pnpm`, `yarn`, `cargo`, `go`, `dotnet` or `pip` subcommand, so allowing `npm test` also allows `npm test -v`. Commands with pipes, quotes, `;`, absolute paths or `..`, and changes to `.git`, `.github`, `.vscode`, `.claude` or `.mcp.json`, are asked about every time. **Ask about everything again** clears a folder's approvals.
- **What this does not do.** File tools cannot leave the folder, but a command you allow is an ordinary program with your account's rights: it can reach other files and the internet. An allowed `npm test` also runs whatever code the agent has since written. Allow only what you would run yourself.
- Agents do not use the project's or your own Claude Code settings, hooks or MCP servers. Three can work at once. They stop when sharing stops, and they are off when Splice runs as administrator. Folders and approvals are kept in `.splice/agents.json` in your home folder.

**Hide everything** (the crossed-out eye) covers all screens, stops loading them, lets go of the mouse and ignores your hands. The live view for friends goes dark too. It stays on after a reload, until you tap **Show my screens**. The PC keeps capturing its own monitors in its memory, but nothing is sent to the phone or the live view.

**Speed** shows, for the selected screen, how many new pictures arrive each second, how much data that is, how long the PC's first answer takes without its waiting time (reply) and how long the picture then takes to download and unpack (load), then how fast the PC takes and packs them. A still screen correctly shows 0 pictures a second.

## Clipboard and sound are separate permissions

`always` saved by an older version says only `control`, so it gives the mouse and nothing more. The same holds when Splice XR updates itself while running: clipboard, sound, volumes and the wrist player go off until you allow them. Run `start-phone.bat --ask` to answer again. A new answer replaces the remembered one, so that is also how to take a permission back. Reload the phone page afterwards.

## Clipboard

The clipboard button in the shortcuts row moves text between the PC and the phone. It needs `control` on the PC, and `clipboard` at the question after it.

- **Copy from PC** puts the PC's text on the phone's clipboard. **Send to PC** does the opposite; the phone may ask you to tap Paste. Then press Ctrl+V on the PC.
- Nothing is sent by itself. Each tap moves the text once, and the PC keeps no copy and never logs it.
- Text only, up to 100,000 characters.
- What a password manager marks as private stays on the PC. Not every program marks its passwords, so look at what you copied last before you tap.
- It needs a finger. Phones do not let a page use the clipboard for a tracked hand.

## What the first real measurements showed

On December 28, 2026 the owner's PC logged its first real viewing. Taking a picture of a window or monitor took about 30 ms, whatever its size, and the selected window reached at most 17 pictures a second. Meanwhile the PC went on taking about 10 pictures a second of every other shared screen, watched or not.

Since then the PC takes pictures of a screen only as often as somebody asks for it. A screen nobody sees gets about two a second, just enough to keep it alive. The selected one may use the time this frees, up to 45 a second. How much that helps on the real PC is not measured yet. The log now also has a line from the phone: pictures drawn, and the reply and load times it measured itself.

## PC sound and volumes

The speaker button in the shortcuts row, or **Play PC sound here** in the settings, plays on the phone what the PC plays: the browser, Stremio and everything else. It needs `control` on the PC, and `sound` at the question after it. The same answer allows the volumes and the wrist player, which shows the title of what is playing.

- It is on by default. Phones allow sound only from a real tap, so it starts at your first tap anywhere on the page, and the button looks off until then. Turn it off with either sound button and it stays off, also after a reload, until you turn it on again. Hide everything stops it, and the tap that shows your screens starts it again. A tracked hand can switch it after the first tap with a finger.
- While it plays, iPhone can pause music from other apps on the phone.
- It is everything the PC plays, a Discord call included. It never uses a microphone. Nothing is recorded to a file.
- The PC reads its sound only while a page listens. Hide everything, closing the page or the button stops it. The live view for friends has no sound.
- It is uncompressed, about 1.5 Mbit/s, with a buffer of 100 ms that grows up to 450 ms on a rough connection.
- Protected or exclusive-mode sound may be silent.

**Volumes** are in the settings. *This phone* changes only the phone. The others are the PC's own mixer: the whole PC and each program that has sound. Muting *Whole PC* usually silences only the PC's speakers while the phone goes on playing. That was so on a test Windows with a virtual sound card, and depends on the sound card. The wrist player below shows the same volumes, sorted by the windows that are open.

Checks: `tests/check_sound.py` on a real Windows, and `senders/tools/check_sound.py` for the page.

## Showing friends in Discord

**Show friends**, under Layouts in the shortcuts row, or `show-friends.bat` on the PC, opens the live view on the PC in a window of its own. In Discord, choose **Share your screen**, then the window **Splice XR live view**. It mirrors what the phone shows: the room, the opened screen and your hands. The camera picture is never part of it.

The window uses a browser that is already installed, with a profile of its own, and goes on drawing while other windows cover it. Do not minimize it, because Windows then stops its picture. It has no sound. Hide everything makes it go dark.

## Wrist player (phone experiment)

On Windows, use the sender virtual environment and install the optional media bindings.

    python -m pip install winrt-Windows.Media.Control winrt-Windows.Media winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Storage.Streams

Start Splice in control mode. Start playback in a Windows app or browser tab that registers with Windows media controls. Try Spotify, Apple Music or SoundCloud in a browser. Windows chooses the current session. Titles, artwork, seek and transport support vary by player. This cannot control other apps on iOS.

In the phone settings enable **Wrist player** under Hands, then use 1h or 2h with hand control active. Hold either fist sideways with your wrist near the center of the camera for 420 ms. Centering approximates looking at a watch. There is no eye measurement. Keep the fist raised. For audio on the phone, enable **Play PC sound here** separately. **Phone volume** adjusts that stream. Lower the wrist to dismiss. The switch resets on reload.

**The other hand.** Bring it into view next to the fist, in 1h or 2h. A ring follows its movement like a trackpad and never leaves the card, so the hand can stay beside the wrist where the camera still sees it. A hand that comes in over the card starts under its fingers, any other in the middle. If the wrist covers it for a moment, the ring waits where it was. The control under the ring gets an orange outline. While the card is open, every pinch of that hand works on the card. The ring is open while the fingers are open and filled while they are pinched. In 1h a hand at the very edge of the picture does not count, because it may be the one that holds the phone.

- *Press a button:* pinch on it and let go without moving. It acts when you let go.
- *Change a slider:* pinch on it and move sideways. The value moves as far as your fingers do, from where it was. It never jumps to where you pinched, so a pinch or tap by itself changes nothing. Seek moves the song when you let go.
- *Scroll:* pinch anywhere on the card and move up or down.

A finger does the same: tap, slide sideways on a slider, swipe up or down. While you hold something, the card stays still. If the hand is lost for more than a quarter of a second, or the card closes, the pinch is cancelled: a button is not pressed, the song does not move, and a volume stays at the last value you saw. That pinch then does nothing on the PC until the hand has opened.

**PC volume.** Scroll down in the card for the PC's own mixer: *Whole PC*, then one row for each program that has both an open window and sound, with a slider and a mute button. Minimized windows count, and so do windows on screens that are not shared. Windows keeps one volume per program, not per window, so two windows of one program share a row, for example *Chrome · 2 windows*. Programs that have sound but no open window, such as one that only sits in the tray, are under *Other sound*. A minimized Store app can end up there too, because Windows then hides which app its window belongs to. The page gets a program's name, never its path. The list refreshes only while the card is open and nothing is held. Without a mixer on the PC the card works without this part.

Checks with simulated hands only: `tests/wrist.cjs` (pose, timing, hand order and reset), `tests/check_wrist_player.py`, and `senders/tools/check_wrist_mixer.py` (ring, slider, scroll, mixer, lost hands and closing in the middle of a pinch). The rows for open windows are not yet checked on a real Windows, nor VoiceOver on a real iPhone. On Windows and iPhone separately verify both wrists, dismissal, lock, no desktop clicks during playback control, artwork, each app's controls and missing dependencies. No native headset support in this experiment.

## New gestures

Each newer hand gesture has a switch under **New gestures** in the settings. The choice is saved on the phone. The older gestures (pinch, drag, hold, thumb to pinky, two-hand pinch, clap, middle finger) have no switch and win when two would conflict. Everything a gesture does also works by touch.

**Steady double-click.** On an opened PC screen, pinch twice quickly with the same hand, in 1h or 2h. Pinching moves the hand, so the second click is sent to exactly the spot of the first. That happens when it comes within 500 ms of the first, let go to let go, and was aimed within 22 pixels of it on the phone's glass. Those 22 pixels cover less of the PC's screen the more you zoom in. Further away or later, it lands where you aim. A drag or a held right click after a click starts where the hand is. The pointer also waits at the first spot meanwhile, because some programs forget the first click when it moves. By touch: lock the view and double-tap, which already did this. The 500 ms are the Windows default. If yours is set shorter, pinch faster. Checked with simulated hands only: `senders/tools/check_double.py`.

**Instant right click.** In 2h, on an opened PC screen, pinch with the left hand on the target and hold it still for a quarter of a second, then tap with a right pinch (closed for no more than a quarter of a second). The right click goes to the spot the left pinch chose when it closed, the same spot its own click or one-second right click would use. The right hand only says when, so it can be anywhere except on one of the page's buttons. The amber ring shows a quarter when the left hand is ready and three quarters while the right pinch is closed. Moving either hand, holding the right pinch longer or letting go of the left one first cancels it, and neither hand clicks. Two-hand zoom, two-hand scroll and two quick overlapping clicks come first. If the tracker is not sure which hand is which, nothing happens. By touch: lock the view and hold a finger still for about half a second. Checked with simulated hands only: `senders/tools/check_right.py`.

**Thumb to pinky, phone upright.** Not new, but easier: touch your thumb to your pinky with the index and middle fingers up. A short touch is enough, the ring finger may bend along, and the tips no longer have to look as close as before. By touch: the button in the top right corner of an opened screen's bar, or close two fingers on it. Checked with simulated hands and points read off a screen recording (`tests/check_pinky.cjs`), not yet with a real hand.

**Pinch sounds.** A soft tick when a pinch clicks, rising ticks while the one-second hold fills its ring, a higher sound when it is full or an instant right click lands, and a falling one when a hold or a gesture is cancelled. Tap the page once with a finger first, because phones start sound only from a real tap. The sounds are made on the phone and never start the PC's sound. Without PC sound they are set to mix with other apps' music and to follow the ring switch. While PC sound plays, they are added to it. They are silent while everything is hidden and in the live view. By touch there is nothing to do: they only tell you what a pinch did. Checked with simulated hands only (`senders/tools/check_pinch_sounds.py`).

**Find the pointer** (on). Wiggle an open hand quickly, about three times back and forth in a second, and the ring of that hand grows for a second, then shrinks back. Only the drawing changes: aiming and clicks stay as they are, and a pinch makes the ring small at once. It also works while hand control is off, and friends in the live view see it too. With *Reduce motion* on, the ring is simply large for that second, without growing. Touch has no pointer to look for: your finger is where you tap. Checked with simulated hands only (`senders/tools/check_find.py`).

**Low light glow** (on). With hand control on the front camera in a dark room, white grows in from the edges of the phone's picture until the tracker sees a hand, and then sinks to the least light that still works. The middle of the picture always stays clear. It never glows in a bright room or while a hand is already seen. If nobody shows a hand for about six seconds at full strength, it sinks to a faint edge and tries again when something moves. It goes away with the back camera, the lock button, Hide everything, a hidden page or its switch, and friends do not see it. It never flashes: the strength rises by at most 20% a second and sinks by at most 15%, or fades out within a second when you switch it off. *Reduce motion* halves the first two and only fades, without growing. A web page cannot raise the phone's own brightness, so turn that up yourself for more light. A very dark room may still not be enough. Checked with a simulated camera and tracker (`senders/tools/check_light.py`), not yet on a real iPhone in the dark.

**With the wrist player on**, a closed hand held sideways belongs to the player, whatever it was doing: a drag lets go where it is, and a held pinch does nothing. A pinch that has been held for 0.4 seconds or longer goes on until the player really opens, so looking like a fist for a moment does not drop it. A pinch counts as such a hand when the other fingers are curled and the hand is tilted, so keep those fingers open. The new gestures work beside it otherwise. Checked with simulated hands only (`senders/tools/check_wrist_gestures.py`).

## Video (prototype, off by default)

The opened screen can come as H.264 over WebRTC instead of separate JPEGs. Every other screen stays JPEG, and so does the opened one until its video really plays and whenever it stops: the phone notices a stuck video within about 2 seconds, goes back to JPEG and tries again later, each time waiting longer. Without the steps below nothing changes.

**This opens a network port.** Everything else in Splice XR listens on 127.0.0.1 only. Video is UDP, which Tailscale Serve cannot carry, so while a phone plays video the PC has one more socket per viewer:

- UDP, on this PC's own Tailscale address (100.64.0.0/10, or fd7a:115c:a1e0::/48) and never on 0.0.0.0, the local network or a public address. Windows picks the port. It is closed when the screen is closed or hidden, 6 seconds after the phone falls silent, or after 8 seconds without a connection.
- Without a Tailscale address there is no video. No STUN or TURN server is used, other addresses in the phone's offer are dropped, and `rtc.py` checks the sockets that were really opened before it answers.
- Other devices that Tailscale lets reach this PC can send packets to that port. They need the one-time password of that session, which only goes to the phone over the HTTPS link, and the pictures are encrypted (DTLS-SRTP).
- `POST /video` has the checks `/mouse` has: the owner's Tailscale account, origin and token. So it needs **control**. At most two viewers at once.

To try it, on the PC in `senders`:

1. `.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-video.txt` (about 35 MB; Python 3.13, 64-bit).
2. `start-phone.bat --video`, then choose **control**. The window says whether video is on, on which address, and which encoder each video uses.

| File | Purpose |
| --- | --- |
| `splicesend/video.py` | H.264 encoder: NVIDIA, AMD, Intel, another through Windows, or the processor. Each is tried with real pictures first |
| `splicesend/rtc.py` | Sessions, the socket, what is accepted from the phone |
| `room/index.html` | One marked block, "Video" |
| `tools/check_video.py`, `tools/check_encoders.py` | End to end in Chrome, `--bench` compares with JPEG; which encoders work on a PC |

Pictures are dropped before encoding and never after, since each H.264 picture builds on the last one. There are no B-frames, the encoder's buffer holds one picture, and key pictures are made at the start and when the phone lost something. These methods come from [Vibepollo](https://github.com/Nonary/Vibepollo) (GPLv3).

**Delay and adapting:** the `streams` and `health` topics say for a screen that plays as video how old its pictures are when they are encoded, how long encoding and waiting to be sent take, the round trip, jitter and loss (RTCP), and which encoder is used (`splicesend/latency.py`). The viewer adds its jitter buffer, decoding, dropped pictures and rate through `streams/report` (`room/rtc-stats.js`). `basis` says which numbers are measured and which are estimates: the way to the phone is half the round trip. Loss, a growing round trip or a viewer that falls behind lower the bitrate and the pictures a second at once, and they rise slowly. With two viewers, the screen that is in use gives way last. An encoder that stops working while video plays is replaced by the next one.

**Checked:** Chrome on Linux over 127.0.0.1 with the processor's encoder. **Not checked:** iPhone Safari, a real Tailscale link or Windows Firewall, any graphics card's encoder.
