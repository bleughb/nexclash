# Bugaboo the Flea (48K, Quicksilva 1983; Spanish release La Pulga)
Techniques: none

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. A1, B1 and B2 passed; whole recording verified; pictures looked at on JNext and OverSpec.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
- Release built: Bugaboo The Flea (1983)(Quicksilva).z80 (MD5 16d5509c51d1a8de0169d51cb56bcacd), PC in the ROM (BASIC still running), IM 1, interrupts on. Plain and sprite .nex: simulated boot OK. The BASIC loader at 0x5D2B-0x5DAA is running code: not free.
- Recording (verify): rec.rzx, MD5 b45c45111d3cf9d2ada08c6321b8d049, 2805 frames, replayed from its own start state (MD5 4d5c5e56b9311cd153dd2100bd4768a5) with the build's patches. Its state differs from the release: byte 0x6D5F holds RET (a cheat: the dragon never catches) and byte 0x7225 differs. The build never carries the cheat. It proves nothing about the catch.
- 0x6CCF changes while the game runs (the game's own self-modified INC/DEC, the dragon's direction).
- Second witness: the Spanish La Pulga .sna (MD5 997d2f3adf6f949708b4d0a884f6f4b1) with rec19.rzx (no cheat); every place verified the same, 148 figures against the original's dots, none wrong.
- Start: the release shows its space flight for about 2,850 frames (57 s, no key skips it), then its menu (G game, 1 and 0 jump, 5 6 7 8 look round, A stops); G from frame 2,950 on starts play.

## Suitability and coverage (stage 0)
- Moving figures: yes: the flea and the dragon; the cave scrolls a whole cell at a time under them.
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Default 1: not covered: the call at 0xA06D (its entry 0xA05C has no caller and draws no figure: no CALL, JP, JR or table word to 0xA05C in the release's RAM, not run in the recordings or the survey's search); every figure draw is hooked: solid sprites, pictures ready-made in the .nex.
- Default 2: met: the cave and the text stay on the ULA screen.
- Default 3: met: the game has no order between the two figures (whole cells over empty cave); the flea's sprites lie over the dragon's.
- Default 4: met: each figure keeps the original's own yellow, black inside, and the outline.
- Default 5: met: a figure shows as long as the original shows it (an erase with the figure's next draw right behind it excepted: the sprite stays, so it no longer flickers).
- Design asks: none
- Routine 0xA02A: figure plotter. Evidence: 0xA03D LD (DE),A
- Routine 0x9F7A: scroller. Evidence: 0x9FB6 LDIR
- Routine 0x9FD2: scroller. Evidence: 0xA00E LDDR
- Routine 0x9F04: scroller. Evidence: 0xB41C LDIR
- Routine 0x9F35: scroller. Evidence: 0xB49B LDIR
- Render model: figures are written straight to the screen as whole cells (opaque, no buffer, no mask) over empty cave cells and erased with the blank cells at 0x5B00. Flea 16 x 16 (cell 0x6590/0x6591, 8 pictures 0x7D80, quadrants clockwise); dragon 48 x 32 (cave place 0x65A9/0x65AA less the window's 0x6595/0x6596, 6 pictures 0xA14A). The cave: map at (0x6593), 96 wide, window 22 rows.
- Design: JP at 0xA044 and 0x6DAA into the hooks, which place the sprites and then walk the game's own cell loop with the screen write made a read (same instructions, so registers, R, flags, memory and time stay); JP at 0x9F7A, 0x9FD2, 0x9F04, 0x9F35: the whole move made by the hook below the beam; the CALLs at 0x69D6 (the cave draw's only caller), 0xB229, 0x71DE: figures off.
- Figure plotters: 0xA02A-0xA043: one 8x8 cell of the flea, the dragon or the cave written to the screen
- Open call 41069 -> 41002 (0xA06D -> 0xA02A): a whole-cave draw from the tile set at 0x7D00 whose entry 0xA05C has no caller; it draws no figure and is not patched. Disposition: fallback: the original draws it
- Drawn over figures: 0x9FB6-0x9FB6: the cave copied one cell left with the figure in it; the build moves the whole cave at once and the sprites with it
- Drawn over figures: 0xA00E-0xA00E: the cave copied one cell right with the figure in it; the build moves the whole cave at once and the sprites with it
- Drawn over figures: 0xB49B-0xB49B: the cave copied one cell down with the figure in it; the build moves the whole cave at once and the sprites with it
- Scroll time: the original's shift takes 145k T uncontended, 175k to 187k T with the ULA's waits (808 lines; JNext: 52 to 54 ms). The hook waits, starts the shift at raster line 176 (below the cave), moves the sprites (the shift ends 89 lines later at most), and returns on average 836 to 837 lines from the entry with a signed debt: the 28 lines over the shift make up for the callers' column and row, drawn without waits in the build. Carry set at 0x9F35 (no caller does it) runs the original.
- New row and column: the caller draws them behind the return, about 290 raster lines for a row. Left and right: the column stays ahead of the beam. Down: the top row's cells after about the sixth show one frame late (that frame repeats the row below). Up: about the last seven cells of the new bottom row one frame late. Reasoned from measured times, not seen on a machine.
- Flea and dragon time: the sprite work at 28 MHz is made up by running the first two (flea) or three (dragon) cells of the game's walk at 28 MHz; R is set to the original's.
- Flea erase: three of its four erases (0x6ADF, 0x6E42, 0x6FEF) run straight into the next draw (1,793 to 16,519 T later, 2,282 of 2,282 in the recordings): the sprite stays, else the beam finds none for eight lines of a pass (seen in JNext, frame 4260). Only the erase of the caught flea (0x6D8B, return 0x6D8E) hides.
- Dragon erase: the erase at 0x6CE8, followed at once by the draw at 0x6D0E, leaves the sprite on (return address 0x6CEB); the draw hides it when the dragon has left the window. Every other erase of the dragon hides.
- Catch: the dragon takes the flea (0x6D5B): the flea's erase hides its sprite, pictures 0xA44A / 0xA50A go through the dragon's hook. Never recorded; unit cases and one simulator run with the flea put into the dragon's box (both pictures drawn, the original's 0x65BE set).
- Pictures: 14 (flea 8, dragon 6) in 78 patterns, all uploaded at start; most sprites 14 in play (16 possible), 6 on a line. The margin of a dot is in every picture. Body 1, inside 2, outline 3; entries 4-15 free for painting (12) in each figure's sixteen.
- Player colour: game ink 6, bright 0: every cell under a figure holds ink 6 on paper 0, not bright, in both recordings.
- Player figure: frame 1292, 168,112-183,127: the flea standing on the ledge, its cell 0x6590/0x6591 = 21,14 in the game's own record, seen on the picture
- Figure colours: flea and dragon: yellow (ink 6, not bright); inside (the face, the wing lines) black as the cells' paper.
- Figure outline: shape: 1 dot up, down, left and right, black (the cave's paper); NXC option No figure outlines.
- Masks: the pictures are opaque cells; the sprite holds the ink, the enclosed dots (black) and the outline, the rest see-through.
- See-through effect: no: figures are written as whole cells over empty black cells only (0xA03D)
- Hide: nothing: no record's colour has ink and paper alike
- Clean scenery: possible: the hooks write no figure to the screen, which holds the bare cave.
- Blitter evaluation: not used because the shift (6,314 bytes left and right, 6,048 up and down) takes at most 89 raster lines with LDI at 28 MHz and the beam reaches the cave 136 lines after it starts (docs/DDMA.md).
- Chosen: none: own design (whole-cell figures, own walk). Rejected: ready-made-picture cards of buffer games (no buffer here).
- New feature: The cave moves in one step, not top to bottom
- New feature: The flea and the dragon are solid sprites
- New feature: The flea and the dragon no longer flicker as they move
- No option for the original scroll look: left out.
- Joystick: none
- Pace start: 2950-2990:G
- Pace keys: 1, 0, A
- Pace pass: 0x6D5B
- Pace: hooked places 1.00 to 1.04 of the original's uncontended time (simulator). The scroll is set to the original's contended time.
- Pace third: quiet 0.3690: drift: updates 521-540: the original stands still (2 ms a pass) while the build is in a jump (35 ms a pass); each run's passes sorted alone give 1.44, 1.26 and 1.00, no third slower.
- Look moment 1: start of play, status line still being drawn; the flea sits at the same place, the cave is the same.
- Look moment 2: clock 00:02 in both; the flea at the same place in the same yellow; black outline shows only where it crosses the green floor's top edge; cave, plants and spiders the same.
- Look moment 3: clock 00:08 in both; as moment 2.
- Look moment 4: clock 00:14 in both; as moment 2.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-28 1 unknown of 1835 divergence(s); first: divergence at pass 97, frame 2996 not proven timing or fault: registers R differ at the return of hook 0x9F04 (at 0xA671): build R=6E, original R=3E (after an interrupt was taken inside a hook call (hook 0x9F04): the original gets it as many T after the site, at most at the return); evidence {'byte'
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.02 (simulator; emulator 1.0306); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.02 (simulator; emulator 1.0306); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [none: 1.1 uses the start-up picture maker with a recipe by hand; nothing new beyond Batty's lesson and the shared card] worked: none
- [local: walking the game's own cell loop with the screen write made a read] worked: registers, flags, R and time stay without a model of them; a LD E,(HL) where LD (DE),A stood costs the same T and one fetch.
- [local: enclosed dots filled with the figure's colour] failed: the flea's face and the dragon's wing lines vanished; they are the cells' paper and are black. Sign: the contact sheet shows a blob; cost: one rebuild.
- [local: LDI with the row counter in C] failed: each LDI counts BC down; the right shift moved the wrong rows; cost: one run.
- [local: a JP over a routine's first instructions that its own loop jumps back to] failed: the JP at 0xB1D0 took the LD E,0 at 0xB1D2, the cave draw's row loop target; rows ran on for 256 columns, 48 frames more at the start of play. Sign: R differs at the first flea draw in the divergence check; verify and unit cases stopped where the hook ends; cost: one precheck.
- [local: the CALL of such a routine hooked instead, and a unit case that runs it to its RET] worked: planted fault caught.
- [local: scroll time from the simulator without its waits counted] failed: 147.7k T for a shift that takes 181k T on a 48K; the build scrolled 1.17 times as fast in JNext. Count the ULA's waits, or time it in JNext.
- [local: a recording with the catch switched off] failed: the flea stands inside the dragon's box for long stretches and one cell writer makes the later figure cut the earlier: compare those cells apart, and use a second recording without the cheat.

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson read: the design was checked and handed over]

## Friction
- reuse: [local: the scaffolding of the Technician Ted engine (pages, patterns, verifier model)]
- retries: [local: inside colour, BC counter, R of the fast cells]
- environment: [local: heavy runs wait for a place]
- hand-rolled: [local: the checker's cell model of the two figures]
- scratch: [none: scratch scripts dropped]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-28 design (checked and repaired), engine built: sprites, one-step scroll.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
