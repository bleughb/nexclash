# karnov (48K, Karnov: platform action, tile-cell back buffer copied to screen)

Techniques: `patch.ink-rectangle-sprites`, `optimise.pattern-cache`

## Next session
2026-12-24: the sprite build 1.0 does not play on NextZXOS: it hangs at the start. A repair follows ("The ROM's interrupt" below: what a trial build still showed, to be repaired with it). The plain build plays.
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
- observed: figures are drawn by 0x9F48 (one call per entity record, IY, 0x13 bytes, 48 records from 0x611D down; loop at 0x9EB9 and 0x9EDA). It clips against the scroll position (0x6151 / 0x6176), pops compiled sprite data (SP = frame data) and stores rows into the buffer, with colour-attribute opcodes (ink 1-7, bright 0x40) into an attribute map at 0x61A0+cell. Erase is by recompose: 0xA215 marks cells and the tile composer 0xA29D redraws scenery.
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
- Blitter evaluation: not evaluated in this conversion (the analyst's plan to evaluate it at hook costing was not carried out; no blitter case was recorded; the pace was measured with the CPU upload and fits) (docs/DDMA.md).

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

## Design changes
- The analyst's design hooked the plotter entry 0x9F48 and committed at 0x9EF0. Final: the note hook sits at 0x9FB3 (inside the plotter, after the mirror call and the x clip, so the game's own clipping and mirroring run first) and the commit runs after the copier at 0x8710, because the copier shows the buffer one or two frames after the plot loop. Cause: wrong-hook-site (commit).
- Figures are keyed by the stream pointer the frame lookup returns, not by (type, frame): the game rewrites the table entry of type 4 frame 1 at run time (six different streams in the recording). A (type, frame) table drew the wrong picture. Cause: design-change.

## Results (this recording only)
- Peak 30 chunk sprites in one pass, at most 22 distinct chunks per pass; 255 distinct chunks over 69 streams, held as 128 rows of two 4-bit chunks in four data pages, 64 pattern pair slots resident.
- Pace MEASURED on the simulator by the verify (hooks and commit minus the draw code they replace): net cost about 2,300 T per frame on average, worst pass about 40,700 T; the game ticks every 3 to 6 frames (209,000 T and more), so it fits.
- Colours (one per figure type, chosen here, the game gives none): Karnov types 0, 1, 2, 6 bright yellow; one-cell objects white; 2 x 2 cells bright cyan; up to 4 x 4 bright green; larger orange.
- Overlap: sprite number follows the entity loop and a higher number is in front, as the game paints later entities over earlier ones. The game's colour-clash cutout (MASK routine over some scenery inks) is gone: figures always show whole. The hit flash (0x9EF6) is dropped (its address word stays 0, the routine returns at once).
- Sprites off in menus and pause: a wait hook hides them when no plot loop ran since the last wait. Not seen in the recording, covered by unit cases only.
- NOT covered: later levels (loaded from tape), bosses past those met, death, menus, pause, the hit flash, streams the game builds that are not in the snapshot (they fall back to the game's own plot; never happened in the recording).

## The ROM's interrupt (2026-12-24; open)
- 1.0, seen on JNext with NextZXOS's ROM, default build: it hangs in the first frames; the plain build plays. Traced: the frame wait's hook halts with interrupts on (0x211F) while page 24 stands in slot 1; NextZXOS's interrupt routine calls 0x386E (0x004A: CD 6E 38), and the page is empty there. Sinclair's routine calls 0x02BF, so every check on Sinclair's ROM let it through.
- Known way out of the hang: Sinclair's ROM in slot 0 (alternate ROM image 1), the page stays in slot 1. The game also reads 581 ROM bytes that differ in NextZXOS's; they are Sinclair's then. A JP 0x02BF at 0x386E of the page heals the hang too (three versions of the Next's ROM, v2.09 and v2.10 among them, have the same call and the same JP), but not those bytes.
- A trial build with it (not released) started and ran on JNext and OverSpec, and FAILED the independent run on OverSpec:
  - figures stay on the title page after the last life, and on the black page at a life lost: the sprites are not hidden there;
  - the title's lower-case letters are gone. Cause as the tester read it, not checked: 0x3F00-0x3FFF reads 0 in the running build, because the hook page carries the ROM's font only for 0x3D00-0x3EFF.
- The next build must cure all three, and the loss of a life and the end of the game must be played to the title on it: the recording has neither, so the whole replay cannot show them.

## Lessons
- [kb lesson.start-and-interrupt-on-the-nexts-own-rom: a page of the build in slot 1 while the ROM's interrupt runs] failed: the released default build hangs on a Next. The ROM paths check with the Next's ROM names the fault, with Sinclair's it cannot. Sinclair's ROM under the page that stays in slot 1 ends the hang
- [kb lesson.survey-frames-are-where-it-stopped: another game met the same stop point] process: the stage-0 notes said 5,001 frames and rec.rzx covers 10,287; the whole-recording survey is the one to use.
- [kb lesson.figure-colour-cells-read-back-as-map: counter-case with provenance probe] worked: checked reader and writer sites of every map before choosing a class; the figure attribute map is read only by the hit-flash routine, so no shadow is needed.
- [local: this game's plotter hides behind a scroll LDIR pair] failed: the stage-1 lead named 0x8A8A, 0x8ACD and 0x8B20 as figure plotters; they are a tile writer and two whole-buffer scroll copies. Find figure code from the entity loop (the IY entries), not from write counts.
- [local: figure data is a POP-driven compiled stream, not bitmaps] failed: assumed figure data is bitmap rows; it is a POP-driven token stream, so a build-time decoder was needed.
- [local: stream decoder proof, 2026-12-13] worked: the decoder was proved by predicting the whole buffer and attribute map after every plot (17,263 plots exact); x = 255 is -1 (signed difference). Predict the whole destination so clipping and op meaning are proved together.
- [local: the attribute map is at 0x61A0, not 0x5520] failed: the analyst put it at 0x5520 and read by nobody; the plotter adds 0x5520 to buffer address >> 3 (an offset, not a base). Warning sign: a constant in a shift-and-add address.
- [local: figures are flipped in RAM] worked: 0x99EB mirrors the stream in RAM when the entity's direction bit differs from the flag byte at stream - 2 (bit 3); one pattern set serves both directions with the sprite X-mirror; the runtime mirror is the RAM flag XOR the build's flag.
- [local: figure pointer table is rewritten at run time] failed: the first engine keyed figures by (type, frame); the first replay showed 4 of 4 failures on type 4 frame 1 because the game points that entry at six streams. A census of the pointers the lookup returns over the recording plus a scan of the snapshot for complete streams fixed it. Warning sign: the same type and frame with different pictures; count distinct returned pointers before choosing the key.
- [kb lesson.sprite-vs-pattern-limit: the same limit met again] worked: 255 distinct chunks against 128 pattern slots was met by the existing content cache (asm/lib/hlib_pcache.asm, keys from hooklib.pcache_key, CPU upload), found at once through the card and the lesson; only the slot choice (round robin skipping this commit's slots) is the engine's own.
- [local: rom reads confine the hook page] worked: ROM reads only in pages 0x00-0x15 and 0x3D-0x3E, so the slot 1 page carries the ROM font bytes at 0x3D00-0x3EFF.
- [local: ISR is the ROM IM 1 handler] failed: the usual interrupt hook to hide sprites in menus cannot be used (the handler is in ROM at 0x38); a hook on the frame wait with a seen flag does the job. Warning sign: IM 1 and no handler in RAM.
- [local: tail address proven by read-first scan] worked: over all 10,287 frames 0x9C7B-0x9E26 was never read before written, so the start-up tail goes there; a read-first scan per address, not a guess at free memory.
- [local: composition order and commit time] worked: traced one tick with pc probes: plot loop, frame wait, then the copier one or two frames later; sprites belong after the copier return.

## Friction
- reuse: [local: the shared content cache library and the Majikazo engine as structure model, both reused as they are]
- retries: [local: the figure pointer table is rewritten by this game at run time] 1 in stage 2: design-change (figures keyed by type and frame, found by the first replay)
- environment: [none: no environment lesson]
- hand-rolled: [local: the slot allocator and the pointer hash are the engine's own; the library has no slot choice]
- scratch: [local: pointer census, tail probe and pass probe scripts kept in the scratch folder]

## Technique use
- patch.ink-rectangle-sprites: helped: figures as colour sprites, one colour per type; here in 16 x 16 chunks
- optimise.pattern-cache: helped: read the card first as the coordinator asked; the shared library did the upload and key check, the engine only chose slots

## Lesson use
- lesson.sprite-vs-pattern-limit: helped: it named the helper at once

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis gate: HARD, decoder needed): about 1.5 h, about 70 tool calls, 1 user round, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (engine, hooks, record, full verify stamped): about 3 h, about 200 tool calls, 0 user rounds, 1 retry (design-change).
- 2026-12-24 the sprite build 1.0 found broken on NextZXOS (it hangs at the start); a trial repair failed on OverSpec; open.
