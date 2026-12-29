---
name: update-windows-pc
description: Update the copy of Splice XR that is running on the owner's Windows PC to a test version from GitHub. Use when the owner says "push it to my PC", "update it" or "let me test".
---

# Update Splice XR on the Windows PC

**Status:** written from reading the code. The command below and the automatic restart have not been confirmed on a real Windows PC. Correct this line once they have.

## What to know

- A cloud chat cannot reach the PC by itself. It needs either a connected folder or one paste by the owner.
- Splice XR restarts itself about 3 seconds after its own `.py` files change and still parse (`wait_for_update` in `senders/phone.py`). It can stay open during an update.
- It does not restart itself when run as administrator. The owner then closes it and starts it again.
- A change to `senders/room/` alone does not restart it. The phone page shows **Update ready**, or needs a reload.
- The automatic restart does not install Python packages. If `senders/requirements.txt` or `get_hands.py` changed, the owner must run `start-phone.bat` again.
- The owner types `control` on the PC. Never answer that for them, because it lets the phone work the mouse.

## Steps

1. Run the checks that fit the change, push the version to a test branch, and note its full commit hash. Do not use `main` for this.
2. See whether the PC is connected (in Claude, `list_computer_folders`). The owner shares a folder in the Claude desktop app under **Settings > Claude Code > Remote Control**. The top level of Documents and the home folder are refused, so it must be the Splice XR folder itself.
3. If it is connected, ask to use the folder, then run the command below there.
4. If not, give the owner the command to paste into PowerShell, with the hash filled in.
5. Ask the owner to reload the page on the phone. Say what is new, what to try and what has not been tested.

## Command

It finds the running copy, backs it up to the home folder without `.venv`, then copies `senders` and `sim` over it. It deletes nothing. Files that only exist on the PC stay, but edits made on the PC to files in the repository are replaced and remain only in the backup.

Replace `FULL_COMMIT_HASH` first.

```powershell
$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'phone\.py' -and $_.ExecutablePath -like '*\.venv\Scripts\python.exe' } | Select-Object -First 1
if (-not $p) { Write-Host "Couldn't find the running Splice XR. Nothing was changed." } else {
  $s = Split-Path (Split-Path (Split-Path $p.ExecutablePath)); $root = Split-Path $s
  $t = "$env:TEMP\splice-" + (Get-Date -Format yyyyMMddHHmmss); $b = "$HOME\SpliceXR-backup-" + (Get-Date -Format yyyyMMddHHmmss)
  $v = "FULL_COMMIT_HASH"
  try {
    $ErrorActionPreference = "Stop"
    Invoke-WebRequest "https://github.com/calaxerGIT/SpliceXR/archive/$v.zip" -OutFile "$t.zip" -UseBasicParsing
    Expand-Archive "$t.zip" $t
    robocopy $s "$b\senders" /E /XD .venv /NFL /NDL /NJH /NJS | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Backup failed" }
    if (Test-Path "$root\sim") { robocopy "$root\sim" "$b\sim" /E /NFL /NDL /NJH /NJS | Out-Null; if ($LASTEXITCODE -ge 8) { throw "Backup failed" } }
    foreach ($f in "senders","sim") { robocopy "$t\SpliceXR-$v\$f" "$root\$f" /E /NFL /NDL /NJH /NJS | Out-Null; if ($LASTEXITCODE -ge 8) { throw "Copying $f failed" } }
    Write-Host "Updated $root. Backup: $b"
  } catch { Write-Host "Stopped: $_" } finally { $ErrorActionPreference = "Continue" }
}
```

## Going back

Close Splice XR, copy `senders` and `sim` from the `SpliceXR-backup-...` folder over the installed ones, then run `start-phone.bat`.
