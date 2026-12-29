**NOT FOR USE until the pairing has had an independent security review.**

# TV mode

A TV shows the PC's screens, a phone on a stand is the camera, and the PC does the work in between. It is off unless `start-phone.bat` is started with `--tv` or `--tv-network`. None of it has been tried on a real TV, iPhone or Windows PC yet.

```
phone camera -> /camera page -> Tailscale Serve -> phone.py (8767) -> tvroom.py -> mouse.py -> Windows
                                                                         |
                        this PC, or a TV on HDMI <- 127.0.0.1:8770 <-----+-----> home network :8769 -> paired TV
```

| File | Purpose |
| --- | --- |
| `splicesend/tv.py` | Pairing and the three doors: this PC, the home network, the owner's phone |
| `splicesend/tvroom.py` | What is on the TV, what a hand points at, and what a pinch does |
| `splicesend/tvsize.py` | How large Windows says the TV is. Always a suggestion |
| `room/tv.html` | The TV's page. It only draws, and is written for older TV browsers |
| `room/tv-pair.html`, `room/tv-approve.html` | The code on the TV, and the page on the PC where it is typed |

The camera page, how the phone is placed and how the TV is measured are in [tv-camera.md](tv-camera.md).

## Start

- `start-phone.bat --tv`: the view on this PC only. Nothing is opened to the network.
- `start-phone.bat --tv-network`: the same, and paired TVs on the home network can look.

Choose **control**. With **share** the TV shows the screens, but the camera cannot be used.

**TV on an HDMI cable.** Open `http://127.0.0.1:8770/` on the PC, choose **Open the TV view**, move it to the TV and press F11. No pairing is needed, and nothing leaves the PC. The TV is then also a monitor of the PC, so it can appear inside its own picture. Close that screen with its ✕.

**TV on the home network.**

1. Windows asks once whether Python may be reached from the network. Allow **private networks** only, never public ones. If Windows calls your home network public, Splice XR does not open the TV page at all: change it in Windows' network settings.
2. In the TV's browser, open the address that Splice XR prints (port 8769). The TV shows a code of six digits.
3. On the PC, open `http://127.0.0.1:8770/` and type it. Only type a code you can see on your own TV.
4. Press OK on the remote for full screen.

**Remove a TV:** on the same PC page, **Remove**. It stops at once and stays out after a restart.

## On the TV

Pinch a screen to open it, hold and move to place it elsewhere, and pinch ✕ to close it. Closed screens wait in the bottom row. On an opened PC screen a pinch clicks, a held pinch right-clicks when the ring is full, a moving pinch drags, and both hands scroll. A hand must be seen open before its pinch counts. A lost hand or phone lets go of the mouse button within about half a second.

**Hide everything** works from the phone page, the camera page and the PC page. The TV drops its pictures and stays dark after a restart, until you show them again. From the phone's room page it can take about two seconds. If the TV has not heard from the PC for three seconds, it also drops the pictures.

## The iPhone's screen

Splice XR contains no AirPlay receiver and never installs or starts one. If you have one of your own open on a shared monitor (5KPlayer, AirServer, LonelyScreen, Reflector, LetsView, X-Mirage, UxPlay, ApowerMirror or AirDroid Cast), the bottom row offers **Show iPhone**. Its window gets a screen of its own through the pull-out feature, cropped to the phone.

- On the TV it can only be watched, never clicked. The phone page treats it like any other window.
- Protected video, for example from streaming apps, may be black.
- The iPhone that is the camera cannot be used for other apps at the same time.
- Receivers are recognised by their program's name. A new or renamed one is not offered. A sideways phone is shown with its whole window.

## Who may do what

- **The PC page** opens on the PC only. Codes are approved and TVs removed there, and nowhere else.
- **A paired TV can only look.** Nothing on its door moves the mouse, starts a program, approves a TV or changes what is shown. It gets only the screens that are on the TV at that moment.
- **Before pairing** a device gets the pairing page and nothing else.
- **The camera** needs everything that the phone's mouse needs: your Tailscale login, the right origin, the page's token, and **control** chosen on the PC.
- A code lasts two minutes and works once. Five wrong ones spend every code on show and pause for a minute. At most four TVs are let in, each for 30 days and only from the address it had. If the router gives it a new address, pair again.
- The network door is bound to the PC's one private address, and answers only its own /24. Tailscale and public addresses are refused, and so are other host names and requests from other web pages.
- `senders/tvs.json` holds a hash of each TV's key, its address and an end date. A broken file lets nobody in.

### What is not encrypted

**Everything between the PC and a TV on the home network travels as plain HTTP:** the pictures of your screens, the pairing code and the TV's key. Somebody on the same network who can listen in, for example with the Wi-Fi password, can see your screens. If they also take over the TV's address, they can use its key and look by themselves. Somebody who can change the traffic can show their own code on your TV, so that you let their device in. They still cannot control the PC. Check the address in the list after connecting, use only a home network you trust, or use the HDMI cable. The phone's side stays encrypted by Tailscale.

## Limits

- Devices on the network can keep the few places for new codes occupied, so that a new TV has to wait. They cannot get in that way, and TVs already paired keep working.
- A VPN with a private address can look like a home network. Check the printed address before you type a code.
- Another program or user on this PC can open the PC page, as with the other local pages.
- The pictures are JPEGs, at most about 12 a second for an opened screen and 2 for the others.
- A TV may start its screen saver, and the TV's browser may not keep its cookies. Then it has to be paired again.

## Checks

From `senders`: `PYTHONPATH=.:tests python -m unittest test_tv`, and `PYTHONPATH=. python tools/check_tv.py` with Playwright Chromium (`SHOTS=folder` keeps pictures of the TV). Both use the real pairing, doors, room and mouse logic with stand-ins for Windows, the TV and the camera. To try for real: a Samsung TV's browser, the HDMI view, the Windows Firewall question, the network check, and an AirPlay receiver.
