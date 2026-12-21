# Terramex (128K, flick-screen arcade adventure with an explorer team)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: terramex.z80 sha256 03499608235f, terramex.rzx sha256 cbe8563ad21d, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 24415 (0x5F5F); IM 2, DI, I = 0x8E; up to 28 bytes below the interrupted SP; border 0. Plain: terramex.nex: tail at 0x5C8E (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (142 bytes the game reads there, first 0x5B04); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: the explorer and creatures move over coloured scenery in the 256x128 play area; pixel memory redrawn through 99% of the analysed seconds). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 51148 frames; survey/open_calls.json lists no open site)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer at 0xE000-0xEFFF (256x128 play area, 4096 bytes) copied to the screen by 0x9BEB (93% of pixel bytes, 75% by block copy; called from 0x9BCE and 0x9BD5); back-buffer writers 0x9C7E and 0x9D48 (about 2.9M and 2.4M bytes into 0xE000-0xEFFF) and 0x99A4 (room build, 4096 bytes a call, 36 calls from 0x9911); 0x9DF8 masked/OR plotter (from 0x9DED and 0x9BC7) reading tile data 0x8400-0x883F and two code maps 0xE2C0-0xE57F / 0xE7C0-0xEB7F; HUD panel plotters 0x9EBD / 0x9EE3 (y 136-183, inventory icons); 0xC37F full-screen draw (title/loading screens, bank code at 0xC000). Pacing: IM 2 (I=0x8E, vector 0x8EFF -> 0x5F5F -> 0x9491), 15000 interrupts in 15001 frames; the ISR pages 7FFD (banks 0, 1, 4, 6 at 0xC000) and plays music. Screen bank 5 only. LD A,R at 0x91FB (random, AND n follows) and 0x93A6. 25 self-modified instruction bytes at 0x5FE6-0x5FEE written by 0xC0DB. Clash CLEAR (2.2% of frames, worst 32 cells).
- inferred: figures are composed into the back buffer (0x9C7E / 0x9D48 lead) and the play-area colours are per-cell attributes the copier does not touch; hooks must name banks for any site at 0xC000+.
- unknown: which of 0x9C7E / 0x9D48 draws the explorer and creatures vs scenery; figure colour source; whether the game reads figure pixels back from 0xE000 (collision). Snapshot code: not yet (stage 0) compared beyond the A0 check's clean-dump step.

## Patch plan (STANDARD 4-5)
- Routine 0x9BEB: screen copier. Evidence: not yet (stage A1)
- Chosen: not yet (stage A1). Rejected: not yet (stage A1).
- Blitter evaluation: not yet (stage A1) (docs/DDMA.md).

## Open
Toolkit: the A0 survey crashes on 128K recordings in survey.tile_layer_maps (slice of the paging Memory); fix belongs in a toolkit PR.

## Lessons
- [deferred Open: reconsider when the 128K survey slice fix lands in a toolkit PR] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (slice of SkoolKit's paging Memory through simrun.W, TypeError), about 15 minutes lost, not counted; rerun with a slice-capable Memory outside the checkout passed. Warning sign: any 128K snapshot.
- [none: intake only, nothing new worked] worked: none

## Friction
- reuse: [none: intake only]
- retries: [none: the survey crash was not counted as an attempt]
- environment: [local: 128K survey crash worked around outside the checkout] a preload that gives SkoolKit's paging Memory a slice path, no toolkit file changed.
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
