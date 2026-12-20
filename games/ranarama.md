# Ranarama (48K, Hewson frog-wizard spell-casting action game)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

## Next session
Stage: B2 verifier done (bulk), B3 next. Inputs: ranarama.z80 MD5 45c83c35, ranarama.rzx MD5 797969bb (412662 frames, first 15000 surveyed). Start with: stage B3: the full replay; 0xE57E (list 2) is not reached in the first 20000 frames.

## Snapshot and start (0b)
48K, PC 0xBBEB, IM 2 (vector 0x98FF -> 0x5B5B -> 0xBBEA), SP 0x5FAF, border 1. Plain .nex boot: tail at 0x5B00, simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: likely (pixels redrawn 72% of time). GATE: CHECK, 1 open CALL site, report not a stop.
- Open call 57946 -> 46666 (0xE25A -> 0xB64A): none. attribute-only: draws no pixels; machine search saw it run (874301 frames, 5 starts), the replay did not. Disposition: fallback: the build does not hook 0xB64A or its caller; it writes attribute rectangles only (0xB66B LD (HL),A into the attribute map from tables), so the original look is drawn exactly as on the Spectrum; no sprite covers attribute-only panels
- Machine-played calls: 0, ranarama.rzx first 15000 frames (person recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x8C00-0x957F copied to screen by 0xB32E (88% of pixel bytes, block copy); plotter 0xB3C0 draws figures; 0xB64A writes attributes only; 0xB020/0xB4C6 full-screen block copies; main loop 0xC7EF; 12891 interrupts in 15001 frames; clash 10% of frames.
- inferred: 0xB3C0 resembles Quazatron plotter (0.67); not read.
- unknown: attribute read-back as map, XOR composition, R reads, remaining 397k frames of recording not surveyed.

## Patch plan (STANDARD 4-5)
- Routine 0xB0A8: figure plotter. Evidence: 0xB1C6 LD (HL),A
- Routine 0xB32E: screen copier. Evidence: 0xB33F LDI
- Routine 0xB09B: back buffer writer. Evidence: 0xB0A5 LDIR
- Routine 0xB020: screen copier. Evidence: 0xB05A LDIR
- Routine 0xB3C0: character printer. Evidence: 0xB3F7 LD (DE),A
- Routine 0xB4D4: character printer. Evidence: 0xB4E3 LD (HL),A
- Routine 0xB64A: attribute writer. Evidence: 0xB66B LD (HL),A
- Routine 0xB4C6: rectangle filler. Evidence: 0xB4D0 LD (HL),A
- Roles: 0xB0A8 is the one graphic plotter: IX points at a graphic record (strip count, then per strip x offset, y, flags+height, one byte per row), drawn 8 pixels wide with a pixel shift into the linear buffer at (0xAFB6) (row stride (0xAF16)); the flags byte picks OR (0xB109 LD A,182), plain store (0xB103 XOR A) or clear-under-shape (0xB0F7 LD A,166 and 0xB0F9 LD B,47 patch in CPL then AND (HL)). It is shared: callers 0xBF2A-0xBFF2 and 0xC378/0xC396 build the room scenery tiles into the clean copy on room entry (stay ULA); the moving figures come through 0xD7BB (after 0xBADC, the frog's animation state 0xAF24/0xAF2A) and 0xDC1E/0xE57E (graphic picked from the 0xED00 table by 0xB399); which caller draws which figure type is B1's to list (cost --at 0xB0A8 --group IX: 24318 calls in 15000 frames, at most 35 a frame, 12+ distinct IX records). Frame order: 0xB09B restores the work buffer 0x8C00 from the clean copy at 0x8000 (LDIR, length (0xAF14)), figures are plotted, 0xB32E copies the window to the screen (LDI rows, row count (0xAF12)); callers 0xE0CA/0xE0CD and 0xE0F4/0xE100 show the pair. 0xB020 shows a whole new room (0x8000 linear buffer to the screen, then the 0xE700 attribute map, cells with bit 7 skipped). 0xB3C0 prints 8x8 glyphs straight to the screen (font (0xB016), stops at 0x5100: score and messages); 0xB4D4 prints glyphs from 0xA500 into a buffer at (0xAF20); 0xB64A fills attribute rectangles from tables (panels; the open call 0xE25A -> 0xB64A from A0 is one of these, attribute-only, stays ULA); 0xB4C6 clears the screen. The Quazatron resemblance of A0 named 0xB3C0, which is a text printer here, not a figure plotter; nothing taken from that game.
- Chosen: none: knowledge.py lists 0 eligible cards (16 deferred, 4 excluded by mem.hook_page_slot_free false); the design is a one-sprite-per-figure conversion of the figure callers of 0xB0A8 on a back buffer that is restored from a clean copy every frame, which needs no card. Rejected: patch.xor-overlay-keep-ula (composition is OR / store / clear-under-shape, not XOR: 0xB109 LD A,182 is OR (HL)); patch.pixel-ownership (0xB09B restores the whole work buffer each frame, nothing keeps figure pixels across frames); patch.ink-rectangle-sprites (figures paint no attributes: 0xB0A8 writes only the pixel buffer, attributes come from the 0xE700 room map and the 0xB64A tables); patch.figure-glide and patch.display-atomic-switch (deferred on predicates nobody has settled; B1 may revisit with pace numbers).
- Blitter plan (A1): not used because the design keeps the game's own restore (0xB0A5 LDIR) and window copy (0xB33F LDI rows into the interleaved screen) and moves the figures to hardware sprites; both copies are DMA candidates for pace (a plain zxnDMA memory-to-memory copy for the restore, per-row DDMA for the window copy on core 3.03.00) only if B2's pace falls below 0.90. The no-blitter path is the default build.
- Defaults for this game: 1 every figure a sprite, from the figure callers of 0xB0A8 (0xD7BB, 0xDC1E, 0xE57E and any other caller B1 finds drawing into the work buffer 0x8C00 during play), never the scenery callers that draw into the clean copy; 2 the room scenery (tiles built by 0xB0A8 into the clean copy, shown by 0xB020/0xB32E), the HUD, score and text (0xB3C0, 0xB4D4) and the attribute panels (0xB64A) stay on the ULA; 3 depth follows the game's own rule: plot order within the frame, later on top; 4 colour: figures carry no colour of their own (they take the attribute of the room cell they are in, from the 0xE700 map), so the standing answer for no colour applies, one colour per figure type from what the original shows; 5 sprites off while the title, menus, pause, the spell/glyph screens and messages are up.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the frog's spell shots, enemy deaths and flashes; which caller draws each is not yet proven (B1); the standing answer keeps effects as the original. The clear-under-shape mode (0xB0F7) may give some figures a dark edge; the standing answer is no outlines.
- Risk: the game might read the work buffer back (collision by pixels); B1 checks it (lesson.figure-colour-cells-read-back-as-map) before the plot stores are removed.
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Runs fast: 2026-12-20, ratio 1.19 (simulator) is above 1.02: the game runs faster than the original (the overall timing rule); hold it to the original's time with a pace window round the code that got faster. Note (2026-12-20 re-check): a measurement artefact, not the build: the simulator's runs start in different random rooms (timing-random start room); same content (RZX replay, 20000 frames) gives 1.005 overall at 28 MHz x8, 0.979 at x6.5; same-room original 1.05 / 0.98 (see Pace, overall frame time)
- Look owed: 2026-12-20, B2 passed on the bulk picture checks (4 moments, pace 1.19 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look: 2026-12-20, "just process with a look - we can test later"

## Build (B1)
- Hooks: CALL plotter at 0xD7BB (frog, class 1), 0xDC1E (list 1, class 2), 0xE57E (list 2, class 3) -> e_fig1/2/3: the plotter runs as it is (the work buffer stays the game's own, figures included, so any read-back is exact), then the record becomes one or two 16 x 16 4-bit sprites (ink = OR strips, black = clear strips); copier 0xB32E -> e_copy: the copier copies the clean copy 0x8000 (scenery only, same layout) instead of the work buffer 0x8C00 (HL given back as the original leaves it), then the frame's sprites are shown, clip window = game window; room show 0xB020 and screen clear 0xB4C6 hide every sprite.
- Which caller draws which figure: 0xD7BB the frog (records 1-4 strips, 16 x 16, OR then clear); 0xDC1E figures from the 0xED00 table (1-4 strips, up to 16 x 17; one-strip clear-only records are the small black shapes); 0xE57E a second list from the same table (not reached in the first 2000 frames).
- R is kept (the game's random numbers read R at 0xB643): HLIB_R_IN after the original routine or at entry, deltas fig 83, copy 94, room/cls 107.
- First differential check, 2000 frames: 1822 figures, 121203 pixels equal to the original's two runs, every register (R and AF' included) and memory identical, 275 commits with the screen equal to the original copier fed the clean copy, 0 work-buffer pixels that no figure drew, 6 room clears; negatives 4 of 4.
- Colour (B2, standing answer 4): a figure shows in the colour of the screen cell it sits in at that moment, ink where it sets pixels and paper where it clears them (the original's own look); over cells of several colours, the cell colour under most of its visible pixels (black cells left out, ties to the lower attribute). The hook reads the attributes at each figure call; sprite palette 1-15 = the ULA's Spectrum colours.
- Verify (B2), first 20000 frames: 26915 figures (2009442 pixels) equal in shape and colour, every register (R, AF') and byte equal, 5124 window copies, 77 room clears, 0 dropped; 0xE57E never reached. Fixed in B2: a strip row above the plotter's limit (0xAF11) is negative, not 8-bit signed (frog at y 129 drawn 256 rows low from frame 15580); a copy of another buffer (the clean copy itself, whole screen, 7 times) runs the copier as it is and hides the sprites.
- Visible colour: method = the screen attribute bytes under every figure pixel after each window copy, build against original; 89032 visible colour cells checked; 0 hold a figure colour; the original had 0, because its figures paint no colour cells (the plotter writes the pixel buffer only, every cell keeps the room map colour). Per frame: 26915 figure colours checked against the cell under the figure at that moment; 2246 figures over several colour cells took the most common (27878 of 2009442 pixels outside their own cell colour).
- Negatives: figures not made, copier source wrong, commit shows nothing, room leaves the sprites, colour not read, colour mode not taken; unit: room/clear/copy with 64 sprites shown, 48 random colour-cell sweeps over captured figure states.
- Pace (replay, 20000 frames, 5105 window copies): figure hook 5.3 calls a frame (worst 9), 6383 T a call against the original plotter's 6795; copy hook 1.0 a frame (worst 2), 24987 T against 24315; room 186832 against 186447; worst frame 220144 T against 219738; all hooks 314.2M T against 321.8M (0.98 of the original's time).
- Pace, overall frame time (2026-12-20 re-check; no build change): the game is CPU-timed (no HALT; the simulator's original is busy all 1500 frames), so the ratio is the whole frame time. Same content (the RZX replay, 20000 frames, 1397.8M T): hooks 314.2M T against 321.8M with 28 MHz at x8 (core 3.03): 1.005 overall; at x6.5 (core 3.02 read waits): 352.4M, 0.979 overall. The bulk simulator's 1.19 compares two random start rooms (passes follow figures a pass: build 8.36, original 10.36); against the original at the interrupt phases that start in the build's room: 1.05 (+19997 T) and 0.98 (+39989 T), 300-frame windows 0.89-1.34 in both. The JNext meter is not same-state here (the plain .nex, equal to the original in the simulator, read +124 % with 5 s interrupt gaps; the sprite build +102 %), so it gives no ratio.
- Blitter evaluation: CPU: about 3400 bytes a frame in blocks of 512 (work image clear, LDIR) and 128 (pattern upload, OUT), below the crossover; the game's own restore (LDIR up to 6144 bytes) and window copy (LDI rows, up to 6144 bytes) stay as the original, pace 0.98 of the original's time, so no DMA path is built.
- Default 1: met: the three figure calls of the plotter (0xD7BB frog, 0xDC1E list 1, 0xE57E list 2) become sprites (e_fig1/2/3); list 2 is built but not reached in the first 20000 frames; the scenery callers stay ULA
- Default 2: met: scenery, HUD, score and text stay on the ULA: the window copy shows the clean copy (scenery only) and the verify finds the screen equal to the original copier fed the clean copy after all 5124 copies; 0xB3C0/0xB4D4/0xB64A are not hooked
- Default 3: met: depth by plot order: each figure's sprites are made in the game's plot order and the later one is on top (NR 0x15 bit 6), as the game's later plot overwrites the earlier
- Default 4: met: colour per frame from the screen cell under the figure (ink where set, paper where cleared), most common over several cells; 26915 figure colours checked against the original's cells
- Default 5: met: hide_sprites runs at every whole-room show (0xB020) and screen clear (0xB4C6), 77 in the first 20000 frames, and at the 7 whole-screen copies of the clean copy; the verify finds no sprite left visible after them; unit tests with 64 sprites shown
- Pace start: 5-9:ENTER; 40-47:ENTER; 80-87:ENTER; 120-127:ENTER; 160-167:ENTER
- Pace pass: 0xB32E

## Design changes
- B2: fixed class colours (green, yellow, cyan with black clears) replaced by the colour of the screen cell under each figure at that moment (standing answer 4, the original's own look: black ink on the floor colour); several cells: the most common.
- B1 attempt 1: the plotter's five stores were NOP'd during the figure calls (buffer kept scenery only); AF' then differed after 524 of 1822 calls (the last row's OR (HL) reads the buffer into A'). Changed to: the plotter draws as the original, the copier reads the clean copy.

## Lessons
- [local: title ENTER then the rune screens wait for more keys] failed: `Pace start: ENTER` (frames 5-9) left the pace simulator on the screens after the title (no copy in 1500 frames): the bulk look parked with no sprite and no pace; warning sign: the recording presses ENTER at 205-212, 368 and 381 before the first window copy at 501. With five ENTER presses the simulator reaches 150 copies in 700 frames.
- [local: plotter row limit at 0xAF11 decides negative rows] failed: B1 read the figure row as 8-bit signed; a frog at row 129 went 256 rows low (489 figures after frame 15580), cost one 20000-frame rerun; warning sign: the B1 check covered 2000 frames only and the plotter's CP L at 0xB12F.
- [local: the copier also shows the clean copy itself] failed: e_copy assumed the buffer pointer is always the work buffer; 7 whole-screen copies of 0x8000 read 0x7400, cost one rerun; warning sign: RESUME risk "copier assumes 0xAFB6 = 0x8C00".
- [local: figures take the colour of the cell they sit in] worked: palette 1-15 = the Spectrum colours and a 3-entry work-value map per figure gives ink and paper of the cell at the call; only figures over mixed cells (8 percent) count pixels.
- [local: back buffer restored from a clean copy each frame] failed: NOP over the plotter's stores kept pixels and R exact but AF' carried a buffer read (524 of 1822 calls), cost one check attempt; warning sign: OR (HL) before EX AF,AF' in the plotter's row loop.
- [local: back buffer restored from a clean copy each frame] worked: leave the work buffer as the game builds it and point the copier at the clean copy (same layout): every register and byte exact, read-back safe, and the screen check is the original copier fed the clean copy.
- [none: survey only, no approach failed this stage] failed: none
- [none: nothing new beyond the toolkit's own flow] worked: none
- [deferred Open: reconsider when the bulk look re-runs the before side at other interrupt phases (toolkit patch in the bulk fault list)] failed: the B2 bulk look parked on "after colours not in the original's palette" (#B6B600, #CDCD00) and a 38 % room match; the build was not at fault: the start room is random from timing (the unmodified original with the interrupt 19997 T later starts in the same yellow 0x30 room the sprite build shows, phase 0 a cyan 0x28 one), so capture() compared two random rooms; fix proposed as a toolkit patch (before side re-run at other interrupt phases when a moment's rooms differ), logged in the bulk TOOLKIT_FAULTS list; warning sign: the plain build and the original agree frame for frame while the sprite build has another floor colour from the first room (frame 120).
- [local: pace in a timing-random game] failed: the bulk pace simulator's 1.19 (and the JNext meter's +102 %) were read as the build's pace; both runs start in different random rooms, so the pass rate measured the room, not the hooks; cost one re-check; warning sign: figures a pass differ between the runs (8.36 against 10.36), and the plain .nex is not 1.00 in the same meter.
- [local: pace in a timing-random game] failed: running the plotter at the caller's speed (28 MHz only for the sprite work) to stop the "fast" result: the figure hook then cost 14476 T a call against the plotter's 7552 (2000 frames) and R differed at every figure call; reverted, no commit.
- [local: pace in a timing-random game] worked: overall frame time from the RZX replay's hook T (same content: total frame T less the hooks' saving or cost), checked against the simulator run with the original at the interrupt phases that start in the build's room; 1.005 at x8, 0.979 at x6.5, no pad needed.
- [deferred Open: reconsider when the survey screen-writer table lists back-buffer writers] process: A0 named 0xB3C0 the figure plotter (and matched it to Quazatron), but it prints 8x8 glyphs straight to the screen; the figures go through 0xB0A8 into the back buffer, which the screen-writer table cannot list. Read the back buffer writers before trusting the plotter row.

## Open

Toolkit patches still to land, both from this game's bulk run: the bulk look should re-run the before side at other interrupt phases when a moment's rooms differ (the start room is random from timing), and the survey screen-writer table should list back-buffer writers so the figure plotter is not named from glyph printers.

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: no missing command]
- scratch: [local: per-hook pace numbers came from a wrapped verify] the run folder's scratch/pace_probe.py (calls a frame, T a call, worst frame), colour_probe.py and dbg.py stay there; nothing added to tools/

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.count-moving-figures-not-plotter-records: used: 0xB0A8 also builds the room scenery; only its figure callers become sprites.
- lesson.figure-colour-cells-read-back-as-map: used: noted as a B1 check (pixel read-back of the work buffer).

## Stage log
- A0: survey and machine aim run, notes filled.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1: design from the code (plotter 0xB0A8, copier 0xB32E, restore 0xB09B), bulk mode.
- 2026-12-20 B1: sites table, hooks, engine, both .nex boot; first differential check (2000 frames), bulk mode.
- 2026-12-20 B2: colour per frame, negative rows, other-buffer copy, 20000-frame verify, pace and blitter numbers, bulk mode.
- 2026-12-20 B2 pace re-check: the 1.19 is the random start room; same-content overall pace 1.005 (x8) / 0.979 (x6.5); no build change.
- 2026-12-20 stage B3 (B3: finish proof (5 states, 2400 frames), full-recording verify 412662 frames IDENTICAL, look per owner words, hand-in).
- 2026-12-20 stage B3 (B3: finish proof (5 states, 2400 frames), full-recording verify 412662 frames IDENTICAL, look per owner words, hand-in).
