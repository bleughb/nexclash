# Nosferatu the Vampyre (128K, isometric adventure in three parts: rooms, objects, companions)

Techniques: `patch.scenery-edge-masks`, `patch.display-atomic-switch`, `patch.preserve-r`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Both recordings verified whole; JNext and OverSpec looked at.

## Snapshot and start (0b)
128K; PC 31963 (0x7CDB); IM 1, DI, I = 0x3F; up to 22 bytes below the interrupted SP; border 0. Plain: part1_start.nex: tail at 0xB200 (256 zeros no instruction reads, writes or runs in the whole recordings of both parts; the survey's 0x6411 is level data of rooms the recording never enters, and part 2 is loaded over it); 0x5B00-0x5BFF kept (36 bytes the game reads there, first 0x5B01); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 110/156 chunks of Nosferatu the Vampyre (1986)(Piranha).z80 in the recording's start RAM (71%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: Jonathan and other people and creatures walk about isometric rooms. GATE: CHECK - 6 CALL sites to the top plot routines never reached by the person's recording (3 then reached by the machine, 3 read in code). Clash: no squares, but every figure has the room's one ink: people, beasts and things are lost in the floor pattern (measured 0.3% of frames).
- Controls: N up, M down, Z left, X right
Start: 1 on the menu (Play NEW game); the screen then shows the first room. N, M, Z, X moved Jonathan in the simulator; 1 2 3 are read always; 6 7 8 9 0 and 5 8 7 6 0 are the joystick tables; Kempston port 0x1F is read too (0x950A). SYM is fire in the key table (0x955D), read in code only, not seen to act. Keys can be redefined from the menu.
- Open call 30646 -> 32530 (0x77B6 -> 0x7F12): code-only. the survey reads rectangle filler from a code signature (read the code), 71496 pixel / 8937 attribute bytes; machine search: 272589 frames explored from 7 start(s); nearest code run: 19 bytes away at 30665 (0x77C9); prompts answered: 28. The delete path of the typed-text routine (0x7759-0x77C9), read in code. Disposition: fallback - 0x7F12 is the character printer, here deleting a letter of a file name on the save and load pages: no figure is on show there (0x7F8A, hooked, took them off); not hooked, NOPped or moved; disassembly: 0x77B6, 0x77BE, 0x77C3 CALL 0x7F12 with a control code in A
- Open call 30654 -> 32530 (0x77BE -> 0x7F12): code-only, searched as above. Disposition: fallback - 0x7F12 only deletes a typed letter here, not hooked (see 30646)
- Open call 30659 -> 32530 (0x77C3 -> 0x7F12): code-only, searched as above. Disposition: fallback - 0x7F12 only deletes a typed letter here, not hooked (see 30646)
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xA976 writes 93% of the pixel bytes (5525 calls, 7 callers); 0x8117 and 0x81D4 write attributes. 11213 interrupts in 15001 frames (IM 2, I = 0xFC in play). Bank 5 on show throughout, no 7FFD write. 40 operand bytes rewritten at run time (0xA0A0-0xA5CD). R is read for random numbers. 34 code bytes differ from the listed file, all written by the game itself.
- settled at A1 (Patch plan): who draws a person, and parts 1 and 2 (whole recordings of both). unknown: part 3, if there is one.

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: a room has one ink, so 1 to 10 people and beasts and up to 10 things have the colour of floor, walls and furniture, and telling them apart is the gain: sprites, a colour each. BASIC: no. Edition: 48K game in a 128K state, no paging; parts 1 and 2 are loaded one after the other over the same code. In play: yes, both. Relative: none, compared by content with seven other isometric games.
- Seen: the whole recordings of part 1 (26,950 frames, 42 room entries, Jonathan) and part 2 (23,582 frames, 41 room entries, Lucy). The code of both parts is the same byte for byte; only the level data (0x5D8A-0x731A) and which way pictures lie differ.
- Structure (read at A1): a room is four lists of nodes, drawn in this order: 0x5C1E (behind the left wall, only for boxes left of x 128), 0x5C22 (behind the right wall, only right of it), 0x5C1A (the room, back to front, sorted by 0x9C7D when a node moves), 0x5C26 (in front of all). One turn (0x7E21) moves each creature: 0x95A6 takes the box of its old and new place and calls 0x9FEB, which draws that box anew: 0xA7CB floor and walls into the buffer at 0xFA00 (20 bytes a line, 4 pixels a byte), 0xA098 every node that touches the box, 0xA976 buffer to screen. The turn ends when three interrupts have passed (0x7ECB).
- Node: +0/1 next, +2/3 before, +4 picture (bit 7 mirrored), +5 x in 2-pixel steps (0xA1: not in view), +6 width, +7 bottom line counted from below, +8 height, +9 to +14 its box in the room, +17 kind. The driven person's node is at (0x5B42): 0x5B44 Jonathan, 0x5B78 Lucy; 0x5BE0 is Nosferatu.
- Pictures: address 0xB300/0xB380, height 0xB400, width in bytes 0xB480; bit 7 of the last two tells which way a picture lies now: the plotter turns the stored picture round when the other way is asked for (0xA4CC CALL 0xAD34). Lines go from the feet up. A byte is 4 pixels: high half XOR low half = lit, both halves 0 = nothing there, both 1 = black.
- Which nodes are figures: by the picture number, not by the kind: people and beasts who stand in the next room are nodes of kind 1 like furniture and never move. Figures: 0x28-0x2B rat, 0x2C-0x2F spider, 0x30-0x3E man, 0x40-0x46 woman, 0x48-0x52 Nosferatu, 0x54-0x5A dog, 0x5C-0x5F bat; things: 0x1A-0x1F, 0x21-0x27, 0x60-0x63 (loaf, bowl, bottle, key, lamp, lit lamp, stake, gun, sword, crucifix, axe, deeds, boots, box, garlic). Scenery that stays: 0x19 candlestick, 0x20, 0x5B ladder, chairs 0x01-0x04 (they can be moved, but are furniture and fill no square).
- Routine 0xA4A9: figure plotter. Evidence: 0xA561 LD (HL),A
- Routine 0xA976: screen copier. Evidence: 0xAAA6 LD (DE),A
- Routine 0xA7CB: rectangle filler. Evidence: 0xA7FA PUSH HL
- Routine 0x8117: attribute writer. Evidence: 0x8167 LD (HL),A
- Routine 0x7F12: character printer. Evidence: 0x7F4A LD (HL),A
- Chosen at A1: patch.scratch-redirect (render.target.back_buffer true: 0xA561 LD (HL),A; plot.call_target_redirectable true: 0xA0CD CALL 0xA4A9 is the only place that draws a room's node; screen.gameplay_reads_figure_pixels false: the trial below; the plotter gets an empty picture, so its time and the turning of pictures stay the game's); patch.scenery-edge-masks (what stands in front of a figure is cut out of it; here at run time with the game's own plotter); patch.pace-limiter (heavy rooms run slower than three frames a turn in the original: that time is kept). Rejected: patch.preserve-r is a rule kept, not a card (0x7E39, 0x7E46, 0x8B32, 0x8B52, 0x9423, 0x94AC, 0x94B8, 0x9612, 0x9656, 0x9698, 0x96B1, 0x9759, 0x9777, 0x97CE, 0x97F7, 0x880D LD A,R: choices); patch.xor-shadow (0xA55F AND (HL), 0xA560 OR E: mask and picture); optimise.pattern-cache (each figure owns its patterns, at most 40 of 16 x 16 on show).
- As built (B1; the design's hooks 1 and 2 are gone): the pictures of all figures are emptied in the game's memory (0xCF78-0xD02F, 0xD090-0xE65D, 0xE74E-0xE8FB). A zero byte leaves the buffer as it is, so the plotter runs the same instructions and the room comes out without figures, at no time a node; the turning of stored pictures (0xAD34) turns zeros.
- As built, hook e_box (0xA090, CD 76 A9): the copier runs at 28 MHz; then all four lists are walked. A figure whose node touches the box (the game's own test, 0xA0A0) is made anew: ready 16 x 16 patterns, both ways round, less what the scenery nodes after it cover (1-bit masks in four shifts, made at build time). A touched figure whose picture, place and scenery in front are the same as before (a sum over those nodes) keeps its patterns. Lists behind the walls: cut at x 128, or at the box's edge when the box reaches past it, as the original draws. The order of the sprites is the order of the nodes. A figure no longer in a list or in view loses its sprites. The rest of the copier's time is waited out on the video line; time over is a debt.
- As built, e_irq (0x7ED8): the new sprites are switched together above the picture (or in e_box's wait, lines 193-239). An interrupt inside a hook runs the game's handler at the game's speed; its lines do not count for the hook.
- As built, e_black (0x8213): all figures forgotten, their sprites still on show; each of the 32 strips of the next room makes one figure. e_colour (0x8167) writes the colours row by row as the game does, e_row (0x8176) looks on in the rows below: the sprites are switched when the writing passes the beam, so a figure comes and goes with its cells; not passed in this picture: when the beam has left it. Off in a dark room. e_wipe (0x7F8A): a text page's clear in the game's order, the clip window cuts the sprites below each wiped row of cells. e_icon (0x9ED2, 0x9F2E): the thing in a hand gets its picture back for the panel.
- As built, no variables in the alt ROM: the state page is at slot 0 inside a hook only; data pages at slot 6. R is handed back as the original leaves it, with an interrupt inside the hook too: e_box adds the handler's count to the value it writes (the game reads R); only one that comes in its last 30 bytes is missed, R then off by a few, nothing else.
- Proof of the model (A1): 644 moments of both recordings: 2,438 figures, 37 pixels differ, all at x 128 where the lists behind the walls end; settled at B1 (cut as the original draws).
- Sprite memory: at most 10 people and beasts and 10 things on show; 80 of 128 patterns.
- Time (measured, B1): the copier takes 173 to 588 T a line by width (8 to 40 pixels), 14,000-24,000 T for a figure's usual box, twice what the design thought; the hook's work fits in it. JNext, turns in 900 frames, original and build: five people 76 and 74, three people 216 and 218, spider room 223 and 230.
- Interrupts: IM 2, 0xFDFD to 0x7ED8: counts frames (0x5B19) and plays the tune (port 0xFE) at 3.5 MHz always. The plotter turns interrupts off for each picture (0xA558 DI).
- Room build: 0x8205: colours to black (0x8213), 32 strips of 32 x 48 (0x9DE1, through 0xA03C), colours on (0x8226). Hook 1 notes the figures; the sprites are made after the last strip and shown at 0x8226.
- Hook memory: alt ROM image 1 at 0x2800, state page 21, data pages 40-55. 0xFA00-0xFBFF is the game's buffer.
- Reads its own picture: no: both recordings run whole a second time with every figure picture zeroed: memory from 0x5B00 up equal but the pictures, the buffer (0xF8FC-0xFB9D) and dead stack bytes.
- Figure buffer: 0xFA00-0xFBFF: drawn by 0xA4F5-0xA7CA, 0xA7FA-0xA7FA, 0xB0CB-0xB0CB; copied by 0xA976-0xA976: rooms are composed without figures
- Default 1: met: people, beasts and things are sprites, solid, cut by what stands in front of them.
- Default 2: met: rooms, furniture, candlesticks, frame, texts, panel with its icons stay on the ULA.
- Default 3: met: the game's own drawing order and its own pictures as masks.
- Default 4: met: one fixed calm colour a kind (RRRGGGBB, table in the build), black outline: driven person dark white B6; men green 14, women magenta A2, Nosferatu dark red A0, dog brown 8C, rat grey 92, bat slate blue 6F, spider teal 12, things old gold B4. Rooms are bright ink on black. Provisional.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0x8213: the original keeps its figures +0 frames (recording, both parts, 80 visits): the colours turn black next; the sprites go in that writing (0x8167), not here.
- Hide 0x7F8A: the original keeps its figures +0 frames (recording): the wipe itself; the sprites go with it.
- Hide 0x8176: the original keeps its figures +2 frames (recording): the same colour writing, rows 15 to 21.
- Hide 0x8167: the original keeps its figures +2 frames (recording): the calls with a colour one can see hide nothing; ink = paper (the black before a new room, a room without light) takes the sprites off as the rows turn dark.
- Hide 0xA090: the original keeps its figures +3 frames (recording): the box's copy takes off only a figure whose node has left the lists or the view, and the original's same copy wipes it; all others stay.
- Beam 0x7ED8: sprites change at line -60, or at lines 193-239 in e_box's wait; never inside the picture; on and off with the colours, where the writing passes the beam. At every room change and wipe of both recordings no figure stands over a cell the original shows dark. Known limit (both repairs took more figures off too early): when a room's black starts at video lines 0-16, 242-247 or 304-310, a figure in the top rows stays one picture longer, at most 33 cell-lines (1,389 of 18,582 swept starts; 0 of the 83 recorded). The unit case `black` allows only that, never at a recorded start.
- Cells that hide a figure: while a room is built all its cells are black on black; 0x8120 has a second way (colour number 0x0F, a dark room without lamp or axe: colour 0x0F of its tables): never in the recordings; forced on an emulator: the same black room in both, the figures come with the lamp. The sprites are shown only if the colour written at 0x8167 has ink and paper that differ.
- Texts over the room: none; names and panel lie in rows 21 to 23, below it.
- Figure colours: by type: one shape, two kinds: the driven woman or man (node at (0x5B42)) and others with the same pictures; the person the player drives is dark white; in part 2 the keys 1, 2, 3 change the driven person (Jonathan, Lucy, Van Helsing), and white goes with him at the next box
- Attribute squares: none left: the game colours no cell for a figure
- See-through effect: no: mask and picture (0xA55F AND (HL), 0xA560 OR E); the default (solid) stands
- Colours kept: #0091B6, #916D00, #9191B6, #6D6DFF: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Player colour: dark white: the original gives him none of its own: every figure takes the room's one ink
- New feature: people, beasts and things each have their own colour
- Player figure: frame 10052, 72,98-92,134: node 0x5B44, the driven person ((0x5B42)); the box is his picture at the node's place
- Figure outline: mask: the pictures carry their own black outline, 1 pixel, kept as it is; where a lit pixel has none (spider legs, stake, gun) the build adds it, up, down, left, right; black pixels inside (hair, folds) stay. NXC option `No figure outlines`, off
- Holes: both halves 0: open (between legs and arms)
- Items: the things are sprites in one colour; the key (picture 0x1D) is all black in the original and old gold here, with an outline; in the hand they are icons on the panel, as in the original
- Paint names from the start: RECOLOUR (jonathan, lucy, man, woman, nosferatu, dog, rat, bat, spider, thing), COLOURS, colour_identity, scenery_map (furniture pictures 0x00-0x18 by number, floor 0x7B-0x7E, walls 0x64-0x79).
- Figure parts: body 1, inside (the picture's own black) 2, outline 3 (added pixels; a painted outline colour also takes the black edge); names kind or kind:picture (hex), no `player` (he is a man's or woman's pictures); patterns lie off the 128-byte grid, so dress_figures, not paint_figures; round trip: nexclash/figpaint.check on the built .nex (passes, off and on again is the build byte for byte); 12 entries free. outline 0 takes the added pixels only; all of it is the option `No figure outlines`.
- Controls: N up, M down, Z left, X right, SYMBOL SHIFT takes, drops and fights; keys can be chosen in the menu, a joystick too (port 0x1F read at 0x950A): kept.
- Rooms: not forced: two whole recordings, 83 entries. Pictures never seen as a node: 0x21, 0x25, 0x48, 0x4E, 0x5A, 0x61.
- Clean scenery: possible: rooms from node lists: the ULA holds the room without figures all the time
- Smooth redesign: no scrolling. Figures step 2 pixels every 3 frames or more; they could glide where nothing stands in front.
- Blitter evaluation: CPU: 200 to 390 pattern bytes a frame on average in blocks of 128, below the crossover (at most 22 patterns a box); two thirds go out through a mask, byte by byte, which a transfer cannot do.
- Draws 0xAA47, 0xAA5D, 0xAA73, 0xAAA6, 0xAABC, 0xAAD2, 0xAAE8, 0xA9FF, 0xAA15, 0xAB1C, 0xAB32, 0xAB48, 0xAB5E, 0xAB74, 0xA9CE: buffer to screen, by width, stays, with the clean room.
- Draws 0xA561, 0xA585-0xA58B, 0xA5AF-0xA5BC, 0xA5E0-0xA5F3, 0xA617-0xA631, 0xA655-0xA675, 0xA699-0xA6C0, 0xA6E1-0xA70E, 0xA72E-0xA762, 0xA781-0xA7BB: nodes into the buffer, by width: figures: sprite; furniture and icons: stays.
- Draws 0xA7FA-0xA803: buffer cleared, erases.
- Draws 0xB183-0xB185, 0xB19D-0xB1A3, 0xB1BB-0xB1C5, 0xB1DA-0xB1E8: floor into the buffer, stays.
- Draws 0x8167-0x8179, 0x8190-0x81A6, 0x81D7-0x81DB: a room's colours, stays; black: sprites off.
- Draws 0x7F4A-0x7F5C, 0x7F89-0x7F8A, 0x7F12-0x7F14, 0x7F34, 0x7F9C, 0x7FE8-0x7FEE: texts and page clear, stays; at a page clear the sprites go.
- Rewritten in the drawing code: kept SP, the box, the box for walls, the mirror bit (0xA0A1-0xA0BC, 0xA573-0xA71C, 0xA807, 0xA8B5, 0xA8DD, 0xA94D-0xA967, 0xABF4). None lies in a hooked instruction.
- Event first start: page clear, room build; figures shown at 0x8226.
- Event menu: figures none.
- Event room change: black for 34 to 50 frames, by 0x8213; figures go and come with the colours of their cells.
- Event lost life: none; health is the coffin on the panel. Killed: 0x7AEB, page "You have been killed": figures go with the wipe at 0x7F8A (reached on an emulator in part 2: the same page, no sprite left; the next game starts right).
- Event game over: as above.
- Event second game: as the first start.
- Event pause: not found.
- Event box: none.
- Event pick-up: 0x8E07: node taken out, box drawn anew: the sprite goes in that pass; the icon is drawn on the panel.
- Event level end: "Congratulations you have escaped from the castle. Now load part two": page, figures none (forced on an emulator: the same page, no sprite left).
- Event ending: "Congratulations you have killed Nosferatu" (forced on an emulator: the same page, no sprite left): page, figures none.
- Not understood: none. Not reached in the recordings: the end pages, a dark room (all forced on an emulator, equal), the tape load of part 2.
- Parts: two (the menu of the game knows PART#1 and PART#2), no third. Part 2 is one tape block, 0x5B00-0x75EF: it writes no picture, no hook site and no start-up tail, so the build of part 1 plays part 2 when it is loaded from tape by the game itself; the converter also takes a snapshot of part 2 (its whole recording is verified). A saved game is the same block.
- Look moment 1: yellow bathroom, Jonathan dark white in the original's place and pose, cut by the fireplace as there; two teal spiders free on the floor, whole
- Look moment 2: the same place; one spider near the fireplace's step, one at the back; nothing left where they were; room and panel as the original
- Look moment 3: two spiders free, whole, all legs; Jonathan stands behind the fireplace as in the original
- Look moment 4: two spiders free on the floor; they walk by chance, so they stand elsewhere than in the original
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 20-22:1; 110-206:X; 210-300:N
- Pace keys: N, M, Z, X
- Pace pass: 0x7E21
- Pace third: quiet 0.8983: drift: screenshots of both, updates 20 to 580: one room, Jonathan at the same places, but the spiders elsewhere at each, and from update 100 the coffin fills in the original only (13eda9b7).
- Pace same state: no keys keep the random movers alike (one dog room: dog elsewhere; quiet 0.982, whole run 2.3 % faster). State for state (both recordings, simulator) a box takes 165 T more of 46,584 (+0.35 %). Longest interrupt gap 101 against 81 ms: not explained, the runs differ.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-29, pace 0.9831 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 301, (118, 98): look there); h not judged: the gaps of 3 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 601 (build frame 666) at (184, 94)); 4 moments, pace 0.98 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 0.98 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: this game's key tables only] worked: reading the key tables at 0x955D-0x9581 as (row, ignore mask) pairs gave the keys, and a keyed free run proved them.

- [local: figures told apart by the kind byte of their node] failed: people standing in the next room are kind 1, like furniture; whole figures missing in 102 of 337 moments of part 2; now by picture number. Cost: 30 minutes. Warning: the kind changes with what a thing does.

- [kb lesson.empty-the-graphics-replay-the-recording] worked: the figures' pictures are emptied once in the game's memory instead of a flag and an empty source at every node, though this plotter masks: a picture byte holds two halves and a zero byte is open, so zeros leave the buffer as it is. The panel's two hand icons use the same pictures and get theirs back for the call. 24,723 boxes of both parts give the original's memory.
- [card patch.scenery-edge-masks §Probe and stop] worked: in a back to front composer the scenery nodes AFTER a figure are its mask: their solid pixels, one bit each, ready in four shifts, cut the figure's patterns at the end of each box. After every one of 24,723 boxes the converted screen under its sprites was compared with the original's screen: no pixel differs, but where the original's own picture is torn.
- [kb lesson.tail-place-needs-no-reader-either] failed: the survey proposed a start-up tail at 0x6411 that no instruction touched in one recording: level data of rooms never entered, and the tape block of part 2 (0x5B00-0x75EF) is loaded over it. Warning: it lies between the room tables. Cost: none, a scan of both parts and of the loader showed it.
- [card patch.scratch-redirect §Use / do not use] failed: planned a hook at every node to give the plotter an empty source; zeros in the picture data need none. Cost: none.
- [local: the game's own copier was timed too low at the design stage] failed: 6,300-10,900 T for a box's copy in the design, 14,000-24,000 T for a figure's usual box. Warning: a mean of few boxes.

- [kb lesson.pace-clock-race] failed: a wait that polls the video line kept two numbers (last line, lines gone); an interrupt between the two writes made the wait count 57 lines twice, once in 64 cases. Fixed: interrupts off for the two writes alone (70 T at 28 MHz). Warning: a counter that says "an interrupt came" is read before the writes it guards. Cost: 50 minutes.

- [local: the unit cases of this engine after its switch was moved] failed: the first counted check of the repaired build failed on the test's own cases, not on the build: one asked for the sprite switch at the hook's return, one drew a picture whose bytes another picture had just turned round. Warning: rerun changed verify code by hand first.
- [local: this game writes a room's colours from the top while the beam runs] failed: sprites switched on and off at the call showed figures over a dark room for a frame at 14 of 53 room changes and took them off a frame early at a page, found by an independent frame-by-frame test. Now switched where the writing passes the beam. Warning: a check at the hook's return never sees the beam.
- [local: room colours written while the beam runs] failed: two repairs of the late black (see Beam) took figures off early at recorded starts; not kept.

## Friction
- reuse: [none: no missing piece noticed]
- retries: [local: at B2 check; cost 1 attempt; faults of this engine's unit cases, plus stops at precheck and look while repairing]
- environment: [none: no workaround used]
- hand-rolled: [none: the toolkit had what each step needed]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.scenery-edge-masks: used: masks of the scenery the game draws after a figure, in four shifts, cut its patterns
- patch.preserve-r: used: R handed back exactly by every hook, with an interrupt inside too
- patch.display-atomic-switch: used: all new sprites switched in one burst above the picture
- patch.pace-limiter: used: the copier's own time waited out on the video line, time over kept as a debt

## Lesson use
- [none: no shared lesson read beyond the list the survey prints]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: rooms composed without their figures, sprites cut by the nodes after them).
- 2026-12-23 stage B1 (first check), 2026-12-24 stage B2 (first check).
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
