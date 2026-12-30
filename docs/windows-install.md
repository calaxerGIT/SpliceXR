# Per-user Windows sender

Install Git for Windows and a stable per-user Python 3.10+ with pip.
From a trusted published checkout run in PowerShell

    py -3 windows_install.py install

Review the full commit and type yes. This downloads the committed version,
dependencies and hand assets into LocalAppData/SpliceXR. Uncommitted edits
are excluded. Start Splice XR from the Start menu. Existing Tailscale
and sender login requirements still apply. Close the sender before changes.
Run one command at a time from outside the installation directory.

    $tool = "$env:LOCALAPPDATA\SpliceXR\windows_install.py"
    py -3 $tool update FULL_TRUSTED_40_CHARACTER_COMMIT
    py -3 $tool undo
    py -3 $tool uninstall

Use only commits you trust to execute. The prompt displays both versions.
The manager probes the local view-only confirmation screen without granting
access. A failed probe leaves the previous version active. Undo switches
between the last two releases. The remembered control choice follows the
active version. This base uses external Tailscale identity and ephemeral
session tokens. No persistent TV pairings exist here. Uninstall removes the
managed folder and shortcut. Python, Git and Tailscale stay installed.
