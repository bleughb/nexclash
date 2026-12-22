# zombie_calavera_prologue (48K, Churrera flick-screen platformer, zombie collects crosses)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: zombie_calavera_prologue.szx sha256 76e00b2c6d68, zombie_calavera_prologue.rzx sha256 6e5475d2def6, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 59658 (0xE90A); IM 1, DI, I = 0x3F; up to 0 bytes below the interrupted SP; border 0. Plain: zombie_calavera_prologue.nex: FAILED: 48K block is too short (19223 bytes); simulated boot: not run. The user tests it on the Next with the stage-1 question.
- Recording proof: 110/133 chunks of Zombie Calavera Prologue (2010)(Ubhres Productions)(ES)(en).tzx in the recording's start RAM (83%; needs 64): proved, the recording holds the file to process
- Pace start: 1 then SPACE then SPACE then SPACE
- Pace keys: P,Q
- Pace pass: 0xDFBC
- Start keys tested (toolkit simulator, screens seen): title menu `1` (keyboard), SPACE through the intro, then P right (player moves), Q with it in the dry run; the recording uses SPACE, O, P, Q.
- Snapshot format: the recording's start state is SZX (MFCE block warning); the plain conversion fails on it ("48K block is too short"): convert to .z80 with SkoolKit before A1/B1 (known toolkit fault, ROM path check reads .szx as .z80).

## Suitability and coverage (stage 0)
Moving figures: yes (player, winged skeleton enemies, spider; 4 seen at once on the first screen). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none.
Clash: none measured (0.2% of frames): black silhouettes on blue paper; gain is colour and smoothness (the smoothness route applies too).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: BASIC loader is named CHURRERALOADER (Mojon Twins' engine). Every screen write of play is 0xE05B (cell compositor), called 8 ways from 0xDFBC (dirty bitmap 0xCD19-0xCD78, one bit per cell; 0xCD79 upwards holds per-cell records); 0xDFBC is called only from 0xDFAF, which has 5 CALL sites (0x91D8, 0x9360, 0xB89F, 0xBE1B, 0xC257).
- observed: IM 1 with interrupts off throughout: no frame sync, no interrupt accepted in 15,001 frames; dry run 225 passes of 0xDFBC in 600 frames (about 2.7 frames a pass). Attribute writes come from 0xE05B too; game does not read R.
- observed: compositor sources 0xDF80-0xDFBF, 0x7D00-0x7D7F, 0xECC0-0xED7F; map-like reads 0xD040-0xD37F and 0xD480-0xD77F (writers 0xDCA0, 0xDF67). Self-modified operand at 0xBB43+1 (writer 0xBB3B). Stack 0xF181-0xF1A2.
- observed: recording is 53,148 frames (17 minutes); only the first 15,000 are surveyed. 48K; no paging.
- inferred: the library is z88dk SP1 (8-row draw over a 32-column dirty map); figures are SP1 sprite cells merged with background tiles, so figures must be taken at the sprite layer (move/graphic pointer calls), not at 0xE05B. Player is the small black running man with a hat; up to 3 enemies a screen.
- unknown: sprite structures and the move calls; which 0x6C7A, 0x8EA0, 0x8EB5 screen writers do (never run); free hook memory beyond the first 15,000 frames (candidates 0x623C-0x725C, 0x5B00-0x61F7, not proven).

## Patch plan (STANDARD 4-5)
- Routine not yet (stage 1): figure plotter(s) and screen path to be named at A1; leads are in Observations.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: 1 figure plotter(s) measured, none draws the scenery through its figures; the default (solid) stands (survey line; the plotter is a compositor, so A1 rechecks at the sprite layer).
- Player colour: not yet (stage 1)
- Player figure: frame 2640, 192,64-207,79: black figure that moves with the recorded P/O presses
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [none: the survey ran at the first try with the recording proved] failed: nothing to retry
- [none: standard survey commands only, no new technique] worked: the recorded key presses plus one dry run gave a tested start path

## Friction
- reuse: [none: survey only, nothing built]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no git or harness workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: local screen and key probes, not kept in the repo]

## Technique use
- [none: no card or probe used in the survey stage]

## Lesson use
- [none: no shared lesson applied at survey; the ranked list in survey.md is for A1]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
