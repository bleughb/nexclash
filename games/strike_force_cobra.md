# strike_force_cobra (48K, isometric commando rescue through rooms, four soldiers)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: strike_force_cobra.z80 sha256 e5db5819c10d, strike_force_cobra.rzx sha256 d69cfde63d9c, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 14 bytes below the interrupted SP; border 2. Plain: strike_force_cobra.nex: tail at 0x8F89 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (127 bytes the game reads there, first 0x5B01); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): stack in the printer buffer (0x5B00 strategy unavailable). Handled by: stack stays in the printer buffer (keep 0x5B00-0x5BFF; no hook strategy there); hooks page slot 0 only with DI (IM 1)
- Recording proof: 152/157 chunks of Strike Force Cobra (1986)(Piranha).z80 in the recording's start RAM (97%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes: the player's soldier and others walk the isometric rooms (preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls. Little colour clash (0.1% of frames): the smoothness route counts as well as sprites.
- Coverage: first 15000 of 123201 recording frames surveyed (the rest not analysed); COVERAGE lists 69 screen writers/callers never run.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: jump table 0xF700-0xF729 fronts the draw and input code. 0xF703 -> 0xF844 is the figure plotter (OR, stream read through SP), 4204 calls, 91% of pixel bytes; callers seen 0x9025 and 0xB4DA. 0xF706 -> 0xF7DB is a second SP-fed plotter; callers 0x8FAB, 0xB4BF. Other entries: 0xF709 -> 0xF7C8 (table lookup), 0xF70F -> 0xF94B (11+ callers), 0xF71B -> 0xF911 (controls), 0xF71E -> 0xF758 (screen address from x, y). Variables at 0xDE00 up (0xDED2 x, 0xDED4 y, 0xDED8).
- observed: 0x64B6 is the proportional TEXT printer of the team-select and biography screens (1682 calls, none after play starts), not a figure.
- observed: pacing: interrupts mostly off (729 accepted in 15001 frames, the menus); no HALT pacing in play; LD A,R at 0xBEA9/0xBEB4 is the random source; 96 self-modified instruction bytes, writer 0x8381 among them (0x61B9 up).
- observed: keys tested in the simulator from the recording's start snapshot (it sits on the team-select screen): the recording's first keys (Kempston FIRE/RIGHT picking four soldiers, FIRE on ATTACK by frame 729) reach a room by frame 820. `- Pace start:` schedule: 239:K:FIRE; 277-282:K:RIGHT; 297:K:FIRE; 325-328:K:RIGHT; 345:K:FIRE; 379-382:K:RIGHT; 405:K:FIRE; 433-434:K:RIGHT; 449:K:FIRE; 481-484:K:RIGHT; 501:K:FIRE; 529-532:K:RIGHT; 555:K:FIRE; 593-596:K:RIGHT; 614:K:FIRE; 641-644:K:RIGHT; 651-656:K:RIGHT; 663-668:K:RIGHT; 675-682:K:RIGHT; 695-698:K:RIGHT; 729:K:FIRE
- observed: in play the recording uses Kempston directions plus keys Q, C, X, Z and 2.
- observed: the recording's start RAM differs from the file to process only in system variables, BASIC stack 0x609B-0x60AE, leftover data 0x6186-0x61A6 (below the entry code at 0x61A7) and 0xFF00-0xFFFF: no patched instruction seen.
- inferred: figures are drawn straight to the display (no back buffer: the survey's back_buffer fact rests on 0xDEC0-0xDEFF reads, which are variables and work bytes); 1-4 select the soldier.
- unknown: how scenery is restored under a moving figure; the main loop address (`- Pace pass:`); what 0xF7DB draws; whether 0xF709/0xF70F write figure pixels; whether game logic reads screen pixels.

## Patch plan (STANDARD 4-5)
- Routine 0xF703: figure plotter. Evidence: 0xF844 sets x/y and clip then streams bytes through SP (survey role: OR plotter, POP then LD (HL),A)
- Routine 0x8DE7: screen copier. Evidence: 0x8DE7 block copy of 768 attribute bytes (survey writers table)
- Chosen: not yet (stage 1)
- See-through effect: no: the survey's candidate at 0x64E3 (routine 0x64B6) is the text font, not a figure; whether room figures are masked or plain OR is for A1 to check.
- Player colour: dark white
- Player figure: not told: the soldier walking the room (one of four chosen); frame and box not taken
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [local: the see-through candidate named a text printer, game specific] failed: survey line `See-through effect: yes` points at 0x64B6, which is the menu text printer (calls stop when play starts)
- [doc docs/stages/A0.md §Steps] worked: nexclash.rzx.start_keys then a simulator run reaches play from a team-select start state

## Friction
- reuse: [none: nothing at survey]
- retries: [none: nothing at survey]
- environment: [none: nothing at survey]
- hand-rolled: [none: nothing at survey]
- scratch: [none: nothing at survey]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
