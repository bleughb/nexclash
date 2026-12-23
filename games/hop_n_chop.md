# rec_snapshot_48k (48K, single-screen platform collector by Redwood Software)

Techniques: `patch.display-atomic-switch`, `patch.whole-altrom-image`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B1 (hooks) built; B2 next. Inputs: rec_snapshot_48k.z80 sha256 f40a6ed459e9, rec.rzx sha256 40ebf3e606e9, 6000 frames replayed. Run snapshot is run/rec_snapshot_48k.z80 (48K, at the menu). The only human recording in the game folder starts from a +3 snapshot, which the toolkit cannot replay; the recording used is machine-played (kept local). Read F8DD calls by their HL load.

## Snapshot and start (0b)
48K; PC 58389 (0xE415); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: rec_snapshot_48k.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 154/202 chunks of Hop 'n' Chop v1 (1995)(Redwood Designs)(48K-128K).tzx in the recording's start RAM (76%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 4 CALL site(s) to the routines in code that ran were never reached (open calls below; a report, not a stop). Seen on screen: the player (white round-headed figure, starts in front of the house door), a white bird, a green creature, a yellow bouncing ball, thrown/chop effects and message bubbles, over coloured scenery.
- Open call 43383 -> 63709 (0xA977 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 4 bytes away at 43379 (0xA973); prompts answered: 22. Disposition: fallback: 0xA974 LD HL,0xE7E1 saves the room's colours, draws no figure; read at its HL load, runs unchanged
- Open call 48033 -> 63709 (0xBBA1 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 48039 (0xBBA7); prompts answered: 22. Disposition: fallback: 0xBB9E LD HL,0xE8DD is a sound, draws nothing; runs unchanged
- Open call 50167 -> 63709 (0xC3F7 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 50161 (0xC3F1); prompts answered: 22. Disposition: fallback: 0xC3F4 LD HL,0xE26C scrolls the bonus room's waterfall (columns 2-7), no figure; runs unchanged
- Open call 54674 -> 63709 (0xD592 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 9 bytes away at 54683 (0xD59B); prompts answered: 22. Disposition: fallback: 0xD58F LD HL,0xA57E is a bare RET; runs unchanged
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF8DD is no plotter: a call-through (LD BC,0xF8E3; PUSH BC; PUSH HL; RET), used as LD HL,routine / CALL 0xF8DD. Read the HL load to see what is drawn.
- observed: 0xE700: masked figure plotter, 24x24: copies the picture at (0x5C7B) to 0xE34E, shifts it, then blits 24 rows x 4 bytes to the screen (data IX+0, mask IX+96). HL=0xE700 is loaded at 0x885E 0xA96A 0xAEC8 0xD3A4.
- observed: 0xE931: second masked figure plotter, 16x16 (2 char rows, mask IX+16, blit loop to 0xE9A7, store at 0xE99B); HL=0xE931 loaded at 0xCB09.
- observed: Pacing: IM 1, 8221 interrupts accepted in 8293 frames, 2 handlers not returned before the next; snapshot taken with DI. 7FFD is written by OUT (C),L at 0x9549 and 0x9555 (seen in the handler trace) although the run is 48K.
- observed: 0xE700 and 0xE931 do not only draw: they take the clean picture from the copy at 0x9500 (0xE749 LD DE,0x5500 added to the screen address), put the figure in through its mask and write the whole box, 32 x 24 or 16 x 8, to the screen. The border of the box rubs out the last position.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): compiled BASIC. A machine-code part is called with LD HL,part / CALL 0xF8DD, and the BC it returns goes into the random seed (0x5C76): a hook must leave BC as the original does. The room is drawn once and copied to 0x9500 (0xE783) and 0xE44E (colours). One round: read the keys (0xB4EB), player (0xA8C3), one of the up to 3 enemies (0xAE9C, number in (0xE144)), player again, then the flying objects 1 to 12 (0xCA7B-0xCFEF, number in (0xE13C)).
- Routine 0xE700: figure plotter. Evidence: 0xE76A LD (HL),A
- Routine 0xE931: erase. Evidence: 0xE99B LD (HL),A
- Routine 0xE78D: screen copier. Evidence: 0xE796 LDIR
- Routine 0xE783: back buffer writer. Evidence: 0xE789 LDIR
- Routine 0xE7EE: attribute writer. Evidence: 0xE7F7 LDIR
- Routine 0xA8C3: other. Evidence: 0xA969 LD (HL),E
- Census (recording 5,999 frames plus simulator runs with P, O, A, SPACE held): 0xE700 from 0xA96D the player (24 x 24, 18 pictures), from 0xD3A7 the player once after a hit, from 0xAECB the enemies: corrected 2026-12-23 from all 52 rooms: snake 0x7D00 0x7D90 (left) 0x7E20 0x7EB0 (right), penguin 0x8000 0x8090 / 0x8120 0x81B0, monkey 0x7F40 0x8240 / 0x8540 0x8840, bee 0x8300 0x8390 / 0x8420 0x84B0, bird 0x8B40 0x8E40. The picture 0xFF58 is empty: it rubs the figure out (the blink after a hit). All 34 pictures lie at 0x7D00-0x913F (looked at on one sheet; the next one, 0x9140, is no picture), five in each 0x300 bytes (+0x00 +0x90 +0x120 +0x1B0 +0x240): 72 bytes of ink, 72 of mask. Position: operand 0xE72E (x) and 0xE72F (175 - y of the top line).
- Flying objects are characters printed by the ROM on black paper, one cell a round, with a bright ink the game sets (0xE124): 0x3C and 0x3D ink 5 (the monkey's and others' shots), 0x3E ink 6 (picking up) and ink 7 (the bonus room's falling stars), 0x3F ink 2 (an enemy hit), 0x40 ink 6 (the bird's fruit), and the player's throw, one for each world: 0x70 ink 2, 0x71 ink 7, 0x72 ink 3, 0x73 ink 6 (table 0xE9B4). 0xCFD3 moves one, 0xACDA starts one. 0xE931 and 0xCB25 put the last cell back. Each shows as a black square on the sky.
- Settled at A1: hook.updates_visible_image true (0xE76A LD (HL),A writes the shown screen); render.composition.xor false (0xE760 AND (HL), 0xE768 OR C: masked); render.target.back_buffer false (0x9500 holds the clean room, no figure is put there: 0xE76A); render.paints_figure_attributes false for 0xE700 (no colour store in it), true for the objects (ROM print at 0xCFD3); mem.hook_page_slot_free true for slot 3 (the ROM interrupt handler never uses 0x6000-0x7FFF); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (hits compare positions: 0xD312, 0xCB69); exec.game_reads_r false.
- Built, figures: a jump at the drawer's first instruction (0xE700) into e_fig, which shows the figure's four sprites, clears the drawer's 256-byte buffer itself at 28 MHz and goes on at 0xE70E with the registers the drawer has there. One byte of the drawer is changed: 0xE76A LD (HL),A becomes LD (BC),A; B counts 4 to 1 there, so BC points into the ROM and nothing is written, in the same time and with every register and flag the original's. The screen always holds the clean room, so nothing has to be put back. Who: the return address (0xAECE enemy, else player); which: (0x5C7B); where: 0xE72E / 0xE72F. Picture 0xFF58 hides it.
- Built, objects: at 0xCFD3 and 0xACDA the hook shows sprite 15 + (0xE13C) at the ROM's print position (0x5C84) and lets the ROM print a space with OVER 1 and all colours transparent. Its sprite goes where the game drops the object: 0xACE1 (off the list), 0xCCF0 (it hits the player), 0xCD5C (a star is caught). 0xCFDF is not hooked: two ways out of an object's turn do not pass it.
- Pictures: 32 of the 34 are 16 pairs that mirror each other byte for byte (checked by the build), so 18 pictures x 4 = 72 patterns of 4 bits, 9 characters and 2 x 16 spare ones: 113 of the 128 the sprite memory holds, all there from the start. Ink in the figure's colour, body black inside the game's mask less all that a 2 x 2 square reaches from outside without crossing ink (the mask's surround of up to 2 pixels, the gaps between feet); a 1-pixel ring round it. At most 16 + 12 sprites.
- Speech bubbles are printed over the room while the game waits (0xAED2). The original keeps every figure beside the bubble for the whole wait and cuts only what lies under it. At 0xAF5D, when the place is known (row (0xE1A4), column (0xE138), 8 x 3 cells and the tail under the fourth), an object on one of its cells is hidden and a figure that meets it gets a copy of its patterns with those cells taken out, in the set of spare patterns that is not on show.
- Water: 18 rooms have cells whose ink is their paper (0x2D, row 15): the original figure cannot be seen in them, he sinks. The same cut takes every cell with ink = paper out of a figure at each draw (`cut`). The sprites' clip window ends at line 127, the clean copy's last: the original writes no figure lower, an outline would.
- Big text over a room (0xA765, 20 columns from 6): objects under a line go; figures never stand there.
- Hook memory: stubs in the spare part of the ROM image (0x386E on), one own 8K page (25) mapped in slot 3 inside a hook and put back, the patterns in pages 26-27 (slot 4 while a figure is cut). The game runs the ROM all the time, so every other ROM byte stays. 0x6054-0x7FCF is not free although untouched: it holds rooms of other levels.
- Stack: BASIC's, lowest seen 0x5FBA; the hooks use at most about 40 bytes below it, never slot 3.
- Timing: no HALT in the round; it takes 171,000-313,000 T (median 251,000 T), sound included. The drawer's 256 clears take 6,711 T, 30 lines: e_fig does them at 28 MHz and waits on the video line until 30 lines are over, less what the other hooks owe (asm/lib/hlib_pace.asm). No sprite changes while the beam is on it: each hook waits for the beam to leave the old and the new lines.
- Chosen: patch.pace-limiter (0xE706 LD (HL),A: the 256 clears saved are given back); patch.display-atomic-switch (hook.updates_visible_image true: 0xE76A LD (HL),A; each figure's sprites change in one short burst at its draw); patch.whole-altrom-image (0xFA5D RST 16 and the calculator run ROM code all the time). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0xE760 AND (HL), no XOR); patch.scratch-redirect (nothing is composed in a buffer: 0xE76A); patch.pixel-ownership (the clean copy at 0x9500 already keeps the room); patch.isr-deferral (the ROM handler only); patch.preserve-r as a card (exec.game_reads_r false; R is handed back all the same); patch.attribute-shadow (the objects' colours are simply not set); patch.figure-glide (a later NXC option: 4 pixels a round would look smoother).
- Nearest finished game: Chuckie Egg (one sprite a figure, set at its draw, original drawer kept for the time). Differences: the drawer rebuilds the room from a clean copy, so an empty picture replaces the erase; two-colour figures with a mask; objects printed by the ROM; a random seed fed by the drawers' BC.
- Blitter evaluation: not used because no picture is copied by the hooks and patterns are fixed (docs/DDMA.md); the no-blitter path is the default.
- Default 1: player, bees, birds and every flying object are sprites, all callers of 0xE700 included.
- Default 2: met: rooms, things to collect (part of the clean copy), chest, bubbles, titles, HUD and text stay on the ULA; the verify compares the whole screen away from the figures each round, and every colour byte
- Default 3: met: the original has no fixed order (the last one drawn covers the box); objects in front, then the player, then enemies 1 to 3; the water and a bubble cover the figures as in the original (unit cases, pictures beside the original)
- Default 4: met: one fixed colour per figure type from a table in the build: player dark white, bees bright yellow, birds bright cyan, snakes bright green, penguins bright white, monkeys bright magenta, bodies black as in the pictures; objects the ink the game gives them, bright. Chosen once in the asm's palette; outline 1 pixel, four neighbours, black. Provisional.
- Default 5: figures stay as long as the original shows them: beside a bubble, during the sky's colour flash, when the player is hit. They go when the play area is cleared (0xAAD5: new room, title of a branch, end messages, game over) and as the clean room is copied back (0xE793: after a pick-up, a filled basket, a tree that is gone), the top third first, then the rest; each comes back at its next draw.
- Hide 0xAAD5: the original keeps its figures +1 frames (random keys)
- Hide 0xE793: the original keeps its figures +1 frames (random keys): the copy itself takes 1.2 frames, the top third first; the hook copies in two parts and takes each part's sprites off after it
- Hide 0xACE1: the original keeps its figures +0 frames (random keys): the object's cell was wiped at its turn's start
- Hide 0xCCF0: the original keeps its figures +0 frames (random keys): the same
- Hide 0xCD5C: the original keeps its figures +0 frames (random keys): the same
- Hide 0xA765: the original keeps its figures +1 frames (random keys): only objects under the line of text go
- Hide 0xAF5D: the original keeps its figures +55 frames (random keys): only the part under the bubble goes, at once
- See-through effect: no: 0xE700 draws through a mask; the body is solid black inside, gaps outside the mask stay open
- Player colour: dark white
- Player figure: frame 511 by keys, 129,104-147,126: the figure walks left with O held and stands still without a key; drawn by 0xA96D, whose place the keys change
- Figure outline: mask: 1 pixel, up / down / left / right, black, one colour for all, cut from the game's own black surround, which is wider and has diagonals. NXC option `No figure outlines`, off
- Game mask: snake 7D00: picture 0x7D00, mask 0x7D48, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: snake 7E20: picture 0x7E20, mask 0x7E68, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: snake 7D90: picture 0x7D90, mask 0x7DD8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: snake 7EB0: picture 0x7EB0, mask 0x7EF8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: penguin 8000: picture 0x8000, mask 0x8048, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: penguin 8120: picture 0x8120, mask 0x8168, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: penguin 8090: picture 0x8090, mask 0x80D8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: penguin 81B0: picture 0x81B0, mask 0x81F8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: monkey 7F40: picture 0x7F40, mask 0x7F88, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: monkey 8540: picture 0x8540, mask 0x8588, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: monkey 8240: picture 0x8240, mask 0x8288, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: monkey 8840: picture 0x8840, mask 0x8888, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bee 8300: picture 0x8300, mask 0x8348, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bee 8420: picture 0x8420, mask 0x8468, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bee 8390: picture 0x8390, mask 0x83D8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bee 84B0: picture 0x84B0, mask 0x84F8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bird 8B40: picture 0x8B40, mask 0x8B88, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: bird 8E40: picture 0x8E40, mask 0x8E88, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8600: picture 0x8600, mask 0x8648, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8720: picture 0x8720, mask 0x8768, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8690: picture 0x8690, mask 0x86D8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 87B0: picture 0x87B0, mask 0x87F8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8900: picture 0x8900, mask 0x8948, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8A20: picture 0x8A20, mask 0x8A68, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8990: picture 0x8990, mask 0x89D8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8AB0: picture 0x8AB0, mask 0x8AF8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8C00: picture 0x8C00, mask 0x8C48, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8D20: picture 0x8D20, mask 0x8D68, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8C90: picture 0x8C90, mask 0x8CD8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8DB0: picture 0x8DB0, mask 0x8DF8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8F00: picture 0x8F00, mask 0x8F48, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 8F90: picture 0x8F90, mask 0x8FD8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 9020: picture 0x9020, mask 0x9068, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Game mask: player 90B0: picture 0x90B0, mask 0x90F8, 24x24, cells, set: 0xE700 draws it through (IX+96)
- Figure colours: by type: each enemy has its own pictures (list in the census); an object's ink is the game's own (0xE124, set for each kind and world)
- Attribute squares: all go: the objects' black cells (ROM print at 0xCFD3, 0xACDA) are no longer set.
- Paint names from the start: RECOLOUR (player, snake, penguin, monkey, bee, bird, apple, spark, fruit), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the clean copy at 0x9500 / 0xE44E is the hook for a later scenery paint).
- Controls: P right, O left, A jump, Q, SPACE throw (0xE79A), fixed. No Kempston read: offer the option `Joystick: keys` (right=P, left=O, up=A, down=Q, fire=SPACE), off by default.
- Clean scenery: possible: the clean room lies at 0x9500 (pixels) and 0xE44E (colours) without any figure, and the build's screen is that room
- In play: yes. Clash: yes. BASIC: no (compiled; 23 % of the time in the ROM's printer). Edition: 48K program of the 48K-128K tape; the 128K extras are not judged.
- Forced rooms need their branch's variables too ((0xE1B4), (0xE24C), (0xE180), (0xE260), (0xE1B0)): with those of branch 1/1 the game writes over its own code at 0xE7E7.
- Rooms: 1 to 52 are real (0xE17C; at 0xC354 set it and go on at 0xDA1A; start keys with two more SPACE at 400 and 500); 53 and up are no rooms. Worlds: green, snow, sand, red, then 51 and 52 (bonus, night).
- Draws 0xCB25: puts back the colour of the cell an object left, erases (works on clean cells now).
- Draws 0xE2C0-0xE329: scrolls a window by lines: the title's running border (0xE2E2) and the bonus room's waterfall (0xE26C from 0xC3F4, columns 2-7, only while (0xE1E8) is set), stays; no figure or star gets there.
- Draws 0xE6EB: colours of a window, room and texts, stays.
- Draws 0xE76A: player and enemies, sprite.
- Draws 0xE796, 0xE7F7: the clean room and its colours put back, erases.
- Draws 0xE99B: the clean cell under an object, erases.
- Draws 0xE33A: recolours the sky while it flashes (paper changed in place, five colours), stays; the sprites keep their colours.
- Draws 0xD3FE: a room cell changed in the clean copy, stays.
- Draws 0xDDAC, 0xDDC6, 0xDDE0, 0xDDFA, 0xE789, 0xE7EA: the clean copy of the room, stays.
- The ROM draws for 0xFA5D (all characters: room, objects, bubbles, texts; the objects only from 0xCFD3 and 0xACDA), 0xF6EA (print position), 0x9699 (start-up), 0xA758 (whole screen cleared for the title, after 0xAAD5 or before any figure), stays.
- Event first start: figures none, title and branch name.
- Event menu: figures none (title screen).
- Event room change: figures go at 0xAAD5.
- Event lost life: figures stay under the bubble while a heart goes, then the play area is cleared (0xAAD5), the branch's title, the room again; the player blinks (picture 0xFF58). In the water he sinks first (0xD411, nine steps).
- Event game over: figures go at 0xAAD5 ("Hit the road Jack!", "Out of time!").
- Event second game: figures none, title.
- Event pause: none found in the round.
- Event box: figures stay beside the bubble, cut by it, at 0xAF5D.
- Event pick-up: figures stay; the sky flashes (0xC069-0xC0B3), then the room is copied back (0xE793).
- Event level end: figures go at 0xAAD5 ("All logs delivered", "Catch a falling star").
- Event ending: (0xD88D) after the third branch of the fourth world: "CONGRATULATIONS JACK / JUMPIN JACK FLASH! / LOOKOUT FOR JACK II!!", then the high score and the title. The play area has been cleared (0xAAD5) on every way there but one, a fall into the water of the bonus room: then it is printed over the room and the figures stay. Seen by a forced state, not played to.
- Reads its own picture: no (no-trace trial: 18,057 frames of random keys and 400 frames in each of 52 rooms). 0xAD71, 0xB3AC, 0xB632, 0xB9F3 read the clean copy, where no figure is.
- Not understood: none. 0xC293-0xC2FE is the tree whose logs are all taken: while (0xE1F8) names it, its 4 x 2 cells are printed solid in the seven inks in turn, three times ((0xE1FC) counts), then blank, and the room is copied back. Stays on the ULA; the figures stand in front of it.
- Pace start: 20-30:SPACE; 300-350:SPACE
- Pace keys: O
- Pace pass: 0xE700
- Not covered: a played ending and later branches (the only person's recording starts from a +3 state and cannot be replayed).
- Design asks: effects, outlines, colour none, items
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Build (B1)
- Eleven patched places: ten jumps or calls into the hooks and one byte in the drawer. The verify runs both games whole and in step: the original on the recording, the build with its real hooks, port reads and interrupts beside it; every register (R, A' and F' too), all memory, each figure's pixels after it is drawn, the whole screen each round, and no sprite changing under the beam. 560 unit cases, 19 negative controls.
- Beyond the recording (which shows one room and 7 pictures): the verify itself plays 52 forced rooms, the start of the worlds, the bonus room, a tree's flash and the ending (57 scenes, 8,880 frames of made-up keys, 26 of the 34 pictures; the unit cases show all 34); outside it 43,200 frames of the same with other keys, no difference.
- Single frames on an emulator beside the plain build: a hit, a pick-up, a room change, game over, sinking, the tree, four worlds, the ending: figures come and go in the same frame. 1,851 views of figures in 300 single frames of play: none torn.
- Pace: 1.002 (simulator, strict windows 1.003), 1.00 (JNext). Divergence check: 872 passes, timing only, no hook side effect.
- Open: the look's item h (a masked black body read as a filled gap, a limit of the look, see Lessons); the ending and the later rooms were entered by hand, not played to; no board test.
- The original leaves a figure's top line on the screen when it drops by 2 pixels at a cell's edge (seen once in room 4); the build does not.

## Lessons
- [local: compiled BASIC reads well once turned back into statements] worked: a 100-line decompiler gave the whole program: the ending, the unknown effect, the missing characters and two ways out of an object's turn
- [local: sprites over a game that draws in colour cells] failed: the first build passed 6,000 compared frames and showed the player in front of the water he sinks into: cells with ink = paper hide the original's figure, and pixel bytes do not tell. Cost: one round. Warning sign: a colour with equal ink and paper in a room
- [local: patterns counted against the wrong size] failed: the design planned 155 patterns of 4 bits, the sprite memory holds 128; mirrored pairs brought 136 to 72. Warning sign: a number of patterns with no memory size beside it
- [local: this game calls the 48K ROM at fixed places all the time] failed: the plain build hung in JNext after the first key: the Next runs its own 48K ROM there. It now carries Sinclair's ROM (tailplace.PlainAltrom). Warning sign: 23 % of the time in the ROM
- [local: nearly all this game's bodies are dark inside lines with breaks of one pixel] failed: the look's item h read the bird's and the player's black body, all inside the game's mask, as filled gaps; reported for the toolkit, not worked round in the picture
- [local: a comparison of forced rooms that compared nothing] failed: 0 rounds and a pass, because the state carried the recording's running T count and every frame ended at once. Now 0 rounds fail. Warning sign: counts nobody reads
- [local: this drawer fed an empty picture leaves other registers] failed: the divergence check found buffer, HL and R changed at every draw (797 of 872 passes). LD (BC),A at the store, BC in the ROM, keeps the figure off the screen with nothing else touched; R, A', F' go back by constants measured per hook: 0 of 872
- [local: a room of this game forced by its number alone] failed: the original wrote over its own code; the branch's variables belong to it. Cost: small
- [local: compiled BASIC, each drawer is reached through one call-through] worked: logging the drawer, the caller two return addresses up and the picture pointer at 0xE700 gave the figure census
- [local: this game's drawer writes clean room plus figure] worked: feeding the original drawer an empty picture removes the figure, keeps the time and does the erase, with one changed operand
- [local: machine recording with an idle player] failed: it never moves the player, so his pictures could not be read from it; key runs in the simulator showed them. Cost: small. Warning sign: one position in all 2,573 player draws

- [local: a census of pictures from one level] failed: two enemies were found, there are five; found by entering all 52 rooms and logging the drawer. Cost: none before the build. Warning sign: untouched memory just below the picture table

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- patch.display-atomic-switch: used
- patch.whole-altrom-image: used

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.incremental-draw-engines: used

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 A1 corrected from the game's own file: all enemies, bubbles, figures stay as the original shows them.
- 2026-12-23 stage B1 (hooks, engine, verify in step).
- 2026-12-22 stage A1 (design: original drawers fed an empty picture, sprites set at each draw).
