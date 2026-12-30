"""Preview and optionally write a local, allowlisted sender diagnostic."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile


SCREEN = re.compile(
    r"screen [0-9]+: taken [0-9.]+/s in ([0-9]{1,6}) ms, made [0-9.]+/s in "
    r"([0-9]{1,6}) ms, sent [0-9.]+/s, JPEG during grab [0-9]+%(?:, WGC [0-9.]+/s)?")
PHONE = re.compile(
    r"phone: drew [0-9.]+/s, reply ([0-9]{1,6}) ms, load ([0-9]{1,6}) ms(?:, smaller pictures)?")


def build(sender):
    # Same build identifier as phone.build_of, without importing device modules.
    files = sorted([*sender.glob("*.py"), *(sender / "splicesend").glob("*.py"),
                    *(sender.parent / "sim").glob("*.py")])
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.name.encode() + b"\0" + file.read_bytes() + b"\0")
    return digest.hexdigest()[:12] if files else None


def recent(file):
    if not file.is_file():
        return
    with file.open("rb") as stream:
        offset = max(0, stream.seek(0, 2) - 65536)
        stream.seek(offset)
        if offset:
            stream.readline()
        for line in stream.read().decode("utf8", errors="replace").splitlines()[-200:]:
            if re.match(r"^[0-9]{2}:[0-9]{2}:[0-9]{2} ", line):
                yield line[9:]


def collect(sender):
    errors = Counter()
    for line in recent(sender / "mouse-log.txt"):
        for kind in ("failed", "refused", "bad request"):
            if line.startswith(kind + ": "):
                errors[kind] += 1
                break
        else:
            if "BLOCKED," in line:
                errors["blocked"] += 1
            elif "NOT accepted by Windows" in line:
                errors["input rejected"] += 1
            elif "NOT done:" in line:
                errors["window action failed"] += 1
    timings = []
    for line in recent(sender / "speed-log.txt"):
        for pattern, fields in ((SCREEN, ("capture", "encode")), (PHONE, ("reply", "load"))):
            match = pattern.fullmatch(line)
            if match:
                timings.append(dict(zip(fields, map(int, match.groups()))))
    pref = sender / "remembered.txt"
    saved = pref.read_bytes().split() if pref.is_file() else []       # "control clipboard sound", as phone.remembered reads it
    control = saved[:1] == [b"control"]
    return {"version": build(sender), "python": list(sys.version_info[:3]),
            "settings": {"remember_control": control, "remember_clipboard": control and b"clipboard" in saved,
                         "remember_sound": control and b"sound" in saved},
            "recent_error_counts": errors, "recent_timings_ms": timings[-10:]}


def save(sender, destination):
    payload = json.dumps(collect(sender), indent=2, sort_keys=True)
    print("report.json")
    print(payload)
    if input("Save this local zip? Type yes > ").strip() != "yes":
        return
    with zipfile.ZipFile(destination, "x") as archive:
        archive.writestr(zipfile.ZipInfo("report.json"), payload)
    print("Saved splice-report.zip in the current directory.")


if __name__ == "__main__":
    try:
        save(Path(__file__).resolve().parent / "senders", Path("splice-report.zip"))
    except FileExistsError:
        sys.exit("Report already exists. Move it before saving another.")
    except (EOFError, OSError):
        sys.exit("Report cancelled or unavailable.")
