# rec_snapshot_48k (48K, single-screen platform collector by Redwood Software)

## Next session
Stage: A1 (design) closes with this check; B1 (the hooks) is open. Inputs: rec_snapshot_48k.z80 sha256 f40a6ed459e9, rec.rzx sha256 40ebf3e606e9, 8293 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1). Run snapshot is run/rec_snapshot_48k.z80 (48K, at the menu). The only human recording in the game folder starts from a +3 snapshot, which the toolkit cannot replay; the recording used is machine-played (kept local). Read F8DD calls by their HL load.

## Snapshot and start (0b)
48K; PC 58389 (0xE415); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: rec_snapshot_48k.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 154/202 chunks of Hop 'n' Chop v1 (1995)(Redwood Designs)(48K-128K).tzx in the recording's start RAM (76%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 4 CALL site(s) to the routines in code that ran were never reached (open calls below; a report, not a stop). Seen on screen: the player (white round-headed figure, starts in front of the house door), a white bird, a green creature, a yellow bouncing ball, thrown/chop effects and message bubbles, over coloured scenery.
- Open call 43383 -> 63709 (0xA977 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 4 bytes away at 43379 (0xA973); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 48033 -> 63709 (0xBBA1 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 48039 (0xBBA7); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 50167 -> 63709 (0xC3F7 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 50161 (0xC3F1); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 54674 -> 63709 (0xD592 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 9 bytes away at 54683 (0xD59B); prompts answered: 22. Disposition: not yet (stage B1)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF8DD is not a plotter: it is a call-through trampoline (LD BC,0xF8E3; PUSH BC; PUSH HL; RET), used as LD HL,routine / CALL 0xF8DD / LD (0x5C76),HL (compiled-language style, e.g. 0xA968-0xA986, 0xD3A4). Read the HL load, not the CALL, to see what is drawn; the survey's 0xF8DD row is that blur.
- observed: 0xE700: masked figure plotter, 24x24: copies a UDG graphic from (0x5C7B) to scratch 0xE34E, shifts it (RRA loop, count from ROM 0x22AA pixel address), then 0xE750 blits 24 rows x 4 bytes to the SCREEN with data IX+0 and mask IX+96. HL=0xE700 is loaded at 0x885E 0xA96A 0xAEC8 0xD3A4; 0xA970 is the busiest caller (bottom band y 104-127).
- observed: 0xE931: second masked figure plotter, 16x16 (2 char rows, mask IX+16, blit loop to 0xE9A7, store at 0xE99B); HL=0xE931 loaded at 0xCB09.
- observed: 0xE783 copies 4096 bytes to 0x9500 and 0xE78D copies 0x9500 back to 0x4000 (top two thirds restore); HL=0xE78D loaded at 0xB240. 0xE7EE copies 0x280 bytes 0xE44E to attributes 0x5800 (0xB249); 0xE7E0 area saves them.
- observed: 0xE79A: keyboard reader: half rows P/O, A, Q, then 0x7E (CAPS-V and SPACE-B) as fire; result bits 0-4; HL=0xE79A loaded at 0xB4EB.
- observed: Start keys (simulator, from the run's snapshot, which is at the instructions menu): SPACE at 'PRESS SPACE TO PLAY GAME', then after the title 'PUSH FIRE TO START' SPACE (also ENTER Q A Z M 0; Kempston fire did not start). In play: O left, P right, A moved the player up, Z/X/SPACE use one of the x99 counter.
- observed: Pacing: IM 1, 8221 interrupts accepted in 8293 frames, 2 handlers not returned before the next; snapshot taken with DI. 7FFD is written by OUT (C),L at 0x9549 and 0x9555 (seen in the handler trace) although the run is 48K.
- inferred: The player is the figure drawn through HL=0xE700 from 0xA96A (it moves with O/P and sits on the floor where that caller draws).
- observed: 0xE700 and 0xE931 do not only draw: they take the clean picture from the copy at 0x9500 (0xE749 LD DE,0x5500 added to the screen address), put the figure in through its mask and write the whole box, 32 x 24 or 16 x 8, to the screen. The border of the box rubs out the last position.
- settled at A1: who draws what, the 0x9500 copy, the code at 0x952F (start-up code, later covered by the copy).
- unknown: The 4 open calls (machine search did not reach them).

## Patch plan (STANDARD 4-5)
- Structure (read at A1): compiled BASIC. A machine-code part is called with LD HL,part / CALL 0xF8DD, and the BC it returns goes into the random seed (0x5C76): a hook must leave BC as the original does. The room is drawn once and copied to 0x9500 (0xE783) and 0xE44E (colours). One round: read the keys (0xB4EB), player (0xA8C3), one of the up to 3 enemies (0xAE9C, number in (0xE144)), player again, then the flying objects 1 to 12 (0xCA7B-0xCFEF, number in (0xE13C)).
- Routine 0xE700: figure plotter. Evidence: 0xE76A LD (HL),A
- Routine 0xE931: erase. Evidence: 0xE99B LD (HL),A
- Routine 0xE78D: screen copier. Evidence: 0xE796 LDIR
- Routine 0xE783: back buffer writer. Evidence: 0xE789 LDIR
- Routine 0xE7EE: attribute writer. Evidence: 0xE7F7 LDIR
- Routine 0xA8C3: other. Evidence: 0xA969 LD (HL),E
- Census (recording 5,999 frames plus simulator runs with P, O, A, SPACE held): 0xE700 from 0xA96D the player (24 x 24, 18 pictures), from 0xD3A7 the player once after a hit, from 0xAECB the enemies: corrected 2026-12-23 from all 52 rooms: snake 0x7D00 0x7D90 (left) 0x7E20 0x7EB0 (right), penguin 0x8000 0x8090 / 0x8120 0x81B0, monkey 0x7F40 0x8240 / 0x8540 0x8840, bee 0x8300 0x8390 / 0x8420 0x84B0, bird 0x8B40 0x8E40. The picture 0xFF58 is empty: it rubs the figure out (the blink after a hit). All 34 pictures lie at 0x7D00-0x913F (looked at on one sheet; the next one, 0x9140, is no picture), five in each 0x300 bytes (+0x00 +0x90 +0x120 +0x1B0 +0x240): 72 bytes of ink, 72 of mask. Position: operand 0xE72E (x) and 0xE72F (175 - y of the top line).
- Flying objects are characters 0x3E-0x40 and 0x6F-0x72 (thrown apple, sparks, dropped fruit) printed by the ROM with an ink the game sets (0xE124) on black paper, one cell a round: 0xCFD3 moves one, 0xACDA starts one. 0xE931 with an empty picture and 0xCB25 put the last cell back. So each shows as a black square on the sky, and the figures, which set no colour, turn blue, green, magenta and yellow with the cells behind them (19.8 % of frames).
- Settled at A1: hook.updates_visible_image true (0xE76A LD (HL),A writes the shown screen); render.composition.xor false (0xE760 AND (HL), 0xE768 OR C: masked); render.target.back_buffer false (0x9500 holds the clean room, no figure is put there: 0xE76A); render.paints_figure_attributes false for 0xE700 (no colour store in it), true for the objects (ROM print at 0xCFD3); mem.hook_page_slot_free true for slot 3 (the ROM interrupt handler never uses 0x6000-0x7FFF); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (hits compare positions: 0xD312, 0xCB69); exec.game_reads_r false.
- Design, figures: 0xE70B LD HL,(0x5C7B) gets another address, a word that points to 144 zero bytes, so the drawer writes the clean room instead of the figure, in the same time to the T state and with the same BC. A hook at its first instruction (0xE700 LD HL,0xE34E) shows the sprite: who from the return address (0xAECE enemy, else player), which picture from (0x5C7B), where from 0xE72E / 0xE72F; picture 0xFF58 hides it; a picture that is not in the table is left to the original drawer (none is known: 52 rooms drew only the 34 and 0xFF58).
- Design, objects: at 0xCFD3 and 0xACDA (CALL 0xFA59) the hook shows sprite number (0xE13C) at row (0xE140), column (0xE178) and lets the ROM print a space with OVER 1 and all colours transparent, so its time stays and nothing changes on the screen. At 0xCFDF (LD HL,(0xE13C), the end of every object's turn) an object that was not printed in its turn is hidden.
- Pictures: the 34 pictures as 2 x 2 tiles are 136 patterns and 7 characters more, too many for the 128 of 8 bits: use 4-bit patterns (256; two colours a figure are enough): 143, and up to 12 for figures cut by a bubble (below): 155, fixed, loaded at the start. Ink in the figure's colour, body black inside the game's mask, the mask's black surround (up to 2 pixels, also diagonal) cut down to the 1-pixel ring. At most 4 + 12 + 12 sprites.
- Speech bubbles are printed over the room while the game waits (0xAED2). The original keeps every figure beside the bubble for the whole wait and cuts only what lies under it. At 0xAF5D, when the place is known (row (0xE1A4), column (0xE138), whole cells): a flying object on one of its cells is hidden; an enemy that meets it gets a copy of its four patterns with the bubble's pixels taken out (12 spare patterns for 3 enemies) until its next draw. The player stands below his bubble.
- Hook memory: one own 8K page mapped in slot 3 inside a hook and put back; stubs, the zero picture and its pointer in the spare part of the ROM image, 0x386E-0x3CFF. The game runs the ROM all the time, so every other ROM byte stays. 0x6054-0x7FCF is not free although untouched: it holds rooms of other levels.
- Stack: BASIC's, lowest seen 0x5FBA; the hooks use at most 8 bytes.
- Timing: no HALT in the round; it takes 171,000-313,000 T (median 251,000 T), sound included. The replaced work keeps its time; a hook costs about 400 T of game time at 28 MHz, 3 to 8 a round: expected pace 0.99.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xE76A LD (HL),A; each figure's sprites change in one short burst at its draw); patch.whole-altrom-image (0xFA5D RST 16 and the calculator run ROM code all the time). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0xE760 AND (HL), no XOR); patch.scratch-redirect (nothing is composed in a buffer: 0xE76A); patch.pixel-ownership (the clean copy at 0x9500 already keeps the room); patch.isr-deferral (the ROM handler only); patch.pace-limiter (no time is saved); patch.preserve-r (exec.game_reads_r false); patch.attribute-shadow (the objects' colours are simply not set); patch.figure-glide (a later NXC option: 4 pixels a round would look smoother).
- Nearest finished game: Chuckie Egg (one sprite a figure, set at its draw, original drawer kept for the time). Differences: the drawer rebuilds the room from a clean copy, so an empty picture replaces the erase; two-colour figures with a mask; objects printed by the ROM; a random seed fed by the drawers' BC.
- Blitter evaluation: not used because no picture is copied by the hooks and patterns are fixed (docs/DDMA.md); the no-blitter path is the default.
- Default 1: player, bees, birds and every flying object are sprites, all callers of 0xE700 included.
- Default 2: rooms, things to collect (part of the clean copy), chest, bubbles, titles, HUD and text stay on the ULA.
- Default 3: the original has no fixed order (the last one drawn covers the box); objects in front, then the player, then enemies 1 to 3.
- Default 4: one fixed colour per figure type from a table in the build: player dark white, bees bright yellow, birds bright cyan, snakes bright green, penguins bright white, monkeys bright magenta, bodies black as in the pictures; objects the ink the game gives them: apple and sparks bright red, dropped fruit bright yellow. Provisional.
- Default 5: figures stay as long as the original shows them: beside a bubble, during the sky's colour flash, when the player is hit. They go when the play area is cleared (0xAAD5: new room, title of a branch, end messages, game over) and when the room is put back whole (0xB240: after a hit or the flash); each comes back at its next draw.
- Hide 0xAAD5: the original keeps its figures +1 frames (random keys)
- Hide 0xB240: the original keeps its figures +1 frames (random keys)
- Hide 0xAF5D: the original keeps its figures +55 frames (random keys): only the part under the bubble goes, at once; the rest stays for the whole wait
- See-through effect: no: 0xE700 draws through a mask; the body is solid black inside, gaps outside the mask stay open
- Player colour: dark white
- Player figure: frame 511 by keys, 129,104-147,126: the figure walks left with O held and stands still without a key; drawn by 0xA96D, whose place the keys change
- Figure outline: mask: 1 pixel, up / down / left / right, black, one colour for all, cut from the game's own black surround, which is wider and has diagonals. NXC option `No figure outlines`, off
- Figure colours: by type: each enemy has its own pictures (list in the census); objects are told apart by their character
- Attribute squares: all go: the objects' black cells (ROM print at 0xCFD3, 0xACDA) are no longer set.
- Paint names from the start: RECOLOUR (player, snake, penguin, monkey, bee, bird, apple, spark, fruit), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the clean copy at 0x9500 / 0xE44E is the hook for a later scenery paint).
- Controls: P right, O left, A jump, Q, SPACE throw (0xE79A), fixed. No Kempston read: offer the option `Joystick: keys` (right=P, left=O, up=A, down=Q, fire=SPACE), off by default.
- In play: yes. Clash: yes. BASIC: no (compiled; 23 % of the time in the ROM's printer). Edition: 48K program of the 48K-128K tape; the 128K extras are not judged.
- Rooms: 1 to 52 are real (0xE17C; at 0xC354 set it and go on at 0xDA1A; start keys with two more SPACE at 400 and 500); 53 and up are no rooms. Worlds: green, snow, sand, red, then 51 and 52 (bonus, night).
- Draws 0xCB25: puts back the colour of the cell an object left, erases (works on clean cells now).
- Draws 0xE2C0-0xE329: scrolls a window by lines: the title's running border (0xE2E2) and a strip of the room (0xE26C from 0xC3F4, seen in room 1 as a short line in the sky), stays; the figures are not in it any more.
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
- Event lost life: figures stay under the bubble (heart taken, no new room), the player blinks (picture 0xFF58), then go at 0xB240.
- Event game over: figures go at 0xAAD5 ("Hit the road Jack!", "Out of time!").
- Event second game: figures none, title.
- Event pause: none found in the round.
- Event box: figures stay beside the bubble, cut by it, at 0xAF5D.
- Event pick-up: figures stay; the cell goes from the clean copy; the flash (0xC069-0xC0B3) ends at 0xB240.
- Event level end: figures go at 0xAAD5 ("All logs delivered", "Catch a falling star").
- Event ending: not reached; what follows room 52 was not seen.
- Reads its own picture: no (no-trace trial: 18,057 frames of random keys and 400 frames in each of 52 rooms). 0xAD71, 0xB3AC, 0xB632, 0xB9F3 read the clean copy, where no figure is.
- Not understood: 0xC293-0xC2FE prints blanks with a colour of its own in a loop while (0xE1F8) is set (0xB8A5, never ran): some effect of a later level.
- Pace start: 20-30:SPACE; 300-310:SPACE
- Pace keys: O
- Pace pass: 0xE700
- Not covered: later branches (the only person's recording starts from a +3 state and cannot be replayed); the 4 open calls draw no figure and keep the original code: read at their HL load, 0xA977 runs 0xE7E1 (saves the room's colours), 0xBBA1 0xE8DD (a sound), 0xC3F7 0xE26C (scrolls a window of the screen up, buffer 0x5BE0), 0xD592 0xA57E (a bare return).
- Design asks: effects, outlines, colour none, items
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: compiled BASIC, each drawer is reached through one call-through] worked: logging the drawer, the caller two return addresses up and the picture pointer at 0xE700 gave the whole figure census
- [local: this game's drawer writes clean room plus figure] worked: feeding the original drawer an empty picture removes the figure, keeps the time and does the erase, with one changed operand
- [local: machine recording with an idle player] failed: the kept recording never moves the player, so his 18 pictures and his box could not be read from it; a simulator run with P, O, A and SPACE showed them. Cost: small. Warning sign: one position in all 2,573 player draws

- [local: a census of pictures from one level] failed: two enemies were found, there are five (34 pictures, not 24, so 136 patterns, not 96); the enemies of the later worlds never came up in play from the start; found by entering all 52 rooms and logging the drawer; cost none before the build, warning sign: untouched memory just below the picture table

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- patch.display-atomic-switch: used (chosen in the design, not built yet)
- patch.whole-altrom-image: used (chosen in the design, not built yet)

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.incremental-draw-engines: used

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 A1 corrected from the game's own file: all enemies, bubbles, figures stay as the original shows them.
- 2026-12-22 stage A1 (design: original drawers fed an empty picture, sprites set at each draw).
