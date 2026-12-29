# Typing and dictation

As of 2026-12-29: built on branch `codex/typing-dictation` (`ae6097e`, guide in its `docs/typing.md`), not connected to the app. Checked by reading and with fake Windows calls and speech only. Needs a security review before connecting.

Keep:
- Off by default. Own permission on the PC each session, separate from the mouse.
- Only into the window the owner picked. Refuse if another is in front.
- Text never presses Enter. Eight fixed keys, 2,000 characters.
- Refuse administrator windows, lock screen and security prompts.
- Never log, store or mirror text to friends.
- Its route needs the same checks as `/mouse` in `senders/phone.py`.

Fix before connecting:
1. No time limit: without an answer the panel stays on "Sending…". Time out like the page's `/mouse` request.
2. Text goes in batches of 32, so resending after a failure can repeat the start. Warn, never retry automatically.
3. Invisible formatting characters are typed, including text-direction ones. Remove the risky ones, keep the zero-width joiner for emoji.
4. Shadow DOM hides the text box from the page's key handlers. Stop key events at the panel and test it.

Cannot be fixed: password boxes in ordinary apps are not recognised, focus can change just after the last check, and speech may go to the browser's maker.
