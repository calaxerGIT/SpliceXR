# Sky Lobbers on the phone

Three.js 0.160.1 comes from the npm release tarball, unchanged
(`package/build/three.module.min.js` and `package/LICENSE`, here as THREE-LICENSE).
Only opening Games loads the local modules. The sender serves a fixed list under
the phone login check. Rules are maintained separately on claude/game-rules.
Use a39a49d or later for computer difficulty and alternating first turns.

## Playing

Pull farther to increase power. Hold at the desired distance for 300 ms until
**Locked** appears. Now slide sideways to turn or vertically to change elevation
without changing power. Slide up for a downward shot. Return to the starting
point to cancel, or release to fire. The distance beside the angle is the
horizontal range to the end of the preview.

**End turn** hands play to the computer. The difficulty button cycles through
Easy, Normal and Hard for the next game. **New game** replaces the current
match, changes the islands and alternates which team goes first.

From senders, run `python room/game/input/check.py` with Playwright.
CHROMIUM selects an existing Chromium executable. RULES can point to the
other checkout's senders/room/game/rules directory for this test.
The browser test intercepts all requests and uses synthetic camera landmarks.

## iPhone Safari checks after an approved build

1. Leave a moving PC window visible with a blank text editor focused. Note
   which screens are paused. Select 1h, allow front camera and motion, then
   raise the middle finger for hand control.
2. Open the shortcut arrow and choose Games. Check that phone movement turns
   the view and the PC pointer, text, and focused window stay unchanged.
3. Pinch nearby ground and release. Check walking. Pinch a weapon along the
   bottom and check its highlight. No wrist player should appear.
4. Pinch the robot inside the yellow ring. Pull down and sideways, turn the
   phone and check the view stays fixed. Return to the ring and open. No shot.
5. Pull again, hide the hand for half a second, then return with fingers open.
   No shot. Repeat and flick the fingers apart. Check that the shot follows
   the previous arc, the camera follows it and returns, and terrain and HP
   update on impact. Check the timer and wind on the next turn.
6. Raise the middle finger twice with a pause to toggle control off and on.
   Try touch alone. Drag empty space to turn, tap terrain and weapons, pull
   the robot, return to cancel, then pull and release to fire.
7. Touch right thumb to pinky. Verify the room resumes with previous paused
   screens still paused. Repeat with Room. Reopen and tap Hide everything,
   then Show my screens. No game should remain.
8. Enable iOS Settings → Accessibility → Motion → Reduce Motion. Repeat a shot
   and verify there is no camera chase. Check both orientations and record
   the displayed fps during 30 seconds of tracking and during explosions.
