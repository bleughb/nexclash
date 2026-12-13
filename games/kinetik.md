# kinetik (128K, Firebird 1987 cave-flying game with XOR-drawn figures)

Techniques: `patch.xor-overlay-keep-ula`, `patch.xor-shadow`, `patch.pace-limiter`

## Next session
Stage: 2 (analysis and design) done: design decided, sites table committed (docs/sites/kinetik.json), engine, hooks and verify NOT written. Inputs: game.z80 (sha256 e5ff290fa152), rec.rzx (34505 frames, the whole recording is the scope; no autosaves); survey in out_full. Start with: the builder writes nexclash/kinetik.py, asm/kinetik_hooks.asm, the registry row, the detector, docs/records/kinetik.json, then `python selftest.py --game kinetik --verify --stamp`.
Open: beam dots as sprites (budget), pace repay at the tick delay, sprite coverage during a plot, end-message window, colour check against the room attributes.

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at C000, screen 5). PC 0xD135 in RAM (game running, not a loader; BASIC is only a 3-line REM/CLEAR stub, no USR). IM 1, DI, SP 0xFF41, border 0. Plain game.nex: tail at 0x5B00 (printer buffer never used); 128K boot not simulated by the survey (observed). Game code sits at 0xC000+ in bank 0, so every scan range there needs the bank0: prefix.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixel memory redrawn through 99% of 100 s; preview.png shows a flying craft and cyan/orange creatures over a coloured cave. GATE: OK (every CALL site to the top plot routines in code that ran was reached). No desync WARNING. Recording is a human recording. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: one routine 0xD7F6 writes 97% of pixel bytes (1335001 bytes, 13907 calls, 5740 T each, 0 block-copy). It XORs graphic words popped through SP onto screen row addresses read from a table at 0xC400-0xC533 (read only, never written); it keeps a 20-byte-per-record list at 0xDBBB (count at 0xDBBA), which looks like an erase-by-redraw queue.
- observed: callers of 0xD7F6 seen: 0xDE33 (via 0xDE47, 3478 calls), 0xD763, 0xF365, 0xD7D7; up to 3 calls per frame, about 1.2 per frame, 9.7% of frame time.
- observed: the plotter writes no attributes; attributes are written by other routines (0xD001 x60, 0xD098 copy, 0xDCB5, 0xEDxx), so figures take the scenery cell colour (clash), as the preview shows.
- observed: no interrupt accepted in 5001 frames, DI throughout: no frame sync, game speed is set by code time. Lowest SP 32 because the plotter uses SP as a data pointer.
- observed: other pixel writers are 0xD098 (room/screen block copy, 6 calls), 0xDCB5 (top HUD panel, y 0-39), 0xD10D and 0xD326 (small 8x8 HUD cells at y 16-23).
- inferred: XOR composition (survey xor yes); figures are a list of records with pre-shifted graphics (shift = x and 7).
- unknown: whether 0xD7F6 also draws the cave scenery pattern (it covers x 0-255 y 8-183), which would mean a figure vs scenery split by graphic record; ROM/paging use; render.target.back_buffer; mem.hook_page_slot_free.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor yes per survey; design.figures_in_front pending the owner's answer; keeps every ULA write so scenery reads stay exact).
- Chosen: patch.pace-limiter (no frame sync, hook time changes speed; hook.faster_than_original to probe in stage 2).
- Chosen: patch.xor-shadow as the fallback only if the overlay cannot separate figures (mem.hook_page_slot_free to probe in stage 2; conflicts with the overlay card, so only one is applied).
- Rejected: patch.preserve-r (exec.game_reads_r is false).
- Rejected: patch.attribute-shadow, patch.ink-rectangle-sprites (render.paints_figure_attributes unknown: to probe in stage 2).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: none external; the game loop time is the pace, so a hook adding time slows the game and needs the pace limiter. Measured: 5740 T per plot, at most 3 plots per frame. Not measured: spare time, scenery vs figure use of the plotter, 128K paging. Stage 2 must first classify the records and callers of 0xD7F6 and probe the 7FFD writes. Expected difficulty 3: one plotter (known entry and four callers), unknown engine, SP-popped graphics, 128K, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the ship and creatures plotted by 0xD7F6 from all four callers (0xDE33, 0xD763, 0xF365, 0xD7D7); the preview shows a craft, orange blobs, cyan bubbles and bullets.
2. Scenery, HUD, score and text stay on the ULA: the cave, the top panel (0xDCB5), score digits and HUD cells (0xD10D, 0xD326).
3. Depth: the game's own rule: none known yet; the original XORs over the scenery, so ask whether figures stay in front of the cave.
4. Colours: the figure's own; one with none: the figures have no attributes of their own (they take the cell colour), so ask: one colour, one per type, or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: unknown, none seen in the recording.
Always ask: bullets and the green dotted shots, explosions, solid or see-through figures, outlines, and anything where the plotter also draws scenery.
Also: recording gaps: other levels and weapons the recording may not reach; the unreached CALL sites (6 of 12 for 0xD7F6) are not flagged by the gate; keyboard controls.
Attach: preview.png, game.nex (plain, hardware test).

## 128K answer (stage 2, measured over all 34505 frames)
A 48K game snapshotted on a 128K machine. No write to port 0x7FFD in the whole recording, 7FFD stays 0x10 (ROM 1, bank 0 at 0xC000); banks 1, 3, 4, 6, 7 never change (bank 7 holds 198 stale bytes); only banks 5, 2, 0 change. No port 0xFFFD/0xBFFD write: no AY. Port use is IN 0xFE (keyboard) and OUT 0xFE (border, beeper bit 4) only; no 0xFF floating-bus read, no Kempston read. No instruction fetch below 0x4000 (the ROM never runs; DI throughout, no interrupt accepted). The sprites need no paging: hook code and state live in bank 5 (0x4000-0x7FFF), always mapped.
Toolkit: survey, scan, replay trace and `z80tonex.convert` (128K path, tail below 0xC000) accept this snapshot (plain .nex built with tail 0x6000). The generic TID verifier and `analyse` refuse 128K (`machine.refuse_128k_rzx`) and `nextboot.check` models 48K start-up only; a new engine brings its own verify module (the precedent `nexclash/renegade128.py` uses SkoolKit's C simulator with 7FFD paging through rzxplay's replay hook). No new shared 128K support is required.

## Drawing model (stage 2; measured = replay, read = code)
- measured: one figure plotter 0xD7F6 (94052 calls, 12 CALL sites, all through a 10-record pool at 0xDBBB, 20 bytes each, free when byte 0 = 0). One call XORs the OLD image (record +10..+19) and the NEW image together: erase by redraw, direct to the screen, no buffer. Image = 16 rows x 3 bytes (16 px wide pre-shifted by x and 7), row addresses from the table at 0xC3B4-0xC533 (entry B at 50482-2B, line 191-B), graphic base 26620 + 384 x type (9 types 0x67FC..0x73FC; shift 0 gives the 16x16 image). Removal is the entry 0xD7D7 (flag 0xD7F0 = 1, blank graphic, then byte 0 = 0).
- measured: x 0-240, B 15-187 (800 plots start above line 40, over the top panel), flag 1 in 173 plots, up to 10 plots per frame. The ship (types 0x67FC, 0x697C) is always record 0; the other seven types use records 1-9.
- measured: a second plotter 0xD10D draws one XOR pixel: the two dotted beams, each a 50-entry FIFO (draw newest, erase oldest); at most 111 pixels live at once. HUD/text writers 0xDCB5, 0xD326, room copy 0xD098 (80 room changes, each followed by the pool clear 0xD753) stay on the ULA.
- read: pacing is code time. No frame sync, no HALT, no floating-bus wait. The main tick calls the delay 0xD135 with DE = 200 (36 T per count) 178739 times (5.2 ticks a frame), so added hook time slows the game unless repaid there.
- Depth: the game has none (XOR over everything); sprites go in front of scenery, HUD included. Sprites over figures: ship on top.

## Screen reads (stage 2; measured)
No pixel is read by game logic: the only pixel reads are the plotters' own XOR read-modify-write. Attribute reads exist (wall and enemy collision, the beams: `attr logic` 280253, `attr open` 122612 reads, compare with 71 = bright white on black) but they read scenery cells: no figure routine writes an attribute (0xD7F6 wrote 2 attribute bytes in 94052 calls, the third byte of a plot at x 240 on line 191, XOR 0). Attribute writers: room copy, HUD panel, 0xD001 fill, 0xF98C flash (XOR over the play area). So no attribute shadow, and the overlay (ULA unchanged) is exact for every read. Not a blocker.

## Design (stage 2)
patch.xor-overlay-keep-ula: the plotters keep writing the ULA, a sprite per pool record covers each figure (slot = record index, pattern = type, x = C, y = 191-B, one colour per type), hidden by the erase entry, the pool clear and the room copy. Beam pixels: sprites by FIFO entry if the budget allows (see RESUME). patch.pace-limiter: the debt is repaid at the tick delay operand. Sites: docs/sites/kinetik.json.

## Not covered (recording scope)
The start menu (START GAME, sound, keyboard / Sinclair / Kempston / cursor, credits at 0xC878), any pause, game over and restart paths, the end message window (text at 0xFE41, shown after the last room), rooms and weapons the single recording never reaches, and the unplayed tail of the 34505 frames (after frame 34080 no figure is plotted).

## Lessons
- [local: XOR plotter pops graphics via SP, so scan shows a very low SP] low SP here is the data pointer, not a stack fault.
- [local: a 128K snapshot can be a 48K game] check the port 0x7FFD/0xFFFD writes, ROM fetches and bank changes over the whole recording before treating it as 128K; here none, so no paging model is needed
- [local: pace by a counted delay] the game's tick ends in a DE-counted delay (0xD135, 36 T a count): hook time can be repaid by lowering that count

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: 128K scan ranges need the bank0 prefix for 0xC000 and above] first scan of 0xC400 failed once until bank0 was named.
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: only run logs in scratch]

## Technique use
- patch.xor-overlay-keep-ula: helped: confirmed by the measured reads (no pixel logic read, no figure attribute write); sprite plan follows its contract
- patch.xor-shadow: no help: fallback only, not exercised before stage 2
- patch.pace-limiter: helped: the debt-repay idea fits the counted tick delay; not built yet

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 4 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 10 tool calls.
- 2026-12-13 stage 2 (analysis and design: 48K game in a 128K snapshot, overlay design, sites table, no build): about 2 h, about 90 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
