# Halo contract, version 1

What the PC sender offers a spatial page: how to call it, what it answers and what it refuses. This describes the code as it is, unless a line says *planned*.
Sources: `senders/splicesend/halo.py` (routes), `events.py`, `store.py`, `media.py`, `health.py`, `assist.py`, `catalog.py`, `consent.py`, `senders/phone.py` (access, frames, mouse) and `senders/room/tracking.js`.

The backend decides no styling, layout or animation. It never swaps a window for a picture of the desktop: a window that cannot be captured is refused or not live.

[Page rules](#1-rules-for-the-page) · [Mapping](#2-from-the-first-proposal-to-the-real-routes) · [Start](#3-start) · [Errors](#4-errors) · [Routes](#5-routes) · [Events](#6-events) · [Workspaces](#7-workspaces) · [Input](#8-input) · [Frames](#9-frames) · [Media](#10-media) · [Older endpoints](#11-older-endpoints-to-keep-using) · [Consent](#12-consent) · [AI gate](#13-ai-gate) · [Tracking](#14-tracking) · [Compatibility](#15-compatibility) · [What was tested](#16-what-was-tested) · [Known gaps](#17-known-gaps)

## 1. Rules for the page

From the frontend's own contract. They still hold; the server cannot enforce most of them.

- **Inside the existing room.** Halo stays in the phone room's standalone page and reuses its session, screen canvases, shortcut lift and plan handlers. The native Android activity draws its own feeds.
- **One gesture recogniser.** Use either the room's own or `tracking.js`, never both on the same hands. `wristPose` and `wristTarget` (`senders/room/wrist.js`) stay the wrist cue.
- **Never retry a command automatically.** After an error or a lost connection, only a new action by the owner sends it again. The `retry` flag in an error says that a later try may work, not that the page may send it by itself. Only reading (`events`, `state`, lists, frames) may be repeated.
- **On 401 or 403 disable the remote controls.** Halo never sends 401. Its code `forbidden` means no access at all. The other 403 codes (`not_approved`, `not_granted`, `level`, `ai_disabled`) concern one action, so disabling that one is enough.
- **Gaze highlights only.** It never clicks or selects. Without gaze use the centre of the room. No camera data leaves the viewer.
- **The assistant stays local until consent.** No implicit screen sharing, capture or remote action.
- **Demo data is clearly marked** wherever the real source is not available.
- Frame pacing, capture, relay leases and the existing input protocol stay as they are for the existing page. The input lease in [Input](#8-input) is an addition that a page opts into with a header.

## 2. From the first proposal to the real routes

The proposed routes do **not** exist. A GET answers 404, a POST answers **403** with `{"why"}` in the older shape. So do not probe for them: by the rule above, that 403 would disable the controls.

| Proposed | Real | Differences |
|---|---|---|
| `GET /media` → `{title, artist, playing, artUrl, revision}` | `POST /halo/v1/media` or the topic `media` | A list, `sessions[]`, not one player: take the one with `current: true`, else the first. `playing` is `state === 'playing'`. `artUrl` is `media/art {id: session.art}` → `url`, a `data:` address. **There is no `revision`** |
| `POST /media/control {action, revision}` | `POST /halo/v1/media/command {session, action, value?}` | Names the `session` instead of a revision. `previous`, `play`, `pause`, `next` are the same; `toggle`, `stop`, `seek`, `volume`, `mute` are added. No 409 for a stale revision: a closed player is `not_found`. Answers `{}`; the new state comes on the topic `media` |
| `splice:media` | topic `media` | Whole session list, on a stream instead of a DOM event |
| `GET /devices` → `[{id, name, slots, online}]` | topic `devices`; once with `POST /halo/v1/state {topics: ["devices"]}` | **There is no route `devices`.** The list is in `data.devices`. **There is no `name`**: the page names `pc`, `linux` and `phone`. Added: `kind`, `apps`. `pc.slots` lists all possible slots; the topic `streams` says which exist and are live |
| `splice:devices` | topic `devices` | Full list on changes, as proposed; read every 2 seconds |
| `splice:gaze {x, y}` or `null`, in CSS pixels | nothing on the server; `Gaze` in `tracking.js` | `Gaze.update` gives 0..1 of the screen, or `null`. Multiply by the viewport's size. It needs calibration and somebody has to measure the eyes first |
| `POST /assistant {scope, question}` → `{answer}` | nothing answers questions | **No AI is included.** `ai/*` is only a permission gate for one window: see [AI gate](#13-ai-gate). Keep the assistant a local preview |

The phone page has its own client for all this, `senders/room/halo-link.js`, so it does not load the bridge below. Use one of the two, never both: each takes one of the four listeners.

`senders/room/halo-bridge.js`, served at `/halo/bridge.js`, does this translation. It draws nothing. To use it, put `<script src="/halo/bridge.js"></script>` just before `</body>` of `senders/room/index.html`:

- It sends `splice:media`, `splice:devices`, `splice:gaze`, `splice:connection` (`{state, why, status}`) and `splice:<topic>` for every other topic. `SpliceHalo.get(topic)` gives the last value to a listener that came late.
- `splice:media` also has `session`, `app`, `can` and `sessions`. Its `revision` is made in the page: compare it for equality only.
- Commands are promises, such as `SpliceHalo.media('next', {revision})`, `.launch(id)`, `.stream(id)` and `.select(slot, hand)`. None is ever repeated by itself. For `select` to count, send `/mouse` with `X-Splice-Viewer: SpliceHalo.viewer`, and select again every few seconds.
- For gaze call `SpliceHalo.gaze(gaze.update(eye, now))`. It stays in the page.
- `SpliceHalo.start({topics})` listens to fewer topics, which is less work for the PC.

## 3. Start

**Detect.** `window.spliceHalo` is `1` when Halo is there. It is `null` when control was not chosen on the PC, and `undefined` with an older sender. Then call `hello` and go by its `can` and `routes`.

**Call.** `POST /halo/v1/<route>` on the page's own origin.

| Header | Value |
|---|---|
| `Content-Type` | `application/json` |
| `X-Splice-Control` | `window.spliceControl`. It can change when the sender restarts |
| `Origin` | set by the browser; must be the page's own |

Tailscale adds the owner's identity. The page cannot set it and need not try.

**Body.** One JSON object of 1 to 262144 bytes; send `{}` when there is nothing to say. An unknown or missing key is `bad_request`, so a misspelling is noticed.

**Answer.** `data` is `{}` when a route has nothing to return. Decide on `code`; `message` is English text for people and may change.

```json
{"ok": true, "data": {}}
{"ok": false, "error": {"code": "not_approved", "message": "Approve this app on the PC first.", "retry": false}}
```

```js
async function halo(route, body = {}) {
  const r = await fetch('/halo/v1/' + route, {
    method: 'POST', redirect: 'error', cache: 'no-store',
    headers: {'Content-Type': 'application/json', 'X-Splice-Control': window.spliceControl},
    body: JSON.stringify(body), signal: AbortSignal.timeout(10000)})
  const a = await r.json()
  if (!a.ok) throw Object.assign(new Error(a.error.message), a.error)   // .code, .retry, and .current on a conflict
  return a.data
}
```

## 4. Errors

| Code | HTTP | `retry` | Meaning |
|---|---|---|---|
| `bad_request` | 400 | false | wrong key, type or range, or not JSON |
| `forbidden` | 403 | false | wrong account, origin or token, or Halo is off. Also for approving or starting an app while the sender runs as administrator |
| `not_approved` | 403 | false | nobody at the PC approved this app |
| `not_paired` | 403 | false | only paired devices may come in, and this one is not: see [Pairing](#13b-pairing) |
| `not_granted` | 403 | false | the AI grant is wrong, over or taken back |
| `level` | 403 | false | the AI grant does not go that far |
| `ai_disabled` | 403 | false | AI helpers are switched off |
| `not_found` | 404 | false | no such route, app, workspace, player or grant |
| `conflict` | 409 | false | a newer workspace was saved; `error.current` holds it |
| `busy` | 409 | true | another question is open on the PC, or four pages listen already |
| `blocked` | 409 | false | Windows or the window did not allow it. **Also a window id that is no longer valid** |
| `limit` | 409 | false | five streamed windows, three AI grants, or 24 workspaces |
| `unavailable` | 409 | false | not offered on this PC, or an unknown topic in `events` |
| `not_supported` | 409 | false | the player declined |
| `owner_active` | 409 | true | the owner's hand is on the mouse, so the AI waits |
| `slow_down` | 429 | true | more than 5 requests a second with one AI grant |
| `failed` | 500 | true | Windows failed, or another program is using the settings file |
| `timed_out` | 504 | false | a player did not answer. The command may still have worked, so do not send it again |

- `forbidden` after a restart usually means an old token: ask the owner to reload the page.
- An unexpected fault closes the connection without an answer. The command may or may not have run, so show the state again and let the owner decide.

## 5. Routes

`?` marks an optional key.

### General

| Route | Body | `data` |
|---|---|---|
| `hello` | `{}` | see below |
| `state` | `{topics: [..]}` | `{<topic>: {topic, seq, at, data}}`, once. An unknown topic is `bad_request` here |
| `events` | `{topics: [..], viewer?}` | a stream, see [Events](#6-events) |
| `streams/report` | `{viewer, slot, measures}` | `{quality, fps, background_fps, level, link}`, see [Frames](#9-frames) |
| `input/select` | `{viewer, slot, hand?}` | `{viewer, slot, hand}`, see [Input](#8-input) |
| `shortcuts` | `{set?: [..]}` | `{shortcuts: [{id, app, label, ext}]}`. `set` replaces the whole list, 64 at most |
| `prefs` | `{set?: {..}}` | `{prefs}`. `set` merges the top level; `null` removes a key; 16384 bytes in all |

`hello`, shortened:

```json
{"version": 1, "boot": "2e65724ab34f",
 "topics": ["ai", "consent", "devices", "health", "input", "media", "prefs", "shortcuts", "streams", "windows", "workspaces"],
 "routes": ["ai", "apps", "events", "hello"],
 "can": {"apps": {"available": true, "why": null},
         "webrtc": {"available": false, "why": "Video was not started on this PC (--video)."}},
 "limits": {"body": 262144, "window_streams": 5, "listeners": 4, "panels": 32, "workspaces": 24},
 "levels": [{"quality": "full", "fps": 45, "background_fps": 10}]}
```

- `can` has `input`, `apps`, `window_streams`, `media`, `mixer`, `sound`, `clipboard`, `webrtc` and `ai`. `ai.available` says that the gate exists, not that it is switched on.
- `can.media` means that sound was allowed. The optional media packages may still be missing: then `media` fails with `unavailable`.
- `boot` changes when the sender restarts. Then drop window ids, slots of streamed windows, consent ids and AI grants.

### Apps

| Route | Body | `data` |
|---|---|---|
| `apps` | `{refresh?: true}` | `{apps: [{id, name, approved, windows}], other, device: "pc", windows: [card]}` |
| `apps/icon` | `{id}` | `{png}`: base64 of a 64 px PNG, or `null` |
| `apps/approve` | `{id}` | `{consent, approved}`. `consent` is `null` when it was approved before |
| `apps/revoke` | `{id}` | `{}` |
| `apps/launch` | `{id, wait?}` | `{started, state, window, slot}`. `wait` is 0 to 15 seconds, 0 if left out. `started` is `false` if it was started less than 3 seconds ago. `state` is `starting`, `open` (with the `window` id and its monitor `slot`), `elsewhere` (its window is on a monitor that is not shared) or `none` |

```json
{"apps": [{"id": "e79aad8da97516a0", "name": "Spotify", "approved": false, "windows": ["w1"]}],
 "other": ["w3"], "device": "pc",
 "windows": [{"id": "w1", "title": "Song", "icon": "0", "group": null, "browser": null, "slot": 0,
              "minimized": false, "bounds": [0, 0, 0.5, 1], "out": null}]}
```

- App ids stay the same across restarts and may be saved. **Window ids may not:** they change with every restart and end with the window.
- `apps[].windows` lists open windows on *shared monitors*. An empty list does not prove that the program is not running.
- `other` holds windows that match no Start menu entry.
- The program list is kept for 60 seconds; `refresh` reads it again.
- A card's `icon` is a code for the older `/icon`. `apps/icon` takes an app id. They are not interchangeable.

### Windows

| Route | Body | `data` |
|---|---|---|
| `windows` | `{}` | `{windows: [card], streamed: [{slot, label, near}]}` |
| `windows/focus` | `{id}` | `{slot}`: the monitor it is on. Restores a minimized window |
| `windows/restore` | `{id}` | `{window}`: only brings it back from minimized, which is enough to stream it |
| `windows/thumbnail` | `{id, tag?}` | `{jpeg, tag, age}`: at most 320 by 200, `jpeg` in base64, or `null` when `tag` is still the newest. At most one new picture every 3 seconds. A minimized window gives its last picture, or `blocked` |
| `windows/stream` | `{id}` | `{slot, label, near}`: slot 6 to 10. The same window gives the same slot. Restores a minimized window |
| `windows/unstream` | `{slot}` | `{closed}`: `false` if it was not streamed |

Card: `slot` is its monitor, `out` the slot it is streamed on or `null`, `bounds` is `[left, top, right, bottom]` as 0..1 of the monitor, or `null` while minimized. `near` is the monitor that it came from.

### Media

| Route | Body | `data` |
|---|---|---|
| `media` | `{}` | `{sessions: [..]}`, see [Media](#10-media) |
| `media/art` | `{id}` | `{url}`: a `data:` address. `id` is a session's `art` |
| `media/command` | `{session, action, value?}` | `{}` |

### Workspaces

| Route | Body | `data` |
|---|---|---|
| `workspaces` | `{}` | `{active, items: [{id, name, rev, updated, panels}]}`; `panels` is a count |
| `workspaces/get` | `{id}` | the whole workspace |
| `workspaces/save` | `{name, id?, rev?, panels?, groups?, prefs?}` | the whole workspace as saved |
| `workspaces/delete` | `{id}` | `{}` |
| `workspaces/activate` | `{id}` or `{id: null}` | the workspace, or `{}` for `null` |

The `ai` routes are in [AI gate](#13-ai-gate).

## 6. Events

`events` answers with one JSON object per line (NDJSON) and stays open. `EventSource` cannot send the token, so read it with `fetch`. With `viewer`, a page's new stream takes the place of its old one. Without it, a fifth listener ends the oldest one that is over 30 seconds old, else it is `busy`.

```json
{"topic": "hello", "version": 1, "boot": "2e65724ab34f"}
{"topic": "input", "seq": 6, "at": 1798645825518, "data": {"viewer": null, "slot": null, "hand": null}}
{"topic": "beat"}
```

- First the current value of each topic, then each change. Every value is complete, never a difference.
- Only the newest value waits for a slow reader. Values in between are skipped, so `seq` has gaps. It counts over all topics.
- `at` is the PC's clock in ms.
- `beat` comes after 5 seconds without news. After about 12 seconds of silence, reconnect.
- Four listeners at most, all pages together. Use one stream per page and abort it before opening another.
- Errors before the stream starts use the normal envelope.

```js
function listen(topics, on, status = () => {}) {
  const all = new AbortController()
  ;(async () => {
    for (let wait = 500, boot; !all.signal.aborted; wait = Math.min(wait * 2, 15000)) {
      const one = new AbortController(), stop = () => one.abort()
      all.signal.addEventListener('abort', stop)
      let quiet = setTimeout(stop, 12000)
      try {
        const r = await fetch('/halo/v1/events', {
          method: 'POST', redirect: 'error', cache: 'no-store', signal: one.signal,
          headers: {'Content-Type': 'application/json', 'X-Splice-Control': window.spliceControl},
          body: JSON.stringify({topics})})
        if (!r.ok) {
          const {error} = await r.json()
          status(error.code)                 // 'forbidden': disable the remote controls
          if (!error.retry) return
        } else {
          const reader = r.body.pipeThrough(new TextDecoderStream()).getReader()
          for (let rest = '';;) {
            const {done, value} = await reader.read()
            if (done) break
            clearTimeout(quiet); quiet = setTimeout(stop, 12000)
            const lines = (rest + value).split('\n')
            rest = lines.pop()
            for (const line of lines) {
              const e = JSON.parse(line)
              if (e.topic === 'hello') { status(boot && boot !== e.boot ? 'restarted' : 'open'); boot = e.boot; wait = 500 }
              else if (e.topic !== 'beat') on(e.topic, e.data, e)
            }
          }
        }
      } catch {} finally { clearTimeout(quiet); one.abort(); all.signal.removeEventListener('abort', stop) }
      if (all.signal.aborted) return
      status('waiting')
      await new Promise(go => setTimeout(go, wait))
    }
  })()
  return () => all.abort()
}
```

An error thrown inside `on` also ends up in that `catch` and reconnects, so handle errors there.

| Topic | Read every | `data` |
|---|---|---|
| `streams` | 1 s | `{streams: [{slot, kind, label, live, selected}]}` |
| `devices` | 2 s | `{devices: [{id, kind, online, slots, apps}]}` |
| `health` | 1 s | `{pc, streams, viewers}`, below |
| `windows` | 1 s | as the route `windows` |
| `launch` | at once | `{id, state, window, slot}` of the newest launch, as `apps/launch` answers |
| `apps` | 2 s | `{running: [id], approved: [id]}` |
| `media` | at once, else 3 s (0.5 s if Windows sends no events) | as the route `media`; on trouble `{sessions: [], error: {code, message}}`. Only when sound was allowed |
| `consent` | on change | `{id, what, state}` |
| `ai` | on change | as the route `ai` |
| `workspaces` | on change | as the route `workspaces` |
| `shortcuts` | on change | the list itself, **without** the `shortcuts` key |
| `prefs` | on change | the object itself, **without** the `prefs` key |
| `input` | on change | `{viewer, slot, hand}` |

- The topics with a time are read only while somebody listens. If reading one fails, its data is `{"error": "<type>"}`; the others go on.
- The topic `apps` says only which apps run and which are approved. Call the route `apps` for names and windows.
- `input` and `ai` are **not** sent when a lease or grant merely runs out: see [Known gaps](#17-known-gaps).

| Slot | `kind` | What |
|---|---|---|
| 0 to 2 | `monitor` | the PC's monitors. Always listed; `window.spliceScreens` says how many are shared |
| 3 | `linux` | the Linux computer |
| 4 | `phone` | the phone's own screen |
| 5 | `program` | the shared program (Discord), if there is one |
| 6 to 10 | `window` | windows from `windows/stream` |

Devices are `pc` (kind `windows`), `linux` and `phone`. Only `pc` has apps.

**Health.** These numbers are made up to show the shape:

```json
{"pc": {"cpu": 0.21, "memory": 0.6, "battery": null, "charging": null, "uptime_s": 120},
 "streams": {"0": {"state": "sharing", "captured_fps": 45.0, "unique_fps": 30.1, "sent_fps": 29.8, "mbps": 21.5,
                   "capture_ms": 6.1, "encode_ms": 4.2, "method": "screen"}},
 "viewers": {"viewer01": {"rtt_ms": 20, "load_ms": 8, "decode_ms": 3, "slot": 0, "level": 0, "link": "excellent",
                          "latency_estimate_ms": 31.3}}}
```

- `cpu`, `memory` and `battery` are 0..1. All `pc` values except `uptime_s`, and all `_ms` values of a stream, can be `null`.
- `method` is `wgc`, `printwindow` or `screen`.
- `state` is free text from the sender, `unknown` if there is none. Show it; do not branch on it. After 5 seconds without a request a screen stops capturing (`nobody is looking`). It still counts as `live`, and the next request wakes it. Use `live` in the topic `streams`.
- `latency_estimate_ms` is a sum of averages that leaves out waiting, or `null`. Label it an estimate: the real delay is longer.

## 7. Workspaces

Kept on the PC in `halo.json` in the sender's local data folder. The file is replaced in one step, so a power cut leaves the old or the new one.

```json
{"name": "Work",
 "groups": [{"id": "g1", "name": "Music", "device": "pc", "apps": ["e79aad8da97516a0"], "ext": {}}],
 "panels": [{"id": "p1", "source": {"kind": "app", "ref": "e79aad8da97516a0", "device": "pc"},
             "position": [0, 1.5, -2], "rotation": [0, 0, 0], "size": [1.6, 0.9], "curve": 0, "opacity": 1,
             "visible": true, "locked": false, "group": "g1", "ext": {}}],
 "prefs": {}}
```

| Panel key | Values | Default |
|---|---|---|
| `id` | id, once per workspace | required |
| `source.kind` | `monitor`, `app`, `window`, `shortcut`, `media`, `widget`, `stream` | required |
| `source.ref` | id or `null` | `null` |
| `source.device` | id | `"pc"` |
| `position` | 3 numbers, -100 to 100 | required |
| `rotation` | 3 numbers, -360 to 360 | `[0,0,0]` |
| `size` | 2 numbers, 0.01 to 100 | `[1.6,0.9]` |
| `curve`, `opacity` | 0 to 1 | `0`, `1` |
| `visible`, `locked` | true or false | `true`, `false` |
| `group` | id of a group in the same workspace, or `null` | `null` |
| `ext` | your own object | `{}` |

- **Limits:** 24 workspaces, 32 panels, 16 groups with 64 apps each, 64 shortcuts. Each `ext` and `prefs` up to 16384 bytes. The whole request must also fit in 262144 bytes.
- An id is 1 to 64 of `A-Z a-z 0-9 _ . : -`. A name or label is 1 to 80 printable characters. Numbers are rounded to 4 places.
- Shortcut: `{id, app, label?, ext?}`; `app` is an app id. A shortcut does not approve the app.
- The PC does not interpret units, axes or `ref`. Suggested: metres, degrees, y up, -z ahead. For `app`, save the app id. A saved window id is useless after a restart.
- `ext` is the place for anything new on the page. Unknown keys elsewhere are refused.

**Saving**

- Without `id` it is new. `id`, `rev` and `updated` come back.
- With `id`, send the `rev` that you read. If somebody saved meanwhile, you get `conflict` and `error.current`. Merge, then save with `current.rev`.
- A save replaces the whole workspace. Panels, groups or prefs left out are emptied.
- Do not send `updated` back: it is refused as an unknown key.
- Activating only stores the choice. The page opens the apps and streams.

```js
const {id, rev, name, panels, groups, prefs} = await halo('workspaces/get', {id: chosen})
panels[0].position = [0, 1.4, -1.8]
try { await halo('workspaces/save', {id, rev, name, panels, groups, prefs}) }
catch (e) { if (e.code !== 'conflict') throw e; offerMerge(e.current) }   // yours to write
```

## 8. Input

Mouse input goes to the older `/mouse`, now with a lease so that it reaches the selected panel only.

1. Make a viewer id once per page: `[a-z0-9]{6,20}`.
2. `input/select {viewer, slot, hand?}` on selecting a panel. `hand` is `"left"`, `"right"` or left out for any. `slot: null` lets go.
3. Send `X-Splice-Viewer` with every `/mouse` request, and `X-Splice-Hand` if you chose a hand.

```js
const viewer = crypto.randomUUID().replace(/-/g, '').slice(0, 16)
await halo('input/select', {viewer, slot: 6, hand: 'right'})
await fetch('/mouse', {method: 'POST', redirect: 'error', headers: {
  'Content-Type': 'application/json', 'X-Splice-Control': window.spliceControl,
  'X-Splice-Viewer': viewer, 'X-Splice-Hand': 'right'},
  body: JSON.stringify({slot: 6, kind: 'click', x: .5, y: .5})})
```

- There is **one** lease for all pages, and the newest choice wins. It lasts 10 seconds; each accepted input renews it, and so does selecting again. While a panel stays selected but idle, select it again every few seconds. When its window closes the lease ends too. The topic `input` shows either within a second.
- A change of viewer, slot or hand releases a held button.
- **Always send the viewer header.** Without it the lease is not checked, for older pages' sake.
- Only monitors (0 to 2) and streamed windows (6 to 10) take input. `input/select` also accepts 3 to 5, but `/mouse` then answers 409.

**Body** (512 bytes at most): `{slot, kind, x, y, dx?, dy?}`

| `kind` | Notes |
|---|---|
| `move`, `down`, `up`, `click`, `right` | `x`, `y` are 0..1 of that slot's picture, from the top left |
| `scroll` | also `dx`, `dy`: whole numbers up to ±2400 |
| `tabstart`, `tabstep`, `tabend`, `tabcancel` | Alt+Tab. This one leaves the selected panel on purpose: it switches between all windows. `dx` is the steps for `tabstep`, up to ±20. No `x`, `y`; `slot` is still needed |

While dragging, repeat `move` even if the hand rests: after 1.5 seconds without news the PC lets the button go.

**Answers** use the older shape, not the envelope:

| Status | Body | Meaning |
|---|---|---|
| 200 | `{}` | done |
| 409 | `{"why", "code": "not_selected"}` | no lease, it ran out, or another page has it |
| 409 | `{"why", "code": "other_panel"}` | the lease is for another slot |
| 409 | `{"why", "code": "other_hand"}` | the lease is for the other hand |
| 409 | `{"why": "admin"}` | that window runs as administrator |
| 409 | `{}` or empty | not accepted: frozen by a question on the PC, or the window is covered or gone |
| 400 | empty | not understood |
| 403 | `{"why"}` | as `forbidden` |

After `not_selected` select again, but do not send the refused click again: the owner repeats it.
An `up` can be refused too, once the lease has gone. The button does not stay down: a change of lease or the 1.5 seconds release it.

## 9. Frames

`GET /frame/<slot>` gives one JPEG.

| Header | Value |
|---|---|
| `X-Five-Quality` | `full`, `swift`, `mobile` or `economy`; `preview` for background panels |
| `X-Splice-Viewer` | your viewer id. Turns on waiting for the next picture. Not together with `preview` |
| `X-Splice-Page` | an id of the same format for the page, sent with the size hint |
| `X-Splice-Size` | 0..1: the share of the view this panel covers, 0 when out of sight. The PC gives time to what is seen |
| `X-Splice-Pin` | `1` while fast updates are wanted. Only slots 0 to 2; lasts half a second |
| `If-None-Match` | without a viewer header only: the last `ETag` |

**With a viewer header** (the selected panel): each picture is handed out once, so 2 or 3 requests may run at the same time. Drop a picture whose `Frame` is lower than the last one drawn.

**Without it** (background panels): the newest picture at once, or 304 if the `ETag` is still right. You choose the pace.

| Status | Meaning |
|---|---|
| 200 with `Mode: VIEW` | a real picture |
| 200 **without** `Mode` | a placeholder drawn by the server, slots 0 to 4 only. Never show it as live |
| 304 | nothing new. With a viewer header this comes after about 350 ms: ask again at once |
| 400 | wrong viewer id, or a quality that does not go with it |
| 404 | the streamed window was closed or sent back |
| 503 | not live now: keep the last picture, mark it as old and ask again after about 700 ms |

Answer headers: `Mode`, `Frame` (a number that goes up), `ETag` (without viewer), and with a viewer `Held` (ms the request waited) and `Taken` (ms on the PC's own running clock: compare only with other `Taken` values).

**Choosing the quality.** About once a second, report what you measured:

```js
const {quality, fps, background_fps, link} = await halo('streams/report', {viewer, slot: 6,
  measures: {rtt_ms: 24, load_ms: 11, decode_ms: 4, draw_ms: 1, fps: 41, dropped: 0}})
```

`rtt_ms` (there and back, without `Held`) and `load_ms` (one picture's transfer) are required, the rest optional. The answer is advice; the page applies it.

| `level` | `link` | `quality` | `fps` | `background_fps` |
|---|---|---|---|---|
| 0 | `excellent` | `full` | 45 | 10 |
| 1 | `good` | `swift` | 45 | 8 |
| 2 | `fair` | `swift` | 30 | 4 |
| 3 | `poor` | `mobile` | 20 | 2 |
| 4 | `bad` | `economy` | 12 | 1 |

It goes down after 2 bad reports and up after 6 good ones. A step up that soon fails doubles that number, to 48 at most.

### When a screen plays as video

- A viewer that plays video reports `{jitter_buffer_ms, fps, decode_ms?, dropped?}` instead of `rtt_ms` and `load_ms`. `dropped` counts since its last report. `senders/room/rtc-stats.js`, served at `/halo/rtc-stats.js`, does this from the browser's `getStats()`. The page does not load it yet. In the page's Video block:

```js
if(film)import('/halo/rtc-stats.js').then(()=>SpliceRtcStats.start(()=>film.s?.film&&{pc:film.pc,viewer:film.id,slot:film.s.pop?film.s.slot:film.s===discord?5:S.indexOf(film.s)})).catch(()=>{})
```

- In the topic `health`, each stream also has `transport` (`jpeg` or `webrtc`), `encoder`, `hardware`, `capture_age_ms`, `queue_ms`, `rtt_ms`, `jitter_ms`, `loss`, `network_ms`, `target_mbps` and `fps_limit`. All but `transport` are `null` for pictures.
- `basis` says for each number whether it was measured, and by whom. `network_ms` is half the round trip, so an estimate.
- Loss, a growing round trip or an overloaded viewer lower the bitrate and pictures per second at once, and they rise again slowly. The screen in use gives way last.

## 10. Media

```json
{"sessions": [{"id": "s1", "app": "Spotify", "current": true, "title": "A", "artist": "B", "album": "C",
  "state": "playing", "duration": 100.0, "position": 10.0, "at": 1798645825524, "rate": 1.0, "art": "t1",
  "can": {"play": true, "pause": true, "toggle": true, "stop": true, "next": true, "previous": true, "seek": true},
  "volume": {"id": "m1", "volume": 0.5, "muted": false}}]}
```

- One session for each player that reports to Windows, 8 at most, the one Windows prefers first. `state` is `playing`, `paused` or `stopped`; `duration` is 0 when unknown.
- `art` is an id for `media/art`, or `null`. It changes with the track, and once more when the player corrects its picture. Fetch it once per id. It is a JPEG of at most 512 pixels.
- `volume` is `null` when no mixer row has the player's name. The match goes by program name, so two windows of one browser share a volume.

**Position** is where the player was at `at`, and is not sent again each second. A new one comes after a jump of 1.5 seconds or more, or a change of track, state or rate. `at` is the PC's clock, so estimate the difference between the two clocks:

```js
let ahead = null                                // PC clock minus this clock, in ms
const heard = event => { const d = event.at - Date.now(); ahead = ahead === null ? d : Math.max(ahead, d) }
const position = s => {
  if (s.state !== 'playing') return s.position
  const p = s.position + (Date.now() + (ahead ?? 0) - s.at) / 1000 * s.rate
  return Math.max(0, s.duration ? Math.min(s.duration, p) : p)
}
```

Call `heard(e)` with the third argument that `listen` hands over. A value can arrive late but never early, so the largest difference is the best.

| `action` | `value` |
|---|---|
| `play`, `pause`, `toggle`, `stop`, `next`, `previous` | leave out |
| `seek` | seconds from the start |
| `volume` | 0 to 1 |
| `mute` | `true` or `false` |

Offer only what `can` allows; `volume` and `mute` need `volume` not to be `null`. A player may still answer `not_supported`; `not_found` means it has closed. The new state arrives on the topic `media`, not in the answer.

## 11. Older endpoints to keep using

Same headers as Halo, but plain JSON without the envelope. Errors are `{"why"}` with a 4xx or 5xx status, or an empty body. Bodies are limited to 512 bytes unless noted.

| Endpoint | Body | Answer |
|---|---|---|
| `/preview` | `{id, tag?}` (window id) | JPEG, 400x240 at most, with an `ETag`; 204 if `tag` is still right; 409 if gone or busy |
| `/mouse` | see [Input](#8-input) | |
| `/sound` | `{play: true}` | a stream of the PC's sound: blocks of length and rate (each 4 bytes, little endian), then 16-bit stereo. An empty block is silence |
| `/mixer` | `{get: true}` | `{pc: {volume, muted}, apps: [{id, name, volume, muted, playing, windows?}]}` |
| `/mixer` | `{id, volume?, muted?}` | `{}`. `id` is a row's or `"pc"` |
| `/clip` | `{get: true}` or `{text}` | `{text}` or `{}`. One request, one direction. Larger bodies allowed |
| `/video` | `{viewer, slot, sdp}` | `{sdp}`: H.264 over WebRTC, only if `can.webrtc`; 20000 bytes at most |
| `/video` | `{viewer, stop: true}` | `{}` |
| `/icon` | `{id}` (a card's `icon`) | `{png}` base64 or `null` |

`/apps`, `/focus`, `/launch`, `/popout`, `/popin`, `/popouts`, `/music` and `/friends` still work for the existing page. For apps, windows and players, Halo should use the routes above.

## 12. Consent

Some things need a yes from somebody at the PC. The phone cannot give it.

1. The route answers at once with a consent id.
2. A question opens on the PC. The page says that it is waiting for the PC.
3. The topic `consent` goes from `waiting` to `allowed`, `denied` or `failed`, with the same `id`.

```json
{"id": "a1b2c3d4e5f6", "what": "apps.approve", "state": "waiting"}
```

- `what` is `apps.approve`, `ai.enable` or `ai.control`. Before the first question `id` and `what` are `null` and `state` is `none`.
- No answer within 30 seconds is `denied`. Cancel is the default button, no letter key answers, and an OK within the first second is asked again. One question at a time, else `busy`.
- While it is open, `/mouse` and Alt+Tab are frozen and answer 409, so the phone cannot answer it.
- `failed` means that the yes could not be carried out, for example because it could not be saved.
- App approvals last until `apps/revoke`. AI permissions end with a restart.

```js
async function openApp(app) {                                  // on the owner's tap
  if (!app.approved) {
    const {consent} = await halo('apps/approve', {id: app.id})
    if (consent && !await answered(consent)) return false      // your promise, settled by the topic 'consent'
  }
  return (await halo('apps/launch', {id: app.id})).started
}
```

Subscribe to `consent` before asking.

## 13. AI gate

**No AI is included or contacted.** This is only the gate that a helper would have to pass. It is off by default, and off again after a restart.

| Level | Allows |
|---|---|
| `observe` | see one window |
| `suggest` | also put text suggestions before the owner |
| `control` | also move, click and scroll in that window. Needs its own yes at the PC |

| Route | Body | `data` |
|---|---|---|
| `ai` | `{}` | `{enabled, levels, grants: [{id, name, level, window, actions, expires}], suggestions: [{id, grant, text, state}]}` |
| `ai/enable` | `{}` | `{consent}` |
| `ai/disable` | `{}` | `{}`; ends every grant |
| `ai/grant` | `{name, level, window, minutes?}` | `{grant, key}`; for `control` only `{consent}` |
| `ai/collect` | `{consent}` | `{grant, key}`, once, after `allowed` |
| `ai/revoke` | `{grant?}` | `{}`; without `grant`, all of them, and a question for control that is still open at the PC counts for nothing |
| `ai/observe` | `{grant, key}` | `{jpeg}` base64 |
| `ai/suggest` | `{grant, key, text}` | `{id}`; 500 characters at most |
| `ai/answer` | `{id, accept}` | `{}`; the owner's answer |
| `ai/act` | `{grant, key, kind, x, y, dx?, dy?}` | `{}`; `kind` is `move`, `click`, `right` or `scroll` |
| `ai/log` | `{}` | `{log: [{at, grant, what, result}]}`, the last 200 |

- Three grants at most, one window each, 15 minutes unless told otherwise, 60 at most. A grant also ends when its window closes.
- `control` acts only in a window that is streamed (else `unavailable`), and waits 2 seconds after the owner's last mouse input (`owner_active`).
- Suggestion states: `open`, `accepted`, `dismissed`. **Accepting does nothing by itself.**
- Do not show or store `key`. The log holds times and results, never contents. It is gone after a restart.
- Always show which grants are active, with a way to end them.

## 13b. Pairing

On top of the Tailscale login, the owner can approve single devices at the PC. **Nothing changes until the owner asks for "paired only"**, which is off by default. There is no page for it yet.

| Route | Body | Data |
|---|---|---|
| `pairing` | `{}` | `{required, devices: [{id, name, added, seen}], this}`. `this` is this device's id or `null` |
| `pairing/ask` | `{name}` | `{consent, id, code}`: asks at the PC. Show the four-digit `code`, so that the owner can compare it |
| `pairing/revoke` | `{id}` | `{}`. Its video, input and events end at once |
| `pairing/require` | `{on}` | `{consent, required}`. Switching on works only from a paired device. Switching off is asked at the PC |

- The key is a cookie that scripts cannot read, so a page has nothing to store. The PC keeps only its hash.
- While `required` is on, a device that is not paired gets 403 `not_paired`, except for `pairing` and `pairing/ask`. Offer pairing then. Pictures answer a plain 403.
- After a no, the next question is `slow_down` for 30 seconds.
- The topic `pairing` has the same as the route, without `this`.
- It does not protect against another program on this PC that knows the login.

## 14. Tracking

`GET /halo/tracking.js` sets `window.SpliceTracking` = `{version: 1, DEFAULT, Tracker, Gaze, Euro, measure}`. It touches no page and works in Node. It takes MediaPipe hand landmarks (21 points a hand) and sends nothing anywhere. Finding the hands stays with the page, as today. The existing page does not load it: if Halo does, it must replace the room's recogniser, not run beside it.

```js
const tracker = new SpliceTracking.Tracker({mirrored: true, aspect: video.videoWidth / video.videoHeight})
const f = tracker.update(result.landmarks, performance.now(), result.handednesses)
for (const e of f.events) handle(e)
for (const h of f.hands) if (h.visible) drawPointer(h.pointer.x, h.pointer.y)
```

- Call `update` once per camera picture with a rising time. With no hands pass `[]`, so that a lost hand is noticed.
- **Coordinates** are 0..1 of the camera picture as shown: x to the right, already mirrored when `mirrored` is true, y down. Do not mirror again. Hitting a panel is the page's job.
- `tracker.select(panel)` when the selected panel changes, `tracker.reset()` when the camera stops. **Both return events: handle them**, since they cancel what was held.

**Frame:** `{version, time, panel, owner, events, hands}`. Each hand:

| Key | Meaning |
|---|---|
| `id`, `side` | `h1`, …; `left`, `right` or `unknown` |
| `confidence` | 0..1, fading while the hand is out of sight |
| `visible` | seen in this very picture. Kept up to 250 ms without |
| `owner` | the hand that acted last |
| `pose` | `open`, `pinch` or `fist` |
| `pointer` | `{x, y}`, between thumb and index tip, steadied |
| `pinch`, `grab` | 0..1, for feedback before anything happens |
| `size` | palm size; larger is nearer |
| `wrist` | `{x, y, roll, pitch, facing}`; radians; `facing` is `palm`, `back`, `edge` or `null` |

**Events:** all have `type`, `hand`, `side`, `time`, `panel`.

| `type` | Also | When |
|---|---|---|
| `found`, `lost` | | a hand comes or goes |
| `pinchstart` | `x, y` | about 90 ms after the pinch began, to be sure it is not two hands. `x, y` are where it began |
| `pinchmove` | `x, y, dx, dy` | each picture; `dx, dy` from the start |
| `pinchend` | `x, y, held, cancelled` | a click only if `cancelled` is false |
| `fiststart` | `x, y, owner` | |
| `grabmove` | `x, y, dx, dy` | only for the owning hand |
| `fistend` | `x, y, held, cancelled, owner` | |
| `release` | `from, cancelled` | the hand opened, after `pinchend` or `fistend` |
| `rotate` | `angle` | radians since the pinch or fist began, once it has passed 0.12 |
| `twostart` | `hands, x, y` | both hands pinch; the point between them |
| `twomove` | `hands, x, y, dx, dy, scale, angle` | since the start |
| `twoend` | `hands` | |

- One hand owns the input at a time. The other's pinch counts only as part of a two-hand gesture.
- Two hands never click as well: what one hand had begun ends with `cancelled: true` before `twostart`.
- A quick tap gives `pinchstart` and `pinchend` in one update.
- A hand that comes into view closed starts nothing until it has opened. Clapping starts nothing.

| Option | Default | |
|---|---|---|
| `handed` | 2 | 1 follows a single hand |
| `mirrored`, `aspect` | `true`, 4/3 | set `aspect` to the camera's |
| `lost` | 250 | ms before a missing hand is let go |
| `enter`, `leave` | 0.32, 0.5 | thumb to index in palms, to begin and end a pinch |
| `hold`, `together` | 40, 90 | ms a pose must last; ms two pinches may be apart |
| `clap` | 0.55 | palms between two hands that rush together |
| `steady`, `quick` | 0.9, 18 | the smoothing: at rest, in motion |
| `turn` | 0.12 | radians before `rotate` |
| `least` | 0.45 | confidence needed to start anything |

**Gaze** (experimental) turns any two numbers that move with the eyes into a point on the screen. It finds no eyes itself. For highlights only.

```js
const gaze = new SpliceTracking.Gaze()
gaze.add({x: .1, y: .1}, samples)           // for each dot, 6 or more: at least 5 samples {x, y} while looking at it
const {ok, error, why} = gaze.calibrate()   // why: too_few_dots, no_fit, too_far_off
const p = gaze.update({x, y, confidence}, performance.now())   // {x, y, error, time, confidence} or null
const detail = p && {x: p.x * innerWidth, y: p.y * innerHeight}   // the shape of splice:gaze
```

`error` is the median miss, 0..1 of the screen, on dots left out of the fit. Above 0.16 it refuses.

## 15. Compatibility

- Within version 1, keys, routes, topics, error codes and event types may be **added**. Ignore what you do not know. Removing something or changing its meaning would need `/halo/v2/`.
- Requests are strict: send only the keys listed here. Check `hello.routes` before using a newer route.
- The existing page keeps its endpoints. It names no viewer on `/mouse`, so the lease does not concern it.
- `halo.json` has its own version. A newer file is read but not written (`unavailable`); a damaged one is kept beside it as `halo.<number>.broken` and a new one begun. `ext` and `prefs` may be 20 levels deep.
- Propose changes on the coordination issue before building on them.

## 16. What was tested

**Checked on Linux, with stand-ins for Windows:** envelope, access checks, lease, workspaces, conflicts, approvals, AI gate, quality steps and events (`senders/tests/test_halo.py`), and the tracking rules with *synthetic* hands and eyes (`tests/check_tracking.cjs`). The functions `halo` and `listen` and the workspace example above were run in Node against the same stand-ins. The other JavaScript examples were only checked for syntax.

**Not verified on hardware:**

- an iPhone, with this interface or `tracking.js`
- a real Tailscale connection carrying Halo
- real hands or eyes: thresholds, smoothing, `side` and `facing` are estimates until tried
- the question box, Start menu list, icons and launching on the owner's PC
- Spotify, Apple Music, SoundCloud and other real players: controls, seek and artwork
- the quality levels on a real slow link; their limits are chosen, not measured
- battery, processor and memory readings on the owner's PC
- a Linux computer as a source while using Halo

**Checked on real Windows, on GitHub's runner** (Windows Server without a graphics card, `.github/workflows/halo-backend.yml`): the question box with OK, Cancel and no answer, 175 installed entries, 25 of 25 icons, approve, launch, thumbnail, restore of one exact window, handles before and after, and a test player's position, next, pause and change events.

At 1600x900 there, Windows Graphics Capture gave about 30 different pictures a second, 16 ms old at the median and 24 ms at p95. PrintWindow gave 23, 20 ms and 28 ms. That is capture alone: not a phone, not the way there, and not the owner's PC.

## 16b. Sunshine

In the topic `devices`, the entry `pc` has `sunshine: {installed, running, name, version, protocol, busy, paired}`, so a page can offer the Moonlight panel. All are `null` until the first look, and `version` often stays so. `paired` is `true` or `null`: a host never tells this PC that nobody is paired. A host on another port than 47989 reads as not running. The PC only looks. It never installs, starts, configures or pairs one.

## 17. Known gaps

- **What an approval guards.** It guards starting programs by shortcut, not against whoever already controls this PC with the phone's mouse, who can open the Start menu as well. A Moonlight or Sunshine session is outside all of this, including the freeze during a question.
- The older `/launch` route starts its six fixed programs without an approval.
- `/mouse` refusals use the older shape, not the envelope.
- A stale window id is `blocked`, not `not_found`. Read `windows` again on either.
- An unknown topic is `unavailable` in `events` but `bad_request` in `state`.
- The Linux computer and phone have no app list, launching or remote input through Halo.
- `running` in `apps` is a yes or no for every monitor and minimized windows, never a title or a count. Programs that open their window from another program, and windows on another virtual desktop, are not matched.
- `gone` in `apps` lists approved or pinned programs that are no longer installed: `[{id, name, approved, shortcut}]`.
