# Typing and dictation from the phone

**As of 2026-12-29:** the parts exist on the branch `codex/typing-dictation` (commit `ae6097e`) and are not connected to the app. Its own guide is `docs/typing.md` on that branch. Check whether this has changed before relying on it.

The guide was compared with the code by reading. The branch's own checks passed with fake Windows calls and simulated speech. Nothing has run on a real Windows PC or iPhone, and an independent security review is still needed before connecting it.

## Parts

- `senders/splicesend/keyboard.py` types text or one key into a given window.
- `senders/room/type.js` is the panel: text box, microphone, Send and key buttons. It makes no requests itself.

## Rules to keep

- Typing is off by default and needs its own permission on the PC each session. Permission for the mouse never includes typing.
- Text goes only to the window the owner picked. The PC refuses when another window is in front. Never fall back to whichever window is in front.
- Text cannot press Enter. Line breaks become spaces. Only the eight listed keys are allowed, and text is limited to 2,000 characters.
- Administrator windows, the lock screen and Windows security prompts are refused.
- Never log, store or mirror to friends what is typed.
- A new route needs the same checks as `/mouse` in `senders/phone.py`: the owner's Tailscale login, one matching Origin and the control token.

## Fix before connecting

1. **No time limit.** The guide's example request has none, and the panel waits for its answer. If the PC never answers, it stays on "Sending…" with its buttons disabled. Give up after a few seconds, like the page's `/mouse` request.
2. **Repeated text.** Text is sent in batches of 32 characters. After a failure partway, the whole draft stays, so sending again can type the first part twice. Say plainly that some text may already be there, and never retry automatically.
3. **Invisible characters.** Control characters are removed, but formatting characters are still typed, including ones that reverse text direction. Remove the risky ones. Keep the zero-width joiner, which many emoji need.
4. **Keyboard shortcuts.** The panel is in a shadow DOM, so key events reach the page's own handlers with the panel as the target instead of the text box. Stop them at the panel and test that typing a letter triggers nothing on the page.

## Limits that stay

- Password boxes in ordinary apps cannot be recognised reliably.
- Focus can still change in the instant after the last check, and another field in the same window can receive the text.
- Speech recognition may send audio to the browser's maker.
