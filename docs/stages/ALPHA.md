# Alpha: "It starts, it plays, and the main figures have their own colours. Nobody has checked it properly."

`next` shows one part of this page. Everything not named here is open for beta. Never push or upload anything without the user's yes.

## A0
The survey runs by itself: `python tools/runner.py -d FOLDER check --timeout 540` (again while it says RUNNING). Then fill "## Facts" in
`games/<slug>.md` from FOLDER/survey/scout.md: the start state, the keys, who the player and the main enemies are. Reading code:
`python tools/runner.py -d FOLDER dis 0xADDR`.
- `- Pace start: SPACE then ENTER`: the keys from the snapshot into play (`1 then wait 200 then 0`: a wait in frames).
- `- Pace keys: Q, A, O, P, SPACE`: the keys held in play, commas between (joystick: `K:LEFT, K:RIGHT, K:FIRE`).
- No start found, or the machine moved nothing: ask the user for both, never guess. The check tries them in the simulator.
- GATE in survey.md: were all drawing calls seen running? For an alpha a report, never a stop.

AL plays the build in an emulator: `init` said whether this machine has one; get it now, not then.

## A1
1. Name the routine that draws the figures: the `- Routine` line in "## Facts", with the instruction that writes the picture.
2. Ask the user ONE question: the player and the main enemies become sprites in these fixed colours (name them); anything else? Write
   their answer after `- Approved:`. Never answer for them.
3. Clone only (a release zip has no git): `git switch -c add-<slug>`.

## AL
Write only these files, after the nearest engine of the same kind (`docs/ENGINE_TEMPLATES.md`) and `tools/templates/named_sites/`:
`docs/sites/<slug>.json` (the original bytes of every place you change, `"register": true`), `asm/<slug>_hooks.asm`,
`docs/profiles/<slug>.json` (`python tools/asm2profile.py <slug>` makes it), `nexclash/<slug>.py`, `games/<slug>.md`.
- The player and the main enemies are sprites, one fixed colour each; the game's own code, picture and speed stay as they are.
- Saving only through the toolkit's module. No game file and no game bytes in the repository.
- Fill "## Not tested".
Try as often as you like: `python tools/alphacheck.py -d FOLDER --fast` (under a minute), without `--fast` the whole check (a few minutes).
Nothing is counted against you. Then `check --timeout 540` runs it once more and makes the .nxc.

## EXIT line
`ALPHA CHECK: PASS`, the mark `alpha` in `docs/records/<slug>.json`, the .nxc named `[ALPHA]`. To go on: `runner.py -d FOLDER grade beta`
starts every check of a beta, with what the alpha has already done kept.
