# rec_snapshot (128K, isometric gyroscope rolling down scrolling slopes)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot.z80 sha256 536fc3af0527, rec.rzx sha256 704e5a4b1803, 15322 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1). Figures have no own colour: the standing colour rules apply (player dark white by default), do not ask. The ROM scroll (0x0E00) moves the whole screen: any sprite must be re-placed or hidden across it.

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
- observed: Start key (simulator, from the run's snapshot, which is at the menu): 0 (keyboard). In play Q and A, O and P move the gyroscope.
- inferred: Figures are drawn straight on the screen with save and restore, so the clean scenery is already on the screen once a figure is removed.
- inferred: The survey's see-through candidate is the figures wearing the scenery's colours: they have no colour of their own.
- unknown: Whether any game logic reads screen pixels (collision): not measured.
- unknown: What the ROM scroll does with sprites during the level change (whole screen moves).
- unknown: Which of the 0xD741 / 0xD75C draws are figures and which effects.

## Patch plan (STANDARD 4-5)
not yet (stage 1)

## Lessons
- [none: no approach failed this stage] failed: none
- [none: nothing new at intake] worked: none

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
