# iPhone screen sender: feasibility

Checked against Apple's documentation on 28 December 2026. **Nothing here has been built or run on an iPhone.** Items marked *test* need a real device.

## Answer

A native iPhone sender is feasible on **iOS 27 or later** using ScreenCaptureKit, for viewing only. It needs no special entitlement and no multicast request. It cannot be used to control the iPhone.

It needs a new way into the relay, because the remote gateway refuses uploads today. See [the protocol proposal](../protocol-proposal.md).

## Capture on iOS 27

Apple's [ScreenCaptureKit page](https://developer.apple.com/documentation/screencapturekit) lists iOS 27.0 and says the framework replaces ReplayKit for screen streaming, with no broadcast extension needed. Apple's [iOS sample](https://developer.apple.com/documentation/screencapturekit/capturing-screen-content-on-ios) shows the steps:

1. Configure `SCContentSharingPicker.shared`, add an observer, and call `present()`. The person chooses the whole display.
2. The observer receives an `SCContentFilter`. Create an `SCStream` with it and an `SCStreamConfiguration`.
3. Add an output of type `.screen` and call `startCapture()`.
4. Encode the `CMSampleBuffer` frames with VideoToolbox and send them.

| Project setting | Why |
| --- | --- |
| `NSScreenCaptureUsageDescription` | Apple asks for this explanation of why the app records the screen |
| `UIBackgroundModes` with `screen-capture` | Keeps full-display capture running after leaving the app. Developers report error -3824 without it ([example](https://github.com/smolfroggo/ios-ascii-screenshot/pull/2)) |
| `NSLocalNetworkUsageDescription` | Only if the app connects to a computer on the local network |

App Store Connect reportedly rejected the `screen-capture` value at first, and [a developer cites Apple saying this should now be resolved](https://github.com/milad-alizadeh/argo-universal/issues/3248). *Test* with a TestFlight upload.

## iOS 26 and earlier

A ReplayKit Broadcast Upload Extension can capture the whole screen. Developers consistently report a 50 MB memory limit ([Apple forum](https://developer.apple.com/forums/thread/651367)), and the iOS 27 SDK deprecates it. **Recommendation:** require iOS 27 and skip this path.

## Entitlements

* **Multicast: do not request it.** An Apple engineer states that [unicast does not need the multicast entitlement](https://developer.apple.com/forums/thread/663591). The sender talks to one known address, and pairing can use a QR code instead of discovery.
* **Local network permission** is a prompt the user answers, not an entitlement. Apple's [TN3179](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy) explains it. A sender that only uses the HTTPS gateway should not need it.
* **Persistent content capture** is for VNC apps. This design does not need it.

## Sharing the screen while the iPhone is the hotspot

**I found no Apple statement that says capture and Personal Hotspot can or cannot run together.** Three related facts:

* Capture is local to the phone and an upload over cellular is ordinary app traffic, so there is no documented conflict. This is reasoning, not a test result.
* Apple's own iPhone Mirroring does not work while the hotspot is in use ([report](https://discussions-jp-prz.apple.com/thread/255752749)). It is a different feature with its own Wi-Fi link, so it does not settle the question.
* An Apple engineer [recommends that products not rely on Personal Hotspot](https://developer.apple.com/forums/thread/850570).

Data cost matters more. With the headset on the hotspot, the phone's picture goes up over cellular to the relay and comes back down to the headset, so it is paid for twice. A direct connection from phone to headset over the hotspot's own network would avoid that. *Test* whether the headset can reach an app on the phone there.

## Limits to expect

* The person must pick the screen each time. Unattended or silent capture is not possible, and should not be attempted.
* Capture may pause or stop when the phone locks, and protected video may be black. *Test.*
* Hotspot, 5G, capture and encoding together will use battery and make heat. *Test* for 30 minutes.
* **Control:** iOS gives apps no public way to inject touches into other apps. Slot 4 stays view only.

## First prototype

An app with one Start button, a preview of the encoded result, and a counter for frames, bitrate and temperature state. Run these before adding any network code:

| Test | Passes if |
| --- | --- |
| Capture, then switch to another app for 10 minutes | Frames keep arriving |
| Same, with the headset connected to the hotspot | Frames and the hotspot both continue |
| Lock and unlock the phone | The app reports it and recovers, or asks to start again |
| Move from Wi-Fi to cellular | Capture continues |
| 30 minutes at 15 fps, H.264, 1280 pixels | No serious thermal state |

Building it needs a Mac with Xcode 27 and an iPhone on iOS 27. Signing stays with the project owner. No signing files belong in this repository.
