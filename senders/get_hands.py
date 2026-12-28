"""Download the hand-tracking files for the phone page (about 24 MB) into room/hands.

They are Google MediaPipe Tasks Vision 1.4.0 and its hand model, both Apache 2.0. Every file is
checked against a fixed SHA-256, and nothing is kept if one does not match. Without these files the
page works, but 'Use my hands' does not.
"""
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

PACKAGE = "https://registry.npmjs.org/@mediapipe/tasks-vision/-/tasks-vision-1.4.0.tgz"
MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
FACE = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
FACE_HASH = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
FILES = {   # name here: (name in the package, SHA-256)
    "vision.js": ("vision_bundle.mjs", "9d31dda2c40280ac6de56590b7a41a90f1d20587020107c7fa8d5299fa70cb8a"),
    "vision_wasm_internal.js": ("wasm/vision_wasm_internal.js", "6923fb81cd329cc178bf6431810b075a5318ed82d4727ed0c14b99b4657159bb"),
    "vision_wasm_internal.wasm": ("wasm/vision_wasm_internal.wasm", "f576c8eb51efd419e700b13c5802cfb9df1d150e1ada442a73eb1194bb2683e3"),
    "LICENSE.txt": ("LICENSE", "8707eef0533987efc5b155d64761eeb6e20793f50b9bd1a68dad1cf4719d0ed8"),
    "NOTICE.txt": ("NOTICE", "cf26ceb88981e82bc120ab362d25dffae7b68662b506ca8629c4635c607bade3"),
    "hand_landmarker.bin": (None, "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"),
}


def fetch(url):
    print("Downloading", url)
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def main(folder=Path(__file__).resolve().parent / "room" / "hands"):
    have = {n for n, (_, want) in FILES.items()
            if (folder / n).exists() and hashlib.sha256((folder / n).read_bytes()).hexdigest() == want}
    if len(have) == len(FILES):
        print("The hand-tracking files are already here.")
        return 0
    package = tarfile.open(fileobj=io.BytesIO(fetch(PACKAGE)))
    ready = {}
    for name, (inside, want) in FILES.items():
        data = fetch(MODEL) if inside is None else package.extractfile("package/" + inside).read()
        if name == "vision.js":   # without the pointer to a source map that is not shipped
            data = data.split(b"\n//# sourceMappingURL=")[0] + b"\n"
        if hashlib.sha256(data).hexdigest() != want:
            print(f"{name} is not the expected file. Nothing was saved.", file=sys.stderr)
            return 1
        ready[name] = data
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in ready.items():
        (folder / name).write_bytes(data)
    print("Done:", folder)
    return 0


if __name__ == "__main__":
    result = main()
    if not result and "--face" in sys.argv:
        target = Path(__file__).resolve().parent / "room/hands/face_landmarker.task"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != FACE_HASH:
            data = fetch(FACE)
            if hashlib.sha256(data).hexdigest() != FACE_HASH:
                sys.exit("Unexpected face model. Hands remain available.")
            target.write_bytes(data)
    sys.exit(result)
