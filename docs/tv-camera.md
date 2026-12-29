# The phone as the TV's camera

For [TV mode](tv-mode.md): a phone on a stand watches your hands, and they work the TV's picture. Everything below was tried with made-up cameras and hands only. **No real iPhone, TV or living room has been used yet.**

## Use

1. Start Splice XR with TV mode and type **control**. On the phone, open the phone link's address with `/camera` after it, in Safari.
2. Tap **Start** and allow the camera. Allow movement too, if it asks: it notices a tipped phone better.
3. Tap **Set up the TV** once: its size, how far away you sit, then the phone on its stand and a pinch at each corner.
4. Point with an open hand, pinch to click. Touch your right thumb to your right pinky to go back. All gestures are in [tv-mode.md](tv-mode.md).

Put the phone beside or below the TV, screen towards you, about 1.5 to 3 metres away, in good light and on its charger. It must not move afterwards. After 12 seconds the page goes nearly black; tap to see the buttons. If it says that the screen may lock itself, set **Auto-Lock** to **Never** while you use it. The camera ends when you leave the page, lock the phone, or open `/camera` on another device.

**Pictures never leave the phone and are never saved.** The PC gets two numbers per hand and whether it is pinched. The setup's pictures are wiped as soon as the points in them are known. The phone remembers the TV's size, the distance, four hand places and the phone's tilt.

**If the phone moves**, it stops pointing and asks for the corners again. It compares its tilt, and where the edges in the background are. A changed lamp or a person walking by does not count. A push of less than about 1 degree, or one while the page was closed, is not noticed: tap **Aim again** when pointing is off.

## The TV's size

You always confirm or correct the number. It only sets how large the words on the TV are, so an inch does not matter.

| Method | What you do | Error in simulation: median / worst 5% above |
| --- | --- | --- |
| 1. The TV or its model | Check what Windows reports, or type `QN65…`, `UE50…` | None if right. Some TVs report a wrong size |
| 2. Bank card | Hold it flat against the TV and take a picture with all four markers. Tap the card, drag four rings to its corners | 0.8% / 2.2%, about 0.4 and 1.2 inches on a 55 inch TV |
| 3. Two pictures | From about 45 degrees left and right, then measure between the two spots | 0.5% / 1.6% at 40 to 55 degrees, 1.1% / 3.0% at 15 to 30 degrees |

- The card's width and height are measured separately. If they differ by more than 5%, the picture is refused. In simulation 4% were.
- Two pictures are refused when the 95% range is wider than 6%. That was over half of those from 15 to 30 degrees, and all from straight in front, which would have been wrong by up to 16% or more.
- The simulation: back cameras that see 55 to 80 degrees, a lens slightly off centre and slightly bent, markers found to 0.4 px, rings placed to 0.8 px, the card 1 to 6 mm off the glass and a tape measure 1 cm off. Rings placed carelessly do worse. If the phone switches lenses between two pictures, the result is wrong or refused.

**Distance.** The phone does not know how wide its camera sees, so it works that out from how the markers lean. From 30 to 50 degrees beside the TV the distance was off by 0.8% (worst 5% above 3.3%). From straight in front it cannot be known well: 9% (worst 5% above 40%). The page then shows the wide range and asks you to correct it. One earlier picture from the side brings it to 0.6% (2.1%).

## How far hands are found

The real hand model, the public MediaPipe test photo, drawn as large as a hand of 18.5 cm would be in a 1280 × 960 picture of a camera that sees 70 degrees across (`senders/tools/bench_far_hands.py`). Two open hands, six places each:

| Distance | Hand | Whole picture | Pieces of it | Then followed |
| --- | --- | --- | --- | --- |
| 1 m | 169 px | 100% | 100% | 97 to 98% |
| 1.5 m | 113 px | 50 to 67% | 100% | 97% |
| 2 m | 85 px | 0 to 33% | 100% | 96% |
| 3 m | 56 px | 0% | 100% | 99 to 100% |
| 4 m | 42 px | 0% | 50% | 99% |

(plain wall and busy room; the lower number is the busy room's, except where followed). So the page looks at overlapping pieces, then stays with the hand. A still hand's fingertips trembled by 0.1 to 0.9 px, at most 0.12% of the TV's width when the corners are 70 cm apart for your hand.

**This is the best case.** It is one sharp photo of still, open hands with even noise. Not measured: pinching at a distance, moving hands, a real iPhone's picture, a real hand's shaking, or several people. **In the same room dimmed and blurred the model is too weak:** at 1 m only 58% of the hands were found in the pieces and 44% while following, and at 1.5 m almost none. A dark room with only the TV on will not do. Expect missed pinches beyond 3 metres; the page says **Too far away** at about 3.5 metres.

## Checks

- `node tests/tv_setup.cjs`: the sums with made-up cameras, the marker finder on drawn pictures (at most 0.1 px off), and the moved phone. Prints every number above.
- From `senders`, `PYTHONPATH=. python tools/check_camera.py` with Playwright Chromium: the page against the real phone server and room, with a made-up camera, hands and mouse. `SHOTS=folder` keeps pictures, `NEWER=index.html` tries another version of the hand code.
- `python tools/bench_far_hands.py PHOTO`: the table above. The photo is not in this repository.

To try for real: both cameras in Safari and the change between them, the permission questions, Wake Lock, heat and battery over an hour, whether a phone takes a clear picture of bright markers in a dark room, pinches at 2 and 3 metres, and the whole setup with a real TV.
