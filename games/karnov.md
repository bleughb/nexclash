# karnov (48K, Karnov: platform action, tile-cell back buffer copied to screen)

Techniques: `patch.scratch-redirect`, `patch.ink-rectangle-sprites`, `patch.attribute-shadow`

## Next session
Stage: 2 analysis done (gate), verdict HARD: a design exists, one blocker to prove first. Inputs: game.z80 (sha256 34db00ee2405), human recording 10287 frames (whole recording surveyed; the "5,001" in older notes is where the first survey stopped). Level-overlay class: later levels load from tape; scope is this snapshot and recording (first stretch: forest, house, castle wall); between-level pictures and text are kept untouched on the ULA; later levels, bosses past those met, death and menu paths are not covered.
Blocker to prove first: the figure pixel data (table at 0xBE5C: frame pointer = 0xBE5C + type*15 + frame*2) is a compiled stream read by POP DE at 0xA1DB with opcode tokens (attribute colour stores LD (HL),n at 0xA03F-0xA0B6, row stores at 0xA0C2-0xA19A), not plain bitmaps. A build-time decoder of that stream into 16x16 sprite patterns must be written and checked against the plotted pixels before any hook work.
Start with: decode one frame of Karnov (type 0..2, 5x5 cells) by running 0xA1DB tokens, compare with the buffer plot.

## Snapshot and start (0b)
48K, PC 0x87F0 in RAM (game running, not a loader snapshot), IM 1, DI, I 0x3F, SP 0x6E2A, border 0, no inspect warning. Plain game.nex boots in the simulated check (tail at 0x6DCA); the printer buffer 0x5B00-0x5BFF is read before written, so the tail cannot go there and the build needs keep_printer_buffer or another tail address.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixel memory redrawn in 100% of the 100 s analysed, longest still stretch 0 s; the preview shows Karnov (yellow and red) walking and jumping over multi-colour scenery, plus enemies. GATE: CHECK, 3 unreached CALL sites (0x91E4 to 0x91B6, 0x91AB to 0x91AF, 0x929F to 0x92A8). Those plotters draw only the HUD rows (y 0-7 and y 168-191: score, time, inventory icons), so they are text/icon printers: note only. No desync WARNING. Recording is human-made. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: the game builds a frame in a back buffer at 0x6400-0x76FF (4864 bytes touched) and a copier at 0x86D0 (SP set to 0x6400, POP DE / LD (HL),E rows at 0x8783-0x87FF, LDI run at 0x872D) writes it to the screen; this accounts for 6.6M of the pixel writes in the survey.
- observed: the buffer is written by a tile-cell composer at 0xA2A2-0xA2C6 (tile id from a map, pattern table at page 0x77, 19799 runs) and 0xA0C2-0xA19A (stack-pop row blits), plus 0x8A8A-0x8AAE and the 0x8ACD / 0x8B20 pair (82944 writes each).
- observed: 0x91B6 (and 0x91AF, 0x92A8, 0x92B4, 0x933E) write the screen directly in the HUD rows only (121960 bytes for 0x91B6).
- observed: interrupts accepted 1362 in 5001 frames, IM 1 handler reads IY (IY+1, IY+7), never touches slots 1, 3, 5, 6, 7; survey pace "frame-wait".
- observed: 0x8A8A-0x8B20 are NOT figure code: 0x8A8A is a tile writer, 0x8ACD / 0x8B20 are LDIR / LDDR whole-buffer scrolls (0x6500 to 0x6400, 0x1200 bytes; row counter 0x6151) used by the vertical room transition.
- observed: figures are drawn by 0x9F48 (one call per entity record, IY, 0x13 bytes, 48 records from 0x611D down; loop at 0x9EB9 and 0x9EDA). It clips against the scroll position (0x6151 / 0x6176), pops compiled sprite data (SP = frame data) and stores rows into the buffer, with colour-attribute opcodes (ink 1-7, bright 0x40) into an attribute map at 0x5520+cell. Erase is by recompose: 0xA215 marks cells and the tile composer 0xA29D redraws scenery.
- observed: record fields: IY+1 x, IY+3 y, IY+4 width and IY+5 height in cells, IY+8/9 previous x/y, IY+0A flags (bit0 skip draw, bit5 erase pending, bits7/6 select), IY+0B type, IY+0C frame.
- observed (whole recording): plotted entities per frame: max 16, mean about 4.5; types 0-2 and 6 Karnov-size 5x5 cells, types 8 and 10 one-cell objects (5944 plots, the commonest), 13-17,21,23,24 2x2 cells, larger 4x4 to 6x7 cells (types 29, 33, 35, 37, 38 appear later in the recording).
- observed: nothing but the copier and the whole-buffer scroll LDIRs reads figure pixels back; the attribute map at 0x5520 is read by no logic. The only game-logic map read is the tile map at 0x5B00-0x5D3F (0x996F compares tiles to a solid threshold at 0xC009), which figures never write. Attribute reads in 0x5800 (0x938A, 0x9398, 0x9581) are HUD flash toggles. So this is NOT the attribute-shadow class.
- observed: game data lives in the screen pixel area 0x4440-0x461F and pages 0x44/0x45 (read by 0x83A4 script interpreter); the ULA screen must stay as the game leaves it.
- observed: LD A,R at 0x9BF0 / 0x9C13 (3350 executions) is sound noise only, not gameplay.
- observed: pacing: HALT at 0x8637 area, 2716 interrupts in 10287 frames, game ticks every 3-6 frames (gaps: 3 x1285, 4 x1139, 5 x218, 6 x71), so hook time can be repaid.
- observed: identity from own bytes: text at 0x95E0-0x9640 reads Data East USA 1987 and 1988 Electric Dreams Software; 48K, no 128K paging.
- inferred: a cell-map composer means scenery and figures share the buffer: separating figures needs a scratch redirect so their pixels do not reach the screen copy.
- unknown: peak hardware sprites after splitting figures into 16x16 pieces (estimate 16 entities x up to 9 pieces over 128 in the worst frame: needs the decoder); draw order of overlapping entities.

## Patch plan (STANDARD 4-5)
- Chosen: patch.scratch-redirect (render.target.back_buffer true; plot.call_target_redirectable and slot facts to probe in stage 2).
- Chosen: patch.ink-rectangle-sprites (deferred: render.paints_figure_attributes and design.no_figure_clash to probe in stage 2).
- Chosen: patch.attribute-shadow (deferred: attribute writers and readers to probe in stage 2).
- Rejected: patch.xor-shadow, patch.xor-overlay-keep-ula (render.composition.xor unknown, the buffer is a cell composer with block copy, no sign of XOR; untested).
- Rejected: patch.isr-deferral (survey shows the ISR only reads IY and pace is frame-wait; untested need).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: frame-wait, 1362 interrupts in 5001 frames, not yet measured with detect.pacing-structure. Measured: the copier and composer addresses above and the HUD plotter costs (283 to 2247 T per call). Not measured: figure plotter cost, free time per frame, R use. Stage 2 must first locate the figure drawers in the buffer (scan --writers with a figure-only restriction) and probe the attribute writers. Expected difficulty 3: unknown engine, a cell-map composer plus a copier, pacing unmeasured; colour clash likely visible as figures over multi-coloured scenery.

## Design (analyst, 2026-12-13)
- Hook: patch.scratch-redirect, simplest form: JP at plotter.entry 0x9F48 to a hook that reads the record (IY), stages a sprite set from type/frame/x/y (cells to pixels, minus scroll 0x6151/0x6176), and returns without drawing; erase 0xA215 stays (it only recomposes scenery). Commit point: after the second entity loop (0x9EF0), upload staged sprites once per game tick; hide entities not staged. Colours: one per figure type chosen at build (Karnov yellow, enemies by class, 1x1 objects white), proposals only.
- Attribute map writes by figures are skipped with the draw, so cells show scenery attributes; no logic reads them.
- Tail: printer buffer 0x5B00 is the tile map here, not free; the tail needs another proven-untouched span (candidates 0x9C7B-0x9E26 or 0xAE6C-0xB039 from the scan; prove over the whole recording and the start path).
- Pace: plenty (3-6 frames per tick).
- Risks: compiled sprite stream decoder; sprite count against 128 with big (6x7 cell) figures; between-level screens untouched.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: Karnov, walking enemies, flying enemies and bullets seen in the preview; the HUD icons are not figures.
2. Scenery, HUD, score and text stay on the ULA: HUD rows (score, time, K counter, item slots) drawn by 0x91B6 and neighbours.
3. Depth: the game's own rule: no exception known yet (Karnov passes in front of tree trunks and walls in the preview; check behind-scenery items in stage 2).
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): Karnov is yellow and red; ask for any figure that shows only the cell ink.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: none seen in the recording, unknown.
Always ask: bullets and fireballs, explosions, solid or see-through figures, outlines, large bosses and anything the hooks cannot convert.
Also: recording gaps: only the first stretch of the game is shown (forest, house, castle wall); later levels, bosses, power-ups and the death sequence were not reached; keyboard controls not recorded.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [kb lesson.survey-frames-are-where-it-stopped: another game met the same stop point] process: the stage-0 notes said 5,001 frames and rec.rzx covers 10,287; the whole-recording survey is the one to use (out_full), and the plotter table there shows where figures are not.
- [kb lesson.figure-colour-cells-read-back-as-map: counter-case with provenance probe] worked: checked reader and writer sites of every map before choosing a class: tile map 0x5B00 is read (collision) but never written by figures; the figure attribute map 0x5520 is written by figures and read by nobody; so no shadow needed. A scan --writers per candidate range plus a read-provenance probe (last writer pc per address) answered it in two runs.
- [local: this game's plotter hides behind a scroll LDIR pair] failed: the stage-1 lead named 0x8A8A, 0x8ACD and 0x8B20 as figure plotters; they are a tile writer and the two whole-buffer scroll copies, found only by disassembling them. Top writers by count are the scroll and copier, not figures: find figure code from the entity loop (IY records) instead of from write counts.
- [local: compiled sprite stream] failed: assumed figure data is bitmap rows; it is a POP-driven token stream with attribute opcodes, so patterns cannot be read as plain bytes. Warning sign: the plotter does LD SP,HL and POPs then JP to computed targets.
- [local: stream decoder proof, 2026-12-13] worked: the build-time decoder (nexclash/karnov.py parse_stream / plot_cell) was proved by predicting, for EVERY plot the replay makes, the buffer and attribute map after the plot from the buffer before it, and comparing with what the game's own plotter left: 17,263 plots in 10,287 frames equal, 583 bit-0 skips store nothing. The first 1,500-frame run found 2 of 2,045 wrong: x = 255 is -1 (the plotter's JP P tests a SIGNED 8-bit x - scroll), fixed by a signed difference. Applies to any compiled-stream plotter: predict the whole destination, not the figure alone, so clipping and op semantics are proved together; it needs the plotter's pre/post state per call (a before-hook at entry and at the caller's return address).
- [local: the attribute map is not at 0x5520 and IS read] failed: the analyst's notes (and the sites note) put the figure attribute map at 0x5520 and called it read by nobody. The plotter computes (buffer address >> 3) + 0x5520 and the buffer is at 0x6400, so the map is 0x61A0-0x63FF; the flash routine 0x9EF6 reads it (0x42 becomes 0x41 over the last figure's cells). Cost: found only when decoding the plotter's address set-up. Warning sign: a constant in a shift-and-add address calculation is an offset, not the table base.
- [local: figures are flipped in RAM] worked: 0x99EB, called first in the plotter, mirrors the compiled stream IN RAM when the entity's direction bit (IY+0A bit 3) differs from the frame's flag byte (stream address - 2, bit 3) and moves the entity's x by the stored offset nibble. Run on all 65 valid streams it produces exactly the pixel mirror (cells of each row reversed, every data byte bit-reversed) and flipping back restores the original, so one pattern set serves both directions with the sprite X-mirror. Warning sign: the same frame pointer plotted with both directions in a recording.

- [local: figure count versus pattern slots, 2026-12-13] worked: counted chunks, not entities: peak simultaneous hardware sprites in the recording is 29 (limit 128), but the used frames hold 201 distinct non-zero 16x16 chunks (255 over all 65 streams), more than the 128 pattern slots, so a pattern cache is needed; the analyst's note counted only entities (16) and would have missed it.
- [local: composition order and commit time, 2026-12-13] worked: traced one tick with pc probes: erase loop, plot loop, 0x9EF0, 0x8655 and the frame wait run in the first frame; the copier at 0x86D0 runs one or two frames later, after the HALT wait. Sprites committed at 0x9EF0 would show a tick before the copied background, so the commit belongs after the copier return.
- [local: rom reads confine the hook page, 2026-12-13] worked: probed every ROM read over the recording: reads only in pages 0x00-0x15 and 0x3D-0x3E (font at 0x91BF-0x91DB, 0x8224, 0x822D), none in 0x16-0x3C or 0x3F; a hook page in MMU slot 1 must therefore carry the font bytes at 0x3D00-0x3EFF or hold only code below 0x3D00.
## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: disassembly with sna2skool only]
- scratch: [none: no scratch scripts]

## Technique use
- patch.scratch-redirect: no help: chosen from the survey, not exercised before stage 2
- patch.ink-rectangle-sprites: no help: chosen from the survey, not exercised before stage 2
- patch.attribute-shadow: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis gate: HARD, decoder needed): about 1.5 h, about 70 tool calls, 1 user round, usage not found (no Claude Code transcript for this folder: --usage TEXT).
