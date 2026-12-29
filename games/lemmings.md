# Lemmings (128K, sixty levels in memory, up to twenty lemmings at once)

Techniques: none (no card applied as a recipe: the draws are left out, ready-made pictures go to a second sprite set and change with the game's own screen flip)

## Next session
Stage: B1 done on the simulator (quick runs). Next: the whole verify, pace and pictures on the emulators, B2.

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
- Pause: no flip comes, so sprites and screen both stand still.
- Drawn over figures: 0x8525-0x8531: the cursor and the numbers; both are sprites in front of the lemmings
- Player figure: none: the player is the cursor; he has no figure of his own
- Player colour: game ink 6, bright 1: the level's one ink (0x5B77) for lemmings and ground alike; the build gives them clothes instead
- Figure colours: hair green, face, hands and feet skin, clothes pale blue (one blue for all levels), umbrella tan, handle, pick and chips grey, number and cursor light grey. The game has none of its own: lemmings are in the ground's ink.
- Clothes: four blues were laid side by side on every ground; RGB333 4,6,7 is the one that reads on the two bright blue levels and is still blue on black.
- Number: as a sprite in light grey; in the ground's ink it runs into the ceiling and the lemming.
- Figure outline: shape: one dot up, down, left and right in the paper of the level (0x5B77, black on 58 levels, blue on 2). It cuts the lemming free from ground of the same brightness and does not show on open ground. NXC option `No figure outlines`.
- Gaps: every gap between arm, leg, pick and body is open; no picture has a filled place.
- Design asks: effects, see-through, outlines, colour none
- See-through effect: no: the plotter ORs, so scenery showed through a lemming; no rule of the game uses it
- Clean scenery: possible: only the plotter reads the hidden screen (its own OR); steps, holes and hits use the level bitmap at 0x5C3D
- Blitter evaluation: not used: 128 bytes a pattern with OTIR at 28 MHz inside the time of the draw left out, about 1,000 T of 2,630 to 3,830
- New feature: Lemmings in colour: green hair, blue clothes, umbrellas
- New feature: Thin outline round figures (option to switch off)
- New feature: The cursor and the bombers' numbers in light grey
- Default 1: met: every lemming, number and cursor is a sprite from a picture made at start-up
- Default 2: met: ground, doors, water, panel and text stay on the game's screen
- Default 3: met: a later record in front, numbers before lemmings, the cursor before all
- Default 4: met: one fixed colour a part, outline in the ground's paper, never read from cells
- Default 5: met: a lemming shows in the passes the game draws him in, no longer
- Chosen: draws left out, two sprite sets. Rejected: patch.xor-overlay-keep-ula (the screen is copied whole each pass, nothing is XORed)
- R: not kept: the game holds no LD A,R (searched in the banks its code runs from; the verify stops if one appears).
- Register left changed at 0xA240 (A, F, BC, DE, HL, AF'): the original's drawer leaves its own work values; BC is popped at 0xA240, DE loaded at 0xA241, A at 0xA21D, HL at 0xA22A. At 0xA98F: A is loaded at 0x9929. tools/deadcheck.py: PASS.
- Joystick: none
- Controls: Q up, A down, O left, P right, M gives the job, X and Z next and previous job, 1 to 0 pick a job, SPACE pause. On the options page ENTER changes between keyboard and mouse; the game reads a Kempston mouse, and the Next's own mouse answers as one.
- Pace: a draw takes 680 + 97.5 T a byte in the original (2,630 T for 20 bytes, 3,784 T for 32); each picture's table entry holds the wait that is left after the hook. The flip takes about 480 T more; the draws are given 3 percent less back for it.
- Pace start: 60-66:SPACE
- Pace keys: O,P
- Pace pass: 0x9644

## Load and save blocks
- None: nothing is loaded or saved in play.

## Painting
- Keys JOB:number:line,byte. Entries: 1 clothes, 2 hair, 3 outline, 4 skin, 5 umbrella, 6 handle and tools, 7 number, 8 its ring, 9 cursor, 10 its edge; 11 to 15 free. While v_line is 1 the hook writes the level's paper into 3, 8 and 10 and no other.
- The parts of a picture are rectangles in docs/profiles/lemmings.json; the dots come from the player's copy.

## Results
- 2026-12-30, simulator: the recording's 2,559 frames and six driven runs (levels 1, 3, 4, 7, 9, 20, every job given through the game's own code): identical; at most 20 lemmings at once.
- 1,903 unit cases: all 298 pictures at the edges, twenty lemmings of two sprites with twenty numbers, an interrupt after each of 670 steps of a draw, every paper, the fade, every speed. 9 of 9 planted faults caught.
- The visible-colour count: method: the screen bytes under each draw; still holding a figure's dots 0.
- Not proven here: emulators, a board, the pace of a whole pass.

## Hardware checklist
1. Lemmings walk in colour in step with the view when it moves; none doubled or left behind.
2. A bomber's number stands over his head and goes with the blast.
3. The end of a level fades with no sprite left on the result page.
4. The Next's mouse moves the cursor after ENTER on the options page.

## Lessons
- [local: slots an interrupt puts back] worked: a hook with interrupts on may use slots 6 and 7 when a mark in its page tells it to start again; only hidden sprites are written meanwhile.
- [local: worker in slot 7 at the flip] failed: the page hid the game's own variables at 0xF5xx; the worker moved to slot 6.
- [local: patterns sent inside each draw's own time] worked: no upload is left for the flip.

## Friction
- reuse: [local: the scaffolding came from another 128K engine]
- retries: [local: at the first verify; cost 1 run; the worker's page hid the game's variables]
- environment: [none: the shared gate was short]
- hand-rolled: [local: driven runs that give jobs through the game's own code]
- scratch: [local: picture sheets stay outside the repository]

## Technique use
- [none: no card was applied as a recipe]

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-30 B1: hooks, start-up pictures, verify, driven runs, unit cases, planted faults, painting, outline option.
