# Wheelie (48K, motorbike action game, 1983 Microsphere)

Techniques: `patch.restore-speed`, `patch.tail-restore`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, whole verify passed. Next: a test on a board. 

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
48K, PC 0x003A (ROM IM 1 handler), IM 1, DI, SP 0xFFF7, border 0; loader snapshot with a BASIC program running (USR targets 23635, 33799, 65025); plain wheelie.nex boots in simulation OK, no proven-safe tail location (converter default used).

## Suitability and coverage (stage 0)
Moving figures: likely (pixels redrawn through 97% of 302 s). GATE: CHECK, 3 CALL sites unreached. Engine unknown (stage 1, new engine).
- Open call 28224 -> 26012 (0x6E40 -> 0x659C): none. the survey guesses screen copier (read the code), 7555072 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback - the original look is drawn: 0x659C is the play-area terrain scroll (0x65DB RLD on the screen, reads the height map 0x7800/0x7C00/0x7FC0), which the design keeps on the ULA; the build neither patches nor redirects it (not in the sites table), so the terrain it draws is the game's own pixels; the figure is erased (0x68AD) before each scroll step (0x6C2E/0x6C95 CALL 0x68AD).
- Open call 28227 -> 26601 (0x6E43 -> 0x67E9): none. attribute-only: draws no pixels; no machine search reached it. Disposition: fallback - the original look is drawn: 0x67E9 is attribute-only (0x67E9 LD HL,0x7814 / LD A,(HL) / CP 2 ..., no pixel store), terrain colours stay the game's own on the ULA; nothing in it is patched or redirected.
- Open call 30300 -> 26797 (0x765C -> 0x68AD): none. the survey guesses plotter (read the code), 550880 pixel / 68860 attribute bytes; machine search: 1000776 frames explored from 5 start(s); nearest code run: 23 bytes away at 30277 (0x7645); prompts answered: 96. Disposition: entry - hooked at the routine entry: local.erase.entry 0x68AD: h_erase empties the list with the original's registers; the caller `0x765C CALL 0x68AD` (out of petrol) passes no registers, the same as the recorded callers.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x659C writes 66% of pixel bytes (7.5M, 0 block copy), reads from 0x7FC0, 0x7C00, 0x7800 buffers; 0x6650 2.7M pixel bytes; 0x67E9 attribute block copy; 0x68AD 550880 pixel/68860 attr; 0x68F6 536288 pixel (134072 calls); 0x6B4C attribute copy 127296. 14845 interrupts in 15101 frames; clash 45.6% of frames.
- inferred: 0x659C and 0x6B4C look like a back-buffer to screen copier; figures are composed in a buffer, so sprite conversion needs the composer found.
- unknown: whether figures are drawn by 0x68AD/0x68F6 into the buffer; the three open call sites; pacing structure (HALT or flag).
- observed (2026-12-28, whole recording, every walker call: caller, picture, colour, place): 188,041 draws; at most 9 figures and 36 cells at once. Second caller 0x76D7 draws from three places: 0x71EE creatures (0x716E walks eight records), 0x735D the ghost rider, 0x738C the flag. The first 15,101 frames showed only the first and the earlier note "never ran" was wrong.
- observed: the figures' grounds in the play area: black road and the landscape's green dots (colour byte 0x04 in 23,960 of 24,576 cells sampled); no figure has that green.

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
- Chosen (2026-12-28, in place of one 8 x 8 sprite a cell, made at run time): the walker draws on a copy, the screen keeps the bare landscape. The game reads its figures back: a cell that finds colour 7 (the bike) under it compares dots (0x6922 CP 7 / JP 0x73F2) with what the save-under list kept, and that is how the bike is hit. The old build put each figure's cells back at once, so a creature drawn over the bike no longer found it: no hit. Now 0x692C runs on unchanged, with its screen addresses (0x6970, 0x6DD1, 0x6DF4) and colour addresses (0x6911) moved 0x40 pages up into a page of ours at slot 4; before it runs, the cells it will cover are copied there from the screen, unless a figure of the same pass drew in them. List, hit test, registers and all memory stay the original's; the time too, but for the hooks.
- Blitter evaluation: not used: patterns go by OTIR (CPU), only when the rider's picture changes: 1 to 6 patterns of 128 bytes; pace 0.992 to 1.000 of the original with the slower core's memory waits
- Default 1: met: rider, ghost rider, flag and creatures are sprites; 3,000 frames and 18 windows round the rare events: every lit dot of the original's figures has a sprite dot, no figure for a pass without its picture (whole recording: the same)
- Default 2: met: the landscape, cars, signs and panel stay on the screen; it equals the original's with its saved list taken back
- Default 3: met: sprites in the game's draw order (bike, creatures, ghost rider, flag)
- Default 4: met: one fixed colour a kind, the game's own; none is read from the screen
- Default 5: met: h_out at the four erases with nothing drawn after (turns, restart, won) and h_clr at the screen clear switch every sprite off
- Hooks: h_walk (0x692C), h_erase (0x68AD: empties the list, nothing to put back), h_all / h_bike / h_others / h_met round the eight places that draw a pass (0x6C4F, 0x6C98, 0x7766, 0x7781, 0x6E51, 0x6E5E, 0x766D, 0x76FB): all sprites change together at the pass's end; h_out at the four erases that nothing is drawn after (0x6ACF, 0x6B16 turns; 0x6ED4 restart; 0x77B5 won) and h_clr at the screen clear: every sprite off. No blink between erase and draw.
- Pictures: 126, cut at build time from the game's own cell lists (table 0xBE00) into 358 patterns: 1 body, 2 closed gaps, 3 outline, 4-15 free (12 entries). One dot of room round each. Creatures, ghost rider and flag: 52 patterns that stay in sprite memory; the rider's 78 pictures (1 to 6 patterns) go to the one of two places not on show, only when his picture changes. Picture bit 5 = four lines higher, no picture of its own.
- Figures (kind: pictures): rider 02-1F, 42-5F, 80-8E, C0-CE; ghost 00, 01; flag 40, 41; hedgehog 97-9A, D7-DA; wallaby 8F-92, CF-D2; ball 93-96, D3-D6; bee 9B-9E, DB-DE. Everything that moves by itself is one of these. Cars, buses, petrol and signs are part of the landscape and scroll with it.
- Player colour: game ink 7, bright 0: his own white (colour byte 7), the same white in the build; he reads on black and on the green dots.
- New feature: Figures keep their own colours over the scenery
- New feature: Black outline round each figure, can be switched off
- Colours: every figure the game's own, one a kind, never read from the screen: ghost bright green (0x44), flag bright white (0x47), hedgehog bright red (0x42), wallaby bright magenta (0x43), ball bright cyan (0x45), bee bright yellow (0x46). Outline black, one dot: it parts them from the green dots; on the road it cannot be seen. Option: no outlines.
- Depth: the game draws bike, creatures, ghost rider, flag, each over the last: sprites in the same order. Nothing of the landscape is drawn over a figure. Sprites are cut to the play area (256 x 128), as the walker cuts its cells.
- Effects: the yellow signs above a fallen rider (0x6E89, one row of four cells two rows above him) stay the game's; they touch two of his last pictures (86, C2) by 3 and 12 dots at most.
- Flaw of the original gone: the black 8 x 8 cells that cut holes into the landscape round a figure.
- Map: height map 0x7800/0x7C00/0x7FC0; the landscape's edge column is drawn by 0x6564; position 0x7817-0x7819.
- Later: smooth scrolling. The game moves the whole play area 4 dots a step with RLD / RRD (0x659C / 0x6650) and its colours by whole cells. The step is regular and the figure stands still on the screen, so a landscape on a Layer 2 or tile page moved by the scroll registers could glide dot by dot between steps; the colours of the few coloured things would move with it. Not begun.
- Risk: the first pass after a turn shows no rider for the ten scroll steps, as the original.
- Pace pass: 0x6C00
- Look moment 1: the fall: bike upside down on the road, white, whole; slope, trees, bars, lives and texts as the original, the same place in both.
- Look moment 2: bike on its back wheel, white; road and hills at the same place; no square round him.
- Look moment 3: bike white, bird above him yellow, both with the hill's green up to their lines where the original has black squares; GAS sign, fuel and lives as the original.
- Look moment 4: the same place with one life less: bike and bird whole, green behind both; nothing left behind.
- Pace pass why: 0x6C00 starts each pass of the play loop; the loop waits for the frame counter 0x5C78 (0xEC00, 0xEBF3), with the engine's sound in the time left.
- Pace start: 240-248:SPACE; 340-348:ENTER
- Pace keys: M
- Speed revisit: 2026-12-28, pace 1.0000 (simulator; emulator 1.0000) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.00 (simulator; emulator 1.0000); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0000); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Verify (B2)
- Method: at every patched place the original and the build from the same recorded state to the same point: registers (R left out: never read), all RAM with the list, the landscape against the original's screen with its list taken back, CPU speed, slot 4, stack; the sprite layer dot for dot against pictures read from the walker's own cells; at each pass's end every lit dot of the original's figures has a sprite dot.
- Unit cases: 336 (kept states at four speeds; every picture at full and half cell; edges; a crowd; hits; turns; clears; 260 passes on end): pass; planted faults 12 of 12 caught.
- 2026-12-28: 3,000 frames from the start and 18 windows of 250 to 330 frames round every rare event of the recording (ghost rider met, race won, creatures hit, out of petrol, restarts) and a free run of 1,500 frames with falls: no failure, no figure for a pass without its picture, no old copy left; most figures 6, most sprites 10; pace 0.992 to 1.000 with the slower core's memory waits.
- Whole recording, 2026-12-28: 242,642 frames: identical, every negative control caught.

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 126 pictures worked out with no dot of our own, 0.9 s at start-up; a recipe by hand did not fit one page (355 short runs), reads of one shape as a list do.
- [none: no approach failed this stage; survey and aim ran as printed] failed: none
- [none: nothing new worked beyond the standard A0 steps] worked: none
- [local: wheelie hooks read the save-under list through code operands] failed: B1 first build read the list count's address from the operand of the erase's LD A,(nn), the very instruction the build replaces with JP h_erase, so the hooks read their own JP target (verify: every erase 'ROM write' and wrong D, every walker cell left drawn); cost one 2000-frame auto run; warning sign: a SITE_x + 1 operand of a patched site. Fixed by the walker's own LD A,(nn) at plotter.entry + 8, outside the 3 patched bytes
- [local: wheelie snapshot keeps 202 live bytes in 0x5B35-0x5BFF] failed: the second build let the converter put the start-up tail at 0x5B00 (all zero there) but the snapshot keeps live bytes after it, so the NEXLOAD boot check lost 202 bytes; cost one auto run; warning sign: the auto 'NEXLOAD' line. Fixed with keep_printer_buffer + uses_printer_buffer (tail restore from the alt ROM, card patch.tail-restore)
- [local: wheelie unit cases poke the list count past the real list] failed: the first unit cases flagged 'ROM write' on the patched erase although the original erase writes the same ROM bytes when the count is poked past the list; the check now compares both sides' ROM writes
- [local: data sites need four compared bytes; variables vary per dump] worked: a variable whose value changes (list count, list end) cannot be a sites-table data site (at least 4 compared bytes); its address is read at run time from an unpatched instruction operand that the table proves by bytes (plotter.entry + 4 and + 8)
- [local: save-under walker kept whole, cells put back after it] failed (found 2026-12-28; it only seemed to work, no creature crossed the bike in 2,000 frames): running the game's own walker unchanged and then putting the drawn cells back exactly as its erase would (backwards, first entry wins, odd rows 0) keeps the save-under list and the colour collision test (0x6917 / 0x73F2) original, with one sprite per list entry (sprite = pattern slot = list index)
- [local: a game that finds hits by the figures' own colour on the screen] worked (B2): keep its drawing routine whole but point its address sums at a copy of the cells in a page of the build; bring only the cells it will cover, once a pass; the list, the hit test and the time stay the original's and the screen stays bare
- [local: count the callers over the whole recording] failed (A0/A1): "second caller never ran" came from the first 15,101 of 242,642 frames; the whole recording showed ghost rider, flag and all creatures there
- [local: a byte used as a pass stamp turns over] failed (B2): the table of stamps was cleared to 1 in place of 0 after 256 passes, so old cells counted as brought in; found by the replay at frame 910; a unit case of 260 passes keeps it
- [local: half pictures share the table only where the game uses them] failed (B2): picture + 0x20 has other cells for creatures, ghost and flag; the builder compares the table's two words
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [local: the game's own forms and keys] A0 stopped on template text; B2 precheck on a mistyped start-key schedule and on R differing at the return of hook 0x749C; a check timed out once at 540 s and resumed
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- patch.tail-restore: used: the start-up tail stands in the printer buffer and is put back
- patch.restore-speed: used: the caller's speed back last at every hook exit

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 B1: first engine (a sprite a cell, cells put back after each figure); auto passed over 2,000 frames.
- 2026-12-28 B2: engine rebuilt on main: walker on a copy, bare landscape, ready-made paintable pictures, sprites changed once a pass; no counted check run.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
