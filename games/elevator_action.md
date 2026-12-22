# Elevator Action (48K-128K release, agent and enemies on coloured floors)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: elevator_action.z80 sha256 1bd7a32a79ac, elevator_action.rzx sha256 1cb7b0678a3e, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 56 (0x0038); IM 1, DI, I = 0x00; up to 20 bytes below the interrupted SP; border 0. Plain: elevator_action.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 124/126 chunks of Elevator Action (1987)(Quicksilva)(48K-128K)[a].tap in the recording's start RAM (98%; needs 63): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png: the agent, hatted enemies, lifts and shots, redraw through 97% of 300 s). Clash: SLIGHT by the survey's measure (0.6% of frames, worst 352 cells), but the figures take the stripe inks of the background (preview.png), so a colour gain is visible.
GATE: OK - every CALL site to the top plot routines in code that ran was reached (first 15,000 of 92,832 recorded frames only). No open calls. 7 screen writers or callers never ran.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x6740-0x77FF (and 0x7840-0x7AFF) copied to the screen by 0xB07D (LDI runs, 97% of the pixel bytes, 64 CALL sites, all reached). 0xD7C4 and 0xD81D are whole-screen copiers.
- observed: buffer writers: the routine the survey names 0xC7E3 (run under 0xD3DD, 0xACFF) and 0xB3A6; 0xC7E3 is an address inside a routine as disassembled, so read its entry before naming it. 0x9D45 prints score text.
- observed: time: IM 2, I=0xFE, handler at 0xFDFD (IM 1 in ROM before it); frame-wait pacing (survey); 96 bytes of self-modifying code (opcodes planted at 0x9423-0x9435 among them).
- observed: 128K machine; screen always bank 5; no 7FFD bank change at 0xC000 during play.
- observed: start key (simulator, from the recording's start snapshot): 0 runs 0xC7E3 and 0xB07D; SPACE and ENTER do not.
- observed: File to process is the 48K-128K release ([a].tap), not the list's 128K snapshot: the recording runs that release (its executed code matches the tape block, 0 differing bytes; 26 executed addresses lie outside the block). Against the 128K snapshot 11,729 code bytes differ (another edition). No cheat seen.
- inferred: player = the agent (the light figure that is in every picture); enemies are the hatted figures, up to about 3 at once in the preview.
- unknown: which routine draws the figures into the buffer (the composers are not located); rounds beyond the first 15,000 frames.

## Patch plan (STANDARD 4-5)
- Routine lines: not yet (stage 1); leads under Observations.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: not yet (stage 1)
- Player colour: not yet (stage 1)
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1) (docs/DDMA.md).

## Lessons
- [local: nothing new was tried at this survey-only stage] worked: the A0 survey ran on the recording as the stage page says.
- [local: no approach failed during this survey-only stage] failed: none.

## Friction
- reuse: [none: toolkit commands only]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: nothing kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
