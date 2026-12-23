# Venturama (48K, flip-screen platform adventure)

Techniques: `patch.figure-glide`, `patch.whole-altrom-image`, `patch.restore-speed`

## Next session
Stage: B2 open again: the build that had passed (3dab6a9a) lost its figures in the last life's flashes, found by an independent tester; the repaired build waits for the same test before its counted check. Inputs: rec_snapshot.z80 sha256 61ddd881bbfb, rec.rzx sha256 53f2f328f8f8, 27490 frames replayed. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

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
- What helps the player: everything moves in jumps of a whole cell (8 pixels), about every 6 frames. Smoothness route: the player, the creatures and the raft become sprites that glide from cell to cell in the time the game leaves between two prints. Display only; the game's own steps, tests and speed stay.
- Structure (read at A1): a pass prints the player (2 x 2 cells) one or two times, then lamps, the text line, the raft, sparks in the panel. He is taken away by four prints of an empty cell (0xAEDB, 0xAF25, 0xAF6F, 0xAFC5) and printed again (0xC360, 0xC3C7, 0xC434, 0xC4B3). Row and column are in 0xE355 and 0xE359, the picture's first code in 0xE341 (0x20-0x60 in steps of 4), the font for it at the address in CHARS (0x5C36).
- Routine 0xC304: figure plotter. Evidence: 0xC360 LD HL,(0xE341)
- Routine 0xB6B3: figure plotter. Evidence: 0xB6E1 LD HL,(0xE341)
- Routine 0xBF90: figure plotter. Evidence: 0xBF97 LD HL,(0xE3B9)
- Those three print the player, a creature's piece and the raft; the store itself is the ROM's (0x0BBC), for every character alike.
- Routine 0xE678: scroller. Evidence: 0xE6CB LDIR
- Routine 0xE400: scroller. Evidence: 0xE435 RR (HL)
- Routine 0xE6EB: attribute writer. Evidence: 0xE6F4 LDIR
- Routine 0xE74E: attribute writer. Evidence: 0xE76B LD (HL),A
- Who prints: every character goes through 0xFA59 (RST 16 with the registers kept). Player: the calls at 0xC364, 0xC3D1, 0xC43E, 0xC4BD; every way through them ends at 0xC4C3. Creatures: 0xB6E5, 0xB6F2, 0xB728, 0xB735, one to five pieces of 2 x 2 cells one after the other ((0xE36D) counts them), taken away at 0xB621 and 0xB65A; the spider's thread 0xB4AB. Raft: 0xBFDE, 0xC000. Things to take: 0xB887, 0xB91A-0xB94C. Room tiles: 0xDE14-0xDE4C.
- corrected (B1): the design knew one spider of two halves. There are six creatures in two fonts (CHARS 0xA000, 0xA300): a pair of plants that rear up, a butterfly (one piece), a creature of five pieces whose head changes colour, the spider and a crab-like beast (two pieces each), and the rolling skull of room 112, which no recording shows (seen by entering the room).
- corrected (B1): the player is not always printed whole: a cell whose colour is 64 or more and not 71 (bright scenery, a creature, a thing just drawn) is left as it is (0xC32F, 0xC34C and the same three times more): it is in front of him. 27 % of his prints leave a cell out.
- corrected (B1): a tamed creature becomes scenery: its cells are wiped at 0xC752 (each plant) or 0xC946 (the beast) and another picture is printed there, by calls of their own. These are the only two places where a creature ends (0xCF67 and 0xC8F2 set its kind to 0).
- Chosen: patch.figure-glide (figures step 8 pixels every 5 to 6 frames and have nothing in front of them); patch.whole-altrom-image (0xFA5D RST 16 runs the ROM all the time); patch.restore-speed (hooks at 28 MHz, the caller's speed given back). Rejected: patch.display-atomic-switch (nothing is composed before it is shown); patch.xor-overlay-keep-ula and patch.xor-shadow (prints replace the cell, no XOR); patch.attribute-shadow (colours of a figure's cell stay on the screen: 0xA854, 0xC33C CALL 0x2583 read them as the map); patch.scratch-redirect (no buffer).
- Nearest finished game: Hop 'n' Chop (in build): the same printer, compiler and hook places; here cell steps and a glide.
- Design: at the eight print calls (CD 59 FA) of player and creatures the hook prints the same character with CHARS pointing at zeros, so the ROM does the same work in the same time, sets the same colours and leaves the cell empty. Before a creature's first cell, before the raft's string and after the player's last cell the figure's record gets picture, place and palette. Once a frame, in the interrupt, every sprite goes on towards its place: in 7 frames, evenly. Two steps of a walk lie 3 to 8 frames apart, 5 on average: with two frames in hand a late step finds him still moving. (The first builds took the time of the step before: 9.2 % of the frames of a walk stood still and 13.6 % went 3 to 5 pixels; now 0.5 % and 0.7 %, measured on the player's sprite over the whole recording.) More than 1 cell away (a new room, set back by the game): set at once.
- Hand-overs: raft, plants and beast stand in the room as scenery until they first move, and a tamed creature is scenery again. A new sprite is put on show at once, before the first cell under it is printed empty; a tamed creature's sprite goes only when the scenery's picture stands (0xC78D, 0xC983). So neither line of the picture is ever without one of the two, wherever the beam is.
- Two halves, one creature: the spider and the beast (font 0xA300) are printed as two pieces, up to a frame apart. The first half waits for the second, then both set off together: never a line out of step (1,420 frames of the recording). If the second does not come within 3 interrupts (he is lost at the first half) the first is shown alone, as in the original.
- Cells in front of him: each time his sprite is written, the cells under it whose colour hides him in the original are cut out of his picture (a pattern of its own, sent while the beam is above the picture). At rest that is exactly what the original prints, and a cell that turns bright under him (a thing put down there) is cut out at once, one that opens again only at his next print; while he glides the same rule holds for every cell he passes.
- Lift rides: 0xE678 (called at 0xB135, 560 times, one line up a call) scrolls columns 14-17, lines 0-111, with platform and player in it. His sprite goes one line up a call and out at the top. The balloon at the end (0xC16E, 112 calls) is the same: corrected at B1, he stands in its basket, printed in the cells the basket leaves free.
- Raft: it is printed cell by cell with the player on it (row 13). It becomes a sprite too (5 cells = 3 sprites of 16 x 16), so that both glide together; its print calls go through the string printer 0xF073, at 0xBFDE and 0xC000.
- Pictures: the fonts never change (compared at every print of the recording), so all 55 patterns of 4 bits are made at build time: 17 of the player, 32 of the creatures, 6 of the raft; one more is his with cells cut out. The sprite memory holds 128.
- Sprites: player 1, creatures 5, raft 3; clip window x 0-255, y 0-127.
- Memory: nothing of the game's own is used. ROM code runs all the time: only 0x386E-0x3CFF of the image changes (stubs, then 544 zeros as the empty font) and the first three bytes of the interrupt handler at 0x0038. One 8K page of hooks in slot 3 inside a hook.
- Interrupts: IM 1, ROM handler, on. The glide hangs on it: JP at 0x0038, at most 3,700 T of the 13,400 T before the picture starts; most frames under 200 T. It can come inside another hook, so it gives back the page in slot 3 and the selected register as it found them.
- Pace: the hooks count what they cost, the interrupt most of it (about 900 T a frame), and pay it back by letting one of the game's own figure prints run at 28 MHz whenever that much has come together. Over the first 8,000 frames the build is about 15 T a frame slower than the original, over the whole recording about 155 (0.2 %: the rides and long waits print no figure). The BEEPER (0x03F8, called from 0xAA03, 0xB039, 0xB057, 0xB153, 0xB16B) runs at 3.5 MHz.
- Default 1: met: player, all creatures and the raft are sprites, solid, from every call that prints them (the verify finds nothing under a figure once a pass)
- Default 2: met: rooms, thread, things to take, lamps, text and panel stay on the ULA (whole screen compared once a pass)
- Default 3: met: corrected at B1: creatures, bright scenery and things are in front of the player, cell by cell, as in the original; the player in front of the raft and of dark scenery
- Default 4: met: one fixed colour per figure: player dark white, raft magenta, a creature the ink and brightness the game itself gives it ((0xE395)): spider magenta, plants green, butterfly yellow, beast red; the rolling skull of room 112 dark cyan; the five-piece creature yellow in one room and magenta in the other, its head in six inks in turn: the game's own change. No cell is read for a colour.
- Default 5: met: figures stay as long as the original shows them: until the room's colours go black (0xCEAD), a creature is tamed, or the screen is cleared; in the fade they go through the inks as in the original, as often as it runs
- Hide 0xCEAD: the original keeps its figures +1 frames (recording): the window of black colours takes a third of a frame
- Fade 0xE278: the fade takes the figures through the inks with the room, black on black at its last step, and they are there again when it starts anew: the last life's end runs it three times (0xD1D4)
- Hide 0xD1EB: the original keeps its figures +1 frames (random keys, end forced): the screen is cleared for GAME OVER, after the three fades or, in the room whose walls close, at once
- Hide 0xBB31: the original keeps its figures +1 frames (random keys, end forced): the page after a long wait, after one fade
- Hide 0xCFE9: the original keeps its figures +1 frames (recording): the last page, after one fade
- Hide 0xD332: the original keeps its figures +0 frames (recording): the title, no figure left
- Hide 0xD6F9: the original keeps its figures +0 frames (recording): a new game, no figure left
- Hide 0xC78D: the original keeps its figures +1 frames (recording): the plant is wiped and drawn anew as scenery in the same go
- Hide 0xC983: the original keeps its figures +1 frames (recording): the beast likewise
- Every way a figure ends or changes colour, each run beside the original: room left or life lost 0xCEAD; plant tamed 0xC78D; beast tamed 0xC983; carried out at the top 0xB135, 0xC16E; fade 0xE278; screen cleared 0xD1EB, 0xBB31, 0xCFE9, 0xD332, 0xD6F9 (0xA726 only at the first start). What the game draws over him: things (0xB887, 0xB91A-0xB94C, 0xC626, 0xCBE2), creatures, the closing walls (0xBC3A): all in bright cells, cut out of him.
- See-through effect: no: a printed cell replaces what was there
- Player colour: dark white
- Player figure: frame 2790, 56,96-71,111: the small man, the only figure the keys move, printed at 0xC360-0xC4BD
- Figure outline: shape: 1 pixel, up / down / left / right, black, inside the figure's own cells: the original leaves the scenery beside those cells whole, and inside them it is black too, so the line shows only where a sprite glides past something. NXC option `No figure outlines`, off
- Figure colours: by type: each figure has its own print calls; a creature's ink is the game's own (0xE395)
- Attribute squares: none left by figures; the cells keep the colour the game gives them (it reads them back), but they are empty
- NXC options: `Original steps` (no glide), `No figure outlines`.
- Paint names from the start: RECOLOUR (player, creatures, raft), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; rooms are printed tile by tile at 0xDE14).
- Controls: the menu has keyboard, Kempston and Sinclair II: kept.
- Rooms: not forced: the recording walks from the first room to "Well done, you escaped", 53 rooms drawn.
- Blitter evaluation: not used: a 32-byte picture becomes one pattern at a print.
- Draws 0xE435-0xE44A, 0xE468-0xE470: the water under the raft turned by a pixel (0xE400), stays.
- Draws 0xE6CB-0xE6F4: lift and balloon scrolled; the room's colours put on the screen, stays.
- Draws 0xE76B: a window of colours set (black before a room is drawn, panel), erases.
- Draws 0xDCED-0xDD1D, 0xDD65, 0xDD87, 0xDDA9, 0xDDCB, 0xE5D1-0xE5E2: the room's colours collected in a table at 0xE478, stays.
- The ROM draws for 0xFA5D: all characters: player, creatures, raft: sprite; everything else: stays; 0xEE1B, 0xF6EA, 0xE7C0: positions and lines, 0xD1EB, 0xD332, 0xD6F9, 0xBB31, 0xB6BD: whole screen or lines cleared, stays.
- Event first start: title page, then the first room; the player with the first print.
- Event menu: title page, figures none.
- Event room change: figures go at 0xCEAD.
- Event lost life: a heart goes (panel), the player is set back in the room: a jump of more than a cell, set at once. Not told apart from a room change in the recording.
- Event game over: the fade (0xE278), then the page; not reached by a loss, the recording wins. Every step of the fade is a unit case.
- Event second game: from the title page.
- Event pause: not found.
- Event box: none; texts stand in the panel.
- Event pick-up: the thing's cell is printed empty (0xC623), figures stay.
- Event level end: none, one world.
- Event ending: the balloon rises with him in it (0xC16E), the fade, then the page "WELL DONE YOU ESCAPED": figures none.
- Reads its own picture: no pixels (no-trace trial of the eight prints over the whole recording: 5 frames differ, all in the scroller's own line store at 0x5BE1). Colours yes: with the colours put back too, 1,796 frames differ (ATTR at 0xC33C, 0xA854). So pixels go, colours stay.
- Not understood: none. LD A,R: none runs.
- Design asks: effects, outlines, colour none
- Pace start: 30-40:0; 100-110:5
- Pace keys: 2
- Pace pass: 0xCF53
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9995 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open

## Build (B1)
- Files: asm/venturama_hooks.asm, nexclash/venturama.py, docs/sites/venturama.json. Next pages: 24 the ROM image's upper half, 25 the hooks, 26 the patterns, 27 the ROM image's lower half (the handler's JP).
- The plain build carries Sinclair's ROM too: the game calls it at fixed places all the time.
- Every sprite register is written in the interrupt, before the picture starts; only what takes figures away (a cleared room, a tamed creature, the fade) writes at once, as the original's own wipe does.

## Results
- Look moment 1: same room (palms, crate, the red rock on the right), the player dark white on the ledge at the rock, whole, against the wall the key pushes him to; score digits and hearts in the same colours; nothing left behind.
- Look moment 2: same room and place, the figure pixel for pixel the original's; scenery and panel the same; nothing left behind.
- Look moment 3: the same again, he stands still in both; the skull beside him is scenery and stays as it is.
- Look moment 4: the same again; nothing left behind. The four moments show him standing only: steps, falls, creatures, raft and lift were looked at frame by frame on an emulator (next line).
- Seen on an emulator, single frames beside the plain build from recorded states (rooms of frames 930, 2,660, 2,757, 4,079, 10,699, 10,733, 12,412, 15,670, 19,989, 20,003, 21,057, 23,028, 24,987, 25,748; 100 to 150 frames each): he walks and falls a pixel or two a frame where the original jumps and blinks out for a frame at each step; spider and beast whole while they glide; the dragon's five pieces in their wave, the head in the game's own changing ink; the tamed beast flat with nothing over it; raft and lift ride with him on them; he goes behind palms and rocks cell by cell; rooms go black with him. In a new room he appears up to one frame after the room.
- Whole recording (27,490 frames, one game to its end, 53 rooms, 4,357 passes), the build with its real hooks in step with the original on its port reads: registers, all memory and all colours equal at 75,900 places; the screen equal once a pass but for the cells the original prints a figure in, and those are empty in the build.
- Sprites after each of 24,960 interrupts: never off the straight way, at the place within 7 frames, the pixels of the picture less the cells that hide him; at rest (3,175 pictures) exactly the original's pixels.
- Hand-overs: 82 to a sprite and 8 to the scenery in the recording, 99 more in the scenes: each cell followed for 4 frames at the times the beam passes it; none is empty where the frame before and the original show something. The withdrawn build 81a4cc70 fails this at every raft that sets off and every creature tamed.
- Not compared: 4 bytes at 0x5BE0 where the scroller keeps the line that leaves the shaft and never puts it back. R, A' and F' are handed back and compared too. An interrupt that comes inside a hook is not counted in R (interrupts stay on there): neither the game nor the ROM reads R.
- The picture itself after every interrupt, with colours and sprites, against the original's: no cell another one for 6 frames or more, but on the way of a gliding figure (24,960 frames).
- Scenes no recording shows, both games in step (12 scenes, 19 forced ends): all nine creature rooms, in each a lost life and then the last one with its three fades and GAME OVER; the last life without fades; the long wait's page; the won game's page. The withdrawn build 3dab6a9a fails them.
- Keys: 80 taps of 2 to 25 frames right after a step and right after a new room, with all five keys: he ends at the same place as in the original every time (simulator, no contention).
- Memory the build uses for itself in the game's: the start-up tail 0x5F2A-0x5F5E, below the stack; never read before it is written over the whole recording.
- Unit cases, at all four speeds, in rooms of random colours: every picture of every figure over the whole room and its edges, the raft in all 26 columns, rides, plants and beast tamed, rooms cleared, fades: 187, the same again for the build with whole steps. 19 of 19 broken builds caught.

## Lessons
- [local: a clash number that counts the drawing of rooms] failed: the survey called the clash clear (42.7 %) and the game was taken for a colour job; a look at what lies under each printed cell showed that figures almost never touch scenery; the gain is smooth steps, not colours. Cost: the first hour's assumption, no build
- [local: two compiled BASIC games, one library] worked: comparing the last 5 KB with Hop 'n' Chop showed the same compiler, so its printer and call-through were known at once

- [local: this design took one creature of the recording for all of them] failed: it named a spider of two halves; logging font, picture and piece number at the print calls over the whole recording showed six creatures of one to five pieces and a second font. Cost: none, found before the first hook. Warning sign: two values of the font pointer at one call
- [local: here a figure's end is another picture printed by other code] failed: the first build that passed 6,000 frames left the sprite of a tamed plant standing over the picture that replaces it; a check that nothing is drawn under a figure at rest found it at frame 10,893. Cost: one round. Warning sign: a plan with no line for what ends a creature
- [local: two sprites that set off by their own print here] failed: every number of the verify was right and the spider's halves still slid against each other for a frame in four (368 of 1,420), because the second half is printed a frame later; seen on the emulator's single frames. Cost: one round. Warning sign: two records for one creature
- [local: this game asks a cell's colour before it prints him there] worked: the same rule applied to every cell a gliding sprite passes gives the original's depth without a mask of the scenery
- [kb lesson.figure-glide-whole-cell-games] worked: with every sprite written in the frame interrupt and only goals set by the print hooks, no upload and no position can meet the beam, and no busy count has to be made up

- [local: the free divergence check asked for R where nothing reads it] failed: the hooks of this build left R as it came; the divergence check counts R, so every hook now adds its own constant, measured by the verify at each hook. Cost: one round. Warning sign: a register left out of the compare with a reason

- [local: the design wrote the fade as an end, this game runs it three times] failed: the build took its figures off at the fade's last step; the recording wins and never shows the last life's end, and the unit case ran one fade. An independent tester lost the last life. Cost: a build that had passed. Warning sign: a routine named as an end that has five callers
- [local: the verify asked whether the sprites were where its own model put them] failed: the model shared the mistake; comparing the finished picture with the original's after every frame found four more faults in one run: half a beast missing at a lost life, a thing under him that should be over him, a dark creature shown bright, a cell opened too early
- [local: rooms of this game entered by number showed all its creatures] worked: nine rooms and four ends in 20 seconds
- [local: figures of this game are scenery before they move and after they are tamed] failed: cells were cleared at once and the sprite written by the next interrupt, or the sprite taken off before the new picture was printed: the place was empty for one frame in about one change of fifteen; found by an independent tester's single frames. A check at every interrupt cannot see it: what counts is what stands there when the beam passes. Cost: one round. Warning sign: two things changed by two different clocks

## Friction
- reuse: [doc docs/ENGINE_CONTRACT.md §Hook library (new engines; old ones keep theirs)]: hlib_speed as it is; the twin run of Hop 'n' Chop's verify was the pattern
- retries: [none: no counted attempt was lost]
- environment: [none: no workaround used]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: note-writing scripts outside the checkout, dropped]

## Technique use
- patch.figure-glide: used
- patch.whole-altrom-image: used
- patch.restore-speed: used

## Lesson use
- lesson.figure-glide-whole-cell-games: used

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: no clash; player, spider and raft as sprites that glide between the cells).
- 2026-12-23 stage B1 (hooks, engine, verify in step; design corrected: six creatures, cells in front of him, tamed creatures, the fade).
- 2026-12-23 stage B2 passed on 3dab6a9a, withdrawn 2026-12-24.
- 2026-12-24 fade, screen clearing, dark creatures, things over him, even glide; picture check and scenes in the verify.
- 2026-12-24 hand-overs between scenery and sprite without an empty frame; followed by the beam in the verify.
