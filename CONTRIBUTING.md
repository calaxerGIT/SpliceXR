# Splice XR development

Use GitHub branches and pull requests for code. Keep private coordination, personal data, tokens, network details, device profiles, signing material and captured screens out of commits, issues and pull requests.

## Parallel work

- Start each change from the latest main. Use codex/ branches for the Android XR application, browser, simulator, gateway and integration tests.
- Use claude/ branches for Windows and Linux capture under senders/ and iOS research under docs/ios/. New sender code should be independent of the Android build.
- Review interface changes together before merging. Include the exact test commands, results, untested devices and any required migration in each pull request. Preserve existing work when resolving conflicts.
- The Splice XR name replaces Five XR in user-facing text. Keep dev.five and existing HTTP headers compatible with installed clients.

## Desktop sender contract

Start the local relay with `python sim/server.py --share`. Use one sender per slot. Real feeds are view-only in the relay, which injects no operating system input. The separate phone starter can control the mouse when the PC's owner allows it. See docs/phone-view.md.

| Slot | Source |
| --- | --- |
| 0, 1, 2 | Windows monitors |
| 3 | Linux display |
| 4 | Reserved for iPhone |

Send a raw JPEG to `http://127.0.0.1:8765/share/N` using POST, Content-Type image/jpeg and Origin http://127.0.0.1:8765. Limit each JPEG to 2,000,000 bytes and 1280 pixels per edge. Use a trusted SSH forward for Linux per README.md. Never expose the upload listener publicly.

Repeat unchanged JPEG bytes at least once per second. After 1.5 seconds without a new frame, a previously live slot returns 503 until the sender resumes. The relay handles ETag validation for viewers.

Poll GET /priority locally at most once per second. The JSON slot value is 0–4 or null. No preference applies on error or after five seconds without a priority request. Use this for image quality only. Concurrent sender claims are not supported in 0.5.

## Verification

Follow README.md for the simulator tests and Android build. Add isolated tests with synthetic sources for new senders. Record real device results separately from emulation or mocked tests.
