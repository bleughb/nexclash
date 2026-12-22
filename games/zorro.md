# Zorro (48K, U.S. Gold 1986 flip-screen platform adventure)

## Next session
Stage: A0 done, A1 open. Inputs: Zorro (1986)(U.S. Gold).z80 (file to process; 116/146 proof), zorro.rzx (snapshot from it, starts at the loader prompt). Start with: dis 0xF2D2-0xF31F and 0xF596 (the object-list plotter), then the open call 0xE9A0 -> 0xF2D2.

## Snapshot and start (0b)
48K; PC 0x0039, IM 1, DI, I = 0x3F, border 7, SP 0x6366 (recording's snapshot: a loader snapshot, BASIC running). Plain .nex: tail at 0x5B00; simulated boot OK.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: build from a state taken after the USR target (run the loader in the toolkit with the recording's keys); not done at A0.
Start keys (read from the recording's port reads, not run by hand): 3 at frame 103, ENTER at 239 and 258, then Kempston RIGHT / UP / LEFT in play.
- Recording proof: 116/146 chunks of Zorro (1986)(U.S. Gold).z80 in the recording's start RAM (79%; needs 64): proved, the recording holds the file to process
- Snapshot code: 0xEC02-0xEC03 is an instruction operand the game stores itself (LD (0xEC02),HL at 0xEBFE): runtime state, keep

## Suitability and coverage (stage 0)
Moving figures: yes (preview shows Zorro and several enemies). GATE: CHECK - 1 CALL site never reached in code that ran (the open call below). 2 screen writers/callers never ran.
- Open call 59808 -> 62162 (0xE9A0 -> 0xF2D2): none. role unknown (read the code), 378655 pixel / 0 attribute bytes; machine search: 808115 frames explored from 8 start(s) (the snapshot; zorro.rzx frame 13495; zorro.rzx frame 13498; zorro.rzx frame 14695; zorro.rzx frame 14698; zorro.rzx frame 14970; zorro.rzx frame 14973; zorro.rzx frame 14999); nearest code run: 11 bytes away at 59819 (0xE9AB); prompts answered: 3. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF2D2 walks an object list at 0x637E (IX, 13 entries, 10 bytes each: +0 x, +1 y, +4 type/frame below 55) and calls 0xF596: the figure plotter (71% of pixel bytes, 96 bytes a call); called from 0xD1CD, 0xD1F0, 0xDC8C, 0xDE1B, 0xDFEA and 0xE9A0 (never run).
- observed: 0xED18 is a shifted plotter (E below 24 selects the graphic), 0xF618 sets attributes for the same list (IX+1/+4, copies previous position to +2/+3, +5: erase/redraw by previous position).
- observed: pace frame-wait, IM 1, 8,691 interrupts in 16,619 frames; no R reads; self-modified operand at 0xEC02 only.
- inferred: list entry of the player is one of the 13 records; figures carry an attribute pass (0xF618), so the scenery-ink look can be replaced by a fixed colour; clash NONE (0.2%).
- unknown: which record is the player; what 0xE9A0 draws; how 0xF596 erases.

## Patch plan (STANDARD 4-5)
- Routine: not yet (stage 1); leads are under Observations.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no (survey: 3 figure plotters measured, none draws scenery through; default solid stands)
- Player colour: not yet (stage 1)
- Player figure: not told: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1).

## Lessons
- [none: stage A0 only, nothing failed] failed: none
- [none: stage A0 only] worked: none

## Friction
- reuse: [none: survey only]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: no missing command]
- scratch: [none: scratch kept outside the repository]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
