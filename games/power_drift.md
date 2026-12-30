# Power Drift (Activision 1989, 128K; pictures made at start-up)

Techniques: none (no card applied: the road stays the game's own view, the vehicles stand over it as sprites).

## Next session
Stage: beta, version 1.0: built, verified against the recording in the simulator, emulator pictures and speed taken. Next: the counted checks and a board pass.

## Snapshot and start (0b)
- 128K, IM 2 (table to 0x8100, stack from 0x8181). Start file: the file a player has, `Power Drift (1989)(Activision)(128K).z80` (MD5 e009df1b25c804a6987408fd54160662), also the recording's start state; it stands in the tape loader (PC 0x1F3E in ROM 1) with everything loaded, frame 21 goes to 0x8101. The build brings both ROMs of the 128K for that loader. A snapshot made from a tape (`python -m nexclash.tape2snap`, all 12 blocks read; tape SHA-256 2ab2510cfb2f4efad2191ac533f30e1b78e3c56c3222f51a884a8ed126228a98) stands in the menu: there the race's pictures (0x8206-0xB884) lie in bank 1, and the start-up reads them there: both starts build and boot, all 26 hooked places hold the same bytes and the pictures made from the two are alike. Its full build is d7e8eab7d46168082ac1a646afd12a0e; the recording start's is `30a20829` (without outlines `4b27225c`).
- The game has no LD A,R: R is not kept.
- 0x5F40-0x5F7F: never read, written or run in the recording; the stub of the hooks lies there. The start-up's tail lies at 0x8119-0x814E, where the game's own stack (SP 0x8181 at 0x8108) grows down to: all zero in both start files, never read before it is written; a file with something there is refused.

## Patch plan
- Routine 0xC5E8: figure plotter. Evidence: 0xC5F1 LD (DE),A
- Routine 0xD72F: figure plotter. Evidence: 0xD73B LD (DE),A
- Routine 0xE0CB: rectangle filler. Evidence: 0xE114 LD (DE),A
- Routine 0xBE7B: back buffer writer. Evidence: 0xBE7B PUSH DE
- Registers: AF' alone is left out of the comparison: what a drawer leaves there is swapped into AF at 0xBCAF and overwritten unread by POP AF at 0xBCB3.
- Render model: a pass clears a view of 128 lines at 0xF000 (0xBDFD), draws it far to near (0xDEB1: road lines, posts, signs, rivals through 0xC0BA), the player's vehicle, head and smoke (0xC44E), the gear box (0xC1C0), and the next pass copies it to screen lines 64-191 (0xBCA2). Interrupts are off for the whole pass.
- Chosen: none: own design: the fifteen drawers note a vehicle and leave it out; every later writer is cut out of the noted vehicles, dot by dot; the sprites of a pass are made ready at its end (0xBA12) and put up by a Copper list at line 40 of the frame after the copy, above the view.
- Design: design/design.json and design/model.py. Changed from it: the patterns are loaded at the end of the pass, not at the copy; a turned vehicle's sprites stand from its right edge; where both edges of a road line lie in one column pair only the right one cuts.
- Figure plotters: 0xC5E8-0xC78A, 0xC78B-0xC967, 0xD715-0xD77C
- Drawn over figures: 0xE0CB-0xE14C: the road in front of a car, cut out of its sprites; 0xCCC1-0xCD25: beams and bridges, the same; 0xC1C0-0xC20B: the gear box, the same; 0xC42E-0xC44D: the printer, for STAGE n and 1ST 2ND 3RD stand in the view, the same (in no recording: found in a race played to its end)
- Depth: list order, a later vehicle in a later sprite; at most 11 rivals and 3 pictures of the player.
- Patterns: 119 places: rivals 33, smoke 24, head 10, the player's vehicle 2 x 10, cut copies 2 x 16.
- Default 1: met: rivals, vehicle, head and smoke are sprites
- Default 2: met: road, scenery, gear box and texts stay the game's own screen
- Default 3: met: the game's order of drawing, with everything drawn later in front
- Default 4: met: one fixed colour a driver, his own car, head and shirt alike
- Default 5: met: all sprites go at the race loop's way out (0xBA19) and at the way into the menu (0x6181)
- Design asks: outlines
- See-through effect: no: the drawers' mask bytes clear a vehicle's whole body
- Blitter evaluation: used: the DMA clears the view (0xBDFD) and loads the sprite patterns; the sprites themselves take no blitter (docs/DDMA.md)
- Clean scenery: not: the game composes its own view and it is kept
- Figure outline: mask: the artist's own ring of paper, one dot, in the field's colour; the option `No figure outlines` leaves it out and the scenery shows there. 61 of the 86 pictures reach the edge of their sprites at places where the artist drew no ring (469 dots, mostly the top of the heads): no outline can be painted there. A margin for all would take 129 of the 128 pattern places (rivals 41 and smoke 26 instead of 33 and 24); they are declared open pictures, the owner's to decide.
- Player colour: game ink 0, bright 0: every vehicle is black on the view's cyan in the original; each of the twelve drivers has a fixed colour near the shirt of his portrait in the menu
- Player figure: frame 1844, 104,164-143,187: the player's car with his head, drawn at 0xC44E; it stands on the speckled track, which the runner's own box finder cannot part it from
- Figure colours: twelve drivers red, slate, green, magenta, gold, coral, blue, brown, maroon, cream, dark green, white; tyres dark grey, for black ones vanish on the speckled track
- Roles: 1 body, 2 light parts, 3 tyres, 4 their detail, 5 ring, 6 hair, 7 back of the head, 8 skin, 9 and 10 smoke; 11-15 free for painting, a palette of sixteen a driver.
- The motorbike of the extra stage is drawn. The aeroplane is in the program and never loaded (0xB8C6 reads its choice from bank 3): it stays as the game would draw it.
- Pace: the clear of the view runs at 28 MHz, and the pass is held at 0xBA12 for the time the original would have taken (the constant timed on the machine: see Pacing measurement).
- New feature: Twelve drivers, each with a car of his own colour
- New feature: Grey tyres that stand out from the speckled track
- New feature: Tyre smoke in two soft shades of its own
- New feature: Optional: no outline round the vehicles
- Later parts: held: the tape's 12 blocks are all read before the menu (a start made from the tape read every one); the recording loads nothing in play
- SD save: not added: the game saves nothing to tape (its initials table lives in memory only)
- Joystick: none: the game reads Kempston itself (its menu's choice 2, KEMPSTON JOYSTICK)
- Controls: the game's own menu: 1 Sinclair joystick, 2 Kempston joystick, 3 cursor joystick, 4 keyboard, 5 define keys, 0 start
- Pace start: 5-9:Y; 100-110:0; 250-260:0; 400-410:0; 550-560:0; 700-710:0
- Pace keys: 6, 7, 8, 9, 0
- Pace pass: 0xB986

## Results
- Whole machine recording (6,000 frames): 1,058 passes, 1,058 views and 1.6 million vehicle dots compared, no vehicle dot left on the game's screen, no sprite left after a clear.
- 592 unit cases (567 passes, 544 views and the race-end ones), 24 of 24 planted faults caught, the option's build too.
- Most in a pass: 8 vehicle pictures, 35 sprites, 13 on a line.
- A race played to its end with key 9 held (not in the recording): the same.
- JNext, a race played to its end with key 9: the sprites were up 20 frames before the CONTINUE screen, no frame with vehicles missing was seen in steps of 10 to 20. The pictures of the first three at the finish are the game's own panel art and stay black.
- The recording's car stands still from about frame 1,844 on: the driving is covered by the race played to its end, not by the recording.
- Not shown by the recording: the extra stage's motorbike and the turned smoke, both from made-up states only.

## Pacing measurement
- Simulator (no read wait at 28 MHz, core 3.03), all 1,058 passes: even 1.0008 to 1.0014, busiest 1.0000.
- The first build ran at 0.967 on JNext: busy updates took 6 frames where the original takes 5 (57 of 272 against 13). The simulator's model counts 28 MHz as 8 times 3.5 MHz; JNext makes a read wait there (core 3.02, about 6.5 times), so the hooks and the loop of the hold cost about a quarter more, which the model did not count.
- The hold is now the machine's own: when a race begins 2,000 turns of the loop are timed (28 video lines without the wait, 34 with it) and the hold's constant is 3,930 turns or 500. One constant cannot serve both: with 500 the simulator has 271 of 1,058 passes end a frame early.
- JNext speed test (car standing after the start): 0.9948, worst third 0.9893; no stretch of 20 updates over 1.000 or under 0.971; 170 updates with no rival at 5 frames in both.
- With key 9 held the two games part (keys come by frame), so those updates are not alike and are not judged one by one: 1.0121 over all. Quiet passes while driving on a machine with the wait are not proved.

## Lessons
- [local: at the first check; cost 0 runs; made-up drawer calls in both programs] worked: a pass run twice from one recorded state, its screen composed with the sprites and compared with the original's dot for dot, found nothing to argue about: want comes from the original's registers, never from the build's lists.
- [local: at unit cases; cost 1 runs; four of six smoke pictures at wrong sizes] failed: picture sizes copied from a cost script; the engine now reads each picture's own record and refuses another size.
- [local: at unit cases; cost 1 runs; turned drawers 0xC78B] failed: a drawer left out must still count IXL down as the original does; the register comparison found it.
- [repair: at the design step for writers; cost 1 runs; printer 0xC42E found only by playing past the recording] failed: letters printed into the view after the rivals were not listed as writers; follow every writer of the view, past the recording's end.
- [local: at planted faults; cost 1 runs; 3 of 22] failed: a fault counted as caught when the case only broke off; it now counts only when a check names it.
- [local: at the start-up's place; cost 1 runs; a file saved in the tape's loader] worked: the tail in the bytes the game's own stack grows into (all zero, never read before written), refused where a file has something there.

- [repair: at the design's pace model; cost 6 runs; 28 MHz read waits not counted] failed: a hold worked out with a model of 8 times speed ran at 0.967 on an emulator with read waits.

## Friction
- reuse: [local: at hooks; the engine is its own; start-up pictures, figure outline option and painting file are the toolkit's]
- retries: [local: at the engine; cost 4 runs; smoke sizes, IXL, the printer's letters and the start-up's place, one each]
- environment: [local: at finishing; cost 1 attempts; heavy runs waited for a place]
- hand-rolled: [none: nothing the toolkit offers was rebuilt]
- scratch: [none: the helper scripts only call the toolkit's own functions]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read for this engine]

## Stage log
- 2026-12-30: engine built from the checked design; the whole recording compared.
- 2026-12-30: finished: record, start file and tape start state, emulator pictures, speed test; the hold at the end of a pass timed on the machine.
