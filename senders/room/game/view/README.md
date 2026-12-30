# Sky Lobbers on the phone

Three.js 0.160.1 comes from the npm release tarball, unchanged
(`package/build/three.module.min.js` and `package/LICENSE`, here as THREE-LICENSE).
Only opening Games loads the local modules. The sender serves a fixed list under
the phone login check. Rules are maintained separately on claude/game-rules.

## Playing

Pull farther to increase power. Hold at the desired distance for 300 ms until
a square appears beside the charge. Now slide sideways to turn or vertically to change elevation
without changing power. Slide up for a downward shot. Return to the starting
point or drag into the cancel circle to cancel. Release elsewhere to fire. The distance beside the angle is the
horizontal range to the end of the preview.

For a precise shot, tap **Fire control** or press G. Tap the arrows to adjust
bearing and elevation, or hold to slew. Use − and + for charge. The wheel
changes elevation and Shift-wheel changes charge. Hold Shift for smaller
keyboard steps. Tap the terrain or wrist map to turn toward a point. Check
the target inset, range, flight time and blast brackets before pressing
**FIRE**, Space or Enter. **Stand down** or Escape cancels the aim.

Use WASD or the left stick to walk. Q and E cycle operators. The number row
selects the rack from left to right, with 0 for the tenth slot. R launches or
recalls the drone. Pinch or Ctrl-wheel to zoom, pan with two fingers or the
right mouse button, and press C to centre the view.

**System** remembers Follow shot (F), Camera lock (V), Map (M), Screen filter
and volume on this device. The filter starts off. N toggles sound.

**Jet pack** arms a flight: tap where to land. A soldier gets it in a care package once it is researched: two flights, one a turn. Tap ground without it to walk there, or tap the **wrist map**. The operator finds a way, climbs walls of up to 4.8 m on it, and stops when the steps run out.

**Map editor** in the armory previews a numeric seed or rolls a new one. Tap **Use map** to apply that layout to the next game. Save the number to play those islands again.

**Armory** opens before each game, and the game waits for it. Rocket and mortar are always packed. Pick two more. A finished
game pays a point for each health taken, 25 for each soldier and 50 for a win. Points unlock flak, pulse and drone, and
upgrade any weapon twice (12% more damage and 6% more reach each time). They are kept in this browser only.

There are six hand weapons: rocket, grenade, mortar (always fires steeply, over cover), flak (goes off above the ground), pulse (throws people, little harm) and
drone. **Big weapons** stand on the map with a few rounds each: two mortars, two rocket racks and one rail gun. Stand next to
one and tap **Take**. From then on its button is in the weapon row, wherever that soldier is: the view goes to the gun, and you
pull the gun to aim. Next to it, **Pick up** carries it along and **Put down** works from the soldier's next turn. The other
team can take it too. Ground that is shot loose falls apart. Trees and bushes burn for three turns, spread fire and hurt.

Each side has a **base** on the outer terrace, with its own health bar. An operator beside it can tap **Research** and
stay there as the researcher. It takes no more turns, but the work moves on every turn of the team: walls (more health, less damage), arms (stronger weapons) or, after both arms steps, the four steps of the nuke.
Win by taking out all four operators or by finishing the nuke first. A destroyed base ends that team's research.

**Dig in, end turn** reduces incoming blast damage until the next turn. The difficulty button cycles through
Easy, Normal and Hard for the next game. **New game** replaces the current
match, changes the islands and alternates which team goes first.

From senders, run `python room/game/input/check.py` with Playwright.
CHROMIUM selects an existing Chromium executable. RULES can point to the
other checkout's senders/room/game/rules directory for this test.
The browser test intercepts all requests and uses synthetic camera landmarks.

## Graphics

**Graphics** in the menu cycles Auto, Low, Medium and High. Auto starts at High and only ever steps down. Low has Lambert
ground, no shadows and fewer particles. Medium has standard materials. High adds normal maps to the ground.

All models, ground textures, sky and sounds are made in code, so there is nothing to download or license. The ground textures
are 256 px, with ambient occlusion, roughness and metalness packed into one. There are no KTX2 files.

Walls, cables and other pieces of the base are decoration. Where trees and bushes stand, and whether they burn, comes from the rules. Arch stones and barriers cover ground of the same size, which
shots hit. Leaves stop nothing. A piece breaks off when the ground that holds it is gone.

From senders, run `python room/game/view/check.py` for craters, quality levels, Reduce Motion and freed memory.
SHOTS=folder saves a picture of each level.

## iPhone Safari checks after an approved build

1. Leave a moving PC window visible with a blank text editor focused. Note
   which screens are paused. Select 1h, allow front camera and motion, then
   raise the middle finger for hand control.
2. Open the shortcut arrow and choose Games. Check that phone movement turns
   the view and the PC pointer, text, and focused window stay unchanged.
3. Pinch nearby ground and release. Check walking. Pinch a weapon along the
   bottom and check its highlight. No wrist player should appear.
4. Pinch the soldier inside the yellow ring. Pull down and sideways, turn the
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
