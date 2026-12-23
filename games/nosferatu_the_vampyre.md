# Nosferatu the Vampyre (128K, isometric adventure in three parts: rooms, objects, companions)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: part1_start.z80 sha256 0472f96ae647, part1.rzx sha256 7794f6d277b5 (a person's recording of part 1), first 15414 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).
Start A1 at 0xA976 (43382), the drawing routine that writes 93% of the pixel bytes from 0xFA00-0xFBFF: find who composes that buffer and where the people are drawn into it.

## Snapshot and start (0b)
128K; PC 31963 (0x7CDB); IM 1, DI, I = 0x3F; up to 22 bytes below the interrupted SP; border 0. Plain: part1_start.nex: tail at 0x6411 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (36 bytes the game reads there, first 0x5B01); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 110/156 chunks of Nosferatu the Vampyre (1986)(Piranha).z80 in the recording's start RAM (71%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: Jonathan and other people and creatures walk about isometric rooms. GATE: CHECK - 6 CALL sites to the top plot routines never reached by the person's recording (3 then reached by the machine, 3 read in code). Clash: none (0.3% of frames): each room is one ink, so there is no colour clash on the figures.
- Controls: N up, M down, Z left, X right
Start: 1 on the menu (Play NEW game); the screen then shows the first room. N, M, Z, X moved Jonathan in the simulator; 1 2 3 are read always; 6 7 8 9 0 and 5 8 7 6 0 are the joystick tables; Kempston port 0x1F is read too (0x950A). SYM is fire in the key table (0x955D), read in code only, not seen to act. Keys can be redefined from the menu.
- Open call 30646 -> 32530 (0x77B6 -> 0x7F12): code-only. the survey reads rectangle filler from a code signature (read the code), 71496 pixel / 8937 attribute bytes; machine search: 272589 frames explored from 7 start(s) (the snapshot; part1.rzx frame 1; part1.rzx frame 985; part1.rzx frame 1070; part1.rzx frame 1260; part1.rzx frame 1345; part1.rzx frame 14999); nearest code run: 19 bytes away at 30665 (0x77C9); prompts answered: 28. The delete path of the typed-text routine (0x7759-0x77C9), read in code. Disposition: not yet (stage B1)
- Open call 30654 -> 32530 (0x77BE -> 0x7F12): code-only. the survey reads rectangle filler from a code signature (read the code), 71496 pixel / 8937 attribute bytes; machine search: 272589 frames explored from 7 start(s) (the snapshot; part1.rzx frame 1; part1.rzx frame 985; part1.rzx frame 1070; part1.rzx frame 1260; part1.rzx frame 1345; part1.rzx frame 14999); nearest code run: 11 bytes away at 30665 (0x77C9); prompts answered: 28. The delete path of the typed-text routine (0x7759-0x77C9), read in code. Disposition: not yet (stage B1)
- Open call 30659 -> 32530 (0x77C3 -> 0x7F12): code-only. the survey reads rectangle filler from a code signature (read the code), 71496 pixel / 8937 attribute bytes; machine search: 272589 frames explored from 7 start(s) (the snapshot; part1.rzx frame 1; part1.rzx frame 985; part1.rzx frame 1070; part1.rzx frame 1260; part1.rzx frame 1345; part1.rzx frame 14999); nearest code run: 6 bytes away at 30665 (0x77C9); prompts answered: 28. The delete path of the typed-text routine (0x7759-0x77C9), read in code. Disposition: not yet (stage B1)
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xA976 writes 93% of the pixel bytes (5525 calls, 7 callers); 0x7F12 is a rectangle or character routine also used by the text entry; 0x8117 and 0x81D4 write attributes; 0x9FEB reads 0x5C00-0x5C3F. 11213 interrupts in 15001 frames (IM 2, I = 0xFC in play); the survey reads pace as frame wait. Bank 5 on show throughout; no bank paged at 0xC000 by 7FFD writes. 40 operand bytes rewritten at run time (0xA0A0-0xA5CD). R is read for random numbers. 34 code bytes differ from the listed file and are all written by the game itself.
- inferred: figures and scenery are composed together before 0xA976 puts them on the screen; 0x5B00-0x5B3F is a line buffer written from the interrupt handler and 0x7ECB.
- unknown: which routine draws a person into the composed picture; parts 2 and 3 (loaded from the other files or tape); the last 11537 frames of the recording (only the first 15414 surveyed); who besides Jonathan the player controls.

## Patch plan (STANDARD 4-5)
- Routine 0xA976: not yet (stage 1)
- Chosen: not yet (stage 1)
- See-through effect: no: the survey measured one figure plotter and none draws scenery through its figures; the default (solid) stands
- Player colour: dark white
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: none
- Blitter evaluation: not used because not yet (stage 1)

## Lessons
- [local: one recording's own menu start, no toolkit matter] failed: the first keyed free run sat on the menu because ENTER and SYM do not start the game; cost one run; earlier sign: the menu is numbered.
- [local: this game's key tables only] worked: reading the key tables at 0x955D-0x9581 as (row, ignore mask) pairs gave the keys, and a keyed free run proved them.

## Friction
- reuse: [none: no missing piece noticed]
- retries: [none: no counted attempt was lost]
- environment: [none: no workaround used]
- hand-rolled: [none: a small screen sheet of a keyed free run was written in scratch]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read beyond the list the survey prints]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
