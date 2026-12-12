# galaxians (48K, Artic Galaxians clone, XOR-drawn aliens, ship and shots)

Techniques: `patch.xor-overlay-keep-ula`, `patch.xor-shadow`

## Next session
Stage: 1 done except the owner's answer (design question drafted, not sent).
Inputs: game.z80 (sha256 ed888db6aa88), rec.rzx (5001 frames, no autosaves); survey in top500s01/inputs/T041/out (not re-run).
Start with: send the stage-1 question (below) with preview.png + game.nex; stage 2 only after the answer.
Open: one CALL to a plotter not reached (see stage 0); the collision plotter 0x5FE1 and its path at 0x6012 not disassembled; R reads (0x5F9C, 0x5FAE) to preserve; free hook memory 0x8000-0xBFFF and 0xC000-0xFFFF untouched; no frame sync (hook time = slowdown); human recording, one session only (level and wave variety unknown).

## Snapshot and start (0b)
48K, PC 0x631E in RAM (game code, not a loader), IM 1, DI, I 0x3F, SP 0x5C00 (stack in the printer buffer area), border 6. BASIC has one REM line with USR targets 12, 31, 25313; not a loader snapshot. Plain game.nex: simulated boot OK, no proven-safe tail location (converter default used), so the printer buffer 0x5B00-0x5BFF needs keep_printer_buffer and the tail elsewhere.

## Suitability and coverage (stage 0)
Moving figures yes: pixel memory redrawn through 96% of the analysed seconds; preview shows aliens in formation and diving, the ship, shots. GATE: CHECK, 1 CALL site unreached: 0x62E7 calling 0x5CE2 (full screen clear/draw routine, writes 6144 pixel + 769 attribute bytes by block copy), reached once from another site; it is a screen builder, not a figure plotter: note only. No desync warning. Exit met: yes (only a non-figure site is unreached, no desync). Machine: human recording.

## Observations (basis; scope: this recording)
- observed: routine 0x5FB8 draws 8-wide byte columns by XOR into the screen (LD A,(DE); XOR (HL); LD (DE),A; next row via the pixel-row address step), 504722 pixel bytes, 26985 calls, T median 1102, callers 0x5F26 (HUD/lives row at 0x7C0A, 140 calls, x 208-255) and 0x5F53 (figures via 0x5F47, x 8-207).
- observed: routine 0x5FE1 is a second XOR plotter that first tests AND/CP against the screen byte and branches to 0x6012 on overlap (collision test, reads the screen); 502867 pixel bytes, 26883 calls, T median 1494, called from 0x5D7A and 0x6213 (preview group 9, x 8-207).
- observed: 0x5EDF and 0x5F07 paint attributes after each 0x5FB8 figure plot (93362 and 16929 attribute bytes): only into cells whose attribute is non-zero (AND A / JR Z skip), writing colour D; so figures paint attribute cells.
- observed: 0x5D64 is the text/digit printer (3112 bytes, 389 calls) for score and counters; 0x5CE2 builds the whole screen once (block copy). The HUD at x 208-255 is drawn with 0x5FB8 as well.
- observed: no interrupt accepted in 5001 frames (DI game, no frame sync); game reads R at 0x5F9C and 0x5FAE (random in the dive logic).
- inferred: pure XOR composition with in-place draw and erase; sprite figures are aliens, the player ship, shots and bombs; collisions probably read the screen through 0x5FE1.
- unknown: render.composition.xor beyond the survey's xor yes fact, render.target.back_buffer (survey: direct writers, probably no), render.paints_figure_attributes (probable yes), exec.game_reads_r (two sites seen, to check), mem.hook_page_slot_free (ISR never runs, to probe in stage 2), who reads the figure pixels besides 0x5FE1.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (xor yes; keep every ULA write, sprites on the figure ink; figures_in_front to be answered; collision reads need the ULA kept, which this card does), patch.xor-shadow (alternative if figures overlap and need exact erase).
- Rejected: patch.scratch-redirect (no back buffer seen: the writers hit the screen directly, 0% block copy for 0x5FB8; untested otherwise), patch.pixel-ownership (untested, deferred to stage 2), patch.preserve-r (R is read, hooks must keep R: apply as a default, to probe).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: no interrupt and no frame sync, so the game speed is set by its own loop: hook time is slowdown, hooks must be cheap or run at 28 MHz (cost --at 0x5FB8 and 0x5FE1 to measure in stage 2; measured here only the survey's T per call). Not measured: what sets the loop pace, removal experiment for the attribute painters 0x5EDF/0x5F07, readers of the figure pixels other than 0x5FE1. Stage 2 probes first: R reads, collision path at 0x6012, attribute painting per cell, IM 1 and stack in 0x5B00 area with a printer buffer tail. Difficulty 3: unknown engine, two XOR plotters plus attribute painters, collision read of screen, no frame sync, but direct screen with no composer and free memory.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: aliens (formation and diving), the player ship, shots and bombs, via 0x5FB8 and the collision plotter 0x5FE1 (lives icons in the HUD also come from 0x5FB8).
2. Scenery, HUD, score and text stay on the ULA: score, high score, lives and the player panels (0x5D64 digits, 0x5FB8 HUD rows at x 208-255) and the star-less background.
3. Depth: the game's own rule (everything is XORed, so nothing is in front of anything): exception none known.
4. Colours: the figure's own attribute colour (blue aliens, green flagships, cyan ship in the preview are tinted by the tool, not game colours); aliens drawn in cells with attribute 0 take no colour: ask (one colour, one per type, or a sheet).
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: not seen in this recording (unknown; the title/screen builder 0x5CE2 is the only full redraw).
Always ask: explosions and bullets (see-through or solid), whether the XOR overlaps of figures should stay see-through, outlines, whether the aliens' attribute painting should be kept as it is.
Also: the recording is one session (human): later waves, bonus stages and the 0x62E7 screen build did not run; ask for a recording that reaches more waves and the second player.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: XOR plotters whose attribute painting depends on non-zero cells] Galaxians paints attribute cells only where they are non-zero, so colour clash behaves differently from a plain overwrite.
- [none: no reusable finding yet, stage 2 will tell]

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.xor-overlay-keep-ula: no help: chosen from the survey, not exercised before stage 2
- patch.xor-shadow: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 9 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 11 tool calls.
