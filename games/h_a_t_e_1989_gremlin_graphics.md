# H.A.T.E. (48K, isometric scrolling shooter)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B1 and B2 passed, 1.0 (beta) 2026-12-27. Next: a check on a board; B3 is optional. Inputs: H.A.T.E. (1989)(Gremlin Graphics)[aka Hostile All Terrain Encounter].z80 sha256 235f75c13576, h_a_t_e.rzx sha256 094917d52c34. Built 2026-12-26; "Built" below says where the build differs from the plan.

## Snapshot and start (0b)
48K; PC 61977 (0xF219); IM 2, DI, I = 0xFE; border 0. Start-up tail at 0x6500 (128 bytes: the list of a pass's records, written anew by every pass before it is read, not read before the first). NOT 0x7B5A, the first plan: that is the picture of his bomb, unused in the survey's part of the recording. 0x5B00-0x5BFF kept (the game reads 244 bytes there).
- Recording proof: 143/150 chunks of H.A.T.E. (1989)(Gremlin Graphics)[aka Hostile All Terrain Encounter].z80 in the recording's start RAM (95%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures yes (seen in preview.png: player vehicle, flying enemies, turrets, shots). GATE: CHECK - 2 CALL site(s) to these routines, in code that ran, were never reached (both are calls to the text printer, menu code D08B-D0B0; no figure plotter is open).
- Colour clash: slight (0.2% of frames); the play area is one ink and paper, so the gain is figure colour and smoothness, not clash removal.
- Person's recording proved: 143/150 chunks. The run snapshot sits in the menu loop (0xF1FE on); the recording starts from its own snapshot (8927 RAM bytes differ).
- Open call 53404 -> 60951 (0xD09C -> 0xEE17): none. the survey reads character printer from a code signature (read the code), 168072 pixel / 21009 attribute bytes; machine search: 607688 frames explored from 5 start(s) (the snapshot; h_a_t_e.rzx frame 13499; h_a_t_e.rzx frame 14699; h_a_t_e.rzx frame 14974; h_a_t_e.rzx frame 14999); nearest code run: 5 bytes away at 53399 (0xD097); prompts answered: 102. Disposition: fallback: reached in forced play at A1: text only (ABORT, GAME OVER), stays on the ULA in front of the figures
- Open call 53416 -> 60951 (0xD0A8 -> 0xEE17): none. the survey reads character printer from a code signature (read the code), 168072 pixel / 21009 attribute bytes; machine search: 607688 frames explored from 5 start(s) (the snapshot; h_a_t_e.rzx frame 13499; h_a_t_e.rzx frame 14699; h_a_t_e.rzx frame 14974; h_a_t_e.rzx frame 14999); nearest code run: 17 bytes away at 53399 (0xD097); prompts answered: 102. Disposition: fallback: reached in forced play at A1: text only (ABORT, GAME OVER), stays on the ULA in front of the figures
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD35E copies the back buffer to the screen (SP list at 0xD5B2, 16 lines per POP, buffer page from 0xC32E/0xC32F); about one pass per 3.5 frames; it writes 98% of pixel bytes.
- observed: main loop around 0xD070-0xD082: CALL 0xE68C, 0xE15C, ..., 0xEFA5, 0xD9D6, 0xDDE7, 0xD35E, 0xF2C0. No frame wait seen; interrupts mostly off (175 accepted in 15411 frames), IM 2 handler is EI/RET at 0x9F68.
- observed (read in code): 0xD9D6 calls 0xEA38 (walks the list at 0xC99E, IX records), then walks map objects at 0x6500 and builds lists at 0xFE64 and 0xFF00; 0xDDE7 walks 0xFE64 (type, E, BC = data) and draws by type: below 4 at 0xDE08, 4-10 at 0xDF0F, 11 up at 0xE008 (AND (HL) into the buffer: masked blit), then 0xEAE3 walks 0xFF00.
- observed: actor table 0xC000, 16-byte records, 11 entries set up at 0xCF82, 0xFF ends it. 0xDDC9 puts saved ground back (LDIR at 0xDDD3; no code is written there), buffer at 0x8000-0xBFFF.
- observed: text printer 0xEE17 (score, menu) and 0xEE87.
- observed: menu 1 keyboard, 2 Sinclair, 3 Kempston, 6 start game (0xF1FE-0xF26D). Tested in the simulator from the snapshot: key 6 alone reaches play (152 passes in 600 frames), screen shows the player vehicle low left.
- observed (read in code): keyboard control 0xE715-0xE753 builds flags at 0xC290 from rows Q, A, ENTER/L block and the bottom row; Sinclair 0xE756, Kempston 0xE773. P pauses (0xD0BA on): holding P in a dry run stops the passes.
- observed at A1: the player is the record 0xC000 (type 0 plane, type 1 tank); keyboard Q, A up and down, K, L to the sides, bottom row fire.
- observed at A1: figures and ground are apart: 0xDD16 notes a figure, 0xEAE3 draws it; kinds are told by picture address, own and enemies' shots by record.
- Pace start: 50-60:1; 100-110:6
- Pace keys: Q
- Pace pass: 0xD082

## Patch plan (STANDARD 4-5)
- First questions: clash: none in the strict sense, but all is black lines on one paper colour a level (yellow, cyan, green, magenta): vehicles, enemies, shots and ground run together, and own and enemies' shots are the same picture. Telling them apart is the gain. BASIC: no. Edition: Gremlin 1989, 48K (143 of 150 pieces of the file in the recording's start). In play: yes, levels 1 to 30.
- Nearest finished game: alien_highway (same makers, slanted road, figures as sprites changed against the game's own screen copy). Different here: the picture is made in a ring and the ground under figures is saved and put back, so the figures need only be left out.
- Structure (read in code, proved by the replay): one pass is 0xD070 to 0xD0C0: 0xE68C keys and player, 0xE15C all other figures and hits by boxes, 0xEFA5 figures in view sorted by height and place, 0xD9D6 the lists, 0xDDE7 shadows then figures, 0xD35E the ring to the screen, ground put back, one step of scrolling, 0xF2C0 sound. No wait: a pass lasts as long as its work, 2.4 to 9 frames, median 4.8.
- The ring: 0x8000-0xBFFF. Column c (0 to 31, x = 8 x c) lies at page 0x80 or ((0xC32E) + 2c) and 0x3F, in the half (0xC32F) = 0 or 0x80 of the page, 128 lines counted UPWARDS; line e of column c is screen line 227 - 4c - e. The table 0xD5B2 (screen addresses, 0x0800 = not shown) leaves out logo and panel: shown are 3792 bytes, a slanted window (map in slots.txt; its edges go in steps of 4 lines).
- The figure table: every figure in view passes 0xDD16 once, from the back to the front. In: IX record; D column + 4 (after clipping at the sides, 4 to 35); E (0xC32F) + lowest line; A rows (21, 17 or 13); B columns drawn (1 to 4); HL picture, already moved on by the columns cut at the left. So x = 8 x (D - 4), and column k of the figure (0 to B - 1) has its lowest line at screen line 227 - 4 x (D - 4) - (E - (0xC32F)), the same for all columns.
- Picture data: column by column from the left, each column from the lowest line up, pairs mask, ink (new = old AND mask OR ink). A set dot is the level's paper colour, mask 0 with ink 0 is a black line. Four pictures for the dot places 0, 2, 4, 6 stand one after the other (0xA8, 0x66 or 0x34 bytes on for each); dome, cube, mine and tank tracks differ in them, so keep all four.
- Records: 0xC000, 16 bytes each, 0xFF ends: 0xC000 player, 0xC010-0xC050 his shots and bombs, 0xC060-0xC090 the row of captured cells and loose cells, 0xC0A0 the other vehicle waiting at a pad, 0xC0B0-0xC1A0 what stands on the map, 0xC1B0-0xC200 moving enemies, 0xC210-0xC250 enemies' shots, 0xC260 the third vehicle on the pad or a shot. +0 bits 0 to 3 type, bit 5 explosion, bit 7 free; +1, +2 distance, +3 side, +4 height, +8 picture.
- Routine 0xEAE3: figure plotter. Evidence: 0xEB16 LD (DE),A
- Routine 0xEA38: figure plotter. Evidence: 0xEAAD LD (DE),A
- Routine 0xDDE7: back buffer writer. Evidence: 0xDFC5 LD (HL),A
- Routine 0xE008: back buffer writer. Evidence: 0xE03D LD (DE),A
- Routine 0xDDC9: erase. Evidence: 0xDDD3 LDIR
- Routine 0xD3F9: scroller. Evidence: 0xD431 LDIR
- Routine 0xD35E: screen copier. Evidence: 0xD37A LD (HL),A
- Routine 0xEE17: character printer. Evidence: 0xEE69 LD (DE),A
- Routine 0xEEA4: character printer. Evidence: 0xEEB9 LD (DE),A
- Routine 0xD338: attribute writer. Evidence: 0xD351 LD (HL),B
- Chosen: patch.restore-speed (28 MHz in the hooks, the caller's speed back); patch.display-atomic-switch (scenery and sprites change in one border). Rejected: patch.preserve-r (the game never reads R); patch.layer2-scenery-ring (kept for the smooth redesign); patch.xor-overlay-keep-ula (nothing is drawn by XOR); optimise.pattern-cache (at most 28 new pieces of 16 x 16 in a pass, made from memory).
- Design, a pass: the game runs as it is. (1) 0xDD16 jumps to a stub: it notes the figure (picture, x, line, columns, rows, colour by kind), gives every register back and lets the game note it and save its ground. A second stub at 0xEAFF, where the drawer 0xEAE3 has read a figure, goes to the next one when the picture is known: the ring holds ground and shadows only, and what 0xDD9F puts back changes nothing. (2) 0xD35E to 0xD3F1 is replaced: patterns for the noted figures go to the half of the pattern memory not on show, then the fast copy and the sprite list in one border, see Beam; go on at 0xD3F2 with (0xC331) = SP, or at 0xD3F6 with SP kept. (3) The drawing's time is waited out behind the copy.
- Cutting: the sprites must not lie on logo, panel or on letters. Keep a mask of 32 columns by 48 half rows (from the table 0xD5B2 once); a figure that touches a closed place gets a pattern of its own without those dots (at most 4 in a picture, 7030 of 188,355). At 0xD0A5 (GAME OVER, columns 10 to 22, rows 9 to 11) and at 0xF1AA (menu: columns 10 to 22, rows 8 to 14; names: from column 0, rows 18 to 22) close the places of the letters too, make the patterns once more and leave the sprites on; the next copy opens them again. Hook 0xEE64 for that: (0xEE13) is the letter's place, it is reached once a letter.
- Default 1: met: vehicles, enemies, cells, shots, bombs and explosions are hardware sprites with 4-bit patterns, with room for one dot of outline on every side: at most 22 figures and 54 patterns in one picture of the recording (43 without that room; the mean 17.5 against 14.0), two halves of 64 patterns
- Default 2: met: landscape, shadows, pits, pads and gun places on the ground, logo, panel and texts stay on the ULA
- Default 3: met: the game's own order from back to front is the sprite order; no ground stands in front of a figure in this game
- Default 4: met: one fixed colour per kind, see Figure colours
- Default 5: not covered: figures stay exactly as long as the original shows them
- Hide: none: the game never empties the play area; pause, game over, menu and the start of a new game keep the last picture with its figures until the next copy at 0xD35E (forced 17, 82, 88 and 65 times).
- See-through effect: no: every figure has a mask and blanks its body; the shadows darken the ground and stay there
- Player colour: dark white: the original gives him none: measured over all 21,151 pictures of the recording, his body is the ink of the level (6 in 6367 pictures, 5 in 6336, bright 4 in 4224, bright 3 in 4224; paper 0), the same as the ground he is over; his lines are black. Dark white reads on all grounds; bright white stays for his shots. Half of plane and tank is black line (52, 51 percent), half ground colour: neither black nor white, so the black lines stay and what they enclose is dark white. That black line is the outline; a dark white one outside it is the NXC option.
- Player figure: frame 909, 51,124-71,139: the plane (record 0xC000), which the recorded stick moves up, down and to the sides; the tank after a pad is the same record
- Figure outline: shape: 1 pixel, up / down / left / right, black: the art has this line itself and it is kept; where a coloured dot stands at the edge without one (cells, shots) the line is added. The corners are left out
- Mask used: the game's own: mask 0 is body, a dot outside stays open as in the original
- Figure colours: the original gives no figure a colour of its own (black lines in the level's ink), so all are dark white, his shots bright white (they share the enemies' picture, told by record 0xC210 and up). No colour the original never shows; the paint file can colour each kind.
- Attribute squares: none needed: one colour a level, painted by 0xD338 at the change of landscape; sprites no longer take it
- Items: cells to pick up are figures, dark white
- Paint names: RECOLOUR, COLOURS, colour_identity, scenery_map. Every kind has a palette row of its own: dot 1 body, 2 the drawing's lines, 3 outline, 4 to 15 free: 12 colours a kind for painting. No hook writes a colour, none is reserved for run time. Painted dots, outline (none, open edges, all round) and colours are data: `recolour()` on the finished .nex changes patterns and palette only, never code, places or the number of sprites; `auto` proves it with a painted plane, a dome with another outline and a tank with none.
- NXC options built: "Figure outlines" (off: a 1-pixel dark white line all round, outside the black one; other patterns and palette, the same code and speed) and the original look (the game's own bytes at the four hooks)
- New feature: No tearing: ground and figures change together
- Clean scenery: possible: the ring at 0xEAE3 is ground and shadows, at 0xD9D9 the ground alone
- Smooth redesign: yes: one direction only, two dots to the side and one line down a pass, a pass every 4.8 frames (10 pictures a second). The ground could be a Layer 2 ring moved by the scroll registers with only the new slanted strip written (0xD51D), under a window cut to the slanted shape, and figures as sprites; the ring copy (103,000 T) and the shifting (0xD41C to 0xD5B1) then go. Writers of the play area: 0xD3F9 to 0xD5B1, 0xEA38, the shadows 0xDDE7, letters. All look possible; nothing built.
- Reads its own picture: no: proved: with all 188,355 figures left out of the ring the recording runs on alike (all other memory compared at 4980 points). Hits go by boxes (0xE59C to 0xE65C), the ground by the heights at 0x5FF6
- Random numbers: no LD A,R in the game (none ran, none found in code that ran). Its own generator 0xEA19 (seed 0xEA36) goes on by calls and by the turns of the menu loop 0xF20B, not by time
- Rewritten by the game in its code: only numbers in the hit test (0xE5DD, 0xE5E9, 0xE60F, 0xE61B, 0xE641, 0xE64D). The hook sites 0xDD16, 0xD35E, 0xEE64, 0xD0A5 and 0xF1AA are never written.
- Beam: the original's copy lasts 102,703 to 103,653 T with memory waits, column by column, starts anywhere in the frame, so nearly every picture of the original is torn. The hook sends the patterns, then waits for lines 192 to 238 (50 Hz) and changes sprites and ring in that border, by the line register (no interrupt can come). Checked from every tenth line with the most figures, at 8 and 6.4 times the speed: starts and ends in the border.
- Blitter evaluation: CPU: 128 bytes a pattern, 17.5 patterns (2,240 bytes) a pass in the mean and 6,912 at most, in blocks of 128, sent while the hook waits anyway: below the crossover; the picture (3,792 bytes a pass) goes in runs of 8 bytes to 8 pages: no block copy.
- Pace plan: a pass has no clock but its own work, so the hooks pay back what they save, at the end of the copy. All of it lies in memory without waits, so it is a table. Saving and putting back stay the game's own; drawing one figure in T: 21 rows: 1 to 4 columns 1,210, 2,270, 3,320, 4,380; 17 rows: 1,030, 1,900, 2,770; 13 rows: 870, 1,560, 2,250. Pace minimum 0.96.
- Interrupts: off in play (DI at 0xCF32), none was taken in the whole recording from the menu on. The loader's IM 2, I = 0xFE stands: vector 0xFEFF, jump at 0xFDFD; leave those bytes alone.
- Stack: 0xFFF5 to 0xFFFF, 11 bytes deep at frame ends: the hooks set their own.
- Hook memory: one Next page at slot 1 (24: code, lists, tables), nothing in the game's own memory but four jumps. The game needs no ROM from the menu on.
- Free over the whole recording: 0xFD56-0xFDFC, 0xFE00-0xFE63, 0xFF85-0xFFF4 (not used by the build). 0x6308-0x6367, named free by the plan, holds the letters of GAME OVER.
- Next pages: 24 hooks, 25 directory and palette, 26 window, 27 patterns with letters in them, 28 to 30 patterns.
- Draws 0xEB16-0xEB34, 0xEB4C-0xEB6A, 0xEB82-0xEB99: figures, sprite.
- Draws 0xEAAD-0xEAD2: gun places and marks on the ground, stays.
- Draws 0xDEE8-0xDEFE, 0xDFC5-0xDFF7, 0xE03D-0xE04C: shadows, stays.
- Draws 0xDDD3: ground put back, erases (for the shadows only).
- Draws 0xD42A-0xD44B, 0xD46A-0xD46F, 0xD486-0xD499, 0xD536-0xD544, 0xD564-0xD572, 0xD58F-0xD5AF: new strip of landscape and its shifted copies, stays.
- Draws 0xD37A-0xD3E3: the ring to the screen, replaced by the fast copy.
- Draws 0xEE69-0xEE73, 0xEEB9: letters and digits, stays.
- Draws 0xD008, 0xD1CD-0xD1D9, 0xD351: colours of panel and level, stays.
- Draws 0xF1FE, 0xF247, 0xF27C: colours of the menu lines, stays.
- Event first start: loading picture, then the menu 0xF1AA; figures from the first copy of a game on.
- Event menu: 0xF1AA over the last picture. Forced 88 times.
- Event room change: none, the ground scrolls; a new landscape (0xD4CF) and a level's end (0xD151) come in play.
- Event lost life: 0xCFF6: explosion, wait, the same landscape from its start; the old picture stays until the first new copy. Forced 605 times.
- Event game over: 0xD0A5. Forced 82 times.
- Event second game: 0xCF36, forced 65 times.
- Event pause: P (0xD0C3), ENTER goes on: the picture stays. Forced 17 times. U with G leaves the game (0xD099): 36 times.
- Event box: GAME OVER and the menu lie over the picture, see Cutting.
- Event pick-up: cells join the row behind the vehicle (0xC060-0xC090): figures all the time.
- Event level end: AUTO: the vehicle drives itself to the pad and changes with the one that waits there. 29 times in the recording.
- Event ending: none: after the tenth landscape the list 0xCF04 starts again (0xD4E0), seen at levels 11 and 21.
- Event demonstration: key 5 or a long wait at the menu: 25 times.
- Replay proof: 21152 pictures, 188355 figures, 0 unexplained dots (99606 frames: the whole recording, levels 1 to 30, that is all ten landscapes three times; ring and screen both compared, and 68003 play frames on show compared too); changes C 21151 (every one the game's own copy of the ring), 664 of them with memory waits: early E 0, late L 0 by two frames or more of 149970 places of figures (the whole new picture stands one frame after the original's place on 39973 and one frame before it on 21598; of the scenery 159 of 2517888 places are two frames off, at the upper right and lower left end of the picture; planned times, nothing built); scenes forced: 127669 pictures, 0 unexplained (281 plays from 97 places in all ten landscapes, four kinds of control, 605 lost vehicles, 82 times game over, 17 pauses, 36 quits, 88 menus, 25 demonstrations, 65 new games; 57399 frames with letters in front of the figures); all figures taken out of the whole recording change nothing else
- Not reached: five ways of the hit test (0xEC53, 0xEC6C, 0xEC73, 0xEDA1, 0xEDFB): they set explosion or free marks as the others do, no drawing of their own.
- Not understood: none.
- Built: (1) the figure hook notes picture, place and side and hands on to the game; the drawer's hook skips the drawing. (2) The copy hook as in Beam; it then waits out the original's copy (7,210 sixteenths of a line, 10 lines less than the bare copy: the emulator measured a pass 0.9 percent too long) and the table of Pace plan less the hooks' own 41 a figure. (3) Letters: hook 0xEE64 alone: each letter over a figure takes its 8 x 8 dots out of the patterns on show; 0xD0A5 and 0xF1AA need no hook. (4) Patterns are made when the .nex is built, from the game's own pictures; only pieces at the window's edge are cut at run time. (5) A picture the build does not know is left to the game to draw.
- Design asks: effects, outlines, colour none
- Controls: menu 1 to 4 keyboard, Sinclair, Kempston, Protek; 5 demonstration, 6 start: kept.
- Pace start: 50-60:1; 100-110:6
- Pace keys: Q
- Pace pass: 0xD082
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9926 (simulator; emulator 0.9996) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline's shape: no figure shows it clearly (frame 411 (build frame 413): a line with corners that the original has too: drawn by the game, or its mask's surround (then up, down, left, right only)); whether the single-colour sprites have their outline (no figure shows it clearly); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 509, (63, 63): look there); h not judged: the gaps of 2 of 3 figure(s), never told from the scenery in the sprite's place and pose (first frame 411 (build frame 413) at (248, 20)); 4 moments, pace 0.99 (simulator; emulator 0.9996); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 0.9996); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Visible colour: method: every dot of the sprite layer against the original's figures after every pass, and the 8 x 8 cells a figure is seen in keep the level's colour; cells checked 854,817; still a figure colour 0; original 0 (the game never writes a colour for a figure).
- Recording, all 99,606 frames: 21,151 passes on the original and on the hooks from the same state: all registers but R (never read), memory, ground and shadows on the screen equal; 188,354 figures, 23,608,141 figure dots, 126,906 letters, no difference. Fourteen bytes of the ring in all differ from the original's: a figure over the ring's foot comes out at the first lines of the other half, which is not on show; the test takes it only at a place the game's own list reaches (`foot`).
- Unit cases against the game's own list maker and plotter: every picture at places all over the window and at its edges, at four speeds; letters in front; the copy against the beam from every tenth line at two hook speeds; the time of a pass; more figures than sprites; an unknown picture; a painted build. 9 of 9 planted faults caught.
- Pace: emulator 0.9996 to 1.0002 of the original's time, simulator 0.9926; the game state equal at every update.
- Emulator pictures (JNext, OverSpec), original beside build, same keys: same ground, shadows and places; every figure dark white with the game's black lines, his own shots bright white. Options: the original look is the original's picture; the outline is one dot all round. A painted plane in four colours with a magenta outline shows on the same build without assembling.
- Look moment 1: the vehicle in the air and two jets over the first landscape, dark white with the game's black lines, same places as the original
- Look moment 2: the vehicle low in the trench flying by itself, whole, the ground beside it clean
- Look moment 3: two jets at the upper right, whole, black lines kept, nothing left behind them
- Look moment 4: the vehicle in the air beside a jet, both whole, same places as the original

## Lessons
- [local: sprites leave room for an outline from the start] worked: one dot of room on every side cost 11 patterns in the fullest picture (54 of 64) and made outline and painting pure data.
- [local: the design's list of free memory] failed: the start-up tail was planned on the bomb's picture (0x7B5A) because the survey had seen only part of the recording; found at B1 when every picture address was listed. Check a tail against the picture tables and forced play, not against one survey.
- [local: unit cases against the game's own plotter] worked: giving the same figure to the original's own list maker and drawer and to the build found every place and cut at once, 100 cases in seconds, without a recording.
- [local: menu key facts are specific to this game, recorded under Observations] worked: reading the menu loop's IN rows gave the start key 6 at once; holding P as the pace key paused the game, so Q is the pace key. The menu stands on Sinclair: without 1 before the 6 no letter key steers, and every early run went on without a pilot; seen only when a run with keys gave the picture of the run without.
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: leaving the game's figure list empty (no note, no save) left ring, saved ground, list and registers different at every pass, and no figure buffer can declare that here (the loader runs from the ring, the list holds addresses). Worked: the game notes and saves as ever, only the drawing is skipped, and the pass is taken behind the put-back: memory and registers equal.
- [local: this game's own and enemy shots share one picture] worked: two kinds with the same picture (own and enemies' shots) are told apart by the record that the list was filled from, so note the record, not only the picture
- [local: this game prints its menu over a standing picture] failed: letters printed over a standing picture first counted as unexplained: menu and game over lie in front of the figures and the sprites must be cut there.

## Open
- Shared lesson cards: the lesson on keeping list, notes and saves while only the drawing is skipped goes in when they are next extended.

## Friction
- reuse: [none: no toolkit part was rebuilt]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [local: one screen pair compared by hand] hookdiff reports ghosts the machine does not show; settled with a sprites-off run in an emulator
- scratch: [none: throwaway picture scripts, dropped]

## Technique use
- patch.restore-speed: used: 28 MHz inside the hooks only
- patch.display-atomic-switch: used: patterns, then sprites and ground in one border
- patch.pace-limiter: used: the time saved is waited out behind the copy

## Lesson use
- [none: no shared lesson changed the design; the one learnt here is in Lessons]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: every figure noted at one place and shown as a sprite, ground and shadows left to the game, fast copy and sprites in one border).
- 2026-12-26 stages B1 and B2 (hooks, engine, verifier; colour measured, room for outlines, painting as data; the drawing hooked instead of the list).
