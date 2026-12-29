# Typing from the phone

**NOT FOR USE YET. This branch needs an independent security review.**

Sharing starts with typing off. The link and capture continue while the PC waits for an answer. If the phone page was already open when you approved typing, reload it. After choosing control, type `typing` at the separate PC prompt for this session only. Enter declines. Even remembered control asks again. In shortcuts tap Type, verify the named foreground window, then tap Type here. The PC issues one opaque target via POST /typing-target. It binds an app card to a window property that disappears on destruction. A new selection invalidates the old one. The phone checks every 1.5 seconds while open, and the PC forgets the window 10 seconds after the last of those checks. Closing the panel makes it forget at once. Every send checks again and carries a number higher than the one before, so a request that arrives twice, or late, types nothing. The two routes share a limit of ten requests per second. While typing, automatic screen selection and page updates wait. If permission or the target changes, any unsent draft stays read-only in memory until dismissal. Closing or hiding the page clears it. A request already received may still complete.

## Phone

Serve `room/type.js` as a same-origin script on the owner's phone page. Mount it only when the PC has granted typing permission and the user has selected a specific window. Show which window will receive input. Keep the target fixed for this panel's lifetime.

```js
const panel = window.spliceTyping(container, async (action, signal) => {
  const response = await fetch('/type', {
    method: 'POST', signal, redirect: 'error', cache: 'no-store',
    headers: {'Content-Type': 'application/json', 'X-Splice-Control': controlToken},
    body: JSON.stringify({target: selectedWindowToken, n: ++number, ...action})
  });
  return response.ok && (await response.json()).ok === true;
});
```

Here `selectedWindowToken` is a constant captured when opening the panel, and `number` starts at 0 with it. The example illustrates the POST route in `splicesend/typing_link.py`. The panel itself makes no requests. The callback receives either `{text}` or `{key}`. Only literal `true` confirms success. Timeout after five seconds or destruction aborts the request. The PC may already have typed part of it. Never retry automatically. A failure leaves the draft available. A successful text send clears the unchanged draft. Key actions leave it alone.

Call `panel.close()` when hiding the panel, including Hide everything. Call `panel.open()` to return to the same draft. Use `panel.destroy()` on target changes, loss of permission or removal. This drops the draft and listeners. Page listeners in the capture phase must ignore events from the panel (check event.composedPath()). Keep room gestures and global key handlers away from panel events. Exclude the panel and its text from the friends mirror.

Tap the text box for the iPhone keyboard and its dictation. Return edits the draft. Send types it. The separate Enter button acts immediately on the PC. Mic uses browser speech recognition, which may send audio to the browser maker. The notice appears before use. Recognition needs browser support and permission. Review or edit the words before tapping Send. Editing, closing or hiding the page stops recognition. The panel never saves drafts to local storage. Browser and keyboard services have their own privacy settings.

## Checks for the server route

1. Keep the server on loopback behind Tailscale Serve. Require the PC owner's single matching `Tailscale-User-Login` and reject Funnel, as in `Phone.allowed()`. Never enable this route for the local friends viewer.
2. Require PC control and **separate typing permission, off by default**. Ask on the PC each session. Remembered mouse control alone grants no typing. Check permission on every request, including keys. Run without administrator privileges.
3. Require exactly one Origin matching the configured HTTPS origin and exactly one `X-Splice-Control` matching the current control token with `secrets.compare_digest`. Reject missing, stale or duplicate values before reading input.
4. Accept bounded JSON POST bodies only. A 32 KiB limit accommodates 2,000 escaped supplementary characters and a short target token. Reject unexpected or duplicate fields. Require exactly a target, a rising request number and one text or key string. Rate limit and serialize input with focus changes and mouse app switching.
5. Resolve the opaque target token on the PC to a still-shared window in this session. Verify the same window and process still exist. Refuse stale or recycled targets. Never accept a raw handle from the phone or substitute whichever window is currently in front.
6. Use a dedicated error path. Never log request bodies, text, transcripts, exception details or tokens, including on malformed JSON. Keep text out of URLs, click logs, telemetry and storage. Send a fixed refusal reason or success with `Cache-Control: no-store`. Never retry automatically.

## Windows

```python
from splicesend.keyboard import Keyboard

keyboard = Keyboard()  # once per server
# After authorization, validation and target resolution
result = keyboard.text(hwnd, action["text"]) if "text" in action else keyboard.key(hwnd, action["key"])
reply = {"ok": True} if result is True else {"ok": False, "why": result}
```

Check identity with `is True` because refusal strings are truthy. Text is limited to 2,000 Unicode code points before filtering. Longer requests and unpaired surrogates are rejected. Line breaks become spaces, including one space per CRLF. Other control characters, directional marks, soft hyphens and Unicode tags are removed. ZWJ and ZWNJ are preserved. Subdivision flag emoji that use tags may appear as a black flag. Only an explicit Python `keep_lines=True` preserves breaks as Unicode carriage returns, which some apps interpret as submission. Keep that option out of the phone route. The only key names are Enter, Backspace, Tab, Escape, ArrowLeft, ArrowUp, ArrowRight and ArrowDown.

Each batch of up to 32 characters uses UTF-16 key-down and key-up events. The sender checks for the default input desktop, matching foreground window, readable process identity and non-elevated token. It blocks known Windows security hosts and held modifiers and checks focus again before SendInput. A short event count is a failure. Earlier batches may already have reached the PC.

Windows input is global. Focus or modifiers can change after the final check. A different field or browser tab within one window can receive text. Custom prompts and password fields in ordinary apps cannot reliably be identified. Avoid secrets and verify the destination before sending. An app can ignore or reinterpret accepted input. Text may be visible on shared screens.

## Checks

From `senders/` run the following.

```sh
PYTHONPATH=.:tests python -m unittest test_keyboard
CHROMIUM=/path/to/chromium python tools/check_type.py
PYTHONPATH=.:tests python -m unittest discover -s tests
```

The keyboard tests fake Windows calls. Chromium uses a standalone page and fake speech. On Windows verify Unicode in real editors, held modifiers, focus changes, UAC, lock and elevated windows. In iPhone Safari check keyboard dictation, microphone permission, interruption, VoiceOver and layout with the keyboard visible.
