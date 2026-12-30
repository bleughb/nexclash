# Power Drift (Activision 1989, 128K; pictures made at start-up)

Techniques: none (no card applied: the road stays the game's own view, the vehicles stand over it as sprites).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Pace 0.997 of the original's speed on the emulator, a little under 1.00.

## Snapshot and start (0b)
- 128K, IM 2 (table to 0x8100, stack from 0x8181). Start file: the file a player has, `Power Drift (1989)(Activision)(128K).z80` (MD5 e009df1b25c804a6987408fd54160662), also the recording's start state; it stands in the tape loader (PC 0x1F3E in ROM 1) with everything loaded, frame 21 goes to 0x8101. The build brings both ROMs of the 128K for that loader. A snapshot made from a tape (`python -m nexclash.tape2snap`, all 12 blocks read; tape SHA-256 2ab2510cfb2f4efad2191ac533f30e1b78e3c56c3222f51a884a8ed126228a98) stands in the menu: there the race's pictures (0x8206-0xB884) lie in bank 1, and the start-up reads them there: both starts build and boot, all 27 hooked places hold the same bytes and the pictures made from the two are alike. Its full build is e3f175ae43023d98e4d52e6da1003867; the recording start's is `500d6496` (without outlines `9ebe7b31`).
- The game has no LD A,R: R is not kept.
- 0x5F40-0x5F7F: never read, written or run in the recording; the stub of the hooks lies there. The start-up's tail lies at 0x8119-0x814E, where the game's own stack (SP 0x8181 at 0x8108) grows down to: all zero in both start files, never read before it is written; a file with something there is refused.

## Patch plan
- Routine 0xC5E8: figure plotter. Evidence: 0xC5F1 LD (DE),A
- Routine 0xD72F: figure plotter. Evidence: 0xD73B LD (DE),A
- Routine 0xE0CB: rectangle filler. Evidence: 0xE114 LD (DE),A
- Routine 0xBE7B: back buffer writer. Evidence: 0xBE7B PUSH DE
- Registers: AF' alone is left out of the comparison: what a drawer leaves there is swapped into AF at 0xBCAF and overwritten unread by POP AF at 0xBCB3.
- Render model: a pass clears a view of 128 lines at 0xF000 (0xBDFD), draws it far to near (0xDEB1: road lines, posts, signs, rivals through 0xC0BA), the player's vehicle, head and smoke (0xC44E), the gear box (0xC1C0), and the next pass copies it to screen lines 64-191 (0xBCA2). Interrupts are off for the whole pass.
- Chosen: none: own design: the fifteen drawers note a vehicle and leave it out; every later writer is cut out of the noted vehicles, dot by dot; the sprites of a pass are made ready when its view is drawn (0xB9C3; while a text stands in the view at the pass's end, 0xBA12) and put up by a Copper list at line 40 of the frame after the copy, above the view.
- Design: design/design.json and design/model.py. Changed from it: the patterns are loaded at the end of the pass, not at the copy; a turned vehicle's sprites stand from its right edge; where both edges of a road line lie in one column pair only the right one cuts.
- Figure plotters: none: the drawers 0xC5E8-0xC78A, 0xC78B-0xC967 and 0xD715-0xD77C write into the view at 0xF000, never to the screen; 0xBCA2 copies the finished view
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
- Colours kept: #00DADA, #242424, #246D48, #482424, #484848, #48486D, #486DB6, #48B648, #6D2448, #6D4824, #6D4848, #6D6D91, #6D9191, #912424, #914824, #916D24, #916D48, #919191, #B64824, #B648B6, #B66D48, #DA6D6D, #DA9124, #DAB66D, #DADA6D, #DADA91, #DADADA: owner 2026-12-31, "only muted / pastel single colours are acceptable for monochrome / low colour games to help differntiate the sprites"
- Why that rule fits here: the original draws every car in black ink on a view of one colour, cyan; each of the twelve drivers has one colour.
- Figure colours: twelve drivers red, slate, green, magenta, gold, coral, blue, brown, maroon, cream, dark green, white; tyres dark grey, for black ones vanish on the speckled track
- Roles: 1 body, 2 light parts, 3 tyres, 4 their detail, 5 ring, 6 hair, 7 back of the head, 8 skin, 9 and 10 smoke; 11-15 free for painting, a palette of sixteen a driver.
- The motorbike of the extra stage is drawn. The aeroplane is in the program and never loaded (0xB8C6 reads its choice from bank 3): it stays as the game would draw it.
- Pace: the clear of the view runs at 28 MHz, and the pass is held at 0xB9C3, before the game's own rules, for the time that is left of the original's drawing (see Pacing measurement).
- New feature: Twelve drivers, each with a car of his own colour
- New feature: Grey tyres that stand out from the speckled track
- New feature: Tyre smoke in two soft shades of its own
- New feature: Optional: no outline round the vehicles
- Later parts: held: the tape's 12 blocks are all read before the menu (a start made from the tape read every one); the recording loads nothing in play
- SD save: not added: the game saves nothing to tape (its initials table lives in memory only)
- Joystick: none: the game reads Kempston itself (its menu's choice 2, KEMPSTON JOYSTICK)
- Controls: the game's own menu: 1 Sinclair joystick, 2 Kempston joystick, 3 cursor joystick, 4 keyboard, 5 define keys, 0 start
- Pace start: 5-9:Y; 100-110:0; 250-260:0; 400-410:0; 550-560:0; 700-710:0
- Pace keys: 6, 7, 8, 9
- Pace pass: 0xB986
- Look moment 1: the field just after the start: a white car right, a blue one behind it, a maroon one left, small cream, dark green and orange ones far off, a slate one cut by the left edge and by the gear picture as in the original; the player's green car in front; all in the original's places.
- Look moment 2: the player's car alone on the track, solid green, grey tyres, brown hair, same place; road, cacti, hills and panel the same.
- Look moment 3: the same scene five seconds on by the game's clock, the clock the same on both sides; the car solid green.
- Look moment 4: the same, two portraits in the row above changed places on both sides alike; the car solid green.
- Speed revisit: 2026-12-30, pace 0.9987 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 711, (104, 168): look there); h not judged: the gaps of 3 of 7 figure(s), never told from the scenery in the sprite's place and pose (first frame 1011 at (100, 135)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole machine recording (6,000 frames): 1,058 passes, 1,058 views and 1.6 million vehicle dots compared, no vehicle dot left on the game's screen, no sprite left after a clear.
- 586 unit cases (544 views), 26 of 26 planted faults caught, the option's build too.
- Most in a pass: 8 vehicle pictures, 35 sprites, 13 on a line.
- A race played to its end with key 9 held (not in the recording): the same.
- JNext, a race played to its end with key 9: the sprites were up 20 frames before the CONTINUE screen, no frame with vehicles missing was seen in steps of 10 to 20. The pictures of the first three at the finish are the game's own panel art and stay black.
- The recording's car stands still from about frame 1,844 on: the driving is covered by races driven in the simulator (one is part of every verify), not by the recording.
- Not shown by the recording: the extra stage's motorbike and the turned smoke, both from made-up states only.

## Pacing measurement
- Method: every pass runs from one state in the original and in the build, on two machines: 28 MHz without a read wait (core 3.03) and with one clock more a read (core 3.02, JNext); the ULA's waits count too, also for the hooks' way in at 3.5 MHz. JNext, the same 380 passes: the road's stretch costs 12,924 T more than the original's there, 12,811 in this model.
- Passes that take a frame more / fewer than the original, and the lowest and highest 40 in a row, before (build 30a20829) and now:

| passes | before, no wait | now, no wait | before, wait | now, wait |
|---|---|---|---|---|
| recording, 1,058 | 3 / 4, 0.994-1.012 | 2 / 2, 0.988-1.012 | 0 / 76, 1.000-1.117 | 2 / 3, 0.994-1.006 |
| driven, key 9, 1,267 | 0 / 1, 1.000-1.005 | 2 / 0, 0.995-1.000 | 0 / 45, 1.000-1.064 | 2 / 0, 0.995-1.000 |
| driven and steered, 1,265 | 2 / 8, 0.995-1.020 | 5 / 1, 0.981-1.005 | 0 / 48, 1.000-1.053 | 7 / 0, 0.981-1.000 |

- T over the original, mean and spread, wait: before -8,211 / 1,964, -10,554 / 3,449, -10,331 / 3,489; now 504 / 464, 952 / 1,200, 673 / 1,284. A frame has 70,908 T: so much of the passes that end near an interrupt still fall on its other side.
- What was wrong: one hold a machine for every pass, though the hooks cost 9,000 to 60,000 T; the filler of the view takes 26,300 to 29,800 T by the hills; the game's rules (17,000 T of code at 0x61C0-0x6750, where the ULA makes the CPU wait) began up to 25,000 T early and took another time.
- Now: each hook charges what it costs on this machine (tables `costs` and `costs_wait` in the hook file, chosen by a loop timed when a race begins), cuts and sprites are timed by the video line, the filler's time follows the horizon at 0xE781, and the hold stands before the rules.
- The two constants were set in the middle of the range in which the standing car's passes, which end within 1,000 T of an interrupt, keep the original's frames.
- About 1 pass in 80 of a driven race has more work than time on the machine with the wait (at most 11,900 T there; 15,400 in the race of the verify): it cannot be held, only be late.
- JNext, plain and build with key 9 held, the same play for 555 passes: 2,642 frames against 2,648 (7 passes late, 1 early).
- JNext speed test: car standing 0.9970 (272 updates, worst third 0.9935, slowest 9 updates 0.9615), driving 0.9993 (376 updates over the same positions, worst third 0.9979).
- First build 0.967, second 0.995 standing on JNext; its simulator counted 28 MHz as 8 times 3.5 MHz without the wait.

## Lessons
- [local: at the first check; cost 0 runs; made-up drawer calls in both programs] worked: a pass run twice from one recorded state, its screen composed with the sprites and compared with the original's dot for dot, found nothing to argue about: want comes from the original's registers, never from the build's lists.
- [local: at unit cases; cost 1 runs; four of six smoke pictures at wrong sizes] failed: picture sizes copied from a cost script; the engine now reads each picture's own record and refuses another size.
- [local: at unit cases; cost 1 runs; turned drawers 0xC78B] failed: a drawer left out must still count IXL down as the original does; the register comparison found it.
- [repair: at the design step for writers; cost 1 runs; printer 0xC42E found only by playing past the recording] failed: letters printed into the view after the rivals were not listed as writers; follow every writer of the view, past the recording's end.
- [local: at planted faults; cost 1 runs; 3 of 22] failed: a fault counted as caught when the case only broke off; it now counts only when a check names it.
- [local: at the start-up's place; cost 1 runs; a file saved in the tape's loader] worked: the tail in the bytes the game's own stack grows into (all zero, never read before written), refused where a file has something there.

- [repair: at the design's pace model; cost 6 runs; 28 MHz read waits not counted] failed: a hold worked out with a model of 8 times speed ran at 0.967 on an emulator with read waits.
- [repair: at the speed test after finishing; cost 12 runs; passes while driving] worked: every pass from equal state on both machines, the error split into drawers, hooks and the game's own code; the parts named the filler and the rules' waits, no mean had.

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
- 2026-12-30: speed while driving: every hook charged by machine, the hold before the game's rules; verify measures both machines and a driven race.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
