# rec_snapshot (48K, platform and ladder game collecting oil, Bug-Byte 1984)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot.z80 sha256 64bd4fbed082, rec.rzx sha256 281de5ea4172, 15057 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1). Start from 0x6366 / 0x6402 and their callers, not from the survey's 0xD7F4 row.

## Snapshot and start (0b)
48K; PC 52429 (0xCCCD); IM 2, DI, I = 0xCF; up to 24 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5EE0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (201 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 123/154 chunks of Turmoil (1984)(Bug-Byte).z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 1 CALL site to a routine in code that ran was never reached by the recording (open call below; a report, not a stop). Seen: the mechanic (player, cyan in the game's own colour), arabs, a car, falling oil drops and a swinging rope, over brick platforms and ladders.
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s) (the snapshot; rec.rzx frame 1; rec.rzx frame 57; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x6366: shifted figure plotter: IX+1 indexes a pointer table at page 0x76, IX+4/IX+5 position, row loop 0x637D-0x63DF (screen address by 0x62A5), then attribute cells stored 0x63EB-0x6400. 0x6402 is its sibling with the same set-up (read at A1: likely the erase). Callers of 0x6366: 0x6800 0xD111 0xD8AA 0xE32E; of 0x6402: 0xD10E 0xD8AD 0xE347 0xE35A.
- observed: Records: loop 0xD8B0 over 3 records of 11 bytes at 0x76C4 (arab enemies); a record page 0x78xx is treated as special (LD A,IXh; CP 0x78 at 0xD883 and 0xDE5D): the player.
- observed: 0xD7F4 is called once per update from 0xDC63 and reads a movement list at (IX+6/7); the survey names it a figure plotter by signature, the writes in its row come from what it calls.
- observed: 0x648F: inline-text character printer (text after the CALL); 0x66F1, 0xD06E also cell printers (scenery, objects).
- observed: Pacing: IM 2, I = 0xCF, handler 0xCCCC, 13664 interrupts in 15057 frames.
- observed: Start keys (simulator, from the recording's start state, which is at the title): S starts (T is training). In play I left, P right, Q up, Z down, M drop oil (as the title screen says; I P Q Z seen to move the player).
- inferred: The player is the 0x78xx record drawn through 0x6366; figures are erased and redrawn in place on the screen, no back buffer.
- inferred: Figures paint their own cell colour (attributes stored by 0x6366), so clash shows only where they cross ladders and platforms.
- unknown: What 0x6402 does exactly (erase or second draw mode).
- unknown: How the car, oil drops and rope are drawn.
- unknown: Whether hits read screen pixels.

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
