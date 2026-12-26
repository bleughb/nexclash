# H.A.T.E. (48K, isometric scrolling shooter)

## Next session
Stage: B1 (build). A1 (the design) passed 2026-12-24. Inputs: H.A.T.E. (1989)(Gremlin Graphics)[aka Hostile All Terrain Encounter].z80 sha256 235f75c13576, h_a_t_e.rzx sha256 094917d52c34, 15411 frames surveyed. Start with the patch plan below: 0xDD16 (every figure goes through it) and the screen copy 0xD35E first.

## Snapshot and start (0b)
48K; PC 61977 (0xF219); IM 2, DI, I = 0xFE; up to 4 bytes below the interrupted SP; border 0. Plain: H.A.T.E. (1989)(Gremlin Graphics)[aka Hostile All Terrain Encounter].nex: tail at 0x7B5A (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (244 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 143/150 chunks of H.A.T.E. (1989)(Gremlin Graphics)[aka Hostile All Terrain Encounter].z80 in the recording's start RAM (95%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures yes (seen in preview.png: player vehicle, flying enemies, turrets, shots). GATE: CHECK - 2 CALL site(s) to these routines, in code that ran, were never reached (both are calls to the text printer, menu code D08B-D0B0; no figure plotter is open).
- Colour clash: slight (0.2% of frames); the play area is one ink and paper, so the gain is figure colour and smoothness, not clash removal.
- Person's recording proved: 143/150 chunks. The run snapshot sits in the menu loop (0xF1FE on); the recording starts from its own snapshot (8927 RAM bytes differ).
- Open call 53404 -> 60951 (0xD09C -> 0xEE17): none. the survey reads character printer from a code signature (read the code), 168072 pixel / 21009 attribute bytes; machine search: 607688 frames explored from 5 start(s) (the snapshot; h_a_t_e.rzx frame 13499; h_a_t_e.rzx frame 14699; h_a_t_e.rzx frame 14974; h_a_t_e.rzx frame 14999); nearest code run: 5 bytes away at 53399 (0xD097); prompts answered: 102. Disposition: reached in forced play at A1: text only (ABORT, GAME OVER), stays on the ULA in front of the figures
- Open call 53416 -> 60951 (0xD0A8 -> 0xEE17): none. the survey reads character printer from a code signature (read the code), 168072 pixel / 21009 attribute bytes; machine search: 607688 frames explored from 5 start(s) (the snapshot; h_a_t_e.rzx frame 13499; h_a_t_e.rzx frame 14699; h_a_t_e.rzx frame 14974; h_a_t_e.rzx frame 14999); nearest code run: 17 bytes away at 53399 (0xD097); prompts answered: 102. Disposition: reached in forced play at A1: text only (ABORT, GAME OVER), stays on the ULA in front of the figures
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
- Pace start: 6
- Pace keys: Q
- Pace pass: 0xD35E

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
- Design, a pass: the game runs as it is. (1) 0xDD16 jumps to a stub: it notes the figure (picture, x, line, columns, rows, colour by kind) and goes on at 0xDB9E as the game does. It writes nothing to 0xFF00 and saves no ground. So 0xFF00 stays 0xFF, 0xEAE3 returns at once, and 0xDD9F puts nothing back: the ring holds ground and shadows only. (2) 0xD35E to 0xD3F1 is replaced: patterns for the noted figures go to the half of the pattern memory not on show, then the fast copy and the sprite list in one border, see Beam; go on at 0xD3F2 with (0xC331) = SP, or at 0xD3F6 with SP kept. (3) What was saved is waited out behind the copy.
- Cutting: the sprites must not lie on logo, panel or on letters. Keep a mask of 32 columns by 48 half rows (from the table 0xD5B2 once); a figure that touches a closed place gets a pattern of its own without those dots (at most 4 in a picture, 7030 of 188,355). At 0xD0A5 (GAME OVER, columns 10 to 22, rows 9 to 11) and at 0xF1AA (menu: columns 10 to 22, rows 8 to 14; names: from column 0, rows 18 to 22) close the places of the letters too, make the patterns once more and leave the sprites on; the next copy opens them again. Hook 0xEE64 for that: (0xEE13) is the letter's place, it is reached once a letter.
- Default 1: met: vehicles, enemies, cells, shots, bombs and explosions are hardware sprites with 4-bit patterns: at most 22 figures, 41 pieces of 16 x 16 in one picture, 18 on a line, 28 new ones in a pass: two halves of 64 patterns
- Default 2: met: landscape, shadows, pits, pads and gun places on the ground, logo, panel and texts stay on the ULA
- Default 3: met: the game's own order from back to front is the sprite order; no ground stands in front of a figure in this game
- Default 4: met: one fixed colour per kind, see Figure colours
- Default 5: met: figures stay on show in pause, game over and menu as in the original
- Hide: none: the game never empties the play area; pause, game over, menu and the start of a new game keep the last picture with its figures until the next copy at 0xD35E (forced 17, 82, 88 and 65 times).
- See-through effect: no: every figure has a mask and blanks its body; the shadows darken the ground and stay there
- Player colour: dark white
- Player figure: frame 909, 51,124-71,139: the plane (record 0xC000), which the recorded stick moves up, down and to the sides; the tank after a pad is the same record
- Figure outline: shape: 1 pixel, up / down / left / right, black: the art has this line itself and it is kept; where a coloured dot stands at the edge without one (cells, balls, shots) the line is added. The corners are left out
- Mask used: the game's own: mask 0 is body, a dot outside stays open as in the original
- Figure colours: both player's vehicles and those that wait at a pad dark white, his shots white, bombs orange, enemies' shots red (same picture as his: told by record 0xC210 and up), cells light blue, jets, small jets and mines red, domes violet, cubes brown, saucers blue, mushrooms pink, explosions orange. Address limits and values are in look.py (KIND). Dark white stands out on all four grounds and on black, no other advice
- Attribute squares: none needed: one colour a level, painted by 0xD338 at the change of landscape; sprites no longer take it
- Items: cells to pick up are figures: light blue
- Paint names from the start: RECOLOUR (plane, tank, own_shot, bomb, enemy_shot, cell, jet, small_jet, mine, dome, cube, saucer, mushroom, explosion), COLOURS, colour_identity, scenery_map (landscape pointer 0xCF2E, distance 0xD14D, map pointer 0xC3F8 and 0xC3FA, tiles 0xC400)
- NXC options: player dark white, red or gold; original look; quicker pace (leave out the time paid back: 14 percent of a pass in the median)
- Clean scenery: possible: the ring at 0xEAE3 is ground and shadows, at 0xD9D9 the ground alone
- Smooth redesign: yes: one direction only, two dots to the side and one line down a pass, a pass every 4.8 frames (10 pictures a second). The ground could be a Layer 2 ring moved by the scroll registers with only the new slanted strip written (0xD51D), under a window cut to the slanted shape, and figures as sprites; the ring copy (103,000 T) and the shifting (0xD41C to 0xD5B1) then go. Writers of the play area: 0xD3F9 to 0xD5B1, 0xEA38, the shadows 0xDDE7, letters. All look possible; nothing built.
- Reads its own picture: no: proved: with all 188,355 figures left out of the ring the recording runs on alike (all other memory compared at 4980 points). Hits go by boxes (0xE59C to 0xE65C), the ground by the heights at 0x5FF6
- Random numbers: no LD A,R in the game (none ran, none found in code that ran). Its own generator 0xEA19 (seed 0xEA36) goes on by calls and by the turns of the menu loop 0xF20B, not by time
- Rewritten by the game in its code: only numbers in the hit test (0xE5DD, 0xE5E9, 0xE60F, 0xE61B, 0xE641, 0xE64D). The hook sites 0xDD16, 0xD35E, 0xEE64, 0xD0A5 and 0xF1AA are never written.
- Beam: the original's copy lasts 102,703 to 103,653 T with memory waits, about a frame and a half, column by column from the left and each from the foot up, starts anywhere in the frame, so nearly every picture of the original is torn. The hook at 0xD35E reads the raster line: when it would start before T 54,000 of the frame it copies in the next border, else in the one after, by looking at the line register (no interrupt can come), from the end of the shown lines (T 57,344) on: 26,900 T to the first shown line, the 3792 bytes need about 13,000 T at 28 MHz, then the sprites. Ground and figures change together. 664 passes with memory waits, 149,970 places of figures: 88,399 change in the same frame as the original, 39,973 one frame after, 21,598 one frame before, none by two. Of the scenery 159 of 2,517,888 places are two frames off, in passes that start between T 50,000 and 58,000. The fast copy is done at least 5229 T before the original's shortest copy would be, without the figures' own time.
- Blitter evaluation: used for sending the patterns (zxnDMA to port 0x5B) because they are plain copies (docs/DDMA.md); not for the picture, because its lines lie column by column upwards in the ring and each byte goes to another page of the screen
- Pace plan: a pass has no clock but its own work, so the hooks pay back what they save, at the end of the copy. All of it lies in memory without waits, so it is a table. Saving, drawing and putting back of one figure in T: 21 rows: 1 column 2,770, 2 columns 4,900, 3 columns 7,040, 4 columns 9,180; 17 rows: 2,450, 4,220, 5,990; 13 rows: 2,110, 3,540 (drawing differs by 5 percent with the ring's edge). In a pass 14 percent in the median, 24 at most (118,563 T). Pace minimum 0.96.
- Interrupts: off in play (DI at 0xCF32), none was taken in the whole recording from the menu on. The loader's IM 2, I = 0xFE stands: vector 0xFEFF, jump at 0xFDFD; leave those bytes alone.
- Stack: 0xFFF5 to 0xFFFF, 11 bytes deep at frame ends: the hooks set their own.
- Hook memory: 0xEAE3-0xEBA9 (199 bytes) but its first 13 (the drawer finds an empty list, so nothing past 0xEAEF runs) and 0xD361-0xD3F1 (the old copy) for the stubs; more in 0xFD56-0xFDFC, 0xFE00-0xFE63 and 0xFF85-0xFFF4 (list 0xFF00 stays empty): not used and not written over all 99,606 frames. Lists, tables and patterns in Next pages at slot 0 while a stub runs; ROM is not needed in play (300 bytes are read once at 0x8385 before the first menu).
- Free over the whole recording: 0xFD56-0xFDFC, 0xFE00-0xFE63, 0x6308-0x6367, 0xFF85-0xFFF4.
- Next pages: hooks 1, list and pattern buffers 2.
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
- Not built, worked out on paper only: hook times, the fast copy, the cutting.
- Design asks: effects, outlines, colour none
- Controls: menu 1 to 4 keyboard, Sinclair, Kempston, Protek; 5 demonstration, 6 start: kept.
- Pace start: 6
- Pace keys: Q
- Pace pass: 0xD35E
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: menu key facts are specific to this game, recorded under Observations] worked: reading the menu loop's IN rows gave the start key 6 at once; holding P as the pace key paused the game, so Q is the pace key.
- [card: patch.display-atomic-switch] worked: where a game keeps a list of figures and saves the ground under each, hook the place that fills the list: with an empty list drawing, saving and putting back fall away by themselves
- [local: fixed in the design] worked: two kinds with the same picture (own and enemies' shots) are told apart by the record that the list was filled from, so note the record, not only the picture
- [local: fixed in the design] failed: letters printed over a standing picture first counted as unexplained: menu and game over lie in front of the figures and the sprites must be cut there.

## Friction
- reuse: [none: nothing built at this stage]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: throwaway key-test and notes-fill scripts, dropped]

## Technique use
- patch.restore-speed: chosen in the design
- patch.display-atomic-switch: chosen in the design

## Lesson use
- [none: the shared lessons printed by the survey were skimmed only, none acted on]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: every figure noted at one place and shown as a sprite, ground and shadows left to the game, fast copy and sprites in one border).
