# deathchase_1983_micromega_16k (48K, first-person bike chase through a forest)

## Next session
Stage: B1 done (hooks, booting build, first differential check), B2 (full verify) is next. Inputs: Deathchase (1983)(Micromega)(16K).z80 md5 6c9c1deb4c4d6bf80105c0cd905a1250, machine recording run13\discover\machine.rzx (6,001 frames). Start with: `runner next` at B2 (bulk mode, release 1.3.0); `python nexclash.py auto <z80> --rzx <rzx> --quick 2000 --nex -o <scratch>` passes with Checks COMPLETE.

## Snapshot and start (0b)
48K, PC 0x62B9 (RAM), IM 1, DI, SP 0x5DA4, border 0. Snapshot is taken after the BASIC loader (USR 22504 / USR A), the engine is live. Plain .nex boot: no proven-safe tail location, converter default used, simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: likely (86%). GATE: CHECK, two CALL sites to the screen routines in code that ran were never reached.
- Open call 25323 -> 24457 (0x62EB -> 0x5F89): none. the survey guesses screen copier (read the code), 2928768 pixel / 366096 attribute bytes; nearest code run: 5 bytes away at 25318 (0x62E6). Disposition: entry - hooked at the routine entry: local.pass.entry 0x5F89 (LD IX,0x6D73 -> JP h_pass, which pushes h_ppost as the return, runs the displaced LD IX and jumps to 0x5F8D); the caller 0x62E8 CALL 0x633A / 0x62EB CALL 0x5F89 passes no registers (0x5F89 LD IX,0x6D73 / LD DE,0xFFE0 / LD HL,0x7F81 sets its own), the same as the recorded callers 0x6658 and 0x6728, so the hook sees the same arguments.
- Open call 27126 -> 26904 (0x69F6 -> 0x6918): none. the survey guesses plotter (read the code), 8192 pixel / 1024 attribute bytes; nearest code run: 20 bytes away at 27106 (0x69E2). Disposition: fallback - the original look is drawn: 0x6918 is the static dashboard copy (0x6918 LD DE,0x5080 ... 0x6925 LDIR 32 bytes per pixel line, 0x6937 LDIR 64 attribute bytes to 0x5A80, then 0x693C-0x6945 score and lives printers), which the design keeps on the ULA; the build neither patches nor redirects it (the patch's sites are plotter.entry, local.pass.entry and screen.clear only), and it writes rows 20-23, away from the bike rows 11-12 the sprites cover.
- Machine-played calls: 12 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Gameplay reached: yes, preview.png shows the forest with trees, enemy bikes, score/lives panel and the 1=KEYBOARD 2=KEMPSTON menu between games.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x5F89 draws the objects: 3-byte table entries, one attribute byte (0x6001) then eight pixel rows (0x6009) per cell, one OUT (254) per cell; it writes 94% of the pixel bytes. A cell printer, not a block copier.
- observed: 0x663D is the game loop (EI, DI, input 0x669D, then the per-frame calls, JP 0x663D at 0x669A); no interrupt accepted in 6,001 frames, so nothing syncs to the frame and speed is CPU bound.
- observed: 0x6781 (called from 0x66FD at 0x674A) is a beeper plus attribute-fill routine, 12 calls: LDIR over 0x5840..., OUT (254) toggles, RET at 0x67C5. The survey's "main loop" label for it is wrong (the loop is 0x663D).
- observed: 0x6530 clears the screen (0x4000, 0x1800 bytes, then attributes 0x59), 0x6918 draws the bike and static panel, 0x6150 draws the bike UDG cells, 0x69A7 prints the score.
- observed: machine found start 1 and keys 9/1/0 (direction and speed, read from ports 0xEFFE, 0xF7FE and Kempston 31); the other keys of the half rows are read by the code only.
- inferred: the beeper sounds at 0x60AA, 0x6478, 0x6B7F are plain OUT (254) loops; random number at 0x6491 mixes the ROM pointer (0x5CB0) with a counter.
- observed (B1): 0x62EB re-runs the forest pass in the 0x62E1 loop; 0x69F6 (after the explosion 0x6AC2) redraws the dashboard 0x6918. No hook site is written (scan --writers on the three sites: none).
- observed (B1): the shot test 0x682C LD A,(HL) reads the screen pixel byte of the shot's cell; on a hit 0x6890 LD A,(HL) reads that cell's attribute and decides by its ink: 6 = bike 1 killed, 1 = bike 2, 7 = patrol, other = a tree. The machine recording never fires, so the scan of 0x4000-0x5AFF readers (3000 frames) did not list 0x682C: found by reading the code.
- observed (B1): 0x6150 (the bike drawer) ORs the 8-byte graphic into row 11 (sizes 0-1; attribute |= colour when 0x6190 CP (HL) finds the cell above nearly empty) or ORs row 11 and STORES row 12 (sizes 2-3, when line 1 of row 13 is 0, attributes (attr AND 0xF8) OR colour); size 4 and up draw nothing (0x6169 RET). 0x66FD tests crashes on the RAM map 0x7F8E+x, not the screen. 0x6737 ORs a screen byte into the bike area (display smear). 0x6781 writes attributes and OUT (254) only, then 0x6530 clears the screen.
- observed (B1): the explosion 0x6AC2 reads ROM bytes from 0x3CDD upward and the printer 0x695B reads the ROM font; 0x3800-0x3CDC is never read (scan, 3000 frames): the hooks sit at 0x386E-0x3A79 in the alt ROM image. 0x5B00-0x5BFF is game data (writers 0x64BC, 0x64D3, 0x64E9): keep_printer_buffer.

## Patch plan (STANDARD 4-5)
- Routine 0x5F89: character printer. Evidence: 0x6009 LD (HL),A
- Routine 0x6150: character printer. Evidence: 0x619D LD (HL),A
- Routine 0x6530: screen copier. Evidence: 0x653B LDIR
- Routine 0x6918: character printer. Evidence: 0x695C LD (HL),A
- Routine 0x6781: attribute writer. Evidence: 0x67A2 LDIR
- Settled at B1: screen.gameplay_reads_figure_pixels true (0x682C LD A,(HL): the shot test reads the bike's screen pixels; 0x6890 LD A,(HL) reads its painted ink); routine.display_only_effects true for 0x6781 (attribute LDIR 0x67A2 and OUT (254) only, A' the only register kept, the screen cleared by 0x6530 right after); design.no_figure_clash true (B2 visible-colour gate: no tree pixel may show a bike's ink; the standing answers keep no halo); render.composition.xor false (0x6182 / 0x61BC OR (HL), 0x61E6 store; no XOR store). 0x6190, 0x644C, 0x6737 are drawer read-modify-writes; 0x7F80 is a RAM map.
- Chosen: none: every card that leaves the screen bytes alone needs XOR composition (patch.xor-overlay-keep-ula: render.composition.xor false, the drawer ORs), and the cards that change screen bytes (patch.hybrid-display-replacement, patch.scratch-redirect, patch.xor-shadow) are ruled out by screen.gameplay_reads_figure_pixels true (0x682C); patch.attribute-shadow would change the painted ink 0x6890 reads. Own design: the drawer runs unchanged (screen memory identical to the original), and per drawn bike the hooks show a figure sprite (the graphic in the colour the cell now shows) plus a tree sprite per drawn cell (the cell's other pixels in the ink from before the paint), so the clash is covered without a screen byte changed. Rejected: patch.preserve-r (exec.game_reads_r is false).
- Blitter evaluation: not used because the cell printer writes eight bytes per cell with an OUT (254) between cells, so a block copy would remove the click timing, and the hooks upload at most 3 patterns of 128 bytes per bike draw (hook T over the original 6,148,716 over 2000 frames, about 3,100 T a frame); pace to be measured at B2 (docs/DDMA.md).
- Owed (listed): the patrol drawer 0x642E-0x6452 and the shot 0x6802/0x6813 stay on the ULA (the shot is an effect, standing answer: effects left as original); a bike that moves between columns can leave its old sprites until the pass draws or hides it (the pass end hides an undrawn bike).
- Design asks: effects, see-through, outlines, colour differs
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Lessons
- [none: no approach was tried at A0] failed: none
- [none: nothing new worked] worked: none
- [kb lesson.screen-readers-beyond-the-recording] failed: B1 the scan of screen readers over the machine recording missed the shot test 0x682C because the machine never fired; the reader that makes screen.gameplay_reads_figure_pixels true was found only by reading the code after each hit branch; cost none (found before the build); warning sign: a recording whose fire key is never pressed.
- [local: deathchase verifier read a LD DE,nn immediate as a pointer] failed: B1 the first model read the graphics address through the drawer's LD DE,nn operand as if it were LD DE,(nn), so every sprite pixel failed while registers and memory matched; cost one 300-frame auto run; warning sign: 'sprite pixels' failures with matching attributes. The operand is the table itself (LD HL,(GFXS) in the hooks loads it).
- [kb lesson.alt-rom-spare-area-read: ROM graphics read by the explosion bound the hook block] worked: the explosion reads ROM bytes from 0x3CDD, so the free 0xFF block is usable only below it; Patch refuses a hook image that would reach 0x3CDD.
- [local: deathchase pass JP covers an operand] worked: the 3-byte JP at local.pass.entry covers the LD IX operand 0x6D73, so the hook's displaced instruction takes it from a data site (local.column.table) instead of a literal.
- [local: deathchase memory-identical overlay for an OR drawer] worked: a drawer that ORs a figure into scenery and paints the cell's ink, with gameplay reading both, keeps its screen bytes when the hooks add a figure sprite plus a 'tree' sprite holding the cell's other pixels in the ink from before the paint; the verify shows 13 figure-coloured cells in the original, 0 in the build (2000 frames).
- [local: deathchase pass checked by prologue and epilogue] worked: the pass (about 350,000 T) is checked in full only for its first 2 calls, then as its first instruction plus h_ppost from the original's return state, with every drawer call inside checked on its own; 2000 frames verify in about 7 s.

## Friction
- reuse: [none: no earlier game's notes fit]
- retries: [none: no attempts lost to a toolkit mistake]
- missing input: run13\RESUME.md named as the start did not exist; started from OUT\DC1b.md.
- shared lessons held back: the B1 own-files check refuses docs/kb/lessons/* on the branch, while the brief asks for lessons in the same diff; the two lesson edits (new lesson.screen-readers-beyond-the-recording, evidence for lesson.alt-rom-spare-area-read) wait in the run folder (pending_lessons) for B3's toolkit zip.
- no standing answer covers design.no_figure_clash directly; settled by the B2 visible-colour gate (figure-colour cells must be 0).
- environment: [none: no workaround]
- hand-rolled: [none: the runner dis command was enough]
- scratch: two scratch scripts (one verify call printing counters; one dump of a failing sprite pattern) to find the operand bug: no shared command prints one event's model against the build.

## Technique use
- [none: no card or probe used this stage]
- B1: tailplace (card patch.tail-restore helper) with keep_printer_buffer for the start-up tail; detect.gameplay-screen-readers (scan readers, then reading each hit branch); hooklib.NextModel / hide_cases / CLOCKS in the verifier; visiblecheck.report for the clash count.

## Lesson use
- [none: no shared lesson read]
- B1: lesson.alt-rom-spare-area-read (checked which ROM bytes the game reads before placing hooks: 0x3CDD bound); lesson.display-only-scope (0x6781's unexercised branches read in the disassembly, not only skipped).

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage B1 (Claude, Claude Opus 5.5): sites, hooks, engine; auto --quick 2000 PASSED, Checks COMPLETE.
