# Wheelie (48K, motorbike action game, 1983 Microsphere)

## Next session
Stage: A0 done (survey and aim run, 3 open calls). Inputs: wheelie.z80 (md5 262260f4ed6c), wheelie.rzx (md5 eb24701277950199ae0b4461389e54c0, 15101 frames analysed). Start with: A1 (design questions) or B1 if the maintainer has the analysis.

## Snapshot and start (0b)
48K, PC 0x003A (ROM IM 1 handler), IM 1, DI, SP 0xFFF7, border 0; loader snapshot with a BASIC program running (USR targets 23635, 33799, 65025); plain wheelie.nex boots in simulation OK, no proven-safe tail location (converter default used).

## Suitability and coverage (stage 0)
Moving figures: likely (pixels redrawn through 97% of 302 s). GATE: CHECK, 3 CALL sites unreached. Engine unknown (stage 1, new engine).
- Open call 28224 -> 26012 (0x6E40 -> 0x659C): none. the survey guesses screen copier (read the code), 7555072 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback - the original look is drawn: 0x659C is the play-area terrain scroll (0x65DB RLD on the screen, reads the height map 0x7800/0x7C00/0x7FC0), which the design keeps on the ULA; the build neither patches nor redirects it (not in the patch's sites: plotter.entry and local.erase.entry only), so the terrain it draws is the game's own pixels; the figure is erased (0x68AD) before each scroll step (0x6C2E/0x6C95 CALL 0x68AD).
- Open call 28227 -> 26601 (0x6E43 -> 0x67E9): none. attribute-only: draws no pixels; no machine search reached it. Disposition: fallback - the original look is drawn: 0x67E9 is attribute-only (0x67E9 LD HL,0x7814 / LD A,(HL) / CP 2 ..., no pixel store), terrain colours stay the game's own on the ULA; nothing in it is patched or redirected.
- Open call 30300 -> 26797 (0x765C -> 0x68AD): none. the survey guesses plotter (read the code), 550880 pixel / 68860 attribute bytes; machine search: 1000776 frames explored from 5 start(s); nearest code run: 23 bytes away at 30277 (0x7645); prompts answered: 96. Disposition: entry - hooked at the routine entry: local.erase.entry 0x68AD (LD A,(0x781B) -> JP h_erase, which hides the list's sprites and runs the displaced LD A,(0x781B), then 0x68B0 AND A); the caller 0x765C CALL 0x68AD passes no registers (the routine reads only the list 0x781B/0x781C), the same as the recorded callers 0x6C2E/0x6C95, so the hook sees the same arguments.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x659C writes 66% of pixel bytes (7.5M, 0 block copy), reads from 0x7FC0, 0x7C00, 0x7800 buffers; 0x6650 2.7M pixel bytes; 0x67E9 attribute block copy; 0x68AD 550880 pixel/68860 attr; 0x68F6 536288 pixel (134072 calls); 0x6B4C attribute copy 127296. 14845 interrupts in 15101 frames; clash 45.6% of frames.
- inferred: 0x659C and 0x6B4C look like a back-buffer to screen copier; figures are composed in a buffer, so sprite conversion needs the composer found.
- unknown: whether figures are drawn by 0x68AD/0x68F6 into the buffer; the three open call sites; pacing structure (HALT or flag).

## Patch plan (STANDARD 4-5)
- Routine 0x68F6: figure plotter. Evidence: 0x68FC LD (HL),A
- Routine 0x6D96: figure plotter. Evidence: 0x6D97 LD (HL),0
- Routine 0x6910: attribute writer. Evidence: 0x6926 LD (HL),A
- Routine 0x68AD: other. Evidence: 0x68CA LD (HL),A
- Routine 0x672E: attribute writer. Evidence: 0x6738 LDI
- Routine 0x6700: attribute writer. Evidence: 0x6722 LD (HL),C
- Routine 0x6B4C: attribute writer. Evidence: 0x6B64 LD (HL),C
- Routine 0x6893: attribute writer. Evidence: 0x6893 LDI
- Routine 0x7470: character printer. Evidence: 0x747A LD (DE),A
- Roles: the A0 leads were wrong. 0x659C and 0x6650 are not copiers: they scroll the play area (y 0-127) left / right by 4 pixels per step directly on the screen with RLD (0x65DB..) and RRD (0x6686..); the reads from 0x7800/0x7C00/0x7FC0 are the terrain height map and edge-column data, and 0x6564 builds the new edge column with LDI into 0x8000-0x9FFF before the scroll shifts it in. 0x672E (0x6738 LDI, right to left) and 0x6796 (LDD, the other direction) scroll the attribute rows one cell, and 0x6700 paints the new edge column of attributes from the height map 0x7802 (0x6722 LD (HL),C). 0x68AD is not a plotter: it walks the save-under list at (0x781C) with count (0x781B) backwards and puts back the attribute (0x68BE LD (DE),A) and the pixel rows (0x68C7 LD (HL),C zero rows, 0x68CA LD (HL),A saved rows) of every cell the figure covered: the figure erase, run before each scroll step (0x6C31, 0x6C98). The figure is drawn by the cell-list walker 0x692C (entry from 0x6B40 with C=7, the attribute; second caller 0x76D7 never ran in the recording): for each 8x8 cell of the figure (offsets dx,dy at (BC), 8 graphic bytes after), clipped to x<32, y<16 cells, it calls 0x68F6 twice (4 pixel rows each: saves the screen byte into the list, 0x68F8 LD (HL),A, then stores the graphic, 0x68FC/0x6900/0x6909/0x690D LD (HL),A) and 0x6910 (saves the old attribute, then 0x6926 LD (HL),A paints C). With bit 5 of the frame flag the half-cell path 0x6DA8 draws the cell 4 rows lower: 0x6D96 saves and clears the top rows (0x6D97/0x6DA0 LD (HL),0) then 0x68F6 and 0x6910. So the figures are character-cell aligned (x in cells, y in cells or half cells), drawn straight to the screen, plain stores (no mask, no XOR), with their own colour. 0x6B4C paints the indicator cells 0x5A53-0x5A94 (0x6B64 LD (HL),C), 0x6893 copies a gauge attribute row to 0x5A65, 0x7470 prints text from the ROM font (H=0x3D), 0x7068 clears the score cells.
- Chosen: none: knowledge.py lists 0 eligible cards (19 deferred, 1 excluded by exec.game_reads_r false); the design is a one-sprite-set-per-figure conversion of the cell-list figure walker 0x692C (cells via 0x68F6, 0x6D96, 0x6910) on a screen that the game scrolls itself, with the figure erased by the save-under list 0x68AD each step, which needs no card. Rejected: patch.xor-overlay-keep-ula (composition is plain stores: 0x68FC LD (HL),A, not XOR); patch.pixel-ownership (the figure is erased by save-under restore every step, 0x68CA LD (HL),A, nothing keeps figure pixels across steps); patch.scratch-redirect (no back buffer: the scroll and the figure both write the screen directly, 0x65DB RLD at 0x401F.., 0x68FC); patch.ink-rectangle-sprites and patch.attribute-shadow (deferred: render.paints_figure_attributes is true, 0x6926 LD (HL),A, but screen.gameplay_reads_figure_attributes is open: 0x6917 LD A,(HL) / 0x6922 CP 7 reads the cell under the figure and jumps to 0x73F2 when it is 7; B1 settles it); patch.figure-glide, patch.display-atomic-switch, patch.pace-limiter (deferred on predicates nobody has settled; B1 may revisit with pace numbers).
- Blitter evaluation: not used because the default build keeps the game's own scroll (0x65DB RLD / 0x6686 RRD: a 4-bit shift the DMA cannot do, done in place on the screen) and attribute scroll (0x6738 LDI rows of 31 bytes: a per-row DDMA candidate on core 3.03.00, plain zxnDMA per row otherwise) and moves the figure cells to hardware sprites; the attribute row copy is a candidate only if B2's pace falls below 0.90. The no-blitter path is the default build.
- Defaults for this game: 1 every figure a sprite, from every caller of the figure walker 0x692C: the rider and bike (from 0x6B40, C=7) and whatever the second caller 0x76D7 draws (not run in the recording; B1 reads it); every cell path (0x68F6 full cell, 0x6DA8/0x6D96 half-cell) goes to the same sprite; 2 the scrolling terrain and the obstacles in it (0x659C/0x6650 scroll, 0x6564 edge column, 0x672E/0x6796/0x6700 attributes), the indicator cells (0x6B4C), the gauge row (0x6893), the score and text (0x7470, 0x7068) stay on the ULA; 3 depth follows the game's own rule: the figure is drawn after the scroll step, on top of the terrain; 4 colour: the figure's own attribute C (7 for the rider and bike from 0x6B40), one colour per figure type; 5 sprites off while the title, menus, pause and message windows are up.
- Design asks: effects, see-through, outlines, unconvertible
- Effects in this game: no shots or explosions were seen in the recording; a crash or flash effect stays as the original (standing answer). The figure is drawn with plain stores and no mask, so see-through: B1 draws only the graphic's set pixels; the cleared top rows of the half-cell path (0x6D97 LD (HL),0) are erase, not body.
- Risk: the game reads the attribute under each figure cell before painting (0x6917 LD A,(HL), 0x6922 CP 7, JP 0x73F2): a collision test by colour; B1 must keep the attribute paint (or its read) as the original (lesson.figure-colour-cells-read-back-as-map) and keep the save-under list exact, since 0x68AD puts back the bytes the figure covered. The figure moves in whole cells or half cells, so the sprite steps like the original. The terrain scroll runs 4 pixels per step in software; speed-up only in play (lesson.delay-loop-screens-at-28mhz). Code at 0xEBF3 (JP from 0x76D0, 0x7650) and the unreached call sites 0x6E40, 0x6E43, 0x765C stay for B1.
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
## Lessons
- [none: no approach failed this stage; survey and aim ran as printed] failed: none
- [none: nothing new worked beyond the standard A0 steps] worked: none
- [local: wheelie hooks read the save-under list through code operands] failed: B1 first build read the list count's address from the operand of the erase's LD A,(nn), the very instruction the build replaces with JP h_erase, so the hooks read their own JP target (verify: every erase 'ROM write' and wrong D, every walker cell left drawn); cost one 2000-frame auto run; warning sign: a SITE_x + 1 operand of a patched site. Fixed by the walker's own LD A,(nn) at plotter.entry + 8, outside the 3 patched bytes
- [local: wheelie snapshot keeps 202 live bytes in 0x5B35-0x5BFF] failed: the second build let the converter put the start-up tail at 0x5B00 (all zero there) but the snapshot keeps live bytes after it, so the NEXLOAD boot check lost 202 bytes; cost one auto run; warning sign: the auto 'NEXLOAD' line. Fixed with keep_printer_buffer + uses_printer_buffer (tail restore from the alt ROM, card patch.tail-restore)
- [local: wheelie unit cases poke the list count past the real list] failed: the first unit cases flagged 'ROM write' on the patched erase although the original erase writes the same ROM bytes when the count is poked past the list; the check now compares both sides' ROM writes
- [local: data sites need four compared bytes; variables vary per dump] worked: a variable whose value changes (list count, list end) cannot be a sites-table data site (at least 4 compared bytes); its address is read at run time from an unpatched instruction operand that the table proves by bytes (plotter.entry + 4 and + 8)
- [local: save-under walker kept whole, cells put back after it] worked: running the game's own walker unchanged and then putting the drawn cells back exactly as its erase would (backwards, first entry wins, odd rows 0) keeps the save-under list and the colour collision test (0x6917 / 0x73F2) original, with one sprite per list entry (sprite = pattern slot = list index)

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempts lost; check timed out once at 540 s and resumed]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]
- B1: tailplace (card patch.tail-restore helper) for the start-up tail; hooklib.NextModel / hide_cases in the verifier

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 B1: sites table, hooks (walker -> one 4-bit sprite per list entry, cells put back; erase hides), engine with
  differential verify, unit cases and 5 negative controls. Not covered: the second walker caller 0x76D7 and the 0x63CD drawer
  (never run in the recording; 0x76D7 goes through the same hooked entry). Risk for B2: hook time about 28k T per walker call at
  3.5 MHz (the hooks never raise the speed); a reader of the figure cell attributes between draw and erase other than the walker's
  own test would now see the terrain colour (none found in the 2000 frames checked).
