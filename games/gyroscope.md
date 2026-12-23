# Gyroscope (128K, isometric gyroscope rolling down scrolling slopes)

Techniques: `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed 2026-12-24, beta 1. Next: a board test; B3 is optional. Inputs: rec_snapshot.z80 sha256 536fc3af0527, rec.rzx sha256 704e5a4b1803, 15322 frames. Files: asm/gyroscope_hooks.asm, nexclash/gyroscope.py, docs/sites/gyroscope.json. The published 48K dump of the game is the same code on a 48K machine; the engine takes the 128K state only.

## Snapshot and start (0b)
128K; PC 50453 (0xC515); IM 1, DI, I = 0x00; up to 26 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 158/161 chunks of Gyroscope (1985)(Melbourne House).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: OK - every CALL site to the top plot routines in code that ran was reached. Seen: the player's gyroscope (16x16, black on the landscape) and up to two other moving things (swirl / fragment creatures, record list at 0xE973); coloured isometric scenery that scrolls.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xE36E: figure plotter. A = frame number, graphic at 0xEA8A + A*64 (IX+0/1 data, IX+32/33 mask), shifted 0..7 by 0xE408 into 3 bytes (scratch 0xE4F9), stores at 0xE3D3 0xE3DC 0xE3E4 to the screen address at (0xE4FC), looked up from tables 0xFE00/0xFF00 (0xE3F4). 48 bytes a call = 3 x 16.
- observed: 0xE474: saves the scenery under a figure (writes into the per-figure buffer at 0xF46A + A*48); 0xE427: copies it back to the screen (the erase). Callers 0xD0A4 (player) and 0xE882 (others).
- observed: Player path: 0xD0A8: CALL 0xD1A7, 0xE474 (save), CALL 0xD1A7, frame counter 0xD7D7 mod 6, CALL 0xE36E at 0xD0BF. Others: loop at 0xE862 over 2 records at 0xE973 (IX+0 frame, +1 x, +2 y, +3/+4 old position, +5..+7 animation): restore 0xE882, save 0xE892, draw 0xE8B4. Further plot calls 0xD741 0xD75C.
- observed: The landscape is scrolled by the ROM routine 0x0E00 (71 percent of pixel bytes, 432 calls, about 141000 T each) from 0xE81D and 0xE768; new rows are printed by 0xE7C5.
- observed: Pacing: frame-wait (survey play fact). 13084 interrupts in 15322 frames; IM 2 (I=0x3A, vector at 0x3AFF, handler at 0xFFFF) and IM 1 both seen; OUT (C) writes to 7FFD at 0x3888-0x389C in the handler; no bank other than 0 paged at 0xC000, screen bank 5 only.
- observed: Start key (simulator, from the run's snapshot, which is at the menu): 0 (keyboard). Keys, from the menu's code (0xE64F-0xE6D6): 0 = Q up, Z down, I left, P right; 1 = Kempston; 2 = 7, 6, 5, 8; 3 = 4, 3, 1, 2. In play 0 quits (0xCF0E). Of the measured keys Q, A, O, P only Q and P steer.
- inferred: Figures are drawn straight on the screen with save and restore, so the clean scenery is already on the screen once a figure is removed.
- inferred: The survey's see-through candidate is the figures wearing the scenery's colours: they have no colour of their own.
- observed (A1): no game logic reads screen pixels: boxes (0xD45D) and a RAM floor map (0xE4C3).
- observed (A1): 0xE768 scrolls 20 rows, one ROM scroll and one HALT each (0xE77C, 0xE77F); the player is erased before it, the others scroll away with the picture.
- observed (A1): 0xD741 draws the falling player (frames 20-22), 0xD75C the crash burst (frame 23).

## Patch plan (STANDARD 4-5)
- Roles (read at A1): the play loop is 0xCEF0-0xCF14: 0xD000 player (keys 0xD01B, HALT and a fixed wait at 0xD059, erase 0xD0A4, physics 0xD0C9, save 0xD0AD, draw 0xD0BF), 0xE862 the two others (records of 9 bytes at 0xE973: +0 slot / active, +1 y, +2 x, +3 +4 old place, +5 first frame, +6 end frame, +7 frame, +8 direction), 0xD36C bonus text while 0xD7E4 = 1, 0xD4B4 timer. Collisions are boxes (0xD45D) and the floor is a RAM map (0xE4C3 into (0xE500)): no game code reads the screen's pixels.
- Routine 0xE36E: figure plotter. Evidence: 0xE3D3 LD (IX+0),A
- Routine 0xE427: screen copier. Evidence: 0xE462 LDIR
- Routine 0xE474: other. Evidence: 0xE4B0 LDIR
- Routine 0xE7C5: character printer. Evidence: 0xE7CC LD (DE),A
- Routine 0xE7FA: attribute writer. Evidence: 0xE803 LDIR
- Figures: one plotter, four CALL sites: 0xD0BF player (frames 0-5), 0xE8B4 others (IX = record), 0xD741 player falling (frames 20-22), 0xD75C crash burst (frame 23). In: A = frame, D = x 0-255, C = y; tables 0xFE00 / 0xFF00 are plain screen line addresses (all 192 lines checked). Graphics 0xEA8A + 64 * frame: 32 bytes ink, 32 bytes mask, 16 x 16. Frames 6-9 spinning top, 10-15 ball, 16-19 sparks (level records at 0xE989, two per screen).
- Design: the graphics of frames 0-22 are blanked in the file (ink 0, mask 255: 0xEA8A-0xF049), so save, plot and restore run in full, take the original's time and put back exactly the scenery they read; the engine takes the 23 pictures from the user's file into fixed sprite patterns. Frame 23 (the burst, a full block) keeps its bytes and shows on the ULA as in the original. The hooks live in a page of their own at slot 5 (0xA000), their entries (83 bytes) in the loader's old BASIC lines at 0x5CC0, which 15,322 recorded frames and 15,000 frames of machine play never touch.
- Hook e_player at 0xD0BF, e_other at 0xE8B4: keep D, C, A for figure 0 / the record's figure, then the original 0xE36E. Hook e_show at 0xD059 (its first 3 bytes, HALT and LD B,10, become CALL e_show; 0xD05C is a loop target and stays): the HALT, then the sprites' attributes, each while the video line is off its old and its new lines. The sound routine runs inside the interrupt for up to 60,000 T, so the HALT can end in the middle of the picture: what the hook waits for the beam, and what the hooks cost, comes off the game's own wait loop (B = the rounds left).
- Hook e_fall at 0xD741: the falling frame; the plot of the empty picture is left out and its time (9,843 to 22,867 T by the picture's shift) spent in the hook, so that what the hook and its wait for the beam take does not make the fall longer: the sound's interrupt leaves little room in those frames. Hook e_burst at 0xD75C: the burst's plot, then the player's sprite off. Hook e_clear at 0xD71F (CALL Z,0xD6F7): others off. Hook e_level at 0xD18B (CALL 0xE768 at the bottom edge, where 0xD0A4 has erased the player): player off. Hook hide_sprites at 0xD3D9 (CALL 0x0E44, rows 3-23 cleared after a bonus): all off.
- Hook e_scroll at 0xE77C (CALL 0x0E00, B = 21, one character row up a call): the others move up 8 lines a call, as their pixels do in the original, and go off above row 2: 4 lines before the ROM's scroll and 4 behind it, because it moves the picture line by line over two frames. Clip window y 16-191 keeps them out of the HUD.
- Hook e_text at 0xD383, 0xD5E7, 0xD620 (the bonus, GAME OVER and CONGRATULATIONS boxes: CALL 0xD4C5 with the text behind it): the figures stay, as in the original, and lose the cells each printed row covers (a cut copy of the pattern, two a figure, never written while shown). Hook e_title at 0xE624 (the title unpacked over the picture): the unpacker's own loops for the picture's three thirds; a figure goes when its third is written.
- Chosen: none: no card is needed: 23 fixed patterns, 3 sprites, one burst after HALT; the original's plot time stays, so no limiter. Rejected: optimise.pattern-cache (23 patterns, under 64); patch.xor-overlay-keep-ula (masked plot: 0xE3D0 AND (HL), 0xE3D1 OR E); patch.scratch-redirect (not needed: the blank graphic leaves the screen as it was); patch.pixel-ownership (nothing keeps figure pixels).
- Later option, not built: `Smooth movement`: a pass is two frames and positions are 8.8 fixed point (0xD7CF, 0xD7D1), so an in-between place can be shown on the second frame (patch.figure-glide).
- Blitter evaluation: not used because nothing is copied by the hooks in play: patterns are uploaded once at start, 3 sprites x 5 bytes a pass (docs/DDMA.md). The ROM scroll between screens stays as it is.
- See-through effect: no: the plotter clears the body first (0xE3D0 AND (HL), mask 0 inside the figure); the survey's candidate is only that the figures wear the colours of the cells they cross, which is the clash to remove.
- Default 1: every figure a sprite, all four CALL sites of 0xE36E handled: player, others, falling frames; the burst frame stays on the ULA (effects).
- Default 2: scenery, HUD, timer, text and title stay on the ULA.
- Default 3: depth: all figures in front of the scenery, as drawn; the others over the player (0xE862 draws after 0xD0A8).
- Default 4: colour: one fixed colour per figure type, chosen once: the figure's body (mask 0, ink 0) carries it, its own ink lines stay black: player dark white, spinning top bright magenta, ball bright cyan, sparks bright red. The original shows each of these colours in its scenery.
- Default 5: figures stay exactly as long as the original shows them: on under the three boxes (what a box covers is cut out), on until the title is written over them, on (the others) while the level scrolls; off only where the original erases them (the `- Hide` lines).
- Hide 0xD71F: the original keeps its figures +0 frames (recording): 0xD6F7 puts the scenery back under the others there.
- Hide 0xD18B: the original keeps its figures +0 frames (recording): 0xD0A4 erased the player in the same pass; the others stay and scroll.
- Hide 0xD75C: the original keeps its figures +0 frames (recording): the burst's full block is drawn over the player's place; 2 of 8 lives lost with random keys counted +5 and +7, where the burst's own ink falls on the figure's: its mask is 0 in all 256 pixels, so nothing of the figure can be left.
- Hide 0xD3D9: the original keeps its figures +2 frames (recording): why this address is right: the ROM's clear of rows 3-23 starts there and takes 133,310 T; it wipes the figures line by line, half of each is gone within the first frame, and nothing can be hooked inside it.
- Hide 0xE624: the original keeps its figures +1 frames (random keys): each figure goes as its own third of the screen is written over, not at the address itself.
- Hide 0xE77C: the original keeps its figures +0 frames (recording): a figure goes when its last row has left the view; every one of the 420 scrolled rows compared pixel by pixel.
- Draws 0x0BBC, 0x0C08: text, HUD and boxes, stays. 0x0E17, 0x0E29, 0x0E40: the ROM's scroll, stays. 0x0E59, 0x0E5C, 0x0E80, 0x0E82: the ROM's clear, stays. 0xCF73-0xCF7C, 0xCFE2: HUD colours, stays. 0xE3D3, 0xE3DC, 0xE3E4: the plotter, sprites (frame 23 stays). 0xE462: scenery put back, erases. 0xE628, 0xE636: the title picture, stays. 0xE73D: the timer, stays. 0xE7CC: new rows, stays. 0xE7EB, 0xE7F7, 0xE803: the view's colours, stays. That is every place that wrote the screen in the whole recording and in 15,000 frames of machine play over game over, the title and the attract scroll.
- Reads its own picture: no: the whole recording runs the same with the graphics emptied, every byte of memory outside the screen and the plotter's own buffers equal at every pass.
- Player colour: dark white
- Player figure: frame 4612, 171,22-182,35: the figure drawn by 0xD0BF, whose place 0xD7CF / 0xD7D1 the direction keys change
- Figure outline: shape: black, 1 pixel, up/down/left/right only: the graphics carry their own closed black edge almost everywhere; the build adds black only where a body pixel touches the outside directly (frames 3, 10, 13 and the sparks 16-19), never a second ring. A ball's picture stands one row higher in its pattern where the ring needs the row below its box.
- Game mask: figures: picture 0xEA8A, mask 0xEAAA, 16x16, rows, clear, 23 pictures 0x40 apart: 0xE36E draws them (IX+0 ink, IX+32 mask)
- Figure holes: none in the player, top and ball frames; the gaps between the sparks (frames 16-19) are mask 255 and stay open.
- Paint names: gyroscope, top, ball, sparks (falling frames belong to gyroscope).
- Pace measured: emulator, build b39b6a6a. The rule was set before the routes were run: 600 updates or more, the player moving in most, a life lost, the game's state the same in both runs at every update and the same picture at the end. Routes picked on the original alone, for their movement. Every run made:
  - keys Q,A,O,P: meets the rule: moving at all 600 updates, three lives lost, 1,868 frames in both, place, lives, score, timer and the others' places equal at every update, same last picture: 1.0000 (quiet third 1.0000, busy third 1.0000). Five passes have another length, by one or two frames, and even out (at update 133: 6 against 4, 5 against 6). This is the measured route.
  - keys Q,P: fails the rule: equal to update 408 (three lives lost), 1.0000 up to there; then passes of 4 frames against 3 and 4 against 5 while the sound runs in the interrupt, and two games.
  - key Q (the design's): fails it: equal for 328 updates and 874 frames, two lives lost; then one pass of 4 frames in the build against 5, and two games: the meter's ratio over the whole run is 0.7613, no measurement of one game.
  - key O: 1.0000 over 600 updates, but the player stands still: quiet play only.
- Clean scenery: not built; possible: every screen is made of 8 x 8 tiles with one colour byte each from a table (0xE7C5, 0xE7D2), changed only by the scroll to the next screen (0xE768).
- Controls: the menu's own choices stay: three sets of keys and a Kempston choice (0xE6B4 sets the flag 0xD015, 0xD324 IN A,(31)); nothing to add.
- Pace start: 30-40:0
- Pace keys: Q,A,O,P
- Pace pass: 0xCEF0
- Pace: same plot work and the same HALT; what the hooks of a pass cost (209 T for the player, 246 T for each other figure, the sprites' attributes at 28 MHz) comes off the game's wait loop: 0 T more a pass with two others, 500 T less with none. Dry run on the original 722 passes in 1500 frames (two frames a pass); target 1.00, floor 0.96.
- Default 1: met: 5,048 player plots, 3,323 plots of the others and 88 falling frames of the recording, each a sprite; the build's own screen holds no figure at any pass (0 of 52,144 cells, look() in nexclash/gyroscope.py).
- Default 2: met: at 5,474 moments of the recording every pixel of the view beside the sprites is the original's; the hooks write no screen byte but the title picture's own.
- Default 3: met: the player is sprite 0, the two others 1 and 2, a higher number in front, as the game draws them (0xD0BF, then 0xE8B4 twice); the composed picture is the original's wherever they stand.
- Default 4: met: INKS in nexclash/gyroscope.py, one entry a figure type, never read from the screen; the shown palette is checked at every event. The falling player keeps his colour.
- Default 5: met: the `- Hide` lines; the GAME OVER, bonus and CONGRATULATIONS boxes and the title compared over figures with the original's own plotter and printer in the unit cases.
- Design asks: effects, see-through, outlines, colour none
- Effects in this game: the crash burst (frame 23) stays as the original.
- Risk: the interrupt handler writes 7FFD and uses the ROM (slots 0-2, 6, 7), so the hook page is in slot 5; only e_show, behind the interrupt, runs at 28 MHz: the others run at the game's speed, because the game's sound is made inside the interrupt and would be pitched up. R is given back as the original has it (0xD2C8 takes two bits of it for a bump's direction).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 341 (build frame 340): 5 open pixel(s) at (139, 113)); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: no figure of the original could be told from its scenery at any moment (8 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: this game's title picture at 0xDBB2, found by one machine-played game over] failed: A1 took 0xDBA4-0xE36D as free because the recording never touched it; it holds the packed title picture, read again after every game over. Cost: a new place for the hooks before the first build. Earlier sign: the bytes were not zero.
- [local: the three boxes and the bonus path of this game] failed: A1 switched the figures off under the boxes, in the bonus scroll and at game over; the original keeps them there. Found by reading each place that hides a sprite against what the original draws after it. Cost: one more hook (e_text) and none after the build.
- [local: a HALT behind this game's sound interrupt] failed: A1 wrote the sprites right behind the HALT and called that the border; the sound routine runs inside the interrupt and can end the HALT at any line of the picture. The video line is looked at instead, and the wait comes off the game's own wait loop.
- [local: this game's sound eats up to 60,000 T of the frame inside the interrupt] failed: the first fall hook added up to 3,700 T to each of its 30 steps; with the sound running that made a lost life 141 frames instead of 133 on the emulator, and the pace meter called it a drift (0.75). Found by comparing the two runs' frames per pass, the first difference first. The simulator's per hook figures alone had looked harmless.
- [local: the set-up code of the build stands at 0xD000, this game's pass address too] failed: the emulator's pass count took the set-up for the first pass and said the build stalls; another address of the same loop (0xCEF0) measures it.
- [kb lesson.empty-the-graphics-replay-the-recording] worked: the whole recording played on the emptied game with every hook beside the original's code: 5,049 passes with the same memory, no difference in 5,474 pictures, compared pixel by pixel, on the third try of the verifier (the first two faults were the verifier's own).
- [local: a replay steps a HALT as thousands of instructions] process: a tracked address on a HALT is met once every 4 T of the wait; the verifier takes the instruction behind it.

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- patch.restore-speed: used (e_show only, checked at all four clocks)
- patch.preserve-r: used (every hook gives R back; exact for the plotter's and the wait's hooks)

## Lesson use
- lesson.empty-the-graphics-replay-the-recording: used, it is the verifier's plan

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: blanked graphics, sprites shown after the HALT).
- 2026-12-23 stage B1 (hook page at slot 5, eleven hooks at thirteen places; design corrected: free memory, hides, beam).
- 2026-12-24 stage B2 passed (first counted check), beta.

## Look
- Look moment 1: build b39b6a6a: same slope, clock and lives. The original is caught between rubbing out and drawing the gyroscope, so only its sparks show; in the frames before and after he stands where the build has him, dark white with black lines; the sparks are red in their own shape.
- Look moment 2: build b39b6a6a: a fall. The look took the build 41 frames earlier (first frame of the fall, sparks still on). At the same frame both show the tumbling gyroscope alone at the same place, the build's dark white over red sky and white slope.
- Look moment 3: build b39b6a6a: the next fall, the build taken 60 frames earlier: whole figure, sparks beside him. At the same frame both show the tumbling gyroscope alone at the same place.
- Look moment 4: build b39b6a6a: not the same scene: the look presses the start key 0 after 150 frames without a pass, and this fall takes 154; 0 is the game's quit key, so the original's picture is the demo. Without that press both have 284 passes at that frame, same clock and lives, gyroscope and sparks within a step of each other.
