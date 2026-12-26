# Oddi the Viking (128K, isometric room puzzle with moving figures)

## Next session
Stage: A1 (the design) closes with this check; B1 (the build) is open, in a fresh session. The design is a program: picst.py (the table) and proof.py (one command), named in the run folder's RESUME.md.

## Snapshot and start (0b)
128K; PC 56 (0x0038); IM 1, DI, I = 0x00; up to 30 bytes below the interrupted SP; border 0. Plain: oddi_the_viking.nex: tail at 0x652B (the survey's choice; NOT free: it lies in the clean-room buffer, see Memory scan); 0x5B00-0x5BFF kept (4 bytes the game reads there, first 0x5B5C); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory) | 128K BASIC: every statement pages ROM 0 - the Next build must not run it (Commando: loader run in the toolkit + a front end, games/commando.md). Handled by: the game is entered from a BASIC loader snapshot; A1 takes the game state after the keys below (USR target not read from BASIC; in the simulator the room draw 0x8E7D and figure code 0x9403 run after those keys). The Next build must not run 128K BASIC (front end or loader run in the toolkit).
- Recording proof: 130/134 chunks of Oddi the Viking (2010)(Digital Brains)(128K)(ES)(en-es).z80 in the recording's start RAM (97%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png shows viking and other figures standing on the isometric floor of each room; redraw through 71% of the 300 s analysed). Clash: SLIGHT, 0.2% of frames (survey); if the colour gain is small, the smoothness route applies; the game is not dropped.
GATE: OK - every CALL site to the top plot routines in code that ran was reached (first 15,000 of 166,732 recorded frames only). No open calls. Coverage note: 5 screen writers named but never run (0x7FA9, 0x7FC5, 0x7FDB, 0x7FEE, 0xC3CA).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: the screen is shown from a back buffer at 0x5DC0-0x78BF / 0x6000-0x77FF. Copiers: 0x8E7D (from 0x8597), 0xC000 (bank paged), and 0xFCAC run from the interrupt handler (1798 screen bytes a call, 121 calls: title / intro animation in free run).
- observed: figure path: 0x803B reads a 2-byte size header at (HL) and copies rows to DE (1635 calls, 192 bytes a call, sources near 0x7C40-0x7D3F); called at 0x9403's body (0x9415); 0x93F1 is a masked blit (AND (IX+0), OR (HL), to (DE)); 0x9403 is called from 0x8C0F, 0x8E17, 0x9288. Buffer writers 0x9763 (shift left, self-modified), 0x9732 (shift right), 0x8B27 (run under 0x8492 / 0x8445, which plant source addresses into code).
- observed: 0x7DE4 holds a two-byte position used by 0x93BC, 0x8B27 and 0x9403; 0x9440 searches a list at 0x7DF3 / 0x7E3B for a matching position.
- observed: time: IM 2, I=0xFE, handler at 0x9869 (FC91 during the title / intro, IM 1 in ROM during BASIC). Self-modifying code at 0x6603-0x6611 and 0x7F3E.
- observed: 128K: screen always bank 5; banks 0 and 3 paged at 0xC000; 7FFD written inside the handler (OUT (C),L at 14492 and OUT (C),A in ROM range).
- observed: start keys (simulator, from the snapshot): 1, then ENTER pressed five times 600 frames apart reaches room draw 0x8E7D and figure code 0x9403. 1 alone or 0 alone reaches only the intro copier 0xFCAC. The fewest ENTER presses was not measured.
- inferred: player = the viking; the other figures are enemies that move by fixed rules (the game's own help text in the preview). Figure count per room: not measured (the preview shows 2 to 4).
- unknown: which call draws the player; pacing (frame wait or work); hook page slot; whether the figure colour differs from the floor's cell ink.

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: a room has one ink, so the viking and the skeletons have the colour of floor, low walls and wall patterns; finding them is the gain. BASIC: only the loader. Edition: 128K, one load. In play: yes. Relative: none in code; nearest by build: inside_outing (one box composed in a buffer, one copy to the screen).
- Seen: the whole recording, 166,732 frames, all 40 rooms from the menu to the ending; compared after every copy to the screen and at every frame between.
- Structure (read at A1): 0x8575 new game, 0x8587 room start: 0x8E7D builds the clean room at 0x6000-0x77FF, colours (0x905F) and copies it (0x906A), then the figures by boxes (0x9278). 0x859A one turn: 0x9D0A waits for a direction, the viking walks one cell (0x83F8, 0x8445), skeleton 1 moves twice (0x871C), skeleton 2 twice (0x8743). 0x87D7 a switch brings or removes the gates (0x8A79), 0x87F3 caught (smoke 0x978C, life off, room again), 0x8AE4 out of the door, 0x8ABC the ending after room 40.
- Variables: 0x7DE2 room, 0x7DE3 lives, 0x7DE4 place of the box (column low, row high, in characters), 0x7DEB cell of the viking, 0x7DEC and 0x7DED of the skeletons (0: none), 0x7DE9 gate cell, 0x7DEA gates away, 0x7DEF bits 6-7 who moves (0x40, 0x80 skeletons, 0xC0 viking, 0 none), below them the facings.
- One box, 32 x 48 pixels, always (0x7C50: 48, 4, then 192 bytes): 0x93B4 fetches the clean room; 0x92A9 walks a list of cells behind (IX tables 0x9F1A, 0xA3BA, 0xA75C, 0xA4FE, 0xA2A0, 0xA042, 0xA618, 0xA15C, entries of 14 bytes, end 0xEE) and draws their low walls and standing figures; 0x93EB draws the moving figure; 0x92A9 the cells in front; 0x9415 CALL 0x803B copies the box to the screen.
- Pictures: 32 x 48, ink 192 bytes then mask 192: skeleton front 0xB796, 0xB916, back 0xBA96, 0xBC16, 0xBD96; viking front 0xBF16, 0xC096, 0xC216, back 0xC396, 0xC516, 0xC696; smoke 7 x (128 + 128) at 0xC816, 32 x 32, from line 7 of the box. Mirrored or shifted copies are made in 0x7850/0x7930 and 0x79F8/0x7AC0. 77 forms in all (picture, side, 2 or 4 pixels).
- Routine 0x93EB: figure plotter. Evidence: 0x93F6 LD (DE),A
- Routine 0x9485: figure plotter. Evidence: 0x94D4 LD (DE),A
- Routine 0x803B: screen copier. Evidence: 0x804F LD (DE),A
- Routine 0x8E7D: screen copier. Evidence: 0x906A LDIR
- Routine 0x7ECC: erase. Evidence: 0x7EE2 SRL (HL)
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0x804F LD (DE),A copies the box 0x7C52; plot.call_target_redirectable true: every figure passes 0x93EC LD DE,$7C52 or 0x94BB ADD IX,DE; screen.gameplay_reads_figure_pixels false: the trial below); patch.scenery-edge-masks (low walls and figures drawn after a figure cut it); patch.pace-limiter (hook.faster_than_original true: composing runs at 28 MHz, its time is waited out). Rejected: patch.xor-shadow (mask and ink, no XOR); optimise.pattern-cache (at most 21 squares of 16 x 16 on show); patch.preserve-r (no LD A,R runs).
- Design, start-up: 192 zeros at 0xFD56 and 192 bytes 255 at 0xFE16 (bank 0): the empty pair. The game's own pictures stay as they are.
- Design, hook 1 (0x93EC, 11 52 7C; back at 0x93EF with DE = 0x7C52; not at 0x93EF: its third byte 0x93F1 is the loop's target): the moving or single figure: its true picture (HL, IX) goes into a second box in the hook's page, solid pixels and ink, with its owner; then HL = 0xFD56, IX = 0xFE16 and the game's loop runs on and changes nothing. A gate (see the rule) is left to the game and clears the second box where its mask is 0 or its ink 1.
- Design, hook 2 (0x94BB, DD 19 19; back at 0x94BE): a piece from the cell list: offset E, C bytes wide, A rows, first byte B - 1 of the box. Low wall (HL 0xAA66-0xAD65): both ADDs, the game draws it, the second box is cleared under it. Figure: as hook 1, only for these bytes.
- Design, hook 3 (0x9415, CD 3B 80): the game's copy, then the second box becomes sprite pixels at the place of the box (0x7DE4, one row up when 0x9364 returns carry, already done here); what other figures had inside the box is replaced, outside it stays. Second box cleared at 0x93CC (CD 64 93, called on by the hook).
- Whose picture (tried on all 29,999 blits and in 20 forced runs, never wrong): hook 2: HL below 0xBF16 skeleton, from there viking; HL = 0x79F8 (mirrored): bit 4 of (0x7ACE) set: viking, else skeleton. Hook 1, return address below the pushed IX: 0x8E17: word (0x8DDF): 0x7850 smoke, from 0xBF16 viking, else skeleton; 0x9288 with HL = 0x7850: gate; other callers with HL = 0x7850: (0x7DEF) from 0xC0 viking, else skeleton.
- Design, room change (JP at 0x9061, 21 00 60; back at 0x906C): the hook does the copy of 0x906A itself, 6,144 bytes in three parts of 2,048 bytes; after each part the old room's sprites lose their pixels in this third.
- Design, dissolve (JP at 0x7EF9, D9 7A FE 00 are the three instructions it replaces; back at 0x7EFD with their flags; after each pass over one line of every row): the sprites' pixels of these lines go one pixel to the right inside their 8 pixel cell, the last one falls away, as the screen's bytes do (SRL); after 15 steps nothing is left. One routine, for 0x7ECC from any caller.
- Design, pause (0x8776): the box of 14 x 7 cells at column 9, line 80 cuts the sprites; 0x87BA CALL 0x7FD6 brings them back.
- Order: the game's own drawing order in each box: the hooks see it as it happens; no sort is needed.
- replay proof: 23746 pictures (23705 boxes, 41 new rooms, 158467 frames between), 29999 figures, 0 unexplained; changes 20100, early 0, late 0 by more than one frame (2666 with lines one frame late); scenes forced: 81 runs of random real play from 40 places (247,750 frames compared, 0 differ): 211 catches and collisions, 37 last lives with the dissolve, 172 rooms begun, switches, pause menu, music off, go on, quit, menu, second game; not reached: the pause key of a redefined keyboard; not understood: none
- Trial of the route: the whole recording with both blits given the empty pair (29,999 times): the screen equals the design's clean room at all 15,846 moments compared; memory equal at 299 moments but the box and 5 dead bytes below SP.
- Beam 0x9415: the copy takes 12,667 T, at any place of the beam; the build changes at its end: 2,666 of 20,100 changes have lines one frame late, none more, none early.
- Beam 0x906A: 166,000 T, 2.3 frames, third by third: of the old figures' lines 1,215 go in the same frame, 915 one frame late, none more, none early.
- Beam 0x7ECC: a pass takes 44,087 to 67,919 T, under one frame: a line is at most one frame late.
- Interrupts: IM 2 through 0xFEFF, 0x9869, CALL 0xE306: writes only to the sound chip (0xE1C8-0xE1D3), saves AF, BC, DE, HL, IX, IY and AF', touches no R; with the music off IM 1, the ROM's 0x0038. It needs bank 0 at 0xC000 (0xE306); a hook page goes elsewhere or interrupts stay off meanwhile.
- R: not read by any code that ran.
- Sprite memory: at most 3 figures, 21 squares of 16 x 16.
- Time: composing one box takes the original 194,565 T in the middle, 78,494 in the shortest 1%; at 28 MHz seven eighths come free, at least 549,000 T of 28 MHz. The hook works on 448 bytes a box in the middle, 944 at most: 227,000 T of 28 MHz (240 a byte, paper count). The rest is waited out. Sound loops 0x982A, 0x983D, 0x981A stay at 3.5 MHz.
- Pace: a step is work of 3.2 frames in the middle and one HALT (0x8C12). The 100 busiest steps with memory waits: 6.84 frames against 6.63 counted without. Expected 1.00.
- Memory scan: free over the whole recording and in forced play (quit and second game too): zeros 0xFD56-0xFEFE (425 bytes, bank 0) and 0x7D88-0x7DDF (88). NOT free: the survey's tail 0x652B lies in the clean room. The start-up tail goes to 0x7D88; no variables in 0x2000-0x3FFF of the other ROM.
- Start: the recording's snapshot stands in the loader (code at 0x6603, BASIC running). The build starts at the game's first instruction of its own, 0x8179 (frame 59, bank 0 at 0xC000, it sets SP), with the memory of that moment; no BASIC runs. The 48K ROM comes with the build (0x0038 with the music off).
- Reads its own picture: no: see the trial of the route. The pause menu saves and restores the screen (0x7FA7) and gets the clean room.
- Build's own bytes: 0x93EC-0x93EE, 0x94BB-0x94BD, 0x9415-0x9417, 0x93CC-0x93CE, 0x9061-0x9063, 0x7EF9-0x7EFC, 0x8776-0x8778, 0x87BA-0x87BC and the empty pair; no other code reads them. The game plants operands at 0x8DDF, 0x8DEA, 0x8DF6, 0x8E01, 0x8022, 0x8025, 0x803A, 0x8049, 0x804C, 0x8F95, 0x97D8: none in a hooked instruction.
- Default 1: met: viking, skeletons and smoke are sprites, solid, cut by low walls and figures in front.
- Default 2: met: room, gates, switches, lives, compass, texts stay on the ULA.
- Default 3: met: the game's own order and masks in each box.
- Default 4: met: one fixed colour a kind: viking dark white, both skeletons bright yellow, smoke bright white. Provisional. Weak spot: yellow skeletons in the yellow rooms are told apart by their black edge only; no colour is free of all six room inks.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Player colour: dark white
- Player figure: frame 9778, 65,96-87,131: the viking, cell (0x7DEB)
- Figure outline: mask: every picture carries its own black edge, 1 pixel up, down, left and right; no pixel is to be added. NXC option `No figure outlines`, off
- Holes: mask 1, ink 0: open (between legs and arms)
- See-through effect: no: mask and ink; the default (solid) stands
- Attribute squares: none left: the game colours no cell for a figure
- Figure colours: fixed by the rule above
- Items: none to take
- Paint names from the start: RECOLOUR (viking, skeleton, smoke), COLOURS, colour_identity, scenery_map (walls 0xAA66, 0xAB26, gates 0xABE6, 0xACA6, switch 0xA9E6, 0xA966).
- Cells that hide a figure: none
- Controls: a new start has the keyboard: O left, P right, Q up, A down (0x9D58-0x9D7E), B pause (0x9D80); the menu offers other controls and redefining; (0x9906) 0 keyboard, 1 joystick as in the recording. Pause menu: 1 music, 2 go on, 3 quit. Read from the code and tried in the simulator; no person confirmed them.
- Hide 0x9415: the original keeps its figures +0 frames (recording): the box's own copy moves or removes them.
- Hide 0x906A: the original keeps its figures +0 frames (recording): the old skeletons stand until the new room is copied over them; lines leave with their third.
- Hide 0x7ECC: the original keeps its figures +0 frames (recording): they dissolve with the picture.
- Rooms: all 40 visited in the recording; 32 of them are starting places of the forced play.
- Clean scenery: possible: the ULA holds the room without figures all the time
- Smooth redesign: rooms do not scroll. A walk to the next cell is 8 pictures; a glide between them is possible as a later option.
- Blitter evaluation: CPU: 768 bytes a box, made byte by byte through masks; no plain block is left to transfer
- Draws 0x804F: box to screen, stays, clean room.
- Draws 0x906A: new room, stays; old sprites go by thirds.
- Draws 0x7EE2: dissolve, stays; sprites dissolve too.
- Draws 0x7FE3, 0x7FF5: pause box taken away, stays; sprites come back.
- Draws 0x9E36, 0x9E3E, 0x9E42, 0x9E13, 0x9E25: letters and their colours, stays.
- Draws 0x7F45, 0x7F5E: icons of the lives, compass, stays.
- Draws 0x853E-0x8571: compass letters' colours, stays.
- Draws 0x905E, 0x905F: colours of the room, stays.
- Draws 0x7F23, 0x7F25: colours cleared after the dissolve, stays.
- Draws 0x980D: text of the ending slides, stays.
- Draws 0xC000, 0xC021, 0xFCF0, 0xFD09, 0xFD10 (bank 3): title, menu, ending pictures, stays; no figures of play.
- Event first start: title, menu (bank 3), dissolve, room 1 copied, then the figures one by one.
- Event menu: no figures.
- Event room change: 0x8AE4: the viking walks out, then the next room is built out of sight and copied about 30 to 45 frames later over the old one; no black between.
- Event lost life: 0x978C: 7 pictures of smoke in the viking's cell, a small spider stays while the catcher stands; then the room anew.
- Event game over: 0x810C: figures dissolve with the room, then text.
- Event second game: as the first start (forced).
- Event pause: 0x8776: box over the room, figures stand, cut by the box.
- Event box: the pause box only.
- Event pick-up: none.
- Event switch: 0x8A79: the gate comes or goes by its own box, figures in it included.
- Event skeletons collide: 0x8A4C: smoke in the cell, one of them is gone (its cell 0).
- Event level end: see room change.
- Event ending: 0x8ABC: dissolve with figures, picture and sliding text of bank 3.
- Not understood: none. Not reached: the pause key of a redefined keyboard.
- Biggest risk: a hook at 28 MHz against the interrupt that needs bank 0 at 0xC000; and the start at 0x8179 without BASIC, not yet tried in an emulator.
- Look moment 1: red room, viking and skeleton side by side, each in its own colour.
- Look moment 2: a skeleton behind a low wall, legs cut as in the original.
- Look moment 3: caught: smoke, then the small spider, the skeleton beside it.
- Design asks: effects, outlines, colour differs, items
- Pace start: 50-60:1; 300-310:ENTER; 550-560:ENTER; 800-810:ENTER
- Pace keys: P, A, O, Q
- Pace pass: 0x93B4
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: give the game's blit an empty picture instead of emptying its pictures] worked: when mirrored and shifted copies are made from the pictures all the time, the hook needs the true ones at the blit; pointing the blit at 192 zeros and 192 bytes 255 keeps them and leaves the room clean. Whole recording: screen and memory equal.
- [local: a rule for whose picture it is, tried on every blit] worked: a shared work place says nothing about its picture; the rule was tested against the proof's table 29,999 times before it went into the plan.
- [local: the survey's tail] failed: 0x652B lies in the clean-room buffer the game fills at each room. Warning: check a tail against the buffers and over the whole recording. Cost: none.
- [local: a proof that times only the boxes] failed: room change and dissolve write the screen by other code; their timing was measured only after a second look. Warning: time every writer that takes a figure away. Cost: 15 minutes.

## Friction
- reuse: [local: the replay core and the layers of the inside_outing design]
- retries: [local: one counted check lost: a routine role must be one word group of the fixed list, nothing beside it]
- environment: [none: no workaround]
- hand-rolled: [local: proof, forced play, route trial, kind rule (named in RESUME.md)]
- scratch: [none: nothing kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
