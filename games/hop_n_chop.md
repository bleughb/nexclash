# rec_snapshot_48k (48K, single-screen platform collector by Redwood Software)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot_48k.z80 sha256 f40a6ed459e9, rec.rzx sha256 40ebf3e606e9, 8293 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1). Run snapshot is run/rec_snapshot_48k.z80 (48K, at the menu). The only human recording in the game folder starts from a +3 snapshot, which the toolkit cannot replay; the recording used is machine-played (kept local). Read F8DD calls by their HL load.

## Snapshot and start (0b)
48K; PC 58389 (0xE415); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: rec_snapshot_48k.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 154/202 chunks of Hop 'n' Chop v1 (1995)(Redwood Designs)(48K-128K).tzx in the recording's start RAM (76%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 4 CALL site(s) to the routines in code that ran were never reached (open calls below; a report, not a stop). Seen on screen: the player (white round-headed figure, starts in front of the house door), a white bird, a green creature, a yellow bouncing ball, thrown/chop effects and message bubbles, over coloured scenery.
- Open call 43383 -> 63709 (0xA977 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 4 bytes away at 43379 (0xA973); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 48033 -> 63709 (0xBBA1 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 48039 (0xBBA7); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 50167 -> 63709 (0xC3F7 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 6 bytes away at 50161 (0xC3F1); prompts answered: 22. Disposition: not yet (stage B1)
- Open call 54674 -> 63709 (0xD592 -> 0xF8DD): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 502915 pixel / 45486 attribute bytes; machine search: 1003456 frames explored from 10 start(s) (the snapshot; rec.rzx frame 5351; rec.rzx frame 5626; rec.rzx frame 5663; rec.rzx frame 5698; rec.rzx frame 5699; rec.rzx frame 5938; rec.rzx frame 5973; rec.rzx frame 5974; rec.rzx frame 5999); nearest code run: 9 bytes away at 54683 (0xD59B); prompts answered: 22. Disposition: not yet (stage B1)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF8DD is not a plotter: it is a call-through trampoline (LD BC,0xF8E3; PUSH BC; PUSH HL; RET), used as LD HL,routine / CALL 0xF8DD / LD (0x5C76),HL (compiled-language style, e.g. 0xA968-0xA986, 0xD3A4). Read the HL load, not the CALL, to see what is drawn; the survey's 0xF8DD row is that blur.
- observed: 0xE700: masked figure plotter, 24x24: copies a UDG graphic from (0x5C7B) to scratch 0xE34E, shifts it (RRA loop, count from ROM 0x22AA pixel address), then 0xE750 blits 24 rows x 4 bytes to the SCREEN with data IX+0 and mask IX+96. HL=0xE700 is loaded at 0x885E 0xA96A 0xAEC8 0xD3A4; 0xA970 is the busiest caller (bottom band y 104-127).
- observed: 0xE931: second masked figure plotter, 16x16 (2 char rows, mask IX+16, blit loop to 0xE9A7, store at 0xE99B); HL=0xE931 loaded at 0xCB09.
- observed: 0xE783 copies 4096 bytes to 0x9500 and 0xE78D copies 0x9500 back to 0x4000 (top two thirds restore); HL=0xE78D loaded at 0xB240. 0xE7EE copies 0x280 bytes 0xE44E to attributes 0x5800 (0xB249); 0xE7E0 area saves them.
- observed: 0xE79A: keyboard reader: half rows P/O, A, Q, then 0x7E (CAPS-V and SPACE-B) as fire; result bits 0-4; HL=0xE79A loaded at 0xB4EB.
- observed: Start keys (simulator, from the run's snapshot, which is at the instructions menu): SPACE at 'PRESS SPACE TO PLAY GAME', then after the title 'PUSH FIRE TO START' SPACE (also ENTER Q A Z M 0; Kempston fire did not start). In play: O left, P right, A moved the player up, Z/X/SPACE use one of the x99 counter.
- observed: Pacing: IM 1, 8221 interrupts accepted in 8293 frames, 2 handlers not returned before the next; snapshot taken with DI. 7FFD is written by OUT (C),L at 0x9549 and 0x9555 (seen in the handler trace) although the run is 48K.
- inferred: The player is the figure drawn through HL=0xE700 from 0xA96A (it moves with O/P and sits on the floor where that caller draws).
- inferred: Figures are drawn straight on the screen and erased by restoring the 0x9500 copy, so there is no separate scratch for clean scenery to build.
- unknown: Which caller draws the bird, the green creature and the ball; how often 0x9500 is restored per update; whether figure pixels are read back for hits.
- unknown: Self-modified code at 0x952F-0x9543 (written by 0xE789): it is inside the 0x9500 copy area, so the survey's 'self-modifying' rows are that data, to confirm at A1.
- unknown: The 4 open calls (machine search did not reach them).

## Patch plan (STANDARD 4-5)
not yet (stage 1)

## Lessons
- [none: no approach failed this stage] failed: none
- [none: nothing new at intake] worked: none

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
