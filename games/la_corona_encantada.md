# la_corona_encantada (48K, flip-screen platform adventure with masked figures)

Techniques: `patch.art-from-own-unpacker`, `patch.restore-speed`

## Next session
Stage: B2 passed 2026-12-23 (beta) with the second build. B3, the full-recording proof, is optional and not started. The build starts from `tape_state.z80`; the recording is for the replay checks.
- Pace start: 80-85:0; 200-205:SPACE
- Pace keys: P
- Pace pass: 0x6BA7

## Snapshot and start (0b)
48K; PC 31688 (0x7BC8); IM 2, DI, I = 0xFD; up to 30 bytes below the interrupted SP; border 0. Plain: la_corona_encantada.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/151 chunks of Corona Encantada, La (2009)(Karoshi Corporation - RELEVO Videogames)(48K-128K)(ES)(en-es).tzx in the recording's start RAM (65%; needs 64): proved, the recording holds the file to process
- Start keys (tested in the simulator from this snapshot): `0` on the menu (frames 20-25), then `SPACE` at the ready screen (frames 120-125); the room is up by frame 300. Default keys: `O` left, `P` right, `Q` jump (tried one at a time, 50 frames each); `A` also moved the figure; `SPACE` in play showed nothing.
- The snapshot waits on the title menu in Spanish; the recording presses 5 there for English.
- The file to process is a tape for 48K and 128K; the recording and this snapshot are 48K.
- Snapshot code: this snapshot carries two POKEs not in the tape: 0x844A and 0x8626 hold C9 (RET) where the tape, loaded in the simulator, holds 3A (LD A,(nn)). Both routines are called once a pass from the main loop (0x6BB0, 0x6BB3). With 3A restored the on-screen clock counts down (19:54 at frame 600, 19:36 at frame 1500); as recorded it stays at 20:00.
- Other differences from the tape load: 154 of 6636 executed bytes; one module is moved by 8 bytes: the recording was made from a slightly different build of the game.

## Suitability and coverage (stage 0)
Moving figures: yes (the player, a white caped figure, and up to three creatures a room over coloured rock). GATE: CHECK (8 open CALL sites below machine-played, 2 machine-played). Clash measured low (0.2% of frames): the gain is mainly figures as sprites in one fixed colour.
- Open call 34163 -> 34300 (0x8573 -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 14 bytes away at 34149 (0x8565). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 34184 -> 34300 (0x8588 -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 4 bytes away at 34188 (0x858C). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 34219 -> 34300 (0x85AB -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 14 bytes away at 34205 (0x859D). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 34240 -> 34300 (0x85C0 -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 4 bytes away at 34244 (0x85C4). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 34275 -> 34300 (0x85E3 -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 14 bytes away at 34261 (0x85D5). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 34296 -> 34300 (0x85F8 -> 0x85FC): none. 2080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 4 bytes away at 34300 (0x85FC). Disposition: fallback (animated scenery tile, as the reached 0x853B: the original is drawn)
- Open call 37061 -> 34728 (0x90C5 -> 0x87A8): none. 190080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 2 bytes away at 37059 (0x90C3). Disposition: fallback (the status panel, not hooked, the original is drawn)
- Open call 37125 -> 34728 (0x9105 -> 0x87A8): none. 190080 pixel / 0 attribute bytes; machine search: 1002209 frames; nearest code run: 16 bytes away at 37141 (0x9115). Disposition: fallback (the status panel, not hooked, the original is drawn)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop 0x6BA6 (HALT), input 0x8B14, state 0x886F and 0x9321, energy 0x8626, clock 0x844A, then a dispatch on (0xCD0C); the play path 0x6BCD is the pass in the Patch plan. Figure list 0xCDB3, count 0xCDB2 (always 4). 0x9A89 shifts through a routine table at 0x9B13 (the CALL at 0x9AD8 is rewritten). Buffer 0xE000-0xEFFF in screen layout, attributes 0xDB63. IM 2 (I = 0xFD, entered at 0xFEFE -> 0x7BC8) writes port 0x7FFD. Pace: waits for the interrupt, one pass every 2 frames.
- inferred: 0x9A89 is the only figure plotter in play; the figure list gives position and graphic, so sprites can be taken from it. 0x8811 draws the status panel (rows 146-167), not figures.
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
  (the whole play area, pixels and the attributes of 0xDB63; at 0x98B6 for every new room and after a coin is taken, before the next pass brings the figures; at 0x98AD for a room of a talking scene, figures included; and from the menu, map, story and end screens)
- Routine 0x98C5: back buffer writer. Evidence: 0x991D LD (HL),A
  (builds the room from the tile numbers at 0xD80B, tiles at 0xB39B, colours at 0xDA63)
- Routine 0x85FC: other. Evidence: 0x8602 LD (HL),A
  (animated 16x8 tiles from (0xCC21), six pictures; the calls at 0x8508 and 0x8518 are the two halves of the room's coin and write the screen only; the pairs 0x853B/0x8550 to 0x85E3/0x85F8 are scenery and write screen and buffer. All ten calls have the same arguments and the same target, so the six calls the recording did not reach need nothing of their own)
- Routine 0x8811: other. Evidence: 0x883A LD (HL),A
  (prints the numbers of the status panel; the two unreached calls of 0x87A8, 0x90C5 and 0x9105, print the same panel)
- Order of a pass (0x6BA6): HALT, input and state (0x8B14, 0x886F), creatures (0x9321), clock and energy (0x8626, 0x844A), 0x9C19 save, 0x9A89 draw, 0x9A3B copy, 0x9BCF take out, tiles (0x84D9), panel (0x87A8).
- Measured (40,000 frames of the recording, 7,963 passes): busy 112,931 T a pass (median; 95 % 122,840), so a pass is exactly two frames (139,776 T, checked in the simulator). In the simulator: save 14,349, draw 36,723, copy 27,126, take out 14,274, the rest about 14,700 T. Figures: 4 in nearly every pass (the player and 3 creatures); two overlap in 12 % of passes.
- The buffer is read only by the copies (0x99B8, 0x99C3, 0x9A7B-0x9A7F), the saves (0x9C46-0x9C4A) and the draw itself (0x9AE0, 0x9AE8, 0x9AF0); nothing reads the screen's attributes. Collision reads the tile numbers (0x8F51 LD A,(HL) in 0xD80B). So figure pixels can stay out of the buffer.
- Nearest finished game: dun_darach; this one is a plain list of 4: no scroll, no clipping, 16-pixel graphics.
- Chosen: none: no card is needed for a masked list on a back buffer that is erased every pass. Rejected: patch.xor-overlay-keep-ula (0x9AE3 AND D: masked, no XOR); patch.pixel-ownership (0x9C02 LDI takes every figure out each pass); patch.ink-rectangle-sprites (no figure routine writes an attribute).
- Graphics: the player's 10 pictures are at 0xBB9B-0xBF5A, 24 lines each. The creatures' 4 pictures each are unpacked at every room change into 0xD4FB, 0xD5FB, 0xD6FB (0x9811, 0x981E, 0x982B CALL 0x9C99) from the table of 12 packed creatures at 0xC81E; the room table 0xCECB (33 bytes a room) names the type at +5, +16 and +27. The build unpacks all 12 with the game's own routine and makes the 4-bit patterns once; they lie in a Next bank.
- Sprites: 18x26 (player) and 18x18 (creature) with the ring, 4 sprites each, 16 in all, and 4 for the coin. Pattern memory: player 40 and three creatures 48 of the 128 4-bit patterns, coin 24: all fit, so nothing is uploaded in play; the three creatures' 6 KB go up at the room change (hook at the third unpack call 0x982B, screen still showing the old room).
- Hook sites (bytes in `docs/sites/la_corona_encantada.json`): 0x9AE0, a line of the draw (24 bytes): its last byte only is worked out, nothing is stored, the rest is JR / JP to the next instruction and NOPs: the same length, registers, flags and R, 35 T less a line. 0x6BD6, 0x901F, 0x9255, 0x92A0 CALL 0x9A3B: the sprites from the list, then the game's copy, which moves scenery only; a figure the beam is on is placed after the copy. 0x99A7 (entry), 0x98AD, 0x98B6: the picture copier in the hook, in quarters, with the game's own LDIR: each figure and the coin leave halfway through the copy of their third, a new coin comes the same way; a talking scene that goes on (0x98AD) moves its figures there and never drops one, new creatures come right after the copy. 0x989C CALL 0x98C5: the builder, then the coin's cells emptied. 0x8508 JP: both halves of the coin: the sprite takes the picture, the plotter writes to the ROM (same time and registers).
- Coin: a pickup, so it leaves the ULA. Its tiles are also in the room picture, so its four cells are emptied in the buffer after 0x98C5 when byte 0 of the room's record at (0xCC1F) is 1 and the record has an address (three of the first seven records have the byte set and no address: nothing is drawn there), and a 16x16 sprite shows the six pictures at 0xC882 (48 bytes apart). Outside a room (menu and story pictures, which use the same animation) the original drawing stays. When the coin is taken 0x90A0 changes the byte and the room is drawn again without it.
- Start state: the recording's snapshot is not the file to process (its two RET pokes stop the clock and the energy count). The tape was loaded in the simulator (`tap2sna --start 0xFEFE`): every hook region (0x6BA6-0x6BED, 0x84D9-0x8611, 0x98C5-0x9C8F, 0x9321-0x949F) is byte for byte the same, and the clock runs. The release is built from the tape's own state; the replay build keeps the recording's two bytes.
- Snapshot code: 0x844A and 0x8626 (C9 in the recording's snapshot, 3A on the tape) are the recording author's pokes, not the game: the released build carries the tape's bytes, the replay build the recording's
- Memory: 357 bytes from 0x5CD0 (the loader's BASIC text, dead once the game runs, and zeros, untouched in all 78,439 frames of the recording; the stack comes down to 0x5F88; 0x5B5C is the game's copy of port 0x7FFD and is kept); the larger part (780 bytes) with its variables in bank 14, paged at slot 5 while a hook runs, the patterns in banks 12 and 13: the IM 2 handler 0x7BC8 is in RAM, touches nothing in slot 5 and its port 0x7FFD write moves only slots 0, 1, 6 and 7. No hook turns interrupts off. Every hook gives R back (an interrupt inside a hook drops the handler's count: the game never reads R).
- Pace (measured): 574 passes in both games over the first 1,500 frames from the tape state with P held: 1.00. The show hook adds about 1,100 T a pass, the draw gives back 35 T a line. A pass of play must not fall under one frame (69,888 T), or the game would run at twice its speed: this is why the draw keeps running.
- Scenes that play by themselves (0x91F9, loops 0x9247 and 0x9292; rooms 21, 0, 12, 36, 41, 47, 13, 43): original / build 1.000 to 1.045 in OverSpec (first build 0.915 to 0.991), 0.998 to 1.017 in JNext, 1.000 to 1.160 in the simulator, which has no contended memory (first build 0.86 to 0.97).
- Blitter evaluation: CPU: 80 to 100 sprite bytes a pass in blocks of 5, below the crossover; at a room change up to 6,144 pattern bytes in blocks of 2,048 (17,312 T at 3.5 MHz, once, sprites off): a DMA job would save under 5 ms a room change that no one sees, so not built.
- Default 1: the player and the three creatures of every room, from all five callers of 0x9A89, become sprites, and the coin.
- Default 2: the rooms, clouds, water, animated tiles, status panel and texts stay on the ULA.
- Default 2: met: the replay finds every screen byte outside the figures' boxes and the coin as the original writes it, attributes included.
- Default 3: the list order, as the original draws it: slot 0 the player at the back, slot 3 in front; the coin behind all of them (the original draws figures over it).
- Default 3: met: sprites 0-3 the coin, 4-7 the player, 8-19 the creatures, a higher number in front; compared with the original's picture where figures overlap, made-up lists in both orders.
- Default 4: one fixed colour per figure type, no attribute written: the player dark white (7, not bright). Creatures by their type number in the table at 0xC81E, in the bright colours the game's rooms use: 0 beast red, 1 snake green, 2 skull cyan, 3 scorpion magenta, 4 fish cyan, 5 bird yellow, 6 spiked ball magenta, 7 ghost green, 8 + 9 guardian red, 10 + 11 king green; the coin bright yellow. All are colours of the original's own screens; the agent's choice, open to change; one table in the build.
- Default 4: met: INKS in nexclash/la_corona_encantada.py, one entry a figure type, never read from the screen; the player 0xB6 (dark white). The room table (0xCECB, 48 rooms of three creatures) joins types 8 + 9 (rooms 22, 31, 38, 42) and 10 + 11 (room 44): the upper and the lower half of one tall creature, one colour and one outline round both; no other pair, none of three parts, none whose parts move apart.
- Default 5: sprites off on every whole-screen copy that is not a room with figures, and until a new room's first copy.
- Design asks: effects, outlines, colour none, unconvertible
- Effects: no shots or explosions were seen; anything drawn by other code stays as the original.
- Unconvertible: none known; the story pictures and the end scene stay as the original.
- See-through effect: no: the plotter masks every figure (0x9AE3 AND D)
- Player colour: dark white
- Player figure: frame 5765, 185,56-198,79: the caped figure of slot 0 (0xCDB3, written from the player's place at 0x887C), moved by O, P and Q
- Figure outline: mask: the scenery is the same white as the figures (clouds, rocks, bushes, tree trunks), so an edge is needed; the game's masks already clear one to two pixels round every figure to black, and that surround is trimmed to the rule: 1 pixel, 4 neighbours, black for every figure (figoutline.trim; the coin has no mask: its filled shape); option `No figure outlines`: pattern data alone (figpaint)
- Paintable: ink 1, inside 2, outline 3; 4-15 free.
- Figure mask: none: the game's own masks are used for the body (black lines and faces inside the figure stay black)
- Paint names: RECOLOUR and COLOURS keyed by figure type (PLAYER, CREATURE0-11, COIN) and picture number, recolour(), colour_identity(), from the first build; scenery_map = scenerypaint.ula_map as the scenery hook (rooms are tile numbers at 0xD80B with one colour a tile at 0xDA63, so a painted tile set can replace them later).
- Joystick: none: the game's own menu offers Kempston, Sinclair and a key choice; kept.
- Speed: the original pace, 25 passes a second.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look moment 1: same room, energy bar and clock; the red beast solid in front of the dark white player, as the original draws them; bird and ball one animation step ahead of the original; nothing left behind
- Look moment 2: same room, energy bar and clock; the beast red and solid beside the dark white player; bird and ball solid over tree and skyline; nothing left behind
- Look moment 3: same room, energy bar and clock; the red beast solid before the middle trunk, clear of the dark white player; bird and ball one picture ahead of the original; nothing left behind
- Look moment 4: same room, energy bar and clock; the red beast solid over the foot of the trunk, the player dark white, bird and ball by their clouds, colours clear; nothing left behind
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Divergence advisory: 1 of 727 passes not proved: an interrupt inside a hook, only R differs.
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 806: 1 open pixel(s) at (125, 115)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 450, (135, 95): look there); h not judged: the gaps of 2 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 506 at (177, 37)); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)

## Lessons
- [kb lesson.back-buffer-copy-and-sprite-commit-timing] failed: the sprites were first shown after the box copy, as the shared lesson says; it ends about screen line 50, so figures would have been torn and the look failed item d. The buffer holds no figures here, so the sprites now change before the copy, in the bottom border. Warning sign: a copy that moves scenery only has nothing for the sprites to wait for.
- [kb lesson.frame-locked-pace] failed, then worked: pace 1.00 in play, but the scenes with a loop of their own (HALT inside) ran at 0.86 to 0.99: the loop does a pass in one or two frames, on the edge, and the hooks' time tipped more of them over. Found after B2. Won back from the draw's dead work, and by going to 28 MHz first (the hooks' slow part is in contended memory: the simulator does not show it). Time every loop that calls the plotter, in an emulator with contention.
- [local: this game's creature table] failed: the design named the twelve types from a sheet of single 16x16 pictures; two pairs are halves of one creature. Found after B2 by looking at every recorded room beside the original. The build now reads the pairs from the room table and refuses one it does not know.
- [local: this game's picture copier takes over a frame] failed: every sprite went off before the copy, up to a frame before the original's figures were wiped; sprites were written while the beam was on them in the scenes. Found with single frames in OverSpec: each figure must be wholly one of its last states.
- [kb lesson.no-rzx-equivalence-check] worked: running both whole games side by side in the simulator with the same keys and comparing all memory at every pass checked the code the recording cannot reach (its author's two pokes) and proved the pace at once; it was the first test after the boot check.
- [card patch.art-from-own-unpacker §Evidence] worked: the twelve creature types come from the game's own unpacker, run at build time; the verifier holds each against the live graphics.
- [local: this game's first coin comes at frame 7,037] failed: the first counted B2 check failed on a coin the 2,000-frame window never reaches. Missing event kinds now come from their first calls in the recording.
- [kb lesson.divergence-classes-timing-or-hook-fault] failed: the second counted check stopped here, 727 of 727 passes: R differed after every hook and a hook variable at 0 was taken for the game's byte. The tool is free, takes three minutes and is not part of the precheck: run it before the counted check. Now 3 of 727 unknown (an interrupt inside a hook, R only).
- [card patch.preserve-r §Failure lookup] failed: three NOPs in place of LD (IY+n),A fetch three opcodes where the store fetches two, so R moved on every line. Then LD A,n / NOP kept R but not A: dead in the game, still a hook side effect in the divergence check. Replace a whole stretch up to where every register is as in the original.
- [kb lesson.every-path-to-the-plotter] failed: the design read 0x98AD as `a room with figures` and 0x98B6 as `a room without`; counting the callers over the recording gave 182 calls of 0x98B6 (every new room) and 72 of 0x98AD (talking scenes): as designed, no room would have had its coin. The count takes three minutes and belongs before the hook table.
- [local: needs a second game with the same pattern before a card] failed: the recording proof passed (98/151) but its start state froze the clock with two RET pokes; the survey's code comparison does not run for a tape. Sign: a clock that never moves; found by comparing executed bytes with the loaded tape.
- [local: this recording's own two pokes] worked: the screen clock with recorded and with restored bytes proved them.
- [local: this game's creature graphics] failed: the first design took them from the snapshot, where the area is still empty (unpacked per room).
- [local: a two-frame pass that the draw alone keeps above one frame] worked: time each call of the main loop; check the pace from both sides.
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.

## Friction
- reuse: [card patch.art-from-own-unpacker §Evidence] the unpacker run, the speed macros, hooklib, simpool and figoutline.trim as they are; dun_darach.py the verifier's model.
- retries: [kb lesson.divergence-classes-timing-or-hook-fault] two counted B2 fails (a window with no coin; the divergence check on R), a design-change after them, one before them (the sprites moved to before the box copy).
- environment: [none: no trouble with tools or machines]
- hand-rolled: [kb lesson.no-rzx-equivalence-check] free_check() (both whole games side by side) is written in this engine; another game would need the same.
- scratch: [local: caller counts, room pictures] probes outside the repo; the plan and the lessons hold what they showed.

## Design changes
- B1: 0x98B6 is every new room, 0x98AD only the talking scenes: both show the coin; the show hook sends a creature's pictures when its type changes.
- B2: the sprites change before the box copy, not after it (torn figures about line 50; the copy moves scenery only).
- B2 (2026-12-23): the three stores become loads, not NOPs, and every hook gives R back.
- B2, second build (2026-12-23): two-part creatures, figures leave with the copy, no write under the beam, the scenes' time won back; the coin's two hooks are one.

## Technique use
- patch.preserve-r: used (every hook: a constant from the hook's entry to its exit, measured by the verifier, which now compares R).
- patch.art-from-own-unpacker: helped: all twelve creature types made at build time, no game data stored.
- patch.restore-speed: helped: the speed macros as they are.

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.back-buffer-copy-and-sprite-commit-timing: corrected: the commit goes before a copy that moves scenery only.
- lesson.7ffd-write-maps-rom-over-slot-1: helped: the interrupt handler writes port 0x7FFD, so the pattern pages are mapped at slot 5.

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design from the code; release from the tape state; bulk).
- 2026-12-22 stage B2 parked: two counted checks failed (no coin in the window; R in the divergence check).
- 2026-12-22 stage B1 (hooks, build from the tape state; free run of both games identical over 574 passes; every hook compared in the replay).
- 2026-12-23 stage B2 (B2 passed on the third counted check after the owner's unpark; both earlier causes fixed; pace 1.00 in play, slower in a talking scene (open)): 2 retries (design-change).
- 2026-12-23 stage B2 (the second build: two-part creatures, figures leave with the copy, no write under the beam, the scenes' time won back; B2 passed on its first counted check).
- 2026-12-27: outline and colours are paint; default build as before.
