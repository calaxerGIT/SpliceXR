# One Moonlight panel on Android XR

This debug experiment adds a second launcher entry to the Splice XR APK. **Splice XR · Stream test** opens one movable, resizable panel in the private :moonlight process. The regular launcher still opens the normal five-panel workspace. An embedded slot in that workspace, multiple Moonlight sessions, input, audio playback on XR and automatic reconnect are outside this first test.

Use a trusted LAN or private Tailscale address. The PC needs a running compatible host such as Sunshine or Vibepollo with the default ports and an application named Desktop. Finish existing streaming sessions first. Do not expose ports to the internet. Initial host discovery and pairing use Moonlight's host-specific HTTP bootstrap. The debug build allows this for one additional private IPv4 address. The chosen host address is visible in the APK. Keep that build private.

## Build and run

Use the Android SDK and JDK from the main project, Python 3.9+ and curl. Replace the example address with the PC's private IPv4 address in both commands. The emulator's host alias only works for the machine running that emulator, and UDP routing still needs testing.

```sh
python moonlight/prepare.py 10.0.2.2
./gradlew :app:assembleDebug -PmoonHost=10.0.2.2
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n dev.five/.MoonTest
```

1. Check the address shown in the panel. Tap Connect and enter the displayed PIN in your own host's pairing UI. An existing iPhone pairing does not carry over. No multicast discovery is involved.
2. Confirm that Desktop starts and a moving picture appears. The requested profile is H.264 at 1280 × 720, 30 fps, 5 Mbps. The overlay counts decoder output frames. It does not measure glass-to-glass latency.
3. Move and resize the panel. Verify the host pointer stays put when touching video and that a keyboard produces no host input. Run `adb shell pidof dev.five:moonlight` to verify process separation.
4. Leave the test to stop the client. A host session may still be active. End it on the PC before reconnecting. Try loss of connectivity during startup and playback. Reopen the test to retry. If the host certificate changes, reset pairing through the host and clear Splice XR app data only if you accept losing the saved layout and relay configuration.

Omit the Gradle property to return to the usual build. No migration is needed. The setup script stores generated sources, native libraries, the address and upstream downloads under ignored paths. Do not commit them.

Both builds, with and without the Gradle property, succeed on Linux, and `.github/workflows/android.yml` repeats them. Nobody has run this on a headset or connected it to a real host yet.

## Source and review

[Moonlight Android v12.2](https://github.com/moonlight-stream/moonlight-android/tree/b48494cb96bff23d8886c4775cc4f39a1075495d) supplies the pairing and connection code. The script checks SHA-256 for the source archive and matching non-root release APK. It extracts only the arm64-v8a and x86_64 Moonlight core libraries from the APK. It selects Java networking and crypto sources, excludes mDNS and disables verbose request logging and the path that would quit another host application. See the [upstream license](https://github.com/moonlight-stream/moonlight-android/blob/v12.2/LICENSE.txt) and upstream build instructions before distributing binaries. This repository change publishes integration source only.

The native client has process-wide connection state. The test deliberately owns one connection. Validate pairing, video output, host session cleanup, thermal behavior and VPN transport on real equipment before integrating with the workspace. The test panel does not participate in the phone app preview scheduler.

## Reading the overlay

Each second the panel reports decoder output rate and mean time from input queue submission to output dequeue (monotonic PTS, including thread scheduling). A stalled decoder shows zero fps and no delay sample. Session totals separate gaps in incoming picture numbers from pictures refused locally. Gaps can include recovery skips. Neither counter detects losses before the first or after the last picture, silent codec losses or compositor drops. These are client measurements only.

Run the synthetic counter check from the repository root with a JDK:

```
javac -d /tmp/moon-check moonlight/src/main/java/dev/splice/moon/DecodeStats.java tests/DecodeStatsCheck.java
java -cp /tmp/moon-check dev.splice.moon.DecodeStatsCheck
```
