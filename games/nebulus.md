# Nebulus (48K, Hewson tower-climbing platform game)

Techniques: none (no card: a one-sprite-per-plot overlay of two masked plotters on a frame the game rebuilds after HALT)

## Next session
Stage: B2 redo (bulk, 2026-12-21, current defaults): overlay hooks at the stack plots 0xB7CC (objects) and 0xB67E (Pogo), hide-all at the tower redraw 0xB0A2 and in the wait screens 0x9CF4; figures solid inside the game's own mask with the mask surround in the cell's paper (outline on by default; NXC option `No figure outlines` gives the build without it); depth in draw order; ink and paper of the cell each figure is in. Beta release next; B3 (full replay) is the optional upgrade. Inputs: nebulus.z80 (md5 a9fdee5d), nebulus.rzx (md5 e3089810, 105745 frames, first 15000 surveyed). Start with: A1 (design questions), engine unknown (new engine at stage 1).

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
- Figure outline: mask: both plotters AND a mask before they OR the ink (0xB68F AND E / OR D, 0xB7DF); the mask clears a ring of paper round each figure, which the sprites show in the cell's paper (on by default; the NXC option `No figure outlines` (nexclash/figoutline) is the same hooks with the surround and the holes left clear, nebulus_nooutline.nex)
- See-through: yes: only through the holes the game's own masks leave inside a figure (Pogo's one-pixel gaps beside his eye, the window of the ring objects): the plotters keep the background there (AND mask, 0xB68F / 0xB7DF), so the original shows the tower through them; everywhere else each figure is solid inside its mask with the paper surround, and the sprites show exactly the original's pixels (the verify's two truth runs)
- Defaults for this game: 1 every figure a sprite, from both callers of 0xB74D and the one caller of 0xB636; 2 tower, background skyline, score panel and text stay on the ULA; 3 depth follows the game: objects in class order 3..0, Pogo last (in front); 4 colour: figures carry no colour of their own (they take the tower cell's attribute), so the standing answer for no colour applies, one colour per figure type from what the original shows; 5 sprites off on the tower-completed / bonus screens and menus.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: Pogo's shots and flashing objects; which plotter draws each is not yet proven (B1); the standing answer keeps effects as the original.
- Colours (the cell's paper for the mask surround, the cell's ink for the figure; standing answer 4, "what the original shows on screen at that moment"; figures take the tower cell's colour, which differs by tower: over the recording bright cyan 37%, green 32%, white 16%, yellow 15%): each figure, at each plot, in its cell's colour (the box's first corner cell with an ink other than black, else the top-left; 97.7% of 14838 plots in 20000 frames have one colour, the rest mix it with black). Each sprite group has its own palette offset.
- Pace start: 0
- Look moment 1: same tower and floor as the original; Pogo solid white with his black eye and paper rim, in front of the tower, nothing left behind
- Look moment 2: same room; Pogo and the ball above the tower's left edge are solid with a paper rim; the original's picture is one frame later, mid-redraw, so it shows only the ball's lower half
- Look moment 3: same tower; Pogo at the floor's edge solid, in front, his colour as the original; no stray sprite
- Look moment 4: same level at the tower-done transition; the build's picture is an earlier instant (the tower sinking, no figure shown), the original's Pogo in the sub at the base: no figure to compare, no sprite left behind
- Pace pass: 0x82B0
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-20, pace 0.99 (simulator) is below 1.00 of the original: it passes the 0.95 minimum, but the hooks are to be made faster when next open; plan: the tower redraw (0xB0A2, after the HALT) at 28 MHz in a pace window padded to the original's time less the plots' hook time (the hooks have no RAM and the alt ROM ~40 bytes free: needs a RAM page for the window state)
- Look: agent-judged 2026-12-20, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 0.99 (simulator); defer-to-owner (the owner may overturn it)
- Look: 2026-12-20, "3 looks - just process with a look - we can test later. provides sprites are a single colour that can be differentiated from the bacikground, it's ok."
- Look owed: 2026-12-20, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## Results
- B2 redo (2026-12-21, solid figures): verify over 20000 frames: 9619 object plots, 5262 Pogo plots, 6348 tower redraws, 6359 sprite set checks, every sprite pixel against the game's own plot (ink on a screen of 0, mask without ink on a screen of 0xFF) and both palette entries against the cell: IDENTICAL; units (object 288, Pogo 48, tower 8, wait 4) ok; 11 of 11 negative controls caught (new: outline missing, surround colour not written, Pogo shifted form read as plain words). Visible colour cells checked 82567, still a figure colour 0, original 0. `selftest --quick 2000` and `--quick 20000` PASSED. Bulk look: checklist a-g passed (see-through set for the masks' own holes only).
- B2 (2026-12-20): verify over 6000 frames: 3493 object plots, 1428 Pogo plots, 1860 tower redraws, 4 wait screens, 4921 depth order checks, every sprite set against the game's own plot: IDENTICAL; units (object 96, Pogo 16, tower 8, wait 4) ok; 7 of 7 negative controls caught. `selftest --quick 2000` PASSED.
- Visible colour cells (visiblecheck.report in auto): method: attribute writes of every plot event, original and hook build, over the cells each figure's pixels show in (the replay); cells checked 27093 (6000 frames); still a figure colour 0; original 0, because the plotters 0xB636 / 0xB74D store pixels only: a figure takes the tower cell's colour, so no cell ever holds a figure colour.
- Default 1: met: both figure plotters hooked at their stack plots (0xB7CC objects from callers 0x9013 / 0x902B, 0xB67E Pogo); the open call 0xA93D is the text printer.
- Default 2: met: tower, skyline, score panel and text stay the game's ULA drawing (no write of the game changed; the verify compares memory at every hook).
- Default 3: met: sprites in the game's draw order (class 3..0 slot 4*(3-c), the last slot 16, Pogo 20-23; NR 0x15 = 1 puts the higher number on top); the verify fails a later plot behind an earlier one (4921 checks) and a negative control puts Pogo in group 0.
- Default 4: met: each figure in the colours the original shows it in at that plot (Colours line above): ink pixels in the cell's ink (palette entry 1), the mask without ink in the cell's paper (entry 2); the verify checks both entries against the cell at every plot, and two negative controls leave one or the other unwritten.
- Solid figures (2026-12-21 default): met: each sprite pixel is the original's: ink where the plot sets a pixel (its run on a screen of 0), paper where it clears one (its run on a screen of 0xFF: the mask), transparent elsewhere; Pogo's shifted form covers screen bytes 0-3 (its mask reaches bytes 0 and 3); negative controls: outline missing, surround colour not written, shifted form read as plain words.
- Default 5: met: sprites_off at 0x9CF4 (the wait routine of the messages, tower-done and bonus screens) and the tower redraw hook turn every figure sprite off.
- Not covered: Pogo's lift bar (drawn after 0xB6FB) stays the ULA's; whatever the screens behind the wait routine draw stays the original's ULA drawing, sprites off (standing answer d); Pogo's shots and flashing objects follow the plotters they use (effects as the original).

## Pace
- B2 redo (2026-12-21): 331 / 327 passes, 0.99 (no keys and held K:LEFT,K:FIRE); busy T a pass 228622 -> 238954 (the mask plane costs more: 0.98 before the empty-byte skip). Per hook over 20000 frames (28 MHz T): object 9619 calls, 0.48 a frame (worst 5), 36181 T a call, 228 pattern bytes; Pogo 5262, 0.26 (worst 1), 55409 T, 477 bytes (the shifted form is 32 pixels wide: 4 patterns); tower 2747 T; wait 2741 T; worst frame 236448 T (29556 at 3.5 MHz), 1664 pattern bytes.
- Blitter evaluation (B2 redo): CPU: about 230 pattern bytes a frame (worst 1664) in blocks of 128, each built from two image planes (mask, ink) by shifts: no byte copy DMA could do; below the crossover.
- Pace report (toolkit simulator, 1500 frames, start key 0, pass 0x82B0): no keys 331 / 327 passes, 0.99; held K:LEFT,K:FIRE 0.99; busy T a pass 228622 -> 234304. The IM 2 handler (0x83CA) only does EI / RETI: interrupts just wake the HALT, so a longer DI inside a plot cannot slow a game clock or music.
- Per hook over 6000 frames (T counted by the simulator; the hooks run at 28 MHz, so / 8 for 3.5 MHz time): object 3493 calls, 0.58 a frame (worst 5), 20109 T a call, 231 pattern bytes a call; Pogo 1428, 0.24 (worst 1), 20754 T, 256 bytes; tower 1860, 0.31 (worst 1), 2747 T, 0 bytes; wait 4, 2741 T, 0 bytes; worst frame 120113 T (15014 at 3.5 MHz), 1408 pattern bytes.
- Blitter evaluation: CPU: 196 pattern bytes a frame (worst 1408) in blocks of 128 (one 4-bit 16x16 pattern), each byte expanded from the game's 1-bit image through a nibble table, which DMA cannot do (it moves bytes, no bitmap expansion: docs/DDMA.md 12-25); no copy or fill in the hooks; below the crossover.

## Lessons
- [kb lesson.solid-figure-from-two-plot-runs: added in this diff] worked: an AND-mask / OR-ink plotter gives its solid shape with no extra data: run its own plot on a screen of 0 (set pixels: ink) and on a screen of 0xFF (cleared pixels: mask without ink); a 4-bit sprite with ink 1, mask 2, else 0 is the original's look, the paper surround included; the shifted form of a figure can have its mask one byte wider each side than its ink (Nebulus Pogo 0xB6BC), so the sprite's box follows the mask, not the ink.
- [kb lesson.alt-rom-space-shift-loop: added in this diff] failed: a nibble lookup table for the 4-bit expansion did not fit the alt ROM's free area (0x386E-0x3CFF) once a second plane (the mask) was added; a shift loop (2 bits a pixel, SLA / RLA) is 24 bytes against 60 + 32 of table, and a skip for an empty byte (4 zero OUTs) won the pace back (0.98 -> 0.99); warning sign: `ROM hooks too long` at build.
- [local: Nebulus draws objects by depth class] failed: B1 gave each slot a fixed sprite group (slot n 4+4n, Pogo 0-3) and its header said sprite 0 is on top; with NR 0x15 = 1 the higher number is on top, so Pogo sat behind every object; found reading the setup against lesson sprite-order-and-layers in B2 (no run lost); warning sign: a depth comment that names the sprite number instead of the register value.
- [local: Nebulus draws objects by depth class] worked: group from the game's own draw order (IX+36 class 3..0 -> 4*(3-c), last slot 16, Pogo 20) needs no RAM in the stateless alt-ROM hooks; the verify checks each plot is in front of the earlier ones.
- [local: wait screens keep stale sprites] worked: one CALL site in the wait-for-frames-or-key routine (0x9CF4, 6 callers) turns the sprites off on every message / tower-done / bonus screen; found by a replay probe listing stretches over 3 frames with sprites shown and no tower redraw (7 in 105745 frames, all in 0x9CF0-0x9CF7).
- [local: fixed in this engine's verify (nexclash/nebulus.py)] failed: the verify flagged `jump into a patched instruction` at 0xB7D0 from frame 4837: an interrupt taken between LD (nn),SP and DI returns into the displaced pair; quick 2000 never reached it, a 6000-frame run did (one run, ~4 min); fixed by accepting a RET of the IM 2 handler landing on the pair's second instruction (the hook keeps the same boundary); warning sign: a displaced pair that is not under DI.
- [none: fixed in the toolkit since (B2 out/ refresh, #641)] failed: the B2 check's pace report and bulk look read FOLDER/out, which only B1's check builds: B2 passed on the stale B1 build (white sprites, no wait hide); remade on the B2 build the look parks on colour; cost one check and a manual remake; warning sign: run/out timestamps older than the last asm edit.
- [local: Nebulus figures take the tower colour] failed: one colour a figure type (the most common, bright cyan) showed a colour tower 1 never does; the bulk look parked; standing answer 4 means the colour at that moment, so each plot now writes its cell's colour to its group's palette entry; cost one look and a rebuild.
- [none: fixed in the toolkit since (mkrecord keeps line endings, #641)] process: mkrecord.py rewrote games/nebulus.md with CRLF line endings while adding nothing (autocrlf checkout is LF); restored with git checkout; cost one diff read.
- [local: Nebulus reads R for its random numbers] worked: hooks keep R with no RAM: LD A,R pushed at entry, LD R,A from it with a fixed delta at exit (both plots and the tower: -6); CMP_R verify passes, so the alt-ROM stateless model still fits a game that reads R.
- [local: the plotters' stack walk fixes the hook site] worked: hooking the LD (sp.save),SP / DI pair before each stack plot gives image, screen address, width and rows in registers; the entry would have needed the plotters' whole set-up again.
- [local: Pogo's plain form starts INC L] failed: first build put Pogo's sprite 8 pixels left (plain form also draws from byte 1); the verify's pixel compare caught it at once (1 run, ~2 min); warning sign: 0xB68C INC L before the loop.
- [local: worked round in this engine's apply() with a 48K view] failed: sitetable T.accepts(snap) refuses the converter's Z80Snapshot (no machine field), so apply() needs a 48K view object (as el_misterio_del_nilo); cost one run; the template engine.py implies T.accepts works everywhere.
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
- lesson.incremental-draw-engines: used: read on the A1 page; the frame is rebuilt after HALT so set at plot, hide at redraw.
- lesson.figure-colour-cells-read-back-as-map: no help: figures paint no attributes here, reads to measure in B1.

## Stage log
- B2: depth in draw order, wait-screen hide, measured colour, visible-colour report, cost and blitter numbers, record, 2026-12-20.
- B1: sites table, overlay hooks, engine (verify, units, 5 negatives), 2026-12-20.
- A0: survey + aim + notes, 2026-12-19.
- A1: design from the code (plotters 0xB636, 0xB74D; tower 0xB0A2), bulk mode, 2026-12-19.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B2 (B2 redo: solid figures inside the game's mask with the paper surround, outline NXC option, see-through only through the masks' own holes, 11 negatives): about 110 tool calls, 2 user rounds, survey skipped: B2 redo: the stage-0 survey stands.
