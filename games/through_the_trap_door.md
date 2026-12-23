# Through the Trap Door (48K, flip-screen arcade adventure with large characters)

## Next session
Stage: A1 (design) closes with this check; B1 is open. Inputs: Through the Trap Door (1987)(Piranha).z80 (MD5 da98f4e6f9b1c48aff52187f1a10d966), a person's recording (MD5 33240064eb8bdfb332b9f3554dfd347c, 99,729 frames, all four levels and the ending, read whole at A1). Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 56 (0x0038, ROM) with a return to 0xBAB3; IM 1, DI, I = 0x3F; border 0. BASIC loader lines present (USR 63000, USR 34200). Plain: tail at 0x5B00 (converter default, checked safe); simulated boot: OK.
- Start keys (tested in a free run of the listed snapshot): S at the menu starts play. The menu lists Z left, X right, A forward, Q back, C Berk/Drutt, P pause, R restart, K new keys, J Kempston. The recording's player redefined them (N left, M right seen on its menu). Only S was tested.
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
- Routine 0xB3B3: back buffer writer. Evidence: 0xB3F0 LD (DE),A
- Routine 0xD380: screen copier. Evidence: 0xD3AC LD (DE),A
- Routine 0xD312: attribute writer. Evidence: 0xD376 LD (IX+$00),A
- Routine 0xD216: erase. Evidence: 0xD225 LD (HL),A
- Routine 0xBA5D: character printer. Evidence: 0xBA62 LD (HL),A
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: Layer 2 back picture shown by one register, written by the copper below the picture); patch.pace-limiter (hook.faster_than_original true: 0xD216 at 28 MHz, 69,038 T each pass, always the same); patch.restore-speed. Rejected: optimise.pattern-cache (no sprites); patch.scratch-redirect (the game keeps its own screen); patch.layer2-scenery-ring (no scroll); patch.preserve-r (no LD A,R; R is put back anyway).
- Decision Layer 2, not sprites: figures lie on the cell grid, in several colours each, up to 185 cells at once (median 46) and up to three deep; with cells on an 8 pixel grid 185 cells need 50 to 70 patterns of 16 x 16, and a set prepared while another is shown needs twice that: more than the 128 of 4 bits. Scenery drawn after a figure also cuts it. One Layer 2 picture has no such limit and no order to keep.
- Design, screens: the game goes on drawing its whole picture into its own screen (bank 5), unhooked, in its own time with its own memory waits. The machine SHOWS bank 7 instead, which holds the scenery alone, with Layer 2 (figures) over it. Every byte of game memory and screen stays the original's, so nothing the game reads can change (0xD156-0xD163 reads colours, 0xD3A2 the colour just written).
- Design, a pass: 0xB37F (the object's CALL) notes scenery or figure and the type. At 0xB41F, the end of each cell, the hook reads set, tile and colour: scenery goes into a third map (own page), a figure cell into a list (cell, picture place IX, set, tile, colour); a scenery cell after a figure on the same cell is noted too. After 0xD312 (hook at its CALL 0x870C) the lists become pictures: Layer 2 cells that differ from the back picture (two passes old: both lists kept) are made in a 64-byte cell, back to front, and sent; bank 7 cells whose scenery changed are drawn; then the copper gets the new Layer 2 bank for the next frame.
- A figure cell: ink pixels in the cell's ink, bright; a paper of its own in that colour over the whole cell; black pixels inside the body black; the rest clear. Which black pixels are inside is made at build time, by filling from outside each whole picture; table by picture place (IX): 982 places met in the recording, 40 have two different masks because an arm moves by itself: the one seen most is taken. A place not in the table is drawn as the original does, the whole cell (list them at B1 from the pictures' data).
- Scenery in front (3,805 of 124,000 cells: 0xAB0C, 0xAD86, 0xB253, 0xB2C8, 0xB2D5, 0xB2E2, 0xAB19, 0xB2A1, 0xB316 and few others): its ink and closed inside hide the figure, its open black shows it (same table).
- Default 1: every record with +10 bit 7 set is a figure, shown solid, on Layer 2 in place of hardware sprites, for the reason above; all callers of 0xB3B3 come from 0xB37F.
- Default 2: scenery, doors, webs, panel (skulls and time, rows 22-23) and texts stay on the ULA.
- Default 3: the original's order: layer from 0x85B6 down, list order inside a layer, scenery between figures kept.
- Default 4: colours are the game's own, a byte for each cell of the picture, never from the screen: skeleton, ghost, skull bright white, Drutt yellow, bats green, spiders red, monsters as drawn. Berk's body dark white by the player rule, the game's blue as the option; all his other colours stay.
- Default 5: figures stay as long as the original shows them: Layer 2 changes only when a pass is drawn; where the game fills or recolours the screen without a pass, the hook shows bank 5, which is the original's picture.
- Hide 0xD191: the original keeps its figures +0 frames (recording; nothing moving at its one call, 0xB6F7 after the last scene): all colours filled for the menu, bank 5 shown and Layer 2 off there
- Hide 0xD14F: the original keeps its figures +22 frames (recording): 0x8F09 (63 times in the recording: some changes of place, and the end of a level) and 0xD207 (not reached): the colours of all cells run on for 7 or 21 rounds, figures too; the hook shows bank 5 for it, so nothing is taken off
- Hide 0xD27F: the original keeps its figures +9 frames (recording): room change; the old picture stands until the next pass draws; Layer 2 is left alone there
- Player colour: game ink 1, bright 1: Berk's cells hold colour 0x01 or paper 0x08 in the picture data, bright from 0xD380 SET 6
- Player figure: frame 92092, 36,120-91,171: Berk, type 0x1F, moved by the keys (record at (0x85C0)); key C gives the keys to Drutt, type 0x12 (record at (0x85C2)), yellow in the game
- See-through effect: no: a cell replaces what is below it (0xB3EB LD (DE),A)
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour, inside the figure's own cells (20 % of it would fall outside them and is left out, as scenery starts there in the original too). NXC option `No figure outlines`, off
- Figure colours: game: Berk, Drutt, bat, spider, worm, ghost, skeleton, skull, monster, truck, key, weight, seahorse: each cell of a picture has its own colour byte in the picture data (0xB3FA LD A,(IX+$00))
- Attribute squares: none left: figure colours go to Layer 2 only, bank 7 holds scenery colours
- Types (all looked at, one sheet; L = level): 0x01, 0x04 small bugs L1; 0x02, 0x09 balls L2; 0x03, 0x07, 0x08 bowls L4; 0x05, 0x06, 0x0A, 0x0B small things L3; 0x0C weight L3; 0x0D-0x0F seahorses L3; 0x10 one-eyed yellow L2; 0x11 key; 0x12 Drutt; 0x13, 0x15 skulls; 0x14 truck L4; 0x18 worm; 0x19 caterpillar L2; 0x1A big face L3; 0x1B-0x1D spiders on threads L1; 0x1E several (bat L1, claw on a chain L3, long neck L4); 0x1F Berk (with wings, arms and all poses); 0x24 skeleton L4; 0x28-0x2E eyes or rings L4. Names by eye, provisional.
- Paint names from the start: RECOLOUR (type names above, body colours), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map on bank 7).
- Clean scenery: not: Layer 2 holds the figures
- Smooth redesign: not a scrolling game; steps between two passes are possible later (figures are known by record and place), but the game runs without interrupts, so they would have to be drawn inside a pass.
- Draws 0xB3EB-0xB3F0, 0xB41F: cells of the new map: figures sprite (shown on Layer 2), scenery stays.
- Draws 0xD225-0xD229: the new map emptied, erases.
- Draws 0xD18E: both maps emptied, erases.
- Draws 0xD2D0, 0xD2D7-0xD2D8: cells outside the room, stays (bank 7 gets the same colour).
- Draws 0xD376-0xD382, 0xD3AC-0xD3C4: changed cells to bank 5, stays; the panel's own calls (0xB8E9) are copied to bank 7.
- Draws 0xD173: colours run on at 0x8F09, stays (bank 5 shown).
- Draws 0xD19A-0xD19B: all colours filled, erases.
- Draws 0xBA62-0xBA75: characters: menu, score line, HOME SWEET HOME, stays (copied to bank 7).
- Event first start: menu (bank 5), S, 0xD27F, first pass; figures from its end, drawn by 0xD380 and Layer 2.
- Event menu: figures none, 0xD191 at 0xB6F7.
- Event room change: figures stay until the next pass is drawn (0xD27F at 0x8893 and 0xD4CB).
- Event lost life: the game has no lives; the skull row in the panel is the time (0x85A2).
- Event game over: "YOUR TIME IS UP" (0xB851, row 22): figures stay under it, the game waits for a key (0xBB46); not reached in the recording, read in code.
- Event second game: through 0x8686 and the menu, reached (frame 99534).
- Event pause: key P (0xBB15, 0xBB46): figures stay, nothing is drawn.
- Event box: none.
- Event pick-up: a thing in the hands is a record moved with the figure, Layer 2 as before.
- Event level end: 0x8F09: colours run on, then the next level's room (frames 22808, 41257, 64428, 98661).
- Event ending: HOME SWEET HOME printed over the last picture (0xB86D, frame 99114): figures stay, wait for a key; no figure stands behind the text.
- Reads its own picture: no: the maps are read by 0xD312 and 0xD216 only and stay the original's. The no-trace trial with the map writer is no answer: without its cells 0xD312 is quicker and the runs part in time.
- Timing: 0xD216 at 28 MHz frees about 58,000 T of a pass of 350,000 to 630,000 T; the cell hook costs about 20 T a cell (100 to 300 cells), the pictures 41 changed cells in the middle, 91 in 95 of 100, 284 at most: about 800 T each. What is left over is waited out, a debt of a busy pass is paid in the next ones (0xD21F next; the diff 0xD327 is a third of the pass and may run faster too if it must). The original draws into bank 5 itself, so its memory waits need no model. Waits checked on a machine model with contended memory.
- Beam: the original draws 150,000 to 190,000 T (2 to 3 frames) while the picture is shown, so figures come in from top to bottom; in the build Layer 2 changes between two frames.
- Hook memory: one RAM page at slot 1 by MMU (variables may be written there; nothing in the alternate ROM); it carries the ROM's 0x3D00-0x3FFF for 0xBA6C. ROM code never runs, interrupts stay off. Layer 2, bank 7 and tables are mapped at slot 2 or 3 inside a hook only (stack 0x8654-0x867A, slot 4).
- Next pages: hook 1, third map and lists 1, masks and place table 6 to 8, Layer 2 twice 6, bank 7's first page.
- Showing bank 7: port 0x7FFD bit 3 (the toolkit's picture reader knows it; a write also resets slots 0, 1, 6, 7: map the hook page again) or NR 0x69 bit 6. abadia_del_crimen shows bank 7 too.
- Design asks: effects, colour differs
- Controls: keys can be chosen in the menu, Kempston by J: kept.
- Pace start: 100-110:S
- Pace keys: X
- Pace pass: 0xD312
- Not reached: time running out; rooms the player did not visit; pictures only behind them.
- Not understood: none in the drawing code.
- Rooms: not forced: the recording plays all four levels to the end; every record of the four lists is read above.
- Blitter evaluation: CPU: single cells of 64 bytes, below the crossover; the first full clear of both pictures may use DMA
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: a model of the cells before any card] failed: the first model drew holes in Berk: cells with a paper of their own are body, not background; the picture showed it at once, the data has the colour byte that tells them apart
- [local: figure or scenery told by one bit] worked: bit 7 of byte 10 of the 13-byte records divides figures from scenery in all four levels; checked against the pictures of every type
- [local: the gain was named from a count] failed: the count of coloured cells said that figures recolour pillars; the cells show that they replace them, so the gain is the black squares, less than it looked
- [backlog] worked: showing bank 7 with the clean picture while the game draws into bank 5 untouched keeps all its memory and time; to be proved at B1
- [local: the free-run menu sheet gave this game's key list and start key] worked: S from the listed loader snapshot reached play.

## Friction
- reuse: [none: a free-run preview with a key schedule to find start keys]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: a shared, busy PC]
- hand-rolled: [none: runner dis and refs covered the reading]
- scratch: [none: a note-filling script, dropped]

## Technique use
- patch.display-atomic-switch: planned
- patch.pace-limiter: planned
- patch.restore-speed: planned

## Lesson use
- lesson.clash-by-layer-and-no-clash: read (the sister game)
- lesson.bulk-look-layer2-overlay: read (the look reads a Layer 2 picture)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: scenery alone in bank 7, figures on Layer 2, the game draws into bank 5 as ever).
