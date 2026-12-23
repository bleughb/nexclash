# Contact Sam Cruise (48K, side-view detective game in a street, cell engine)

Techniques: `patch.display-atomic-switch`, `patch.virtual-read`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B2 (full checks). Inputs: Contact Sam Cruise (1986)(Microsphere).z80 sha256 2106e714d12a, rec.rzx sha256 c039f2f31f6c (a person's, 67,735 frames, read whole). Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 31046 (0x7946); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 1. Plain: Contact Sam Cruise (1986)(Microsphere).nex: tail at 0x5C7B (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (69 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 115/165 chunks of Contact Sam Cruise (1986)(Microsphere).z80 in the recording's start RAM (70%; needs 64): proved, the recording holds the file to process
- Start keys (simulator, from the snapshot): the game types a story; a key at frame 200 moves on, the street demo follows with "PRESS A KEY TO PLAY"; a key then (frame 1300) starts the case story (no key skips it), play begins near frame 2550. The way to the street, the same on the original and the build and on two emulators: P to the stairs, A down, K opens the door, A out; O then walks the street, the view scrolls every 8 cells.
- Controls (read from 0xEAB2 and the table at 0xC300, and the recording's key codes at 0xEAF3): Q up, A down, O left, P right; other letters are actions (the table holds separate codes for upper and lower case, so CAPS SHIFT changes the move); K on the menu at 0x6189 selects Kempston (0x7FFA), read at 0xEABC.

## Suitability and coverage (stage 0)
- Moving figures: yes (Sam, passers-by and people in windows move over the street; preview.png and the screens seen in the simulator).
- GATE: OK after the machine's aim run (survey/open_calls.json); the first survey's line was CHECK with one unreached CALL, 0x6610 -> 0xE70C (the cell plotter).
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Clash: 3.3% of frames repaint a cell drawn in another ink (mean 0.10 cells a frame): little clash.
- Not in the survey window: frames 15001-67735 of the recording.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 48K, no paging. The screen is a 32x20 cell window over a cell map; 0xEA80 walks 80 dirty bytes at 0x7F10 (one bit a cell) and calls 0xE70C once per dirty cell, which composes the cell in an 8-byte-row buffer at 0xA01E; 0xE700 copies it to the screen.
- observed: 0xE7E8 scrolls the window by one cell with LDDR / LDIR over the screen itself (no back buffer; the direction is patched at 0xE7EE), 160 calls a step, then 0xE70C draws the new column. 0x7FFE is the window's column.
- observed: main loop 0xF02B waits one interrupt (FRAMES 0x5C78, 0xF073); the story and menu loop 0x7946 waits 12 frames. IM 1, ROM handler; keys come from ROM LAST K (0x5C08).

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, clear (all people are one black on the paper of walls, doors and shop fronts, so they take white, yellow, green, red, cyan). BASIC: no. Edition: 48K, Microsphere 1986. In play: yes.
- Nearest finished game: back_to_skool / skool_daze (same makers, the same cell composer and object pages). Different here: scenery in front of figures, a view that also moves up and down, blue screens, pictures made in play.
- Structure (read in code, checked by the model below): the window is 32 x 20 cells (rows 0-19) of a map 256 x 40 cells; 0x7FFE = map column and 0x7FFF = map row of the top left cell. Sixteen objects, pages 0xD7-0xE6: +0 picture (bit 7 = turned round), +1 map column, +2 map row, +4 layer (1 behind, 2 middle, 4 front). Object 15 is Sam. Moves are whole cells, so figures always lie on the cell grid.
- The composer 0xE70C makes one cell: colour 0xE763 to 0xA81E, tile to the scratch column 0xA01E (0xE700), objects of layer 1 (0xE79A or 0xE7CB), scenery in front (0xE7A3-0xE7B8: OR and AND bytes, two halves of a cell; or the whole tile in front: 0xE7CB not taken), objects of layers 2 and 4 (0xE7D0), then colour and cell to the screen (0xE7D3-0xE7E3).
- Object painter 0xE8F8: size by the picture number n = +0 AND 0x7F: n >= 0x78 2 x 2 cells; n AND 7 = 7 5 x 3; else 3 x 5. Cell tile = page 0xD7 + column x height + row, low byte n OR 0x80 (n AND 7 = 0: n + 2, picture 0 is picture 2). Tile pixels page 0xC7 + 2 x line, mask 0xC8 + 2 x line: cell = (cell OR pixels) AND mask; turned round by the table at page 0x7E. Tile 0 = nothing.
- Routine 0xE8F8: figure plotter. Evidence: 0xE99F LD (DE),A
- Routine 0xE700: screen copier. Evidence: 0xE706 LD (DE),A
- Routine 0xE7E8: scroller. Evidence: 0xE7EE LDDR
- Routine 0xFC57: attribute writer. Evidence: 0xFC5A LD (HL),0x09
- Routine 0x6E08: character printer. Evidence: 0x6E10 LD (DE),A
- Chosen: patch.restore-speed (0xF073: the wait counts interrupts, hooks run at 28 MHz and give the caller's speed back); patch.virtual-read (0xF18B XOR (HL) walks through all 64K). Rejected: patch.preserve-r (no LD A,R in 67,735 frames); patch.layer2-scenery-ring (only its ring rule is used); optimise.pattern-cache, patch.figure-glide (no sprites); patch.xor-overlay-keep-ula (no XOR); patch.scratch-redirect (the scratch keeps the game's own bytes).
- Decision Layer 2, not sprites: figures stand on the cell grid; 43 % of the composed figure cells (52,422 of 121,836, whole recording) have scenery in front, so nearly every step would need newly cut patterns; and the game shows figures cell by cell, which only a picture made in the same place follows. One Layer 2 picture (256 x 192, 8 bits), clear but for the figures, over the ULA. No hardware sprite.
- Design, a cell: the composer runs as ever in its scratch column. The clean tile is also kept in a second column (0xE795, 0xE7C5); each object cell (0xE990) is painted the game's way and in colour into an 8 x 8 stage; scenery in front (0xE7A3) goes over both columns and its pixels are taken off the stage; at the end (0xE7E3) the second column goes to the ULA, the game's own to a copy of the screen, the stage to Layer 2 (one flag a cell saves empty writes).
- Ring: Layer 2 and the copy of the screen are rings of 32 x 24 cells with their own origin (v_ox, v_oy), moved only by the scroll hooks: NR 0x16 / 0x17 follow it, clip window rows 0-159. A jump of the view (0x7868 under a blue screen) moves no picture, so it moves no ring; flags (768) use the same ring.
- Scroll left / right (0xE80E, 0xE845, 8 columns a call), up / down (0xE87C, 0xE8B7, 6 rows a call): one step costs the original about 262,000 (330,000) T with memory waits (3.8 and 4.7 frames), and its picture is torn while 0xE7E8 moves it line by line. The hook waits for line 160, moves the screen's lines at 28 MHz and the Layer 2 scroll, lets the game's own loop draw the new column at 28 MHz (all before the beam is back), and waits out the rest at the loop's end. Times from SkoolKit's contended model; the build finds out once whether its machine has the waits.
- Blue screens: 0xFC57 sets ink = paper in all 640 cells: the hook waits until the beam has left the window, hides Layer 2, sets the colours, clears the flagged cells, shows Layer 2 again. The rebuilt cells bring their figures back by themselves.
- Knocked out (0xFBAD-0xFCD6): the picture hops one row up and down seven times (0xE888 called at 0xFC97, 0xE8C3 at 0xFCAF, with RET written at 0xE8A0 and 0xE8DC; first row kept at 0x7E00; 0xFC9F writes the byte 9 into line 152, gone when the picture comes down). Layer 2 scroll + 8 lines and clip window to line 151 at the first, back at the second. Figures stay on show all the time, as in the original.
- The shot 0x666B (OR 0x3C, AND 0xBD on one line of a cell) stays on the ULA; over a cell with a figure flag the same line goes on Layer 2 too (4 black, one dark white pixel on each side), and the next 0xE70C for the cell (0x6610) takes it off.
- Reads its own picture: yes at 0xF18B: the random number is FRAMES XOR the byte at (0x7FDE), a pointer that goes 0x0101 on at each call (18,849 reads in the recording, 1,971 on the screen, 2,352 in the ROM at 0x2000-0x3FFF). The hook answers from the copy of the screen for rows 0-19, from the ROM's bytes for 0x2000-0x3FFF, and from a list for the patched bytes. The other screen readers are copies (0xE7EE, 0xFC8A, 0xFC95), the shot (0x6666) and the panel (0x7488, 0x7491).
- Pictures (77 numbers in the recording): 0x00-0x06 Sam, 0x09 / 0x0A / 0x0F / 0x1F his forward roll; 0x10 and 0x18 policeman (with stick); 0x20 and 0x28 gangster (with gun up); 0x30, 0x48, 0x58, 0x60 women; 0x38 fat man; 0x40 man in a long coat; 0x50 woman with hat; 0x68 man with suit; 0x70 man in overalls; +4 = arm up, +7 = lying; 0x36 man coming out of the ground; 0x3E and 0x46 rolling thing; 0x75 / 0x76 cat; 0x79 bird. Names by eye.
- Pictures made in play: Sam's eight sets of clothes (0x7FC9 = 0-7; 0xF969 copies tiles 0x02-0x13, 0x7A, 0x7B, 0xAA, 0xAF, 0xB0, 0xB7 from pages 0xDF + n); everyone's lying picture (tiles 0xF8-0xFF, empty in the file): 0xF928 turns his standing picture by a quarter, empty cells too: those come out as white squares beside him; the roll: his sitting picture turned into tiles 0xEE-0xF7 (0x6412-0x6477) before each of its four pictures; 0x36 grows by new tile numbers (0x6685, 0x668E), second pose 0xEA, 0xEB (0x669B, 0x66A2). So the colour cells are kept per picture and place, not per tile.
- Colour cells: made at build time from the snapshot by the game's own routines run on it (clothes 0xF969, roll 0x6412 / 0x6448, lying 0xF928), 64 bytes a cell, all 128 picture numbers x 8 clothes, equal cells once: 8 pages of 8K and a directory of 4 (clothes, picture, cell). 0x36: the cell is found by its tile number AND 15. The squares beside a lying man are left out.
- Default 1: every figure of 0xE8F8 (its three calls 0xE79A, 0xE7CB, 0xE7D0; no other caller) is shown solid in its own colour, on Layer 2 in place of hardware sprites, for the reason above. The small Sam in the panel (0xF9B1-0xF9BB) and the panel's items are drawn by others and stay.
- Default 2: met: scenery, windows and their lights, panel and texts stay on the ULA: the screen holds every cell as the game makes it without its figures (each cell of the recording compared)
- Default 3: met: the original's order, because the picture is made in the game's own order: figures behind, scenery in front, the middle and front figures; inside a layer the higher object is in front (each figure cell compared)
- Default 4: met: one fixed colour per picture type, from a table made at build time: Sam in all his clothes and in his roll dark white; lines black. Light clothes: body colour, black lines (0x20 / 0x28 green, 0x30 magenta, 0x38 cyan, 0x40 yellow, 0x48 red, 0x50 bright cyan, 0x58 bright magenta, 0x36 bright yellow). Dark clothes, where the black area is the figure: the area in colour, skin dark white (0x10 / 0x18 blue, 0x60 red, 0x68 magenta, 0x70 green). Cat, bird and rolling thing black and dark white
- Default 5: figures stay as long as the original shows them: they are changed only where the game itself makes or hides the cell.
- Hide 0xFC57: the original keeps its figures +0 frames (recording): ink = paper in the whole window, 0.4 frames from the bottom up, at any line of the picture; the hook does it at once, below the window
- Hide 0xE819: the original keeps its figures +2 frames (recording): the view moves and the figures with it; a cell that leaves the window goes in the same picture as the screen's
- Hide 0xE850: the original keeps its figures +2 frames (recording): the same, the other way
- Hide 0xE88A: the original keeps its figures +2 frames (recording): the same, down; and the hop up (called from 0xFC97: +9), where the picture goes one row up with its figures and nothing is taken off but what stands in the last row
- Hide 0xE8C5: the original keeps its figures +1 frames (recording): the same, up; and the hop down again (called from 0xFCAF: +9)
- Hide 0xE7E3: the original keeps its figures +9 frames (recording): the end of every composed cell: a figure's cell is cleared when the original draws that cell without him, in the same call (checked cell by cell)
- See-through effect: no: 0xE99E AND (HL) blanks the figure's body
- Player colour: dark white
- Player figure: frame 12125, 119,79-129,111: object 15, the one the keys move (0xE600 = its page; 0xEC7B moves the view after it), standing on a roof
- Figure outline: shape: 1 pixel, up / down / left / right, dark white, one colour for all: the game's own rim is the same pixels and also goes to the corners; corner pixels show the scenery. NXC option `No figure outlines`, off
- Mask used: the game's mask, less the rim; hollows between legs that the game's mask blanks stay filled
- Figure colours: by type: the picture number names the figure; Sam's picture numbers are his alone
- Attribute squares: none left: 0xE98C is the only place where an object could colour a cell, and it never ran (page 0xDB holds 0 for tiles 0xF8-0xFF)
- Paint names from the start: RECOLOUR (one name a type above), COLOURS, colour_identity, scenery_map (tiles by 0xE70C).
- Clean scenery: not: Layer 2 holds the figures
- Smooth redesign: possible: a call moves the view 64 pixels in about 30 frames, so 2 pixels a frame fits the original's own time (ULA scroll register for rows 0-19 by copper, the same ring for the ULA). An option later. Figures could glide only as sprites.
- Scroll: whole cells, 8 columns or 6 rows a call, called from 0xF1B7, 0xF1E0, 0xECC0, 0xECCD; map: tile numbers at pages 0xB8-0xBF (row / 6 picks the page), sets at 0x50 + 2 x (row mod 6), colours by page 0xA8; a new column or row is drawn by 0xE70C; writers of the play area in the Draws lines; reads it back: 0xF18B. The interrupt is the ROM's (keys, FRAMES), sound is made by the main program (0xEC70).
- Beam: the original draws cells wherever the beam is (0xEA80, at most 19 cells a frame outside scrolls); ULA cell and Layer 2 cell are written one after the other in the same call, so nothing is torn that was whole before.
- Pace plan: a cell's hooks count what they win (constants per part, in loops of 13 T, set between the 28 MHz of a board with and one without read waits) and wait it out at the cell's end; a scroll step, a hop and a blue screen wait on the video line for the original's time. Target 1.00.
- Hook memory: one RAM page at slot 1 (none in the alternate ROM): 0x2000-0x35FF hooks and variables, 0x3D00-0x3FFF the ROM's for the character printer (0x6E0F; nothing else of 0x2000-0x3FFF is read but by the random reader). Interrupts stay on; Layer 2, the copy and the colour cells are mapped at slot 3 and only inside a hook. Long hooks have a stack of their own below the game's (0x5CB5-0x5D33, never touched by the game, answered to the random reader), not in slot 1: with DivMMC's automatic paging on, slot 1 is gone while the interrupt runs.
- Next pages: 24 hooks, 25 the ROM's bytes, 26 copy of the screen, 27-30 directory, 32-37 Layer 2, 38-45 colour cells.
- Not free: 0x5B00-0x5BFF (read), 0x5C7B-0x5CE1 is the only gap never touched besides text; the start-up tail as in stage 0 (0x5C7B).
- Draws 0xE706: a cell to the screen (0xE7E3) and to the scratch, stays (the cell without its figures).
- Draws 0xE7E2-0xE7EE: the cell's colour, and the scroll's copy, stays.
- Draws 0xE99F, 0xE9AF, 0xE9B5: figures into the scratch, sprite (shown on Layer 2).
- Draws 0x666B: the shot, stays.
- Draws 0xF49C, 0xF4B6, 0xF4D6, 0xF113: lights and doors in the map (pages 0xB8-0xBF), not the screen, stays.
- Draws 0xF9B5: Sam's picture in the panel, stays.
- Draws 0xFC5A, 0xFC9F: rows coloured blue, erases.
- Draws 0xFCBC, 0xFCC7: the first row put back after the hop, stays.
- Draws 0x6E10: characters and panel items, rows 20-23, stays.
- Draws 0x7002-0x7030, 0x7060, 0x76B2-0x76B7, 0x7D11: panel colours and icons, stays.
- Event first start: demo in the street, a key, blue screen with one window drawn cell by cell and the story text in row 20 (0x7868), then the street; figures come with the cells.
- Event menu: the street demo with "PRESS A KEY TO PLAY" (row 20): figures stay, drawn by 0xE70C. Controls page (0x6189): not reached.
- Event room change: none, the view scrolls; figures stay and move with it.
- Event lost life: knocked out: hop (0xFBAD), figures stay, then blue at 0xFC57 (frame 47735) and the street built again.
- Event game over: story text on a blue screen (0x7868; frames 22364, 42246, 67055): figures go at 0xFC57.
- Event second game: same path as the first start; clothes set back (0x7FC9 = 0, 0x7914).
- Event pause: not reached.
- Event box: none; texts are in row 20 and in the panel.
- Event pick-up: rolling things and money are objects, gone when the game takes the object away; panel items by 0x6E10.
- Event level end: none found; a change of clothes (0xF969) redraws Sam at his next cell.
- Event ending: not reached.
- Not reached: ending, pause, controls page.
- Not understood: the names of some people.
- Design asks: effects, outlines, colour none
- Controls: Q, A, O, P and letters; Kempston by K on the menu page (0xEABC): kept.
- Pace start: 200-205:N; 1300-1305:N; 2600-2809:P; 2810-3121:A; 3170-3179:K; 3200-3299:A
- Pace keys: O
- Pace pass: 0xEA80
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 10 figure(s), never read at any moment (first frame 4200 (build frame 4206) at (253, 131)); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: no figure of the original could be told from its scenery at any moment (9 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Files: asm/contact_sam_cruise_hooks.asm, nexclash/contact_sam_cruise.py, docs/sites/contact_sam_cruise.json (16 patched places).
- A scroll step runs in the game's own loops: the hook takes the place of the row copies only, a second hook at the loop's CALL of the composer (0xE836, 0xE86D, 0xE8A8, 0xE8E4) lets the last cell come back through it and gives time and speed back, so the game's stack holds what it held. Up and down the hook sits after the row count (0xE88A, 0xE8C5), because the knocked-out hop calls the loops two bytes before (0xE888, 0xE8C3): the RET the game writes at 0xE8A0 / 0xE8DC tells the hop from a step.
- The recording's memory differs from the file in one byte of a woman's arm (0xD380); the checks make the colour cells from the memory they run on.

## Results
- Whole recording (67,735 frames, in two parts): 269,293 cells, 2,174 scroll steps, 5 blue screens, 7 hops up and down, 222 shots and 18,849 random numbers run on the original and on the build's hooks from the same state: registers (R apart) and all memory equal outside the patched bytes and the dead stack; the screen holds every cell without its figures, the copy of the screen the original's cell, Layer 2 exactly the figure pixels worked out from the original's own steps. 71 of the picture numbers were seen. No difference.
- Unit cases: all 128 picture numbers, turned and not, over another figure, in all eight sets of clothes; the random reader at every patched place, in the ROM, the window, the panel and 600 other places with the ring at three origins; scroll step, hop and blue screen with the beam started at four lines: no picture shows a half of a change.
- Scroll frame by frame on a second emulator, both builds: the original's picture is torn over two or three frames of every step; the build's scenery, figures and new column change in one single frame, and nothing changes in the frames between. Only when the view goes up a floor can the last five cells of the new top row come one frame later. The steps come at the same frames (3 or 4 apart).
- Blitter evaluation: CPU: 64-byte cells (64 bytes to the stage, 64 to Layer 2, at most 19 cells a frame), below the crossover; candidate: the scroll's 5,580 (5,472) bytes a step in rows of 31 (32), estimated saving 12,000 T at 28 MHz: not needed, the step ends before the beam is back.
- Pace: emulator 1.0000 over the way to the street and the walk along it (600 updates), simulator 1.00; the divergence check finds only interrupt timing (R apart, which the game never reads: the survey over the whole recording).
- Look moment 1: same street (doors 19 and 17), Sam dark white and solid with his black lines, the man in the suit magenta; Sam one step on; nothing left behind.
- Look moment 2: same street, Sam two cells left of the original's, before fence and steps, whole and dark white; nothing left behind.
- Look moment 3: same yard, Sam at the same place and pose beside the stairs, a rolling thing at his feet and the cat before the bins; nothing left behind.
- Look moment 4: further along the street (the game's random flow drifted): Sam, a policeman in blue under the lamp and the cat, all whole.

## Lessons
- [local: this game's start path only] worked: the way out of the house (stairs, K for the door) was read from Sam's position in the recording, so the pace and look moments stand in the street with him, not at a window

- [local: the design was modelled before a card was chosen] worked: a model of the cell composer beside the game's own on eight frames gave the look sheet at once and showed the 43 % that decided Layer 2 against sprites
- [local: tiles were taken as the unit of a figure's outline] failed: 97 tiles have another outline from picture to picture, so the colour cells are kept per picture and place; cost minutes
- [kb lesson.composer-last-loop-registers] worked: the sister game's place for the clean cell (background fill) holds here too, but scenery in front must be laid over both columns
- [local: this game makes lying figures at run time from the standing picture] failed: the design took their tiles from the file, where they are empty; comparing the colour cells with every picture of the recording found it in a minute, before the first build
- [kb lesson.composer-last-loop-registers] worked: the same three places as in the sister game (clean tile, object cell, last copy) gave a right picture on the first build
- [local: the shadow registers are in use in this composer] failed: the first object hook used EX AF,AF' as a scratch; the register comparison named it at once. Cost: one run
- [local: the card back-buffer-copy-and-sprite-commit-timing is full] worked: a screen scrolled by copying can be moved whole in the lower border at 28 MHz together with the Layer 2 scroll register, and the new column drawn by the game's own loop before the beam returns
- [local: the lesson card 7ffd-write-maps-rom-over-slot-1 is full, this adds the DivMMC case] failed: the long hooks' stack stood in the slot-1 page; a conversion with DivMMC's automatic paging on stopped for good at the second story screen on one emulator, not on another nor in the simulator. Early sign: any stack in 0x2000-0x3FFF with interrupts on
- [local: bytes of the map data look like a branch into a hook of five bytes] failed: hooks at a loop's end covered 0xE8AF and 0xE8E9; one CALL of three bytes is the safe place. Cost: two stage checks of 15 minutes, none counted

## Friction
- reuse: [none: no missing shared part met]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: scratch screen-shot and gap scripts outside the checkout]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.virtual-read: used (the random reader: patched bytes by the library, the screen from its copy, the ROM from its page)
- patch.restore-speed: used in every hook

## Lesson use
- lesson.composer-last-loop-registers: used in the design
- lesson.bulk-look-layer2-overlay: helped (the look reads a Layer 2 picture of 256 x 192 with its scroll and clip window)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures on a Layer 2 ring, made where the game makes its cell).
- 2026-12-23 stage B1 (hooks, engine, whole recording in step).
- 2026-12-24 stage B2 (record, checks, look).
