# Contact Sam Cruise (48K, side-view detective game in a street, cell engine)

## Next session
Stage: A1 (design) closes with this check; B1 is open. Inputs: Contact Sam Cruise (1986)(Microsphere).z80 sha256 2106e714d12a, rec.rzx sha256 c039f2f31f6c (a person's, 67,735 frames, read whole at A1). Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 31046 (0x7946); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 1. Plain: Contact Sam Cruise (1986)(Microsphere).nex: tail at 0x5C7B (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (69 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 115/165 chunks of Contact Sam Cruise (1986)(Microsphere).z80 in the recording's start RAM (70%; needs 64): proved, the recording holds the file to process
- Start keys (simulator, from the snapshot): the game types a story at about 4 steps a second; a key at frame 200 moves on, the street demo follows with "PRESS A KEY TO PLAY"; a key then (frame 1300) starts the case story, and play begins by itself near frame 2550 (`200-205:N; 1300-1305:N`; holding O or P after that scrolls the view). No key skips the second story.
- Controls (read from 0xEAB2 and the table at 0xC300, and the recording's key codes at 0xEAF3): Q up, A down, O left, P right; other letters are actions (the table holds separate codes for upper and lower case, so CAPS SHIFT changes the move); K on the menu at 0x6189 selects Kempston (0x7FFA), read at 0xEABC.

## Suitability and coverage (stage 0)
- Moving figures: yes (Sam, passers-by and people in windows move over the street; preview.png and the screens seen in the simulator).
- GATE: OK after the machine's aim run (survey/open_calls.json); the first survey's line was CHECK with one unreached CALL, 0x6610 -> 0xE70C (the cell plotter).
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Clash: 3.3% of frames repaint a cell drawn in another ink (mean 0.10 cells a frame): little clash.
- Not in the survey window: frames 15001-67735 of the recording.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 48K, no paging. The screen is a 32x20 cell window over a cell map; 0xEA80 walks 80 dirty bytes at 0x7F10 (one bit a cell) and calls 0xE70C once per dirty cell; 0xE721-0xE7DA composes that cell in an 8-byte-row buffer at 0xA01E (scenery byte, then OR / AND pairs from pages 0x80-0x83 for figure layers) and 0xE700 copies it to the screen.
- observed: 0xE7E8 scrolls the window by one cell column with LDDR / LDIR over the screen itself (no back buffer; the direction is patched at 0xE7EE), 160 calls a step, then 0xE70C draws the new column. Measured: 0xE845 (one direction) ran 39 times in 15000 frames, never closer than 94 frames; 0x7FFE is the window's column.
- observed: main loop 0xF02B waits one interrupt (FRAMES 0x5C78, 0xF073) and ran 10293 times in 15000 frames (9464 gaps of 1 frame); the story and menu loop 0x7946 waits 12 frames. IM 1, ROM handler; keys come from ROM LAST K (0x5C08).
- observed: attributes are written by 0x701F-0x702E and 0xF080; the status panel is rows 20-23.
- observed: self-modified code at 0x7363, 0x750B, 0x7522, 0xE7EB, 0xE7EE, 0xF1B7, 0xF1E0 (survey).
- inferred: a figure is a set of cell layers merged with the scenery at compose time, so a sprite route has to take the figure layers out of 0xE721-0xE7DA and draw them from the figure's own position records.
- settled at A1: the objects are pages 0xD7-0xE6 (Patch plan); a scroll call moves 8 columns in about 30 frames.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, clear (all people are one black on the paper of walls, doors and shop fronts, so they take white, yellow, green, red, cyan). BASIC: no. Edition: 48K, Microsphere 1986. In play: yes.
- Nearest finished game: back_to_skool / skool_daze (same makers, the same cell composer and object pages, read in code). Different here: three depth layers with scenery in front of figures, a view that also moves up and down, screens filled blue, pictures the game makes in play. Same frame: Layer 2 as a ring behind the game's own column counter.
- Structure (read in code, checked by the model below): the window is 32 x 20 cells (rows 0-19) of a map 256 x 40 cells; 0x7FFE = map column and 0x7FFF = map row of the top left cell. Sixteen objects, pages 0xD7-0xE6: +0 picture (bit 7 = turned round), +1 map column, +2 map row, +4 layer (1 behind, 2 middle, 4 front). Object 15 is Sam. Moves are whole cells, so figures always lie on the cell grid.
- The composer 0xE70C makes one cell: colour 0xE763 to 0xA81E, tile to the scratch column 0xA01E (0xE700), objects of layer 1 (0xE79A or 0xE7CB), scenery in front (0xE7A3-0xE7B8: OR and AND bytes, two halves of a cell; or the whole tile in front: 0xE7CB not taken), objects of layers 2 and 4 (0xE7D0), then colour and cell to the screen (0xE7D3-0xE7E3).
- Object painter 0xE8F8: size by the picture number n = +0 AND 0x7F: n >= 0x78 2 x 2 cells; n AND 7 = 7 5 x 3; else 3 x 5. Cell tile = page 0xD7 + column x height + row, low byte n OR 0x80 (n AND 7 = 0: n + 2, picture 0 is picture 2). Tile pixels page 0xC7 + 2 x line, mask 0xC8 + 2 x line: cell = (cell OR pixels) AND mask; turned round by the table at page 0x7E. Tile 0 = nothing.
- Proof of this reading: a model from these lines gives the game's own composed cells to the pixel, 322 figure cells in 8 frames of play (1968 to 52972), 0 pixels wrong.
- Routine 0xE8F8: figure plotter. Evidence: 0xE99F LD (DE),A
- Routine 0xE700: screen copier. Evidence: 0xE706 LD (DE),A
- Routine 0xE7E8: scroller. Evidence: 0xE7EE LDDR
- Routine 0xFC57: attribute writer. Evidence: 0xFC5A LD (HL),0x09
- Routine 0x6E08: character printer. Evidence: 0x6E10 LD (DE),A
- Chosen: patch.preserve-r (R put back in every hook, though no LD A,R ran in 67,735 frames); patch.restore-speed (0xF073 LD A,(0x5C78): the wait counts interrupts, hooks run at 28 MHz and give the caller's speed back); patch.virtual-read (mem.reader_walks_changed_bytes true: 0xF18B XOR (HL) walks through all 64K, screen and hook bytes too). Rejected: patch.layer2-scenery-ring (its ring and column rule are used, but no scenery goes on Layer 2 here); optimise.pattern-cache (no sprite patterns); patch.figure-glide (figures are not sprites); patch.xor-overlay-keep-ula (0xE99C OR (HL), no XOR); patch.scratch-redirect (the scratch keeps the game's own bytes).
- Decision Layer 2, not sprites: figures stand on the cell grid; 52,422 of 121,836 composed figure cells (43 %, whole recording) lie in cells with scenery in front of them, so nearly every step would need newly cut patterns; and the game shows figures cell by cell (story screens, new view after a blue screen), which only a picture made in the same place follows without a special case. One Layer 2 picture (256 x 192, 8 bits), clear but for the figures, over the ULA. No hardware sprite.
- Design, a cell: the composer runs as ever in its own scratch column (game memory stays the same to the byte). (1) After 0xE795 / 0xE7C5 the clean tile is also kept in a second column. (2) Each object cell the painter 0xE8F8 finds (hook at 0xE990, HL' page = object, L = tile) is painted at 28 MHz twice: the game's way into 0xA01E and in colour into an 8 x 8 staging cell (LDIRX, turned round LDDRX or a turned copy), and the rest of the original's time waited out. (3) At 0xE79D-0xE7CE scenery in front is laid over the second column too, and its pixels are cleared from the staging cell. (4) At 0xE7D3 the second column goes to the ULA (scenery only), the game's own column to a shadow of the screen, the staging cell to Layer 2. A cell without figures that held none before needs no Layer 2 write (one flag a cell).
- Ring: Layer 2 column = (0x7FFE + x) AND 31, row = (0x7FFF + y) mod 24, NR 0x16 / 0x17 follow; clip window rows 0-159. The shadow (6,144 bytes) and the flags (768) use the same ring.
- Scroll left / right (0xE80E, 0xE845, 8 columns a call), up / down (0xE87C, 0xE8B7, 6 rows a call): one step costs the original about 268,000 T with memory waits (3.8 frames; 232,000 without), and its picture is torn while 0xE7E8 moves it line by line. The hook clears the ring's new column (or row), waits for the beam to leave the window (line 160), moves the ULA lines at 28 MHz and the Layer 2 scroll in the same border, and waits out the rest. The waits are taken from a machine model with contended memory, never from the replay.
- Simpler form, to be tried first at B1: the game draws its whole picture into its own screen (bank 5) unhooked, with its own memory waits; the machine shows bank 7 (port 0x7FFD bit 3) with the clean cells and Layer 2 over it. Then the shadow of the screen, the screen part of the 0xF18B hook, the wait model of the scroll and the ULA half of (4) fall away: a cell is written once more to bank 7, a scroll step moves bank 7's lines (or its ring by the ULA scroll registers) beside the game's own move, and rows 20-23 are copied where the game writes them. The extra time (about 330 T a cell, 13,000 T a scroll step, both at 28 MHz) is won back in 0xE700 and 0xE7A3-0xE7B8. Not proved: that the toolkit's checks take a 48K build that shows bank 7 (abadia_del_crimen does); else the form above.
- Blue screens: 0xFC57 sets ink = paper in all 640 cells: the flagged Layer 2 cells are cleared there, and the ring's place is read again from 0x7FFE / 0x7FFF at the next cell (0x7868 moves the view with the scroll routines cut short by RET at 0xF1B7 / 0xF1E0: no picture moves then). The rebuilt cells bring their figures back by themselves.
- Knocked out (0xFBAD-0xFCD6): the picture hops one row up and down seven times (0xE888 called at 0xFC97, 0xE8C3 at 0xFCAF, with RET written at 0xE8A0 and 0xE8DC; first row kept at 0x7E00, last row coloured blue at 0xFC9F). Layer 2 scroll + 8 lines and clip window to line 151 at the first, back at the second. Figures stay on show all the time, as in the original.
- The shot 0x666B (OR 0x3C, AND 0xBD on one line of a cell) stays on the ULA; over a cell with a figure flag the same line goes on Layer 2 too (4 black, one dark white pixel on each side), and the next 0xE70C for the cell (0x6610) takes it off.
- Reads its own picture: yes at 0xF18B: the random number is FRAMES XOR the byte at (0x7FDE), a pointer that goes 0x0101 on at each call: 18,849 reads in the recording, 1,971 of them on the screen, 2,352 in the ROM at 0x2000-0x3FFF. The hook answers from the shadow for rows 0-19, from a copy of the ROM's bytes made at start-up for 0x2000-0x3FFF, and from a list of the patched bytes for the hook sites (eight sites were read, three times each). The other screen readers are copies (0xE7EE, 0xFC8A, 0xFC95), the shot (0x6666) and the panel (0x7488, 0x7491).
- Pictures (all looked at on one sheet; 77 numbers in the recording): 0x00-0x06 Sam, 0x07 lying, 0x09 / 0x0A / 0x0F / 0x1F his forward roll; 0x10 and 0x18 policeman (with stick); 0x20 and 0x28 gangster (with gun up); 0x30, 0x48, 0x58, 0x60 women; 0x38 fat man; 0x40 man in a long coat; 0x50 woman with hat; 0x68 man with suit; 0x70 man in overalls; +4 = arm up, +7 = lying; 0x36 man coming out of the ground; 0x3E and 0x46 rolling thing on the pavement; 0x75 / 0x76 cat; 0x79 bird. Pages with other low bytes hold other data: not pictures. Names by eye, provisional.
- Pictures made in play (12): Sam has eight sets of clothes (0x7FC9 = 0-7; 0xF969 copies tiles 0x02-0x13, 0x7A, 0x7B, 0xAA, 0xAF, 0xB0, 0xB7 from pages 0xDF + n, 0xF944-0xF956 turns 0xF8-0xFF, 0x62, 0x6D-0x71); the roll is his sitting picture turned by quarter turns into tiles 0xEE-0xF7 (0x6412-0x6477) before each of its four pictures; 0x36 grows by new tile numbers (0x6685, 0x668E). So the colour cells are kept per picture and place, not per tile: other people use Sam's tiles too (97 differences between tiles at the same number), and in the original a lying man then shows a stray paper square (frame 52972).
- Colour cells: made at build time from the snapshot's tiles, 64 bytes a cell: about 90 pictures of others and 10 pictures x 8 clothes of Sam, the four roll pictures made by the same quarter turns; at most 170 x 15 cells = 20 pages of 8K, empty cells left out. 0x36: the cell is found by its tile number (0x6D, 0x05, 0x70, 0x6E, 0x6F, 0x71).
- Default 1: every figure of 0xE8F8 (its three calls 0xE79A, 0xE7CB, 0xE7D0; no other caller) is shown solid in its own colour, on Layer 2 in place of hardware sprites, for the reason above. The small Sam in the panel (0xF9B1-0xF9BB) and the panel's items are drawn by others and stay.
- Default 2: scenery, windows and their lights, panel, texts stay on the ULA.
- Default 3: the original's order: layer 1, scenery in front, layer 2, layer 4; inside a layer the higher object is in front.
- Default 4: one fixed colour per picture type: Sam in all his clothes dark white; lines black. Light clothes: body colour, black lines (0x20 / 0x28 green, 0x30 magenta, 0x38 cyan, 0x40 yellow, 0x48 red, 0x50 bright cyan, 0x58 bright magenta, 0x36 bright yellow). Dark clothes, where the black area is the figure: the area in colour, skin dark white (0x10 / 0x18 blue, 0x60 red, 0x68 magenta, 0x70 green). Cat, bird and rolling thing black and dark white. Provisional.
- Default 5: figures stay as long as the original shows them: they are changed only where the game itself makes or hides the cell.
- Hide 0xFC57: the original keeps its figures +0 frames (recording): ink = paper in the whole window; 0.4 frames long, starts at any line in the original; the hook clears at the same moment
- Hide 0xE80E: the original keeps its figures +2 frames (recording): they move with the view, nothing is taken off; same for 0xE845 (+2), 0xFC97 and 0xFCAF (+9, the hop)
- See-through effect: no: 0xE99E AND (HL) blanks the figure's body
- Player colour: dark white
- Player figure: frame 12125, 119,79-129,111: object 15, the one the keys move (0xE600 = its page; 0xEC7B moves the view after it), standing on a roof
- Figure outline: shape: 1 pixel, up / down / left / right, dark white, one colour for all: the game's own rim is the same pixels and also goes to the corners; corner pixels show the scenery. NXC option `No figure outlines`, off
- Mask used: the game's mask, less the rim; hollows between legs that the game's mask blanks stay filled
- Figure colours: by type: the picture number names the figure; Sam's picture numbers are his alone
- Attribute squares: none left: 0xE98C is the only place where an object could colour a cell, and it never ran (page 0xDB holds 0 for tiles 0xF8-0xFF)
- Paint names from the start: RECOLOUR (one name a type above), COLOURS, colour_identity, scenery_map (tiles by 0xE70C).
- Clean scenery: not: Layer 2 holds the figures
- Smooth redesign: possible: a call moves the view 64 pixels in about 30 frames, so a steady move of 2 pixels a frame fits the original's own time (ULA scroll register for rows 0-19 by copper, the same ring for the ULA). An option later, it changes nothing in play. Figures could glide only as sprites.
- Scroll: whole cells, 8 columns or 6 rows a call, called from 0xF1B7, 0xF1E0, 0xECC0, 0xECCD; map: tile numbers at pages 0xB8-0xBF (row / 6 picks the page), sets at 0x50 + 2 x (row mod 6), colours by page 0xA8; a new column or row is drawn by 0xE70C; writers of the play area in the Draws lines; reads it back: 0xF18B. The interrupt is the ROM's (keys, FRAMES), sound is made by the main program (0xEC70).
- Beam: the original draws cells wherever the beam is (0xEA80, at most 19 cells a frame outside scrolls); ULA cell and Layer 2 cell are written one after the other in the same call, so nothing is torn that was whole before.
- Pace: every hook is shorter than the part of the original it replaces (a painted object cell takes the original 480 to 840 T; the Layer 2 copy of a cell about 250 T, won back by copying at 28 MHz) and waits out the rest: target 1.00. The game loses frames of its own (about a quarter of the 8,700 waits measured at stage 0 took more than one frame), so time saved must be given back.
- Hook memory: one RAM page at slot 1 (paged by MMU, so its variables may be written; none in the alternate ROM): the ROM's 0x3D00-0x3FFF for the character printer (0x6E0F reads 0x3D00-0x3ECF, nothing else of 0x2000-0x3FFF but the random reader) and the hooks. Interrupts stay on: the ROM's routine at 0x0038 uses slots 0 and 2 only, the stack is at 0x5D38-0x5D5A (slot 2); Layer 2, shadow and colour cells are mapped at slot 3 and only inside a hook. NextREG select read and put back.
- Next pages: hook 1, ROM copy 1, shadow and flags 1, colour cells 20, Layer 2 6.
- Not free: 0x5B00-0x5BFF (read), 0x5C7B-0x5CE1 is the only gap never touched besides text; the start-up tail as in stage 0 (0x5C7B).
- Blitter evaluation: CPU: 64-byte cells, below the crossover; the scroll's 5,280 bytes a step are not contiguous on the ULA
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
- Not reached: ending, pause, controls page; a phone or door scene outside the recording.
- Not understood: none in the drawing code; the names of some people.
- Rooms: not forced: one map, and the recording shows most of it.
- Design asks: effects, outlines, colour none
- Controls: Q, A, O, P and letters; Kempston by K on the menu page (0xEABC): kept.
- Pace start: 200-205:N; 1300-1305:N; 2560-2561:0
- Pace keys: P
- Pace pass: 0xEA80
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: start path of this game only, kept here for stage A1] worked: the start keys were found by running the snapshot in the simulator and saving screens; two story screens stand before play and only the first can be cut short.
- [local: this game's story screens only, no shared lesson in it] failed: start keys guessed two seconds apart landed in the second story, which ignores keys; found by saving a screen every few hundred frames.

- [local: the design was modelled before a card was chosen] worked: a model of the cell composer, run beside the game's own on eight frames, gave 0 wrong pixels and the look sheet at once; it also showed that 43 % of the figure cells have scenery in front, which decided Layer 2 against sprites
- [local: tiles were taken as the unit of a figure's outline] failed: the first plan kept one outline plane per tile; counting showed 97 tiles whose outline differs from picture to picture, so the cells are kept per picture and place; cost minutes
- [kb lesson.composer-last-loop-registers] worked: the sister game's place for the clean cell (background fill) holds here too, but scenery in front must be laid over both columns

## Friction
- reuse: [none: no missing shared part met]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: scratch screen-shot and gap scripts outside the checkout]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.virtual-read: planned (the random reader)
- patch.preserve-r: planned
- patch.restore-speed: planned

## Lesson use
- lesson.composer-last-loop-registers: used in the design
- lesson.bulk-look-layer2-overlay: read (the look reads a Layer 2 picture)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures on a Layer 2 ring, made where the game makes its cell).
