# automania (128K, Mikro-Gen platform game, XOR 16x16 figures on a coloured room)

Techniques: `patch.xor-overlay-keep-ula`, `detect.pacing-structure`, `detect.gameplay-screen-readers`

## Next session
State 2026-12-13 (finisher): engine, sites, hooks (plotter entry and tail, play-area clear, room draw), own verify, colours and record exist; the full-recording verify is the finish line (see Verification). Left for the owner: hardware or JNext play, then recordings that reach other rooms, pause and game over (see Not covered).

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
- Blitter evaluation: not evaluated in this conversion (the notes record no blitter costing; pace is modelled on the CPU side) (docs/DDMA.md).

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

## Verification
`python selftest.py --game automania --verify --stamp` (about 18 minutes, 1,051 s in the first run): the original game is replayed on the C simulator over the whole recording (183,013 frames); at every hook site the displaced code and the hook run from the same state and the sprite layer is compared with the XOR rule. First full run: 524,499 plots (draw 262,754, erase 261,376, static 369), 1 play-area clear, 123 room draws, 23,345,696 figure bytes and 31,890,999 sprite pixels compared, most sprites 17 at once, 10 still shown at the end, 0 ink pixels past the edges, IDENTICAL; unit cases 1,468 pass; 10 broken builds are caught by the unit cases and nine by the real recording (the tenth, a static caller, was outside its 2,500-frame window until the caller was changed: see Lessons). ROM paths: 0 ROM bytes used. Cell redraws 321,468, of them 224 under a live figure (the original loses that part of the figure's ink, the sprite keeps the whole figure: a small known difference). Figures with ink above the cleared area at a clear: 4.

## Pacing
The game has no frame sync and takes no interrupt, so hook time is slowdown. Modelled, not measured (JNext not run): per call 789 T (plot entry), 137 T (tail), 794 T (clear), 774 T (room draw) at the model's clock; 486,461,684 T over 183,013 frames is 2,658 T per frame, at most 3.8% of a 69,888 T frame, against about 5,500 T for one original plot. The hooks run at 28 MHz and give the speed back at every exit.

## Screen reads
The game reads the screen only through the plotter's XOR and the attribute cells below the player (0xBFB2). The neutralised-paint replay (40,000 frames) and the whole-recording check showed the player's paint is not read back, so no attribute shadow is needed and every pixel and attribute stays the original's.

## Lessons
- [kb lesson.128k-snapshot-may-be-48k-game: evidence extended with Automania] worked: 7FFD/OUT/ROM-fetch census over all 183,013 frames (one pass, 0 ROM fetches, OUT 0xFE only) plus a static scan of OUT opcodes settled 48K in about 12 minutes; extends the kb lesson with Automania.
- [kb lesson.figure-colour-cells-read-back-as-map: neutralised-paint replay added as the test] [card detect.gameplay-screen-readers §Use] worked: before declaring the attribute-shadow class, replay with the figure's colour paint neutralised by putting the old value back in the replay hook after the write (equal instruction count keeps the RZX in sync) and diff the reader's (frame, cell, value) trace: 0 differences in 40,000 frames; extends the lesson with a test that avoids a false stop. Fails if the read result changes the game later than the window.
- [kb lesson.survey-frames-are-where-it-stopped: evidence extended with Automania] failed: the stage-0 note ("5001 frames", "6 unreached callers, GATE CHECK") and the whole-recording survey (GATE OK, all callers reached) disagreed; the 5,001 was only where the first pass stopped. Warning sign: the note's frame count against RZX_LENGTHS.csv (183,013).
- [kb lesson.count-moving-figures-not-plotter-records: second case, a routine pair named painters is the figure] failed: stage-0 classed 0xBB84/0xBC09 as attribute painters, not figures; reading the code showed they are the player's draw and undraw with its own 0x46 colour. Sign: they call 0xB443 with the player's position. Disposition: the player has a colour of its own, so the colour proposal for Wally keeps yellow.
- [local: Automania player paints attribute cells 0x46 and reads the cell below] failed: a reader exactly beside the painted rectangle (aligned y) makes the 0x46 count of reads a false alarm where the room colour is also 0x46; the test needs room colour excluded or the neutralised replay above.
- [kb lesson.xor-parity-not-on-screen: evidence extended with Automania] failed: the first design tracked each plot as a toggle (a plot of a live key = erase) and cleared the table only at the play-area clear 0xD1D0, which fires ONCE in the 183,013 frames (frame 261). The game repaints a room through the room draw 0xF31F (cell decoder 0xBFDE, cell plotter 0xBD57) WITHOUT erasing the old figures, about every 1,000 frames, so stale keys piled up: the model's live set grew from 16 to 52 by frame 12,000 and peaked at 548 (a 32-entry table would overflow, the sprites would be ghosts). Cost: one design change and about 40 minutes of probes. Warning sign: the clear's hit count against the recording length; check every clear point against the whole recording before the table design is fixed. Disposition: kb lesson extended, Design changes below.
- [kb lesson.xor-parity-not-on-screen: evidence extended with Automania] worked: a clear at BOTH 0xD1D0 and 0xF31F, run as a model over all 183,013 frames (probe over the plotter entry, 124 clears: 1 at D1D0, 123 at F31F), keeps the live set at 17 at most (about 8-12 in a room); a second probe of the 400 frames after each of 32 clears found only 21 plots of a pre-clear key, all the player at its own spawn row, none an erase of a stale figure. Applies when a game repaints the whole play area through one routine; it would not when the repaint is partial (then a cell-overlap kill rule would be needed, which makes ghosts of later erases).
- [kb lesson.xor-overlay-needs-no-state: counter-case] failed: a unit scenario that fed distinct keys only passed while the table-search routine had a bug (a mismatch at byte 2 skipped one byte instead of three, so a key sharing a graphic or x with another live key was missed); it was found by the replay, not by the unit cases. Disposition: the unit cases now include keys sharing a graphic, an x or a y with other live keys, erased in another order (cases 'shared key parts'); any engine with a multi-byte key table needs that scenario.
- [kb lesson.return-shortcut-verify: Automania unit cases] worked: an engine-specific unit test through the game's own plotter (every one of 256 graphics at edge and middle positions, then its erase) plus nine to ten broken builds (wrong x, wrong y, never shown, erase not hiding, wrong colour table, clear not emptying, room draw not wiping) caught every broken build in 2.7 seconds, before any replay; the replay then costs minutes, not hours, per iteration.
- [kb lesson.snapshot-trace-128k-paged-memory] failed: rzx.trace(rom=...) raised TypeError on this 128K snapshot, because the paged memory object has no slice support; memory had to be read byte by byte (index loops) in every probe. Disposition: backlog, a toolkit gap in the trace helper (slices on paged memory); the builder's probes work around it with index loops.
- [kb lesson.survey-frames-are-where-it-stopped: census keys] failed: the census (rzx_census style) keys are RETURN addresses of the plotter's callers, not the call addresses; the first table of callers was read as call sites and mismatched the disassembly by 3 bytes. Warning sign: a caller address that is the middle of an instruction. Disposition: the sites table names the return address explicitly (static scenery callers 0xB64F, 0xB6D4, 0xB724, 0xB734 are return addresses, the CALLs are 3 bytes before).
- [kb lesson.negative-control-must-reach-path: Automania] failed: the first full verify (17.5 minutes) PASSED the replay but failed the checks: the negative 'static caller not skipped' broke the first static caller 0xB64F, which the real recording first plots at frame 3209, while the real-recording negatives run only the first 2,500 frames (0 failures, "missed"). One full run lost (about 18 minutes). Fix: break the caller 0xB6D4 (first plot at frame 705). Warning sign: a negative whose broken path was never counted in the window it runs in; find each broken path's first hit frame before choosing it.
- [kb lesson.negative-control-must-reach-path: Automania first-hit probe] worked: a probe that prints the first frame of each path (the four static callers: 705, 706, 706, 3209) takes seconds with an early exit (SystemExit in the hook) and settles which negatives a short window can show.
- [local: Automania reads R as a random source and executes EI though no interrupt is taken] process: the game reads R (LD A,R at 0xB538 and others), so the hooks change its random stream (exec.game_reads_r true: the stream differs, nothing else), and it runs EI at 0xFBC0 in the main loop without any interrupt ever being accepted in 183,013 frames (interrupts stay off through the plotter's DI); the hooks never touch interrupts.
- [kb lesson.scratch-area-zero-run-not-sysvars] worked: a non-zero fill replay (0x5F00-0x2100 bytes poisoned, whole recording, no desync, no change) proved 0x5F00-0x7FFF free in the 48K game: scratch at 0x6000, start tail at 0x6400. Applies to a 48K game whose snapshot has RAM never read; a plain zero check cannot show a read.
- [kb lesson.figure-colour-cells-read-back-as-map: Automania colours] process: colours are one RRRGGGBB per figure type by graphic range (below); they are the finisher's choice for readability, the owner's eye decides. Graphic 169 (callers 0xD225 and 0xD241) was never seen on screen by a person: its green is a guess.
- [none: scratch probes are one-off and duplicate rzx_census] process: the probes (census1/4.py) are scratch, one-off per-instruction hooks; not kept in tools/probes (they duplicate rzx_census with extra hooks); a candidate to extend rzx_census with OUT-port and stack-return capture.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: attempts lost to the room wipe, a weak unit scenario and a negative outside its window; causes design-change and verifier-mistake] three attempts lost; see the failed bullets.
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Design changes
- 2026-12-13 (cause design-change): a FOURTH hook at the room draw 0xF31F (named site local.room.draw, bytes 3A 23 F2 FE 01; the displaced LD A,(0xF223) runs last) does the same wipe as the play-area clear (every figure sprite hidden, the live table emptied). The design before: three hooks (plotter entry, plotter tail, clear 0xD1D0). What showed it wrong: the clear fires once in the recording (frame 261) while the room is repainted without erase plots about every 1,000 frames; the toggle model peaked at 548 live keys. Earlier warning sign: the stage-2 analysis counted D1D0 as the wipe because its hit count was never compared with the room changes. Rejected alternative: kill any sprite overlapping a cell-plotter write (0xBD57), because a later erase plot of that figure would then look like a new draw and make a ghost.

## Colours (RRRGGGBB, one per figure type, by graphic range of the callers)
0 objects (graphics 0-66, 230-240) cyan 0x1F; 1 Wally (163-168) yellow 0xFC, as his own paint; 2 enemies (67-162, 244-255) red 0xE0; 3 robots and room figures (170-229) magenta 0xE3; 4 hazards (241-243) white 0xFF; 5 graphic 169 green 0x1C. The ranges come from the caller families in the recording (probe of which caller plots which graphics), not from seeing the game.

## Not covered
Plotter callers 0xFCB2, 0xFD30, 0xFD3B, 0xFD4E are never reached; ink at x of 241 or more (the plotter spills it onto the next line, no sprite covers it; the verifier counts it); rooms and levels the recording does not enter; menu keys, pause and game over; the four static scenery callers stay on the ULA; the title band reveal 0xF2F2 stays on the ULA. Sprites exist only while figures are plotted (the clears empty them), so the title and menu show none; a pause that keeps figures on screen is not in the recording.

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
- 2026-12-13 stage 3-5 finisher: room wipe, colours, record, full verify (F31F room-draw hook, colours, record, full verify PASSED and stamped (183,013 frames)): about 1.8 h, about 90 tool calls, 3 retries (design-change, verifier-mistake).
