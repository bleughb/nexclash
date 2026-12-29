# jasons_gem (48K, Mastertronic platform adventure, 1985)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: Jason's Gem (1985)(Mastertronic).tap md5 064e4308, jasons_gem.rzx (14623 frames); start file in specnext reference/jasons_gem.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

Techniques: none (A1: no eligible card; the game's own overlay engine)

## Snapshot and start (0b)
48K; loader snapshot: PC 0x003A (ROM IM 1 handler, BASIC loader running), IM 1, DI, SP 0x6572, border 0, RAMTOP 25999; BASIC line 20 RANDOMIZE USR from the loader, USR targets 0x5C54, 0x7530, 0x9470. Plain-.nex boot: see survey.md (simulated boot checked by the survey).

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 77% of the analysed seconds). GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 4 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: several routines draw to the screen directly: 0xBDB7 writes 43% of the pixel bytes, none by block copy; 0xC2E7 (1096563 pixel bytes, 536 calls) and 0x822E (777088, 24344 calls) are the next plotters; 0xC33E block-copies (152020 bytes, 22 calls); 0x0B24 is ROM text printing; pacing: IM 1, 16157 interrupts in 17479 frames; clash CLEAR (4.7% of frames, worst 19 cells).
- inferred: direct plotting model, no single back buffer; engine unknown (no detector).
- unknown: which routines draw the player and enemies, figure counts and colour cells. Patch check: recording snapshot vs the clean 1985 Mastertronic z80/sna differs in 0x5CCC-0x5ED2 (BASIC program and channel area, 438 bytes), 0x6558-0x657D (14 bytes of game variables near the stack), and 0x95F6-0x9600 (10 bytes of the control-menu text "SINCLAIR" vs "INTERFACE 2", the controls choice); no code patch seen.

## Patch plan (STANDARD 4-5)
- Routine 0xBDB7: figure plotter. Evidence: 0xBDC2 LD (HL),A
- Routine 0x822E: figure plotter. Evidence: 0x8238 LD (HL),A
- Routine 0xC2E7: scroller. Evidence: 0xC2F7 LD (HL),A
- Routine 0xC33E: rectangle filler. Evidence: 0xC34D LDIR
- Render model (read with dis): figures are drawn straight to the screen by two plotters, no back buffer. 0xBDB7 (HL = screen byte, C = the pixel bit to start at, DE = graphic, A = rows) walks the graphic bit by bit: a 1 bit sets the pixel (0xBDC1 OR C), a 0 bit clears it (0xBDC7 OR C / XOR C), so it overwrites a pixel-positioned 8-wide strip. Its callers are three figure types: 0xBDA5 (8x16, position 0x5B68, bit 0x5B6A, graphic 0x5B6B), 0xC39B (16x16 in four 8x8 quarters, position 0x5B7C, graphic 0x5BA2) and 0xCA27 (32x16, position 0x5B96, graphics 0xFF14/0xFF34). 0x822E XORs a 16x16 graphic (2 bytes x 16 rows) onto the screen; its callers 0x8245/0x8343 move two objects (0x5B40, 0x5B45) up and down with animation frames 32 bytes apart (0x82D6), erasing by a second XOR at the old place before drawing at the new one. 0xC2E7 rotates a text band one pixel left (RLA over 32 bytes x 8 rows from 0x489F) for the scrolling message, 0xC33E clears/copies the whole screen, 0xC8C0 draws the title, ROM 0x0B24 prints the HUD text. Neither plotter writes attributes: a figure takes the colour of the cells it is in.
- Chosen: none: no shared card fits as it stands (no R reads; the XOR plotter 0x822E draws two objects only and the main plotter 0xBDB7 overwrites); own design below. Rejected: patch.xor-overlay-keep-ula (it keeps XOR on the ULA, against the owner's solid-sprite default). Rejected: patch.scratch-redirect (no back buffer: both plotters write the screen). Rejected: patch.attribute-shadow (the plotters write no attributes).
- Engine design (2026-12-27; the B1 and B2 designs before it are in the Stage log): five figures, as the game keeps five records: the man (8 x 16, 0x5B68), the lander (16 x 16, 0x5B7C), the craft (32 x 16, 0x5B96), the XOR pair A and B (two creatures, by the calling site). Hooks: the three callers of the overwrite plotter, the four draws of the XOR plotter, six screen clears, the wipe of the man.
- Pictures: all 37 of the game (man 8 at 0x6D60, lander 4 at 0x65D6, craft 1 at 0xFF14, creatures 8 x 3 at 0x6F54, 100 bytes apart; the ten room records at 0x7790 name no other) are made at build time from the graphic bytes as 78 4-bit patterns, uploaded once by the setup. No upload while the game runs. A graphic that is not in the table shows no sprite: the game's own drawing stays.
- Room: map records of 50 bytes at 0x7790 (ten rooms), pointer 0x5B77, copied by 0x6980; the figures' places above.
- Sprites: at most 9 at once in the recording; the limit is 2 + 2 + 2 + 4 + 4 = 14 (20 hardware sprites reserved, 4 a figure). The fear of 68 sprites came from a slot for every calling site.
- Sprite look: every figure solid inside its outline. Ink entry 1 (white, not bright), inside entry 2 (blue), outline entry 3 (blue): the game's own colours, white ink on blue paper (0x0F) in 97% or more of every figure's draws. Entries 4-15 (12) are free for paint.
- Player colour: game ink 7, bright 0: the man's cells hold 0x0F in 97% or more of his draws; the other cells are the exit's
- Figure outline: shape: 1 pixel up, down, left and right in the paper's blue. The original's plotter clears the box round a figure to paper, so he had a blue edge on the scenery there too; on the blue ground it cannot be seen. Option `No figure outlines`
- See-through effect: yes: the XOR pair (0x822E inverts the scenery: 538 of 11,790 draws land on set pixels); solid by default, option `Original see-through` leaves the pair to the game's own XOR drawing (their patterns empty)
- New feature: Creatures no longer invert the scenery behind them
- New feature: Creatures no longer blink while they move
- Depth: the figure drawn last is in front: each draw moves its figure to the top hardware numbers.
- Defaults (A1 step 3): 1 every figure a sprite, from every caller of 0xBDB7 and 0x822E; 2 scenery, HUD, score, scrolling message and text stay on the ULA; 3 depth: draw order, later in front; 4 colour: one fixed colour, the game's own; 5 sprites off at every screen clear.
- Default 1: met: every caller of both plotters is hooked but the XOR plotter's two erases (0x8254, 0x8352): a draw of the same object always follows, so the sprite waits and does not blink.
- Default 2: met: the hooks write sprite ports and their own stub RAM only; the verify finds every byte from 0x4000 up (screen, attributes, HUD, score, message) the original's at every hook.
- Default 3: met: the verify compares the order table at every hook and every figure's pixels at its hardware numbers; the control 'front/back swapped' is caught.
- Default 4: met: white (entry 1) for every figure; the visible colour cells are the original's (0 changed).
- Default 5: met: the clears a shown figure can reach are hooked: 0xC342 (rooms), 0xC8C0 (bonus and title text), 0x8B15 (craft hit), and the first clear after the play on each way out of 0x97D3: 0x8CA0, 0x8F2A, 0x9480; the man is hidden at 0xCE58 where the game wipes his rows. At the frames' ends of the whole recording no shown figure's ink was missing from the original's screen for three looks in a row (5,723 looks).
- Effects: anything drawn by other code than the two plotters (shots, the landscape) stays on the ULA as the original (standing answer).
- Pace start: 102-111:4; 166-173:6
- Pace keys: 7
- Pace keys why: with 7 and 0 by turns the two machines lose a craft at different moments (its place comes from the menu time), one run then has the pause of a lost craft more: 0.884 over 460 updates, every window before it level; with 7 alone both play the same: 1.0000 over 520 updates.
- Pace pass: C39B
- Hook cost: the hook's own work is about 1,300 T (3.5 MHz) a draw. The rooms' main loop 0xBCBD has no HALT (it runs free), so that alone slowed the rooms to 0.948. The stubs now run the game's own plot at 28 MHz and wait at the caller's speed for what is left of the original's time (PAD_* in the asm): man 15.0k T, lander 31.6k, craft 61.9k, creature 4.5k, as the original between the two cores' memory speeds.
- Pace loop: 0x7481: 1.0000 worked out over the recording: 60 waits, 1 with hook work, 0 end a frame late
- Pace loop: 0xC214: 0.9924 worked out over the recording: 10 waits, 10 with hook work, 10 end a frame late
- Pace loop: 0xC215: 1.0000 worked out over the recording: 10 waits, 10 with hook work, 0 end a frame late
- Pace loop: 0xC24A: 1.0000 worked out over the recording: 9 waits, 9 with hook work, 0 end a frame late
- Pace loop: 0xC479: 0.9982 worked out over the recording: 649 waits, 649 with hook work, 2 end a frame late
- Pace loop: 0xC798: 1.0000 worked out over the recording: 75 waits, 75 with hook work, 0 end a frame late
- Pace loop: 0xC810: 1.0000 worked out over the recording: 8 waits, 1 with hook work, 0 end a frame late
- Pace loop: 0xC834: 1.0000 worked out over the recording: 16 waits, 16 with hook work, 0 end a frame late
- Pace loop: 0xC8EA: 1.0000 worked out over the recording: 150 waits, 5 with hook work, 0 end a frame late
- Pace loop: 0xCADE: 1.0000 worked out over the recording: 103 waits, 103 with hook work, 0 end a frame late
- Pace loop: 0xCC2F: 1.0000 worked out over the recording: 40 waits, 1 with hook work, 0 end a frame late
- Pace loop: 0xCC93: 1.0000 worked out over the recording: 94 waits, 94 with hook work, 0 end a frame late
- Pace loop: 0xCE3F: 0.9915 worked out over the recording: 18 waits, 18 with hook work, 1 end a frame late
- Pace loop: 0xCE75: 1.0000 worked out over the recording: 40 waits, 40 with hook work, 0 end a frame late
- Pace loop: 0xCE8D: 1.0000 worked out over the recording: 105 waits, 105 with hook work, 0 end a frame late
- Look moment 1: the lander low at the right edge, the ship below left, planet and moon: same places, white on blue as in the original.
- Look moment 2: the lander high, one lost craft red in the panel: the same picture as the original, no dot beside the figures.
- Look moment 3: the lander at the bottom right corner in front of the frame: whole, the frame unbroken.
- Look moment 4: the lander right of the middle, two lost crafts red: the same, nothing left where it flew before.
- Visible colour cells (verify counters): method: at every figure plot, each colour cell holding a figure pixel, the build's attribute byte after the hook against the byte before the plot and the original's; 132,387 cells checked over the 14,623 frames, 0 holding a figure colour, the original 0 (both plotters write no attribute: a figure shows in its cell's ink).
- Blitter evaluation: nothing to move: the patterns are uploaded once at the start by the setup (16K, OTIR), a hook writes 100 attribute bytes. The screen clears stay the game's own code.
- Design asks: effects, colour differs
- Overlay: the plotters keep their stores, the sprites cover the figures. The overwrite plotter clears its whole box, so the original never shows scenery inside a figure's box.
- Inside = ink to the left and right in the row, and above and below in the column, over the figure's whole width.
- A figure placed outside the pixel area is hidden: the game XORs object B at 0xFFE0 with graphic 0.
- Build scans: scratch.area 0x5F00-0x64FF: the whole recording (14,623 frames, read and write) and the snapshot's own start path (3,000 free-run frames) touch none of 0x5EB2-0x653F; lowest game SP 0x6540, deepest hook stack about 30 bytes.
- Build (B2 redesign, 2026-12-22): every byte the hooks write is in the hook page (the stub bank's upper 8K page, page 21), mapped at slot 0 only inside the hooks; the game's RAM holds the site patches and 375 bytes of constant entry stubs at 0x5F00 (scratch.area): page in, R latched, the body, R set, ROM back, the displaced instructions. The game's memory is the original's at every hook return, so the divergence check needs no own range. Interrupts (IM 1, never DI): one taken while the page is at slot 0 lands on the page's 0x0038 (p_isr), is marked pending and R is put back as it was before the acknowledge; the stub's exit (s_pend), with the ROM back and R already set, runs the ROM handler by RST 0x38: R then counts it as the original does. Around a plot the page comes in twice, before it and after it. Verified by unit cases with an interrupt at five points of every hook kind and one in the wait after the plot (inside R's latch included) against the original taking it at the hook's return, every register (R included) and memory compared, and two negative controls (no handler; R one off).
- Pace pass: C39B; divergence (free run on the build of 2026-12-27, 1,000 frames, 269 passes): PASS, one timing divergence (an interrupt more in the original's window), pace over the strict windows 1.000.
- ROM: the scrolling message and the sounds call the 48K ROM's BEEPER (0xC2D0 CALL 0x03B5), which the Next's own ROM continues in a second ROM. Every build, the plain one too, brings Sinclair's ROM (`plain_rom: sinclair`; the hook page stays in slot 0 over it).
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: 1 figure(s) only crossed cells whose ink is their colour (first at frame 175 (40, 127)): one read from the cell would look the same; 4 moments, pace 1.00 (simulator; emulator 1.0000); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0000); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 37 pictures worked out from the game with no dot of our own, 0.54 s at start-up; nothing of the game is carried any more (9,344 bytes before).
- [kb lesson.depth-draw-order-move-to-top] failed: fixed sprite numbers per figure type and calling site (XOR pair lowest, 32 x 16 highest); fixed sprite numbers failed the depth check in the first whole-recording run (first at event 324, a 16 x 16 figure behind one drawn earlier), because the 16 x 16 and 32 x 16 figures are drawn in either order. Cost: one build. Warning sign: the probe showed per-frame draw orders "X A" and "B C" both ways round.
- [none: game-specific] failed: the first build read the slot number after popping it (sprite numbers 61, 10, 11 and toggle writes past the table, memory differs at 0x6442). The whole-recording event checker found it at event 1.
- [kb lesson.depth-draw-order-move-to-top] worked: moving each drawn figure's sprites to the top hardware numbers, with shadow attributes written out in order, passed all 89 overlaps checked. It applies when draw order between figures changes; a game with one fixed order can keep fixed numbers.
- [kb lesson.sprite-per-calling-site-leaves-ghosts] failed: one sprite slot per calling site. The man has one record and ten callers, so old men stood beside him in every room, and the lander over the bonus text. The verify had passed because a model with the same slot rule passes. Found by asking the original's screen at the frames' ends whether each figure's ink is still there; that look is part of the verify now.
- [kb lesson.fast-draw-must-pad-to-original-time] worked: the game's own plot at 28 MHz pays for the hook, a wait makes the total the original's. Needed because the room loop has no HALT: the main pace pass (0xC39B, the lander's descent) showed 1.00 while the rooms ran at 0.948.
- [kb lesson.start-and-interrupt-on-the-nexts-own-rom] failed: plain and sprite build stopped in the simulator at the first BEEPER call (0x03C5) once the boot model held the Next's ROM. Cured by Sinclair's ROM in every build.
- [none: game-specific] worked: hiding a figure whose screen address is outside the pixel area. The game XORs object B at 0xFFE0 with graphic 0, which the sprites must not show.

- [local: a B1 slip in this engine, fixed in its hooks] failed: B1 left R unkept because the game never reads R; B2's divergence check compares R at every hook return and failed the first check (attempt 1, 376 hook side effects). Fixed with rin / rout (constant delta 120). Warning sign: the notes said 'R is not kept'.
- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] failed: hook state kept in game RAM (scratch.area) is pruned from the build's own bytes as soon as a state byte equals the original's value (0) at a pass; its next change is then a 'hook side effect' (0x642C XOR-object flag, 0x6461 tables). Filling the image so every stub byte differs at boot did not help. Fixed in B2 by the hook page (lesson above). Cost: B2 stopped once.

- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] worked: hook state moved out of game RAM into the hook page at slot 0 (mapped only inside the hooks); the free divergence run then passed with no own range.
- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] failed: running the ROM's IM 1 handler at once from inside the hook (RST 0x38 with the ROM switched back) kept every interrupt but lost its M1s from R (the exit sets R absolutely): the free divergence run parked as unknown at the one interrupt that came inside a hook (R 0x10 against 0x17). Fixed by the pending flag and the run at the exit (s_pend).

## Open
- The whole verify with the plots compared to their return, a longer divergence run, the speed test and OverSpec are owed on the build of 2026-12-27.
- The craft's way differs from run to run: its turns come from bytes at the pointer 0x5B99, which the menu loop counts up (0x9508), so the time spent in the menu is the seed. Two emulator runs are alike only with the menu left on the same pass.
- Hardware: the hook page at slot 0 and the deferred IM 1 handler need a board check (sprites, no lost frame ticks).

## Friction
- reuse: [none: own engine; the patch, build and boot-check helpers came from the shared toolkit]
- retries: [local: start keys, notes form and one hook fault of this engine] the start keys tried four times until the pass ran, one template line at A0, one file outside the game at B1, and the hook state in game RAM that failed one divergence check (lesson above); none was a toolkit mistake
- environment: [none: local clone, no network]
- hand-rolled: [local: auto has no stop-at-first-failure view with the sprite state] an event-by-event checker over the whole recording (stops at the first failing event and prints the sprite attributes). auto stops at the first failure without the sprite state, so it was hard to debug.
- scratch: [local: game-specific probes and checker] probes, the event checker and the B2 hook-cost probe in the run folder's scratch, not kept in the repo (game-specific)

## Technique use
- [none: no shared card fits (A1: 0 eligible cards); own design]

## Lesson use
- lesson.sprite-order-and-layers: used (NR 0x15 = 0x01, the higher number in front)
- lesson.xor-parity-not-on-screen: helped (the screen clear hides the XOR pair and clears its shown state)

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B1 (sites, hooks, engine, both .nex boot, first differential check over the recording).
- 2026-12-22 stage B2 redesign (hook state into the hook page at slot 0, interrupts deferred to the stub exit with R counted; fixed colours per the owner's rule of 2026-12-22).
- 2026-12-27 rebuilt to the painting contract: five figures by the game's records, static 4-bit patterns, six clears and the wipe hooked, the plot at 28 MHz with the time given back; options for the outline and the original's XOR look.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
