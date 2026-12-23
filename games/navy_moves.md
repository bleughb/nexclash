# Navy Moves (48K, horizontally scrolling action game, part 1 of 2)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: Navy Moves (Side A tape state).z80 sha256 b8bdafa91da6, navy_moves.rzx sha256 4d94f6831e11, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 18 bytes below the interrupted SP; border 0. Plain: Navy Moves (Side A tape state).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/154 chunks of Navy Moves (Side A tape state).z80 in the recording's start RAM (64%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: the commando on a boat, jumping frogmen, and underwater a diver with sharks and fish. GATE: CHECK, 2 CALL sites not reached.
- File to process: the folder's tape "(Side A).tzx" (MD5 c7eb0139911186f0242ccb926cda6b66, the listed file), loaded on a simulated 48K; the snapshot is that loaded state (waits at the menu).
- Recording: a person's, [RZX navy_load1] (part 1, 47,568 frames, recorded in 128K mode); the survey covers the first 15,000 (boat stage then underwater, real play). Side B is part 2, a separate load ([RZX navy_load2], not surveyed).
- Clash: clear (12.1% of frames).
- Scrolling picture: yes, horizontal. Boat stage (measured in the simulator): the sky and mountain rows move 4 pixels a picture update; the sea rows did not give one clean step. Underwater: the buffer is shifted by RLD (4 pixels) at 0xD4F6 and by a byte (8 pixels) LDIR on alternate passes for another layer (read in code). About 7 updates a second (118 passes of 0xF505 in 900 frames).
- Open call 45128 -> 45103 (0xB048 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 1 bytes away at 45127 (0xB047). Disposition: not yet (stage B1)
- Open call 53193 -> 45103 (0xCFC9 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 6 bytes away at 53187 (0xCFC3). Disposition: not yet (stage B1)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x6A80-0x71FF (30 bytes a line); 0xF553 (LDI run of 30) copies it to the screen through row lists from 0xF505 (lists at 0xB60B-0xB70B).
- observed: writers into the buffer: 0xD327 (999,483 bytes; header bytes, x halved by SRA E, a height below 96 test: the figure plotter), 0xD4F6 (460,315; underwater scroll, RLD down the buffer, plus LDIR), 0xF52A (215,066; clears/shifts), 0xC363 (113,661). 0xD49D writes 48 rows straight to the screen.
- observed: IM 2, I = 0xFE, handler at 0xAF3A via 0xFDFD; LD A,R is used for random numbers (0xEE1D-0xEE34); 81 bytes of code are patched by the game (0xAEFA-0xAF25, 0xB045, 0xB167). Free RAM slots 3 and 4 for a hook.
- observed (simulated): from the menu, key 4 (PLAY) starts the boat stage with 08 lives; the recording shows both stages.
- Pace start: 20-24:4
- Pace keys: P
- Pace pass: 0xF505
- inferred: 0xF505 is once a picture (the pass address); the player is the commando on the boat, drawn by 0xD327; the figures are white / cyan ink by stage.
- unknown: keyboard movement keys (not read; the menu offers keyboard, Kempston, Sinclair); which routine draws which figure; how the scroll works in the boat stage; part 2.

## Patch plan (STANDARD 4-5)
- Routine 0xD327: figure plotter. Evidence: the stores into the back buffer 0x6A80-0x71FF that scan attributes to it (999,483 bytes).
- Routine 0xF553: screen copier. Evidence: 0xF553 LDI, the run that writes the screen.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: the survey measures no figure drawing the scenery through itself.
- Player colour: not yet (stage 1): dark white by the standing answer.
- Player figure: not told: the commando on the boat in the first stage
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not used because not yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: the survey ran through without a failed approach] failed: none
- [none: standard intake steps only, nothing new] worked: none

## Friction
- reuse: [none: the screen copier matches army_moves' by code; read its notes at stage 1]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a short simulator run to start play and measure the scroll step]
- scratch: [none: probes dropped]

## Technique use
- [none: no card or probe used at intake]

## Lesson use
- [none: no shared lesson opened at intake]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
