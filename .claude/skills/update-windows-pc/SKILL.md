---
name: update-windows-pc
description: Update Splice XR on the owner's Windows PC to a test version. Use for "push it to my PC", "update it" or "let me test".
---

Not yet confirmed on a real Windows PC. Correct this line once it is.

1. Test the change, push it to a test branch (not `main`) and note the full commit hash.
2. Put the hash in place of `FULL_COMMIT_HASH` in [update.ps1](update.ps1). It backs up the running copy, then copies `senders` and `sim` over it. Edits made on the PC to those files remain only in the backup.
3. If the PC is connected (`list_computer_folders`), ask to use the folder and run it there. Otherwise give the owner the script to paste into PowerShell.
4. Ask the owner to reload the phone page. Say what to try and what is untested.

Facts:
- Sharing a folder: Claude desktop app, Settings > Claude Code > Remote Control. Documents itself and the home folder are refused; share the Splice XR folder.
- Splice XR restarts itself about 3 s after its `.py` files change, but not when run as administrator. Changes to `senders/room/` need only a page reload.
- If `requirements.txt` or `get_hands.py` changed, the owner runs `start-phone.bat` again.
- Only the owner types `control` on the PC: it lets the phone work the mouse.
- Undo: close Splice XR, copy `senders` and `sim` back from `SpliceXR-backup-...` in the home folder, run `start-phone.bat`.
