# Venturama (48K, flip-screen platform adventure)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot.z80 sha256 61ddd881bbfb, rec.rzx sha256 53f2f328f8f8, 15881 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 60375 (0xEBD7); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5B42 (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 160/162 chunks of Venturama (1992)(Your Sinclair).z80 in the recording's start RAM (99%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (the player, monsters and a moving raft; rooms flip, no scrolling seen in sampled frames).
GATE: OK - every CALL site to the top plot routines in code that ran was reached
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

Colour clash: figures take the cells of red, green and blue scenery (survey: 42.7% of frames repaint a cell, worst 176 cells; room draws are part of that figure).

## Observations (basis; scope: this recording)
- observed: 0xE470 stores figures with OR (973 of 1137 OR draws keep scenery ink; no mask); row step at 0xE455-0xE461.
- observed: text and scenery print through ROM PRINT (0x0B24; 83% of pixel bytes are ROM writes), so ROM print is shared by text and graphics; 0xF8DD is a dispatcher (PUSH HL; RET) in a compiled or interpreted program with 14 callers.
- observed: self-modified opcodes at 0xE4C9-0xE4DA, rewritten by code at 0xDCxx-0xDDxx (the plot mode is switched by patching instructions): check every patch site there.
- observed: IM 1, I=0x3F; 14793 interrupts in 15881 frames; lowest SP 0x5F4B; printer buffer 0x5BF4 is read before it is written (needs keep_printer_buffer and another tail place).
- observed: start keys, tested in the simulator: 0 leaves the intro, the control menu offers Keyboard QAOPM / Kempston / Sinclair II / Fire for start; 5 (Sinclair II fire) starts play.
- observed: the recording (27490 frames, proved 160/162 chunks) holds 0 5 2 1 4 3 SPACE: it plays with Sinclair II keys 1-5.
- inferred: 1 left, 2 right, 3 down, 4 up, 5 fire (the Sinclair II layout, not tested one by one).
- inferred: 1 player figure plus a few monsters and the raft a room; the player is the white figure.
- settled at A1: who prints what (Patch plan).

## Patch plan (STANDARD 4-5)
- First questions: clash: none in play. The survey's 42.7 % is the drawing of rooms: figures are printed into cells of their own, and over the whole recording the player's four cells came down on something already drawn in 0, 10, 5 and 6 % of his steps. BASIC: compiled BASIC (the same compiler as Hop 'n' Chop, its library at 0xEB30-0xFE00 is 99 to 100 % the same bytes); 57 % of the time is spent in the ROM, whose printer draws nearly everything. Edition: 48K, one. In play: yes; the recording plays the game to its end.
- What helps the player: everything moves in jumps of a whole cell (8 pixels), about every 6 frames. Smoothness route: the player and the two halves of the spider become sprites that glide from cell to cell in the time the game leaves between two prints. Display only; the game's own steps, tests and speed stay.
- Structure (read at A1): a pass prints the player (2 x 2 cells) one or two times, then lamps, the text line, the raft, sparks in the panel. He is taken away by four prints of an empty cell (0xAEDB, 0xAF25, 0xAF6F, 0xAFC5) and printed again (0xC360, 0xC3C7, 0xC434, 0xC4B3). Row and column are in 0xE355 and 0xE359, the picture's first code in 0xE341 (0x20-0x60 in steps of 4), the font for it at the address in CHARS (0x5C36).
- Routine 0xE678: scroller. Evidence: 0xE6CB LDIR
- Routine 0xE400: scroller. Evidence: 0xE435 RR (HL)
- Routine 0xE6EB: attribute writer. Evidence: 0xE6F4 LDIR
- Routine 0xE74E: attribute writer. Evidence: 0xE76B LD (HL),A
- Who prints: every character goes through 0xFA59 (RST 16 with the registers kept). Player: the calls at 0xC364, 0xC3D1, 0xC43E, 0xC4BD. Spider: 0xB6E5, 0xB6F2, 0xB728, 0xB735, two halves of 2 x 2 cells one after the other (columns 8 and 10), taken away at 0xB621 and 0xB65A; its thread 0xB4AB. Raft: 0xBFA7. Things to take: 0xB887, 0xB91A-0xB94C. Room tiles: 0xDE14-0xDE4C.
- Chosen: patch.figure-glide (figures step 8 pixels every 5 to 6 frames and have nothing in front of them); patch.whole-altrom-image (0xFA5D RST 16 runs the ROM all the time); patch.restore-speed (hooks at 28 MHz, the caller's speed given back). Rejected: patch.display-atomic-switch (nothing is composed before it is shown); patch.xor-overlay-keep-ula and patch.xor-shadow (prints replace the cell, no XOR); patch.attribute-shadow (colours of a figure's cell stay on the screen: 0xA854, 0xC33C CALL 0x2583 read them as the map); patch.scratch-redirect (no buffer).
- Nearest finished game: Hop 'n' Chop (in build): the same printer, compiler and hook places; here cell steps and a glide.
- Design: at the eight print calls (CD 59 FA) of player and spider the hook prints the same character with CHARS pointing at zeros, so the ROM does the same work in the same time, sets the same colours and leaves the cell empty; it notes figure, row, column and picture. When the fourth cell of a figure is printed the sprite gets its picture and a new goal: 8 x row, 8 x column. Between two prints the interrupt moves it: step = way / frames of the last pass, on the goal at the latest after 6 frames. More than 1 cell away (a new room, a jump by the game): set at once.
- Lift rides: 0xE678 (called at 0xB135, 560 times, one line up a call) scrolls a piece of the screen with platform and player in it; the player is not printed again until the ride ends. While it runs the player's sprite goes one line up a call with it, clipped at the top (y 0-127). The balloon at the end (0xC16E, 112 calls) carries no separate figure.
- Raft: it is printed cell by cell with the player on it (0xBFA7, rows 13). It becomes a sprite too (6 x 1 cells = 3 sprites of 16 x 16), so that both glide together; its print calls go through the string printer 0xF073 from 0xBFE1 and 0xC003.
- Pictures: made at run time from the 32 bytes the font gives (the font changes with the room); the player has 17 pictures of 4 patterns' worth in one 16 x 16 pattern each, spider 2 x a few, raft 3: well under 128.
- Sprites: player 1, spider 2, raft 3; clip window x 0-255, y 0-127.
- Memory: zero and untouched in the whole recording: 0x5B00-0x5B40, 0x5B43-0x5BDF, 0x5E51-0x5F4A (stack comes down to 0x5F4B: leave the top 32 bytes). ROM code runs all the time: only 0x386E-0x3CFF of the image may change. Hook page at slot 3 (0x6000) inside a hook, as in Hop 'n' Chop.
- Interrupts: IM 1, ROM handler, on. The glide hangs on it (one hook at 0x0038 in the ROM image): a few hundred T a frame at 28 MHz.
- Pace: the prints keep their time; the glide costs under 100 T of the game's time a frame. Expected 1.00. The BEEPER (0x03F8, called from 0xAA03, 0xB039, 0xB057, 0xB153, 0xB16B) runs at 3.5 MHz.
- Default 1: player, spider and raft are sprites, solid.
- Default 2: rooms, thread, things to take, lamps, text and panel stay on the ULA.
- Default 3: the player in front of the raft and of the spider.
- Default 4: one fixed colour per figure type: player dark white, spider bright magenta, raft magenta: the colours the game prints them in. Provisional.
- Default 5: figures stay as long as the original shows them: until the room's colours are blacked out by 0xE74E, or the player is taken away for good.
- Hide 0xE74E: the original keeps its figures +0 frames (recording): the strip; the long numbers came from the sparkling lamps in the panel
- Hide 0x0D6B: not reached with a figure on show: the whole screen cleared for title and end page
- See-through effect: no: a printed cell replaces what was there
- Player colour: dark white
- Player figure: frame 2790, 56,96-71,111: the small man, the only figure the keys move, printed at 0xC360-0xC4BD
- Figure outline: shape: 1 pixel, up / down / left / right, black; the ground is black everywhere in play, so it is seen only where he stands before a thing. NXC option `No figure outlines`, off
- Figure colours: by type: each figure has its own print calls
- Attribute squares: none left by figures; the cells keep the colour the game gives them (it reads them back), but they are empty
- NXC options: `Original steps` (no glide), `No figure outlines`.
- Paint names from the start: RECOLOUR (player, spider, raft), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; rooms are printed tile by tile at 0xDE14).
- Controls: the menu has keyboard, Kempston and Sinclair II: kept.
- Rooms: not forced: the recording walks from the first room to "Well done, you escaped", 53 rooms drawn.
- Blitter evaluation: not used: a 32-byte picture becomes one pattern at a print.
- Draws 0xE435-0xE44A, 0xE468-0xE470: the water under the raft turned by a pixel (0xE400), stays.
- Draws 0xE6CB-0xE6F4: lift and balloon scrolled; the room's colours put on the screen, stays.
- Draws 0xE76B: a window of colours set (black before a room is drawn, panel), erases.
- Draws 0xDCED-0xDD1D, 0xDD65, 0xDD87, 0xDDA9, 0xDDCB, 0xE5D1-0xE5E2: the room's colours collected in a table at 0xE478, stays.
- The ROM draws for 0xFA5D: all characters: player, spider: sprite; everything else: stays; 0xEE1B, 0xF6EA, 0xE7C0: positions and lines, 0xD1EB, 0xD332, 0xD6F9, 0xBB31, 0xB6BD: whole screen or lines cleared, stays.
- Event first start: title page, then the first room; the player with the first print.
- Event menu: title page, figures none.
- Event room change: figures go at 0xE74E (called at 0xCEAD).
- Event lost life: a heart goes (panel), the player is set back in the room: a jump of more than a cell, set at once. Not told apart from a room change in the recording.
- Event game over: page after 0x0D6B; not reached by a loss, the recording wins.
- Event second game: from the title page.
- Event pause: not found.
- Event box: none; texts stand in the panel.
- Event pick-up: the thing's cell is printed empty (0xC623), figures stay.
- Event level end: none, one world.
- Event ending: the balloon rises (0xC16E), then the page "WELL DONE YOU ESCAPED": figures none.
- Reads its own picture: no pixels (no-trace trial of the eight prints over the whole recording: 5 frames differ, all in the scroller's own line store at 0x5BE1). Colours yes: with the colours put back too, 1,796 frames differ (ATTR at 0xC33C, 0xA854). So pixels go, colours stay.
- Not understood: none. LD A,R: none runs.
- Design asks: effects, outlines, colour none
- Pace start: 30-40:0; 100-110:5
- Pace keys: 2
- Pace pass: 0xCF53
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: a clash number that counts the drawing of rooms] failed: the survey called the clash clear (42.7 %) and the game was taken for a colour job; a look at what lies under each printed cell showed that figures almost never touch scenery; the gain is smooth steps, not colours. Cost: the first hour's assumption, no build
- [local: two compiled BASIC games, one library] worked: comparing the last 5 KB with Hop 'n' Chop showed the same compiler, so its printer and call-through were known at once

## Friction
- reuse: [none: no code written at this stage]
- retries: [none: no counted attempt was lost]
- environment: [none: no workaround used]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: note-writing scripts outside the checkout, dropped]

## Technique use
- [none: no card or probe used at the survey stage]

## Lesson use
- [none: no shared lesson applied at the survey stage]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: no clash; player, spider and raft as sprites that glide between the cells).
