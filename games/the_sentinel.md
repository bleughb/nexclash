# the_sentinel (48K, 3D filled-polygon landscape strategy, Crammond)

## Next session
Stage: A0 done, engine unknown (stage 1, new engine). Inputs: the_sentinel.szx (md5 c9ce5584), the_sentinel.rzx (md5 3579bad2, first 15000 frames of 4400283 surveyed). Start with: A1 design questions.

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler), IM 1, SP 0xE30D, border 0; BASIC loader (CLEAR 26000, LOAD "Sentinel1"CODE 52480, USR 52480); plain-.nex boot: FAILED (48K block is too short, 24358 bytes), the user tests on the Next at stage 1. SZX snapshot has an unsupported MFCE block (warning only).

## Suitability and coverage (stage 0)
- Moving figures: unclear. The view is a redrawn 3D landscape (63% of frames repainted); the figures (sentinel, sentries, robot, trees, boulders) are drawn inside it as scenery polygons.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached. Person-played recording; no open calls (survey/open_calls.json sites empty).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xB3C6 copies a back buffer (0xC640-0xE4FF) to the screen by block copy (91% of pixel bytes); composers 0xB599, 0x98FD (8016 calls, fills), 0x9874; 0xBC09 and 0xB9F3 draw from the main loop.
- observed: IM 2 (vector 0xFEFF) with 13922 interrupts in 15001 frames; clash SLIGHT 0.2%.
- inferred: figures are not separate sprites but polygon fills into the back buffer, so a sprite conversion needs the object list, not a plotter hook.
- unknown: where objects are projected, their colour source, and whether the game reads back its own buffer.

## Patch plan (STANDARD 4-5)
- Not yet (stage 0).

## Lessons
- [none: no approach failed this stage] failed: none
- [none: nothing new worked beyond the standard survey] worked: none

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround; a 15000-frame survey takes about 10 minutes]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
