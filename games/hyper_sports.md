# Hyper Sports (48K, Imagine multi-event athletics game)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 (the full verifier), session 2 (2026-12-22): every event hooked (the weightlifter and the new-screen hide-all added, the pixel dots proven scenery), the pattern upload made about 2.5 times faster, figures solid across each row; verify IDENTICAL, look a-g pass, selftest quick passes; then the B2 check. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 65278 (0xFEFE); IM 2, DI, I = 0xFD; up to 16 bytes below the interrupted SP; border 0. Plain: hyper_sports.nex: tail at 0x5C59 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (36 bytes the game reads there, first 0x5BA7); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): stack in the printer buffer (0x5B00 strategy unavailable). Handled by: not yet (stage A1); the plain build keeps 0x5B00-0x5BFF.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 76% of 317 s); preview shows swimming and archery only. GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable (only swimming and archery recorded; other events not covered)

## Observations (basis; scope: this recording)
- observed (A1, whole recording, 110914 frames, census of plotter entries by caller in 2000-frame buckets): the recording reaches all six events, four times round: swimming, skeet shooting, long horse (vault), archery, triple jump, weightlifting (sheet: frames 20000-110000 at 10000 steps).
- observed: figure drawers per event: swimming 0xB7FF (JP table 0xB0C4) from 0x8CC5, an overwrite block copy through 0xB38A of frames listed at 0x958C (43,028 calls); skeet 0xB51C (callers 0x8042, 0x81E2, 0x856F, 0x810C) erases then draws each object with the XOR plotter 0xB59E (16 x 8) or 0xB5C1 (16 x 16); long horse and triple jump 0xBA60 (AND-NOT erase of the old frame) then 0xBA22 (OR draw) fed by an SP stream (vault callers 0xAAC7/0xAADD, 0xAB05/0xAB16, 0xAB2D/0xAB3E; triple jump 0x6DBA/0x6DD0), with 0xB9B4 (60 single bytes from the lists at 0xFF85/0xFFFD, erased and redrawn; callers 0xA453, 0x6810); archery 0xB6E7 (AND-NOT erase) then 0xB6D0 (OR draw) of 3 x 8 blocks (callers 0x9CBB/0x9D05, 0x9DE2/0x9BBD, 0xBB65/0xBB8C); weightlifting: a back buffer 0x9800-0x9AFF (8 bytes x 96 rows): 0x788C clears it, 0x78DC draws 13 parts (records at 0xFF14, 3 bytes each) with the masked writer 0x796E (AND mask, OR graphic), 0x78A1 (callers 0x752E, 0x7B37) copies it to the screen at row 72, column 12 by an SP stream.
- observed: 0xB504 is the random number generator (1.4 million calls from 0xB73E), not a plotter; 0xB2B7 is the text interpreter that prints through 0xB1BC.
- observed: R as a flag: 0xBA3B LD A,R / 0xBA3D JP M picks 4 or 6 bytes a row in 0xBA22; 0xB928 LD A,R / 0xB92A JP P in 0xB8FA; LD R,A at 0xAAB4, 0xAACA, 0xAADE, 0xB90D, 0xB93C, 0xBA07, 0x6DBD.
- observed: interrupts: IM 2 handler 0xFEFE calls 0x5C1A every frame and runs 871 distinct instructions; it reads the interrupted IX and IY, so a hook running with interrupts on keeps IX, IY and 18 bytes of stack.
- inferred: the survey's "0xB59E draws the swimmers" is wrong: 0xB59E runs only in the skeet buckets (frames 2000-8000 of each round); the swimmers are the 0xB7FF blocks (x 96-143, y 64-175).
- resolved (B1/B2): 0x796E and 0x78A1 censused over the whole recording (B1 findings); 0xB9B4 is scrolled scenery (B2 results); 4 UNPROVEN screen writers 0x9F25, 0x9F34, 0x9F37, 0x9F46 never ran (0x5BD3 once, frame 110863).

## B1 findings (whole recording, 110914 frames, `nexclash.py scan --writers`)
- observed: no instruction reads or writes 0x2000-0x3FFF over the whole recording: the alt ROM image holds every hook; the A1 stub span 0x5E0C-0x7F43 is not free (339 bytes untouched; weightlifting and triple jump code run there).
- observed: the tail 0x5C59-0x5CD9 is read by the text interpreter (0xB1EF, 0xB21D/0xB21F); 0x5B00-0x5BFF kept (lowest SP 0x5BA5).
- observed: 0x9800-0x9AFF is shared scratch (18 writers, among them the text interpreter's fill 0xB30D and the colour-screen copy's source): the weightlifter comes from local.lift.copy only.
- observed (refs): 0xB59E only from 0xB56F/0xB592 (self-modified CALL operands); 0xBA22, 0xBA60, 0xB9B4 only via the JP table 0xB0F7, 0xB0FA, 0xB0F1; 0x78A1 from 0x752E and 0x7B37.
- inferred: R bit 7 is constant through an athlete call's rows, so the row width is fixed per call by the caller's LD R,A; hook sites avoid the DJNZ targets 0xB5A0 and 0xB5C3.

## B2 results (B1 + B2 sessions 1-2; verify window 27001 frames)
- observed: hooks (alt ROM image, stateless, interrupts on): archery local.archery.draw/erase (figure by the caller's return, 3 x 6 sprites); swimmers at local.swim.jp 0xB80C (lane loop return 0x8CC5 + lane line D 64/96/128/160 names the figure; 0x8F86 and 0xB7F6 static blocks stay ULA); skeet through the plotter table local.skeet.plotters 0xBD65 the game copies into the CALL operands every frame (the XOR sights stay see-through, approved); athletes at local.athlete.draw/erase (figure by return; 6 bytes a row when R bit 7 is clear); weightlifter at local.lift.copy entry (the 8 x 96 back buffer at line 72, x 96 as 24 sprites, every caller 0x7531/0x7495/0x74BC); hide-all of all 112 sprites at local.attr.show 0xB47C, the colour-screen copy run once at every new screen (frames 35, 410, 3279, 7609, 10818, 18312, 23380, 27067 ... of the first 28000, never inside an event's play).
- observed: local.pixels.plot 0xB9B4 is scenery: one call a frame rotates all 60 single-bit dots one pixel (0xB9E9 RLCA) only when the run-up speed accumulator 0xFE15 minus (IY+21) borrows: the stadium background scrolled by the runner's speed; it stays on the ULA (default 2).
- observed: sprites: archery 18, swimmers 12, skeet 10, athletes 48, weightlifter 24 = 112 of 128.
- observed: alt ROM layout: smear tables fillr / filll 0x2E00, identity 0x3000 (skeet, no fill), 4-bit expansion tables 0x3200-0x35FF, code 0x3600-0x3CBD; the whole-recording scan shows the game never reads or runs 0x2000-0x3FFF.
- observed: solid fill: every figure but the skeet objects is solid across each row between its first and last ink pixel (`side` checks the row left and right of each sprite's 16 pixels); the model fills the same. A fill inside each sprite's 16 pixels left 3-12 see-through pixels a moment where a gap crossed a sprite boundary (look c, frame 1226 row 132 x 135-137).
- observed: verify over 27001 frames IDENTICAL (final build): 10188 draw, 10236 erase, 9510 swim, 15934 skeet, 11088 athlete, 645 lift, 16 hide-all hooks; 25382034 sprite pixels; units 48 draw / 72 erase / 48 swim / 48 skeet / 48 athlete / 48 lift / 12 hide-all at four speeds; 11 of 11 negative controls caught; visible colour: 956221 cells checked, 0 uncovered, 760520 lit in the original.
- observed: pace per call (28 MHz T, patched minus original, final build): archery draw 40434, erase 1060, swimmer 27667, skeet 6453, athlete 41804, weightlifter 408556, hide-all 6350; 56141 a frame over 27001 frames (about 7018 T at 3.5 MHz, 10.0%); worst frame a weightlifter copy (about 51070 T at 3.5 MHz). Strict-window pace (`nexclash.divergence`, the Pace inputs, 1500 frames, 673 passes): table build 0.999, per-sprite fill 0.995, final 0.986; 22 UNKNOWN divergences (R at frame 820; 0xFE38 from the keyboard reader under the IM 2 handler): advisory. Speed leads: the row-span scan per sprite row, the weightlifter's 3072 bytes a copy.
- observed: look (bulkmode.capture + judge_items, the Pace inputs, final build): LOOK CHECKLIST a-g all pass at 4 moments.
- Look moment 1: frame 1226 (build 1241): the same pool, HUD and records box; the four swimmers solid white over the cyan lanes with no hole; lane lines and numbers as the original; nothing left behind.
- Look moment 2: frame 1526 (build 1541): the same screen; the swimmers moved on, each a solid white sprite in the original's ink; the blue start block and the lane ropes unchanged.
- Look moment 3: frame 1826 (build 1841): the same screen; the swimmers in their lanes, solid, the front one over the lane line as the original draws it; no trace where they were.
- Look moment 4: frame 2126 (build 2141): the same screen, clock at 0'24"; the four swimmers solid white, the blue lane numbers scrolling as scenery; HUD unchanged.
- Pace start: 30:1; 65:G; 69:G; 73:G; 77:G; 81:G; 85:G; 89:G; 93:G; 97:G; 101:G; 105:G; 109:G; 113:G; 117:G; 121:G; 125:G; 145:G; 165:H; 177:G; 181:G; 185:G; 205:H; 217:F; 221:F; 241:H; 253:G; 257:G; 261:G; 265:G; 269:G; 273:G; 277:G; 281:G; 285:G; 289:G; 309:G; 325:H; 920-925:H
- Pace keys: F,G
- Pace pass: 0x8BF9
- Pace pass why: 0x8BF9 is the swimming game loop right after its HALT (0x8BF8): one pass a frame; start keys = the recording's own key reads to the dive (frames 30-925); held F,G keep swimming; `runner.py dryrun`: 600 of 600 passes, original and build, from frame 821. Not 0xB112: in swimming only the IM 2 handler calls it.
- Blitter evaluation: CPU: at most 3072 pattern bytes a frame (a weightlifter copy; 4 swimmers 1536, an athlete draw 1536, an archery draw 768) in blocks of 128 a sprite, each byte made on the way out by a table look-up from the 1-bit graphic, so there is no source block a DMA copy could take (a staging buffer needs a writable page the stateless alt ROM hooks do not have); below the crossover for the per-figure sends (lesson.blitter-tiny-copies-cpu); candidate for a later round: the weightlifter's 3072 bytes through a staging page and one DMA burst, estimated saving about half of its 408556 T a copy (28 MHz); not built here.

## Patch plan (STANDARD 4-5)
- Routine 0xB38A: screen copier. Evidence: 0xB393 LD (HL),A
  (row copy of a C x B block from DE to the screen address 0xB65B makes; 0xB7FF, JP table entry 0xB0C4, feeds it the swimmer frames from the table at 0x958C, A = frame)
- Routine 0xB59E: figure plotter. Evidence: 0xB5A2 LD (HL),A
  (XOR plotter, 2 bytes x 8 rows, 0xB5A1 XOR (HL); called twice per object by 0xB51C: erase at the old place 0xB56F, draw at the new 0xB592; the shift routine and both screen addresses are self-modified operands 0xB566-0xB56C, 0xB589-0xB58F)
- Routine 0xBA22: figure plotter. Evidence: 0xBA2C LD (HL),A
  (OR plotter: graphic popped from an SP stream, 4 or 6 bytes a row chosen by R bit 7 at 0xBA3B LD A,R; SP saved at 0xBD75)
- Routine 0xBA60: erase. Evidence: 0xBA6B LD (HL),A
  (AND-NOT of the previous frame from the same SP stream, called just before 0xBA22)
- Routine 0xB9B4: pixel plotter. Evidence: 0xB9E7 LD (HL),A
  (60 single screen bytes, AND-NOT erase then OR at 0xB9FC LD (HL),A, positions double-buffered at 0xFF85/0xFFFD; 0xBA0A path ORs 120 bytes)
- Routine 0xB6D0: figure plotter. Evidence: 0xB6D9 LD (HL),A
  (OR block, B bytes x C rows; the archery figures)
- Routine 0xB6E7: erase. Evidence: 0xB6F1 LD (HL),A
  (AND-NOT block, the same layout as 0xB6D0, called before it)
- Routine 0x796E: back buffer writer. Evidence: 0x7982 LD (BC),A
  (weightlifter parts into 0x9800-0x9AFF: 0x797E AND (HL) mask, 0x7980 OR (HL) graphic; buffer, mask and graphic pointers are self-modified operands 0x7972-0x7978)
- Routine 0x78A1: screen copier. Evidence: 0x78B2 LD (HL),E
  (the 8 x 96 buffer popped from SP = 0x9800 to the screen at 0x4860 by way of 0xB65B; SP saved at 0x7DF6)
- Routine 0xB1BC: character printer. Evidence: 0xB1C0 LD (HL),A
  (8 bytes a cell; 0xB1BF is a self-modified slot set by 0xB2AC from the table at 0xBD61; text, HUD and scenery cells through 0xB20F)
- Routine 0x87A0: attribute writer. Evidence: 0x87AE LD (HL),A
  (keeps paper/bright, sets ink C for 2-cell rows; skeet)
- Routine 0xD222: attribute writer. Evidence: 0xD234 LD (HL),A
  (bright-ink cycler over 0x5880-0x5AFF: an effect, kept as the original)
- Routine 0x9179: rectangle filler. Evidence: 0x9181 LD (HL),0
  (clears a 2-byte column, 32 rows; swimming)
- Routine 0x9478: scroller. Evidence: 0x9484 LD (HL),A
  (OR with wrap inside the row; swimming pool lines, scenery)
- Routine 0xB8FA: scroller. Evidence: 0xB962 LD (HL),A
  (4 track marks, AND-NOT and redraw 6 rows each; R bit 7 picks the move at 0xB928; scenery)
- Settled at A1: exec.game_reads_r true (0xBA3B LD A,R, 0xBA3D JP M; 0xB928 LD A,R, 0xB92A JP P; the game sets the flag with LD R,A at 0xAAB4, 0xAACA, 0x6DBD); render.composition.xor true for skeet only (0xB5A1 XOR (HL)); render.target.back_buffer false for five events (the plotters store to the screen address 0xB65B returns), true for weightlifting (0x796E writes 0x9800-0x9AFF, 0x78A1 copies it). Left for B1: render.paints_figure_attributes, screen.gameplay_reads_figure_pixels, 0xB9B4's objects.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xBA3B LD A,R then 0xBA3D JP M; every hook keeps R exactly and never runs LD R,A). Rejected: patch.xor-overlay-keep-ula (owner rule: every moving figure a sprite; the XOR plotter is only one of five); patch.xor-shadow, patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect (mem.hook_page_slot_free false); patch.hybrid-display-replacement (routine.display_only_effects not settled; scenery stays on the ULA); patch.figure-glide and patch.inbetween-views (original pace this round). Own design: the plotters run unchanged (screen bytes identical to the original); a sprite per object is set at each draw call (0xB7FF, 0xB59E draw half, 0xBA22, 0xB6D0, 0xB9B4 OR half; the weightlifter from the buffer 0x9800-0x9AFF, mask included, at the copy 0x78A1) from the graphic the call names, and hidden at its erase call (0xB59E erase half, 0xBA60, 0xB6E7, 0xB9B4 AND-NOT half) and at every screen clear and event change (lesson incremental-draw-engines).
- Memory plan (B1: superseded by the B1 findings: alt ROM image 0x2000-0x3FFF, whole recording untouched): hook stubs in 0x5E0C-0x7F43 or another span the whole-recording scan proves untouched (the survey's 15,872 frames are not enough: the events after archery run code at 0x6700-0x7C12); bodies in a Next bank paged in by the stub (no free 8K slot). The start-up tail at 0x5C59 must be proven untouched over the whole recording, else card patch.tail-restore at B1; 0x5B00-0x5BFF kept (stack in the printer buffer, keep_printer_buffer).
- Blitter evaluation: not used because each plot is small (median 47 pixel bytes for the swimmer block, 16 to 48 for the others) and the sprite patterns need 1-bit graphics expanded to 8-bit pixels, which the blitter cannot do; below the CPU crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 DDMA gate; the CPU path is the only path.
- Default 1: met: every moving figure becomes a sprite (B2 verify, 27001 frames, sprite layer against the model at every hook): the swimmers (local.swim.jp from the lane loop 0x8CC5), the skeet sights and clays (local.skeet.plotters: every 0xB51C object by IX), the vaulter and triple jumper (local.athlete.draw / erase, callers 0xAADD, 0xAB16, 0xAB3E, 0x6DD0), the archery figures (local.arch.draw / erase, callers 0x9BBD, 0x9D05, 0xBB8C) and the weightlifter (local.lift.copy, every caller); the 0xB9B4 dots are scenery (B2 progress session 2: all 60 scrolled together by the run-up speed), and the 0x8F86 block (9 draws in 2400 swimming frames, never erased) and the 0xB7F6 blocks (screen set-up) are static pictures: ULA.
- Default 2: met: scenery, the scrolling pool lines and track marks, the HUD, score, records table and text stay on the ULA (0xB1BC, 0x9478, 0xB8FA, 0x9179 unchanged).
- Default 3: met: depth follows the original's draw order, the later plot in front.
- Default 4: met: one colour per figure type, the ink the original shows in the figure's cells at the plot (swimmers, sights, clays, athletes, arrow); a figure whose cells change colour takes the colour most cells show.
- Default 5: met: every sprite hidden at local.attr.show, the colour-screen copy the game runs once at each new screen (the title, every event start, each weightlifting attempt's screen: B2 progress session 2); the verify's model empties at each and the layer is compared (16 hooks over 27001 frames, unit cases from a state with the archery figures shown, negative control `a new screen leaves the sprites shown` caught).
- See-through: yes: 0xB5A1 XOR (HL) with no mask: the skeet sights are hollow squares the sky shows through; every other figure solid inside its shape.
- Effects: the bright-ink cycler 0xD222 and the "PERFECT" sign stay as the original; the skeet shot and the arrow follow the standing answer for effects.
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Risks: R kept exactly in every hook (preserve-r); the IM 2 handler reads the interrupted IX and IY and uses 16 bytes below SP, and 0xBA22/0xBA60/0xB9B4 move SP onto graphic data (no hook inside them, hooks at entry or after LD SP,(0xBD75)); 96 self-modified instruction bytes (0xB566-0xB58F operands, 0xB1BF, 0x8289, 0x82C5, 0x8680, 0x86AC, 0x8C85): no patch site on them; frame-wait pacing; 4 UNPROVEN screen writers never ran (0x9F25, 0x9F34, 0x9F37, 0x9F46): unit test or "not covered"; no floating-bus substitute wait; the 0xB9B4 objects are open for B1; the weightlifter is 64 x 96 pixels (24 sprites of 16 x 16 at once); 0x78A1 and 0x788C move SP onto the buffer (hook at 0x78A1 entry or after 0x78D7).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: no approach failed; survey and machine aim run completed as the stage page describes] failed: nothing failed
- [local: Hyper Sports is tape-loaded so check ran without --clean] worked: survey plus machine aim over 15872 frames reached GATE OK with 1 machine-played open call
- [local: the survey window covered 15872 of 110914 recorded frames, two of six events] failed: the survey role "0xB59E draws the swimmers" was wrong; a whole-recording census of plotter entries by caller in 2000-frame buckets placed 0xB59E in the skeet buckets only and the swimmers on the 0xB7FF block copy; warning sign: the survey preview showed swimmers as solid blocks, not XOR shapes
- [local: Hyper Sports keeps a JP table at 0xB05E-0xB10F in front of its drawing routines] worked: following each table entry with dis turned the "role unknown" 0xB0C4 into 0xB7FF, a table-driven block copy through 0xB38A, and showed 0xB504 (1.4 million calls) is the random generator, not a plotter

- [local: the A1 memory plan rested on a 15872-frame survey of a 110914-frame recording] failed: the stub span 0x5E0C-0x7F43 of the approved memory plan is used by the later events (339 of 8504 bytes untouched over the whole recording); fix: alt ROM image 0x2000-0x3FFF (no read or write over the whole recording); cost: no attempt (B1 stopped before any build); warning sign: the plan itself said the later events run code at 0x6700-0x7C12
- [local: B1 for six events of different figure formats is larger than one session] process: B1 stopped with no attempt after the sites table and the whole-recording scans; the next session starts from the hook order in the B1 findings
- [local: Hyper Sports archery hooks read their arguments from the stack after PUSH AF] failed: the first build read the figure number and palette offset at even offsets after PUSH AF, which hold F, not A; warning sign: the verifier reported sprites shown from index 18 up and missing pixels at every draw; fix: A sits at the higher byte (+1); cost: one verify run
- [local: one caller per archery figure] worked: keying the sprites by the caller's return address made stateless alt ROM hooks enough for the three archery figures (no state page, interrupts on)
- [local: Hyper Sports athlete model read R from simulator register index 14] failed: index 14 is I (0xFD here), R is index 15 (hooklib.R); the model took 4 bytes a row where the hook (reading the true R) took 6; warning sign: the hook and the model disagreed only in a figure's rows below the first, with the screen bytes identical; fix: R[hooklib.R]; cost: one verify run
- [local: Hyper Sports sprite slots a figure changed from 6 to 8] failed: the hide routine kept the old stride (figure x 6) and hid other figures' sprites; warning sign: skeet draws missing pixels right after another object's erase; fix: per-figure base and count tables shared by show and hide; cost: one verify run
- [local: Hyper Sports pattern upload at about 320 T a byte] worked: four 256-byte expansion tables (byte K of the 4-bit expansion of 8 pixels) in ROM code the game never runs, a zero byte sent without a look-up and the rows past the figure as plain zero OUTs cut every figure hook by 50-60% (archery draw 50130 -> 20401 T at 28 MHz); no state page needed
- [local: Hyper Sports model reused the athlete branch for a new figure number] failed: the weightlifter (figure 16) fell into the open-ended tests `if f >= NATH` and then `elif f >= NSKEET` and was modelled as an athlete, then as a skeet object, so the verify saw 1254+ extra sprite pixels at every lift hook; warning sign: only extra pixels, 0 missing, from the first lift frame; fix: closed ranges (NATH <= f < NLIFT, NSKEET <= f < NATH); cost: two verify runs (the first fix closed only one test)
- [local: Hyper Sports 0xB9B4 listed as pixel objects to hook] worked: reading the loop (one RLCA for all 60 dots, gated by a speed accumulator) showed a speed-scrolled background, scenery under default 2, before any hook was written
- [local: Hyper Sports solid fill inside each sprite's 16 pixels] failed: a gap between a swimmer's two ink runs that crossed a sprite boundary stayed see-through (look item c, 3-12 pixels a moment); warning sign: holes next to a 16-pixel boundary; fix: each sprite row checks for ink left and right of its own 16 pixels in the figure's row and fills to the edge; skeet skips it; cost: one verify run and one look run (+1 verify: the first full-row build also filled the skeet edges)
- [local: Hyper Sports negative controls in a short verify window] failed: a 2000-frame quick run reached only swimming, so 7 of 11 controls counted as missed; fix: a control no unit case reached is None; only a reached, uncaught control fails; warning sign: controls missed in the short run but caught in the 27000-frame verify
- [local: Hyper Sports skeet CALL operands rewritten every frame from a table] worked: patching the 4-byte plotter table the game copies into the operands (not the self-modified operands) made the skeet hooks reachable with no game write over a patch site; the verify starts the patched machine at the hook at the plotter entry

## Friction
- reuse: [none: no earlier game code reusable at A0 or A1]
- retries: [none: no attempt lost; B1 passed on its first attempt]
- environment: [none: no workaround needed]
- hand-rolled: [local: rzx_census counts entries but gives no caller or frame bucket] one scratch replay hook recorded entry, caller (return address at SP) and 2000-frame bucket for 20 plotter entries and 27 store PCs over the whole recording (8 min)
- scratch: [local: one census script kept outside the repo, findings in Observations]

## Technique use
- patch.preserve-r: used (A1 chosen: R read as a flag at 0xBA3B and 0xB928, set by LD R,A in the callers)
- tools/probes/rzx_census.py: used (A1: whole-recording entry counts and first/last frames of the plotters and the UNPROVEN writers)

## Lesson use
- lesson.incremental-draw-engines: used (A1: the plan sets a sprite at each draw call and hides it at the paired erase call and the clears)
- lesson.screen-writers-beyond-the-recording: used (A1: the 4 UNPROVEN writers listed as a risk for a unit test or "not covered")

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: whole-recording census, routines, cards).
- 2026-12-22 stage B1 session 1 (sites table final, whole-recording scans; stopped, no attempt).
- 2026-12-22 stage B1 session 2 (archery hooks, engine, verify, units, negatives; PASS B1, five events owed).
- 2026-12-22 stage B2 session 1 (swimmers, skeet, athletes hooked; quick verify IDENTICAL; stopped, no attempt).
- 2026-12-22 stage B2 session 2 (weightlifter, hide-all, table expansion, solid fill; verify IDENTICAL, 27001 frames).
