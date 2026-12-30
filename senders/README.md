# Splice XR desktop senders

Shares up to three Windows monitors and one Linux display with the local Splice XR relay. `python -m splicesend` is **view only**.

The phone starter, `phone.py`, can also let your own phone use a Windows PC's mouse, if you choose that on the PC. See [the phone view guide](../docs/phone-view.md).

Nothing is captured until you name a monitor and type `share`. The phone starter can remember your answers if you type `always`. It asks about the clipboard and the PC's sound separately. There is no autostart, tray icon or background service, and the terminal shows a status line while sharing.

## Set up

Python 3.11 or newer, on the computer whose screen you want to share. From the `senders` folder:

```sh
python -m pip install -r requirements.txt
python -m splicesend list
```

`list` prints an id for each monitor, left to right. It captures nothing.

## Share Windows monitors

1. On the PC, start the relay from the repository root: `python sim/server.py --share` (or `python sim/away.py --share` for remote viewing).
2. In a second terminal, in `senders`, use the ids from `list`:

```sh
python -m splicesend run --map pc1=mon-AAAA --map pc2=mon-BBBB --map pc3=mon-CCCC --save my-screens.json
```

3. Check the summary, then type `share`. Press Ctrl+C to stop. The viewer drops the screens within 1.5 seconds.

Next time: `python -m splicesend run --config my-screens.json`. Do not commit that file.

| Name | Relay slot |
| --- | --- |
| `pc1`, `pc2`, `pc3` | 0, 1, 2 |
| `linux` | 3 |

## Share a Linux computer

Log in with an **X11 (Xorg)** session. Forward the PC's relay port over SSH, then run the sender on Linux:

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@your-pc
python -m splicesend list
python -m splicesend run --map linux=mon-AAAA
```

**Wayland is not supported by this tool.** It refuses to start instead of sending black frames. On Wayland, open http://127.0.0.1:8765/sender through the same forward. That page asks through the desktop's own picker.

The sender only ever connects to 127.0.0.1. There is no option to send to another host.

## Monitor ids

| Id starts with | Based on | Survives |
| --- | --- | --- |
| `mon-` | Windows device path, or EDID on Linux | Rearranging and reordering. On Windows, moving the cable to another port gives a new id |
| `out-` | Linux connector name, when there is no EDID | Rearranging, while the same port is used |
| `pos-` | Size and position only | Nothing. If it moves, sharing stops |

A frame is sent only if the whole monitor layout was the same before and after the capture. Unplugging a monitor stops that screen alone, and it resumes when the monitor returns.

## Options

| Option | Default | Purpose |
| --- | --- | --- |
| `--fps` | 15 | Limit while the picture changes. The 0.5 viewers fetch about this fast at most |
| `--background-fps` | 5 | Limit for the other screens while the relay reports a priority slot |
| `--idle-fps` | 4 | How often a still screen is checked. It is re-sent every half second |
| `--max-edge` | 1280 | Longest side in pixels. The relay accepts no more |
| `--port` | 8765 | Local relay port |
| `--yes` | off | Skip the question, for scripts |

JPEG quality falls from 88 to 42 when delivery is slow, then recovers. Only the newest frame is kept, and nothing older than 0.75 seconds is sent.

`python -m splicesend encoders` tests which H.264, H.265 and AV1 encoders really work on your PC. It needs [ffmpeg](https://ffmpeg.org/download.html) on PATH.

## Tests

From `senders`. The screens are synthetic, and the integration tests use the relay in `../sim`.

```sh
# Linux and macOS
PYTHONPATH=.:tests python -m unittest discover -s tests
# Windows PowerShell
$env:PYTHONPATH=".;tests"; python -m unittest discover -s tests
```

`tests/live_x11.py` captures real pixels from a disposable X server and rearranges its monitors. Never run it on a desktop you are using.

## Limits

* Text is limited by the 1280-pixel relay limit. A 2560-pixel monitor arrives at half its width.
* The mouse pointer is included on Linux and not on Windows.
* Windows capture uses GDI. HDR colours, protected video and some full-screen games may look wrong or black. The lock screen and UAC prompts are not expected to be captured.
* Two senders on one computer cannot take the same slot. Senders on different computers can still collide, because relay 0.5 has no leases.
* No audio.

## Licences of dependencies

[mss](https://github.com/BoboTiG/python-mss) (MIT) captures the screen. [Pillow](https://github.com/python-pillow/Pillow) (MIT-CMU) encodes JPEG. ffmpeg is optional, is run as a separate program and is not included. This code follows the repository's licence, GPLv3.
