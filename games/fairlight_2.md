# fairlight_2 (128K, isometric adventure, one colour a room; Fairlight II - A Trail of Darkness)

## Next session
Stage: 0 in progress 2026-12-08: inputs gathered and part 1 surveyed; part 2's survey was running. Inputs (work folder ~/nxc-intake/fairlight_2, source env.sh): media/fairlight_2_part1.z80 (sha256 858fca91813e) and media/fairlight_2_part1.rzx (074f4c127ce3, 23,645 frames), media/fairlight_2_part2.z80 (da6ec0b933cf) and .rzx (78fc137b4472, 46,487 frames): the TOSEC database's two 128K recordings, one a part of the game, their start snapshots extracted; media/tapes/ every release dump (Super Collection and TOSEC). Worktree wt-fairlight_2, branch add-fairlight-2 (Dean's main 9b2cfe67). Start with: survey_part2/survey.md, then the GATE CHECK below (ask for a recording if the unreached call is a figure path), then stage 1's one question. The owner's design is already known: hardware sprites for the moving characters, the scenery as drawn and mapped in the recipe for a later colour pass (as Fairlight 1: games/fairlight.md "Hardware-sprite rework"), and the NXC checklist (docs/NXC_PATCHES.md section 7, branch intake-kit).

## Snapshot and start (0b)
Part 1: 128K, 7FFD 0x10 (ROM 1, bank 0 at C000), PC 0xBF01 in RAM (BASIC loader, USR 0xFF01), IM 2 with I = 0xBE (vector at 0xBEFF -> 0xBF01; the table is not uniform, so the bus byte matters on a Next), interrupts off, SP 0x6107, border 0. The handler pages with OUT (FD) (LD A,19 / OUT (253),A / CALL 0xC01D / LD A,(0xBFFF) / OUT (253),A): a 7FFD write in the ISR (lesson.7ffd-write-maps-rom-over-slot-1). Plain conversion: tail at 0x60A7 (default, checked safe); the 128K boot check is the engine's own.

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 94% of the 472 s; longest still stretch 2 s). GATE: CHECK, one CALL site never reached in code that ran: 0x7455 to 0x74EA (a routine writing 5,112 pixel bytes by block copy over 71 calls); to look at before stage 1.

## Observations (basis; scope: this recording)
- observed: screen writers (survey_part1): most pixel bytes written outside any CALL (1,410,527: inline drawing), 0x6CB1 (305,481 pixel / 39,784 attribute bytes, block copies: 1,128 calls), 0x701A (15,831 bytes, 111,432 calls), 0xC000 (one whole-screen write), 0x74EA (5,112 bytes by block copy), 0x67CD (4,864 bytes).
- inferred: the same author's engine as Fairlight 1 (one colour a room, an object composer), but laid out elsewhere: Fairlight 1's composer addresses do not apply.
- unknown: where the object records are and which byte marks a character (Fairlight 1: record byte 16); part 2's layout.

## Patch plan (STANDARD 4-5)
- Chosen: none yet (stage 1). Rejected: none yet.

## Lessons
- [none: stage 0 gathered inputs and ran the survey; nothing reusable found yet]

## Friction
- reuse: [none: the survey and the recordings were enough so far]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- patch.scratch-redirect: no help: stage 0, no patch plan yet

## Lesson use
- lesson.7ffd-write-maps-rom-over-slot-1: helped: the handler's OUT (FD) rules out a hook page in slots 0-1 with interrupts on (it corrected Fairlight 1's plan too)

## Stage log
