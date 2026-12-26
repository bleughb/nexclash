# SWIV (128K, vertical scrolling shoot them up)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`, `patch.xor-overlay-keep-ula`

## Next session
Stage: B2 done, a beta. Owed: the real tape's file in the record (the blocks of areas 3 and 4 were tested from the second recording's banks, proved the same bytes), a board test. Player's look: `Player colour` and `Figure outline` below.

## Snapshot and start (0b)
128K; PC 26162 (0x6632); IM 2, DI, I = 0xB0; border 0. Tail at 0x5B00 (printer buffer never used by the game); the engine has its own boot check.
- Start-state warnings (survey): ROM 0 (128K editor) selected: the Next has no ROM 0 image for the patched build (alt ROM image 0 is not filled) - run to a point where the game selects ROM 1. Handled by: nothing to do: over both recordings the game reads or runs no byte of ROM 0 but 22 at 0x0000-0x0015 (0x757D, at the start of area 1: a picture table read past the end of a bank), which become mask bytes of a picture that is drawn by OR only, so they never show; with another ROM in their place all memory but those 21 mask bytes is the same at frame 215. ROM 1 is run only by the tape loader (0x82EF).
- Recording proof: 82/125 chunks of SWIV (1991)(Storm)(128K)[aka SilkWorm In Vertical][aka Silkworm 4][aka Special Weapons Interdiction Vehicle].z80 in the recording's start RAM (66%; needs 63): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (player's helicopter, second player's jeep, helicopters, tanks, boats, shots, large bosses). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xC0D3 block-copies the back buffer 0x8180-0xAEFF to the screen (99% of pixel bytes; LDI run), about one copy per 2.4 frames (6234 in 15001): candidate Pace pass 0xC0D3.
- observed at A1: 0xBDC9 is the one figure plotter, 0xCE67 puts the shots in by XOR, 0xC15F puts the clean scenery back. Direct screen plotters 0x7590 (shifted, 80 calls), 0x755B; character printer 0xC04B.
- observed: interrupts mostly off (2654 accepted in 15001 frames), IM 2 with I = 0xB0; self-modified opcodes in 0x81F6-0x8370 set by 0xBCxx and 0xC1xx (unrolled plotting code).
- observed: 128K: 7FFD pages banks 0, 1, 3, 4, 7 at 0xC000, screen bank 5; the snapshot has ROM 0 selected; 8K slots 0, 1, 2, 4 never touched by the handler.
- observed: clash none (0.0% of frames); play area is one ink on one paper, only the side panel is coloured.
- observed at A1: the recording plays areas 1 and 2 to the end and stops where area 3 is loaded from tape. A second recording in the game's archive folder starts at area 3 and goes through area 4 to the ending, the table of scores and the menu; the tape blocks of areas 3 and 4 in the same folder are byte for byte what it holds in banks 4 and 6.

## Patch plan (STANDARD 4-5)
- First questions: clash: none in the strict sense: scenery, figures and shots are black lines on one paper colour that changes with the ground; a helicopter over rocks can hardly be seen, shots are single dots: telling them apart is the gain. BASIC: no. Edition: Storm 1991, 128K (82 of 125 pieces of the file in the recording's start). In play: yes, areas 1 and 2 in the recording, 3 and 4 in the second one.
- Structure (read in code, proved by the replay): one pass is 0xBBF6 to 0xBC68: 0xBC8A one new line of scenery from tiles into the ring and its clean copy, sound 0xF8A6, clock 0xC7D2, 0xD4B6 new enemies, 0xD60B their steps, 0xC1FE players and enemies drawn, 0xCD09 enemies' shots, 0xCE67 shots in by XOR, 0xC000 colours of the rows, 0xC0D3 the buffer to the screen and the view one line on, 0xCE67 shots out again, 0xC9CA hits by boxes, 0xC8C1 and 0xCEE9 shots moved, 0xC15F the scenery put back. No HALT and no wait: a pass lasts as long as its work, 1.6 to 3.7 frames, median 2.5. State byte 0xB2AE: 0 play, 1 menu, 2 area ended, 3 next area, 4 table of scores.
- The ring: 0x8000-0xB03F, 32 bytes a line, straight one after the other. The view starts at (0xB2C2); columns 4 to 27 and 192 lines of it are shown at the left of the screen (x 0 to 191); it runs up by 32 a pass and goes back to 0x981C after 193 lines. The clean scenery of an address is 0x1820 further on, less 0x3040 when that is above 0xB03F. Take the clean picture before 0xCE67: a shot above the top edge (line 252 to 255) stands for a moment in the clean copy (seen once, second recording, frame 11299).
- The figure table: every figure goes through 0xBDC9, in the order in which it lies: enemies on the ground, second player's jeep, enemies in the air, first player last but for his rotor (0xD5BA is called twice a pass, once for the odd kinds, once for the even ones). In: A bits 0 to 2 the picture's bank, bits 3 to 5 the bank to leave, bit 7 "put the ground back afterwards"; DE picture; H byte column (x = 8 x H in the 192 dots); L line counted from the foot (line = 191 - L); B rows; C bytes wide (1 to 4); 0xB1F7 = 1: OR only, no mask. Cut at the foot when L is less than B, at the top when L is above 0xBF, not drawn when L - B is 0xBF or more.
- Picture data: pairs mask, ink, row by row from the top. Dot places inside a byte are separate pictures (two or four, chosen by x and 3 or x and 2). Bank 0 holds the players, rotor, explosion and gunship; bank 3 (0xC000-0xFD77) is filled anew at the start of each area by 0x6EFF from bank 4 or 6: the same address is another figure in another area, so kinds are told by area number 0x75CE and address.
- Shots: lists of 4 bytes (x in steps of 2 dots, 0xFF = free; line; direction; kind): 0xB4F1 own shots (count 0xB1EC, 2 x 2 dots, picture table 0xD07A), 0xB599 enemies' (count 0xB1EE, 4 lines, table 0xD082), 0xB5C9 homing (count 0xB1EF, 8 lines, table 0xD08A + 64 x direction). Drawn by XOR at (0xB2C4) + 32 x line + x / 4 + 4.
- Routine 0xBDC9: figure plotter. Evidence: 0xBECF LD (DE),A
- Routine 0xC94C: figure plotter. Evidence: 0xC951 LD (HL),A
- Routine 0xC959: figure plotter. Evidence: 0xC95E LD (HL),A
- Routine 0xC985: figure plotter. Evidence: 0xC9A1 LD (HL),A
- Routine 0xC0D3: screen copier. Evidence: 0xC0F5 LDI
- Routine 0xC15F: erase. Evidence: 0xC1CC LDI
- Routine 0xBC8A: scroller. Evidence: 0xBCBC LDD
- Routine 0xC04B: character printer. Evidence: 0xC062 LD (DE),A
- Routine 0x619A: attribute writer. Evidence: 0x619D LD (HL),B
- Routine 0x6E40: attribute writer. Evidence: 0x6E95 LD (HL),A
- Chosen: patch.restore-speed (28 MHz in the hooks, the caller's speed back); patch.preserve-r; patch.display-atomic-switch (scenery and sprites change in one border); patch.xor-overlay-keep-ula (only its first half: the shots drawn by XOR are left out and become sprites). Rejected: patch.layer2-scenery-ring (kept for the smooth redesign); optimise.pattern-cache.
- Design, a pass: the game runs as it is. (1) 0xBDC9 jumps to a stub that tells a figure from a piece of a base by area and picture address (8923 of 170,068 plots are pieces). A piece is drawn by the game as before; a figure is noted, not drawn, nothing goes on the restore list; out through 0xBF0F. (2) A piece drawn after a figure stands before it (a tank that comes out of its gate): the figure's dots under it are cleared from the pattern. (3) 0xCE67: at the first call the three lists are read, the second does nothing. (4) 0xC0E2 to 0xC126 is replaced: see Beam. (5) The time and R of the left-out work are given back: see Build.
- Default 1: met: players, enemies, rotors, explosions and all shots are hardware sprites with 4-bit patterns: at most 14 figures and 17 shots, 58 sprites in one picture. Two halves of 55 patterns and 18 fixed ones for the shots
- Default 1: not covered: 0xC94C is inside plotter 0xBDC9, no site of its own
- Default 2: met: the scrolling scenery, the bases with their gates and doors, the panel, texts and the coloured rows stay on the ULA
- Default 3: met: the game's own order; gates and doors in front of a figure by cutting its pattern
- Default 4: met: one fixed colour per kind, see Figure colours
- Default 5: met: figures stay on show in a pause and at an area's end as in the original
- Hide 0x6E40: the original keeps its figures +31 frames (recording): the fade goes over the 24 rows from the foot or from the top (R chooses), one row a frame, seven colours deep, and ends in black. The sprite window follows the last black row: its lower edge goes up by 8 lines a frame from the 6th frame on, or its upper edge down. The fade at an area's end comes 45 frames after the last picture (0x65E5), and the figures stay all that time.
- Hide 0x649E: the original keeps its figures +12 frames (forced): at game over COLUMNS go black from both sides to the middle, two a step (loop to 0x64D6; L and 31 is the right one's place): the window closes with them. 
- Hide 0x6480: the original keeps its figures +0 frames (recording): the screen is emptied; all sprites off
- See-through effect: yes: the shots were XOR and changed over the ground; they become solid dots with a black line. All other figures have masks and blank their body; solid stays; the NXC option `Original see-through`, off, has the game draw every figure and shot itself, with the tape's areas still in the build
- Player colour: game ink 0, bright 0: black lines on the one paper of the ground (yellow, cyan, red, green, white) at every pass of both recordings; the inside is that paper, from the game's own list of strips (0xB2D6), as in the original; the second player's jeep the same, by code (0xC70E)
- Player figure: frame 2001, 75,128-92,153: the helicopter seen from above, plotted from 0xC6A3 at the place 0xB296 / 0xB295 that the keys Q, A, P, ENTER move (pictures 0xC000 and 0xC0D0 of bank 0)
- Figure outline: shape: the two players have 1 pixel, up / down / left / right, dark white: a black figure is lost on rocks, decks and shadows without it. Explosions, dots with no line of their own, have 1 pixel of black. All others have a black line of their own in the art and a coloured inside and read well without: their outline dots are in the patterns, see-through; NXC option `Figure outlines` shows them in bright white
- Mask used: the game's own; its rim of paper outside the line is the outline's place; holes open as in the original. A rim is 8-connected in the masks, the outline 4-connected. Turrets go in by OR only on a bare pad: the original shows paper inside them, the sprite their colour; nothing is behind
- Figure colours: only colours the original shows (its panel and texts): both players black with the ground's colour inside, rotors black, shields, flash and own shots white, enemies' shots magenta, explosions red. Helicopter, gunship, sea mine, missiles, base gun, beam, pod, heads, walkers and the flyer of area 3 magenta (seen on every ground); second kind of helicopter white; car, boat, saucer, turrets and small tank dark red; tank, its gun and gun pits dark white; truck, hopper and ball red; darts and charges white. The values are KINDS in the engine, the addresses the profile's `pictures`
- Look moment 1: same place; the hero black with the ground inside and a dark white rim, whole on the wall, nothing left behind
- Look moment 2: same place; ball red, gunship magenta over the hut, each whole, nothing left behind
- Look moment 3: same place; white helicopter in front of the red explosion as in the original, hero whole, nothing left behind
- Look moment 4: same place; line of shots magenta, ball red, hero whole, nothing left behind
- Attribute squares: none needed: the scenery's rows change colour as whole rows (0xC000) with the ground, also in the middle of the picture; sprites no longer take that colour
- Items: weapons and shields come as the enemy jeep or ball: sprites, solid
- Paint names from the start: RECOLOUR (player, player2, player2_gun, rotor, explosion, flash, own_shot, enemy_shot, homing, gunship, helicopter, helicopter_2, hopper, car, boat, truck, tank, tank_gun, small_tank, saucer, sea_mine, missile, homing_missile, ball, pod, gun_pit, base_gun, base_turret, beam, charge, flyer, flyer_nose, head, round_turret, walker, big_walker, dart), COLOURS, colour_identity, scenery_map (area 0x75CE, distance 0xB214, tile map at 0xB2D8)
- NXC options: `Figure outlines`, `Original see-through` (built). Not built: rotors in every pass, steady pace
- New feature: areas 3 and 4 follow at once, no tape needed
- Clean scenery: possible: with the figures left out the view itself is clean, and 0x1820 further on it is clean at every moment but between the two calls of 0xCE67
- Smooth redesign: yes, a good one: upwards only, one line a pass, a new view about every 2.5 frames, 24 columns wide. 0xBC8A writes the one new line (24 bytes) of a pass; the other writers of the play area are the pieces of bases through 0xBDC9, 0xC0D3 and the fades. A Layer 2 ring with the scroll register needs that line and the pieces, not the copy (about 100,000 T of a median pass of 179,000): 50 pictures a second look possible. The paid time then goes and with it the pace: enemies move once a pass, so their steps must be split over more pictures. Nothing built.
- Reads its own picture: no: proved: with every figure and shot taken out of the buffer on 33,015 copies both recordings run on alike (all other memory compared at 7707 points). Hits go by boxes (0xC9CA), the jeep's ground by tile kinds (0xBF21)
- Random numbers: 0xCD78 LD A,R and 0xCD9D LD A,R turn an enemy's shot, 0xCE49 LD A,R its aim, 0x6E40 LD A,R the way of the fade; only the lowest bit of R is used. Instructions fetched by a plot, h rows drawn, sk cut at the top: mask 4 bytes 77 + 37 h, 3 bytes 81 + 30 h, 2 bytes 83 + 23 h, 1 byte 1361 (79 rows); OR 4 bytes 66 + 35 h (79 + 35 h with bit 7 of A), 2 bytes 338 (11 rows); cut at the foot 13 more, at the top 30 + 2 sk; out of view 27. The copy is 10,182.
- Rewritten by the game in its drawing code: 0xC1DC (jump of the restore loop, by width), 0xD5E2 (odd or even kinds), 0x6E66 (way of the fade), 0xE15F, 0xBC75, 0x7FDC. The hook sites 0xBDC9, 0xCE67, 0xC0E2, 0x6E40, 0x649E, 0x6480 and 0x6356 are never written.
- Beam: the game's copy lasts 95,654 to 105,774 T with memory waits, about a frame and a half, and starts anywhere in the frame: the original's pictures are torn. The hook at 0xC0E2 waits by the raster line (interrupts are off) for the first border after it when the copy would start before T 55,000 of the frame, else for the second, writes the sprites and copies the 192 x 24 bytes at 28 MHz ahead of the beam (first line shown 14,364 T later; a line takes the copy 75 T, the beam 228). Pay the time behind the copy, never at the plot (worst pass: 7122 T later).
- Blitter evaluation: CPU: a pass (2.5 frames) moves 4,608 bytes of picture in 192 blocks of 24 (75 T a line at 28 MHz, 228 T the beam) and 17.5 patterns of 128 bytes on average, 55 at most: below the crossover for blocks of 24; the patterns could go by DMA (saving about 2,300 T a pass that is waited out anyway: no gain)
- Pace plan: a pass has no clock but its own work, so the hooks pay back what they save at the end of the copy. Time of a plot with memory waits: mask 4 bytes 673 + 223.2 h, 3 bytes 696 + 181.4 h, 2 bytes 698 + 136.8 h, 1 byte about 8,040 (79 rows), OR 4 bytes 672 + 205.2 h with bit 7, 5409 without (24 rows), 2 bytes about 2,140 (11 rows). Figures, shots and putting back are 28 percent of a pass in the median, 44 at most. Pace minimum 0.96.
- Interrupts: IM 2, I = 0xB0, handler 0xB0B0; it plays music only when 0xB2AE is not 0, so in play nothing hangs on it. Interrupts are off in 0xBC8A, 0xBE3B to 0xBEF4, 0xC0E6 to 0xC12B and 0xC163 to 0xC1E7. On the menu and the table of scores the handler runs and pages bank 7: leave 7FFD alone there.
- Stack: 0xB0A4 down; plotter, copy, tile line and restore move SP and keep the game's in 0xB2CE and 0xB216; the hooks set their own.
- Hook memory: entries 0x5C00-0x5CC2 and 0x5B70-0x5BFB (bank 5; 0x5B00-0x5D09 is not used or written over all 82,903 frames of both recordings), the start-up tail at 0x5B00; code page 24 at slot 0, tables page 25 at slot 1 while a hook runs. ROM is not needed in play.
- Tape: areas 1 and 2 are in the file, areas 3 and 4 are two blocks on the tape (15,568 bytes to bank 4, 16,224 to bank 6); a new game after area 3 needs the blocks of 1 and 2 again. 0x6356 (called at 0x61C7 and 0x61D5) is replaced: it copies the pair asked for from Next pages, does the three small copies of 0x81A1 to 0x81C7 and sets 7FFD and 0x75D0 to 1. The "stop tape, press space" pages go, pages between areas stay. Without `--tape` areas 1 and 2 play and the game asks for its tape as before.
- Next pages: 24 code, 25 tables, 26 cut figures, 27 shots, 28-33 patterns (375 of 384), 40-47 tape blocks.
- Draws 0xBE91-0xBEA3, 0xBECF-0xBEE4: figures, sprite; pieces of the bases, stays.
- Draws 0xC951-0xC981, 0xC9A1-0xC9C4: shots, sprite.
- Draws 0xC1D2: scenery put back, erases (for the pieces of the bases only).
- Draws 0xBCBC-0xBD0C: new scenery line, stays.
- Draws 0xC0F5-0xC123: the buffer to the screen, replaced by the fast copy.
- Draws 0xC048: colours of the rows, stays.
- Draws 0xC062-0xC07E, 0xC09B-0xC0CA: texts and digits, on the panel and on pages, stays.
- Draws 0xCAA8-0xCAB3: seen by the fact page only behind a turned decision, not in either recording; stays.
- Draws 0xF704-0xF705, 0xF734-0xF744: colours of the text page at the ending (bank 0, 0xF6F8), stays.
- Draws 0x5D8C-0x5D8D, 0x5EE1-0x5EE3, 0x5F25: colours that move on the menu and the table of scores, stays.
- Draws 0x619D-0x61A2, 0x62C5-0x62C6, 0x6332: colours of pages and of a new area, stays.
- Draws 0x6486-0x648A, 0x64CB-0x64CD, 0x6E95: screen emptied, closing rows, fade, erases (see Hide).
- Draws 0x6531: buffer emptied, stays.
- Draws 0x6DCE, 0x6DEC: panel picture and its colours, stays.
- Draws 0x757D-0x7589, 0x75AA-0x75C8: pictures moved by two dots with the black screen as a work place at an area's start, stays.
- Event first start: the start state stands at the "press space" page of area 1; figures from the first copy in play on.
- Event menu: 0x5D0A, no figure. Forced 37 times.
- Event room change: none, the ground scrolls.
- Event lost life: 0xC2C6 for the second player, 0x6DFC for the first: explosion, then the figure blinks (drawn on four counts of every eight of 0x75E3 or 0x75E4) while it cannot be hit. Forced 382 times for the second player.
- Event game over: 0x649E, forced 51 times.
- Event second game: 0x5DFC, forced 17 times; with the blocks of areas 1 and 2 wanted again after area 3.
- Event pause: H (0x65B3): the picture and the figures stay, H goes on. CAPS SHIFT with SPACE leaves the game (0x6568). Both forced.
- Event box: none.
- Event pick-up: weapon (0xB27F, 0xB280: single, double, triple shot) and shield (0x75E5, 0x75E6: picture 0xD7F0 or 0xD8B0 of bank 0 over the figure on every second pair of passes). All forced.
- Event level end: 0xE0FF sets state 2, then 0x65E5: 45 frames with the last picture, fade, page "AREA n READY!", new area. Three in the recordings.
- Event ending: 0x6608, text pages, then the table of scores; in the second recording.
- Replay proof: 33013 pictures, 170068 figures, 97256 shots, 0 unexplained dots (82903 frames: two whole recordings, areas 1 to 4 to the ending; buffer and screen compared, 18241 play frames on show too); changes C 33013 (every one the game's own copy of the buffer), 719 of them with memory waits: early E 0, late L 0 by two frames or more of 138048 lines (one frame before on 14171, one after on 15050); scenes forced: 141173 pictures, 0 unexplained (198 random plays from 32 places in all four areas, one and two players, 51 times game over); all figures and shots taken out of both recordings change nothing else
- Not reached: none known: all four areas, every boss and the ending are in the two recordings, two players and the rest in forced play.
- Not understood: none.
- Design asks: effects, outlines, colour none
- Controls: menu 1 to 4 chooses keys or two Sinclair sticks for each player (Q up, A down, P and ENTER to the sides, SPACE fire), H and J switch helicopter and jeep on and off: kept.
- Pace start: 1200-1220:SPACE
- Pace keys: SPACE
- Pace pass: 0xC0D3
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 7 figure(s), never read at any moment (first frame 1821 (build frame 1894) (original at interrupt phase +4999 T) at (59, 119): the edge's colour also goes on inside at 56 % of the places); the outline of 1 black figure(s) beside outlined ones (first frame 1821 (build frame 1894) (original at interrupt phase +4999 T) at (58, 114)): a black outline would look the same: look; h not judged: the gaps of 1 of 10 figure(s), never told from the scenery in the sprite's place and pose (first frame 1521 (build frame 1557) at (95, 95)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build
- Figures: noted at 0xBDC9 and not drawn; the image comes from a table by area and address, made at the build: 398 places are 115 images (the dot places inside a byte fall together), 375 patterns of 16 x 16. Bank 3's pictures of an area are made by the game's own routine 0x6EFF in a simulator at the build: byte for byte the ones in play, all four areas.
- Margin: every image is cut to the drawing with 1 dot more on each side. Cost against the byte boxes: 17.5 pieces a pass for 18.1 on average, 51 for 44 at most; no figure is left out (V_DROP 0).
- Painting: entries 1 line, 2 / 4 / 5 / 6 inside by kind, 3 outline; 7 to 15 are free in every palette. No outline is see-through dots in the patterns, not another code. The only entry written while the game runs is 2 of palettes 0 and 1 (the ground inside the players); its switch is the palette's byte in GROUND2, which a paint file that sets that entry turns off. `recolour` changes the pattern pages, the palette and that byte, no code; an empty map gives the build byte for byte.
- Pieces of bases (kind list: gates, doors, walls) are drawn by the game; the dots of figures noted before them go from a copy of their patterns (page 26). A picture the table does not know is treated the same way: the original's look, never a hole.
- Stray byte: when a figure is cut at the foot, the plotter writes its rows to IX - 5 with the picture's bank paged in; for callers with IX = 0xD5F8 that is a byte of a picture (0xD5F3: one line of the truck). The hook does the same write; the sprite keeps the clean picture.
- Time: what a plot, its ground, the shots and the copy would take is added up in units of 4 T and waited out behind the copy, by lines. R leaves every hook as the original leaves it, on every path.

## Lessons
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: a copy longer than a frame] worked: a copy longer than a frame that waits for nothing can be replaced by a fast one in the next border; the figures' own time, paid behind the copy and not at the plot, is what makes room for the wait
- [kb lesson.r-delta-per-path-of-the-original: rows count too] worked: a plotter's R count is a straight line in the rows for each width; where the game uses only the lowest bit of R, the parity is what must be right
- [local: this game draws some figures by OR only] failed: the check took only their lines as the figure's cover and called the turrets' coloured inside stray; a full replay found it, a made case holds it
- [local: this game's archive folder held a second recording] worked: it held the areas the first one stops before (same tape blocks); look for one before calling an area not reached
- [local: this game's own end-of-game effect] failed: the design took the closing at game over for rows; it is columns. Two pictures of it show that
- [local: this game's plotter writes back through IX] failed: the design's write at IX - 5 left out the bank: with the caller's bank it would have changed game code
- [kb lesson.make-area-pictures-at-the-build: new] worked: run the game's own picture maker at the build and store painted 4-bit patterns: the hook only copies, every dot can take any colour
- [local: this engine dropped the paper rim] failed: with the rim it dropped one-dot holes shut in by lines; scenery showed there; now tested
- [kb lesson.r-delta-per-path-of-the-original: rows count too] failed: one R constant a row for putting the ground back was off by 4 to 19 on figures at the end of the ring, where the original's loop takes a longer path; the replay found it at frame 310

## Friction
- reuse: [none: survey stage, only toolkit commands were used]
- retries: [none: no toolkit mistake]
- environment: [none: no git, harness or network workaround]
- hand-rolled: [deferred Open: reconsider when tools/mkrecord.py is next changed] the SPEC has no field for a tape set and a rerun drops one put in by hand: a wrapper added it.
- scratch: [local: throwaway probes] key census and screen dumps, dropped.

## Open
- tools/mkrecord.py: a tape set in the SPEC.

## Technique use
- patch.restore-speed: used
- patch.preserve-r: used
- patch.display-atomic-switch: helped
- patch.xor-overlay-keep-ula: used, first half only

## Lesson use
- [none: no shared lesson was opened at the survey stage]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: figures and shots as sprites from the one plotter and the three shot lists, fast copy with the sprites in one border, areas 3 and 4 from the tape's blocks).
- 2026-12-26 stages B1 and B2 (build and verifier; painted 4-bit patterns with a margin in place of pictures made at run time; players black with a dark white outline).
