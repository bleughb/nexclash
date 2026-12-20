# Action Force II (48K, shooting gallery over a tile-composed scene)

## Next session
Stage: A0 done (survey and suitability); A1 design is next. Inputs: game.z80 (sha256 a3d3994db1c7), rec.rzx (sha256 42899ab30d18, 741,314 frames, human). Start with: `python tools/runner.py -d FOLDER next` (A1).

## Snapshot and start (0b)
48K, PC 0xFDFD (the IM 2 jump), IM 2 with I = 0xFE (vector 0xFEFF -> 0xFDFD -> JP 0xB7F8), DI, SP 0xFFF8, border 0. Plain .nex: FAILED, SP 0xFFF8 is in the top 16K, so the start-up tail has no automatic place (`--tail` or the alt-ROM tail restore, card patch.tail-restore); not booted.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 87 % of the 300 seconds analysed, longest still stretch 9 s); the preview shows soldiers, gunmen and the aiming cursor moving over a tile scene.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached (first look: the first 15,000 of 741,314 frames).
- Decision: suitable

## Observations (basis; scope: the survey's first 15,000 frames of rec.rzx)
- observed: rendering is a back buffer with a block copy: 0xCE57 writes 69 % of the pixel bytes, all by block copy, from 0xF040-0xF6BF (5,984 calls, 2 callers, median 12,763 T); its only caller in play is 0xCE1F inside 0xCDE6.
- observed: writers of that buffer: 0xD03B (2,935,167 bytes), 0xCF34 (2,732,520 bytes), 0xCEB3 (96,716 bytes).
- observed: other screen writers: HUD copy 0xD25F (403,390 bytes, block copy, x 8-47 y 154-182), tile plotter 0xC668 (217,024 pixel and 27,128 attribute bytes, called from the full redraw 0xC5DB and text/menu callers 0xD2A4, 0xD2FE, 0xD304, 0xD6A1, 0xD706), full-screen attribute fill 0xB6A7 (4 calls, over 20 frames each: a cut scene), 0xDF22 and 0xC4E4 (copy from the map area 0x5B00-0x5D7F and 0xFF00-0xFF7F).
- observed: interrupts: 14,497 accepted in 15,001 frames, all entering at 0xFDFD; the handler uses the alternate set and switches stack (LD SP,22550); slots 0, 1, 3, 4 never touched by it.
- observed: clash CLEAR per the survey heuristic (5.5 % of frames show a cell repainted over pixels of another ink); the preview shows figure ink taking the scenery cell colour.
- inferred: the play area is the top 18 character rows (the copier writes y 0-143), the HUD is below.
- unknown: figure count per update, figure image format, the routine that overlays figures into the buffer, the whole-recording behaviour beyond 15,000 frames; free memory for hooks.

## Patch plan (STANDARD 4-5)
- not yet (stage 0): the design is A1's.

## Lessons
- [none: A0 ran the runner's own survey with no failed approach this stage] failed: none.
- [none: nothing new beyond the survey's printed findings at A0] worked: none.

## Friction
- reuse: [none: the runner's survey only]
- retries: [none: one wait re-run (exit 124, not counted)]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts at A0]

## Technique use
- [none: no card or probe used at A0; the survey only]

## Lesson use
- [none: no shared lesson read at A0]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
