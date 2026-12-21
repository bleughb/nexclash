# Hudson Hawk (128K, Ocean 1991 flick-screen platform caper)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: hudson_hawk.z80 sha256 fcb7f971630a, hudson_hawk.rzx sha256 a01b87d5c83f, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 40583 (0x9E87, inside the IM 2 handler's call); IM 2, DI, I = 0x80; SP 0x5CF6; border 7; 7FFD 0x1F (bank 7 at C000, shadow screen on show; BANKM says bank 0: saved mid bank swap, name 0xC000+ addresses by bank). Plain: hudson_hawk.nex: tail at 0x5B01 (128 bytes no instruction read or wrote over the recording); simulated boot: not run: nextboot.check models 48K start-up only.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: Hawk, guards, dogs and thrown items moving over one-colour scenery in a 192x128 play window). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 99414 frames surveyed; no open call below machine-played)
- Decision: suitable
- Snapshot code: 23 code bytes differ from the clean dump (Hudson Hawk (1991)(Ocean)(128K).z80): all are operands the game itself rewrites in play, not a trainer: 0x89A2 is the CALL target of 0x89A1 (the wait-for-key loop's callback slot), stored by `LD (0x89A2),HL` at 0x8932 (clean 0x893A, here 0x89B1 = a RET); 0x8FF1-0x9049 (22 bytes, every 4th) are the CP n operands of the CP n / RET C / INC B table, written by 0x8E22 during play (survey self-modifying list). Keep (the game rewrites them; no restore needed).

## Observations (basis; scope: this recording)
- observed: back buffer, block copy to the screen: 0x9ED7 (LDI run of 24) copies 80% of the pixel bytes from the buffer 0x6000-0x6D7F to the screen not on show; DOUBLE BUFFER: the shown screen flips (7FFD bit 3, OUT at 0x9ED4) in 3154 frames (bank 5 / 7 shown 7725 / 7276 frames). Buffer writers 0x9FFB, 0xA029 (under 0x9FC3), 0xA16E, 0xA050. Figure plotter leads: 0xA4A1 (XOR plotter, 3143 calls) and 0xA797 (masked / OR plotter, 6130 calls, from 0xA77D). Other copiers 0x8A9E, 0x8A2A (screen fills, 32-223 x 0-127); 0xBD85 attribute/HUD writer. Pacing: IM 2 (I=0x80, vector -> 0x8181, handler calls 0x9E87), 15000 interrupts in 15001 frames, pace frame-wait. R: LD A,R at 0xA1D0, no LD R,A. Clash CLEAR (3.6% of frames, worst 56 cells).
- inferred: figures are drawn into the hidden screen after the buffer copy (0xA4A1 / 0xA797 run under the same callers as 0x9ED7), so sprites commit at the 7FFD flip (lesson 128k-screen-bank-double-buffer).
- unknown: which plotter draws which figure, figure colours (the play area is one ink), whether the game reads back figure pixels, levels after mission 1 (recording: first 15000 frames surveyed). not yet (stage 1)

## Patch plan (STANDARD 4-5)
- not yet (stage 0): no routine chosen; the survey's copier/plotter leads are for A1 to read with `dis`.

## Lessons
- [tool nexclash/survey.py] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (TypeError: slice on SkoolKit's paged Memory through simrun's wrapper, simrun.py:94); evidence run logs A0-a1-s1.log; cost one 15-minute survey re-run; earlier warning sign: any 128K snapshot (pagingtracer.Memory has no slices). Local uncommitted workaround in survey.py, logged as a toolkit fault.
- [none: stage 0 only ran the survey] worked: not yet (stage 0)

## Friction
- reuse: [none: nothing reused at stage 0]
- retries: [tool nexclash/survey.py] one survey re-run lost to the 128K slice crash (toolkit; not counted as an attempt)
- environment: [none: bulk batch_005, fresh clone of origin/main 9f53ef29]
- hand-rolled: [doc docs/BRIEFING.md §0. Environment (do not rediscover)] snapshot-code check by hand (SkoolKit Disassembler recipe, docs/BRIEFING.md) to read the 23 differing bytes
- scratch: [none: scratch scripts kept outside the repo, dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.rzx-embedded-snapshot-may-carry-patch: used

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage 0 (intake: survey, gate, notes).
