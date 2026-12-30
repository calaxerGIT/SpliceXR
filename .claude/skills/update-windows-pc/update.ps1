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
