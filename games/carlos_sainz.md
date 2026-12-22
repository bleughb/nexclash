# Carlos Sainz - Campeonato del Mundo de Rallies (48K, top-down rally driving over a scrolling isometric map)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: carlos_sainz.z80 sha256 ae2dcf2def39, carlos_sainz.rzx sha256 1b87368c42b9, 16006 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: carlos_sainz.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 138/173 chunks of Carlos Sainz - Campeonato del Mundo de Rallies (1990)(Zigurat)(48K-128K)(ES).tzx in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes (preview.png: the car over a scrolling road map in the left window). GATE: CHECK - 1 CALL site to a screen writer never reached (open call below; attribute-only). Clash NONE (0.1% of frames): no-clash route, any gain is smoothness.
- Snapshot code: one executed byte differs from the tape's own snapshot, 0xAB42 (the BIT n operand that 0xAB3E writes each time): a variable, not a patch.
- Gameplay reached: yes (stage driving in the recording and from the start keys).
- Open call 53314 -> 43072 (0xD042 -> 0xA840): none. attribute-only: draws no pixels; no machine search reached it. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: copier 0xAB4D (entry JP 0xADDF) writes 89% of pixel bytes by LDI runs from 0xAF40-0xBE3F (and 0xBE80-0xBF7F); 0xC02F shifted plotter (45771 calls, 12 CALL sites); 0xA886 (32 pixel bytes a call, reads 0xA880-0xA8BF); 0xA840 attribute writer; 0xA7EC full-screen copier for panels.
- observed: IM 2, I=0xFE -> 0xFDFD -> 0xC0F2, 15781 interrupts in 16006 frames; SP near 0x5FA9. LD A,R random at 0x8C67, 0x8C76, 0x8E79, 0xC96C, 0xC996. 53 self-modified bytes, 1 opcode (0xAB42). Printer buffer not touched in the frames replayed.
- observed: Start from the recording's first snapshot (main menu): 1 then 1 then SPACE reaches the stage (simulator); Q accelerates. The recording opens the controls menu and redefines keys before driving.
- inferred: the car is the player; it and the roadside objects are composed into the back buffer at 0xAF40 before 0xAB4D shows it; the play window is one ink on one paper per stage.
- unknown: which routine draws the car; the steering and brake keys; how the game paces its main loop (the dry run saw 0xAB4D 62 times in 600 frames, under the 1-in-8 test: A1 picks the pass address).

## Patch plan (STANDARD 4-5)
- Routine 0xAB4D: screen copier. Evidence: not yet (stage 1)
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: the survey measured one figure plotter and it draws no scenery through its figures
- Pace start: 1 then 1 then SPACE then SPACE then SPACE
- Pace keys: Q
- Pace pass: 0xAB4D
- Player colour: not yet (stage 1)
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: intake only, the printed steps ran as written] failed: none
- [none: intake only, nothing new was tried at this stage] worked: none

## Friction
- reuse: [none: intake only]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
