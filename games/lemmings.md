# Lemmings (128K, sixty levels in memory, up to twenty lemmings at once)

Techniques: patch.display-atomic-switch

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Looked at in JNext and OverSpec.

## Snapshot and start (0b)
- 128K, port 0x7FFD with ROM 1, IM 2 (I = 0x80, handler 0x7F7F, which calls 0xCA90 in bank 0). The start file is made where the game's tape finishes loading: the card of level 1, keyboard chosen (the game's default). All 60 levels are in memory; nothing loads in play.
- The recording runs the same code (2,851 addresses it runs hold the same bytes), played with a Kempston mouse on level 2, 2,559 frames. Its own start state is level 2 in play.
- Both builds carry the 128K's own two ROMs: the game calls PIXEL-ADD (0x22B0) of the 48K ROM, which the Next's own ROM does not hold there.
- Start-up tail 0x5B16; 0x5B00-0x5BFF kept.
- SPACE leaves the card; SPACE in play is the pause.

## Suitability and coverage (stage 0)
- Moving figures: likely (up to twenty lemmings drawn anew each pass).
- Machine-played calls: 0 (the recording is a person's play)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0x8387: figure plotter. Evidence: 0x83FF LD (BC),A
- Routine 0x8549: figure plotter. Evidence: 0x854D LD (HL),A
- Render model: two screens (banks 5 and 7). A pass (0x9644) copies 30 columns by 128 lines of the level bitmap (0x5C3D) to the hidden one, runs the lemmings, draws every record (0xA20E, CALL 0x810A at 0xA23D), waits in HALT; the interrupt draws the cursor and flips (0xCAB1, CALL 0x8104). One flip a pass, never inside the draw loop.
- Records: 0x8C3D, 20 bytes; 0 to 5 are doors, then the level's water and flames, then the lemmings. Never more than 20 lemmings on any of the 60 levels.
- Figure plotters: 0x8387-0x84EB, 0x8525-0x8531
- Design: a lemming's draw is left out. r_draw sends his one or two patterns and places to the sprite set not on show (2 x 40 sprites and patterns), hidden; r_flip hides the old set and shows the new one right after the game's own flip. The number over a bomber (CALL 0x810D at 0xA98C) is a sprite of its own; the cursor sprite covers the one the game draws.
- Port 0x7FFD: main loop and interrupt write it, which puts slots 0, 1, 6 and 7 back. r_draw and r_num run with interrupts on: code and variables at 0x7D80-0x7EF5 (slot 3, never put back). r_draw maps its table and patterns in slots 6 and 7 and starts again when the table's mark is gone. r_flip runs in the interrupt (interrupts off), its worker in slot 6; the variables it reads stand in slot 7. No DI anywhere.
- Left to the game: doors, water, flames, traps, bricks, holes, craters and the blast of a bomber (0xA2CB on): ground or a short burst in the level's ink. While a level fades (0xF575 is not 0xFF) the game draws its lemmings again, so they fade as before; the sprites go off in the same flip. On a card, a menu or a result page no draw loop runs: no sprite.
- Pause: no flip comes (seen in a driven run, frames 500 to 800), so sprites and screen both stand still.
- Drawn over figures: 0x8525-0x8531: the cursor and the numbers; both are sprites in front of the lemmings
- Player figure: frame 900, 171,47-178,54: the cursor's cross: x 0xF56A + 8 = 171, line 0xF56B = 47, 8 x 8 dots
- Player colour: game ink 6, bright 1: the level's one ink (0x5B77) for lemmings and ground alike; the build gives them clothes instead
- Figure colours: hair green, face, hands and feet skin, clothes pale blue (one blue for all levels), umbrella tan, handle, pick and chips grey, number and cursor light grey. The game has none of its own: lemmings are in the ground's ink.
- Clothes: four blues were laid side by side on every ground; RGB333 4,6,7 is the one that reads on the two bright blue levels and is still blue on black.
- Number: as a sprite in light grey; in the ground's ink it runs into the ceiling and the lemming.
- Figure outline: shape: one dot up, down, left and right in the paper of the level (0x5B77, black on 58 levels, blue on 2). It cuts the lemming free from ground of the same brightness and does not show on open ground. NXC option `No figure outlines`.
- Game mask: cross: picture 0xCA25, mask 0xCA1D, 8x8, rows, clear, bank 0: 0xCA00 CALL 0x8110 cuts the mask out of the screen (0x8576 AND (HL)), 0xCA08 CALL 0x810D puts the cross into the hole (0x854C OR (HL)): its ring and corner dots are the game's
- Game mask: box: picture 0xCA2D, mask 0xCA35, 8x8, rows, clear, bank 0: the same two calls at 0xCA11 and 0xCA19
- Later parts: held: the tape's BASIC loads all its blocks before it starts the game: "LEMCODE1" (2,048 bytes to 0x4000) is the last but one of them, moved from the screen before play. All 60 levels are in the start file; nothing loads in play
- Colours kept: #48B648, #91DAFF, #DAB691: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Gaps: every gap between arm, leg, pick and body is open; no picture has a filled place.
- Design asks: effects, see-through, outlines, colour none
- See-through effect: no: the plotter ORs, so scenery showed through a lemming; no rule of the game uses it
- Clean scenery: possible: only the plotter reads the hidden screen (its own OR); steps, holes and hits use the level bitmap at 0x5C3D
- Blitter evaluation: not used: 128 bytes a pattern with OTIR at 28 MHz inside the time of the draw left out, about 1,000 T of 2,630 to 3,830
- New feature: Lemmings in colour: green hair, blue clothes, umbrellas
- New feature: Thin outline round figures (option to switch off)
- New feature: The cursor and the bombers' numbers in light grey
- Default 1: not covered: only by the sites table's count: 0x8387 is entered by the JP at 0x810A alone. Two places call that: the draw loop (0xA23D), which is the patched site, and the blast of a bomber (0xA303), left to the game; every lemming, number and cursor is a sprite
- Default 2: met: ground, doors, water, panel and text stay on the game's screen
- Default 3: met: a later record in front, numbers before lemmings, the cursor before all
- Default 4: met: one fixed colour a part, outline in the ground's paper, never read from cells
- Default 5: met: a lemming shows in the passes the game draws him in, no longer
- Chosen: patch.display-atomic-switch (two sprite sets, changed at the game's own flip). Rejected: patch.xor-overlay-keep-ula (the screen is copied whole each pass, nothing is XORed)
- R: not kept: the game holds no LD A,R (searched in the banks its code runs from; the verify stops if one appears).
- Register left changed at 0xA240 (A, F, BC, DE, HL, AF'): the original's drawer leaves its own work values; BC is popped at 0xA240, DE loaded at 0xA241, A at 0xA21D, HL at 0xA22A. At 0xA98F: A is loaded at 0x9929. tools/deadcheck.py: PASS.
- Joystick: none
- Controls: Q up, A down, O left, P right, M gives the job, X and Z next and previous job, 1 to 0 pick a job, SPACE pause. On the options page ENTER changes between keyboard and mouse; the game reads a Kempston mouse, and the Next's own mouse answers as one.
- Pace: a draw takes 680 + 97.5 T a byte in the original (2,630 T for 20 bytes, 3,784 T for 32); each picture's table entry holds the wait that is left after the hook. A pass takes about 1,600 T more elsewhere (flip 480, the look at each door's and flame's draw 180); each lemming gives 300 T of it back, so the build is a little slower than the original with one to four lemmings (under 1 percent of a pass) and up to 3 percent faster with twenty, before the HALT rounds it to frames.
- Pace start: 600-606:SPACE
- Pace keys: O,P
- Pace pass: 0x9644
- Pace loop: 0x965E: 0.9976 worked out over the recording: 776 waits, 776 with hook work, 5 end a frame late
- Pace loop: 0x8253: 1.0000 worked out over the recording: 1 wait with hook work, none late
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 0.9973 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 749, (170, 48): look there); h not judged: the gaps of 7 of 9 figure(s), never told from the scenery in the sprite's place and pose (first frame 1507 (build frame 1501) at (166, 54)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Load and save blocks
- None: nothing is loaded or saved in play.

## Painting
- Keys JOB:number:line,byte. Entries: 1 clothes, 2 hair, 3 outline, 4 skin, 5 umbrella, 6 handle and tools, 7 number, 8 its ring, 9 cursor, 10 its edge; 11 to 15 free. While v_line is 1 the hook writes the level's paper into 3, 8 and 10 and no other.
- The parts of a picture are rectangles in docs/profiles/lemmings.json; the dots come from the player's copy.

## Results
- 2026-12-30, simulator: the recording's 2,559 frames and six driven runs (levels 1, 3, 4, 7, 9, 20, every job given through the game's own code): 14,900 draws, 574 numbers, 4,469 flips, identical; at most 20 lemmings at once. Levels 1 to 20, 1,500 frames each, every third pass looked at: 15,040 draws, identical.
- 1,903 unit cases: all 298 pictures at the edges, twenty lemmings of two sprites with twenty numbers, an interrupt after each of 670 steps of a draw, every paper, the fade, every speed. 9 of 9 planted faults caught.
- The visible-colour count: method: the screen bytes under each draw; still holding a figure's dots 0.
- Not proven here: emulators, a board, the pace of a whole pass.

## Hardware checklist
1. Lemmings walk in colour in step with the view when it moves; none doubled or left behind.
2. A bomber's number stands over his head and goes with the blast.
3. The end of a level fades with no sprite left on the result page.
4. The Next's mouse moves the cursor after ENTER on the options page.

- Look moment 1: the first level under the trap door: three lemmings at the same places on both sides, magenta in the original, blue coat, green hair and light skin in the build; rock, lamp, cursor, clock and icon bar alike.
- Look moment 2: scrolled to the empty right side: rock and black on both sides, no lemming stands in the empty part and none is left over from the view before; the cursor is white in the build.
- Look moment 3: scrolled back with eight lemmings out: they walk the cave floor on both sides, a few dots further on in the build, each whole and in the same three colours; no coloured square on the rock.
- Look moment 4: the middle of the level with the exit: ten lemmings out on both sides, at the left edge one is cut off as the view cuts it; the clock differs by one second.

## Lessons
- [kb lesson.paged-slots-under-7ffd-interrupt: r_draw] worked: a hook with interrupts on may use slots 6 and 7 when a mark in its page tells it to start again; only hidden sprites are written meanwhile.
- [local: at the first verify; cost 1 run; the flip's worker in slot 7] failed: the page hid the game's own variables at 0xF5xx, so no sprite showed; found by the first verify, cured by slot 6. Before a page is chosen, list the game variables the hook reads.
- [local: at the first build; cost 1 run; the picture recipe's canvas was too wide] failed: the start-up maker ran past its step limit; the canvas is now each picture's own size.
- [local: at the picture sheets; cost 2 rounds of sheets; the design's colours by rows] failed: they coloured arms, picks and fists as hair and filled gaps; each picture was looked at enlarged and 15 were corrected by hand.
- [local: at the hook design; cost not measured; patterns sent inside each draw's own time] worked: no upload is left for the flip.

## Friction
- reuse: [local: the scaffolding came from another 128K engine]
- retries: [local: at the first verify; cost 1 run; the worker's page hid the game's variables]
- environment: [none: the shared gate was short]
- hand-rolled: [local: at the verify; cost not measured; the recording gives few jobs, so runs that give every job were written]
- scratch: [local: picture sheets stay outside the repository]

## Technique use
- patch.display-atomic-switch: used: a second sprite set is filled hidden and shown at the game's own screen flip

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-30 B1: hooks, start-up pictures, verify, driven runs, unit cases, planted faults, painting, outline option.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
