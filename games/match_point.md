# match_point (48K, Sinclair tennis game, 3D court, two players and ball)

Techniques: `patch.pixel-ownership`, `patch.attribute-shadow`, `detect.tracked-unit`

## Next session
Stage: 1 done except the owner's answer (design question drafted, not sent).
Inputs: game.z80 (sha256 db87cf03b38f), rec.rzx (5001 frames, none autosaves); survey in top500s01/inputs/T008/out (not re-run).
Start with: send the stage-1 question (below) with preview.png + game.nex; stage 2 only after the answer.
Open: one of the 5 CALL sites of plotter 0xEDCE unreached (non-figure by the GATE line, to confirm); R reads, hook page slot and attribute painting unknown; the court painters 0xF14A and 0xF17A not classified.

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler) but the interrupted return address is 0xEFCD in game RAM, so the game is running (not a loader start); the BASIC program (USR 53998, 25344, 53287) is still in memory and BASIC execution is not established. IM 1, DI, I 0x3F, SP 0xFFD2, border 0. Plain game.nex boots OK in the survey's simulated boot; tail at 0x5B00 (checked safe). loader_snapshot false.

## Suitability and coverage (stage 0)
Moving figures: yes (survey: pixel memory redrawn through 100% of 100 s; preview shows two players, ball, shadow, line judge moving on a tennis court). GATE: OK (every CALL site to the top plot routines in code that ran was reached; the per-routine table lists 4 of 5 sites for 0xEDCE and 0xFA7B, the unreached ones are not figure-critical by the GATE line, to confirm in stage 2). No desync WARNING. Exit met: yes. Human recording.

## Observations (basis; scope: this recording)
- observed: one masked plotter 0xEDCE writes 93% of pixel bytes (13631 calls, median 1612 T). It takes an IX record (graphic pointer, screen address, size), erases with screen = (screen AND NOT graphic) OR background, where background is the copy at 0x6303-0x7E02 (screen address + 0x2303), then draws OR (writes at 0xEE3D/0xEE7D erase, 0xEEA3/0xEEF9 draw).
- observed: callers of 0xEDCE: 0xF0A3 (4939 calls, 122 bytes each, x 8-207 y 19-179: the players), 0xF0ED (8468 calls, 47033 bytes: small items such as ball and shadow), 0xD76E (4 calls, 234 bytes, x 8-247 y 83-123: serve/ball effect), plus 0xF01C/0xF0C7/0xF0B2/0xF0A6/0xD69B/0xD6C0 as listed by the survey.
- observed: the background copy 0x6303-0x7E02 is written only by 0xE9A6 and 0xE9B5 (about 3600 writes in 1500 frames: scene refresh); read by the erase loops (0xEE39, 0xEE79), 0xD877 and 0xF184/0xF194.
- observed: 0xFA7B stores 8 bytes to a cell (callers 0xFA18, 0xE7CF, 0xFC0A, 0xEFC4: scoreboard text, tiles; 839 calls from 0xFC0A); 0xF14A/0xF17A (about 25000 T per call, 35 calls) and 0xD865 (one 6912-byte copy: screen build) paint the court, stands and scoreboard; 0xED86 fills attribute bytes (960 per 20 calls) for the board colour.
- observed: pacing frame-wait; 4860 interrupts accepted in 5001 frames; handler reads IY (IY+7, IY+1) and sets bit 5 of IY+1; slots 3-5 never touched by the handler.
- inferred: the players are 1-bit OR images over coloured court cells (dark green and red regions in the preview), so the pixel clash is the cell colour of the court under each figure; figures paint no attributes (only 2 attribute bytes written by 0xEDCE in 5001 frames).
- unknown: exec.game_reads_r; mem.hook_page_slot_free beyond the isr slot scan; render.composition.xor (not XOR: erase from background); whether game logic reads figure pixels (card detect.gameplay-screen-readers, to probe in stage 2); the unreached 5th CALL site.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pixel-ownership (figures are drawn into the same pixel bytes as scenery and erased from a background copy; screen.other_writers_change_figure_bits to probe in stage 2).
- Chosen: patch.attribute-shadow (court cells carry the colour, figures paint no attributes; render.paints_figure_attributes and gameplay attribute readers to probe in stage 2).
- Chosen: detect.tracked-unit (classify each 0xEDCE call by what one call draws: player, ball, shadow, line judge).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the plotter is erase-from-background plus OR, not XOR; untested for the small items); patch.scratch-redirect (no back buffer composer: the buffer at 0x6303 is a background copy, the game draws to the screen directly); patch.ink-rectangle-sprites (figures do not colour their cells; untested).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: frame-wait, 4860 interrupts in 5001 frames; plotter cost median 1612 T per call (max 25294), two to three figure calls per frame; not yet costed by --at. Measured: plotter location, background buffer writers and readers. Not measured: removal experiment, R, hook memory. Stage 2 must first probe whether the erase and background restore can be replaced by sprite hide while the OR draw feeds a figure record, and whether gameplay reads figure pixels (ball hit and line calls). Difficulty 3: unknown engine with one main plotter and a background copy, several callers, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: both players (0xF0A3), the ball and its shadow and small items (0xF0ED, 0xD76E), the line judge and ball boy if they use 0xEDCE.
2. Scenery, HUD, score and text stay on the ULA: court, net, stands (0xF14A, 0xF17A), scoreboard text (0xFA7B), board colours (0xED86), call messages (SECOND SERVE, GAME, OUT).
3. Depth: the game's own rule; exception to ask: the ball passing the net and players near the net.
4. Colours: the figures have none of their own (they show the court cell ink): ask for one colour, one per player (Albert and Speccy), or a sheet for recolour; the ball and shadow likewise.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: the call messages are text lines above the scoreboard, windows unknown.
Always ask: the ball shadow, the serve effects, the line judge figures, solid or see-through players, outlines, and anything the hooks cannot convert.
Also: recording gaps: only one recording of a tennis match, so serve types, lobs, and the other court surfaces and crowd colours may not be reached; keyboard controls.
Attach: preview.png, game.nex (plain, hardware test).

## Stage 2 analysis (2026-12-12, WIP)
- proven (whole recording, 33748 frames, 92171 plotter calls): all 5 CALL sites of 0xEDCE reached (0xD6E7, 0xD76B, 0xF0A0, 0xF0EA, 0xF556). IX record: +2 x, +3 y, +4/5 old graphic, +6/7 old screen address, +10..13 old second part; variables 0x9A2E (x minus 8), 0x9A30 (second part), 0x9A31 (erase only), 0x9A4D/0x9A4F (graphic pointers); graphic = rows, width, data; the second part sits at y + rows of the first. Records: 0x8F76/0x8F84 players, 0x8FA3 ball, 0x8F94 shadow, 0x9134/0x9143 judges; about 3 plots per frame.
- proven: one figure's erase (screen AND NOT graphic OR background) can clear another figure's pixels for a frame; nothing else wipes figures except the screen build (CALL 0xD865 from 0xD064, once at frame 11). Records are reset only at start-up.
- design (overlay, every ULA write kept): hook at the plotter entry; 16x16 4-bit sprite tiles per record part; hide-all at the screen build; colours: players bright white, ball bright yellow, shadow grey, judges bright cyan.
- not covered: menus, pause, game over, other court surfaces, anything the recording does not reach.

## Lessons
- [local: players and ball use one masked plotter with a background copy] the erase is screen AND NOT graphic OR background at screen + 0x2303, not XOR.
- [none: no shared finding beyond the survey list] the loader BASIC is present but the snapshot is in game, so no loader start is needed.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts, one scan log only]

## Technique use
- patch.pixel-ownership: no help: chosen from the survey, not exercised before stage 2
- patch.attribute-shadow: no help: chosen from the survey, not exercised before stage 2
- detect.tracked-unit: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 14 tool calls.
