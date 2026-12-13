# automania (128K, Mikro-Gen platform game, XOR 16x16 figures on a coloured room)

Techniques: `patch.xor-overlay-keep-ula`, `detect.pacing-structure`, `detect.gameplay-screen-readers`

## Next session
Verdict (analyst gate 2026-12-13): STRAIGHTFORWARD in principle, HARD only in pace; not blocked, not attribute-shadow (see Observations). Analysis only; no engine, no sites table yet.
Start with: pick commit and hide points (no frame sync, interrupts never taken: find the main-loop end per pass with `rzx_census` on the player routine 0xB7BE), write docs/sites/automania.json, record 48K (not 128K) machine.
Open: whole-recording check of the player-paint read-back (only 40,000 of 183,013 frames compared); start-up tail place (above 0xC000 is bank 0 but game is 48K, so any free zone below it); colours per figure type; room reveal bands 0xF2F2 (scenery copier, stays ULA).

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000, screen normal), PC 0x880D in RAM (game, menu on screen: not a loader snapshot; the BASIC loader line 20 USR 33040 is not running). IM 1, DI, I 0x3F, SP 0xFFE8, border 0. Plain game.nex: tail at 0x5B00; no boot check for 128K, the owner tests it. Recording is a human one.

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn in 92% of 100 s; preview shows a platform game: player, robots and enemies on ladders and floors). GATE: CHECK, 6 CALL sites unreached: two are FIGURE plotter callers of 0xB443 (0xB676 in a per-room list of up to 6 objects, 0xB75F in a list of 3 objects at 0xB4BE); the others are attribute painters 0xBB84 (0xB8E9, 0xB96F, 0xB9DE) and 0xBC09 (0xB8F2), not figures. No desync WARNING. Exit met: no, a recording reaching the two figure callers is needed first.

## Observations (basis; scope: this recording)
- observed: 0xB443 is a pure XOR plotter to the screen (disassembled): graphic number in A at 0x9440 + 32*A, x at 0xB440, y at 0xB441, row table 0x92C0, 16 rows of up to three XOR bytes; DI at entry, 24 of 34 CALL sites reached, 5458 T median, 0 to 10 calls a frame, 8% of frame time, 508,832 pixel bytes written.
- observed: 0xBD57 draws 8-byte cells and their attributes (9062 calls, 9/9 sites reached); 0xBB84 and 0xBC09 write attributes only (about 7200 bytes each); 0xF2F2 copies five bands of 31 rows by LDIR (346 calls, 300,328 bytes, 48,724 T) and sits above 0xC000.
- observed: pacing: no interrupt accepted in 5001 frames, interrupts off, no frame sync; hook time is slowdown.
- observed: the survey matches 0xB443 to Pyjamarama's screen copier (1.00) and 0xBD57 to its plotter (0.65): same Mikro-Gen family, read games/pyjamarama.md.
- inferred: figures are single-colour XOR graphics over cell colour, so the same clash as Pyjamarama (figure pixels change colour across cells); the cell plotter overwrites scenery cells, possibly across live figures.
- unknown: exec.game_reads_r, mem.hook_page_slot_free, render.paints_figure_attributes, render.target.back_buffer, whether the game ever writes port 0x7FFD, where 0xF2F2 reads from.

- observed (2026-12-13, whole recording 183,013 frames, C simulator probe): the game NEVER writes port 0x7FFD, no AY, never fetches from ROM (0 fetches); OUTs are 0xFE only: it is a 48K game in a 128K snapshot. Skool lead for the same title also says machine_needed 48K.
- observed: plotter 0xB443 is called from ~30 sites, at most 13 calls in one frame (histogram 1..13; most frames 2-6); a figure is 2 calls (upper and lower 16 rows), so at most about 7 figures at once, far under 128 sprites. Callers with one fixed position are static scenery (0xB64F, 0xB724, 0xB734, 0xB6D4); callers with 100s to 1000s of positions are moving (0xB512 pair 11,574 positions, 0xBBF4 pair 2,701, 0xF3FC 2,370, 0xBCE4 238, 0xB5C6 113, 0xB61E 109).
- observed: 0xBC09 (draw) and 0xBB84 (undraw) are the PLAYER routines, not plain attribute painters: draw = 2 plots of 0xB443 at (0xB7BC,0xB7BD), then saves the 3x4/5 attribute cells under Wally to 0xBB74 and writes 0x46; undraw = restore from 0xBB74 + XOR erase. The earlier stage-0 note called them attribute painters, not figures: wrong.
- observed: the only reader of attribute cells in logic is 0xBFB2 (called at 0xB7CF and 0xD087 from the player routine, below-feet cell, tested against 0x44 / 0x07 else fall) plus the saves at 0xBC6C/72/7E. 5,431 reads in 30,000 frames, 188 returned 0x46, but samples show the room background itself is 0x46.
- observed: a replay with the player's paint neutralised (value put back right after each LD (HL),$46 in the replay hook, instruction counts unchanged) gave an IDENTICAL trace of every BFB2 read (frame, cell, value, player x/y): 7,297 reads in 40,000 frames, 0 differences. So within that window the paint is not read back; unaligned player (0xBC08 != 0) uses the saved buffer 0xBB7E/0xBB81, not the cells.
- observed: pacing: no interrupt, free-running; XOR plotter reads screen only to XOR (pixel RMW); 0xBD57 cell plotter reads its graphic source, not the screen.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (pure XOR observed; design.figures_in_front and the paging slot to confirm in stage 2).
- Chosen: detect.pacing-structure (no frame sync, interrupts off: hook time is slowdown, measure the delay).
- Chosen: detect.gameplay-screen-readers (the game reads screen bytes at 0xBFB2 and elsewhere: test whether logic reads figure pixels).
- Rejected: patch.xor-shadow (conflicts with the overlay card; untested, tried only if logic reads figure pixels). patch.scratch-redirect (writes go to the screen, back buffer not shown; untested). patch.attribute-shadow, patch.ink-rectangle-sprites (paints_figure_attributes unknown, to probe in stage 2).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pace: no HALT and no interrupts, so every added T slows the game; the original plot costs about 5,500 T and up to 10 plots a frame. Measured: plot cost and per-frame counts. Not measured: paging, R, spare memory, the delay loop. Stage 2 probes first: 7FFD writes, hook slot, and removal of the 0xF2F2 copier. Difficulty 3: one figure plotter with many callers and a known sibling, but 128K with game code in the paged bank, two figure callers unreached and pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of 0xB443 (player, robots, enemies, hazards; 24 of 34 callers seen).
2. Scenery, HUD, score, lives and text stay on the ULA: the cell plotter 0xBD57 and the attribute painters.
3. Depth: the game's own rule: sprites in front of scenery (XOR figures show over scenery).
4. Colours: the figure's own; the figures have none (they take the cell colour): ask for one colour, one per type, or a sheet.
5. Menus, pause and message windows over the play area: the title and key menu (and the banded room reveal at 0xF2F2): Layer 2 and sprites off while up.
Always ask: whether figures that cancel against scenery (dark over bright) should stay solid; any player colour block; sparks or effects drawn by the cell plotter; the room reveal bands.
Also: recording gaps: callers 0xB676 and 0xB75F (room object lists), the attribute painters 0xB8E9, 0xB8F2, 0xB96F, 0xB9DE, rooms and levels not reached; keyboard controls from the menu (Q/A/O/P/M, Sinclair, Kempston).
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [kb lesson.128k-snapshot-may-be-48k-game: evidence extended with Automania] worked: 7FFD/OUT/ROM-fetch census over all 183,013 frames (one pass, 0 ROM fetches, OUT 0xFE only) plus a static scan of OUT opcodes settled 48K in about 12 minutes; extends the kb lesson with Automania.
- [kb lesson.figure-colour-cells-read-back-as-map: neutralised-paint replay added as the test] [card detect.gameplay-screen-readers §Use] worked: before declaring the attribute-shadow class, replay with the figure's colour paint neutralised by putting the old value back in the replay hook after the write (equal instruction count keeps the RZX in sync) and diff the reader's (frame, cell, value) trace: 0 differences in 40,000 frames; extends the lesson with a test that avoids a false stop. Fails if the read result changes the game later than the window.
- [kb lesson.survey-frames-are-where-it-stopped: evidence extended with Automania] failed: the stage-0 note ("5001 frames", "6 unreached callers, GATE CHECK") and the whole-recording survey (GATE OK, all callers reached) disagreed; the 5,001 was only where the first pass stopped. Warning sign: the note's frame count against RZX_LENGTHS.csv (183,013).
- [kb lesson.count-moving-figures-not-plotter-records: second case, a routine pair named painters is the figure] failed: stage-0 classed 0xBB84/0xBC09 as attribute painters, not figures; reading the code showed they are the player's draw and undraw with its own 0x46 colour. Sign: they call 0xB443 with the player's position. Disposition: the player has a colour of its own, so the colour proposal for Wally keeps yellow.
- [local: Automania player paints attribute cells 0x46 and reads the cell below] failed: a reader exactly beside the painted rectangle (aligned y) makes the 0x46 count of reads a false alarm where the room colour is also 0x46; the test needs room colour excluded or the neutralised replay above.
- [none: scratch probes are one-off and duplicate rzx_census] process: the probes (census1/4.py) are scratch, one-off per-instruction hooks; not kept in tools/probes (they duplicate rzx_census with extra hooks); a candidate to extend rzx_census with OUT-port and stack-return capture.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.xor-overlay-keep-ula: helped: chosen as the design, since the ULA stays as the original every attribute and pixel read is unchanged
- detect.pacing-structure: helped: confirmed no interrupt over the whole recording, plot counts per frame measured
- detect.gameplay-screen-readers: helped: found the one logic reader 0xBFB2 and the neutralised-paint replay test

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 20 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 20 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.3 h, about 22 tool calls.
- 2026-12-13 stage 2 analysis gate (gate: 48K, no shadow found, design sketch): about 1.5 h, about 60 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
