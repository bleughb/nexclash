# nether_earth (48K, isometric real-time strategy: build robots, capture bases)

## Next session
Stage: B1 done (hooks, both .nex boot, first differential check over 2000 frames), B2 open. Inputs: nether_earth.z80 (sha256 10e86419dfc5), nether_earth.rzx (92dd3cc4a0b6, 16725 frames, first 15000 surveyed). Start with: stage B2 (full replay, sprites off for menus / messages, pace).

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
- Blitter evaluation: not used because the design keeps the game's own buffer clear (0xCFFE PUSH fill) and window copy (0xD07D LDI rows into the interleaved screen) and moves the figures to hardware sprites; both are DMA candidates for pace (plain zxnDMA fill/copy for the clear, per-row DDMA on core 3.03.00 for the window copy) only if B2's pace falls below 0.90. The no-blitter path is the default build.
- Defaults for this game: 1 every figure a sprite, from the figure callers of 0xCF2D (0xCCE5, 0xCD8A, 0xCF19, 0xCEE2), never the scenery caller 0xCD28; 2 the map scenery, the radar (0xD59E/0xD5BD), the status panel, score and text (0xD42D) stay on the ULA; 3 depth follows the game's own rule: map-cell plot order, later on top; 4 colour: figures carry no colour of their own (0xCF2D writes pixels only, the map window keeps its attributes), so the standing answer for no colour applies, one colour per figure type from what the original shows; 5 sprites off while menus, pause and message windows are up.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: shots and explosions drawn by 0xCE50 from the 0xFF01 table; the standing answer keeps effects as the original. The masks of 0xCF2D may be wider than the shapes (a dark edge); the standing answer is no outlines, see-through as the original.
- Risk: the game might read the buffer back (collision by pixels); B1 checks it (lesson.figure-colour-cells-read-back-as-map) before the plot stores are removed. Robots are stacked parts (up to 8 plots each): B1 counts moving figures and patterns against the sprite limits (lesson.count-moving-figures-not-plotter-records).
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"

## Build (B1)
- Hooks (asm/nether_earth_hooks.asm, alt ROM image at 0x386E, no RAM of their own): the four figure CALLs of the plotter (0xCCE5 origin figure, 0xCD8A marked-cell figure, 0xCF19 robot part, 0xCE50 shot) call e_fig1-4: the plot position is worked out as 0xCF2D does (column, bottom row, graphic record from 0xD6E8), the figure becomes 16 x 16 4-bit sprites in the hidden half (ink where graphic = 1, black where mask = 0, see-through elsewhere), then 0xCF2D runs with its store 0xCFBF turned into LD A,(DE) (same 7 T, same registers): the buffer keeps the scenery. 0xCCC3 JP 0xD071 -> JP e_commit: the copy, then the half just made shown and the other hidden. State: NextReg 0x7F (sprites made, which half). Clip window = the map window (8-167 both ways), sprite 127 on top (later plot on top).
- Measured (whole recording): 1321 map redraws (one per about 12.7 frames), 3 to 11 figure plots a redraw, every figure 3-4 bytes wide and 11-30 rows (at most 4 sprites a plot, 44 a redraw; 64 a half). 0xCEE2 (graphic 43 + C) never runs: not patched, not covered.
- Interrupts: the IM 2 handler 0xC4FD decrements C, C' and B' (music counters) and may reset SP and the vector on a key: the hooks run DI (IFF restored), never use EXX. Risk (B2 pace): a long DI window can lose an interrupt at 28 MHz.
- R: not kept; the game's one LD A,R (0xFD83) is the tape loader's border colour, so CMP leaves R out.
- Tail: 0x5C00 (start.tail, map buffer row 12, cleared every redraw; build report: never read before written); keep_printer_buffer puts NEXLOAD's 0x5B00-0x5BFF back (the buffer's first rows).
- Colours (one per figure type, agent-chosen, provisional): origin figure white 0xFF, marked-cell figure yellow 0xFC, robot parts cyan 0x1F, shots orange 0xEC; black (mask) 0x00.
- Verify: per figure, registers (CMP), memory (buffer unwritten, dead stack), sprite pixels against two runs of the original plotter on an all-0 and an all-1 buffer; per commit, registers, memory, the shown set. Unit: every site at 4 clocks, a figure into a full half. Negative controls: figures not made, plotter store left on, commit shows nothing.
- Not covered / B2: sprites are not hidden when menus, pause or message windows cover the map window (default 5); pace; the full replay; visiblecheck report.
## Lessons
- [none: survey only, no approach failed this stage] failed: none
- [none: nothing new worked beyond the standard run] worked: the first pass and the machine aim run finished unattended
- [local: one plotter shared by scenery and figures] worked: hooking the figure CALL sites and running the original plotter with its store turned into LD A,(DE) keeps every register and exit path exact with no copy of the clipping code; truth for the sprite check comes from two runs of the original on all-0 / all-1 buffers.
- [local: game IM 2 handler owns C, C' and B'] failed: none lost; the handler 0xC4FD decrements C / C' / B', so a hook with interrupts on would get a wrong port in BC; found by reading the handler before writing hooks (cost 0).
- [tool] failed: the converter refused a tail with SP 0xFFF8 and keep_printer_buffer (no automatic place); without keep_printer_buffer the NEXLOAD boot check reports MISMATCH. Fix: start.tail inside the map buffer (0x5C00), cost 2 runs.
- [local: verifier stop at SP 0xFFFE] failed: the commit's return check compared SP with sp + 2 unwrapped (0x10000), so 3 of 4 commits never returned; cost 1 run, sign: only commits failed.
- [local: class in C clobbered by the speed macro] failed: the hook pushed the caller's BC before loading the class, so every sprite got the caller's palette; cost 1 run, caught by the palette check.

## Friction
- reuse: [none: no engine known, nothing to reuse]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround needed]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 stage A1 (design: plotter 0xCF2D on the 0x5B00 back buffer, no card, bulk standing answers).
- 2026-12-20 stage B1 (alt ROM hooks at the figure CALLs + copy, sites table registered, both .nex boot, 2000-frame differential check).
