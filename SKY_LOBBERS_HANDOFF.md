# Sky Lobbers handoff

## Branch
`claude/sky-lobbers-playable`, code at `dff8606`, built on `rc/sky-lobbers-20261231` (`de63c60`). That branch already held
the work of `codex/game-ui`, `claude/game-map` and `claude/game-view`, so there was nothing to merge. No PR, not merged to main.

## Done in this pass
- A team could be unable to press Ready on some maps (seeds 154 and 219 of 250 tried): the game's own starting places broke its placing rules.
- Specials: up to four operators aim, lock and fire in order (`strike` command). Refused as a whole, so nothing is spent. An operator who falls before their shot keeps it.
- Special buttons: aim, Lock Position, re-edit, Unlock, Execute. A lock is dropped if its operator moves.
- Operator role names in place of A1/B1, compact weapon row in two-player games, mountains round the islands (scenery only).

## Test results (simulated only: Node and Chromium on Linux; no physical iPhone)
- Rules: 59 of 59 pass.
- `input/check.py`, `view/check.py`, `tests/check_page_syntax.cjs`: pass.
- Specials flow and overlap of the main controls at 320x568, 393x852, 852x393, 1280x720: pass.
- Two-player match on one screen at 393x852: placing, turns a1 b1 a2 b2, a winner, New game, second match. The finishing shot was set up by
  moving the other team beside the shooter at 1 health.

## Not done or not checked
- The team selection and positioning bug as first reported has not been reproduced on a phone. Only the placing soft lock above was found.
- Special chains: not tried in the page with an operator dying mid-chain, or over two-device live play.
- Aim and weapon balance are unchanged.
- Weapon icons have no name under 600 px wide; the name shows when one is chosen. Top HUD numbers are tight on a phone.
- More cover, rocks and foliage; explosion effects.
- Performance and memory on a real iPhone.

## Run
From `senders/room`: `python -m http.server 8999`, open `http://127.0.0.1:8999/game/live.html`, choose "Two players".
Tests: `node --test tests/*.test.js` in `senders/room/game/rules`; from `senders`, `python room/game/input/check.py` and
`python room/game/view/check.py` (Playwright, `CHROMIUM` selects the browser).

## Files changed (under `senders/room/game`)
`rules/index.js`, `rules/stations.js`, `rules/CONTRACT.md`, `rules/tests/playable.test.js`, `view/sky.js`,
`view/skins/warfare/ui.js`, `view/skins/warfare/horizon.js`

## Next
1. Play on a real iPhone and record exactly where selection or positioning fails, if it still does.
2. Test special chains further, then tune aiming and balance.
3. HUD spacing, cover and effects, then performance.
