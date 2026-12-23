# Venturama (48K, flip-screen platform adventure)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot.z80 sha256 61ddd881bbfb, rec.rzx sha256 53f2f328f8f8, 15881 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 60375 (0xEBD7); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5B42 (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 160/162 chunks of Venturama (1992)(Your Sinclair).z80 in the recording's start RAM (99%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (the player, monsters and a moving raft; rooms flip, no scrolling seen in sampled frames).
GATE: OK - every CALL site to the top plot routines in code that ran was reached
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

Colour clash: figures take the cells of red, green and blue scenery (survey: 42.7% of frames repaint a cell, worst 176 cells; room draws are part of that figure).

## Observations (basis; scope: this recording)
- observed: 0xE470 stores figures with OR (973 of 1137 OR draws keep scenery ink; no mask); row step at 0xE455-0xE461.
- observed: text and scenery print through ROM PRINT (0x0B24; 83% of pixel bytes are ROM writes), so ROM print is shared by text and graphics; 0xF8DD is a dispatcher (PUSH HL; RET) in a compiled or interpreted program with 14 callers.
- observed: self-modified opcodes at 0xE4C9-0xE4DA, rewritten by code at 0xDCxx-0xDDxx (the plot mode is switched by patching instructions): check every patch site there.
- observed: IM 1, I=0x3F; 14793 interrupts in 15881 frames; lowest SP 0x5F4B; printer buffer 0x5BF4 is read before it is written (needs keep_printer_buffer and another tail place).
- observed: start keys, tested in the simulator: 0 leaves the intro, the control menu offers Keyboard QAOPM / Kempston / Sinclair II / Fire for start; 5 (Sinclair II fire) starts play.
- observed: the recording (27490 frames, proved 160/162 chunks) holds 0 5 2 1 4 3 SPACE: it plays with Sinclair II keys 1-5.
- inferred: 1 left, 2 right, 3 down, 4 up, 5 fire (the Sinclair II layout, not tested one by one).
- inferred: 1 player figure plus a few monsters and the raft a room; the player is the white figure.
- unknown: pacing, the callers of 0xE470 by figure, the program's figure table.

## Patch plan (STANDARD 4-5)
- Routine: not yet (stage 1)
- Chosen: not yet (stage 1)
- See-through effect: yes: the OR figures of 0xE470 show the scenery ink inside (no mask); NXC option, default solid
- Player colour: not yet (stage 1)
- Player figure: not told: the figure box was not tied to a plotter call at this stage
- Figure outline: none: not yet (stage 1)
- Figure mask: none
- Blitter evaluation: not used because not yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: the steps of the stage page ran as printed; no technique was tried] failed: none
- [none: nothing new beyond the stage page was needed at survey] worked: none

## Friction
- reuse: [none: no code written at this stage]
- retries: [none: no counted attempt was lost]
- environment: [none: no workaround used]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: note-writing scripts outside the checkout, dropped]

## Technique use
- [none: no card or probe used at the survey stage]

## Lesson use
- [none: no shared lesson applied at the survey stage]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
