# Typing and dictation

Guide and rules for its route: `docs/typing.md`. Checked with fake Windows calls and simulated pages only. Not yet used on a real PC or iPhone.

Keep:
- Off by default. Own permission on the PC each session, separate from the mouse.
- Only into the window the owner picked. Refuse if another is in front.
- Text never presses Enter. Eight fixed keys, 2,000 characters.
- Refuse administrator windows, lock screen and security prompts.
- Never log, store or mirror text to friends.
- Its route needs the same checks as `/mouse` in `senders/phone.py`.

- The PC forgets the chosen window when the panel closes, and 10 seconds after the panel's last check.
- Each request to type has a rising number. A repeated or late one types nothing. Never retry automatically.
- The question on the PC never holds up sharing, and an update or restart switches typing off again.

Cannot be fixed: password boxes in ordinary apps are not recognised, focus can change just after the last check, and speech may go to the browser's maker.
