# nether_earth (48K, isometric real-time strategy: build robots, capture bases)

## Next session
Stage: A1 design done, B1 open. Inputs: nether_earth.z80 (sha256 10e86419dfc5), nether_earth.rzx (92dd3cc4a0b6, 16725 frames, first 15000 surveyed). Start with: stage B1 (Patch plan routines, then figure count and buffer read-back).

## Snapshot and start (0b)
48K, PC 0xC4FD (RAM), IM 2 (vector 0xFEFF -> 0xFDFD -> 0xC4FD), DI, SP 0xFFF8, border 0. Plain-.nex boot: nether_earth.nex, converter default tail (no proven-safe tail location), simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 78% of 334 s). GATE: CHECK, 7 CALL sites to screen writers never reached by a person.
- Open call 42965 -> 54317: none. plotter (block copy), 3245234 pixel / 1560 attribute bytes. Disposition: not yet (stage B1)
- Open call 43548 -> 54317: none. plotter (block copy), same routine. Disposition: not yet (stage B1)
- Open call 44228 -> 52413: none. plotter guess, 934400 pixel bytes. Disposition: not yet (stage B1)
- Open call 44665 -> 54317: none. plotter (block copy). Disposition: not yet (stage B1)
- Open call 49635 -> 54317: none. plotter (block copy); machine search saw it, replay of the written file did not. Disposition: not yet (stage B1)
- Open call 49997 -> 54317: none. plotter (block copy); no machine search reached it. Disposition: not yet (stage B1)
- Open call 50333 -> 54317: none. plotter (block copy); no machine search reached it. Disposition: not yet (stage B1)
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

## Lessons
- [none: survey only, no approach failed this stage] failed: none
- [none: nothing new worked beyond the standard run] worked: the first pass and the machine aim run finished unattended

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
