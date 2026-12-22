# Quadrax (48K, two-explorer block-pushing puzzle, Slovak)

## Next session
Stage: A0 done; A1 (the design) is open. Inputs: Quadrax (1994)(Ultrasoft)(SK).z80 sha256 3ac262de453a, rec.rzx sha256 d7ea3b6be806 (the folder's recording 47AMRAK, one level), 12272 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).
- Pace start: 1
- Pace pass: 0xF7D8

## Snapshot and start (0b)
48K; PC 0x8F6D (menu loop, after EI : HALT); IM 2, I = 0x3A, vector table of 0xFF (handler at 0xFFFF); SP 0xFFEC; border 0.
Tested in the simulator from the snapshot: the menu waits (1 Start, 2 password, 3 players, 4 and 5 controls); key 1 starts level 1 with both explorers drawn (0xF7D8 runs 282 times in 900 frames). Movement keys are chosen in menu items 4 and 5; not tested.
Plain .nex: tail at 0x5C00, 0x5B00-0x5BFF kept (the game reads 7 bytes there, first 0x5BF0); simulated boot OK.
- Recording proof: 132/165 chunks of Quadrax (1994)(Ultrasoft)(SK).z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process
- Recording choice: the earlier survey used recording 01 (17/165, another start, menu only). The game folder holds recordings 02 to 49, one per level, all proving 127 to 153 of 165; 47 was used (12272 frames of play). More levels can be merged for coverage.
- Recording against file: 2430 bytes differ (buffers, level data, variables, self-modified operands). No cheat seen; 0x8E6C-0x9121 was not read byte by byte.

## Suitability and coverage (stage 0)
Moving figures: yes (two small explorers walk, climb and push blocks on the level screen; blocks and stones also move). Clash measured CLEAR (1.9% of frames).
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF7D8 (called once from 0xEA50's loop) OR-plots the explorers straight to the screen: records at 0xFA3A and 0xFA57, stores at 0xF8E9, 0xF8EE (2 bytes wide) and 0xF928-0xF933 (3 bytes wide, gated by 0xF86F).
- observed: 0xF7D8 saves the bytes under the figures (LDIR among 0xFA74-0xFAB6) and calls 0xF977 first.
- observed: 0xE5DD draws tiles (called from 0xE5C4); 0xE4D4 prints characters; 0xE231 writes attributes and 0xE270 pixels once a pass; 0xEC49 composes a small buffer at 0xEBC0 copied by 0xEEE4.
- observed: DI for most of play (3768 interrupts accepted in 12273 frames): no frame pacing, hook time slows the game directly.
- inferred: one pass of the level loop 0xEA50 is one 0xF7D8 call (about 3 frames).
- unknown: how falling stones and pushed blocks are drawn (tile path or figure path); whether logic reads screen pixels.

## Patch plan (STANDARD 4-5)
- Routine 0xF7D8: figure plotter. Evidence: 0xF8E9 LD (HL),A after OR (HL) into the screen.
- Routine 0xE5DD: tile plotter. Evidence: the survey's screen-writer table (211016 pixel bytes).
- Chosen: not yet (stage A1). Rejected: not yet (stage A1).
- See-through effect: not yet (stage A1); the survey's candidate is the plain OR at 0xF8E9-0xF933 (no mask).
- Player colour: not yet (stage A1)
- Player figure: not told: A1 gives the frame and box; both explorers are player figures.
- Figure outline: none: not yet decided (stage A1)
- Figure mask: none
- Blitter evaluation: not used because this is the survey stage.

## Lessons
- [local: a property of this game's recordings, not a method] failed: recording 01 of the folder shows only the menu and does not hold the file (17/165); choose a recording by the content proof and by what it plays.
- [local: simulator key probe, specific to this snapshot] worked: key 1 at the menu starts play.

## Friction
- reuse: [none: no code written]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [none: a scratch free-run key probe on nexclash.simrun, dropped]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
