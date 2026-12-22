# la_corona_encantada (48K, flip-screen platform adventure with masked figures)

## Next session
Stage: A1 done (design from the code, bulk mode); B1 (hooks and a booting build) is open. Inputs: la_corona_encantada.z80 sha256 71c6014ca4e6, la_corona_encantada.rzx sha256 e16acadec76c, and the tape (the file to process). Start with: `python tools/runner.py -d FOLDER next` (stage B1).
- Pace start: 20-25:0; 120-125:SPACE
- Pace keys: P
- Pace pass: 0x6BA7

## Snapshot and start (0b)
48K; PC 31688 (0x7BC8); IM 2, DI, I = 0xFD; up to 30 bytes below the interrupted SP; border 0. Plain: la_corona_encantada.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/151 chunks of Corona Encantada, La (2009)(Karoshi Corporation - RELEVO Videogames)(48K-128K)(ES)(en-es).tzx in the recording's start RAM (65%; needs 64): proved, the recording holds the file to process
- Start keys (tested in the simulator from this snapshot): `0` on the menu (frames 20-25), then `SPACE` at the ready screen (frames 120-125); the room is up by frame 300. Default keys: `O` left, `P` right, `Q` jump (tried one at a time, 50 frames each); `A` also moved the figure; `SPACE` in play showed nothing.
- The snapshot waits on the title menu in Spanish; the recording presses 5 there for English.
- The file to process is a tape for 48K and 128K; the recording and this snapshot are 48K.
- Snapshot code: this snapshot carries two POKEs not in the tape: 0x844A and 0x8626 hold C9 (RET) where the tape, loaded in the simulator, holds 3A (LD A,(nn)). Both routines are called once a pass from the main loop (0x6BB0, 0x6BB3). With 3A restored the on-screen clock counts down (19:54 at frame 600, 19:36 at frame 1500); as recorded it stays at 20:00.
- Other differences from the tape load: 154 of 6636 executed bytes; some are one module moved by 8 bytes (0x6B4E and 0xFAC4 hold operands 8 lower), so the recording was made from a slightly different build of the same game.

## Suitability and coverage (stage 0)
Moving figures: yes (the player, a white caped figure, and up to three creatures a room over coloured rock). GATE: CHECK (8 open CALL sites below machine-played, 2 machine-played). Clash measured low (0.2% of frames): the gain is mainly figures as sprites in one fixed colour.
- Open call 34163 -> 34300 (0x8573 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34149 (0x8565); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 34184 -> 34300 (0x8588 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34188 (0x858C); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 34219 -> 34300 (0x85AB -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34205 (0x859D); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 34240 -> 34300 (0x85C0 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34244 (0x85C4); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 34275 -> 34300 (0x85E3 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34261 (0x85D5); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 34296 -> 34300 (0x85F8 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34300 (0x85FC); prompts answered: 51. Disposition: fallback (animated scenery tile: the same call as the reached 0x853B / 0x8550, not hooked, the original is drawn)
- Open call 37061 -> 34728 (0x90C5 -> 0x87A8): none. the survey reads screen copier from a code signature (read the code), 190080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 2 bytes away at 37059 (0x90C3); prompts answered: 51. Disposition: fallback (the status panel, not hooked, the original is drawn)
- Open call 37125 -> 34728 (0x9105 -> 0x87A8): none. the survey reads screen copier from a code signature (read the code), 190080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 16 bytes away at 37141 (0x9115); prompts answered: 51. Disposition: fallback (the status panel, not hooked, the original is drawn)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop: HALT at 0x6BA6, CALL 0x8B14 at 0x6BA7 (player input), 0x886F, 0x9321 (state, frame counters), 0x8626, 0x844A, then a state dispatch on (0xCD0C); play path 0x6BCD: 0x84A3, 0x9C19 (buffer address of each figure), 0x9A89 (masked draw of the figure list), 0x9A3B (copies the old and new rectangles to the screen through 0x9A71, LDI x3), 0x9BCF (takes the figures out of the buffer), 0x84D9, 0x87A8, JP 0x6BA6. Figure list at 0xCDB3, count at 0xCDB2 (4 on every recorded frame), x = 255 skips a slot. 0x9A89 draws 16-pixel figures with mask and graphic, shifted through a routine table at 0x9B13 (the CALL at 0x9AD8 is rewritten), three bytes a row: AND/OR/LD (IY+0..2) at 0x9AE0-0x9AF7. Buffer 0xE000-0xEFFF in screen layout; 0x99A7 copies it whole (LDIR) with attributes from 0xDB63 on a room change; 0x98C5 builds the room. IM 2 (I = 0xFD, handler entered at 0xFEFE -> 0x7BC8) writes port 0x7FFD (music on 128K). Pace: waits for the interrupt; 215 passes of 0x6BA7 in the dry run (about one every 2 frames).
- inferred: 0x9A89 is the only figure plotter in play (the back-buffer writers 0x9BCF and 0x9A89 write the same spans); the figure list gives position and graphic, so sprites can be taken from it. 0x8811 draws the status panel (rows 146-167), not figures.
- settled at A1: 0x8626 and 0x844A are the energy count and the clock; the unreached calls of 0x85FC and 0x87A8 pass the same arguments as the reached ones (Patch plan). Still unknown: figures outside the list in rooms and end scenes the recording does not show.

## Patch plan (STANDARD 4-5)
- Routine 0x9A89: figure plotter. Evidence: 0x9AE5 LD (IY+0),A
  (the only figure plotter: walks the list at 0xCDB3, count 0xCDB2 = 4, 16 bytes a slot: +0 y (255: none), +1 x, +2/3 graphic, +4 lines, +6/7 save area, +8..10 this place, +11..13 the last place; draws into the back buffer 0xE000: a line is mask, graphic, mask, graphic (16 pixels), shifted by x AND 7, 0x9AE3 AND D, 0x9AE4 OR H; callers 0x6BD3 in play, 0x901C, 0x9252, 0x929D in the message scenes, 0x98AA at a room's first picture)
- Routine 0x9C19: back buffer writer. Evidence: 0x9C46 LDI
  (before the draw: saves the buffer under each figure, 3 bytes a line)
- Routine 0x9BCF: erase. Evidence: 0x9C02 LDI
  (after the copy: puts the saved bytes back into the buffer and moves this place to last place)
- Routine 0x9A71: screen copier. Evidence: 0x9A7B LDI
  (copies the old and the new rectangle of each figure from the buffer to the screen, 3 bytes a line; called by 0x9A3B, itself called at 0x6BD6, 0x901F, 0x9255, 0x92A0)
- Routine 0x99A7: screen copier. Evidence: 0x99B8 LDIR
  (the whole play area, pixels and the attributes of 0xDB63; at 0x98AD for a room with figures, at 0x98B6 without, and from the menu, map and end screens)
- Routine 0x98C5: back buffer writer. Evidence: 0x991D LD (HL),A
  (builds the room from the tile numbers at 0xD80B, tiles at 0xB39B, colours at 0xDA63)
- Routine 0x85FC: other. Evidence: 0x8602 LD (HL),A
  (animated 16x8 tiles from (0xCC21), six pictures; the calls at 0x8508 and 0x8518 are the two halves of the room's coin and write the screen only; the pairs 0x853B/0x8550 to 0x85E3/0x85F8 are scenery and write screen and buffer. All ten calls have the same arguments and the same target, so the six calls the recording did not reach need nothing of their own)
- Routine 0x8811: other. Evidence: 0x883A LD (HL),A
  (prints the numbers of the status panel; the two unreached calls of 0x87A8, 0x90C5 and 0x9105, print the same panel)
- Order of a pass (0x6BA6): HALT, player input and state (0x8B14, 0x886F), creatures (0x9321), clock and energy (0x8626, 0x844A), 0x9C19 save, 0x9A89 draw, 0x9A3B copy, 0x9BCF take out, tile animation (0x84D9), panel (0x87A8).
- Measured (40,000 frames of the recording, 7,963 passes): busy 112,931 T a pass (median; 95 % 122,840), so a pass is exactly two frames (139,776 T, checked in the simulator). In the simulator: save 14,349, draw 36,723, copy 27,126, take out 14,274, the rest about 14,700 T. Figures: 4 in nearly every pass (the player and 3 creatures); two overlap in 12 % of passes.
- The buffer is read only by the copies (0x99B8, 0x99C3, 0x9A7B-0x9A7F), the saves (0x9C46-0x9C4A) and the draw itself (0x9AE0, 0x9AE8, 0x9AF0); nothing reads the screen's attributes. Collision reads the tile numbers (0x8F51 LD A,(HL) in 0xD80B). So figure pixels can stay out of the buffer.
- Nearest finished game: dun_darach (save, masked draw, copy, take out, with the sprites shown at the copy). This one is simpler: a plain list of 4, no scroll, no clipping, fixed 16-pixel graphics, no mirroring.
- Chosen: none: no card is needed for a masked list on a back buffer that is erased every pass. Rejected: patch.xor-overlay-keep-ula (0x9AE3 AND D / 0x9AE4 OR H: masked, no XOR); patch.pixel-ownership (0x9C02 LDI takes every figure out each pass); patch.ink-rectangle-sprites (no figure routine writes an attribute); patch.figure-glide (a later option: the 25 pictures a second could be shown as 50).
- Graphics: the player's 10 pictures are at 0xBB9B-0xBF5A, 24 lines each. The creatures' 4 pictures each are unpacked at every room change into 0xD4FB, 0xD5FB, 0xD6FB (0x9811, 0x981E, 0x982B CALL 0x9C99) from the table of 12 packed creatures at 0xC81E; the room table 0xCECB (33 bytes a room) names the type at +5, +16 and +27. The build unpacks all 12 with the game's own routine and makes the 4-bit patterns once; they lie in a Next bank.
- Sprites: 18x26 (player) and 18x18 (creature) with the ring, 4 sprites each, 16 in all, and 4 for the coin. Pattern memory: player 40 and three creatures 48 of the 128 4-bit patterns, coin 24: all fit, so nothing is uploaded in play; the three creatures' 6 KB go up at the room change (hook at the third unpack call 0x982B, screen still showing the old room).
- Hook sites (B1 checks every byte): the stores 0x9AE5, 0x9AED, 0x9AF5 LD (IY+n),A become three NOPs each (the draw keeps its time and state, the buffer stays clean); 0x6BD6, 0x901F, 0x9255, 0x92A0 CALL 0x9A3B: the game's copy, then the sprites are placed from the list; 0x98AD CALL 0x99A7: the copy, then the sprites; 0x98B6 and the entry 0x99A7 for every other caller: all sprites off; 0x982B CALL 0x9C99: the call, then the patterns of the room's creatures; 0x8508 and 0x8518 CALL 0x85FC: the coin sprite.
- Coin: a pickup, so it leaves the ULA: the coin's tiles are also in the room picture (its four cells in 0xE000 hold it, and carry yellow and white attributes), so the hook blanks those 4 cells in the buffer after 0x98C5 when byte 0 of the room's record at (0xCC1F) is 1, and shows a 16x16 sprite with the six pictures at 0xC882 (48 bytes apart); when the coin is taken 0x90A0 changes that byte and the room is drawn again without it.
- Start state: the recording's snapshot is not the file to process: 0x844A and 0x8626 hold RET where the tape holds LD A,(nn), which stops the clock and the energy count. The tape was loaded in the simulator (`tap2sna --start 0xFEFE`): every hook region (0x6BA6-0x6BED, 0x84D9-0x8611, 0x98C5-0x9C8F, 0x9321-0x949F) is byte for byte the same, and the clock runs. The release is built from the tape's own state; a build from the recording's snapshot is only for the replay checks and must leave the two bytes alone there, because the recording was made with them.
- Snapshot code: 0x844A and 0x8626 (C9 in the recording's snapshot, 3A on the tape) are the recording author's pokes, not the game: the released build carries the tape's bytes (site check on both), the replay build the recording's
- Memory: hook stubs in 0x5D00-0x5F00 (0x5B5D-0x5F89 untouched in the survey's 15,252 frames, 1,069 bytes; the stack comes down to 0x5F8A; 0x5B5C is the game's own copy of port 0x7FFD and must be kept); code and tables in Next banks paged at slot 0 inside a hook. IM 2 handler 0x7BC8 is in RAM, uses no ROM and writes port 0x7FFD every frame (0x7B4C, 0x7B5C): on the Next that pages slots 6 and 7, so hooks never keep their own page there.
- Pace plan (at least 0.96): the pass is 112,931 T of 139,776, so about 26,800 T are free; the hooks run at 28 MHz and place at most 20 sprites. The pass must also not fall under one frame (69,888 T), or the game would run at twice its speed: this is why the draw keeps running with its stores out and is not skipped. Expected 1.00.
- Blitter evaluation: not used because nothing but 5 bytes a sprite moves in play; the 6 KB at a room change are a one-off while the screen stands still and may use the CPU path (about 12 ms at 28 MHz) or a DMA job on core 3.03.00 later.
- Default 1: the player and the three creatures of every room, from all five callers of 0x9A89, become sprites, and the coin.
- Default 2: the rooms, clouds, water, animated tiles, status panel and texts stay on the ULA.
- Default 3: the list order, as the original draws it: slot 0 the player at the back, slot 3 in front; the coin behind all of them (the original draws figures over it).
- Default 4: one fixed colour per figure type, no attribute written: the player dark white (7, not bright). Creatures by their type number in the table at 0xC81E: 0 beast red, 1 snake green, 2 skull cyan, 3 scorpion magenta, 4 fish cyan, 5 bird yellow, 6 spiked ball magenta, 7 ghost green, 8 lion yellow, 9 mask red, 10 jester green, 11 king yellow; the coin bright yellow. All are colours of the original's own screens; the agent's choice, open to change; one table in the build.
- Default 5: sprites off on every whole-screen copy that is not a room with figures (menu, map, story and end screens), and until a new room's first copy.
- Design asks: effects, outlines, colour none, unconvertible
- Effects: no shots or explosions were seen in the recording's first 40,000 frames; anything of the kind drawn by other code stays as the original.
- Unconvertible: none known. Shown as the original: the story pictures and the end scene (0xFB0E-0xFCD6).
- See-through effect: no: the plotter masks every figure (0x9AE3 AND D)
- Player colour: dark white
- Player figure: frame 5765, 185,56-198,79: the caped figure of slot 0 (0xCDB3, written from the player's place at 0x887C), moved by O, P and Q
- Figure outline: shape: the scenery is the same white as the figures (clouds, rocks, bushes, tree trunks), so an edge is needed; the game's masks already clear one to two pixels round every figure to black, and the ring is that surround brought to the rule: 1 pixel, 4 neighbours, black for every figure; option `No figure outlines`
- Figure mask: none: the game's own masks are used for the body (black lines and faces inside the figure stay black)
- Paint names: RECOLOUR and COLOURS keyed by figure type (PLAYER, CREATURE0-11, COIN) and picture number, recolour(), colour_identity(), from the first build; scenery_map = scenerypaint.ula_map as the scenery hook (rooms are tile numbers at 0xD80B with one colour a tile at 0xDA63, so a painted tile set can replace them later).
- Joystick: none: the game offers Kempston and Sinclair joysticks and its own key choice in its menu (2, 3, 4); kept.
- Speed: the original pace, 25 passes a second.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: needs a second game with the same pattern before a card] failed: the recording proof passed (98/151) but its start state froze the game clock with two RET pokes; the survey code comparison does not run for a tape, so it was found by loading the tape in the simulator and comparing executed bytes; a clock that never moves on screen was the sign.
- [local: a general habit, already asked by the batch brief] worked: comparing the clock on screen between recorded and restored bytes proved the pokes in two short simulator runs.
- [local: this game's creature graphics] failed: the first design took the creature pictures from the snapshot, where the area is still empty: they are unpacked per room. Warning sign: the plotter's graphic addresses stay the same in every room while the pictures on screen differ. A writer watch on the graphics area gave the unpacker and its table of 12 types.
- [local: this game's pace] worked: timing each call of the main loop in a free run showed that dropping the draw, save and copy would bring a two-frame pass near one frame, so the draw must keep its time: check the pace from both sides before taking work out.

## Friction
- reuse: [none: nothing to report at the survey stage]
- retries: [none: nothing to report at the survey stage]
- environment: [none: nothing to report at the survey stage]
- hand-rolled: [none: nothing to report at the survey stage]
- scratch: [none: nothing to report at the survey stage]

## Technique use
- [none: survey stage only, no card or probe was applied]

## Lesson use
- [none: no shared lesson was applied during the survey]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design from the code: list plotter 0x9A89, copy 0x9A3B, creatures unpacked per room from 0xC81E, coin 0x85FC; release from the tape state; bulk).
