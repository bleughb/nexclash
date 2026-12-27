# jasons_gem (48K, Mastertronic platform adventure, 1985)

## Next session
Stage: B2 redesigned (attempt 1 of 2 spent, check not rerun); not releasable until the engine is paintable (see Open). Inputs: Jason's Gem (1985)(Mastertronic).tap md5 064e4308, jasons_gem.rzx (14623 frames). Start with: the B2 check, then B3 when the owner's look is in.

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
- Engine design (B1): one hardware sprite per figure record: hooks at the ends of the five figure callers (0xBDA5, 0xC39B, 0xCA27 for 0xBDB7; 0x8254/0x8281/0x82AA and 0x8352/0x837F/0x83A8 for 0x822E) set the sprite from the record's position and graphic; the plotters' screen stores become same-length stores of the background only (lesson.nop-stores-keep-timing), after B1 measures whether the game reads figure pixels back (collision); if it does, the ULA keeps the original pixels and the sprites overlay them. Sprites hide at the screen clears 0xC33E/0xC8C0 and while the scrolling message 0xC2E7 runs.
- Sprite look (owner rule 2026-12-21): every sprite solid inside its figure's mask, never see-through, no outlines; the ULA shows only outside the mask. The XOR pair 0x822E also become solid sprites (the original XOR look is not kept by default).
- Depth (owner rule): figures drawn later are in front: sprite numbers in the game's draw order each frame (0xBDA5 / 0xC39B / 0xCA27 / 0x822E calls as they run).
- Speed (owner rule): the hooks run at 28 MHz, padded to the original's time where the game times itself; sprite patterns come from a cache built once per graphic (the graphics are fixed tables, 0x5B6B / 0x5BA2 / 0xFF14 / the 0x822E frames); overall timing stays the original's.
- Defaults (A1 step 3): 1 every figure a sprite, from every caller of 0xBDB7 and 0x822E; 2 scenery, HUD, score, scrolling message and text stay on the ULA; 3 depth: draw order, later in front; 4 colour: each figure's most common on-screen cell colour, one per figure type (the plotters write no attributes); 5 sprites off on the title, the screen clears and the message scroller.
- Default 1: met: every caller of both plotters is hooked (0xBDA5, 0xC39B, 0xCA27 and the six 0x822E calls); the verify compares the sprite layer at every plot over the whole recording.
- Default 2: met: the hooks write sprite ports and their own stub RAM only; the verify finds every byte from 0x4000 up (screen, attributes, HUD, score, message) the original's at every hook.
- Default 3: met: each drawn figure moves to the top hardware numbers; the verify checks every overlap (89 in the first 6,056 frames) and the control 'front/back swapped' is caught.
- Default 4: met: one colour for every figure type, white ink on blue paper (0x0F), the cell colour of 97% or more of every type's draws; the visible colour cells are the original's (0 changed).
- Default 5: met: hide_sprites turns every sprite off at each screen clear 0xC33E; the scrolling message 0xC2E7 runs only after a clear (12 of 12 times) and before the next figure draw.
- Effects: anything drawn by other code than the two plotters (shots, the landscape) stays on the ULA as the original (standing answer).
- Pace start: 102-111:4; 166-173:6
- Pace keys: 7,0
- Pace pass: C39B
- Hook cost (replay, real time in 3.5 MHz T, hooks at 28 MHz over the original plotter): fig8 0.67 calls a frame (worst 3), 15.0k T original, 26.2k with the hook; fig16 0.06 (worst 1) 31.6k to 42.4k; fig32 0.007 (worst 1) 61.9k to 75.6k; XOR 1.61 (worst 4) 4.5k to 7.6k; clear 145.3k to 146.3k. Worst frame 48.1k to 82.8k T. Simulator pace 1.00 with and without keys (377 passes each in 1,500 frames; busy T a pass 171.6k to 196.1k): the game waits for its frame, so the cost hides in its spare time.
- Visible colour cells (verify counters): method: at every figure plot, each colour cell holding a figure pixel, the build's attribute byte after the hook against the byte before the plot and the original's; 18,738 cells checked in the first 6,056 frames, 0 holding a figure colour, the original 0 (both plotters write no attribute: a figure shows in its cell's ink).
- Blitter evaluation: CPU: the hooks move no block of bytes; the only stream is sprite patterns, 256 bytes a 16 x 16 sprite to the pattern port (fig8 1 sprite, fig16 1, fig32 2, XOR objects 0.5 a call on average: the erase uploads none), 396 bytes a frame on average over the 14,623 recording frames, worst frame 1,024, each byte expanded by the CPU from 1-bit graphic and mask bits (the blitter copies and fills bytes but does not expand bits), below the crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark). The screen clear 0xC33E (145k T, 12 calls) stays the game's own code. Candidate, owed (not built): a pattern cache by graphic address would drop the expansion and upload of a graphic already shown (about 9k of the 11k T a fig8 call adds). No DMA job, so the core 3.03.00 DDMA review has nothing to gate; the no-blitter path is the build.
- Design asks: effects, colour differs
- Design changes (B1):
  - Overlay instead of background-only stores: the plotters keep their stores, the sprites cover the figures. The overwrite plotter clears its whole box, so the original never shows scenery inside a figure's box, and the overlay looks the same. No game screen read had to be proved or faked.
  - Sprite look (owner rule, item b "solid by default; see-through only where the original shows figures see-through"):
    - The 8 x 16, 16 x 16 and 32 x 16 figures are SOLID. Evidence: plotter.entry writes a 0 graphic bit as a cleared pixel (OR C / XOR C), so the original shows nothing through them.
    - The XOR pair are SEE-THROUGH, ink pixels only. Evidence: the original XORs them, and 538 of 11,790 draws in the recording land on set background pixels (7,863 pixels inverted, not covered).
  - Inside = ink to the left and right in the row, and above and below in the column, over the figure's whole width (a 32 x 16 figure is one shape over its two sprites).
  - Depth: fixed sprite numbers failed the depth check (the 16 x 16 and 32 x 16 figures are drawn in either order). Each draw now moves the figure's sprites to the top hardware numbers. An order table and shadow attributes in the hook RAM keep the rest in order.
  - Slots: one logical sprite per calling site, in first-use order: 8 x 16 12 entries, 16 x 16 6, 32 x 16 2 x 2, XOR objects by record. A caller that draws twice in a frame (0xBEEB, a falling figure at two rows) keeps the last place.
  - A figure placed outside the pixel area is hidden. The recording has the game XOR object B at 0xFFE0 with graphic 0.
  - Colour: white ink, blue paper (0x0F). Every figure type's cells hold 0x0F in 97% or more of draws (probe over the recording).
- Build (B1): stubs in scratch.area 0x5F00-0x64BF (1471 of 1472 bytes). Scans: the whole recording (14,623 frames, read and write) and the .z80's own start path (3,000 free-run frames) touch none of 0x5EB2-0x653F. The setup at 0xD000 sets sprite palette entries 0x10-0x1F to the Spectrum colours, hides 128 sprites and turns sprites on. Hooks run at 28 MHz and give the caller's speed back. Interrupts are left as the game has them. R is kept (B2): rin at each hook's first instruction saves R, rout sets entry R + 120 (bits 6:0, bit 7 kept) the same 3 + O M1s before every return point; the verifier compares every register, R included. Stubs 1536 bytes (0x5F00-0x64FF, 0x40 below the lowest game SP; the deepest hook stack seen is 26 bytes). Every stub byte reads non-zero within 5 bytes in the image (filler, free table entries 0xFFFF), so the whole block is the build's own at boot.
- Build (B2 redesign, 2026-12-22): every byte the hooks write is in the hook page (the stub bank's upper 8K page, page 21), mapped at slot 0 only inside the hooks; the game's RAM holds the site patches and 204 bytes of constant entry stubs at 0x5F00 (scratch.area): page in, R latched, the body, R set, ROM back, the displaced instructions. The game's memory is the original's at every hook return, so the divergence check needs no own range. Interrupts (IM 1, never DI): one taken while the page is at slot 0 lands on the page's 0x0038 (p_isr), is marked pending and R is put back as it was before the acknowledge; the stub's exit (s_pend), with the ROM back and R already set, runs the ROM handler by RST 0x38: R then counts it as the original does. Verified by unit cases with an interrupt at five points of every hook kind (inside R's latch included) against the original taking it at the hook's return, every register (R included) and memory compared, and two negative controls (no handler; R one off).
- Colour (owner rule 2026-12-22, item 4 replaced): fixed, never read from a cell at run time: ink pixels palette entry 0x17 (Spectrum white, not bright: the player's dark white), paper inside the outline entry 0x11 (blue), the same for every figure type (the game's own 0x0F in every cell). Set in asm/jasons_gem_hooks.asm (the setup's palette and the INK / PAPER indices) and nexclash/jasons_gem.py (INK, PAPER), to change after a board test.
- Outlines (owner rule 2026-12-22, item c replaced): none: every figure is dark white with a blue body on the game's blue paper, so it already stands out.
- Pace pass: C39B; divergence (free run, 1,500 frames, 378 passes): PASS, one timing divergence (an interrupt more in the build's window), pace over the strict windows 0.999.
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Lessons
- [kb lesson.depth-draw-order-move-to-top] failed: fixed sprite numbers per figure type and calling site (XOR pair lowest, 32 x 16 highest); fixed sprite numbers failed the depth check in the first whole-recording run (first at event 324, a 16 x 16 figure behind one drawn earlier), because the 16 x 16 and 32 x 16 figures are drawn in either order. Cost: one build. Warning sign: the probe showed per-frame draw orders "X A" and "B C" both ways round.
- [none: game-specific] failed: the first build read the slot number after popping it (sprite numbers 61, 10, 11 and toggle writes past the table, memory differs at 0x6442). The whole-recording event checker found it at event 1.
- [kb lesson.depth-draw-order-move-to-top] worked: moving each drawn figure's sprites to the top hardware numbers, with shadow attributes written out in order, passed all 89 overlaps checked. It applies when draw order between figures changes; a game with one fixed order can keep fixed numbers.
- [none: game-specific] worked: hiding a figure whose screen address is outside the pixel area. The game XORs object B at 0xFFE0 with graphic 0, which the sprites must not show.

- [local: a B1 slip in this engine, fixed in its hooks] failed: B1 left R unkept because the game never reads R; B2's divergence check compares R at every hook return and failed the first check (attempt 1, 376 hook side effects). Fixed with rin / rout (constant delta 120). Warning sign: the notes said 'R is not kept'.
- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] failed: hook state kept in game RAM (scratch.area) is pruned from the build's own bytes as soon as a state byte equals the original's value (0) at a pass; its next change is then a 'hook side effect' (0x642C XOR-object flag, 0x6461 tables). Filling the image so every stub byte differs at boot did not help. Fixed in B2 by the hook page (lesson above). Cost: B2 stopped once.

- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] worked: hook state moved out of game RAM into the hook page at slot 0 (mapped only inside the hooks); the free divergence run then passed with no own range.
- [kb lesson.hook-page-at-slot0-r-transparent-interrupt] failed: running the ROM's IM 1 handler at once from inside the hook (RST 0x38 with the ROM switched back) kept every interrupt but lost its M1s from R (the exit sets R absolutely): the free divergence run parked as unknown at the one interrupt that came inside a hook (R 0x10 against 0x17). Fixed by the pending flag and the run at the exit (s_pend).

## Open
- Painting contract not met (tools/doccheck.py FAILs): no RECOLOUR, recolour, COLOURS, colour_identity, scenery_map, no 1-pixel margin, no outline option. Needs an engine redesign: 18 x 18 and 34 x 18 boxes take 2 / 4 / 6 sprites for the 8 / 16 / 32 wide figures, so 4-bit patterns made at run time (RECOLOUR['roles'] made + dress_figures). Full slot tables (12 x 8, 6 x 16, 2 x 32, 2 XOR) would need 68 sprites, over 64 double-buffered 4-bit pattern pairs; the recording shows at most 5 sprites at once in 6,056 frames, so size the tables by the calling sites really used.
- The XOR pair stay see-through by default; the newer rule wants solid by default with "Original see-through" as an option.
- Hardware: the hook page at slot 0 and the deferred IM 1 handler need a board check (sprites, no lost frame ticks).

## Friction
- reuse: [none: own engine; the patch, build and boot-check helpers came from the shared toolkit]
- retries: [none: no attempt lost to a toolkit mistake]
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
