# Nebulus (48K, Hewson tower-climbing platform game)

## Next session
Stage: B1 built (bulk): overlay hooks at the stack plots 0xB7CC (objects) and 0xB67E (Pogo), hide-all at the tower redraw 0xB0A2; B2 next. Inputs: nebulus.z80 (md5 a9fdee5d), nebulus.rzx (md5 e3089810, 105745 frames, first 15000 surveyed). Start with: A1 (design questions), engine unknown (new engine at stage 1).

## Snapshot and start (0b)
48K, PC 0xA232 (RAM), IM 2 (vector 0xBBFF -> 0xBABA -> 0x83CA), DI, SP 0x5FFA, border 0. Plain .nex boot: no proven-safe tail location, converter default used, simulated boot OK. Printer buffer 0x5B00 is read before written (needs keep_printer_buffer).

## Suitability and coverage (stage 0)
Moving figures: likely (97% of frames redraw pixels). GATE: CHECK, 1 CALL site never reached.
- Open call 43325 -> 43717 (0xA93D -> 0xAAC5): none. the survey guesses plotter (read the code), 168200 pixel / 21025 attribute bytes; machine search: 1000474 frames explored from 5 start(s); nearest code run: 28 bytes away at 43353 (0xA959); prompts answered: 102. Disposition: fallback: the text printer 0xAAC5 is not hooked (no site in docs/sites/nebulus.json patches it or its callers), so this call prints its 8 chars to the ULA exactly as the original; dis 0xA939 LD A,129 / 0xA93B LD B,8 / 0xA93D CALL 0xAAC5 / 0xA940 DJNZ: text only, no figure, nothing to convert
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: plotter 0xAAC5 (pixel+attr, 22410 calls) used for text/tiles (callers 0xA9A4, 0xA99C) and sprites (0xAAA7/0xAAB0); block copier 0xA754 (LDIR, 2091096 bytes) shows back buffers written by 0x8CC2, 0x934C, 0x90DA; pace frame-wait, 10195 interrupts in 15001 frames; clash SLIGHT 0.7%.
- inferred: rendering is direct draw plus back-buffer copy; the unreached call at 0xA93D is a second user of the 0xAAC5 plotter.
- unknown: figure types and counts; whether the game reads back screen cells; behaviour of the remaining 90000 frames not surveyed.

## Feasibility (A1, from the code; budgets are B1's to measure)
- Pacing: main loop 0x82A9-0x82C6 waits with HALT at 0x82AC, then redraws the whole tower (0xA760 -> 0xB0A2), the four object slots in depth order (0x8FFA, IX 0x605B-0x605E by IX+36 class 3..0), Pogo (0xA787 -> 0xB636), all straight to the visible screen. Plotters run with DI and SP pointed at graphics (0xB682 DI / 0xB683 LD SP,HL; 0xB7D0 / 0xB7D1); SP restored from (0x6000) at 0xB6FB and 0xB863.
- Removal: the tower redraw rewrites the whole play area every frame (0xB0F1 LD (HL),0 unrolled, 575388 writes each in 15001 frames), so a figure's old pixels are gone before each plot: one sprite per object set at its plot, hidden at the frame's tower redraw (lesson.incremental-draw-engines).
- Constraint: plotters read the screen only to mask (0xB68E LD A,(HL) / AND E / OR D); whether gameplay reads figure pixels is not settled (B1: detect.gameplay-screen-readers; readers 0xB82D, 0xB6BE are the plotters themselves).
- Budget: at most 5 figures a frame from these plotters (4 slots + Pogo), 2 or 3 bytes wide, 8 or 20 rows: well inside the sprite limits; pattern count to be measured in B1 (cost --at 0xB74D).

## Patch plan (STANDARD 4-5)
- Routine 0xB636: figure plotter. Evidence: 0xB691 LD (HL),A
- Routine 0xB74D: figure plotter. Evidence: 0xB7E1 LD (HL),A
- Routine 0xB0A2: other. Evidence: 0xB0F1 LD (HL),0
- Routine 0xAAC5: character printer. Evidence: 0xAB43 LD (HL),A
- Roles: 0xB636 draws Pogo (state 0x60C0-0x60C2, masked AND/OR, 20 rows), one caller 0x82B9; 0xB74D draws the IX object slots (the moving objects on the tower; which types each slot holds is B1's to list; culled by tower angle in 0xB869), callers 0x9013 (depth classes 3..0) and 0x902B (slot 0x605F); 0xB0A2 is the rotating tower and scenery (stays ULA); 0xAAC5 prints the score panel and messages (stays ULA; its unreached caller 0xA93D prints 8 copies of char 0x81, text only).
- Chosen: none: knowledge.py lists 0 eligible cards; the design is a plain one-sprite-per-plot conversion of two masked plotters on a frame that is fully redrawn after HALT, which needs no card. Rejected: patch.xor-overlay-keep-ula (plotters AND/OR, not XOR: 0xB68F AND E, 0xB690 OR D); patch.pixel-ownership (the tower redraw replaces the whole area every frame, nothing keeps figure pixels across frames); patch.ink-rectangle-sprites (figures paint no attributes; their colour is the tower cell they are in).
- Blitter evaluation: not used because the figures go to hardware sprites and the tower redraw stays the game's own ULA code; no copy in the design scope that DDMA would replace. The no-blitter path is the only path (core 3.03.00 DDMA not needed).
- Defaults for this game: 1 every figure a sprite, from both callers of 0xB74D and the one caller of 0xB636; 2 tower, background skyline, score panel and text stay on the ULA; 3 depth follows the game: objects in class order 3..0, Pogo last (in front); 4 colour: figures carry no colour of their own (they take the tower cell's attribute), so the standing answer for no colour applies, one colour per figure type from what the original shows; 5 sprites off on the tower-completed / bonus screens and menus.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: Pogo's shots and flashing objects; which plotter draws each is not yet proven (B1); the standing answer keeps effects as the original.
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"

## Lessons
- [local: Nebulus reads R for its random numbers] worked: hooks keep R with no RAM: LD A,R pushed at entry, LD R,A from it with a fixed delta at exit (both plots and the tower: -6); CMP_R verify passes, so the alt-ROM stateless model still fits a game that reads R.
- [local: the plotters' stack walk fixes the hook site] worked: hooking the LD (sp.save),SP / DI pair before each stack plot gives image, screen address, width and rows in registers; the entry would have needed the plotters' whole set-up again.
- [local: Pogo's plain form starts INC L] failed: first build put Pogo's sprite 8 pixels left (plain form also draws from byte 1); the verify's pixel compare caught it at once (1 run, ~2 min); warning sign: 0xB68C INC L before the loop.
- [tool] failed: sitetable T.accepts(snap) refuses the converter's Z80Snapshot (no machine field), so apply() needs a 48K view object (as el_misterio_del_nilo); cost one run; the template engine.py implies T.accepts works everywhere.
- [none: stage 0 ran the documented survey and aim] failed: nothing failed; the notes file was first written with template text left in Friction and had to be filled before check passed.
- [none: machine aim found no route to the open call] worked: survey over the person's recording plus machine aim ran unattended; 1000474 frames explored without reaching 0xA93D.

## Friction
- reuse: [none: nothing to reuse, engine unknown]
- retries: [none: no attempt lost]
- environment: [none: survey and aim take about 35 minutes together]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.incremental-draw-engines: read (A1 page); applies, the frame is rebuilt after HALT so set at plot, hide at redraw.
- lesson.figure-colour-cells-read-back-as-map: noted; figures paint no attributes here, reads to measure in B1.

## Stage log
- B1: sites table, overlay hooks, engine (verify, units, 5 negatives), 2026-12-20.
- A0: survey + aim + notes, 2026-12-19.
- A1: design from the code (plotters 0xB636, 0xB74D; tower 0xB0A2), bulk mode, 2026-12-19.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
