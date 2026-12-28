# Splice XR 0.6

**For a physical headset or a phone on cellular, read [REMOTE.md](REMOTE.md) first.** This guide covers local preview and emulator use.

Start with the simulator. No glasses, cameras, accounts, or actual screen capture are needed. One Python process creates three monitors from a simulated PC, a Linux display, and a portrait iPhone. One Kotlin activity contains five spatial panels in one Subspace.

For collaboration and the desktop sender contract, see [CONTRIBUTING.md](CONTRIBUTING.md).

## 0.6 stream controls

In the browser, use the toolbar above the screens. In the headset, use the controls in any panel. The settings apply to all five feeds in that viewer.

- **Data saver** caps the selected frame at 512 pixels on the long edge and waits 400 ms after each completed request. Background feeds stay at up to 400 pixels and wait 1.5 seconds. Turn saver off to return to adaptive quality. The current request can finish before the change takes effect.
- **Solo** on Android XR keeps one panel streaming and clears the other four without moving them. Tap **Switch** on a cleared panel to stream it instead, or **Show all** on the selected panel to bring back all five. Changing Solo clears input focus. You can choose a screen while paused and it will wait for Resume. Pending requests may finish, but cleared panels discard their results. Other viewers and sender capture continue.
- **Pause all** clears the displayed images and input focus, then stops requesting frames. **Resume** reconnects without restoring keyboard focus. Click a screen again to type. Pausing one viewer leaves senders and other viewers running. Stop capture at the source to end sharing.
- **Drop** still simulates a single stream outage. An offline or paused client can have a request already in flight.
- **Traffic** shows JPEG body kilobits per second averaged over the last five seconds. The browser also totals MB for the current page. Android displays a rate for each panel. These estimates exclude HTTP overhead, the tunnel, other devices and sender uploads.
- The Android activity suspends polling when stopped. A manual pause survives a network change or background/foreground cycle within the same activity. Settings start fresh when you reopen the app.

To compare traffic, install the browser test dependencies below and run `python sim/measure_saver.py`. It uses a local test gateway and five synthetic sources. Example run with a desktop Chromium viewport and the remote profile:

| Mode | Duration | JPEG bytes |
| --- | ---: | ---: |
| Adaptive | 10 s | 2,455,360 |
| Saver | 10 s | 350,316 |
| Paused | 3 s | 0 |

Image content, network latency and request cadence affect results. This is a local measurement. Physical cellular usage and headset interaction remain unverified.

## Android XR workspaces

Tap the workspace name at the right of any panel header. Choose **Work** for your original layout, **Music** for a wide PC 1 above three smaller monitors, or **Focus** for a centered PC 1 with side panels. These are starting arrangements. Move or resize any panel to save that change on this headset. Reopening the app restores the last workspace.

Switching rebuilds the panels and clears input focus. Solo, pause and saver carry over during a switch. The menu also contains **Drop** for testing a connection. **Back** closes it. The ADB reset below clears all three layouts and returns to Work.

## Adaptive quality and layouts

* Update both the Python relay and APK together. Existing remote profiles and the 0.4 sender protocol still work. PC 1 starts as the priority panel. Select another image to promote it. A teal header or browser star identifies priority. Selecting a real feed clears simulated input focus. Only a selected simulation can receive input.
* The priority image starts at 640 px and can rise to source size after four fast requests under 155 ms. Slow requests above 240 ms reduce quality, and above 450 ms the image is capped at 512 px. Other panels stay at 400 px and refresh less frequently. These are JPEG polling heuristics. They do not estimate available link bandwidth or guarantee a frame rate. Small text on preview panels can be hard to read.
* Android displays request time, FPS, connection mode, dimensions and frame traffic in kbps. In a desktop browser hover over FPS for extra details. Android distinguishes offline feeds, connection failures and access rejection. Rejected requests wait 15 seconds before retry.
* On Android, finishing a move or resize stores panel position, rotation and dimensions locally. Layouts are relative to the app space. They are not anchored to a physical room. Scale with distance is disabled. Restore defaults without erasing the connection profile using the following commands with the headset attached.

```sh
adb shell am force-stop dev.five
adb shell am start -n dev.five/.MainActivity --ez resetLayout true
```

## 1  Run on your computer

Use Python 3.11 or newer. From the repository root, run the following in a terminal. On Windows you can use py instead of python. On macOS or Linux use python3 if necessary.

```sh
python -m pip install -r sim/requirements.txt
python sim/server.py
```

Open [the simulator](http://127.0.0.1:8765/) in a recent desktop Chromium browser. Keep the terminal open. Press Ctrl+C in the terminal to stop. Use only sample text. Each fake display shows its latest typed characters and recent events in memory.

* Click a screen. The selected panel gets a mint outline and a white click marker. Type, backspace, then scroll over that panel. Wheel events over other panels are ignored.
* Switch to Linux and type another word. The PC history should stay unchanged. A focus event and click are logged on every selection.
* Drag the header or pull the lower right corner. Reload to reset layout. The desktop preview is flat and has no optical calibration.
* Press **Drop** on the selected panel. It stops for two seconds, retries independently and returns. Click again to resume input. The other four images should keep moving.
* Use just one viewer for input at a time. The server has one focus owner across clients. A competing selection revokes the previous token.

## 2  Run on the Android XR emulator

1. Leave the Python process running on the same host as Android Studio. Close the browser viewer to avoid competing focus.
2. Use a current Android Studio with the Android XR Emulator, SDK Platform 37.0, Build Tools 37.0.0 and a JDK 21 Gradle runtime. Open the project directory containing settings.gradle.kts. Sync Gradle. Dependencies download on first use.
3. In Device Manager create an immersive XR glasses or headset virtual device using an Android XR system image. Start it, choose the app run configuration and press Run. Alternatively, with one running XR emulator, build and install the debug APK from the repository root using the commands below.
4. In Full Space look for two rows of monitors and the iPhone on the right. Use system handles to move and resize each panel. Click inside the image, then try physical keyboard input and the mouse wheel. Use Drop on a panel's header to test reconnection. Keyboard support covers printable ASCII and backspace. XR gestures, keyboard focus across XR windows and mouse forwarding need emulator validation.

```sh
./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n dev.five/.MainActivity
```

If an existing install uses another debug certificate, use the same build source or uninstall that test copy before switching. Build from source with ./gradlew :app:assembleDebug or gradlew.bat :app:assembleDebug. Output goes under app/build/outputs/apk/debug.

If all feeds say Retrying, check the host viewer first. The emulator profile uses the Android emulator host alias 10.0.2.2 on port 8765. The relay binds to IPv4 loopback. If using a VM or WSL, run Python on the emulator host OS. Local test HTTP is restricted to loopback and the emulator host alias. The remote profile uses HTTPS.

## 3  Automated checks

```sh
cd sim
python -m pip install -r requirements.txt playwright
python -m playwright install chromium
python -m unittest -v
```

Tests start a temporary server on a free port. Optionally set CHROME to a Chromium executable. The suite checks all target pairs, rejected stale tokens after returning to the same panel, browser input and stream recovery, and a synthetic capture track replacing only Linux. These are simulator and browser tests. They do not exercise the Android UI.

## 4  Replace one feed at a time

Stop the simulator, then run from the project root with the optional sender enabled.

```sh
python sim/server.py --share
```

Open [the sender](http://127.0.0.1:8765/sender) on the host. Select PC 1, press Start sharing and choose a non-sensitive window or monitor in the browser picker. Open the viewer separately. Avoid sharing the viewer itself. Allow one sender tab per destination. Add PC 2 and PC 3 separately. After 1.5 seconds without a new upload the slot goes offline. Restart the relay to restore simulation. Browser background throttling can cause temporary outages.

For Linux on a second computer, if the PC already accepts trusted SSH logins, forward the relay over your Wi-Fi connection from Linux using the following command, replacing the account and hostname. Open the same localhost sender URL on Linux and choose Linux.

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@your-pc
```

For the iPhone, the fifth source is simulated. If you already mirror the phone into a desktop window, share that window as the fifth source. There is no native iPhone sender or iOS control implementation.

Sharing is **view only**. The relay refuses focus and input for live desktop feeds. No OS input injection is installed. Any process with access to the loopback port can see the shared frames. Use trusted machines only, stop when finished and leave the relay off the LAN. No audio is captured. A full remote desktop build still needs authenticated per-device transport, explicit pairing, a separate input backend per OS and multi-monitor coordinate mapping. Evaluate an existing remote desktop protocol for that phase before adding custom control.

## What the numbers mean

Each panel independently pulls the next JPEG after a short pause. Both clients retain the last image for a live HTTP 304 response and show Static. The browser counts decoded frames, including repeated shared frames. Android counts changes in frame timestamps. Delay measures request start to decode on the viewer clock, excluding prior sender capture and display scanout. It is not motion-to-photon latency.

The synthetic desktops are 768 × 432 and the phone is 360 × 704. Sharing limits the long edge to 1280 pixels. This deliberately low-rate JPEG prototype cannot predict five simultaneous high-resolution video decoders, sustained heat, field of view, Wi-Fi congestion or Aura text clarity. Test with real hardware before a purchase decision.

## Implementation and references

* sim/server.py owns frames, input routing and the drop timer. GET /frame/0 through /frame/4 returns JPEG or HTTP 503. POST /input accepts JSON with id, kind, value and token. Focus returns a fresh token. Other input requires the current id and token. Invalid focus returns 409. Drop is a test command.
* sim/index.html and sim/sender.html are dependency-free browser clients. app/src/main/java/dev/five/MainActivity.kt builds five spatial panels with independent fetch loops, a shared selection and a serial input queue.
* [Compose XR releases](https://developer.android.com/jetpack/androidx/releases/xr-compose) and [XR setup](https://developer.android.com/develop/xr/jetpack-xr-sdk/set-up-sdk). The project pins Compose XR 1.0.0-rc02, SceneCore 1.0.1 and XR Runtime 1.0.0.
* [Google spatial panels codelab](https://developer.android.com/codelabs/xr-fundamentals-part-1) and [XR emulator guide](https://developer.android.com/develop/xr/jetpack-xr-sdk/run/emulator/xr-headsets-glasses).
* [Browser display capture](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getDisplayMedia).

## 0.5 validation

All eleven original local Python and browser tests passed, including a synthetic live source promoted without delivering keystrokes, and browser offline recovery across five screens. The APK assembled and its signature verified. On the JVM, tests/PolicyCheck.kt exercised the placement format, fallback defaults and rate adjustments. tests/RelayCheck.kt verified request routing and fetched all five local feeds. With Kotlin CLI installed, compile Policy.kt and Relay.kt alongside tests/*.kt, start the simulator on port 8765 and run PolicyCheckKt and RelayCheckKt.

Run python sim/benchmark.py to compare JPEG body sizes. One sample of five simulated frames measured 147,630 bytes at original size and 54,230 bytes with PC 1 at full size and four previews. Results vary with image content. This excludes network overhead and refresh cadence. Hardware performance, actual XR layout restoration and gesture handling remain untested.

## Inspect video decoders on an XR device

With the debug APK installed and one authorized ADB device connected, run the commands below. The first command stops the current viewer. The second launches it with a one-time request to read Android codec metadata.

```sh
adb shell am force-stop dev.five
adb shell am start -n dev.five/.MainActivity --ez reportDecoders true
adb logcat -T 100 -s SpliceDecoders:I
```

Look for the most recent report ending in `Report complete`. Press Ctrl+C to leave logcat. The report stays in device logs. It includes regular non-alias AVC, HEVC and AV1 decoder names, hardware acceleration flags, maximum instance estimates and performance points. Unreported points and an explicit lack of guaranteed points have separate labels.

Android describes [maximum instances](https://developer.android.com/reference/android/media/MediaCodecInfo.CodecCapabilities#getMaxSupportedInstances()) as an upper bound. [Performance points](https://developer.android.com/reference/android/media/MediaCodecInfo.VideoCapabilities#getSupportedPerformancePoints()) describe single-codec operation. Test five actual streams before drawing conclusions about concurrent resolution, frame rate or heat. The 0.6 viewer still uses JPEGs.
