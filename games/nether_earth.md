# nether_earth (48K, isometric real-time strategy: build robots, capture bases)

Techniques: none (no card: a one-sprite-per-plot conversion of the figure callers of one masked plotter on a back buffer the game clears every redraw)

## Next session
Stage: B3 replay passed 2026-12-21 (Stage log); played on a KS3 by the owner 2026-12-22, build 61a2425a. Next: a measured look of this build, then a later rebuild with fixed figure colours and the paint parts (a rebuild is untested on hardware again). Inputs: nether_earth.z80 (sha256 10e86419dfc5), nether_earth.rzx (92dd3cc4a0b6, 16725 frames, first 15000 surveyed). Start with: `python tools/marks.py flags nether_earth`.

## Hardware
- 2026-12-26, KS3, nether_earth_sprites.nex daf7cfc429ce9ed8a24fd62c16ff3baf (1.1): pass. Owner, of nine games: "the other games play ok and should have a full pass".
- 2026-12-22, KS3, nether_earth_sprites.nex 61a2425aacff5ea8f4cbe2511ad011f3: pass. Owner: "nether earth plays well".
- Rule stamp: B2 passed with the build before the sprite reuse (16fa32a2), so no rule is shown met. Its "no `No figure outlines` option" is that run's: this build makes the option (not board-tested).
- Kept as tested: figure colours counted from the screen cells (`- Default 4:`), against the fixed-colour rule of 2026-12-22.

## Snapshot and start (0b)
48K, PC 0xC4FD (RAM), IM 2 (vector 0xFEFF -> 0xFDFD -> 0xC4FD), DI, SP 0xFFF8, border 0. Plain-.nex boot: nether_earth.nex, converter default tail (no proven-safe tail location), simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 78% of 334 s). GATE: CHECK, 7 CALL sites to screen writers never reached by a person.
- Open call 42965 -> 54317: none. plotter (block copy), 3245234 pixel / 1560 attribute bytes. Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Open call 43548 -> 54317: none. plotter (block copy), same routine. Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Open call 44228 -> 52413: none. plotter guess, 934400 pixel bytes. Disposition: entry: `0xACC4 CALL 0xCCBD` with no arguments; `0xCCBD CALL 0xCFD7` / `0xCCC0 CALL 0xCCC6` / `0xCCC3 JP 0xD071`: the hooks are inside this routine (figure CALLs 0xCCE5, 0xCD8A, 0xCF19, 0xCE50 and the JP at 0xCCC3, patched JP e_commit), so this caller runs the same hooked path as the recorded one
- Open call 44665 -> 54317: none. plotter (block copy). Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Open call 49635 -> 54317: none. plotter (block copy); machine search saw it, replay of the written file did not. Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Open call 49997 -> 54317: none. plotter (block copy); no machine search reached it. Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Open call 50333 -> 54317: none. plotter (block copy); no machine search reached it. Disposition: fallback: 0xD42D is the inline-string text printer (codes AT, colour, next row, size; glyphs from 0x6680), kept on the ULA by design default 2; the build leaves the call and 0xD42D unpatched, so the original text is drawn (no hook NOPs or redirects its screen writes)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 54686 (0xD59E) block copy to screen, 13594 calls, 1 CALL site (ISR and top), 43% of pixel bytes; 54317 (0xD42D) block copy, 3011 calls, 25 callers; 52413 (0xCCBD) copier from 0x5B00-0x677F; back buffer 0xD800-0xD9FF; 16721 interrupts in 16725 frames; clash CLEAR (80% of frames, 251 cells).
- inferred: isometric map drawn to a buffer then block-copied; several direct screen routines.
- unknown: whether the game reads figure cells back, XOR use, back-buffer target, pacing structure; the open calls above.

## Patch plan (STANDARD 4-5)
- Routine 0xCF2D: figure plotter. Evidence: 0xCFBF LD (DE),A
- Routine 0xCFFE: rectangle filler. Evidence: 0xD021 LD (HL),0
- Routine 0xD071: screen copier. Evidence: 0xD07D LDI
- Routine 0xD59E: screen copier. Evidence: 0xD5A9 LDIR
- Routine 0xD5BD: attribute writer. Evidence: 0xD5BF LD (HL),C
- Routine 0xD42D: character printer. Evidence: 0xD4C3 LD (DE),A
- Roles: the map view is a back buffer at 0x5B00-0x677F (20 bytes x 160 rows). Each frame 0xCCBD calls 0xCFD7 (clear, corner masks), then 0xCCC6 walks the map cells and plots through 0xCF2D, then 0xD071 copies the 20x160 window to the screen at 0x4021 (LDI rows). 0xCF2D is the one graphic plotter: graphic index A&63 into the table at 0xD6E8, masked store `0xCFBC AND (HL)` / `0xCFBE OR (HL)` / `0xCFBF LD (DE),A`, drawn bottom-up. Callers: 0xCD28 scenery tile of the map cell (cell bits 0-4, stays ULA); 0xCCE5 graphic 1 at the view origin and 0xCD8A graphic 0 for a cell with bit 7 (ship, marker); 0xCF19 robot parts (robot table 0xDA00, graphic 22 + table 0xD6C8, stacked by 0xD7B4); 0xCEE2 graphic 43+C for the 5 entries at 0xD7D3; 0xCE50 shots and explosions (table 0xFF01, graphic from 0xCE56). The radar (0xD59E, 0xD5BD) stays ULA. 0xD42D is an inline-string text printer: A0's six open calls into it are text; its open call 0xACC4 into 0xCCBD is a map redraw.
- Chosen: none: knowledge.py lists 0 eligible cards (16 deferred, 4 excluded by mem.hook_page_slot_free false); a one-sprite-per-plot conversion of 0xCF2D's figure callers on a buffer cleared every frame (0xCFFE) needs no card. Rejected: patch.xor-overlay-keep-ula (AND/OR mask at 0xCFBC / 0xCFBE, not XOR); patch.pixel-ownership (the buffer is cleared each frame); patch.ink-rectangle-sprites (0xCF2D writes no attributes); patch.figure-glide and patch.display-atomic-switch (deferred on unsettled predicates).
- Blitter evaluation: CPU: 175 pattern bytes a frame (0.37 figure plots a frame, 472 bytes each, worst frame 5 plots = 2360 bytes) in blocks of 4 bytes (built per pixel pair with the plot's paper: no plain copy for a DMA), below the crossover; the game's own buffer clear (0xCFFE PUSH, 3200 bytes) and window copy (0xD071 LDI, 3200 bytes) run once a redraw (0.08 a frame); candidate: none.
- Default 1: every figure a sprite, from the figure callers of 0xCF2D (0xCCE5, 0xCD8A, 0xCF19, 0xCEE2), never the scenery caller 0xCD28.
- Default 2: met: only the four figure CALLs of 0xCF2D are hooked (docs/sites/nether_earth.json); the scenery caller 0xCD28 plots into the buffer as before, and the copier 0xD071, the radar (0xD59E/0xD5BD), panel and text printer 0xD42D are unpatched (verify: buffer and screen memory as recorded). Scenery, radar, panel and text stay on the ULA.
- Default 3: met: sprites are made in plot order and sprite 127 is on top (NR 0x15 = 0x41: later plots on top), as the game's map-cell order; verify compares pixels with the plotter at every plot and checks NR 0x15 bit 6 at every commit (negative: sprite 0 on top, caught).
- Default 4: met: per plot from the screen cells (verify: 210084 pixels, 0 unlike the rule; negative neg_col caught). Standing answer 4 as written: the colour cells the figure's visible bytes land in at that moment (black left out); the most common one when they differ (B2).
- Default 5: sprites off while menus, pause and message windows are up: the whole-screen clear 0xD0B9 turns the sprite layer off; the next map copy turns it on (B2).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: shots and explosions drawn by 0xCE50 from the 0xFF01 table; the standing answer keeps effects as the original. Standing answer: no outlines beyond the mask, see-through as the original.
- Figure outline: mask: 0xCF2D ANDs the mask before ORing the graphic, so the original clears a ring round each figure wider than its ink; the sprites draw that ring in the plot's paper colour (on by default; the option `No figure outlines` builds nether_earth_nooutline.nex with the ring see-through)
- See-through: no: the figure graphics (0, 1, 22-44: robot parts 22 + table 0xD6C8 values 0-19, shots from table 0xCE56) have no enclosed holes (only scenery graphics have them), so every figure is solid inside its mask
- Risk: the game might read the buffer back (collision by pixels); B1 checks it (lesson.figure-colour-cells-read-back-as-map) before the plot stores are removed.
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Look owed: 2026-12-19, B2 passed on the bulk picture checks (4 moments, pace 0.95 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look: 2026-12-20, "3 looks - just process with a look - we can test later. provides sprites are a single colour that can be differentiated from the bacikground, it's ok."
- Look note (B2 redo, check attempt 1): the bulk look's item c flagged 3 robots at (88, 99) with ink at their edge (no paper ring); the pictures match the original pixel for pixel there: their outline is ink and their mask no wider, so the original clears no ring either. Black on yellow: one colour, apart from the background.

## Build (B1)
- Hooks (asm/nether_earth_hooks.asm: alt ROM from 0x3800, Next pages 25 and 26): the four figure CALLs of the plotter (0xCCE5 origin figure, 0xCD8A marked-cell figure, 0xCF19 robot part, 0xCE50 shot) call e_fig: the plot position as 0xCF2D works it out, the figure goes into the open group's cells, then 0xCF2D runs with its store 0xCFBF made LD A,(DE): the buffer keeps the scenery. 0xCCC3 JP 0xD071 -> JP e_commit: the copy, the open group closed, then the half just made shown and the other hidden. State: NextReg 0x7F (sprites made, which half). Clip window = the map window (8-167 both ways), sprite 127 on top (later plot on top).
- Sprite reuse (B3, owner 2026-12-21: "re-use sprites for nether earth, shold be faster"): consecutive figures of one colour form a group, one grid of 16 x 16 cells anchored at its first figure (x and y mod 16); each figure's pixels go over the cells (ink 1, paper 2 + p, see-through keeps what is under), a cell only where a byte shows in the window. A colour change (from a figure that shows) or the commit makes the cells sprites of the hidden half (later groups on top). Map, state and code: page 25 at MMU slot 2 (the ULA reads bank 5 itself); up to 64 cells: page 26 at slot 5 (game code, never run or read in the hooks; figure graphics end 0x9172); both inside the hooks only.
- Measured (whole recording): 1321 map redraws (one per about 12.7 frames), 3 to 11 figure plots a redraw, every figure 3-4 bytes wide and 11-30 rows. Sub-sprites a redraw (analytic, 279871 frames): one per figure part up to 148 (5365 redraws over 64, 205 over 128); same-colour groups, figures that show only: at most 59. 0xCEE2 (graphic 43 + C) never runs: not patched, not covered.
- Interrupts: the IM 2 handler 0xC4FD decrements C, C' and B' (music counters) and may reset SP and the vector on a key: the hooks run DI (IFF restored), never use EXX. The figure hook runs the plotter (stores off) in its DI window at 28 MHz, reads the video line at entry and exit, and takes a passed interrupt at its exit (caller's IFF on) through the IM 2 vector.
- R: not kept; the game's one LD A,R (0xFD83) is the tape loader's border colour, so CMP leaves R out.
- Tail: 0x5C00 (start.tail, map buffer row 12, cleared every redraw; never read before written; finish-proof states start mid-game, so their rom_paths skip it); keep_printer_buffer puts NEXLOAD's 0x5B00-0x5BFF back (the buffer's first rows).
- Colours (B2, standing answer 4 as written): per plot, the hook counts the figure's visible bytes (graphic or not mask) by the attribute of the screen cell each lands in (window only, black cells left out, flash bit dropped), at most 3 kinds, the most bytes wins (first seen wins a tie); palette offset = bright * 8 + ink (entry 1 the ink), pattern value 2 + paper. Whole recording (B2 probe): ink on bright black 99.5 %, mask on bright yellow paper 99.6 %.
- Verify: per figure, registers (CMP), memory, the colour rule; per commit, the shown sprites against every figure since the last commit in plot order (the original plotter on all-0 and all-1 buffers: 1 ink, mask without ink = paper, 0 see-through), pixels and colours, the shown set, NR 0x15 bit 6, the copy's speed (NR 0x07 during it) by the line read; NR 0x52 maps page 25 in the model. Unit: every site at 4 clocks, a figure into a half with one sprite free, the same figure 30 times into one group (same sprite count: reuse), the clear with the sprite layer on, the copy speed at 4 lines; each figure's interrupt take against its place in the frame. Negative controls: the Negatives line.
- Copy (B2 redo): the copier 0xD071 runs at 28 MHz with the caller's interrupts, except when the frame interrupt (line 248) is due within 44 lines (its 28 MHz time is 34 lines, plus the commit): then at the caller's speed, so the IM 2 handler (beeper music) never runs at 28 MHz. Commit 20070 T (3.5 MHz T) against the original 61727.
- 1.1 (2026-12-25): the redraw hook takes a passed interrupt at its exit too. The main loop waits at 0xAE1D until its handler (0xD566) has counted 10 interrupts at 0xFD34; the hook's upload window, interrupts off, lost one in most busy passes: 11 frames a loop for 10, 0.947 by the game loop in JNext (twice the same). Now 1.000 over 146 loops. The simulator had read 1.00.
- Not covered: the late take on hardware; 0xCEE2 never reached (unit case).
- Finish proof (B3): 5 states from frames 83331, 154200, 175501, 253751, 279251 (2400 frames), 6 of the 6 sites the recording reaches, pack 33196 bytes; its verify passes 13 of 13 negatives.
## Verify (B2)
- Verify (B3, 2026-12-21, full replay `selftest --verify --stamp --recording`): 279871 frames, 376497 figures (73202130 pixels), 20146 commits, 455216 sprites made, max 59 a frame, 0 half full, IDENTICAL; 13 of 13 negatives; 111 clears, sprites off; 2486912 visible colour cells, 0 hold a figure colour; rom_paths pass; stamped.
- Negatives (13 caught): store left on, commit skipped, figure skipped, colour not from the screen (neg_col), screen clear leaves the sprites on (neg_cls), outline missing (g_add.neg_ol), see-through filled (gpix.neg_st: mask 0), earlier figures in front (neg_dep), copy at 28 MHz over the interrupt line (neg_fast), lost interrupt not taken (neg_rep), groups never shared (g_add.neg_grp: the 30-copies unit case overflows the half and loses pixels), see-through wipes a shared cell (gput.neg_keep), open group not closed at the commit (neg_flush).
- Visible colour: method: attribute bytes before and after every figure plot, original and hook build, over the colour cells each figure's pixels cover; 7181 visible colour cells checked; 0 still hold a figure colour; the original wrote 0 (0xCF2D stores pixels only into the 0x5B00 buffer: a figure takes the map cell's colour).
- Cost (3.5 MHz T, full replay): figure 1.35 a frame (worst 17), 9557 T a call (worst 19263; the original 5912); commit 26652 T (the original 61727; worst 86760 with uploads); clear 55 T (15); worst frame 137610 T; copies 17073 at 28 MHz, 3073 at the caller's speed.
- Pace start: 150-156:0; 244-250:0
- Pace pass: 0xB036
- Pace pass why: the main loop (0xA69A-0xA6AE) and its map redraw 0xCCBD run once every 10-12.5 frames, under the dry run's once-every-8-frames rule; 0xB036 (the panel step, called through 0xB048) runs twice a loop and at most once a frame: the same game passes
- Pace (B3 reuse, simulator with the Next's line numbering, 1500 frames, pass 0xB036): 267 -> 267 passes, 1.00 (1.000 raw); busy T a pass 392272 -> 392287. Speed round: 265, 0.9925. B2 redo: 253, 0.948. The game waits for its interrupt counter between passes: only lost interrupts cost passes.

## Lessons
- [none: survey only, no approach failed this stage] failed: none
- [none: nothing new worked beyond the standard run] worked: the first pass and the machine aim run finished unattended
- [local: one plotter shared by scenery and figures] worked: hooking the figure CALL sites and running the original plotter with its store turned into LD A,(DE) keeps every register and exit path exact with no copy of the clipping code; truth for the sprite check comes from two runs of the original on all-0 / all-1 buffers.
- [local: game IM 2 handler owns C, C' and B'] failed: none lost; the handler 0xC4FD decrements C / C' / B', so a hook with interrupts on would get a wrong port in BC; found by reading the handler before writing hooks (cost 0).
- [local: SP 0xFFF8 and the printer buffer leave no tail spot] failed: the converter refused a tail with SP 0xFFF8 and keep_printer_buffer (no automatic place); without keep_printer_buffer the NEXLOAD boot check reports MISMATCH. Fix: start.tail inside the map buffer (0x5C00), cost 2 runs.
- [local: verifier stop at SP 0xFFFE] failed: the commit's return check compared SP with sp + 2 unwrapped (0x10000), so 3 of 4 commits never returned; cost 1 run, sign: only commits failed.
- [local: class in C clobbered by the speed macro] failed: the hook pushed the caller's BC before loading the class, so every sprite got the caller's palette; cost 1 run, caught by the palette check.

- [local: hook stack below the game's shot table] failed: FRAME 24 -> 32 for the colour count wrote 0xFFA0-0xFFB3 (the shot table ends 0xFFA8); cost 1 run, sign: memory differences at FFA0+. Fix: the count reuses the sub-sprite locals, inline, no extra stack.
- [local: attribute pointer lost the data row] failed: the colour count pointed HL at the attribute row and lost the data row; caught by the colour-rule unit cases (made-up attribute patterns), not by the recording.
- [local: plotter hand-on at 28 MHz] worked: pace 0.89 -> 0.95 by running the original plotter (stores off) inside the hook at 28 MHz instead of after it at the game's speed; unrolling the pattern pairs and skipping see-through / all-paper bytes gave only 0.89 -> 0.90. (Hook cost by address range: Friction scratch.)
- [local: pace keys the original ignores] failed: held K gave 0.83 while the original's passes did not change with K; compare original runs with and without the keys before reading a key run as hook cost.
- [kb lesson.fast-copy-guarded-by-interrupt-line: added in this diff] worked: (B2 redo) the game's copier at 28 MHz with the caller's interrupts, guarded by one read of the video line (copy at the caller's speed when the interrupt line 248 is within 44 lines), cut the commit from 61727 to 20070 T with the beeper-music handler never run fast; unit cases at 4 lines and a negative control (guard skipped) check it. Warning sign: a 28 MHz stretch with interrupts on and no line read.
- [local: shared lesson interrupts-taken-is-a-pace already holds six games] failed: (B2 redo) the 28 MHz copy gained no pass (62 against the original's 64 before and after): the game counts its passes in interrupts, and the figure hook's DI window loses 23 of 800 (plain build 800 of 800); found by counting accept_interrupt in the pace simulator, cost 3 pace runs. Warning sign: a big hook saving with the pass count unchanged.
- [local: fixed in this engine's verify (nexclash/nether_earth.py)] failed: (B2 redo) the copy-speed check read the video line before the hooked run (the pool reuses the register list): every copy failed; fixed by recording the NR 0x1E / 0x1F values the hook reads; cost 1 run.
- [local: negative labels inside a routine] failed: (B2 redo) a plain label (neg_ol) ended the scope of the routine's local labels; fixed with local ones (.neg_ol, exported as g_add.neg_ol since B3); cost 1 build.
- [local: the hooks fill the alt ROM area 0x3800-0x3CFF] worked: (B2 redo) one e_fig for the four entries and a shared NextReg read helper; (speed round) from 0x3800, the ROM's calculator tail the game never runs or reads; (B3) the cell code moved to page 25.
- [kb lesson.replay-lost-interrupt-at-hook-exit: added in this diff] worked: (speed round) line read at entry and exit, a held-off interrupt taken at the exit through the IM 2 vector: 253 -> 265 passes of 267; verify stops at the handler, checks each take (1221 in 20000 frames) by frame position; neg_rep; card patch.isr-deferral row. Warning sign: pace under 1.00 with little hook time.
- [kb lesson.sprite-cells-shared-by-colour-run: added in this diff] worked: (B3) one 16 x 16 sprite per figure part overflowed the 64-sprite half from frame 39553 (up to 148 a redraw); one cell grid per run of same-colour figures, later pixels over earlier, gives at most 59 and pace 1.00 (the copy uploads fewer patterns). Warning sign: sprites a redraw near the half.
- [local: slot 3 holds figure graphics] failed: (B3) the cell page mapped at MMU slot 3 hid the robot graphics at 0x6980-0x7FFF: whole cells drawn as paper; caught by the commit pixel check at frame 762, cost 1 run. Fix: slot 2 (the screen's; the ULA reads bank 5 itself).
- [local: page 25 held only 52 cells beside the code] failed: (B3) cells in page 25 next to the code held 52 a group; the full replay lost pixels from frame 186152 (89 commits), and closing a full group early still overflowed the half twice (duplicate cells); cost 2 full runs. Fix: 64 cells in their own page at slot 5.
- [local: copy speed judged by the hook's cost] failed: (B3) the verify called a copy slow when the whole commit cost over half the original's; up to 59 cell uploads after the copy did that on 58 commits at 28 MHz; cost 1 full run. Fix: the NR 0x07 value of the copy.
- [kb lesson.replay-lost-interrupt-at-hook-exit: evidence added in this diff] worked: (1.1) every hook with interrupts off needs the take at its exit, not only the biggest: 0.947 -> 1.000 for 24 bytes. Warning sign: a loop of exactly one frame more than the original's.
## Friction
- reuse: [none: no engine known, nothing to reuse]
- retries: [tool nexclash/pacerun.py] (B2 redo) toolkit-gap: bare-hex syms ('393B') raised, so the pace was `not measured` and look item a failed (one counted check); fixed. pacing: pass 0xCCBD refused (once every 8 frames), moved to 0xB036. (speed round) pacing: 0.948 rounded to 0.95, sent back in review. (B3) toolkit-gap: [tool nexclash/finproof.py] hooks changing only a JP / CALL address never reached, start-up tail checked on proof states; fixed.
- environment: [none: no workaround needed]
- hand-rolled: [tool nexclash/pacerun.py] (B2 redo) its NR 0x1E / 0x1F line 0 was the frame interrupt, not the first ULA row (48K interrupt at line 248); fixed (speed round). The bulk look's item c (missing_surround) wants a paper ring; these robots outline themselves in ink (Look note).
- scratch: [tool nexclash/pacerun.py] (B2) it listed no hook time for alt-ROM hooks (MMU 0xFF): a scratch profiler by address range found the cost (do_pair 51 %, colour 24 %, sub 20 %); listed since.

## Technique use
- [none: patch.isr-deferral read, not applied (the handler must run on time); its Failure lookup gains the exit take]

## Lesson use
- lesson.sprite-cells-shared-by-colour-run: used: the reuse design (B3)
- lesson.ula-reads-bank5-directly: helped: the cell page at MMU slot 2 over the screen (B3)
- lesson.finish-proof-replaces-recording: helped: a clear unit case, so a proof window with no clear still catches neg_cls (B3)
- lesson.interrupts-taken-is-a-pace: helped: the owed interrupt check (B2), and in the B2 redo the pace diagnosis (the passes follow the interrupts taken)
- lesson.fast-copy-guarded-by-interrupt-line: used: its INT_LINE numbering and line read for the figure hook's entry and exit reads (speed round)

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 stage A1 (design: plotter 0xCF2D on the 0x5B00 back buffer, no card, bulk standing answers).
- 2026-12-20 stage B1 (alt ROM hooks at the figure CALLs + copy, sites table registered, both .nex boot, 2000-frame differential check).
- 2026-12-20 stage B2 (colour from the screen cells, sprites off at 0xD0B9, plotter at 28 MHz in the hook, 5 negatives, visible proof, pace 0.95).
- 2026-12-21 stage B2 redo (current defaults: solid inside the mask, paper surround with the No figure outlines option, later plots in front, see-through as the original; 9 negatives; copy at 28 MHz with an interrupt guard; pace 0.95, Speed revisit: lost interrupts).
- 2026-12-21 speed round (PR review: 0.948 under 0.95): lost interrupts taken at the figure hook exit, hooks from 0x3800, 10 negatives; pace 0.99 (265/267).
- 2026-12-21 stage B3 (sprite reuse by same-colour cell groups, 13 negatives, pace 1.00 (267/267), full replay PASSED (279871 frames, peak 59 sprites), finish proof 5 states, 6 of 6 sites).
