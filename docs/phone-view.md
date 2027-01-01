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
3. `start-phone.bat`. Answer `share` (view only), `control` (mouse and app switching) or `always` (control, and do not ask again).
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

## Switch Windows apps without the taskbar

Start the Windows phone sender with **control**. This permission (including remembered **always**) lets your signed-in phone see app titles and covered windows on the shared monitors. Use **share** for view only. The local friends viewer has no access to the picker, although it will see the resulting desktop when you switch.

Tap the bottom-centre chevron in the room or on a full PC monitor. The floating shortcuts list keeps the desktop live and requests no app previews. Tap the chevron again, tap outside or press Escape to close it. Ordinary taps in an unlocked desktop still toggle controls. Mouse lock still lets taps work the PC.

Expand **Windows PC** to see the icon grid for all three monitors. The **Linux** and **iPhone** groups open those simulated screens locally. They have no remote launcher. The PC group shows the monitor number for an open window, **Restore** for a minimized one and **Open** for a closed preset. Tap an icon once. Splice checks for a matching window for up to 30 seconds and follows it to its monitor. If an app opens slowly, check All windows before retrying.

| Preset | When closed |
| --- | --- |
| YouTube | Opens youtube.com in the default browser. An inactive tab may result in a second tab. |
| Discord | Uses the standard per-user Discord updater or installed Discord URI handler. |
| Ableton | Starts the most recently modified Live executable in a standard Ableton installation under ProgramData or Program Files. |
| Browser | Opens google.com with the Windows default browser. |
| File Explorer | Opens the Windows user's home folder. |

Use **All windows** for other programs or multiple windows. A star pins an existing window and prioritizes its visible desktop. Custom stars last while the window remains available in this session. Only the five named presets can start closed apps.

**All installed apps.** The grid button in the shortcuts lists what is pinned to the PC's taskbar, then what is in its Start menu, except uninstallers, help files and web links. Tap an app to open it. Taskbar apps are in the shortcuts by themselves, apart from browsers and others that already have one; the star adds or removes any app on this phone. A program in neither place, such as a portable one, is not listed. With **control** this lets the phone open any of those apps, including a command prompt. The PC sends names and short codes (POST /installed), never paths, and opens only a code from its own list. The list stays in memory.

POST /launch requires the same owner, origin and control token as /mouse, plus the PC device ID and a preset ID or a code from /installed. No remote paths, commands, arguments or URLs are accepted. The sender suppresses duplicate starts for eight seconds. Use a non-administrator sender for launching. Elevated senders still support switching to existing windows. Windows may refuse focus or open a window on an unshared monitor.

A pin follows its window in two independent views. In full desktop view the visible area is the selected monitor after zoom, pan and rotation. In the spatial phone room the window's projected area must intersect the room viewport, even when another monitor has focus. Either case requests up to 36 polls/s for the containing desktop with a 30 fps capture target, without starting another app stream. The sender temporarily lifts its background and idle capture limits for that monitor. This hint never changes input focus.

The phone samples visibility every 100 ms and refreshes window positions roughly every 1.5 seconds. The sender hint expires after 500 ms. The projection uses a bounding rectangle on the primary containing monitor and cannot detect another window covering the video. A minimized window loses priority. This is a best-effort target, limited by source cadence, Windows, network and decoding. The native XR test panel does not use these phone view controls.

Without a visible pin, the selected desktop targets 30 polls/s while changing and 4 when still. Input wakes it immediately. Other desktops target 5 while changing or recently selected and 1 while idle. These are polling ceilings. Actual frame rate depends on PC capture, the link and browser decoding. No extra frames queue up behind a slow response.

**Checks.** From senders run `python tools/check_apps.py` with Playwright Chromium. On Windows and iPhone, verify real window recognition, switching across monitors, minimizing and restoring, and locked mouse taps after a switch.

**Older preview-grid clients only**

Windows can refuse foreground changes, particularly across privilege levels. Minimized windows have a restore card. Small, protected or GPU-rendered windows may return no preview or black pixels. Background processes, hidden desktops and tool windows are excluded. Verify on Windows with two windows from the same app, a minimized window, and windows on different displays. Close a window during preview and verify its card disappears.

## Pointer tuning and verification

Each hand has its own time-based 1€ filter. In an open PC screen a pinch takes its target from the previous 400 ms of open-hand aiming, with recent samples weighted more heavily. Only samples within 14 px of where the hand ended up count, so a pinch straight after a sweep is not pulled back along the way. Moving during the first 250 ms still clicks once on release. After that, moving beyond 60 px in 1h or 22 px in 2h starts dragging. Holding still for 750 ms right-clicks. The visible ring follows the fingertip midpoint and fills briefly when a click fires.

**Simulation.** Run `node tools/check_pointer.cjs` from senders. With alternating 46/54 ms frames and 3 px sinusoidal noise, mean absolute still error fell from 0.79 to 0.42 px. At 500 px/s the moving error fell from 20.47 to 6.61 px, roughly 41 to 13 ms of equivalent lag. This measures filter response only. The test also checks the three gestures in each mode.

**Physical checks remaining.** On iPhone, verify hand identity after occlusion, fingertip alignment, drag thresholds, small targets and actual end-to-end latency. Try two-hand zoom, Alt+Tab, a disconnect mid-drag, the lock and the app grid.

## App windows

Tap a shortcut, or any window under **All**, to give that program a screen of its own next to the PC monitor it is on: to the right if there is room, then left, above or below. A closed preset is started first. Up to five can be out at once, as well as Discord. Tap the shortcut again to open that screen. You can also drag a shortcut out of the row, by finger or with a held pinch, and let go where the screen should be. While you carry it, a live picture of the window shows the exact place and size it will have. To put a window back, tap the ✕ next to it under **All**, use **Send back** on the opened window, or carry it by hand onto a PC monitor. The window itself is not moved or resized on the PC, and clicking it brings it to the front there. Monitors the PC does not have are left out of the room.

- `popout.py` captures only the chosen window (`POST /popout`, `/popin`, `/popouts`, pictures on `/frame/6` to `/frame/10`). The routes have the same checks as `/mouse`, and exist only when control was chosen on the PC. Friends watching the live view see these windows too.
- The shortcuts use the programs' own icons, read from the PC by `icons.py` (`POST /icon`). The phone gets a short code for each program, never its path. YouTube is a web page, so it keeps a drawn icon.
- A window is captured only while it is on a shared monitor and a page has asked for it in the last 5 seconds. A minimized window keeps its place without a picture.
- The page remembers where each window was last put, by its short name, on that phone only.

The shortcuts are one row that slides sideways. With hand control on, pinch a shortcut to use it, hold a pinch and move to slide the row, and pinch outside to close it. The typing bar appears only after tapping **Type**, on the simulated screens.

**Checked:** unit tests, a simulated run in Chrome with simulated hands, and choosing and clicking a covered window under Wine. **Not checked:** window pictures from real programs, and any of this on an iPhone.

## Screen sizes

Drag any corner of a screen in the room to make it bigger or smaller, from 0.4 to 3 times its usual size. It works with a finger or a pinch, and the opposite corner stays where it is. The corner a pinch would take lights up. Places and sizes are remembered on that phone, and **Put screens back** resets them. This changes only the view in the room, never the window or the resolution on the PC. Checked in Chrome with simulated touches and hands, not on an iPhone.

## Hidden thumb

When the hand turns so that the index finger hides the thumb, the tracker tends to put the two fingertips together, which used to click. A pinch is now ignored if the hand turned a lot in the last 0.45 s, or turned a little in the last 1.5 s while the index finger stayed straight, until the fingers open again. With a simple simulated hand whose hidden thumb snaps to the finger, false clicks fell from 100% of twists to 10% or less, and all simulated real pinches still clicked. It has not been measured with a real hand.

## Closing screens

Bring a hand near the top right corner of a screen in the room, or touch there, and a small ✕ appears. Hold a finger or a pinch on it for one second to close the screen. A shorter press does nothing, and moving off it cancels. An app window goes back to the PC's desktop, and any other screen is switched off on that phone. A closed monitor, Linux or iPhone screen waits, dimmed, in the shortcuts row. Tap it there to bring it back. The coloured outline shows briefly when a screen is chosen and while it is being resized.

## Vertical

With the phone upright, the button above 1h stacks the screens in one column that fills the phone, and opened screens stay upright instead of turning on their side. Tap it again to go back. The page remembers the choice, and keeps separate places and sizes for each layout. Turning the phone sideways uses the usual layout. Checked in Chrome with simulated touches and hands, not on an iPhone.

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

**Reference board.** **Board**, at the top of **Agents**, collects up to 24 pictures from your phone or from a screen, each with a note. Tick up to six, say what to build, and choose one to three directions: each direction is its own agent and its own new `component-….html` in the folder. The main colours of the ticked pictures are shown with their contrast against black or white text and sent along. Agents are asked to add an Adjust panel with sliders to the component. The board is kept in this phone's browser; only ticked pictures and their notes are sent, when you tap **Build it**. Several directions use more of your Claude allowance.

**Undo.** **Undo last change** puts back the files an agent changed for its latest message, and again for the one before. Nothing is undone if one of those files was changed since. What commands did cannot be undone, and the steps are forgotten when the agent is closed or sharing stops.

- **Folders.** Only the PC can add one. `python agents.py folders` lists them and `python agents.py remove FOLDER` takes one away, at once. Your home folder and the running copy of Splice XR are refused.
- **Approval.** The first time a kind of action comes up in a folder you are asked; after that it runs without asking there, also for later agents. Reading files is one kind and changing files another. For commands it is the same command again, or the same `git`, `npm`, `pnpm`, `yarn`, `cargo`, `go`, `dotnet` or `pip` subcommand, so allowing `npm test` also allows `npm test -v`. Commands with pipes, quotes, `;`, absolute paths or `..`, and changes to `.git`, `.github`, `.vscode`, `.claude` or `.mcp.json`, are asked about every time. **Ask about everything again** clears a folder's approvals.
- **What this does not do.** File tools cannot leave the folder, but a command you allow is an ordinary program with your account's rights: it can reach other files and the internet. An allowed `npm test` also runs whatever code the agent has since written. Allow only what you would run yourself.
- Agents do not use the project's or your own Claude Code settings, hooks or MCP servers. Three can work at once. They stop when sharing stops, and they are off when Splice runs as administrator. Folders and approvals are kept in `.splice/agents.json` in your home folder.

**Hide everything** (the crossed-out eye) covers all screens, stops loading them, lets go of the mouse and ignores your hands. The live view for friends goes dark too. It stays on after a reload, until you tap **Show my screens**. The PC keeps capturing its own monitors in its memory, but nothing is sent to the phone or the live view.

**Speed** shows, for the selected screen, how many new pictures arrive each second, how much data that is, how long the PC's first answer takes without its waiting time (reply) and how long the picture then takes to download and unpack (load), then how fast the PC takes and packs them. A still screen correctly shows 0 pictures a second.
