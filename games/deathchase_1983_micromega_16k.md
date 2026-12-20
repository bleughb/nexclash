# deathchase_1983_micromega_16k (48K, first-person bike chase through a forest)

Techniques: `patch.tail-restore`

## Next session
Stage: B2 unparked with the owner's words (Look line, 2026-12-20); B3 (full verify, finish proof, hand-in) next.

## Snapshot and start (0b)
48K, PC 0x62B9 (RAM), IM 1, DI, SP 0x5DA4, border 0. Snapshot is taken after the BASIC loader (USR 22504 / USR A), the engine is live. Plain .nex boot: no proven-safe tail location, converter default used, simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: likely (86%). GATE: CHECK, two CALL sites to the screen routines in code that ran were never reached.
- Open call 25323 -> 24457 (0x62EB -> 0x5F89): none. the survey guesses screen copier (read the code), 2928768 pixel / 366096 attribute bytes; nearest code run: 5 bytes away at 25318 (0x62E6). Disposition: entry - the pass takes no register arguments: its entry sets every register it uses (0x5F89 LD IX,0x6D73 / 0x5F8D LD DE,0xFFE0 / 0x5F90 LD HL,0x7F81 / 0x5F93 LD BC,0x1E01) and reads the rest from game variables, so 0x62EB CALL 0x5F89 (after 0x62E8 CALL 0x633A) passes the same arguments as the recorded callers 0x6658 CALL 0x5F89 and 0x6728; the pass's hooks are inside it, at the bike drawer it calls (plotter.entry) and at its only exit (local.pass.end 0x606F JP NZ,0x5F96 / 0x6072 RET -> JP h_pend), so they run whatever the caller.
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
- observed (B1): 0x62EB re-runs the forest pass in the 0x62E1 loop (the pass ends only at 0x606F JP NZ / 0x6072 RET); 0x69F6 (after the explosion 0x6AC2) redraws the dashboard 0x6918. No hook site is written (scan --writers on the three sites: none).
- observed (B1): the shot test 0x682C LD A,(HL) reads the screen pixel byte of the shot's cell; on a hit 0x6890 LD A,(HL) reads that cell's attribute and decides by its ink: 6 = bike 1 killed, 1 = bike 2, 7 = patrol, other = a tree. The machine recording never fires, so the scan of 0x4000-0x5AFF readers (3000 frames) did not list 0x682C: found by reading the code.
- observed (B1): 0x6150 (the bike drawer) ORs the 8-byte graphic into row 11 (sizes 0-1; attribute |= colour when 0x6190 CP (HL) finds the cell above nearly empty) or ORs row 11 and STORES row 12 (sizes 2-3, when line 1 of row 13 is 0, attributes (attr AND 0xF8) OR colour); size 4 and up draw nothing (0x6169 RET). 0x66FD tests crashes on the RAM map 0x7F8E+x, not the screen. 0x6737 ORs a screen byte into the bike area (display smear). 0x6781 writes attributes and OUT (254) only, then 0x6530 clears the screen.
- observed (B1): the explosion 0x6AC2 reads ROM bytes from 0x3CDD upward and the printer 0x695B reads the ROM font; 0x3800-0x3CDC is never read (scan, 3000 frames): the hooks sit at 0x386E-0x3A79 in the alt ROM image. 0x5B00-0x5BFF is game data (writers 0x64BC, 0x64D3, 0x64E9): keep_printer_buffer.

## Patch plan (STANDARD 4-5)
- Routine 0x5F89: character printer. Evidence: 0x6009 LD (HL),A
- Routine 0x6150: figure plotter. Evidence: 0x6182 OR (HL) / 0x6183 LD (HL),A (the enemy bike into row 11), 0x61E6 LD (HL),A (row 12), 0x619D LD (HL),A (its colour); callers 0x6030 and 0x6046 in the forest pass, hooked at the entry (plotter.entry)
- Routine 0x6530: screen copier. Evidence: 0x653B LDIR
- Routine 0x6918: character printer. Evidence: 0x695C LD (HL),A
- Routine 0x6781: attribute writer. Evidence: 0x67A2 LDIR
- Settled at B1: screen.gameplay_reads_figure_pixels true (0x682C LD A,(HL): the shot test reads the bike's screen pixels; 0x6890 LD A,(HL) reads its painted ink); routine.display_only_effects true for 0x6781 (attribute LDIR 0x67A2 and OUT (254) only, A' the only register kept, the screen cleared by 0x6530 right after); design.no_figure_clash true (B2 visible-colour gate: no tree pixel may show a bike's ink; the standing answers keep no halo); render.composition.xor false (0x6182 / 0x61BC OR (HL), 0x61E6 store; no XOR store). 0x6190, 0x644C, 0x6737 are drawer read-modify-writes; 0x7F80 is a RAM map.
- Chosen: none: every card that leaves the screen bytes alone needs XOR composition (patch.xor-overlay-keep-ula: render.composition.xor false, the drawer ORs), and the cards that change screen bytes (patch.hybrid-display-replacement, patch.scratch-redirect, patch.xor-shadow) are ruled out by screen.gameplay_reads_figure_pixels true (0x682C); patch.attribute-shadow would change the painted ink 0x6890 reads. Own design: the drawer runs unchanged (screen memory identical to the original), and per drawn bike the hooks show a figure sprite (the graphic in the colour the cell now shows) plus a tree sprite per drawn cell (the cell's other pixels in the ink from before the paint), so the clash is covered without a screen byte changed. Rejected: patch.preserve-r (exec.game_reads_r is false).
- Blitter evaluation: CPU: the bike hook uploads 256-384 pattern bytes per draw (2 or 3 sprites of 128 bytes, each byte expanded from a packed 1-bit row and masked with the screen, which the blitter cannot do: it moves bytes, it does not expand packed ZX bitmaps) and 4-24 attribute bytes per hide; 0.131 draws a frame mean, 2 at worst, so at most 768 pattern bytes in the worst frame, in blocks of 4 bytes per pixel row: below the crossover (lesson.blitter-tiny-copies-cpu). No DMA job: none to gate by core.
- Default 1: not covered: the patrol riders (drawer 0x642E-0x6452, called from 0x6453 and 0x63FC; OR draw 0x644C, ink 7 at 0x6444) stay on the ULA this round; the two enemy bikes (0x6150) are sprites from both callers.
- Default 2: met: the build changes no screen byte: the verify compares all memory, screen and attributes included, at every hook (157,831 bytes, IDENTICAL over 6000 frames), so the trees, the dashboard (0x6918), the score (0x69A7) and all text are the game's own ULA output; the tree sprites only repeat tree pixels in their pre-paint ink.
- Default 3: met: the game draws a bike after its column's trees and ORs it over them (0x6182); the figure sprite is in front of the ULA, and its cell's tree sprites (3k+1, 3k+2) hold only pixels the bike does not set, so sprite order cannot put a tree over the bike, so a bike is in front of the trees in its cells as in the original; a patrol on the ULA in a bike's cell would show behind the bike (not seen in the recording).
- Default 4: met: the figure sprite takes the colour the original shows on the bike's cell after the draw (bike 1 ink 6, bike 2 ink 1 when painted; the cell's own ink when the drawer leaves it unpainted, as the original shows), from the attribute byte at the hook; one colour per bike, both from the game's own colour variable (local.plotter.colour).
- Default 5: met: hide_sprites (the screen-clear hook, screen.clear 0x6530) turns all six bike sprites off at every new screen (0x65D9 game start, 0x674D after a crash), and the pass end hides a bike the pass did not draw; no pause or message window was seen in the recording.
- Owed (listed): the patrol drawer 0x642E-0x6452 and the shot 0x6802/0x6813 stay on the ULA (the shot is an effect, standing answer: effects left as original); a bike that moves between columns can leave its old sprites until the pass draws or hides it (the pass end hides an undrawn bike).
- Design asks: effects, see-through, outlines, colour differs
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-20, pace 0.99 (simulator); 2026-12-21 JNext 0.996-0.997 (+0.33 to +0.43% time, worst window +1.21%): below 1.00 of the original, above the 0.95 minimum; the hooks are to be made faster when next open (the bike hook, 17,362 T a call, is the cost)

## Verify (B2)
- Replay (selftest --quick 20000 = the whole 6000-frame machine recording): passes 696 started, 696 ended (2 checked in full, 423 hiding a bike), bike calls 788 (small 622, large 166), clear calls 16; 157,831 memory bytes and 1,618,176 sprite pixels compared; IDENTICAL. Unit cases 90 PASS (sizes 0-4 and 0x85, row 13 empty or not, both colours, frames 0/2/255, pass-end columns 0/1/12/15/30/31/255 with every sprite shown, clear with every sprite shown, all four CPU speeds). Negative controls 12 of 12 caught (6 one-byte hook breaks, each on the recording and on the unit cases).
- Visible colour: method: every set pixel of each cell the bike drawer drew, the top sprite pixel there (patched layer) or the ULA ink; a tree pixel showing the bike's colour where the original painted the cell counts. Cells checked 942; cells still holding a figure colour 0; the original had 29.
- Hook cost (replay, 6000 frames, T-states as counted): bike hook 17,362 T per call (0.131 calls a frame, worst 2); pass end 29 T per call (3.48 a frame, worst 8; the JP NZ back to the loop, the hides on the last column); clear 714 T; mean 2,384 T a frame, worst frame 47,059 T. h_bpost runs at 28 MHz (HLIB_SPEED_IN_SP / OUT_SP), so its real time is about an eighth of its T count; the drawer and the pass keep the caller's speed.
- Look: 2026-12-20, "no action, please submit game"
- Known difference (not a fault): in the crash flash (0x6781 rewrites the attributes) the original's bike cells turn with the flash colour (blue in the m2 picture), while the bike sprite keeps the colour it was shown in (magenta in m2) until the next draw or the clear hides it. The owner kept it (Look line); it can be changed later in the sprite colour code of h_bpost (hide the bikes at 0x6781, or recolour them from the flash attributes).
- Emulator pace (JNext 1.4.26, headless, plain .nex control, probe 0x663D, 600 updates, keys 9,0 after start key 1; sprite build 8a8d25d8 vs plain 542a22e3): seed 1 +0.40% (116.83 s vs 117.31 s, ratio 0.996; quiet +0.38%, busy +0.45%, worst window +1.21%), seed 2 +0.43% (133.87 s vs 134.45 s, ratio 0.996), seed 3 +0.33% (112.88 s vs 113.25 s, ratio 0.997). Against the original .z80 (6c9c1deb), seed 1: +0.40%, the same times. Hook time 0.2 to 0.6 ms an update (0.2% of the time), no interrupts in either run, port 0xFE writes 3056 against 3071 a second. The sprites show in the look frames at 700 and 1100 (3 bike figures, no flag). Not checked: lockstep (no state addresses were found that change in play) and `reach`. Below 1.00 by under 0.5% and above the 0.95 minimum: the Speed revisit line below stays.
- Pace start: 1
- Pace keys: 9,0
- Pace pass: 0x663D

## Lessons
- [none: no approach was tried at A0] failed: none
- [none: nothing new worked] worked: none
- [kb lesson.screen-readers-beyond-the-recording] failed: B1 the scan of screen readers over the machine recording missed the shot test 0x682C because the machine never fired; the reader that makes screen.gameplay_reads_figure_pixels true was found only by reading the code after each hit branch; cost none (found before the build); warning sign: a recording whose fire key is never pressed.
- [local: deathchase verifier read a LD DE,nn immediate as a pointer] failed: B1 the first model read the graphics address through the drawer's LD DE,nn operand as if it were LD DE,(nn), so every sprite pixel failed while registers and memory matched; cost one 300-frame auto run; warning sign: 'sprite pixels' failures with matching attributes. The operand is the table itself (LD HL,(GFXS) in the hooks loads it).
- [kb lesson.alt-rom-spare-area-read: ROM graphics read by the explosion bound the hook block] worked: the explosion reads ROM bytes from 0x3CDD, so the free 0xFF block is usable only below it; Patch refuses a hook image that would reach 0x3CDD.
- [local: deathchase pass hook held open through the pass] failed: B2 the first pass hook sat at the pass entry and pushed its own return address, so the hook's code ran again only after the whole pass (about 350,000 T) returned into it; the toolkit's pace meter counts that as one hook entry and failed (KeyError in pacerun.run when its warm-up clear fell inside it); fixed by hooking the pass's only exit (local.pass.end: JP NZ,loop / RET) instead; cost one check run; warning sign: a hook that pushes a return address into itself around a long game routine.
- [none: the emulator pace round found nothing new; the sprite build measured +0.33 to +0.43% against the plain build] worked: none
- [local: deathchase memory-identical overlay for an OR drawer] worked: a drawer that ORs a figure into scenery and paints the cell's ink, with gameplay reading both, keeps its screen bytes when the hooks add a figure sprite plus a 'tree' sprite holding the cell's other pixels in the ink from before the paint; the verify shows 13 figure-coloured cells in the original, 0 in the build (2000 frames).
- [local: deathchase hook pace at 3.5 MHz] failed: B2 the first build ran h_bpost at the caller's speed: 17,362 T per bike draw, two draws in a forest pass of about 350,000 T, about 10 percent of the pass; fixed by HLIB_SPEED_IN_SP / OUT_SP around h_bpost (alt ROM hooks have no RAM latch); cost one rebuild; warning sign: hook T per call above a few percent of the pass it sits in.
- [local: deathchase rebuild without a recording] failed: B2 mkrecord's rebuild runs auto with no recording; the first auto ran its unit cases anyway and failed on 'no captured states'; auto now builds and boot-checks only when no recording is given.
- [local: deathchase pass end checked to its two stops] worked: with the hook at the pass's exit, the verifier runs original and patched from each column end to whichever comes first, the column loop (JP NZ taken) or the pass caller's return, so the sprite layer is compared at every column (7,025 column ends in 2000 frames) and the whole pass needs no full-run shortcut; 2000 frames verify in about 8 s.

## Friction
- reuse: [none: no earlier game's notes fit]
- retries: [local: the B2 pace run stopped because the pass hook at the pass entry was held open through the whole pass; moved the hook to the pass exit 0x606F]
- environment: [local: the B1 own-files check refuses lesson files on the branch, so the two lesson edits waited for B3; mkrecord's staged copy kept the source's read-only bit and needed making writable before a second record; the run started from the previous stage report because the named resume note did not exist]
- hand-rolled: [none: the runner dis command was enough]
- scratch: [local: a per-frame hook-cost script for the Blitter numbers and two one-off scripts (one verify call printing counters, one sprite pattern dump) to find an operand bug; kept outside the repo]

## Technique use
- patch.tail-restore: used: tailplace with keep_printer_buffer for the start-up tail
- detect.gameplay-screen-readers: helped: scanning readers, then reading each hit branch, found the shot and crash tests that read the screen

## Lesson use
- lesson.alt-rom-spare-area-read: helped: checked which ROM bytes the game reads before placing hooks (0x3CDD bound)
- lesson.display-only-scope: used: 0x6781's unexercised branches read in the disassembly, not only skipped

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage B1 (Claude, Claude Opus 5.5): sites, hooks, engine; auto --quick 2000 PASSED, Checks COMPLETE.
- 2026-12-20 stage B2 (Claude, Claude Opus 5.5): merge of local origin/main, record, 28 MHz bike hook, pass hook moved to the pass exit, selftest --quick 2000 and 20000 PASSED; parked on the bulk look (room sequence).
- 2026-12-20 stage B3 (full verify, finish proof, hand-in zips; owner's look answer).
