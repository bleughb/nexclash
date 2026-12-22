# Thrust (48K, cavern flying ship with thrust, gravity and pod)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: thrust.z80 sha256 4bf1b1c93b9c, thrust.rzx sha256 a63e6d2fe66e, 16118 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 57 (0x0039); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: thrust.nex: tail at 0x5B0F (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: does not stop play: the file free-runs into the game's key screen in the simulator (PC is in the ROM interrupt handler over running game code)
- Recording proof: 144/147 chunks of Thrust (1986)(Firebird).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 90% of 322 s). Clash: CLEAR, 7.4% of 16118 frames; see-through: yes (ship wears the scenery's colours).
GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 14373 bytes executed, 917 statically reached instructions never ran; unproven screen writers 0x6CB2, 0x8C4E, 0x8C52, 0xA217, 0xCD96, 0xCDBD.
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop around 0xC350: HALT (frame wait), erase and draw, then other work. 0xE04D is a stroke plotter for shapes: A = 0 restores the saved bytes from a list (0xE138-0xE155, list pointer 0x6D1B); A not 0 walks a direction-coded shape (0xE09C-0xE122), pushes (address, byte) pairs on a private stack (SP = 0xE21E, interrupts re-enabled) and ORs the pixel (0xE0F5). Callers 0xC359, 0xC3C8 (A = 3), 0xC470 (erase), 0xCF13.
- observed: collision is read from the screen: before plotting, a set pixel calls 0xE124, which tests BRIGHT (bit 6) of that cell's attribute and sets 0x6D18; the main loop tests 0x6D18 at 0xC351. Moving the ship off the screen bitmap removes nothing from the test only if the scenery pixels stay in place; measure it.
- observed: the landscape scrolls by block copy: 0x9D6C dispatches to copiers 0xDA16, 0xDB59, 0xDBC4, 0xDC2F (SP-driven with DI after an LDIR of 74 bytes of edge data to 0xDFCA). 0xC4C0 clears attribute rows 22-23 (0x5AC0, 64 bytes) every pass. 0xB779 runs LD A,R.
- observed: many routines drop return addresses (0x89F8, 0x95EC, 0xB0C6, 0xB726, 0xD80C, 0xE141 reported as stack unwinding) and 96 instruction bytes are self-modified (operand switches); a hook there must jump in and jump out.
- observed: start keys, tested in the simulator from the file: the file opens on the key list with 'redefine Y/N'; N, then the high score table ('press any key to start'), then a key (I) starts the game. Default keys: A left, S right, I thrust, P fire, M pickup/shield; 1 abort, 2 freeze, 3 start. I (thrust) after N starts play and the ship appears.
- observed: the survey's loader-snapshot warning does not hold for behaviour: the file free-runs straight into the game's key screen (simulator); PC 0x0039 is the ROM interrupt handler over running game code.
- inferred: the player is the ship (one figure, centre of the play area, drawn by 0xE04D with A = 3); the tethered pod and beam come from 0xB3B0; guns, fuel, the reactor and bullets are other objects (drawn by routines in 0x88B8-0x9C13 and the 0xCE0E block copies).
- unknown: which plotter draws each non-ship object; the measured interrupt-handler footprint (741 instructions) cannot be the ROM handler alone and is probably a trace artefact of the private stacks; verify before placing hooks or a tail (tail candidate 0x5B0F).

## Patch plan (STANDARD 4-5)
- Routine: not yet (stage 0); leads are in Observations.
- Chosen: not yet (stage 0). Rejected: not yet (stage 0).
- See-through effect: not yet (stage 0)
- Player colour: not yet (stage 0)
- Player figure: not told: not yet (stage 0)
- Figure outline: not yet (stage 0)
- Figure mask: not yet (stage 0)
- Blitter evaluation: not yet (stage 0).

## Lessons
- [none: survey and reading only; no approach failed in this stage] failed: none
- [none: nothing beyond the standard survey steps was tried] worked: none

## Friction
- reuse: [none: nothing to reuse from a survey of an unknown engine]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no environment workaround was needed]
- hand-rolled: [none: a scratch key-schedule screen render outside the checkout]
- scratch: [none: scratch scripts stayed outside the checkout and are dropped]

## Technique use
- [none: no card or probe was used in this survey stage]

## Lesson use
- [none: no shared lesson was read beyond the survey digest]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
