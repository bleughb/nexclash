# Rebelstar - 1 Player (48K, turn-based squad combat, tile map)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: Rebelstar - 1 Player (1986)(Firebird).z80 sha256 8d69b76d3423, no recording (the machine played), 6001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 7997 (0x1F3D); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: Rebelstar - 1 Player (1986)(Firebird).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: A1 starts the build from the USR 24900 round entry reached by running the loader (BASIC line 5 calls it every round, then GO TO 5); the survey and machine play start from this snapshot and reach the game (preview shows it).

## Suitability and coverage (stage 0)
Moving figures: likely (survey: pixel memory redrawn in 73% of the seconds analysed). GATE: CHECK, 2 open CALL sites (both to the rectangle filler 30102, a full-screen clear that ran once). Gameplay reached: yes, the preview shows the map view with units, the info panel and the unit screens (MAP/OBJECT/UNIT menu, an info panel with morale, stamina, action points, a fire-mode view).
- Open call 30047 -> 30102 (0x755F -> 0x7596): none. the survey reads rectangle filler from a code signature (read the code), 6144 pixel / 768 attribute bytes; machine search: 1000990 frames explored from 5 start(s) (the snapshot; machine.rzx frame 4046; machine.rzx frame 5246; machine.rzx frame 5521; machine.rzx frame 5999); nearest code run: 2 bytes away at 30045 (0x755D); prompts answered: 149. Disposition: not yet (stage B1)
- Open call 30078 -> 30102 (0x757E -> 0x7596): none. the survey reads rectangle filler from a code signature (read the code), 6144 pixel / 768 attribute bytes; machine search: 1000990 frames explored from 5 start(s) (the snapshot; machine.rzx frame 4046; machine.rzx frame 5246; machine.rzx frame 5521; machine.rzx frame 5999); nearest code run: 1 bytes away at 30077 (0x757D); prompts answered: 149. Disposition: not yet (stage B1)
- Machine-played calls: 21 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Gameplay reached: yes, the preview shows the map view with units, the info panel and unit screens (not a title screen).
- Decision: suitable (no recording: the owner said there would be none; the machine played 6001 frames, 29 rooms seen)

## Observations (basis; scope: this recording)
- observed: 33522 (0x82F2) is the one character printer: it takes the cell from (0x82BC) and the character in A, reads the font pointer at 0x5C36, writes 8 pixel bytes (the survey: 99% of pixel bytes) and one attribute. 33782 (0x83F6) draws a 16x16 tile as four 33522 calls in a 2x2 order (its call sites 0x8407/0x8410 ran 20024 times each in 6001 frames); 33648 (0x8370) draws the frame border with it. Rendering is a cell copier, no back buffer, no XOR, clash 0.0%. Interrupts are mostly off (313 accepted in 6001 frames), so the game's own code time sets its speed.
- observed: a delay routine at 34183 (0x8587): PUSH BC, LD B,255, DJNZ, POP BC, RET (no other state touched); 44 CALL sites to it (refs), many in runs of four (0x9178..0x9181, 0x921D..0x9226, 0x9396..0x939F and the like) and one at 0x6267..0x6270.
- observed: LD A,R at 31310 (0x7A4E) and 31316 (0x7A54), inside a random-number routine at 0x7A47 that also adds in the FRAMES bytes (0x5C78) and a byte from a table: the game reads R, so any change to the R count (removing delay loops, hooks) changes random outcomes; faster-computer-turns needs the R advance kept. LD R,A: no site.
- observed: the machine found keys N, C, Z move the cursor; I, J, 0 and others change screens; the code reads all eight keyboard half-rows.
- inferred: units sit inside a map array and the view is redrawn tile by tile around the cursor after each step (consistent with the tile drawer counts; not measured). The computer turn is the phase with no key reads and the long redraw/delay time: not measured, no recording and no phase split yet (A1/B2 job; a person-played turn is needed to be sure).
- unknown: the computer turn was not reached by the machine as far as can be told from the preview; which of the 21 machine-played calls are figure paths; the pace-pass address; whether the sound routine keeps its pitch under a hook.

## Patch plan (STANDARD 4-5)
- Routine 0x82F2: character printer (cell copier, doubles as the tile drawer's unit via 0x83F6). Evidence: 0x8319 and 0x832C are the pixel and attribute stores the survey counts. Design not yet (stage A1).
- Chosen: not yet (stage A1). Rejected: not yet (stage A1).
- Blitter evaluation: not yet (stage A1).

## Lessons
- [none: nothing failed at A0: the machine reached gameplay on the first attempt, no key was needed from the owner] failed: none.
- [none: no new technique this stage] worked: none.

## Friction
- reuse: [none: no known engine fits; the tile drawer and char printer shape is like other cell-copier games but each keeps its own engine]
- retries: [none: no attempts lost; one counted attempt]
- environment: [none: the machine record and survey took about 10 minutes, then the check ran past the 600 s tool limit and was moved to the background]
- hand-rolled: [none: runner dis and refs only]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: the shared lesson list was shown but none was used at A0]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
