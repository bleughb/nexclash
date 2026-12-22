# Batman: The Caped Crusader, A Fete Worse Than Death (128K, comic-panel adventure)

## Next session
Stage: A0 done, A1 open. Inputs: batman_the_caped_crusader.z80 (the recording's start state), batman_the_caped_crusader.rzx (64808 frames, person), file to process the "A Fete Worse than Death" tape. Start with: dis 0xA65B (the figure plotter, which also writes R) and 0xB57C-0xB58B (the frame's draw order).

## Snapshot and start (0b)
128K, PC 0x93F4 (interrupt handler), IM 2 (I=0xFE, vector via 0xFFFF and 0xFFF4 to 0x93F4), SP 0xFFEE, border 0, 7FFD 0x10 bank 0 at C000. The snapshot is on an interstitial screen before the menu. Plain .nex: tail at 0x5C00, 0x5B00-0x5BFF kept; simulated boot not run (128K).
Start keys (tried in the simulator): 1 takes Keyboard on the menu and play starts: `200-215:1` (dry run pass, 196 passes of 0xB57F in 600 frames).
File to process: the named tape Batman - The Caped Crusader (1988)(Ocean).tap is not among the game's files; used "A Fete Worse than Death" (1988)(Ocean).tap: the part the recording plays (155 of 185 chunks, against 38 of 187 for the other part).
- Recording proof: 155/185 chunks of Batman - The Caped Crusader - A Fete Worse than Death (1988)(Ocean).tap in the recording's start RAM (84%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (Batman, villains, thrown items). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls.
- Decision: suitable
Recording of the file to process: proved by content (155 of 185 chunks).

## Observations (basis; scope: this recording)
- observed: frame draw at 0xB575-0xB58B: CALL 0xB3E3, a delay loop (LD B,0; DJNZ) at 0xB578, CALL 0xA21F (copier, LDI runs, buffer 0x8000-0x8DFF to screen), CALL 0xA639, 0xA874, 0xA42B, 0xB430, 0xA820. So figures are drawn to the screen after the copy.
- observed: 0xA639 calls 0xA65B for up to three figure slots (table pages 0x90; slot selectors L=68, 73, 78); 0xA65B writes R (LD R,A at 0xA66C) from the figure record and branches (0xA763). 0xA874 (OR plotter, 4 rows, SP 0xE22E) and 0xA4CB (OR plotter, SP 0x8000, 8 rows) are small plotters.
- observed: the game reads LD A,R and tests its sign at 0x9D78-0x9DAE, 0xA5E4, 0xA6CF, 0xA7A5 and writes R at six sites: R carries a flag. 96 instruction bytes are rewritten during play (0x8033 up, by 0xA2B7 and 0xB11A). Printer buffer read before written. No 7FFD paging write after start. Untouched in the first 15000 frames: 0x5FE8-0x687F, 0x6B10-0x7208, 0x7389-0x78F5.
- observed: figures show 2-3 inks of the scenery cells (the survey's colour measure).
- inferred: 0xA65B is the plotter for the player and villains, one hook point for all large figures; which slot is Batman is not told.
- unknown: what 0xA874 and 0xA4CB draw (items, effects); the R flag meaning; later rooms beyond the 15000 frames surveyed.

## Patch plan (STANDARD 4-5)
- Routine 0xA21F: screen copier. Evidence: 0xA22D first LDI store of a long run into the screen.
- Routine 0xA65B: figure plotter. Evidence: 0xA6DB LD (HL),A in the unrolled masked run fed by POP.
- Chosen: not yet (stage 0). Rejected: not yet (stage 0).
- Pace start: 200-215:1
- Pace pass: 0xB57F
- See-through effect: yes: the figures stored at 0xA6E1-0xA745 (routine 0xA65B) show in the scenery's inks (attribute). kept as an NXC option (`Original see-through`, off on every menu); the default build stays solid
- Player colour: not yet (stage 0)
- Player figure: not told: stage 0, the player slot of 0xA639 is not yet identified
- Figure outline: not yet (stage 0)
- Figure mask: not yet (stage 0)
- Blitter evaluation: not used because not yet evaluated at stage 0 (docs/DDMA.md).

## Lessons
- [none: no approach failed at this stage] failed: nothing tried failed
- [local: which tape of this two-part game the recording plays, nothing general] worked: proving each part's tape against the recording chose the file to process.

## Friction
- reuse: [none: survey, dis, refs and dryrun as shipped were enough]
- retries: [none: no counted attempt lost at this stage]
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing missing from the toolkit for this stage]
- scratch: [none: screen rendering scripts outside the checkout, dropped]

## Technique use
- [none: survey and disassembly only at stage 0, no card applied]

## Lesson use
- [none: no shared lesson read at this stage beyond the runner page list]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
