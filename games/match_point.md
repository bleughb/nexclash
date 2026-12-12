# match_point (48K, Sinclair tennis game, 3D court, two players and ball)

Techniques: `patch.xor-overlay-keep-ula`, `patch.whole-altrom-image`, `patch.restore-speed`, `detect.gameplay-screen-readers`, `detect.tracked-unit`

## Next session
Stage: 2 built; the full verify is the stage-3 run (see "As built"). Inputs: match_point.z80 (sha256 db87cf03b38f) and match_point.rzx (33,748 frames, no autosaves, human) staged as match_point/ in the reference folder. Branch add-match_point.
Start with: "Owed" under "As built" (owner play on hardware, a recording past the one match).
Not covered by the recording (nothing converted or checked there): title and menus, pause, game over and the end-of-match screens, other court surfaces and crowd colours, any figure other than the six records below (ball boy, serve effects beyond them).

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler) interrupting game code at 0xEFCD, so the game is running (not a loader start); the BASIC loader is still in memory, not run. IM 1, DI, I 0x3F, SP 0xFFD2, border 0. Plain game.nex boots OK; tail at 0x5B00 (printer buffer empty).

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through the recording; two players, ball, shadow, line judges on a 3D court). GATE: all 5 CALL sites of the plotter 0xEDCE reached over the whole recording (the survey's 5,001 frames showed 4). No desync. Human recording.

## Observations (basis; scope: this recording, 33,748 frames, 92,171 plotter calls)
- observed: ONE masked plotter 0xEDCE draws every figure from an IX record (+0/1 old x/y flag, +2 x, +3 y, +4/5 old graphic, +6/7 old screen address, +10..13 old second part). Variables: 0x9A2E shift flag (x - 8), 0x9A30 second part flag, 0x9A31 erase only, 0x9A4D new graphic, 0x9A4F second graphic. Graphic = rows, width, 1-bit data. Column = (x - 8 if shifted) >> 3; part 2 at column x >> 3 (no shift), row y + rows of part 1. Erase = screen AND NOT old graphic OR background (screen + 0x2303), then OR the new graphic. Callers 0xD6E7, 0xD76B (judges), 0xF0A0 (players), 0xF0EA (ball, shadow), 0xF556.
- observed: six records: 0x8F76 near player, 0x8F84 far player, 0x8F94 shadow, 0x8FA3 ball, 0x9134 and 0x9143 line judges; about 2.7 plots per frame; players 12-25 rows x 3-4 bytes plus a part 2 of 8-10 rows x 2-3 bytes, judges 16 x 2-3, ball 2 rows, shadow 3 rows.
- proven (ball and shadow, was a guess): over 29,170 frames with both, the shadow's y is at or below the ball's in 29,164 and x equal in 29,165; the ball's y reaches 0 (in the air), the shadow's only 35-190 (the ground); the ball graphic has 2 rows, the shadow 3. So 0x8FA3 is the ball and 0x8F94 the shadow.
- observed: one figure's erase can clear another figure's pixels for a frame (sprites stay whole). Nothing else wipes figures except the screen build, CALL 0xD865 at 0xD064, once at frame 11.
- observed: the game never reads figure pixels for logic: see "Dependency investigation".

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (here AND/OR rather than XOR: every ULA write stays, sprites over the figures' own pixels), patch.whole-altrom-image, patch.restore-speed, detect.tracked-unit (the six records), detect.gameplay-screen-readers.
- Rejected: patch.pixel-ownership, patch.attribute-shadow, patch.scratch-redirect (the figures are 1-bit images over court cells and the game draws to the screen directly; no scenery has to be told from figure bits when the ULA keeps both).
- DDMA / blitter (docs/DDMA.md): not used. The pattern is built from 1-bit rows through a 16-entry nibble table (CPU, 28 MHz), 128 bytes a tile; a DMA copy cannot do the 1-bit to 4-bit expansion. Cost measured below.

## Design (the owner's defaults, 2026-12-10) and colours
Every moving figure a sprite from every caller; scenery, HUD, score and text on the ULA; depth the game's own rule (sprites over the ULA, as the plotter ORs over the court); sprites off while the screen is built (the one build is hooked; menus and pause are not in the recording). Colours chosen (one a figure type, readable on the green and red court): players bright white, ball bright yellow, shadow white (grey on the court), line judges bright cyan. Tiles: players 4 + 2 each, ball 1, shadow 1, judges 2 each (18 of 128 sprites).

## As built
Hook at the plotter entry (replaces LD E,(IX+4), resumes after it), alt ROM 0x386E, stateless, 28 MHz inside with the caller's speed kept on the stack. Per call: find the record, then each of its 16 x 16 tiles is shown (pattern from the graphic, attributes) or hidden; an erase-only call hides them. A second hook replaces the CALL of the screen build and hides all 18. Verify: for every plot of the recording the hook runs against the original (registers, memory, ports, speed, IY and I at every hook instruction), and the sprites must equal the pixels the game's OWN plotter stores when run on a copy whose screen and background read 0; at the plotter's return every sprite pixel is lit on the screen; other records' sprites untouched. Unit cases: recorded shapes at edge positions, shift, part 2, erase only, four CPU speeds; the build hook with every slot shown; the asm record table against the python one; 11 negative controls. Result: 2,000-frame rehearsal PASSED (5,605 plots, 249,573 sprite pixels compared, all lit at return, 11 of 11 negatives caught); the full-recording verify is recorded in the PR.

## Pacing measurement
The game waits for the frame interrupt (about 4,860 interrupts in 5,001 frames before, none missed in play). The hook adds a measured mean 39,613 T a frame at 28 MHz (about 6,100 T at 3.5 MHz, 9 % of a 69,888 T frame), worst frame 62,897 T (2,000-frame measure); the game's own plot is about 1,600 T. Real-machine pace not measured (owed).

## Dependency investigation
Readers of the pixel area over the whole recording: over all 33,750 frames the pixel area is READ only by the plotter's erase/draw code (0xEE30-0xEEFF, about 4.4 M reads) and the scene copy of the screen build (0xE9A0-0xE9BF, once); no read feeds a decision. It is WRITTEN by the plotter, the build (0xD870), the HUD and text code (0xEFE0-0xF010, 0xF150-0xF190, 0xF9C0, 0xFA80: score, court lines, text). So the figures are the plotter's and nothing else needs to see sprites; the ULA keeps everything the game writes.

## Lessons
- [local: one plotter, 1-bit graphics, a background copy] the truth for the sprites is the game's own plotter run on a zeroed screen and background: no model of the draw is needed and wrap and clipping come out right.
- [none: no shared finding beyond the survey list] the loader BASIC is present but the snapshot is in game, so no loader start is needed.

## Friction
- reuse: [local: finders_keepers (overlay hook shape) and switchblade (sites table use) read as references; nothing imported]
- retries: [local: unit cases first forced a second part and a shift on records that never have them (cases, not the hook); the build case set all 128 sprites shown where the game uses 18; fixed in the cases]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: probe scripts (call trace, writer census, reader census) kept outside the repo; the zero-screen truth run is in the engine]

## Technique use
- patch.xor-overlay-keep-ula: helped: every game write kept, sprites over the figure ink only
- patch.whole-altrom-image: helped: hooks in the alt ROM at 0x386E, nothing in game RAM
- patch.restore-speed: helped: speed kept on the stack, tested at four incoming clocks
- detect.tracked-unit: helped: the six IX records and their shapes
- detect.gameplay-screen-readers: helped: see the dependency investigation

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 14 tool calls.
- 2026-12-12 stage 2 (sites table, detector, record analysis, ball/shadow settled by evidence (previous agent plus this one)): about 1 h, about 40 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 3 (hooks asm, profile, engine, registry row, unit cases, 11 negatives, 2000-frame rehearsal PASSED): about 2.5 h, about 110 tool calls, 2 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 4 (full verify PASSED and stamped, checks list green): about 1 h, about 40 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
