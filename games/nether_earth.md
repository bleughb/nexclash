# nether_earth (48K, isometric real-time strategy: build robots, capture bases)

## Next session
Stage: B2 done (colour from the screen cells, sprites off at the screen clear, 5 negatives, visible-colour proof, pace 0.95 in the simulator), B3 open. Inputs: nether_earth.z80 (sha256 10e86419dfc5), nether_earth.rzx (92dd3cc4a0b6, 16725 frames, first 15000 surveyed). Start with: stage B3 (full replay); owed: the lost-interrupt check on hardware (Interrupts line), the owner's look.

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
- Roles: the map view is a back buffer at 0x5B00-0x677F (20 bytes x 160 rows). Each frame 0xCCBD calls 0xCFD7 (0xCFFE clears the buffer with PUSH, 0xD026 and 0xD057 draw the corner masks), then 0xCCC6 walks the map cells and plots through 0xCF2D, then 0xD071 copies the 20x160 window to the screen at 0x4021 (LDI rows). 0xCF2D is the one graphic plotter: graphic index A&63 into the table at 0xD6E8, masked store `0xCFBC AND (HL)` / `0xCFBE OR (HL)` / `0xCFBF LD (DE),A`, drawn bottom-up, height offset from the self-modified SUB at 0xCF3E (0xCF3F). Callers: 0xCD28 scenery tile of the map cell (cell bits 0-4, stays ULA); 0xCCE5 graphic 1 at the view origin and 0xCD8A graphic 0 for a cell with bit 7 (the player's ship and its marker; which is which is B1's to prove); 0xCF19 robot parts (robot table 0xDA00, 48 entries of 16 bytes, part bits in IY+7, graphic 22 + table 0xD6C8, stacked by 0xD7B4); 0xCEE2 graphic 43+C for the 5 entries at 0xD7D3; 0xCE50 shots and explosions from the 0xFF01 table (56 entries of 3 bytes, graphic from the table at 0xCE56). 0xD59E copies the radar from the 0xD800 buffer (built by 0xD5F8) to 0x50C6 and 0xD5BD paints its attributes (stays ULA). 0xD42D is an inline-string text printer (codes 1 AT, 2 colour, 3 next row, 4 size; glyphs from 0x6680 by 0xD4B1/0xD4DA): A0's open calls 0xA7D5, 0xAA1C, 0xAE79, 0xC1E3, 0xC34D, 0xC49D into it are text, not figures; A0's open call 0xACC4 into 0xCCBD is a map-view redraw.
- Chosen: none: knowledge.py lists 0 eligible cards (16 deferred, 4 excluded by mem.hook_page_slot_free false); the design is a one-sprite-per-plot conversion of the figure callers of 0xCF2D on a back buffer that is cleared every frame (0xCFFE), which needs no card. Rejected: patch.xor-overlay-keep-ula (composition is AND/OR mask, not XOR: 0xCFBC AND (HL), 0xCFBE OR (HL)); patch.pixel-ownership (0xCFFE clears the whole buffer each frame, nothing keeps figure pixels across frames); patch.ink-rectangle-sprites (0xCF2D writes no attributes; the map window colour is not painted per figure); patch.figure-glide and patch.display-atomic-switch (deferred on predicates nobody has settled; B1 may revisit with pace numbers).
- Blitter evaluation: CPU: 175 pattern bytes a frame (0.37 figure plots a frame, 472 bytes each, worst frame 5 plots = 2360 bytes) in blocks of 4 bytes (one byte column of 8 pixels -> 4 pattern bytes, built per pixel pair with the plot's paper colour, so no plain copy a DMA could do), below the crossover; the game's own buffer clear (0xCFFE PUSH, 3200 bytes) and window copy (0xD071 LDI, 3200 bytes) run once a redraw (0.08 a frame) and stay the game's; candidate (owed, not built): none.
- Default 1: every figure a sprite, from the figure callers of 0xCF2D (0xCCE5, 0xCD8A, 0xCF19, 0xCEE2), never the scenery caller 0xCD28.
- Default 2: met: only the four figure CALLs of 0xCF2D are hooked (docs/sites/nether_earth.json); the scenery caller 0xCD28 plots into the buffer as before, and the copier 0xD071, the radar (0xD59E/0xD5BD), panel and text printer 0xD42D are unpatched (verify: buffer and screen memory as recorded). The map scenery, the radar (0xD59E/0xD5BD), the status panel, score and text (0xD42D) stay on the ULA.
- Default 3: met: sprites are made in plot order and sprite 127 is on top (NR 0x15 = 0x41: later plots on top), as the game's map-cell order; verify compares pixels with the plotter at every plot. Depth follows the game's own rule: map-cell plot order, later on top.
- Default 4: met: per plot from the screen cells (verify: 210084 pixels, 0 unlike the rule; negative neg_col caught). Colour as standing answer 4 is written: what the original shows on screen at that moment, per plot: the colour cells the figure's visible bytes land in (black cells left out); the most common one only when a figure spans cells of different colours at one moment (B2).
- Default 5: sprites off while menus, pause and message windows are up: the whole-screen clear 0xD0B9 (every menu, factory and message screen starts with it) turns the sprite layer off; the next map copy turns it on (B2).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: shots and explosions drawn by 0xCE50 from the 0xFF01 table; the standing answer keeps effects as the original. The masks of 0xCF2D may be wider than the shapes (a dark edge); the standing answer is no outlines, see-through as the original.
- Risk: the game might read the buffer back (collision by pixels); B1 checks it (lesson.figure-colour-cells-read-back-as-map) before the plot stores are removed. Robots are stacked parts (up to 8 plots each): B1 counts moving figures and patterns against the sprite limits (lesson.count-moving-figures-not-plotter-records).
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Look owed: 2026-12-19, B2 passed on the bulk picture checks (4 moments, pace 0.95 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## Build (B1)
- Hooks (asm/nether_earth_hooks.asm, alt ROM image at 0x386E, no RAM of their own): the four figure CALLs of the plotter (0xCCE5 origin figure, 0xCD8A marked-cell figure, 0xCF19 robot part, 0xCE50 shot) call e_fig1-4: the plot position is worked out as 0xCF2D does (column, bottom row, graphic record from 0xD6E8), the figure becomes 16 x 16 4-bit sprites in the hidden half (ink where graphic = 1, black where mask = 0, see-through elsewhere), then 0xCF2D runs with its store 0xCFBF turned into LD A,(DE) (same 7 T, same registers): the buffer keeps the scenery. 0xCCC3 JP 0xD071 -> JP e_commit: the copy, then the half just made shown and the other hidden. State: NextReg 0x7F (sprites made, which half). Clip window = the map window (8-167 both ways), sprite 127 on top (later plot on top).
- Measured (whole recording): 1321 map redraws (one per about 12.7 frames), 3 to 11 figure plots a redraw, every figure 3-4 bytes wide and 11-30 rows (at most 4 sprites a plot, 44 a redraw; 64 a half). 0xCEE2 (graphic 43 + C) never runs: not patched, not covered.
- Interrupts: the IM 2 handler 0xC4FD decrements C, C' and B' (music counters) and may reset SP and the vector on a key: the hooks run DI (IFF restored), never use EXX. Since B2 the figure hook also runs the plotter (stores off) inside its DI window at 28 MHz (pace). Owed (hardware, not checkable in the simulator, which takes a late interrupt): a figure call is about 10900 T at 3.5 MHz rate (3.1 ms), 0.37 calls a frame, so about 6 % of interrupts land in a DI window; if the core drops them the game clock and music run slow. Remedy if a hardware run shows it: replay a missed ULA interrupt at the hook exit (NextReg 0xC8 bit 0 set, /INT no longer held) through 0xFDFD.
- R: not kept; the game's one LD A,R (0xFD83) is the tape loader's border colour, so CMP leaves R out.
- Tail: 0x5C00 (start.tail, map buffer row 12, cleared every redraw; build report: never read before written); keep_printer_buffer puts NEXLOAD's 0x5B00-0x5BFF back (the buffer's first rows).
- Colours (B2, standing answer 4 as written): per plot, the hook counts the figure's visible bytes (graphic or not mask) by the attribute of the screen cell each lands in (window only, black cells left out, flash bit dropped), at most 3 kinds, the most bytes wins (first seen wins a tie); palette offset = bright * 8 + ink (entry 1 the ink), pattern value 2 + paper. Measured over the whole recording (tools/probes/nether_earth_colours.py, 279871 frames): figure ink lands on bright black ink 99.5 %, mask on bright yellow paper 99.6 %; plots over two non-black kinds: origin 709, robot 3653 (of about 400000). The B1 per-type colours are gone.
- Verify: per figure, registers (CMP), memory (buffer unwritten, dead stack), sprite pixels against two runs of the original plotter on an all-0 and an all-1 buffer; per commit, registers, memory, the shown set. Unit: every site at 4 clocks, a figure into a full half. Negative controls: figures not made, plotter store left on, commit shows nothing.
- Not covered / B3: the full replay (B3); the lost-interrupt check on hardware (Interrupts line); 0xCEE2 is never reached in the recording (unit case only).
## Verify (B2)
- Verify (2000 frames): 734 figures, 215110 pixels, 2712 sprites, max 42 a frame, 105 commits, IDENTICAL; colour per plot 210084 pixels in non-black cells, 0 unlike the rule; 5 screen clears, sprites off at each; a covered-window check (sprites shown over a map window that differs from the last copy for 3 frames) fails the run.
- Negatives (5 caught): store left on, commit skipped, figure skipped, colour not from the screen (neg_col: fixed 0x47), screen clear leaves the sprites on (neg_cls).
- Visible colour: method: attribute bytes before and after every figure plot, original and hook build, over the colour cells each figure's pixels cover; 7181 visible colour cells checked; 0 still hold a figure colour; the original wrote 0 (0xCF2D stores pixels only into the 0x5B00 buffer: a figure takes the map cell's colour).
- Cost (3.5 MHz T): figure 0.37 a frame (worst 5), 10895 T a call (worst 14630; the original 7677), 472 pattern bytes; commit 0.05 a frame, 63283 T (the original 61727); clear 55 T (15); worst frame all hooks 64178 T.
- Pace start: 150-156:0; 244-250:0
- Pace pass: 0xCCBD
- Pace (simulator, 1500 frames, pass 0xCCBD): no keys / default held keys 124 -> 118 passes, 0.95; held D 0.94; held K 0.83, but the original ignores K in these frames (its passes and busy T are the same as with no keys) and the B1 build gave 0.93 with K: the converted game takes another path, not hook time (owed: B3 look). Start keys from the recording's first digit read (frame 244); 0 restarts play through the IM 2 handler; dry run on the original: 54 passes in 700 frames with both presses, 0 with Z or 1.

## Lessons
- [none: survey only, no approach failed this stage] failed: none
- [none: nothing new worked beyond the standard run] worked: the first pass and the machine aim run finished unattended
- [local: one plotter shared by scenery and figures] worked: hooking the figure CALL sites and running the original plotter with its store turned into LD A,(DE) keeps every register and exit path exact with no copy of the clipping code; truth for the sprite check comes from two runs of the original on all-0 / all-1 buffers.
- [local: game IM 2 handler owns C, C' and B'] failed: none lost; the handler 0xC4FD decrements C / C' / B', so a hook with interrupts on would get a wrong port in BC; found by reading the handler before writing hooks (cost 0).
- [tool] failed: the converter refused a tail with SP 0xFFF8 and keep_printer_buffer (no automatic place); without keep_printer_buffer the NEXLOAD boot check reports MISMATCH. Fix: start.tail inside the map buffer (0x5C00), cost 2 runs.
- [local: verifier stop at SP 0xFFFE] failed: the commit's return check compared SP with sp + 2 unwrapped (0x10000), so 3 of 4 commits never returned; cost 1 run, sign: only commits failed.
- [local: class in C clobbered by the speed macro] failed: the hook pushed the caller's BC before loading the class, so every sprite got the caller's palette; cost 1 run, caught by the palette check.

- [local: hook stack below the game's shot table] failed: FRAME 24 -> 32 for the colour count wrote 0xFFA0-0xFFB3 (the shot table ends 0xFFA8); cost 1 run, sign: memory differences at FFA0+. Fix: the count reuses the sub-sprite locals, inline, no extra stack.
- [local: attribute pointer lost the data row] failed: the colour count pointed HL at the attribute row and lost the data row; caught by the colour-rule unit cases (made-up attribute patterns), not by the recording.
- [local: plotter hand-on at 28 MHz] worked: pace 0.89 -> 0.95 by running the original plotter (stores off) inside the hook at 28 MHz instead of after it at the game's speed; unrolling the pattern pairs and skipping see-through / all-paper bytes gave only 0.89 -> 0.90. Sign: pacerun's "by hook" list was empty because the hooks live in the alt ROM (MMU 0xFF), so profile the hook range by address.
- [local: pace keys the original ignores] failed: held K gave 0.83 while the original's passes did not change with K; compare original runs with and without the keys before reading a key run as hook cost.
## Friction
- reuse: [none: no engine known, nothing to reuse]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround needed]
- hand-rolled: [none: no missing command]
- scratch: [tool] pacerun lists no hook time for alt-ROM hooks (MMU 0xFF): a scratch profiler by address range found the cost (do_pair 51 %, colour 24 %, sub 20 %).

## Technique use
- patch.isr-deferral (read, not applied: the handler must run on time); hlib_iff / hlib_speed macros (used).

## Lesson use
- lesson.interrupts-taken-is-a-pace (read: the owed hardware interrupt check); blitter / dma lessons (read for the Blitter evaluation).

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 stage A1 (design: plotter 0xCF2D on the 0x5B00 back buffer, no card, bulk standing answers).
- 2026-12-20 stage B1 (alt ROM hooks at the figure CALLs + copy, sites table registered, both .nex boot, 2000-frame differential check).
- 2026-12-20 stage B2 (colour from the screen cells, sprites off at 0xD0B9, plotter at 28 MHz in the hook, 5 negatives, visible proof, pace 0.95).
