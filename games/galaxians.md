# galaxians (48K, Artic Galaxians clone, XOR-drawn aliens, ship and shots)

Techniques: `patch.xor-overlay-keep-ula`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: 2 built and quick-verified (hooks, engine, record); full verify, pre-PR checks and the PR follow. Inputs: game.z80 (sha256 ed888db6aa88), one human recording of the recording, no autosaves. Start with: the full verify (`python selftest.py --game galaxians --verify --stamp`), then `python -m nexclash.records plan`.
Open: not covered by the recording (listed below); hardware play of the build.

## Snapshot and start (0b)
48K, PC 0x631E in RAM (game code, not a loader), IM 1, DI, I 0x3F, SP 0x5C00 (stack in the printer buffer area), border 6. BASIC has one REM line with USR targets 12, 31, 25313; not a loader snapshot. Plain game.nex: simulated boot OK, no proven-safe tail location (converter default used), so the printer buffer 0x5B00-0x5BFF needs keep_printer_buffer and the tail elsewhere.

## Suitability and coverage (stage 0)
Moving figures yes: pixel memory redrawn through 96% of the analysed seconds; preview shows aliens in formation and diving, the ship, shots. GATE: CHECK, 1 CALL site unreached: 0x62E7 calling 0x5CE2 (full screen clear/draw routine, writes 6144 pixel + 769 attribute bytes by block copy), reached once from another site; it is a screen builder, not a figure plotter: note only. No desync warning. Exit met: yes (only a non-figure site is unreached, no desync). Machine: human recording.

## Observations (basis; scope: this recording)
- Figure plotters: 0x5FB8-0x6023: the XOR plotter and the one that tests for a hit
- observed: routine 0x5FB8 draws 8-wide byte columns by XOR into the screen (LD A,(DE); XOR (HL); LD (DE),A; next row via the pixel-row address step), 504722 pixel bytes, 26985 calls, T median 1102, callers 0x5F26 (HUD/lives row at 0x7C0A, 140 calls, x 208-255) and 0x5F53 (figures via 0x5F47, x 8-207).
- observed: routine 0x5FE1 is a second XOR plotter that first tests AND/CP against the screen byte and branches to 0x6012 on overlap (collision test, reads the screen); 502867 pixel bytes, 26883 calls, T median 1494, called from 0x5D7A and 0x6213 (preview group 9, x 8-207).
- observed: 0x5EDF and 0x5F07 paint attributes after each 0x5FB8 figure plot (93362 and 16929 attribute bytes): only into cells whose attribute is non-zero (AND A / JR Z skip), writing colour D; so figures paint attribute cells.
- observed: 0x5D64 is the text/digit printer (3112 bytes, 389 calls) for score and counters; 0x5CE2 builds the whole screen once (block copy). The HUD at x 208-255 is drawn with 0x5FB8 as well.
- observed: no interrupt accepted in the recording (DI game, no frame sync); game reads R at 0x5F9C and 0x5FAE (random in the dive logic).
- inferred: pure XOR composition with in-place draw and erase; sprite figures are aliens, the player ship, shots and bombs; collisions probably read the screen through 0x5FE1.
- unknown: render.composition.xor beyond the survey's xor yes fact, render.target.back_buffer (survey: direct writers, probably no), render.paints_figure_attributes (probable yes), exec.game_reads_r (two sites seen, to check), mem.hook_page_slot_free (ISR never runs, to probe in stage 2), who reads the figure pixels besides 0x5FE1.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (xor yes; keep every ULA write, sprites on the figure ink; figures_in_front to be answered; collision reads need the ULA kept, which this card does), patch.xor-shadow (alternative if figures overlap and need exact erase).
- Rejected: patch.scratch-redirect (no back buffer seen: the writers hit the screen directly, 0% block copy for 0x5FB8; untested otherwise), patch.pixel-ownership (untested, deferred to stage 2), patch.preserve-r (R is read, hooks must keep R: apply as a default, to probe).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: no interrupt and no frame sync, so the game speed is set by its own loop: hook time is slowdown, hooks must be cheap or run at 28 MHz (cost --at 0x5FB8 and 0x5FE1 to measure in stage 2; measured here only the survey's T per call). Not measured: what sets the loop pace, removal experiment for the attribute painters 0x5EDF/0x5F07, readers of the figure pixels other than 0x5FE1. Stage 2 probes first: R reads, collision path at 0x6012, attribute painting per cell, IM 1 and stack in 0x5B00 area with a printer buffer tail. Difficulty 3: unknown engine, two XOR plotters plus attribute painters, collision read of screen, no frame sync, but direct screen with no composer and free memory.

## Owner's design answer (2026-12-10, defaults) and what was built
1. Every moving figure becomes a sprite, from every caller of each plotter: done for both figure plotters (the 12 callers of the figure routine and the object loop's erase call). The status panel's lives icons (two other callers) are not figures: they stay on the ULA.
2. Scenery, panel, score and text stay on the ULA: nothing is changed there, every pixel write of the game stays.
3. Depth follows the game's own rule: everything is XORed, so nothing is in front; a sprite per record, ordered by record index.
4. Colour: the game gives each figure a colour byte in its record (byte 3, ink and BRIGHT) which the game's own attribute painter writes into the figure's cells. The sprite takes exactly that colour, so each type keeps the colour it has in the game: ship cyan; the formation rows red, magenta, cyan, yellow, white as the game paints them; shots and bombs yellow (record colours 0x46, 0x47). The ship's red nose (a second, game-painted attribute part) takes the ship's cyan. A diver keeps the colour of the alien it was.
5. Sprites are off while the screen is cleared for a new screen and while the Game over message is on: both hooks hide all sprites and forget what was shown.

## Design (what the build does)
- Overlay (patch.xor-overlay-keep-ula): every ULA write stays because the collision plotter reads the screen. Sprite i (i = the record's index 0-61) shows the image at the record's place, 16 x 16, 4-bit. The ship (20 rows) has a second sprite 64 + i for rows 16-19 on the other half of the same pattern slot. Images 3 bytes wide are cut to the 16-pixel window that holds their ink (every image of the game's table of 160 spans at most 15 pixels).
- A plot is an erase when the record's (y, x, shape) equals the key the hook stored for the record (XOR twice), else a draw; the model gave 0 mismatches over the whole recording before the hooks were written.
- Hooks (alt ROM image, 28 MHz inside, caller's speed and R kept): the CALL of the figure routine's plotter and the CALL of the checking plotter (both then run the game's own plotter with the registers they were given), the screen clear entry (displaced LD HL), the Game over message CALL. State in scratch.area (RAM the game never touches): 62 keys, a 1 KB nibble table built at the first plot (setup writes no game RAM, so the boot check stays exact), variables.
- Tail: the converter's own place below the stack pointer; the stack lives in the printer buffer, kept.
- Colour palette: 16 sprite palette offsets (ink + 8 x BRIGHT), index 1 = the Spectrum colour.
- DDMA (docs/DDMA.md): the pattern upload is 128 bytes a draw from a converted image, 4 bit per pixel; the blitter cannot convert 1 bit to 4 bit, so the hooks convert by table and the cost is accepted (see pacing).

## Pacing measurement
No interrupt is taken and the game has no frame sync (observed over the recording), so the game's speed is set by its own loop: the hooks' time is slowdown. Measured in the simulator over the recording: the hooks cost on average about 5,500 T at 28 MHz per plot or erase (about 700 T at 3.5 MHz), about 10 events a frame, so roughly a tenth of the frame time; the figures move slightly slower than on the original. Hardware not measured.

## Dependency investigation
The game reads figure pixels back only in the checking plotter 0x5FE1 (an AND/CP against the screen before the XOR); every ULA write is kept, so the screen holds what the original's does. The attribute painters (0x5EDF, 0x5F07) are left as they are. Random numbers come from R (several reads): the hooks restore R exactly (deltas calibrated by the verify). The hooks' RAM is never read or written by the game in the recording (checked at every write).

## Not covered by the recording (listed, not verified)
- Later waves, bonus or flagship variants, a second player, the screen builder call at 0x62E7, any other caller of the figure routine that the recording does not reach, explosion variants not drawn, the Game over message hook (unit-tested from captured states only), the hit path of the checking plotter (0x6012 plain XOR then the vector jump) when the screen differs from the image, a key (record) outside the table.
- Hardware: not played.

## Lessons
- [local: windowcheck] worked, but NOT REACHED: nothing is drawn over a figure in 5,000 frames of the recording.
- [local: XOR plotters whose attribute painting depends on non-zero cells] Galaxians paints attribute cells only where they are non-zero, so colour clash behaves differently from a plain overwrite.
- [none: no reusable finding yet, stage 2 will tell]

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.xor-overlay-keep-ula: used: every ULA write kept, a sprite per record over the ink; the verify's per-record XOR layers are the truth
- patch.xor-shadow: no help: rejected, the game reads figure pixels in the checking plotter
- patch.preserve-r: used: R restored by deltas from the verifier's R check
- patch.restore-speed: used: the caller's speed kept on the stack

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 9 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 11 tool calls.
- 2026-12-12 stage 2 (sites table, hooks, engine, record, full verify PASSED): 2 retries (toolkit-gap, verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 2 (sites table, hooks, engine, record, full verify PASSED): 2 retries (toolkit-gap, verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
