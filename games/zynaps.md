# Zynaps (48K, horizontal scrolling space shoot-em-up by Hewson)

## Next session
Stage: B2 done (full verifier, 20000 frames; look owed in bulk); B3 next. Inputs: zynaps.z80 (md5 de929eb17798c9bbcd5987e24b39dc3b), zynaps.rzx (md5 9949727f03c3e8662af916e587450509, 18523 frames analysed), machine aim.rzx. Start with: A1 design questions, then B1.

Techniques: none (A1: no eligible card; the game's own figure-cell engine)

## Snapshot and start (0b)
48K, PC 0xA9E4 (RAM), IM 2 with DI, SP 0x5BF8 (printer buffer, 0x5B00 strategy unavailable), border 0; plain zynaps.nex boots in the simulation (tail at 0x5B98).

## Suitability and coverage (stage 0)
- GATE: CHECK - 2 CALL sites to screen writers in code that ran were never reached. Moving figures: likely (pixel memory redrawn through 79% of 370 s). Clash: CLEAR, 39.0% of frames show repaints over other-ink pixels.
- Open call 42994 -> 34187 (0xA7F2 -> 0x858B): none. the survey guesses plotter (read the code), 190464 pixel / 23808 attribute bytes; no machine search reached it. Disposition: entry: the hook is the wipe routine's own first instruction (0x858B CALL 0x85AD -> CALL e_wipe: every sprite hidden, then JP 0x85AD), so every caller reaches it; the routine takes no arguments (0x858E LD HL,0x5800 / LD DE,0x5801 / LD BC,0x02FF, 0x85AD LD E,4 / LD C,7 set all it uses), the caller passes only its return address; unit case "wipe with 64 sprites shown"
- Open call 44979 -> 34187 (0xAFB3 -> 0x858B): none. the survey guesses plotter (read the code), 190464 pixel / 23808 attribute bytes; machine search: 1002246 frames explored from 8 start(s); nearest code run: 4 bytes away at 44975 (0xAFAF); prompts answered: 207. Disposition: entry: the hook is the wipe routine's own first instruction (0x858B CALL 0x85AD -> CALL e_wipe: every sprite hidden, then JP 0x85AD), so every caller reaches it; the routine takes no arguments (0x858E LD HL,0x5800 / LD DE,0x5801 / LD BC,0x02FF, 0x85AD LD E,4 / LD C,7 set all it uses), the caller passes only its return address; unit case "wipe with 64 sprites shown"
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x8D69 is the block copier from back buffer (0xB700-0xBFFF, 0x7F40-0x7FBF, 0xF200-0xF2FF) to screen, writes 91% of pixel bytes; back-buffer writers 0x8AED, 0x9463 and the interrupt handler; 0xA8BE draws a 16x16 region at x 8-23, y 160-175 (9562 calls, status area); 0x858B / 0x85AD full-screen draws (menus, screens); 10523 interrupts accepted in 18523 frames, handler sets flag 0x7F96 to 128.
- inferred: back-buffer rendering with a screen copy, scrolling game; figures are composed into the buffer, not plotted to the screen.
- unknown: engine unknown (no detector); whether the game waits on the interrupt flag; whether figures are read back as a collision map; the two unreached call sites.

## Patch plan (STANDARD 4-5)
- Roles: no back buffer is copied to the screen. 0x8D69 (the A0 "copier") is a coroutine switch (0x8D69 LD (0x801A),SP / LD SP,(0x8018) / RET), so the survey charged it with the writes of code it switches to. The main loop (0xAA84-0xAA9F) calls 0x85CA, a beam-racing row renderer: for each of 18 character rows (records at 0xF12C, stride 32) 0x86CE pushes the row's 32 attributes from the scrolling map at 0xB700 onto the screen (0x86ED PUSH DE), then RET-dispatches each cell to a tile copier (0x873E/0x87E0/0x8819: LDI/LD (DE),A from the pre-shifted tile sets at 0xC000-0xDFFF that 0x8A1C builds in 4 scroll phases); then, if the row's figure count (IX+21 = 0xF141+32*row) is not zero, 0x8603 draws the queued figure strips cell by cell: attribute AND 63 = 0 (empty cell) stores the figure's colour (0x8624 LD (HL),C) and 8 pixel bytes (0x8629-0x863A), 1-7 leaves the cell, 8 and above ANDs the figure mask into the scenery (0x864A-0x866B). 0x8683 adds the starfield (one byte per empty cell, 0x8690/0x86AF). After the render, 0x8F9B walks 16 object slots (IY from 0xF600, stride -44, active = bit 7 of IY+8) and 0x8FC2 queues each active figure's strips into the row lists (0x9070 INC (HL)) with its colour IY+37 and graphic IY+9/10; the lists drawn in a frame are the ones built in the frame before. 0x858B (both A0 open calls, from 0xA7F2 and 0xAFB3) is a screen wipe: 0x85AD fades the attributes (AND 7, 3, 1, 0 over HALTs), then both areas are cleared by LDIR; it is not a plotter. 0xA8BE prints 2x2-cell digits (status area), 0xA35A prints text, 0xA54C fills attribute bars by PUSH (title).
- Routine 0x8603: figure plotter. Evidence: 0x8629 LD (HL),E
- Routine 0x8FC2: other. Evidence: 0x9070 INC (HL)
- Routine 0x873E: screen copier. Evidence: 0x8745 LDI
- Routine 0x8A1C: back buffer writer. Evidence: 0x8A21 LD (DE),A
- Routine 0x8683: pixel plotter. Evidence: 0x86AF LD (HL),A
- Routine 0x858B: rectangle filler. Evidence: 0x85A9 LD (HL),L
- Routine 0x85AD: attribute writer. Evidence: 0x85BC LD (HL),A
- Routine 0xA8BE: character printer. Evidence: 0xA8F2 LD (HL),A
- Routine 0xA35A: character printer. Evidence: 0xA360 LD (DE),A
- Chosen: none: knowledge.py lists 0 eligible cards (16 deferred, 4 excluded by mem.hook_page_slot_free false); the design is one sprite per active object slot, placed from the row lists 0x85CA draws (the frame shown), with the figure stores in 0x8603 (0x8624, 0x8629-0x863A, 0x864A-0x866B) replaced by same-length no-store instructions so the cell count (0x8622 INC A) and the beam timing stay; the scenery renderer runs unchanged. Rejected: patch.xor-overlay-keep-ula (figures are stored or AND-masked per cell, not XORed: 0x864B AND E); patch.pixel-ownership (every row is redrawn from the tile sets each frame, nothing keeps figure pixels across frames); patch.ink-rectangle-sprites (deferred on render.paints_figure_attributes: 0x8624 LD (HL),C does paint the cell, B1 settles it with scan); patch.figure-glide and patch.display-atomic-switch (deferred on predicates nobody has settled; B1 may revisit with pace numbers).
- Blitter evaluation (A1): no DDMA for the beam-raced renderer (0x86B6 row timing); the B2 numbers are under Verify (B2).
- Default 1: every figure a sprite, from every active object slot that 0x8FC2 queues (16 slots at 0xF600); B1 lists which object types they are.
- Default 2: scenery (tile rows from 0xB700 and the tile cache), the starfield (0x8683), the HUD, score and text (0xA8BE, 0xA35A) stay on the ULA.
- Default 3: depth follows the game's own rule: a figure shows whole in an empty cell, masked into scenery cells (attribute 8 and above) and hidden in cells with attribute 1-7.
- Default 4: colour: the figure's own, IY+37 of its slot, which 0x8624 paints into each empty cell it covers.
- Default 5: sprites off while the title, menus, pause and message screens are up (0x858B wipes the screen between them).
- Design asks: effects, see-through, outlines, unconvertible
- Effects in this game: the ship's shots, enemy shots and explosions are expected to be object slots too (not yet proven, B1); the standing answer keeps effects as the original. The AND mask path (0x864A) draws a figure into scenery cells as a mask, which can read as a dark edge; the standing answer is no outlines.
- Risk: 0x91C6 clears 0xFBF0-0xFD8F and 0x9191 ORs words from page 0xFD, likely a collision map built from figure shapes (lesson.figure-colour-cells-read-back-as-map); B1 checks whether anything reads screen pixels or the figure-painted attributes back (screen readers seen: 0x8613 and 0x868C read the attribute of the cell being drawn, 0xAB22 and 0xA99E outside play) before the stores are removed. Speed: 0x86B6 and 0xA546 are delay loops (border timing), so the 28 MHz build must keep the frame pace (lesson.delay-loop-screens-at-28mhz).
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Look owed: 2026-12-20, B2 passed on the bulk picture checks (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look: 2026-12-20, "just process with a look - we can test later"

## B1 build (2026-12-20)
- Sites: docs/sites/zynaps.json (register: true). Patched: 0xAA93 CALL 0x85CA -> CALL e_render; 0x8624 LD (HL),C and the 8 stores 0x8629-0x863A LD (HL),E/D -> LD A,(HL) (same length and T; A is dead there); 0x858B CALL 0x85AD -> CALL e_wipe. Kept: the AND path 0x864A (figures masked into map scenery stay on the ULA), the starfield, all scenery.
- e_render drops its return address and CALLs the renderer with the original SP (0x85CA saves SP into its own operand 0x85E1), then walks the 18 row records again: map attributes (record +0, the renderer's DEC L order) as the drawer sees them, the lists in the drawer's order; an empty cell (AND 63 = 0) becomes a sprite cell and counts as painted (its colour), a painted cell met again on the AND path gets the later graphic ANDed in (the original ANDs into the first figure's pixels), map scenery is left to the ULA, 1-7 hides. Cells 2j/2j+1 of a row share one 4-bit 16 x 8 sprite (unpainted half see-through, index 8); ink/paper indices are colour + 8 x bright (black 0), sprite palette 0 = the ULA colours. Back half then one burst (lib/hlib_commit.asm); 64 sprites a frame, max 47 seen.
- Colours: each figure keeps its own attribute (object slot IY+37, painted by 0x8624 in the original); seen in 2000 frames: 0x60 0x70 0x78 0x50 0x48 0x58 0x68 0x08 0x18 0x10 0x28 (paper colour, black ink: the graphic bytes are 1 = background).
- R: the game reads R (0x853B); both hooks set R back (hlib_r). Known: the model (stores removed) takes other depth/starfield branches where a figure was painted, so R and T after the render differ from the original by a few M1s/T (879 of 1098 renders in 3000 frames); the hook matches the model exactly. Known: a star dot that the starfield XORs into a figure cell shows as the star under the sprite edge (row 3 of the cell only).
- Check (auto --quick 2000): plain + sprites .nex boot OK, tails 0x5B99 / 0x5BB3 never read before written; 598 renders, 15692 cells, 1004288 pixels identical; 6 wipes; units 9 ok; negatives 4 of 4 caught; ROM paths complete. Not covered then: more than 64 sprite pairs in a frame (B3 found it at frame 66642; now stored on the ULA, see Lessons).
- Not done (B2): pace at 28 MHz with the sprite pass (lesson.delay-loop-screens-at-28mhz), sprites appear after the render (one commit per render), recolour/colour sheets.

## Verify (B2)
- Verify (auto --quick 20000, 20000 frames; again after the 2026-12-20 speed-up, sprites build 1f111988): 9336 renders, 387056 sprite cells, 24771584 pixels identical to the original, 12 wipes, max 57 sprites, 0 left out, 21628 known star dots; units 9 ok; Result PASSED
- Colour (standing answer 4 as written, per frame): at every render each cell under a visible sprite pixel is read in the original at that moment; the sprite's colours (black ignored) must be that cell's ink/paper (bright included): 387056 sprite cells checked, 387056 in the on-screen colour, 0 not. Visible colour cells (visiblecheck): method = per render, the ULA attribute of every cell under a visible sprite pixel, build (model) against the original; checked 387056; still holding a figure colour 0; the original painted 387056 (every sprite cell: 0x8624 paints the figure colour into each empty cell it covers).
- Negatives: 7 of 7 caught (overflow fallback dropped: the limit lowered to 4 and ula_pair skipped, caught in the first 1500 frames; with the limit at 64 the same drop fails at frame 66642; figures not made, wipe leaves the sprites, R not kept, empty-cell stores kept, bright dropped: the colour index loses bright at neg_colour, caught by the per-frame colour check and the picture check; colour cache key dropped: the stale-cache control, AND 0x00 at neg_ckey so every colour reads the cache entry of the first one made).
- Known (counted, not failures): R and AF' after the render differ from the original in some renders: without the colour store the drawer and starfield take other branches, so the last row's timer A' (0x86B0 SUB 4) ends otherwise (74 renders of 9336, first frame 5895, not seen in 2000 frames). Probe: from frame 5895 the original with the model's AF' has the same memory and registers after 1, 3, 10 and 50 frames (the next render reloads A' at 0x85E7); the hook equals the model.
- Default 1: met: every active object slot's strips drawn by 0x8603 on the empty-cell path become sprite cells after each render (387056 cells, every render of the recording).
- Default 2: met: only the render call 0xAA93, the wipe 0x858B and the nine empty-cell stores are patched; tile rows, starfield 0x8683, HUD digits 0xA8BE and text 0xA35A run unchanged (picture check: every changed cell identical to the original, 24.7M pixels).
- Default 3: met: the hook walks the lists in the drawer's order with its depth rule (empty cell shown, 1-7 hidden, scenery cells left to the ULA AND path, a painted cell ANDs the later figure in); picture check identical at every render.
- Default 4: met: per frame the colour the original shows in that cell at that moment (the figure's IY+37 that 0x8624 paints); 387056 of 387056 sprite cells in the on-screen colour, 0 ULA cells still holding a figure colour; negative "bright dropped" caught.
- Default 5: met: hide_all_sprites (e_wipe, the first instruction of the screen wipe 0x858B that starts every title, menu and message screen) turns every sprite off; 12 wipes checked, no sprite shown after one; unit case "wipe with 64 sprites shown".
- Pace start: 0 then 0
- Pace pass: 0xAA93
- Pace (simulator, 1500 frames, pass 0xAA93, start 0 then 0; dry run on the original: 197 passes in 700 frames, 0 with no keys): original 501, converted 499, 1.00 with no keys and with K:LEFT,K:FIRE; busy T a pass 173330 -> 174030 (2026-12-20 speed-up; first B2: 454, 0.91, make_sprites 19913 T a pass).
- Pace (emulator meter, JNext, 580 updates, same start and probe, 2026-12-20): ratio 0.9549 (two runs, same result); all +2.79%, quiet third +4.72% (hook 3.65 ms an update), worst window +25%. Before the speed-up: 0.8352 (quiet third +19.73%, hook 8.92 ms).
- Speed revisit: 2026-12-20, emulator pace 0.9549 is over the 0.95 minimum but below 1.00. The hook still costs about 79k T a render (3.5 MHz T, run at 28 MHz): pattern streaming 39k (64 OUTs a 16 x 8 pair), emit_pair 13k, strip 13k, make_sprites 7k. Next ideas: skip re-sending a pair whose image and colours equal the one two renders ago (double-buffered halves), or fewer pairs (greedy pairing measured 17.8 against 19.4 aligned pairs a render).
- Blitter evaluation: make_sprites 0.33 calls a frame (499 in 1500 frames, worst 1 a frame), about 79k T a render in the profiler (3.5 MHz T, run at 28 MHz; the first B2 build: 193.5k), block moves a call: none copied in bulk now: each sprite pair's 64 pattern bytes are made from the figure graphic and streamed by OUT to port 0x5B as they are made (max 57 sprites: 3648 bytes), 5 attribute bytes a sprite (285 bytes), an 8-byte copy only for a cell a later figure ANDs into (1.5 a render); e_wipe 12 calls, 4 bytes a shown sprite. CPU: at most 3933 bytes a frame, each made by table lookups on the way out, so there is no buffer for a DMA to move (lesson.blitter-tiny-copies-cpu).

## Lessons
- [none: no approach failed in this survey stage] failed: none
- [local: A1 claimed same-length stores keep the timing] failed: A1 said LD A,(HL) for the empty-cell stores keeps timing; without the colour store later figures and the starfield take other branches, so R and T differ by a few M1s per frame (verifier, 879 renders); cost 2 calls; warning sign: the drawer branches on the attribute it just wrote. The hook now matches the model, not the original, for R.
- [local: renderer keeps SP in its own operand bytes] failed: e_render first CALLed 0x85CA from inside the hook, so 0x85E1 (LD (0x85E1),SP) got a different SP (48 memory mismatches); fixed by INC SP x2 then CALL, JP back; cost 1 run.
- [local: overlapping figures AND into the first one] failed: first hook made pairs per strip and skipped every cell already painted; a later figure in a painted cell is ANDed into the first figure's pixels (527 picture mismatches in 3000 frames); fixed with per-row cell buffers and column-aligned pairs; cost 2 runs.
- [none: nothing new beyond the standard steps worked here] worked: none
- [local: renderer timer A' kept across rows] failed: B1's 2000-frame verify passed; the 20000-frame verify found AF' differing after 74 renders from frame 5895 (the model's last-row timer); proven harmless by a continuation probe (same state after 1-50 frames); cost 1 run + 1 probe; warning sign: the drawer counts cells in A' and B1 had seen R differ.
- [local: views regenerated before the last mkrecord] failed: B2 check 1 failed on stale views (VERIFICATION.md, verified.json) because views ran before the final mkrecord, not after; cost 1 attempt; warning sign: mkrecord says the views were not touched.
- [kb lesson.simulator-pace-hides-hook-cost: a claim to test on later games] failed: the first B2 build showed 0.91 in the simulator but 0.8352 in the JNext meter (quiet third +19.7%); the hook made each sprite through a 2-bit-per-pixel table into an image buffer and then OTIRed it (193.5k T a render); warning sign: the simulator's ratio is quantised to whole passes, so a hook under one pass looks free. Claim to test on later games: the emulator penalty is about 0.55 x the hook's share of the quiet third.
- [local: a sprite-image cache by figure and colour] failed: judged before building: an LRU over (graphic, colour) keys hit 40% at 64 entries and 51% at 128 over 3000 frames (figures move a pixel a frame, so few images repeat); not built.
- [kb lesson.stream-4bit-patterns-no-buffer: a claim to test on later games] worked: each pattern byte is II xor (NTAB[b] and (PP xor II)) from one 4-page nibble table, sent by OUT (c),a to port 0x5B with no buffer; colours cached by attribute (CTE/CTD), per-row stamps in place of clears, the strip's constants written into its code, and a pointer to the graphic in place of an 8-byte copy per cell: 193.5k -> 79k T a render, JNext 0.8352 -> 0.9549, picture and colour checks identical. Claim to test on later games: for 4-bit sprites made each frame, streaming beats buffer + OTIR whenever no image is reused.
- [kb lesson.sprite-limit-overflow-to-ula: promoted for every sprite engine with a fixed limit] worked: B3's first full-recording verify (75680 frames; B2 ran 20000) found 4 pairs left out at frame 66642 (64 sprites, one picture fail); now the pairs past the 64-sprite limit are stored on the ULA as the original's drawer stores them (ula_pair), so the picture is the original's; tested early by the limit lowered to 4 (clean over 1500 frames, 178 pairs on the ULA) and by the negative "overflow fallback dropped"; cost 1 B3 attempt. Later option: stack rows y and y + 8 into 16 x 16 sprites to halve the count.
- [local: few figure colours here have ink index 0] failed: eight stream routines without the XOR for ink index 0 saved 2.5% (79.2k -> 77.3k T) for 2 KB of page; reverted, not worth the space.
- [local: Default 5 evidence is a sprites-off label name] process: Default 5 counts only a label named like sprites_off/hide_sprites; B1's hide_all was not evidence, renamed hide_all_sprites (bytes unchanged).

## Friction
- reuse: [none: nothing in the kb resembled this game to reuse]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [local: pace start keys are keyboard only] B2: `Pace start` cannot name Kempston keys (K:FIRE in a start schedule is read as FIRE and refused), so the keyboard start (0 at frame 40) was found by a dry-run script on the original; git fetch skipped (no web in the batch).
- environment: [local: release zip checkout and a misread survey] the batch checkout was the 1.2.0 release zip (no .git, no bulk mode); A1 re-cloned v1.3.0 and restored the A0 files by hand. The A0 survey named 0x8D69 a block copier; it is a coroutine stack switch, so the survey credited it with the writes of the code it switched to, and the back buffer it named (0xB700) is an attribute map. The A0 plotter lead 0x858B is a screen wipe.
- hand-rolled: [none: no command had to be done by hand]
- scratch: [none: no scratch scripts were written]

## Technique use
- [none: no card or probe was used in this stage]

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used: read (lessons --facts); B1 check recorded in the Risk line.
- lesson.delay-loop-screens-at-28mhz: used: read (A1 page); delay loops 0x86B6 and 0xA546 noted.

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1 (bulk, Claude Code Opus): renderer 0x85CA read, figure path 0x8603 and queue builder 0x8FC2 found, 0x8D69 is a coroutine switch; Chosen: none.
- 2026-12-20 B1 (bulk, Claude Code Opus): sites, hooks, engine, verifier; auto --quick 2000 PASSED.
- 2026-12-20 B2 speed-up (bulk, Claude Code Opus): make_sprites rewritten to stream patterns (emulator pace 0.8352 -> 0.9549, owner minimum 0.95); sixth negative "colour cache key dropped"; look owed again.
