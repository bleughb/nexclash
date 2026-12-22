# Video Pool (48K, top-down pool game with numbered balls)

## Next session
Stage: A0 done; A1 (the design) is open. Inputs: Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 sha256 9f0b74882d51, rec.rzx sha256 51520ed4555e, 16400 frames surveyed (rec plus aim.rzx). Start with: `python tools/runner.py -d FOLDER next` (stage A1).
- Pace start: 0 then B

## Snapshot and start (0b)
48K; PC 0x0038 (interrupt handler, returns to 0xB91C); IM 1, DI in the handler, I = 0x3F; SP 0xCFF8; border 0.
Tested in the simulator from the snapshot: the intro runs by itself; key 0 goes to the options menu; B begins the standard game (table with six numbered balls and the cue ball). Menu text: left = M, right = SYMBOL SHIFT, fire = SPACE (M then SPACE moved the cue ball). Keys K keyboard, I Interface 2, J Kempston, C cursor.
Plain .nex: tail at 0x5B00 (converter default), simulated boot OK.
- Recording proof: 58/93 chunks of Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 in the recording's start RAM (62%; needs 47): proved, the recording holds the file to process
- Recording against file: 2122 bytes differ, data tables, variables and text; 0x9AAD holds 0x78 in the file and 0x2A in the recording (a character operand). No cheat seen.

## Suitability and coverage (stage 0)
Moving figures: yes (six numbered balls, the cue ball and the aim cross move over the table). Clash measured NONE (0.2% of frames): balls take the table colours.
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x959F is a 3-byte-wide XOR sprite plotter (LD A,(DE) : XOR (HL) : LD (HL),A, B rows), DE = graphics (0xD000-0xDA7F region), 71% of screen pixel bytes; reached under 0x9548, 0x8297, 0x93FF.
- observed: 0x93B3 is an XOR horizontal-span / line filler (0x93DF-0x93FC), 36 of 51 CALL sites reached: table edges, gauge and panel.
- observed: 0x9E7C prints characters (scores, pocket labels); 0x94EB fills rectangles (the table).
- observed: 0x8297 tests object flags (IX+13), stores the position to 0x95D8 and calls 0x9548 (ball redraw).
- observed: no back buffer, XOR straight to the screen; the survey reads pace as frame-wait; LD A,R runs at 0x85D4 and 0xA026.
- inferred: figures are the seven balls and the aim cross; the player is the cue ball with the cross.
- unknown: whether ball collision or pocket logic reads screen pixels; which routine draws the aim cross; unreached CALL sites of 0x93B3.

## Patch plan (STANDARD 4-5)
- Routine 0x959F: figure plotter. Evidence: 0x95A2 LD (HL),A after XOR (HL) into the screen.
- Routine 0x93B3: line plotter (scenery and panel). Evidence: 0x93E1 LD (HL),A after XOR C.
- Chosen: not yet (stage A1). Rejected: not yet (stage A1).
- See-through effect: not yet (stage A1); the survey's candidate is the XOR toggle at 0x93E1-0x93FC (the line filler, not the balls).
- Player colour: not yet (stage A1)
- Player figure: not told: A1 gives the frame and box; the cue ball is the unnumbered ball.
- Figure outline: none: not yet decided (stage A1)
- Figure mask: none
- Blitter evaluation: not used because this is the survey stage.

## Lessons
- [local: stage A0 only, no design approach was tried yet] failed: none this stage.
- [local: simulator key probe, specific to this snapshot] worked: key 0 skips the intro to the menu, B begins.

## Friction
- reuse: [none: no code written]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [none: a scratch free-run key probe on nexclash.simrun, dropped]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
