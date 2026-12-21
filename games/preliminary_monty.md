# Preliminary Monty (128K, flick-screen platform game, Monty Mole prequel, 2009)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: preliminary_monty.z80 sha256 c12341f47692, preliminary_monty.rzx sha256 0737f16eed7b, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 42405 (0xA5A5); IM 2, DI, I = 0xA6; up to 36 bytes below the interrupted SP; border 0. Plain: preliminary_monty.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): snapshot may be taken mid bank swap: BANKM (0x5B5C) says bank 0, 7FFD has bank 7: saved between a 7FFD write and its BANKM copy, or the game keeps no BANKM. Handled by: not yet (stage 1): the game double-buffers (7FFD bit 3 flips at 0x6F62) and pages bank 7 at C000; A1/B1 name 0xC000+ sites by bank (bankN:0xADDR) and read them through bank128.view.

## Suitability and coverage (stage 0)
- Moving figures: yes. preview.png shows Monty, rolling/flying enemies and items moving over brick-tile scenery in 8 rooms; survey: pixel memory redrawn through 100% of 300 s.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached (open_calls.json: no sites).
- Open calls: none.
- Coverage: human recording, 165,623 frames (55 min); first look 15,001 frames, 5,009 bytes executed; UNPROVEN 0x681A (names 0x4800) and 0x7221 (names 0x5800) never ran.
- Snapshot code: the clean dump (tap2sna 128K load of the file to process, stopped in the BASIC loader at PC 23316) differs in 1,047 code bytes: the game is still packed there, not compared.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xA51F (with 0xA53E) is an unrolled screen copier (192 T a call, 2.37M pixel bytes): it copies the back buffer 0xB8C0-0xBFFF region and cell strips to the screen; 0xF606/0xF633 (from 0x66C4/0x66AB, once a frame) and 0xF764/0xF7CE (via 0xF741/0xF7B9) write figure-sized blocks (47-72 bytes a call) into back buffers 0x64C0-0x64FF and 0x6000-0x607F; IM 2 handler at 0xA5A5 pages 7FFD and uses EXX/AF'; double buffer flips at 0x6F62 in 13,521 of 15,001 frames; pace frame-wait; clash CLEAR 5.3% of frames (worst 26 cells).
- inferred: figures are composed into a back buffer and copied to the hidden screen, then the screen flips, so sprites commit at the 7FFD flip (lesson 128k-screen-bank-double-buffer); the copier 0xA51F is the same code as the Simpsons levels' 0x90FE/0x9168/0x9158 (same author), read as a lead only.
- unknown: which of 0xF606/0xF633/0xF764/0xF7CE draw Monty, enemies and items (masked AND/OR or overwrite); whether the game reads figure pixels back; free hook page (slots 0, 1, 4 never touched by the ISR); R reads.

## Patch plan (STANDARD 4-5)
- not yet (stage 1)

## Lessons
- [deferred Open: reconsider when a toolkit PR gives the 128K survey memory slices] failed: the A0 survey crashed after 15,000 frames in tile_layer_maps (mem slice on SkoolKit's 128K Memory: TypeError in simrun.py:94); cost ~15 min; earlier warning sign: any 128K recording. Worked around outside the checkout by giving the 128K Memory a slice path for the run; no toolkit file changed.
- [deferred Open: reconsider when check --clean takes a tape or refuses it plainly] failed: `check --clean` given the tape to process crashed (rzx_code_diff: Snapshot.get returns None for a .tap); a clean snapshot made from the same tape (SkoolKit tap2sna, 128K) was taken instead, but it stops in the BASIC loader before the game unpacks, so 1,047 code bytes differ and nothing is compared.
- [none: A0 ran the standard survey only] worked: nothing new beyond the survey

## Open
- Toolkit: the A0 survey of a 128K recording crashes in tile_layer_maps (memory slice); check --clean crashes on a tape (snapshots only). Both for a toolkit PR, not this game branch.

## Friction
- reuse: [none: first look at this engine]
- retries: [none: two toolkit faults, neither counted by the runner]
- environment: [local: SkoolKit 128K Memory lacks slices for the survey: a preload outside the checkout gave SkoolKit's 128K Memory slices for the survey]
- hand-rolled: [local: check --clean takes snapshots only, not the tape: clean snapshot made from the tape with tap2sna (128K) for --clean]
- scratch: [none: no scratch scripts]

## Technique use
- [none: A0 survey only]

## Lesson use
- lesson.128k-screen-bank-double-buffer: used (the survey's double-buffer finding; sprites commit at the 7FFD flip, for A1)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
