# Window capture comparison

This is an isolated experiment based on claude/live f84d873. It makes no changes to
the running sender, its package environment, scheduling, or the phone page.

## Setup for Claude

Use the draft branch in a separate checkout. From its repository root in PowerShell
with standard x64 Python 3.13 and Tk, create a fresh environment for the benchmark only.
If the destination already exists use a new directory. No administrator rights are needed.

```powershell
py -3.13 -m venv .venv-capture
.\.venv-capture\Scripts\python.exe -m pip install --only-binary=:all: --no-deps windows-capture==2.0.1 numpy==2.2.6 opencv-python==4.12.0.88
.\.venv-capture\Scripts\python.exe -m pip check
```

The approximate compressed x64 wheel sizes are 229.1 kB for
[windows-capture](https://pypi.org/project/windows-capture/2.0.1/#files),
12.6 MB for [NumPy](https://pypi.org/project/numpy/2.2.6/#files) and
39.0 MB for [OpenCV](https://pypi.org/project/opencv-python/4.12.0.88/#files).
Installed sizes will be larger. Do not add these to sender requirements.

## Run after setup

```powershell
.\.venv-capture\Scripts\python.exe tests\capture_bench.py
```

Keep the moving test card open and unminimized for about 15 seconds. The first
pass uses PrintWindow, the second uses Windows Graphics Capture (WGC). A border
can appear during WGC. Each pass warms up for one second and samples for six.
For a second comparison, cover the card with an opaque window during both
passes without minimizing the card. Closing the card cancels the test.

The only capture target is the test card's own HWND and process. No video is
saved or transmitted. The test prints one JSON summary per method. If WGC
fails it reports a failure instead of substituting a PrintWindow measurement.
The separate auto mode can fall back to PrintWindow on that same eligible window.

* Compare **unique_fps** (new pictures per second) against **source_fps** (the
  number of test card updates submitted per second, targeting 60).
* **age_ms_p50** and **age_ms_p95** measure milliseconds from submitting a
  numbered card update until the captured bytes are available. Lower is better.
* **gap_ms_p95** shows longer gaps between new pictures. **read_ms_p50** and
  **read_ms_p95** include waiting for WGC callbacks or the PrintWindow call.
  A WGC read can include idle time between updates.
* **unseen** includes any updates combined by Tk or Windows and sampling boundary
  effects. **repeats** counts duplicate IDs. **invalid_or_boundary** counts
  undecodable or out-of-period IDs. Large values warrant checking the card.
  A null percentile means too few samples.

Compare runs at similar source rates. The card is a synthetic Tk window. Its
results cannot establish performance in a specific GPU-rendered app, network
delay or displayed phone FPS. Only the two result lines are needed for review.
