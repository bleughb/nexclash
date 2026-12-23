# Avenger (48K, top-down ninja maze with a scrolling tile view)

Techniques: `patch.scratch-redirect`, `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed 2026-12-24, beta 1. Next: a board test; B3 (whole recording, stamp) is optional.

## Snapshot and start (0b)
48K; PC 41805 (0xA34D); IM 1, DI, I = 0x3F; up to 0 bytes below the interrupted SP; border 0. Plain: avenger.nex: tail at 0x8600 (0x8140-0x86FF is blank and was not read, written or run in the whole recording; the survey's 0x5C00 is the picture of a thing); 0x5B00-0x5BFF kept (pictures); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 142/188 chunks of Avenger (1986)(Gremlin Graphics)(128K)[aka Way of the Tiger 2].z80 in the recording's start RAM (76%; needs 81): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png: the ninja in the middle of the play window and other figures over scrolling scenery; a
free run from avenger.z80 moves them). GATE: OK, every CALL site to the top plot routines in code that ran was reached; no
open call site (open_calls.json sites empty). Screen writers that never ran (31, survey.md "UNPROVEN") are not covered.
- Colour clash: low (2.0% of frames show a repaint in another ink). A figure's cells keep the scenery tile's attribute, so
  the figure takes the background colour: the gain is a fixed figure colour and a smoother view (original pace).
- File to process: the listed .z80 is a 128K-mode snapshot (hardware mode 3, PC 0xA493); the recording starts in 48K mode
  and proves it (142/188 chunks). One differing code byte (0xA3C0) is written by the game itself (operand at 0xA3BF).
- Controls (tested in a free run of the recording's snapshot, contact sheet): menu 3 = cursor joystick, then 0 = start;
  in play 5 6 7 8 move, 0 fires (read from the recording; 6 and 7 seen moving the view). Menu also offers 1 keyboard,
  2 Kempston, 4 Interface II (not tried).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: what the survey saw is settled in the Patch plan below: routines, records and pictures were read there.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, strong to the eye: a figure is composed into tiles that keep the scenery's colour, so on black floors the ninja and the beasts are a green, cyan or yellow net in a net of the same colour, and on grass and boards they are black on dark texture. BASIC: no. Edition: 48K game (the listed file is a 128K-mode snapshot of it), one load. In play: yes. Relative: none known.
- Seen: the whole recording, 83,166 frames: all 21 levels (0xB188 = 0 to 20), the last screen and the page after it. Interrupts are never on.
- Structure (read at A1): one pass is 0xA0D4-0xA15D. 0xA4BB: 0xCA51 sorts the seven records by the line of their feet (list at 0xCACD), 0xA4F2 composes each into private tiles, 0xA7AE copies the view (0xB27A) and puts the map back, 0xC47C thinks for the beasts, 0xB8CD moves the message.
- Record (28 bytes; seven from 0xAE6A): +0/1 x and +2/3 y in the level in pixels, +6/7 picture, +8/9 mask, +10 step of the walk, +11 way it looks (bit 1: mirrored, bit 7: stands still), +12 height in cells, +13 low 3 bits width in cells, +15 first private tile, +16 not 0: in use.
- Who is who: record 0 (0xAE6A) the ninja, 32 x 32 (the keys write its +11 at 0xACAB); records 1 to 3 beasts, bursts and smoke, 24 x 24; records 4 and 5 things that lie about (chest, key, scroll, bottle and so on), 16 x 16; record 6 the thrown star, 16 x 16.
- Pictures, cells row by row, 8 bytes a cell, picture then mask: ninja 21 at 0x5EC0-0x73BF; beasts 0x73C0, 0x74E0, 0x7600, 0x7720, 0x7840, 0x7960, 0x7A80, 0x7BA0 (table 0xD3B1, two steps each), 0x7CC0 and 0x7DE0 (in no table, never drawn), burst 0x7F00, smoke 0x8020 (two steps each); things 15 at 0x5B00-0x5EBF. The step is added by 0xADF8: BC mask, DE picture come back ready.
- What a pixel means: mask 1 and picture 1: ink; mask 1 and picture 0: paper; mask 0: scenery (a few single pixels of the burst's neighbours have picture 1 there: they turn the scenery over; dropped). A figure is a body of ink with a ring of paper one pixel wide and details of paper inside.
- Routine 0xA4F2: figure plotter. Evidence: 0xA551 LD (HL),C
- Routine 0xB2A8: screen copier. Evidence: 0xB2BF LD (IY+0),A
- Routine 0xD24C: attribute writer. Evidence: 0xD274 LD (HL),A
- Routine 0xD214: attribute writer. Evidence: 0xD221 LD (HL),0; runs first at frame 15,801 of the recording, 24 times in all (whole recording replayed)
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0xA551 LD (HL),C puts private tiles into the map, 0xB2BF copies them; plot.call_target_redirectable true: 0xA5C5, 0xA818, 0xAB6D CALL 0xADF8 are the only places where a picture address is made; screen.gameplay_reads_figure_pixels false: the trial below; the target is taken out of the map for the length of the copy); patch.display-atomic-switch (hook.updates_visible_image true: 0xB2BF; view and sprites change in one gap below the window); patch.pace-limiter (the original's copy time waited out); patch.preserve-r (0xAD4F, 0xC812, 0xC8E6, 0xC9A7, 0xD2FA, 0xD3A7, 0xDA25 LD A,R: choices). Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (mask and picture, 0xA82B OR (HL), no XOR figure on the screen); patch.attribute-shadow (0xA55C copies the tile's own colour, no figure colour); optimise.pattern-cache (at most 7 figures: each owns its patterns and loads them when its picture changes); patch.pixel-ownership (the ink would stay on the ULA in the scenery's colour).
- Design, hook 1 (e_pic; three sites, 3 bytes each: 0xA5C5, 0xA818, 0xAB6D, all CD F8 AD): calls 0xADF8 itself (it may beep and steps the walk) and notes IX and DE, the picture, in the hook's table. The composer runs in full, with the real picture, so every register, R and all memory stay the original's (the A1 plan gave it an empty picture: 800 bytes of tiles and the other set of registers then differed at every pass).
- Design, hook 2 (e_copy at 0xB297, CD A8 B2; e_post at 0xB29A, 3A A6 D2): the patterns of new pictures are sent to the slots not on show; the map gets back the bytes the composer kept (record +4/5 cell, +20/21 buffer, the last figure first, as 0xA7B1 does after the copy), so the copier meets no figure; then, while the beam is between lines 120 and 240, below the window (lines 8-119), the sprites, their colours, the clip window and the game's own copier 0xB2A8 at 28 MHz (about 57 lines). e_post puts the figures' tiles into the map again (numbers from +15 up, the first figure first), gives DE and HL' the last cell's tile as the original's copy leaves them, and waits until that copy would have ended: 100,300 T with memory waits (99,426 to 100,929 at 24 copies in 12 places, CMIOSimulator; JNext 100,263).
- Colours of the copy: the original writes them only when 0xD2A6 is 0; if not, IY is 0 and it writes 322 bytes from address 0 into the ROM: the hook's page is not at slot 0 while the copier runs, so they go nowhere, as in the original.
- Which figures: the records in the order the composer takes them (list at 0xCACD), as hook 1 noted them in this pass. Place on the screen: (x and 0xFFFE) - 8 * column + 40, y - 8 * row + 8, with column and row from (0xB275) - 0xDD9F = row * 96 + column.
- Sprite memory: 4-bit patterns, 128 at most. The pictures would need 84 + 96 + 15 = 195, so they stay in a bank and are sent when a record's picture changes: two sets of 4 patterns for each of records 0 to 3, two sets of 1 for records 4 to 6: 38 patterns, 22 hardware sprites at most. The set not on show is written, then shown. Mirrored by the sprite's own bit (a 24-wide picture moves 8 pixels then: its spare column changes sides).
- Pace: hook 1 adds 613 T a figure; hook 2 takes that off its own wait (figures counted). All other code runs at 3.5 MHz as before, its beeps too. The passes last 2.3 to 5 frames.
- Hook memory: stubs in free ROM bytes of the ROM copy at 0x386E, code, tables and all variables in a Next page at slot 0 while a hook runs, pictures in banks 13 and 14 at slot 1 while they are sent. Nothing in the game's RAM but its map, for the length of the copy. The start-up tail at 0x8600. No variables in 0x2000-0x3FFF of the ROM copy.
- Reads its own picture: no. The whole recording was run twice, the second time with every picture and mask zeroed (0x5B00-0x80FF): at every 200th frame all memory from 0x8100 up was equal but the private tiles' pixels (0xF4E0-0xF7D7), the stack's dead bytes and, on the end pages, the kept copy of the panel.
- Own bytes of the build: none: at every pass all memory and every register, R included, are the original's.
- Default 1: met: ninja, beasts, bursts, smoke, things and the star are sprites, solid; the composer has one caller (0xA4DC) and three places that take a picture.
- Default 2: met: floors, walls, doors, gratings, torches, water, frame, panel, texts stay on the ULA.
- Default 3: met: the order of the list at 0xCACD (feet lower on the screen: in front). No scenery is drawn over a figure anywhere: walls and door frames lie under them in the original too.
- Default 4: met: one fixed colour a kind from a table in the build: ninja dark white; axe man 0x73C0 bright red, hunched beast 0x74E0 bright magenta, swordsman 0x7600 bright cyan, ogre 0x7720 yellow, serpent 0x7840 bright green, spider 0x7960 magenta, bone man 0x7A80 bright white, robed man 0x7BA0 bright blue, burst bright yellow, smoke and star bright white. The ink of the picture takes the colour, details and ring are black; burst, smoke and star the other way round, as the game shows them on every floor: light, with their own thin black lines. No screen cell is read. Provisional.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0xCD16: the original keeps its figures +1 frames (random keys and recording): the screen is wiped from the top, sprites go at the start of the frame. All ways out of play lead here (0xA187, 0xA1A8, 0xDB3A, 0xDB68, 0xCC53, 0xCBED). Other ends of a figure: the record's +16 goes to 0 (a beast after burst and smoke, a star that hits, a thing taken): it is not composed and not shown at the next copy; a text or the closing picture over it.
- Hide 0xD248: the original keeps its figures +0 frames (recording): the picture is closed. Before that it closes column by column from both sides (0xD214), 11 steps with a beep each: the sprites' clip window follows each step (0xD236 CALL 0xBF32): after step n columns 5+n to 27-n are left.
- Opening: the next view opens from the middle: 0xD29A CALL 0xBF32, seven steps: with D steps left rows D to 15-D show, the clip window follows.
- Beam 0xB297: sprites change right before the copy, between lines 120 and 240, never inside the window.
- Cells that hide a figure: ink equals paper only in the closed parts of the picture (colour 0, the clip window covers them) and for single steps while the whole picture's inks run round on the last screen (0xDB6E); 11,759 views of the recording looked at.
- Texts over the window: 0xBC1C prints into rows 7 and 9 while the figures stand: "KWON HAS REPLENISHED- YOUR ENERGY!" (0xA2C0, 0xA2C8), "YOUR CONSTANT CALLS HAVE ANGERED KWON" (0xA29D, 0xA2A5), "KWON IS WAITING" for the pause (0xA255). In the original the letters cover the ninja. Hook 3 (e_text at 0xBC1C, 08 E5 D9): if HL lies in rows 1-14 and sprites are on show, the cells of the text are cut out of the figures' patterns (in slots of their own, shown below the window); the next view copy sends them whole again.
- Item colours: 0xDB02 (called at 0xB27A) steps the ink of the private tiles of records 4 and 5 (0xDCA5, 0xDCAE) through black, blue, red, magenta, one a pass, and keeps the paper of the floor: on black floors the thing is a coloured square. Every thing that lies there, a star too, takes the same four inks at the same step (0xDB35) on a white body; the view copy meets no private tile, so the floor keeps its colour. A star in flight is record 6: no writer touches its colour.
- Figure colours: game: chest, key, scroll, bottle, a star on the floor, the other things of records 4 and 5: 0xDB14 OR C and 0xDB15 LD (HL),A write their four inks; the ninja in the last scene: 0xDB82 LD (HL),A runs the ink of every cell round. All writers of the tile colours over the whole recording: 0xA55C (a figure's tiles take the floor's), 0xDACA (gates and lifts), 0xDB15-0xDB2F, 0xCA11-0xCA25 (a level's own)
- Attribute squares: none left: the things' cells keep the floor's colour in the hook's copy
- See-through effect: no: mask and picture (0xA82B OR (HL), then 0xA82D XOR (HL)); the default (solid) stands
- Player colour: dark white
- Player colour, look at it: on the white floors (half of the levels) dark white is seen but weak, for the ninja's picture is a chequer; bright red is on no floor or wall. Built as the NXC option `Ninja bright red` (the axe man then takes red, not bright): two bytes of the hooks' colour list; dark white stays the default until a person chooses.
- Player figure: frame 9654, 116,54-137,79: record 0xAE6A, the one the keys write to (0xACAB LD (0xAE75),A); the box is the ink of its picture at the record's place
- Figure outline: mask: the ring of paper round the body; its pixels above, below, left and right of the ink are the outline, 1 pixel, black, one colour for all; ring pixels that touch the ink only diagonally are left out. Burst, smoke and star have none of ours: their own lines are the edge. All 60 pictures looked at on a sheet. NXC option `No figure outlines`, off
- Holes: the game's own: ink and paper inside the ring are solid, gaps between legs and arms with mask 0 stay open
- Items: chest, key, scroll, bottle and the rest are sprites; the coloured block where the level map holds a gate or lift is scenery (tile colours 0xDC09-0xDC11, 0xDACA) and stays
- Paint names from the start: RECOLOUR (ninja, axe_man, beast, swordsman, ogre, serpent, spider, bone_man, robed_man, burst, smoke, star, thing), COLOURS, colour_identity, scenery_map (tiles 0xF000 with colours 0xDC00, level blocks 0xC02C).
- Controls: menu 1 keyboard, 2 Kempston, 3 cursor joystick, 4 Interface II, 0 start; the Kempston choice is the game's own and is kept. In play 5 6 7 8 and 0 with choice 3; 1 pauses, 2 calls Kwon.
- Clean scenery: possible: scrolling tiles: the ULA holds the scenery alone after every view copy
- Smooth redesign: possible: the view moves by whole cells (8 pixels) with the ninja, one step a pass, a pass 2.3 to 5 frames; the ninja stands still in the middle but near the level's edges. Level map 96 x 48 codes at 0xDE00, unpacked by 0xB1A5 from 24 x 12 blocks (0x8700 + 288 a level) of 4 x 4 codes at 0xC02C; tile pixels 0xF000, colours 0xDC00. Only 0xB2A8 draws the window. The fast copy leaves about 0.8 frame of each pass idle: room for a view half a step on, on Layer 2, sprites half a step with it.
- Blitter evaluation: CPU for the view copy (tile lookups cannot be a block copy); DMA for the patterns, at most 7 x 512 bytes a pass and usually under 1,500 (docs/DDMA.md)
- Draws 0xB2BF-0xB2E1: the view copy, stays, with clean tiles.
- Draws 0xD274-0xD27D: opening picture, stays, clip window follows.
- Draws 0xD221-0xD227, 0xD23F: closing picture, stays, clip window follows.
- Draws 0xDB82: inks of the last scene run round, 400 turns: the figures' ink with them (e_turn 0xDB72, e_run 0xDB89: the turn is cut in two at the ninja's middle, there his colour changes); black details stay. On the emulators his colour is the step before for one single frame in 55 of 385 frames (OverSpec) and 68 of 389 (JNext): the beam can be past him when the sweep comes by.
- Draws 0xA268: the pause text's ink, stays.
- Draws 0xB8E6-0xB92E: message bar under the window, stays.
- Draws 0xBC3D-0xBC91: texts and digits, stays; in the window they cut the figures.
- Draws 0xBCD1-0xBCDA, 0x9FEB-0x9FF6: window blackened and panel put back at the start of a game, stays.
- Draws 0xCBAB, 0xCC14-0xCC1B: energy signs on the left, stays.
- Draws 0xBD4B-0xBD5B, 0xBDBD-0xBDC1, 0xBDE5, 0xBE00, 0xBE1B, 0xBE63: faces on the right, their colours, and the object in the panel, stays.
- Draws 0xCCB6-0xCCCD, 0xCD07-0xCD23: menu page and wipe, stays.
- Draws 0xA173-0xA17E: panel kept in the map's memory at the end of a game, stays.
- Draws 0xA551, 0xA56B-0xA579: private tiles into the map, clean tile copied, stays as it is; out of the map while the view is copied.
- Draws 0xA5EE, 0xA612, 0xA636, 0xA65A, 0xA67E, 0xA6A2, 0xA6C6, 0xA6EA, 0xA70C-0xA791: figure shifted, first line and last bytes: sprite; its tile is not shown.
- Draws 0xA82F-0xA8A6: figure on a cell edge: sprite; its tile is not shown.
- Draws 0xA96F, 0xA997, 0xA9BF, 0xA9E7, 0xAA0F, 0xAA37, 0xAA5F, 0xAA87, 0xAAAF-0xAB34: figure shifted and mirrored: sprite; its tile is not shown.
- Draws 0xAB99, 0xABB1, 0xABC9, 0xABE1, 0xABF9, 0xAC11, 0xAC29, 0xAC41: figure mirrored on a cell edge: sprite; its tile is not shown.
- Draws 0xA7DF: map put back, erases.
- Draws 0xB201-0xB207, 0xB225-0xB22B: level unpacked, stays.
- Rewritten in the drawing code: 0xA4B9 (tile address), 0xB2A4 and 0xA935 (kept SP), 0xB275 (view's origin), 0xD2A6 (picture closed): data, none an operand of a hooked instruction.
- Event first start: page cleared, panel drawn, window opens; figures from the first copy on, clipped.
- Event menu: figures none.
- Event room change: closes, new level, opens; figures stay and are clipped, by 0xD214 and 0xD24C.
- Event lost life: there are none, one energy bar. At its end (0xCAFA) 0xA0F2 turns the ninja through 31 passes by the table 0xA221, drawn by the same composer; figures stay (reached by a turned decision).
- Event game over: a text in the message bar, then 0xCD16; figures go at 0xCD16.
- Event second game: as the first start.
- Event pause: 0xA241, text in row 7; figures stay, cut by the text.
- Event box: Kwon's messages, rows 7 and 9; figures stay, cut by the text (three times in the recording).
- Event pick-up: the record's +16 goes to 0; the sprite is gone with the next copy.
- Event level end: as room change.
- Event ending: 0xDB37 at frame 81,650: as above over the still picture with its figures, then 0xCD16 and the page.
- Not understood: none. Not reached in the recording: the angry Kwon's text, the pause and the end by lost energy; the pause, that end, the last scene and a level change were forced from states of the recording and looked at in an emulator beside the original.
- Biggest risk: the text cut-outs and the two clip windows: small paths that play seldom shows.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 20-30:3; 60-70:0
- Pace keys: 5, 6, 7, 8, 0
- Pace pass: 0xA0D4
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9818 (simulator; emulator 0.9998) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 0.98 (simulator; emulator 0.9998); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.98 (simulator; emulator 0.9998); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (by hand; not B3's stamp): 83,169 frames, all 21 levels. 2,788 of its 29,066 passes (every one of the first 2,000 frames, then every 13th), and in a run of their own all 3,742 with a thing or star in the view; all 24 closings, 25 openings, 6 texts over the window, 3 wipes and the first 9 of 400 turns of the last scene, on the original and the build from the same state: every register with R, all memory, 1,667,403 sprite pixels, and 2,430,539 pixels of the original against the build's scenery with the game's masks and pictures over it: nothing differs. 280,381 ink pixels of things against the ink the game had just written there: none differs (the build before the tester's report fails here).
- Every frame: in 46,674 frames the original's window changed, each time within a pass, a text, a closing, the last scene or a wipe: nothing else draws there while the sprites stand still. Free memory: 0x8140-0x86FF not read, written or run in 83,169 frames.
- Independent test of build 04666caa on two emulators: passed (star on the floor and in flight, burst, smoke, the whole last scene with its page); not repeated on it: energy lost with the failure page and a second game, passed on the build before. That build (cadd6f97) had failed: a lying star in one colour, the burst as its own negative; the last scene's ninja kept his colour.
- Short key taps (2 to 25 frames, JNext, beside the original): 47 pauses and 46 ends of pause, 5 calls of Kwon, 30 steps: the same numbers in both.
- Visible colour: method: the attribute of every cell under a sprite pixel and of every cell of a thing after each copy, against the colour of the tile under it; 48,255 cells checked, 0 hold a figure colour; the original had 764 (the things' squares).
- Pace: the emulator gives the build the original's time a pass within 0.1 % (504 passes, menu and first level); the divergence check: 556 passes, none differs.

## Lessons
- [local: the composer given an empty picture] failed: the right screen, but 800 bytes of tiles and seven registers unlike the original at every pass, which the divergence check rightly refuses. Cure: leave the composer alone, take its tiles out of the map for the length of the copy.
- [local: the game's own masks and pictures laid over the build's scenery] worked: at every pass the result must be the original's window bit for bit; it proves place, picture and order without trusting the sprites' own model.
- [local: figure colours chosen by the picture, not by who carries it] failed: a star is white in flight (record 6) but blinks on the floor (records 4, 5), where the game recolours its cells; it was built white in both. Found by the independent tester; every check passed. Cure: list the colour writers and compare what they write with the sprites, cell by cell; that check fails on the old build.
- [local: ink taken for the body in every picture] failed: burst, smoke and star are light with thin dark lines; with ink as the body they came out as their own negatives. Draw every kind beside the original on a light and on a dark floor before choosing which half gets the colour.
- [local: the option in the figures' patterns] failed: `Ninja bright red` and `No figure outlines` changed the same bytes and could not be offered together; the ninja now has his own set of sprite colours and the option changes two bytes of a list.

## Friction
- reuse: [none: nothing hand-made]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: runner dis and refs were enough]
- scratch: [none: nothing kept]

## Technique use
- patch.scratch-redirect: used: the plotter's target is taken out of the map while the view is copied
- patch.display-atomic-switch: used: sprites and view change in one gap below the window
- patch.pace-limiter: used: the copy's own time waited out, less the notes of the figures
- patch.restore-speed: used at every hook
- patch.preserve-r: used at every hook; interrupts are never on, so none falls between reading and writing R; the game reads R in seven places

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: the composer runs on an empty picture, sprites from the seven records, view copied at 28 MHz below the window).
- 2026-12-23 stage B1 (figures noted at the composer, sprites at the view copy; clip window, texts and wipe).
- 2026-12-23 stage B2 (hooks: the composer untouched, the map without figures for the length of the copy).
- 2026-12-24 after the tester: a star on the floor blinks, bursts, smoke and stars light with dark lines, the ninja follows the last scene.
- 2026-12-24 stage B2 passed on build 04666caa, beta.

## Look
- Look moment 1: build 04666caa: same place, the grass above the brook at the start; the ninja walks in the same spot, dark white with a thin black edge, where the original has a green net on green; the beast at the right edge is bright pink, one colour over wall and floor.
- Look moment 2: build 04666caa: as moment 1; the message bar is empty in both, panel and faces the same.
- Look moment 3: build 04666caa: as moment 1; no square and no piece left behind round the two figures.
- Look moment 4: build 04666caa: as moment 1; the beast is cut at the frame of the window as in the original.
