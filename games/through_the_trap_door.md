# Through the Trap Door (48K, flip-screen arcade adventure with large characters)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B1 passed; B2 is open. Inputs: the recording's own start state (through_the_trap_door.z80, MD5 631e6546eb65366b2f2e514d1982732e, cut from the recording), a person's recording (MD5 33240064eb8bdfb332b9f3554dfd347c, 99,729 frames, all four levels and the ending, read whole at A1), the file to process: Through the Trap Door (1987)(Piranha).z80 (MD5 da98f4e6f9b1c48aff52187f1a10d966: the same moment, saved as the ROM's interrupt routine began). Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## Snapshot and start (0b)
48K; PC 0xBAB3 (the menu's key read); IM 1, DI, I = 0x3F; border 1 (the file to process: PC 0x0038 with a return to 0xBAB3). BASIC loader lines present (USR 63000, USR 34200). Plain: tail at 0x5B00 (converter default, checked safe); simulated boot: OK.
- Start keys (tested in a free run of the listed snapshot): S at the menu starts play. The menu lists Z left, X right, A forward, Q back, C Berk/Drutt, P pause, R restart, K new keys, J Kempston. The recording's player redefined them (N left, M right seen on its menu).
- Recording proof: 130/136 chunks of Through the Trap Door (1987)(Piranha).z80 in the recording's start RAM (96%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: large multi-cell characters (Berk, Drutt, creatures, objects) composed as whole cells with scenery in a buffer, not pixel sprites. The picture does not scroll: each room is a fixed screen (seen on the sheets), redrawn from a cell map about 7 times a second (2107 passes of 0xD312 in 15001 frames). Clash: the survey measures cells repainted in another ink in 25.4% of frames (whole cells, not pixel clash).
GATE: CHECK - 1 CALL site to a screen writer never reached (attribute only). Real play: rooms, Berk, Drutt, creatures; the recording's later frames (18000 to 33000) are play too.
- Open call 53953 -> 53968 (0xD2C1 -> 0xD2D0): none. attribute-only: draws no pixels; machine search: 732533 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 5 bytes away at 53948 (0xD2BC); prompts answered: 84. Disposition: fallback: it colours cells outside the room as its sister call 0xD2B4 does (0xD2D0), into bank 5 and both maps; no hook touches it
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD312 (called only from 0x870C) walks a run-length list from 0xEF80 / 0xF7C0 (chosen by 0x85DF) and writes attributes and, through 0xD380, the cells; 0xD380 copies one 8-byte cell (99% of pixel bytes), sources 0x6940-0x72BF. 0xD2D0 is a second attribute writer. No interrupt accepted in 15001 frames. Self-modified operands: 0xB3DD, 0xB4A1.
- inferred: the two buffers at 0xEF80 and 0xF7C0 are the new and last cell maps (0xD335 compares them, so only changed cells are drawn). Berk (big, blue) is the main player; Drutt (small) is the other character the C key selects.
- settled at A1: composed by 0xB3B3 from the object lists (Patch plan); the whole recording was replayed there.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, of the cell kind: a figure's cells replace the scenery's whole cells, so pillars, walls, floor and other figures get black squares round it (26,362 of 120,240 figure cells in every fifth pass, 22 %, stand on drawn scenery). No figure takes a scenery ink: every cell carries the figure's own colours; only the paper is taken over, on solid red walls. BASIC: no. Edition: 48K, Piranha 1987. In play: yes.
- Nearest finished game: none. trap_door (same maker) is the older form of the same drawing (two cell maps, diff, cells of set, tile and colour): analysed and set aside 2026-11-14, nothing built; its sketch (scenery on the ULA, figures as an overlay) is carried out here with Layer 2. popeye and flunky are of the same family.
- Structure (read in code): main loop 0x8686-0x8747, no interrupt, no wait: the processor sets the pace, 13,730 passes in 99,729 frames, 5 to 9 frames each. A pass: logic, 0xD216 empties the new map, 0xB34B composes it, 0xD312 draws what differs from the old map, 0x8731-0x873F swaps the maps (0x85DF, 0x85E7).
- Maps 0xEF80 and 0xF7C0: 32 x 22 cells of 3 bytes: tile set, tile, colour. Set 0 = black cell; set 0xFF = outside the room, never touched (0xD2D0). Colour bit 7 = tile turned round (0x6996 table), bit 6 = solid cell. Tile pixels: address table 0x6978 + 2 x set, + 8 x tile. BRIGHT is always set (0xD380). Row 22 and 23 of a drawing go past the map's end (into the other map, or to 0x0000 in the ROM): left as it is; so no RAM page may lie at slot 0.
- Objects: list at (0x85BC), one a level (0xA88A, 0xAB78, 0xADC7, 0xB073): scenery records of 6 bytes, then 0xFE, then records of 13 bytes, 0xFF ends. +0 room (0x85AA is shown), +1 layer (drawn from 0x85B6 down to 1), +2 picture address, +4 row + 100, +5 column + 100, +8 type, +10 bit 7 = a figure (moves, can be carried, or lives). 13-byte records without bit 7 are scenery too.
- The composer 0xB3B3 walks a picture: tile, colour, step; codes from 0xEC up are commands (table 0xB4A4: set, colour, sub-picture, repeat, random choice, animation). Colour rule 0xB3FD-0xB41F: a paper of its own stays; none = the paper of a solid cell below, else black.
- Proof of this reading: a model made from the logged cells gives the game's screen (rows 0-21) to the pixel in 12 scenes of all four levels (3007 to 97987): 0 pixels wrong.
- Routine 0xB3B3: figure plotter. Evidence: 0xB3F0 LD (DE),A
- Routine 0xD380: screen copier. Evidence: 0xD3AC LD (DE),A
- Routine 0xD312: attribute writer. Evidence: 0xD376 LD (IX+$00),A
- Routine 0xD216: erase. Evidence: 0xD225 LD (HL),A
- Routine 0xBA5D: character printer. Evidence: 0xBA62 LD (HL),A
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: Layer 2 back picture shown by one register, written by the copper below the picture); patch.pace-limiter (hook.faster_than_original true: the map clear and the composer at 28 MHz, waited out); patch.restore-speed. Rejected: optimise.pattern-cache (no sprites); patch.scratch-redirect (the game keeps its own screen); patch.layer2-scenery-ring (no scroll); patch.preserve-r (no LD A,R; R is put back anyway).
- Decision Layer 2, not sprites: figures lie on the cell grid, in several colours each, up to 185 cells at once (median 46) and up to three deep; with cells on an 8 pixel grid 185 cells need 50 to 70 patterns of 16 x 16, and a set prepared while another is shown needs twice that: more than the 128 of 4 bits. Scenery drawn after a figure also cuts it. One Layer 2 picture has no such limit and no order to keep.
- Design, screens: the game goes on drawing its whole picture into its own screen (bank 5), unhooked, in its own time with its own memory waits. The machine SHOWS bank 7 instead (port 0x7FFD bit 3, the lock lifted for the write), which holds the scenery alone, with Layer 2 (figures) over it. Every byte of game memory and screen stays the original's, so nothing the game reads can change (0xD156-0xD163 reads colours, 0xD3A2 the colour just written).
- As built, a pass: 0x8706 (`h_clear`) empties the map at 28 MHz and opens the pass's list. 0xB359 (`h_scan`) searches the object list and lets the game's own code compose each object, at 28 MHz, and tells figure (bit 7 of byte 10 of a 13-byte record), player (type 0x1F) or scenery. 0xB424 (`h_cell`), after each cell, notes place (IX), cell, set, tile and colour byte. 0x870C (`h_pass`), before the game draws: scenery into a map of its own (bank 7 gets the cells that differ), figure cells into chains (with the scenery drawn over them); Layer 2 cells that differ from the back picture (two passes old) are made; then the time saved is waited out. 0xD366 (`h_row`), in the game's own drawing when 6, 14 and 22 rows are drawn: Layer 2 and bank 7 change together, below the television's picture (a new room's scenery is drawn aside first and copied ahead of the beam).
- As built, when the picture changes (`plan`): the original brings a pass in from the top down over two or three television pictures. The hook works out from the two maps and the T-states of the game's copy when each row with a figure is drawn, and changes its picture with the last but one of them (never before the first): each figure appears, moves and goes in the original's picture or the one next to it. If that is before the game's drawing, it falls into the wait. Where the rows spread over four pictures or more (a big new room), the change comes in two parts: the copper changes NR 0x12 at a row border, new picture above, old below, until the second part. While time is owed, the game's hidden drawing runs at 28 MHz to the next place with something to do; what is gained too much is waited out there (`fastq`).
- As built, cells: a figure cell once drawn is kept (16 pages, 1,983 cells) and copied afterwards; in the time waited out more are drawn before they are needed; a cell of the same tile in another colour is drawn aside.
- As built, 0xB41F is NOT hooked: the game reads 0xB41E-0xB422 as data (0xD26F, the window of a room, ten times in the recording).
- As built, a game's first pass: the map pointer is 0 there and the game composes into the ROM: the original shows an empty room for that pass, so does the build.
- A figure cell: ink pixels in the cell's ink, bright; a paper of its own in that colour over the whole cell; black pixels inside the body black; the rest clear. Which black pixels are inside is made at build time: every picture is walked through its commands (`walk`), each branch, and filled from outside (`picture_mask`); table by place and tile, 1,700 of figures and 800 of scenery. 68 figure places have another mask in another pose (an arm against the body, a neighbour's outline): what all poses share is kept. A cell an object draws twice counts once, the last (the game replaces it). No place that stands in the recording is missing (2,404 kinds, 3.6 million cells).
- Scenery in front (3,805 of 124,000 cells: 0xAB0C, 0xAD86, 0xB253, 0xB2C8, 0xB2D5, 0xB2E2, 0xAB19, 0xB2A1, 0xB316 and few others): its ink and closed inside hide the figure, its open black shows it (same table).
- Default 1: met: every record with +10 bit 7 set is a figure, shown solid, on Layer 2 in place of hardware sprites, for the reason above; all callers of 0xB3B3 come from 0xB37F.
- Default 2: met: scenery, doors, webs, panel (skulls and time, rows 22-23) and texts stay on the ULA.
- Default 3: met: the original's order: layer from 0x85B6 down, list order inside a layer, scenery between figures kept.
- Default 4: met: colours are the game's own, a byte for each cell of the picture, never from the screen: skeleton, ghost, skull bright white, Drutt yellow, bats green, spiders red, monsters as drawn. Berk's body dark white by the player rule, the game's blue as the option; all his other colours stay.
- Default 5: met: figures show as long as the original shows them, counted row by row with the beam: the picture changes in the pass in which the game draws it, with its own rows; where the game fills or recolours the screen without a pass, the hook shows bank 5, which is the original's picture.
- Hide 0xD191: the original keeps its figures +0 frames (recording; nothing moving at its one call, 0xB6F7 after the last scene): all colours filled for the menu, bank 5 shown and Layer 2 off there
- Hide 0xD150: the original keeps its figures +22 frames (recording): the first instruction of each round of 0xD14F, reached from 0x8F09 (some changes of place, the end of a level) and 0xD207 (not in the recording): the colours of all cells run on for 7 or 21 rounds, figures too; the hook shows bank 5 for it, so nothing is taken off
- Hide 0xD2CD: the original keeps its figures +7 frames (recording): the end of a room change; the old picture stands until the next pass draws, there and here; Layer 2 is left alone there, the hook only counts the cells outside the new room and notes that all scenery is new
- Player colour: game ink 1, bright 1: Berk's cells hold colour 0x01 or paper 0x08 in the picture data, bright from 0xD380 SET 6
- Player figure: frame 92092, 36,120-91,171: Berk, type 0x1F, moved by the keys (record at (0x85C0)); key C gives the keys to Drutt, type 0x12 (record at (0x85C2)), yellow in the game
- See-through effect: no: a cell replaces what is below it (0xB3EB LD (DE),A)
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour, inside the figure's own cells (20 % of it would fall outside them and is left out, as scenery starts there in the original too). NXC option `No figure outlines`, off
- Figure colours: game: Berk, Drutt, bat, spider, worm, ghost, skeleton, skull, monster, truck, key, weight, seahorse: each cell of a picture has its own colour byte in the picture data (0xB3FA LD A,(IX+$00))
- Attribute squares: none left: figure colours go to Layer 2 only, bank 7 holds scenery colours
- Types (all looked at, one sheet; L = level): 0x01, 0x04 small bugs L1; 0x02, 0x09 balls L2; 0x03, 0x07, 0x08 bowls L4; 0x05, 0x06, 0x0A, 0x0B small things L3; 0x0C weight L3; 0x0D-0x0F seahorses L3; 0x10 one-eyed yellow L2; 0x11 key; 0x12 Drutt; 0x13, 0x15 skulls; 0x14 truck L4; 0x18 worm; 0x19 caterpillar L2; 0x1A big face L3; 0x1B-0x1D spiders on threads L1; 0x1E several (bat L1, claw on a chain L3, long neck L4); 0x1F Berk (with wings, arms and all poses); 0x24 skeleton L4; 0x28-0x2E eyes or rings L4.
- Paint names from the start: RECOLOUR (type names above, body colours), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map on bank 7).
- Clean scenery: not: on Layer 2
- Smooth redesign: not a scrolling game; steps between two passes are possible later (figures are known by record and place), but the game runs without interrupts, so they would have to be drawn inside a pass.
- Draws 0xB3EB-0xB3F0, 0xB41F: cells of the new map: figures sprite (shown on Layer 2), scenery stays.
- Draws 0xD225-0xD229: the new map emptied, erases.
- Draws 0xD18E: maps emptied, erases.
- Draws 0xD2D0, 0xD2D7-0xD2D8: cells outside the room, stays (bank 7 gets the same colour).
- Draws 0xD376-0xD382, 0xD3AC-0xD3C4: changed cells to bank 5, stays (0xD366 hooked for the change of picture only); the panel's own calls (0xB8E9) are copied to bank 7.
- Draws 0xD173: colours run on at 0x8F09, stays (bank 5 shown).
- Draws 0xD19A-0xD19B: all colours filled, erases.
- Draws 0xBA62-0xBA75: characters: menu, score line, HOME SWEET HOME, stays (copied to bank 7).
- Event first start: menu (bank 5), S, 0xD27F, first pass, on the game's own screen; Layer 2 from its end on (after a colour run too).
- Event menu: none, 0xD191 at 0xB6F7.
- Event room change: figures stay until the next pass is drawn (0xD27F at 0x8893 and 0xD4CB).
- Event lost life: the game has no lives; the skull row in the panel is the time (0x85A2).
- Event game over: "YOUR TIME IS UP" (0xB851, row 22): figures stay under it, the game waits for a key (0xBB46); not reached in the recording, forced beside the original (unit_tests).
- Event second game: through 0x8686 and the menu, reached (frame 99534).
- Event pause: key P (0xBB15, 0xBB46): figures stay, nothing is drawn.
- Event box: none.
- Event pick-up: a thing in the hands is a record moved with the figure, Layer 2 as before.
- Event level end: 0x8F09: colours run on, then the next level's room (frames 22808, 41257, 64428, 98661).
- Event ending: HOME SWEET HOME printed over the last picture (0xB86D, frame 99114): figures stay, wait for a key; a character printed over a figure takes the figure's cell off Layer 2, as in the game's own picture.
- Reads its own picture: no: the maps are read by 0xD312 and 0xD216 only and stay the original's.
- Timing: the map clear (69,038 T) and the composer (60,000 to 420,000 T) run at 28 MHz; the hooks measure on the video line how long the composer took and wait out what it would have taken at 3.5 MHz (how much faster this machine is: four map clears timed at the first pass). Time over is owed to the next passes. A pass comes out within 1,300 T of the original's 350,000 to 630,000 T; the first pass of a room owes up to 2 frames.
- Hook memory: page 24 at slot 1 for good (code, variables, the list of 544 cells, the ROM's 0x3D00-0x3FFF for 0xBA6C); the same bytes stand in the ROM image behind it, because the 0x7FFD write puts the ROM back for one instruction. Page 43 (code) at slot 2 and data pages at slots 3, 5, 6, 7 inside h_pass only, with interrupts off. Slot 0 stays the ROM, slot 4 the stack.
- Next pages: 24 and 43 code, 15 a new room's scenery before it is shown, 25-28 maps and cells, 29-31 colour tables, 32-39 index, 40-41 masks, 42 pointers, 44-55 Layer 2 twice, 56-71 drawn cells, 14 bank 7
- Interrupts: off, as the game sets them at its start (DI at 0x8685) and as in the recording. The file to process starts inside the ROM's interrupt routine, whose EI leaves interrupts on for the whole game. That routine writes SET 5,(IY+1) at a new key, through the game's own IY: with that file as it is a key press can change the game's data (seen: 2 layers of room 1 became 34, 0xAB27, and every pass took half as long again; Berk drawn behind bricks), in the original as in a build. The build from that file therefore goes on from the routine's return address with interrupts off (`apply`); the hooks still work with interrupts on (unit_tests).
- Design asks: effects, colour differs
- Controls: keys can be chosen in the menu, Kempston by J: kept.
- Pace start: 100-110:S
- Pace keys: X
- Pace pass: 0xD312
- Not reached: time running out; rooms the player did not visit; four pictures only the game's tables name.
- Not understood: none in the drawing code.
- Rooms: the recording plays all four levels to the end; every room of the level in memory is also forced beside the original (unit_tests).
- Blitter evaluation: CPU: a pass clears 2 x 2,112 bytes and copies about 40 cells of 64 bytes (2,600 bytes, one row of 8 at a time, clear pixels skipped); a new room copies 6,336 bytes once, in 72 lines; rows of 8 are below the crossover, and the simulators do not run the DMA
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9938 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 11 figure(s), never read at any moment (first frame 1011 (build frame 1007) at (35, 155): the outline has another colour in each sprite: one figure, or two side by side); holes in 5 figure(s) the original never shows in the same place and pose (frame 411 (build frame 408): 2 open pixel(s) at (217, 154)); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 8 of 11 figure(s), never told from the scenery in the sprite's place and pose (first frame 411 (build frame 408) at (203, 143)); 1 figure(s) with a closed plain region, body or hole? Look (frame 411 (build frame 408): the figure at (120, 70), 2,4-6,11 in it: `- Figure mask: NAME frame all 2,4-6,11 hole|body: <evidence>` settles it); 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole passes: at every pass of the recording's first 22,880 frames (3,231 passes, levels 1 and 2, 66 room changes, the colours running on) the build's registers (all but R) and all game memory at the map copy are the original's; bank 7 is the scenery alone and Layer 2 the figures of a model made from the original's own cells (5,191,024 figure pixels), no difference. 73 more places over the whole recording and the four ends of a level, 7 passes each: no difference.
- Masks: every cell that stands in the whole recording (3.6 million, 2,404 kinds of place and tile) has its mask.
- Not in the recording, forced beside the original (unit_tests) in all four levels: every room, both colour runs, the fill for the menu, YOUR TIME IS UP, the score line, HOME SWEET HOME, the first pass without a map, interrupts on, speeds 1 to 3, every part of the frame.
- Beam: Layer 2 and bank 7 change between two pictures (line 192 to 300), in the midst of the game's drawing; the scenery is drawn at least 30 lines ahead of the beam (a new room is drawn aside first and copied).
- Bytes used: the start-up tail 0x5B00-0x5B38 is never read, written or run in the whole recording (99,729 frames); of the patched bytes (0x8706, 0x870C, 0xB359, 0xB424, 0xBA59, 0xB8E9, 0xD150, 0xD191, 0xD2CD, 0xD366) none is read as data. No other byte of the game's memory is used.
- Visible colour: method: the 704 colour cells of bank 7 after every pass against the scenery alone; 2,274,624 cells checked; 0 hold a figure colour; the original had 101,196.
- Figures against the original's, picture by picture, with the beam in the model (all 276 room changes, 47 runs of the colours and the ending of the recording): 11,117 rows with a figure that changed: 6,280 in the same television picture, 4,026 one earlier, 810 one later, 1 row two later, none more. No gap, no figure over a picture that is not there, no flash of the game's own blue Berk at a room change. The game has no lives, so no death.
- In the engine: a row three pictures off fails, or more than one in 200 two off; in the forced cases, which partly start cold, one in 50 (3 of 339).
- The build made from the file listed for the game: played in the emulator from cold beside this build and the plain one, 1,740 frames with the same keys, two room changes: the same events at the same time; only the small creatures wander differently.
- Pace: emulator meter (it has the 48K's waits on screen memory) 0.9938 over 600 updates, busy third 0.9933, quiet third 0.9936; simulator 1.00, from equal states 0.999.
- Divergence check: no divergence in 220 passes; the build and the original play the same game to the byte.
- Look moment 1: same room; Berk solid, dark white, Drutt solid before him; bat over a brick, which shows between its wings (a black square in the original); no holes, no trails
- Look moment 2: same; skeleton and skull hang before the yellow pillar, which shows through the ribs; HELP bubble whole; Drutt at the open trap door, worm on the floor, whole
- Look moment 3: same; Drutt solid beside a brick that the original cuts off; trap door shut, floor as in the original
- Look moment 4: same; Berk (eyes shut in this pass), Drutt over a brick, worm in front of Berk's foot, all solid, colours clear

## Lessons
- [local: a model of the cells before any card] failed: the first model drew holes in Berk: cells with a paper of their own are body, not background; the picture showed it at once, the data has the colour byte that tells them apart
- [local: figure or scenery told by one bit] worked: bit 7 of byte 10 of the 13-byte records divides figures from scenery in all four levels; checked against the pictures of every type
- [local: bank 7 shown by a 48K game] worked: showing bank 7 with the clean picture while the game draws into bank 5 untouched keeps all its memory and time; proved at B1: the game's memory and registers equal the original's at every pass
- [kb lesson.do-nothing-build-answers-first] worked: a build that only copied the screen to bank 7 and showed it answered the design's first question in ten minutes and showed at once that interrupts are on in the listed file
- [kb lesson.hook-site-read-as-data] failed: the hook place 0xB41F of the design is read by the game as data; only the scan of the patched bytes over the whole recording showed it; warning sign: a table pointer (0x85C8) near code
- [kb lesson.snapshot-in-rom-isr-turns-interrupts-on] failed: the design said that no interrupt runs (true of the recording): the listed file starts inside the ROM's routine and leaves them on; warning sign: PC 0x0038 in the notes
- [local: time of a long game routine] worked: the game's composer run at 28 MHz and its original time waited out, scaled by a gauge of the machine's own speed (the map clear, whose time is known), holds every pass within 0.3 %
- [local: a time estimate for the picture change] failed, then worked: fitted by eye it was up to 300 lines off in full rooms; counted from the T-states of the game's own loop it is within 25 lines of 1,500
- [local: this game's own picture language walked branch by branch] worked: a small interpreter of the game's picture language found every cell the recording draws (0 of 2,370 missing) and 260 more, so no picture falls back to a black box

## Friction
- reuse: [none: a free-run preview with a key schedule to find start keys]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: a shared, busy PC]
- hand-rolled: [none: runner dis and refs covered the reading]
- scratch: [none: a note-filling script, dropped]

## Technique use
- patch.display-atomic-switch: used: h_pass changes Layer 2 and bank 7 together between two pictures of the beam
- patch.pace-limiter: used: `pay`, a wait of its own (the composer's time is scaled by the machine's measured speed)
- patch.restore-speed: used: NR 7 read at the map clear and given back by h_clear, h_scan, h_pass; read again by the panel hooks

## Lesson use
- lesson.clash-by-layer-and-no-clash: used (the sister game)
- lesson.bulk-look-layer2-overlay: helped (the look reads a Layer 2 picture)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: scenery alone in bank 7, figures on Layer 2, the game draws into bank 5 as ever).
- 2026-12-24 stage B1 (hooks, engine, verify against a model made from the original's cells).
