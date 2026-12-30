# krakout (48K, Krakout: horizontal breakout with bat, ball, aliens, capsules)

Techniques: `patch.xor-overlay-keep-ula`, `detect.graphics-record-layout`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: 3 done; 1.1 (2026-12-25). Keys: 0 starts; Q asks to quit.
Open: owner play of krakout_sprites.nex; later levels, bosses, menus, pause and message windows are not covered.

## Snapshot and start (0b)
48K. PC 0xD59B in RAM (game running, not a loader). IM 1, DI, I 0x3F, SP 0xFFF9, border 0. No inspect warning. Plain game.nex boots in the survey's simulation; "no proven-safe tail location, converter default used" warning, to be tested on hardware with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes. The survey says pixel memory is redrawn through 100% of the recording; the preview shows bat, ball, aliens (round faces), "B" capsules, star effect over a brick wall. Human recording (5001 frames).
GATE: CHECK, 5 CALL sites never reached, all to 0x987B (3, at 0x8DF5, 0x8E41, 0x8E59) and 0x9829 (2, at 0xB412, 0xBCC9). 0x987B draws 16-row blocks at the top (score/lives/level HUD text, y 0-15) and 0x9829 is a full-screen block copy: both look like screen-build / text routines, not figure plotters (inferred from the survey rows, not disassembled). Note only. No desync WARNING. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: frame routine 0xB9C8 (about 56k T, 55% of frame time, 1 call per frame in 65% of frames) runs 0xB9D2 (sprite loop over the object table at 0x8F68, count at 0x8F67, 9 bytes each, Y in +1 range 0x18-0xAE, flag bit 0 of +8), then the copier 0xBBA4, then 0xBB38.
- observed: the back buffer is 0xE7C0-0xF07F (cell columns, 8 pixel rows apiece at +0x100 steps); a dirty-cell flag map lives at 0xFB40-0xFDFF. Sprite composer 0xBA00 (ORs 16 rows x 2 bytes from the pointer in IX+6/7; variants for shifted x at 0xBA74) writes the buffer and sets the dirty flags (value 2). 0xBBA4 copies each dirty cell (8 rows) from buffer to screen (96% of pixel writes, 268 bytes per call, 3561 calls) and decrements the flag. 0xBB38 then restores dirty cells in the buffer from the tile graphics at 0xD800 (8 bytes per tile, tile number in the map one 0x300 below the flags), so figures are ORed over tiles each frame (observed in disassembly, not by trace).
- observed: 0xC3D0 draws an 8-row strip at x 64-191, y 152-159 twice per frame (60 calls each, from 0xBDB6 and 0xBDB9): the bottom border strip animation. 0xBD3F/0xBD55 cycle attribute values on the 20 cells at 0x59CA and nearby (border colour animation, not a figure).
- observed: the interrupt handler ran only 60 times in 5001 frames (game is mostly DI). Reads IY of the interrupted code (IY+1, IY+7). Handler touches slots 0, 2, 7 only.
- inferred: bat, ball, aliens and capsules are all object-table entries drawn by the same composer; bricks are tiles drawn from 0xD800, not sprites (to confirm by a scan of the tile map writers).
- inferred: figures never paint attributes (attribute writers listed are HUD, border and brick colours), so each figure takes the ink of the cell under it: clash with brick colours.
- unknown: exec.game_reads_r, mem.hook_page_slot_free (slots 1, 3-6 never touched by the ISR), render.composition.xor (the composer ORs, so likely no), whether the game reads pixels back for collision (it uses object coordinates, to be checked), pacing structure (the frame wait is not located).

## Patch plan (STANDARD 4-5)
- Chosen: `patch.xor-overlay-keep-ula` in its overlay form: the game's code and RAM stay as they are (the composer still ORs the figures into the buffer and the ULA shows them); a 16 x 16 4-bit sprite sits exactly over each figure with the same pixel set, so the opaque sprite hides the ULA figure pixels. Rejected `patch.scratch-redirect` for this build (it removes game work, so the pace and R would change); the overlay keeps pace and RAM identical.
- `detect.graphics-record-layout`: records of 9 bytes from the table (count byte before it): +0 x, +1 y, +6/+7 image pointer (32-byte images from the graphics table, row = right byte then left byte), +8 flags bit 0. Probe over the recording: at most 9 figures a frame, images 0-88, x and 7 takes all eight values (aligned and shifted composer paths give the same pixel position IX+0, IX+1).
- Hooks: composer entry (CALL of the address helper), frame routine's restore CALL (right after the copier: commit sprites), screen clear (hide all). Named sites in docs/sites/krakout.json. R is set as the original leaves it (the game reads R), speed restored by the caller's value.
- Colours (one per figure type, by image number): bat bright cyan, ball bright white, effects bright yellow, every other figure (aliens, capsules) bright green. A guess by image groups: the images' roles were read from the recording, not named by the game.
- Not covered: later levels, bosses, other rooms, menus, pause and message windows (sprites are not turned off there: the recording shows none), figures at x above 0xF0 (the composer's cell wrap, never seen), lost ball and game over screens, and tearing between the copier and the commit (three instructions).

## Feasibility (3d, summary)
Pacing: unmeasured; the game runs one 56k-T frame routine per frame, about 80% of a frame at its worst (max 79.6k T, over a frame), so it is often late and the pace is set by its own work, not a HALT (inferred; the wait is not located). Stage 2 must probe first: the object record fields, the number of figures per frame (3 to 8), the shifted-sprite composer branches (self-modified byte at 0xBA8A), and whether the copier or the composer gives the right hook point. Difficulty 3: unknown engine, one composer plus one cell-map copier, pacing unmeasured, single-screen play.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: bat, ball (and extra balls), aliens, "B" and other capsules, the star burst, any bullets (from the preview).
2. Scenery, HUD, score and text stay on the ULA: bricks, walls, border frame, the top score/level/lives bar (0x987B) and the animated bottom strip (0xC3D0).
3. Depth: the game's own rule: figures are drawn over bricks; none known behind them.
4. Colours: the figure's own; the figures have none (they take each cell's ink): ask one colour per type (bat, ball, alien, capsule) or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: windows unknown (the recording shows none).
Always ask: whether bat, ball and aliens are solid or see-through; the star effect and brick-break effects; any outlines; whether capsule letters are drawn as part of the sprite.
Also: recording gaps: only level 1 reached; ask for later levels, other capsules and weapons, and a lost ball or game over; keyboard controls.
Attach: preview.png, game.nex (plain, hardware test).

## 1.1 (2026-12-25): close to the original's speed
1.0 ran at 0.956: the hooks do little, but each costs about 370 T at 3.5 MHz to enter and leave, for every figure of every frame. Now the figure
hook runs the game's own address helper at 28 MHz, and the commit hook does the first 96 flags of the restore's scan there (three rows no figure
reaches; the restore goes on from the last clear flag; R as the original's). On the same 1,500 frames: +1.8 % of the time before, -0.5 % now.
JNext reads 0.979 (worst third 0.934; the aliens are random, so no two runs are quite alike). Still open: the last 2 %.

## The released files (2026-12-29)
The released .z80 and the tapes hold the figure graphics at 0xE000; the game's first lines (LDIR at 0x8BB8) move them to 0x5C00. A build made from such
a state took its patterns from 0x5C00 before the move, and the bat, the ball and the effects were rubbish on the screen. `krakout.moved_in()` now
takes them from where they are. The published build, made from a state in play, is the same bytes.
The pictures 41, 42 and 72 to 78 differ between the reference snapshot and the released files (another edition); each build has its own file's.

## Lessons
- [kb lesson.pace-repay-places: a scan the game always makes over empty cells] worked (1.1): exact, one branch, and R by a count of the flags.
- [local: at the build from a released file; cost 1 rework; pictures cut out before the game has moved them] failed: the released files hold the figure graphics at 0xE000 until the game's first lines copy them to 0x5C00, where the builder read them. A builder that reads pictures from memory has to look where they are in the state it is given, not where they are in play.
- [local: this engine's cell map and tile restore pairing] Dirty-flag cell map plus tile restore means figures vanish from the buffer after each copy, so hooks must read the object table, not the buffer.
- [local: the recording is 438,614 frames, not the 5,001 the stage-0 notes said] A full verify of it is about an hour; negative controls are cut to 1,600 frames.
- [local: image 0-5 of the graphics table lie in the ROM's system variables] A static pattern cannot follow bytes the ROM rewrites: those figures are left to the ULA (counted by the truth the same way).

## Friction
- reuse: [local: switchblade-style veneers and the hlib_r / hlib_speed macros reused as modules, not copied wholesale]
- retries: [local: three verifier or hook mistakes this game only: the hlib_r include sat before the page origin; a negative control that ran away at 3,000,000 steps an event; the clear unit case set sprites shown that the hook's own count did not know] fixed by the verify itself; one more found by the full run: images 0-5 overlay the system variables (the ROM keeps changing them), so those figures stay on the ULA
- environment: [none: no environment lesson beyond a slow shared machine]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: probes dropped, not kept]

## Technique use
- patch.xor-overlay-keep-ula: helped: the overlay form fits an OR composer (no XOR needed)
- detect.graphics-record-layout: helped: record layout read in one probe
- patch.preserve-r: helped: delta measured from the verify

## Lesson use
- lesson.pace-repay-places: used (1.1)
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 16 tool calls.
- 2026-12-13 stage 2 (engine, hooks, full verify PASSED and stamped): 4 retries (design-change, verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
