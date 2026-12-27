# Oddi the Viking (128K, isometric room puzzle with moving figures)

Techniques: `patch.scratch-redirect`, `patch.scenery-edge-masks`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board (the pause and the room's dissolve over figures too). Inputs: oddi_the_viking.z80, oddi_the_viking.rzx (MD5 d8179d2e, 55360aa7). The hooks: asm/oddi_the_viking_hooks.asm; the verifier in nexclash/oddi_the_viking.py.

## Snapshot and start (0b)
128K; PC 56 (0x0038); IM 1, DI, I = 0x00; up to 30 bytes below the interrupted SP; border 0. Plain: oddi_the_viking.nex: tail at 0x652B (the survey's choice; NOT free: it lies in the clean-room buffer, see Memory scan); 0x5B00-0x5BFF kept (4 bytes the game reads there, first 0x5B5C); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory) | 128K BASIC: every statement pages ROM 0 - the Next build must not run it (Commando: loader run in the toolkit + a front end, games/commando.md). Handled by: the snapshot itself is converted: it stands in the loader's machine code at 0x6600 (KEY-SCAN of the 48K ROM), which shows the loading picture until a key is pressed and let go and then jumps to 0x8179. No BASIC line runs; all of the game is in memory already (29 bytes change until 0x8179, all system variables and stack). Tested: every named site has its bytes in the snapshot, and the build starts and plays.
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
- Design, start-up: nothing but the hooks' page, the tiles' page and the stubs. No empty pair is needed: for a figure the game's loop is left out altogether and its end registers are handed back (corrected at B1). The game's own pictures stay as they are.
- Design, hook 1 (0x93EC, 11 52 7C; on at 0x93FD behind the loop; not at 0x93EF: its third byte 0x93F1 is the loop's target): the moving or single figure: its true picture (HL, IX) goes into a second box in the hooks' page: part (body, inside, outline) and kind of every solid dot. A gate (see the rule) is left to the game (on at 0x93EF) and clears the second box where its mask is 0 or its ink 1.
- Design, hook 2 (0x94BB, DD 19 19; on at 0x94BE for a wall, at 0x94EC for a figure): a piece from the cell list: offset E, C bytes wide, A rows, first byte B - 1 of the box. Low wall (HL 0xAA66-0xAD65): both ADDs, the game draws it, the second box is cleared under it. Figure: as hook 1, only for these bytes.
- Design, hook 3 (0x9415, CD 3B 80): the game's copy, then the second box becomes sprite pixels at the place of the box (0x7DE4, one row up when 0x9364 returns carry, already done here); what other figures had inside the box is replaced, outside it stays. Second box cleared at 0x93C9 (CD 5C 80, the fetch of the clean room, which the hook also runs at 28 MHz; the design had 0x93CC).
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
- Start: the recording's snapshot, in the loader's wait for a key (code at 0x6600), picture shown, any key goes on as in the original; the design's made start at 0x8179 is not needed (corrected at B1: no BASIC runs either way). The 48K ROM comes with the build (KEY-SCAN; 0x0038 with the music off).
- Reads its own picture: no: see the trial of the route. The pause menu saves and restores the screen (0x7FA7) and gets the clean room.
- Patched places (they differ at the start): 0x93EC-0x93EE, 0x94BB-0x94BD, 0x9415-0x9417, 0x93C9-0x93CB, 0x9061-0x9063, 0x7EF9-0x7EFC, 0x8776-0x8778, 0x87BA-0x87BC; no other code reads them. The game plants operands at 0x8DDF, 0x8DEA, 0x8DF6, 0x8E01, 0x8022, 0x8025, 0x803A, 0x8049, 0x804C, 0x8F95, 0x97D8: none in a hooked instruction.
- Default 1: met: viking, skeletons and smoke are sprites, solid, cut by low walls and figures in front.
- Default 2: met: room, gates, switches, lives, compass, texts stay on the ULA.
- Default 3: met: the game's own order and masks in each box.
- Default 4: met: one fixed colour a kind: viking dark white, both skeletons bright yellow, smoke bright white. Provisional. Weak spot: yellow skeletons in the yellow rooms are told apart by their black edge only; no colour is free of all six room inks.
- Default 5: met: kept as the original: frame 1111 viking and skeleton stand in the room in both pictures; no label turns sprites off, figures go when the game clears them (menus, pause, dissolve: see Results).
- Player colour: dark white: the original gives him none: measured at the 41 room starts of the recording, a room has one bright ink on black for walls, floor and figures alike (red 7, magenta 7, green 6, cyan 7, yellow 7, white 7 of 41), so his colour changes with the room
- Figure mask: viking frame 1111 7,3-34,34 body: the box is the look's whole region between viking and skeleton (it needs that size); claimed are only its 5 sprite pixels (122,125) (123,125) (126,128) (130,126) (129,127): each is ink of the skeleton's own picture, yellow in the build, shown in ink colour by the original; none is in the viking's mask. Not a gap of the viking being filled.
- Player figure: frame 9778, 65,96-87,131: the viking, cell (0x7DEB)
- Figure plotters: 0x93EB-0x9402, 0x9485-0x94F2: the loop for the moving figure and the one for the pieces
- Figure buffer: 0x7C52-0x7D11: drawn by 0x93EB-0x9402, 0x9485-0x94F2; copied by 0x803B-0x805B: the box holds the room without its figures, they are sprites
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
- Blitter evaluation: CPU: the second box is made byte by byte through masks, a tile is one 128 byte pattern (6 a box in the middle, 10 at most: 776 and 1,280 bytes), sent with OTIR: 128 bytes a block, below the crossover, no DMA. T a call at 3.5 MHz, mean / worst over 9,000 frames, no waits: clean room 2,794 / 2,867 (the game's own 11,841), figure 2,770 / 9,483 (14,469), piece 3,215 / 11,668 (6,953), box to the screen with its sprites 10,299 / 23,436 (12,698).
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
- Biggest risk: was the hook at 28 MHz against the interrupt that needs bank 0 at 0xC000: the hooks work in slots 1 and 5 with interrupts on, and the interrupt touches neither.
- Look moment 1: same red room and four lives in both; viking dark white, skeleton bright yellow close on his right, each solid with its black edge; low walls cut the viking's feet as in the original.
- Look moment 2: skeleton one step further right with its lower leg cut by the low wall as in the original (one walking pose apart); viking unchanged; three lives in both; nothing left behind where it stood.
- Look moment 3: skeleton facing front, skull and ribs clear in yellow, floor lines seen between its legs; viking behind the low walls as in the original; two lives in both.
- Look moment 4: skeleton further right with a bent arm, floor seen through the bend as in the original; viking unchanged; one life in both; no dots left on the floor.
- Design asks: effects, outlines, colour differs, items
- Pace start: 50-60:1; 300-310:ENTER; 550-560:ENTER; 800-810:ENTER
- Pace keys: P, A, O, Q
- Pace loop: 0x7F13: 1.0000 the recording's dissolve with figures, 15 steps, 82 frames both (simulator, waits, interrupts); before the repair 82 against 92, 0.8913
- Pace loop: 0x9D0A: 1.0000 whole recording, frames of the original against the build's at every HALT
- Pace loop: 0x8CB4: 1.0000 the same
- Pace loop: 0x80CD: 1.0000 the same
- Pace loop: 0x8D89: 0.9998 the same
- Pace pass: 0x93B4
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: the gaps of 1 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 1411 (build frame 1406) at (131, 125)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- demonstrated (simulator): the recording's first 20,000 frames, 6 rooms: 2,304 boxes compared (registers, memory, screen, sprite layer), 1,012,782 figure dots, at most 15 sprites: IDENTICAL; time of the boxes 0.998 of the original. 180 unit cases with and without outlines pass; 21 broken builds caught.
- demonstrated (simulator), build before the dissolve's repair (its other hooks are unchanged): the whole recording, 166,732 frames, all 41 room events: 23,705 boxes compared, 10,354,302 figure dots, at most 21 sprites, 123,624 screens: IDENTICAL; time of all boxes 0.9997 of the original, one box 0.979 to 1.048.
- demonstrated (JNext; OverSpec: PLAYS), same earlier build: play reached.
- Pause and dissolve: in the original's whole recording (166,732 frames) the dissolve starts at frames 59, 404, 652, 2161, 166328 and 166579, the pause never. One has figures on the screen (166328, 10 tiles): identical at each of its 92 passes and 15 HALTs, new build too; OverSpec, earlier build, showed them dissolving with the room. The pause is tested by unit cases only.
- Dissolve, its time: a step is 1 to 8 passes (54,100 T each with waits) and a HALT, no time to spare; the hook's 2,200 T (1 tile) to 11,400 T (21) a pass made 10 of 15 steps a frame late. Now the next pass of a step runs at 7 MHz and the hook waits out what that wins, less its own time, counted in lines at 3.5 MHz (an interrupt keeps its full length). Step of 8 passes, 21 tiles: 443,240 T original, 442,526 build (simulator, waits and interrupts, mean of 4 places of the frame). One pass alone is unpaid: over about 19 tiles the first step can end a frame late, once a dissolve. The interrupt only sends music, no timing of its own.
- Look item h at frame 1111 (5 pixels) was the neighbouring skeleton's ink, not a fault: viking and skeleton share sprite tiles; see the Figure mask line.

## Engine (as built)
- The second box is four bit planes of 192 bytes in the hooks' page (RAM page 26, slot 1 while a hook runs); at the copy it becomes 4-bit tiles of 16 x 16 on a fixed grid of the screen, patterns sent only for changed tiles. Tile bytes: page 27, slot 5, inside a hook only.
- Time account: every hook notes what the game's own code would have taken less what it took (raster lines); the box copy waits the rest out before it writes, and carries an overdraft of up to 60 lines to the next boxes. The hooks' own time is in the account.
- Paint: body, inside and outline of the three kinds are nine palette entries; 10 to 15 are free. The no-outline build is the same code with two tables changed; `dress_figures` makes it from the finished build byte for byte.
- Unit cases run the game's own code from its own call, with every picture, both sides, all steps, walls, gates, pieces, pause box and dissolve.

## Pacing measurement
- demonstrated (JNext): 60 updates, sprite build against plain: penalty -0.01 % (7.16 s both), game state equal at every update up to 74; free pre-check pace 1.0001.
- demonstrated (JNext), 400 updates asked with four other key orders: 160 updates, sprite build against plain, penalty -0.55 % (busiest third -0.35 %, longest interrupt gap 20.3 ms both), game state equal at every update up to 165; 60 updates, penalty -0.69 %. The other two orders gave 23 and 2 updates and no figure: a key held into a wall makes no update.

## Dependency investigation
The trial of the route (Patch plan) drew no figure over the whole recording: the screen equals the clean room, memory differs only in the box and 5 dead bytes below SP. The verifier compares memory again at every hooked place.

## Lessons
- [local: give the game's blit an empty picture instead of emptying its pictures] worked: when mirrored and shifted copies are made from the pictures all the time, the hook needs the true ones at the blit; pointing the blit at 192 zeros and 192 bytes 255 keeps them and leaves the room clean. Whole recording: screen and memory equal.
- [local: a rule for whose picture it is, tried on every blit] worked: a shared work place says nothing about its picture; the rule was tested against the proof's table 29,999 times before it went into the plan.
- [local: the survey's tail at 0x652B lies in this game's room buffer] failed: 0x652B lies in the clean-room buffer the game fills at each room. Warning: check a tail against the buffers and over the whole recording. Cost: none.
- [local: a proof that times only the boxes] failed: room change and dissolve write the screen by other code; their timing was measured only after a second look. Warning: time every writer that takes a figure away. Cost: 15 minutes.
- [local: B1 hands back the loop's end registers] worked: no empty picture was needed: for a figure the game's loop is left out altogether; the design's empty pair was dropped, the whole 20,000 frames compare identical.
- [kb lesson.look-gap-filled-by-a-neighbour: evidence here] worked: each figure's own picture and mask matched to the frame (skeleton exact, 100 %) showed the 5 "filled gap" pixels are the skeleton's ink; the engine stayed as it was.
- [local: a skipped piece also skips the walk to its first byte] failed: the hooks paid for the pieces the game no longer draws, but not for its walk to each piece's first byte: single boxes were too fast, the total hid it. Warning: look at the fastest box of the whole recording, not only at the total. Cost: one new build and its checks.
- [local: an average over scenes with and without figures hides a slow one] failed: the dissolve's HALT stood at 0.9758 over all dissolves of the recording, while the one with figures alone ran at 0.89. Warning: give a loop's pace for the scenes that carry figures, apart from the empty ones. Cost: a repair after the build was finished.
- [local: lend the game's next pass 7 MHz and wait out the gain] worked: for a loop with no spare time; the wait counts raster lines at 3.5 MHz, so it needs no table for the tiles and an interrupt in it is not swallowed (a wait to a target line lost up to 22,000 T a step that way).

## Friction
- reuse: [local: the replay core and the layers of the inside_outing design]
- retries: [local: one counted check lost: a routine role must be one word group of the fixed list, nothing beside it]
- environment: [none: no workaround]
- hand-rolled: [local: proof, forced play, route trial, kind rule, and a picture match for the look's item h]
- scratch: [none: nothing kept]

## Technique use
- patch.scratch-redirect: used
- patch.scenery-edge-masks: used
- patch.pace-limiter: used

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, unit cases, 21 broken builds caught, free pre-check; no counted check yet).
