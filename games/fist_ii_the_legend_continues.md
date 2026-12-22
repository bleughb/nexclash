# Fist II (128K, scrolling martial-arts fighting and exploration game)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: fist_ii_the_legend_continues.z80 sha256 626d19803f5e, fist_ii_the_legend_continues.rzx sha256 e60ac5b0524d, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 62305 (0xF361); IM 1, DI, I = 0x00; up to 0 bytes below the interrupted SP; border 0. Plain: fist_ii_the_legend_continues.nex: tail at 0x5F16 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (193 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 153/161 chunks of Fist II - The Legend Continues (1986)(Melbourne House).z80 in the recording's start RAM (95%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png: the player fighter, enemy fighters and a panther over scrolling scenery). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls.

- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xC297 is the screen blit of the view: it sets SP from 0xC4F5, calls 0xC33C, 0xC378 (8 lines, stack copy with POP, 3084480 block-copy bytes), 0xC32A (attributes); no CALL or JP names 0xC297 (reached by a table or jump).
- observed: 0xB130 loops 30 times (B=30) calling 0xAEC0 with the column number in A (also 0xC1FE, 0xC23A): composes the view column by column into the buffer at 0xC400-0xC43F and above.
- observed: 0xB626 (from 0xB5C8) draws through 0xBE4F (CALL at 0xB6AE): copies between positions held at 0xB6B4-0xB6B8 and 0xBD49-0xBD4D; 0xBDEF is an LDI copier to the screen; 0xC5F0 a second block copy.
- observed: 0xB1A3 and 0xAEC0 write the buffer the copier reads.
- observed: Interrupts mostly off (1091 accepted in 15001 frames): IM 2, I=0xFC, handler at 0xFFFF of one instruction; the game is not paced by the frame interrupt. LD A,R at 0x6BA8 and 0x6BCB (random).
- observed: 128K machine; no 7FFD bank switch during play (bank 5 shown).
- observed: Start keys: title, ENTER; menu PLAYER OPTIONS / PLAY, CAPS+6 (down), then ENTER starts play (tested in the Python simulator on the file's snapshot: ENTER at frame 60, CAPS+6 at 350, ENTER at 450; 12 frames each, shorter or earlier presses of the down key did not move the menu).
- inferred: Figures are composed into the same column buffer as the scenery (the preview shows them in the cell colour of the window they stand in).
- inferred: Attribute colour windows follow the figures (green and purple boxes), so clash is visible around fighters.
- unknown: which routine draws the figures into the columns and with which graphic table
- unknown: the once-per-pass address for the pace check (no frame wait found)
- unknown: play past the first 15000 of 96570 recording frames

## Patch plan (STANDARD 4-5)
- Routine: not yet (stage 1)
- Chosen: not yet (stage 1)
- See-through effect: not yet (stage 1)
- Player colour: not yet (stage 1)
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [local: a menu quirk of this game only] failed: the first down-key presses did not move the menu cursor; 12-frame holds well after the menu appeared did. Sign: the hand pointer icon still animating.
- [none: survey only] worked: nothing new

## Friction
- reuse: [none: nothing at survey]
- retries: [none: nothing at survey]
- environment: [none: nothing at survey]
- hand-rolled: [none: nothing at survey]
- scratch: [none: nothing at survey]

## Technique use
- [none: survey only, no card or probe used]

## Lesson use
- [none: no shared lesson read beyond the ones the survey prints]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
