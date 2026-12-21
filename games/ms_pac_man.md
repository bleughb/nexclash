# Ms. Pac-Man (128K, maze chase arcade port, Atarisoft)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: ms_pac_man.z80 sha256 8fff4b5ff51c, ms_pac_man.rzx sha256 c08287373038, 16519 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 56940 (0xDE6C); IM 1, DI, I = 0x3F; up to 48 bytes below the interrupted SP; border 0. Plain: ms_pac_man.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes (survey: pixel memory redrawn through 92% of the frames analysed; figure plotters 0xBC79/0xBC41/0xBC3B). GATE: CHECK - 2 CALL sites to screen writers never reached by the person's recording; 1 reached by the machine search (aim.rzx), 1 open below. The recording is a person's play (33812 frames, first 15000 surveyed).
- Open call 47084 -> 46992 (0xB7EC -> 0xB790): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 184320 pixel / 22080 attribute bytes; machine search: 1001674 frames explored from 5 start(s) (the snapshot; ms_pac_man.rzx frame 13398; ms_pac_man.rzx frame 14598; ms_pac_man.rzx frame 14873; ms_pac_man.rzx frame 14999); nearest code run: 4 bytes away at 47088 (0xB7F0); prompts answered: 23. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xBC79 figure plotter (masked/OR, 64300 calls, 566036 pixel bytes, called from the ISR path) calling 0xBC41 (OR plotter, 1 byte per call) and 0xBC3B; 0xDE58 attribute writer (6 callers, attributes only); 0xC67F cell/glyph printer (7 pixel bytes a call, 2 callers); 0xB790 main loop / block copy of 12288 bytes to the screen (full-screen redraw). Drawing is direct to screen bank 5 (7FFD bit 3 never set, no banks paged at 0xC000, paging locked). IM 1, DI, I=0x3F; 12561 interrupts in 15001 frames. LD A,R ran at 0xBAC7, 0xBACF, 0xBADC, 0xBAE9, 0xBAF2 (random numbers); LD R,A nowhere. Stack unwinding loop at 0xB806 (return addresses dropped: hooks inside must jump in and out). Clash CLEAR (19.2% of frames). Clean-dump compare: no difference reported by the check.
- inferred: The R reads are used as a random source (not measured against logic); the 0xB790 block copy is a screen clear/refresh between screens, not a per-frame back buffer.
- unknown: Calls at 0xB7E5/0xB7EC and 15 unreached screen writers (caller sites of 0xB790 and attribute names near 0xDD03-0xDD15) not run by the recording or the machine search; frames beyond 15000 of the recording; whether any code self-modifies (not measured).

## Patch plan (STANDARD 4-5)
- Routine 0xBC79: figure plotter. Evidence: 0xBC79 survey role signature masked/OR plotter, writes 36% of pixel bytes; the store is at 0xBC52 (x650414 writes) and 0xBC45 reads the screen byte first.
- Routine 0xDE58: attribute writer. Evidence: 0xDE6B store (x195181) writes attribute bytes only.
- Routine 0xB790: screen copier / main loop. Evidence: 0xB7D1 (x158240 block-copy writes) into the screen.
- Chosen: not yet (stage A1). Rejected: not yet (stage A1).
- Blitter evaluation: not yet (stage A1) (docs/DDMA.md).

## Lessons
- [none: no approach failed in this stage] failed: the survey, machine search and notes all ran once without retry.
- [none: nothing new worked beyond the standard flow] worked: the standard survey plus machine aim ran through; the recording was a person's first 15000 frames.

## Friction
- reuse: [none: no earlier work reused beyond the toolkit commands]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts written]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read beyond the survey list]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
