# Hyper Sports (48K, Imagine multi-event athletics game)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: hyper_sports.z80 (reference repository) and a machine-played recording.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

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

## Design (rebuilt 2026-12-27)
- observed: every moving figure is drawn from one call: swimmers 0x8CC2; skeet objects 0xB595 (after erase and draw; bit 5 of IX+2: gone); vaulter 0xAADA, horse 0xAB13, springboard 0xAB3B; horse leaving on the left 0xAD00 (clipped copy 0xAD52); triple jumper 0x6DCD, judge 0x6F47 (clipped copy 0x6F72), sand measurer 0x6856; standing athletes 0xAC13, 0xA8FF, 0xB7F3 (table 0x71CE, number 4); arrow 0x9D02 / 0x9CB8, target 0x9DF8 / 0x9DDF; jumping athlete between events 0xBB89 (inside the IM 2 handler); weightlifter 0x78A1. The hook there shows the ready-made picture and goes on to the game's own draw: screen memory, registers and R stay the original's.
- observed: the graphics are fixed data: over the whole recording never two contents at one address; the lists come from the game's own tables (engine: catalogue), the frames the recording never reaches with them (3 vault frames at 0xE78C, 0xE96C, 0xEA2C; the smallest sight 0xCB10; 2 clay shifts; swimmers' frame 29).
- observed: the first design missed the horse leaving, the judge, the sand measurer, the standing athletes, a third clay object (IX 0xFF4A, only after frame 87,800) and the clears: old copies stood on the screen (vaulter over the standing athlete, frame 8538).
- observed: the weightlifter is 13 records (x, y, part x 8) at 0xFF14 over 17 parts (table 0x7DF0: graphic, mask, bytes a row, rows). Drawn in that order, mask first, over the saved scenery (0xFF3C, 24 rows) they give the buffer exactly in 1,602 of 1,602 copies looked at; whole poses would be 1,161 pictures. So each part is a sprite group of its own: 30 patterns sent once, then only places.
- observed: the springboard leaving on the left is drawn from the right edge 8 lines higher (line 144, column 28 to 31, the part there in ink = paper): the sprite goes 256 to the left, 8 lines down.
- observed: skeet clays and duck start behind the two trap houses (cells with ink = paper, line 120 to 135, 24 wide): each house has a sprite in front of them.
- observed: sprites and patterns by event (they never overlap): swimmers 24 / 48, skeet 24 / 48, vault 28 / 56, triple jump 27 / 56, archery 5 / 10, weightlifter 52 / 30; jumping athlete 6 / 12 of his own. A new picture goes to the half of its patterns not on show.
- observed: figures go at every event's end (0xB419), when a play area is blacked (0xABE3, 0x6E15, skeet 0x8093) each time after the colours and before the dots, or painted over (0x9C65, after the dots: they stand there in black ink for a frame), when the standing athlete is wiped (0xA4B3, 0x68C4) and at every new screen (0xB487); between the blacking and the new screen the sprites are off, so an athlete drawn then appears with the screen's colours (the first sights, which the original shows one frame early, at once).
- observed: old copies: at every interrupt each shown figure of every kind must have half its ink on the original's screen (skeet objects against the range without them, the weightlifter as his parts cover each other, the trap houses as printed), and the athlete's three sprite groups (vaulter, jumper, jumping athlete) never two at once; before the hook at 0x8093 the sights and houses stood 5 frames on the blacked range.
- observed: memory: hooks in the alt ROM image from 0x2E00; Next pages 40 (tables, variables), 41 (weightlifter), 42 to 51 (pictures), seen in slot 0 only inside a hook (the IM 2 handler reads nothing below 0x2000; the skeet code reads ROM there outside the hooks).
- not covered by sprites: the shooter, the signs, the four marker dots and the flying splinters of a broken clay (single dots) and the pool numbers stay on the ULA: scenery, HUD and one-dot effects.
- observed (light tests): 959 unit cases (every picture at every place, the ones the recording misses included), 21 of 21 planted faults; parts of all six events replayed from states inside the recording: no difference, no old copy; `auto --quick 1000` PASSED. The whole verify and both emulators are still to run on this build.
- observed: pace: the draws take 380 T (swimming) to 1,300 T (vault) of 69,888 a frame more than the original's at 3.5 MHz, 0.5 to 1.9%; the loops wait for the frame.
- Colours: swimmers, athletes, judge, measurer, target, board, weightlifter bright white, horse bright cyan, sights bright red, clays, duck and arrow black, as the original's inks. Backgrounds of the recording under them: athletes red, blue, green, yellow sand, black crowd with white dots; clays two greens, tree, grey house; arrow green and the black bar.
- Outline: on for athletes, judge, measurer, weightlifter (black: white sand marks, crowd dots and yellow sand run behind them) and for the arrow (white: it ends on the black bar); off for the others, which read without. NXC option "No figure outlines". Inside: black for athletes, the pool's cyan for swimmers, red for the horse and blue for the board (always their background), green for the duck; the sights' squares and all open gaps are see-through.
- Painting: body 1, inside 2, outline 3, entries 4 to 15 free in each kind's palette (14 kinds); 203 pictures, 1 pixel of room round all.
- New feature: Solid figures without colour clash in all six events
- Design changes: the pattern made from the screen's bytes at each draw (fill by rows, colour read from the figure's cell) given up for pictures made at build time.
- Look moment 1: four swimmers in the same strokes and places, bright white; lane ropes, pool numbers, clock and records table the same.
- Look moment 2: first lane at the blue edge, the others in the water: same places and poses.
- Look moment 3: the blue edge of lane 3 in the same place, four swimmers whole, in the same poses; the clock the same to the digit.
- Look moment 4: the finish: time shown in the top lane, BREATH sign over lane 2 in front of the swimmer as in the original.
- Pace start: 200-207:1; 300-311:H; 350-352:F; 400-411:H; 880-905:H
- Pace loop: 0x67FD: 0.9990 worked out over the recording: 10539 waits, 10506 with hook work, 11 end a frame late
- Pace loop: 0x803E: 1.0000 worked out over the recording: 10969 waits, 10957 with hook work, 0 end a frame late
- Pace loop: 0x8BF8: 0.9995 worked out over the recording: 10757 waits, 10752 with hook work, 5 end a frame late
- Pace loop: 0x940E: 1.0000 worked out over the recording: 1000 waits, 5 with hook work, 0 end a frame late
- Pace loop: 0x9BB6: 0.9988 worked out over the recording: 21429 waits, 17280 with hook work, 21 end a frame late
- Pace loop: 0xA449: 0.9731 worked out over the recording: 7347 waits, 7347 with hook work, 206 end a frame late
- Pace loop: 0xA4F1: 1.0000 worked out over the recording: 2300 waits, 24 with hook work, 0 end a frame late
- Pace loop: 0xA934: 1.0000 worked out over the recording: 11 waits, 11 with hook work, 0 end a frame late
- Pace loop: 0xABFA: 1.0000 worked out over the recording: 12 waits, 12 with hook work, 0 end a frame late
- Pace loop: 0xD08C: 0.9973 worked out over the recording: 368 waits in 369 frames, 1 with hook work, which ends one frame late once
- The other 21 loops of the recording: 0.9881 to 1.0000 (loop pace, whole recording).
- Speed revisit: 2026-12-28, pace 0.9983 (emulator, along the recording; random keys 1.0000) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Pace keys: F,G
- Pace pass: 0x8BF9
- Pace pass why: 0x8BF9 is the swimming game loop right after its HALT (0x8BF8): one pass a frame. The keys: 1, the name (H = A, F to "e", H = end), H = the dive after the gun, held from frame 880: the race loop starts at frame 897 to 899, and the emulator meter counts passes from the last key's press, so it must come before the first pass (at 900 the build's count opened 4 passes in, the original's 1, and the waits between attempts fell in different thirds: read as drift); the recording's one-frame taps are lost on a machine that starts some frames later. Not 0xB112: in swimming only the IM 2 handler calls it.
- Blitter evaluation: CPU: at most 12 tiles of 128 bytes a figure and picture change, sent by unrolled OUTI at 28 MHz (about 25,000 T of 28 MHz); a DMA burst would save about 1% of a frame at most; not built.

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
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xBA3B LD A,R then 0xBA3D JP M; every hook leaves R exactly as the original). Rejected: patch.xor-overlay-keep-ula, patch.xor-shadow, patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect, patch.hybrid-display-replacement (scenery stays on the ULA); patch.figure-glide, patch.inbetween-views (original pace). Own design: "Design" above.
- Memory plan: alt ROM image 0x2000-0x3FFF for the hooks (whole recording untouched), pictures in Next pages 40-51; 0x5B00-0x5BFF kept (stack in the printer buffer).
- Blitter evaluation: not used, see "Design" (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 gate.
- Default 1: met: every moving figure of the six events is a sprite ("Design").
- Default 2: met: scenery, scrolling pool lines and track marks, stadium dots, HUD, records and text stay on the ULA.
- Default 3: met: the athlete in front of horse and board, sights in front of the clays, trap houses in front of clays and duck, weightlifter's parts in the game's order.
- Default 4: met: one fixed colour a kind of figure, the original's own ink, data of the build ("Colours").
- Default 5: met: figures go with their screen: event end, blacked play area, new screen ("Design"); verify looks for old copies at every frame.
- See-through: yes: the skeet sights are hollow squares the sky shows through (0xB5A1 XOR (HL), no mask); open gaps between limbs.
- Effects: the bright-ink cycler 0xD222, the "PERFECT" sign and the splinters stay as the original.
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Risks: R kept exactly in every hook (preserve-r); the IM 2 handler reads the interrupted IX and IY and uses 16 bytes below SP, and 0xBA22/0xBA60/0xB9B4 move SP onto graphic data (no hook inside them, hooks at entry or after LD SP,(0xBD75)); 96 self-modified instruction bytes (0xB566-0xB58F operands, 0xB1BF, 0x8289, 0x82C5, 0x8680, 0x86AC, 0x8C85): no patch site on them; frame-wait pacing; 4 UNPROVEN screen writers never ran (0x9F25, 0x9F34, 0x9F37, 0x9F46): unit test or "not covered"; no floating-bus substitute wait; the 0xB9B4 objects are open for B1; the weightlifter is 64 x 96 pixels (24 sprites of 16 x 16 at once); 0x78A1 and 0x788C move SP onto the buffer (hook at 0x78A1 entry or after 0x78D7).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g); h not applicable (the game is set see-through); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1020, (119, 64): look there); g not judged: 8 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 1380, cell (15, 8)): the figure's own square, or scenery? Look; 4 moments, pace 1.00 (simulator; emulator 1.0000); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0000); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: 201 of 203 pictures worked out, 13 dots of our own, 1.1 s at start-up. Not solved: the two houses, which are our own art and not in the game.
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
- [local: Hyper Sports drew six events' figures through shared plotters] failed: hooks on the plotters with the caller as the figure's name left every other writer out (clipped copies for the horse and the judge, block copies for standing athletes), and old sprites stayed; the verify compared sprites with its own model only, so it passed; worked: a look at every interrupt whether at least half of each shown figure's ink is still lit in an ink that shows
- [local: Hyper Sports emulator pace read as drift] failed: the last start key (900) came after the race loop's first pass, and the build runs about 2 frames off the frame-keyed schedule, so its update count opened 3 passes later than the original's and the 193-frame wait between attempts moved into another third ("63.9 ms more an update", hooks 0.3 ms); fix: last start key pressed before the first pass, so both counts open at pass 1; warning sign: RESULT.txt "opened after 1 passes of the original and 4 of the build", whole-run ratio 1.0000
- [local: Hyper Sports weightlifter] worked: rebuilding the game's back buffer from its part records (13 parts, 1,602 of 1,602 copies equal) turned 1,161 poses into 17 pictures

## Friction
- reuse: [none: no earlier game code reusable at A0 or A1]
- retries: [local: two site names of this engine began alike] one stop of the free pre-check at B2, names changed; no attempt lost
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
- 2026-12-27 stage B2 (engine rebuilt: ready-made pictures, 26 hooks; light tests pass; no attempt).
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
