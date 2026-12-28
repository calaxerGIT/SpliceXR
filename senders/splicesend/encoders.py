"""Find out which video encoders really work here by encoding a second of test video."""
import re
import shutil
import subprocess
import time

CANDIDATES = [
    ("H.264", "NVIDIA", "h264_nvenc"), ("H.264", "Intel", "h264_qsv"), ("H.264", "AMD", "h264_amf"),
    ("H.264", "Windows MF", "h264_mf"), ("H.264", "Linux VA-API", "h264_vaapi"), ("H.264", "software", "libx264"),
    ("H.265", "NVIDIA", "hevc_nvenc"), ("H.265", "Intel", "hevc_qsv"), ("H.265", "AMD", "hevc_amf"),
    ("H.265", "Windows MF", "hevc_mf"), ("H.265", "Linux VA-API", "hevc_vaapi"), ("H.265", "software", "libx265"),
    ("AV1", "NVIDIA", "av1_nvenc"), ("AV1", "Intel", "av1_qsv"), ("AV1", "AMD", "av1_amf"),
    ("AV1", "Windows MF", "av1_mf"), ("AV1", "Linux VA-API", "av1_vaapi"), ("AV1", "software", "libsvtav1"),
]


def probe(ffmpeg=None, seconds=1, size="1920x1080", candidates=CANDIDATES):
    """Yield (codec, maker, encoder, fps or None, note). fps includes process start."""
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg was not found on PATH")
    listing = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    built = set(re.findall(r"^ [V.][A-Z.]{5} (\S+)", listing, re.M))
    for codec, maker, name in candidates:
        if name not in built:
            yield codec, maker, name, None, "not in this ffmpeg build"
            continue
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin"]
        if name.endswith("_vaapi"):
            cmd += ["-vaapi_device", "/dev/dri/renderD128"]
        cmd += ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=60:duration={seconds}"]
        cmd += ["-vf", "format=nv12,hwupload" if name.endswith("_vaapi") else
                "format=yuv420p" if name.startswith("lib") else "format=nv12"]
        cmd += ["-c:v", name]
        cmd += {"libx264": ["-preset", "ultrafast"], "libx265": ["-preset", "ultrafast"],
                "libsvtav1": ["-preset", "12"]}.get(name, [])
        # Media Foundation silently falls back to software unless hardware is demanded.
        cmd += ["-hw_encoding", "1"] if name.endswith("_mf") else []
        began = time.monotonic()
        try:
            r = subprocess.run(cmd + ["-f", "null", "-"], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            yield codec, maker, name, None, "timed out"
            continue
        if r.returncode:
            yield codec, maker, name, None, (r.stderr.strip().splitlines() or ["failed"])[0][:90]
        else:
            yield codec, maker, name, 60*seconds/(time.monotonic()-began), "works"
