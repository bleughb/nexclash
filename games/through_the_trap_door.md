# Through the Trap Door (48K, flip-screen arcade adventure with large characters)

## Next session
Stage: A0 (survey and suitability) closed; A1 (the design) is open. Inputs: Through the Trap Door (1987)(Piranha).z80 (MD5 da98f4e6f9b1c48aff52187f1a10d966), a person's recording (MD5 33240064eb8bdfb332b9f3554dfd347c, 99733 frames, 33 minutes; the first 15000 surveyed), proved by content. Start with: `python tools/runner.py -d FOLDER next` (stage A1). Route: smoothness; no interrupts, so hook time changes the game's speed.

## Snapshot and start (0b)
48K; PC 56 (0x0038, ROM) with a return to 0xBAB3; IM 1, DI, I = 0x3F; border 0. BASIC loader lines present (USR 63000, USR 34200). Plain: tail at 0x5B00 (converter default, checked safe); simulated boot: OK.
- Start keys (tested in a free run of the listed snapshot): S at the menu starts play. The menu lists Z left, X right, A forward, Q back, C Berk/Drutt, P pause, R restart, K new keys, J Kempston. The recording's player redefined them (N left, M right seen on its menu). Only S was tested.
- Recording proof: 130/136 chunks of Through the Trap Door (1987)(Piranha).z80 in the recording's start RAM (96%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: large multi-cell characters (Berk, Drutt, creatures, objects) composed as whole cells with scenery in a buffer, not pixel sprites. The picture does not scroll: each room is a fixed screen (seen on the sheets), redrawn from a cell map about 7 times a second (2107 passes of 0xD312 in 15001 frames). Clash: the survey measures cells repainted in another ink in 25.4% of frames (whole cells, not pixel clash).
GATE: CHECK - 1 CALL site to a screen writer never reached (attribute only). Real play: rooms, Berk, Drutt, creatures; the recording's later frames (18000 to 33000) are play too.
- Open call 53953 -> 53968 (0xD2C1 -> 0xD2D0): none. attribute-only: draws no pixels; machine search: 732533 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 5 bytes away at 53948 (0xD2BC); prompts answered: 84. Disposition: not yet (stage B1)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD312 (called only from 0x870C) walks a run-length list from 0xEF80 / 0xF7C0 (chosen by 0x85DF) and writes attributes and, through 0xD380, the cells; 0xD380 copies one 8-byte cell (99% of pixel bytes), sources 0x6940-0x72BF. 0xD2D0 is a second attribute writer. No interrupt accepted in 15001 frames. Self-modified operands: 0xB3DD, 0xB4A1.
- inferred: the two buffers at 0xEF80 and 0xF7C0 are the new and last cell maps (0xD335 compares them, so only changed cells are drawn). Berk (big, blue) is the main player; Drutt (small) is the other character the C key selects.
- unknown: where the figures are composed into the cell map; the frames after 15000 for routine coverage (the whole recording takes about 67 minutes: nexclash.survey --whole-recording).

## Patch plan (STANDARD 4-5)
- Routine 0xD380: screen copier. Evidence: 0xD380 8-byte cell store to the screen (codescan lead, 99% of pixel bytes).
- Routine 0xD312: screen copier. Evidence: 0xD312 LD IX,0x5800 walks the attributes and draws the changed cells.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: 0 figure plotter(s) measured, none draws the scenery through its figures; the default (solid) stands
- Player colour: dark white
- Player figure: not told: A1 runs `player`; the menu names Berk and Drutt
- Figure outline: none: not measured at stage 0
- Figure mask: none
- Blitter evaluation: not used because not yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: nothing failed this stage, the survey and checks ran as written] failed: none
- [local: the free-run menu sheet gave this game's key list and start key] worked: S from the listed loader snapshot reached play.

## Friction
- reuse: [none: a free-run preview with a key schedule to find start keys]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: a shared, busy PC]
- hand-rolled: [none: runner dis and refs covered the reading]
- scratch: [none: a note-filling script, dropped]

## Technique use
- [none: no card or probe used at stage 0]

## Lesson use
- [none: no shared lesson opened, only the survey list read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
