"""How large Windows says each connected screen is. A TV tells the PC over HDMI, and some tell it wrong."""
import json
import math
import subprocess
import sys

SMALLEST, LARGEST = 15, 120         # inches. Outside this it is not a TV, or not the truth
ASK = ("Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBasicDisplayParams | "
       "Select-Object MaxHorizontalImageSize,MaxVerticalImageSize | ConvertTo-Json -Compress")


def plausible(wide, high):
    """The diagonal in inches for a size in cm, or None if it cannot be right.

    Some TVs send 16 x 9 (the shape, not the size) or 160 x 90. The first is far too small. The second is a
    possible 72 inches, so the owner is always asked."""
    if type(wide) not in (int, float) or type(high) not in (int, float) or wide <= 0 or high <= 0 or not 1.6 <= wide / high <= 2:
        return None
    inch = math.hypot(wide, high) / 2.54
    return round(inch, 1) if SMALLEST <= inch <= LARGEST else None


def reported(run=subprocess.run, platform=sys.platform):
    """Possible sizes in inches, largest first. Always a suggestion."""
    if not platform.startswith("win"):
        return []
    try:
        got = json.loads(run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ASK], capture_output=True,
                             timeout=10, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    rows = got if type(got) is list else [got]
    sizes = {plausible(r.get("MaxHorizontalImageSize"), r.get("MaxVerticalImageSize")) for r in rows if type(r) is dict}
    return sorted(sizes - {None}, reverse=True)
