# City Connection (48K, side-view car game, paint every road of the city)

## Next session
Stage: A0 (survey and suitability) done; A1 (the design) is open. Inputs: City Connection (1988)(Lemos, Manuel)(PT)(en).z80 sha256 71362e46cc5e; a person's recording of course 1 (18798 frames, London to China, proved 159 of 163 chunks). Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 64812 (0xFD2C); IM 1, DI, I = 0x3F; SP 0xBFF8; border 5; single load.
- Start keys (tested in the simulator from the clean file): SPACE three times (menu highlight to KEYBOARD), ENTER, ENTER (first trail), 1 (one player).
- Controls: O left, P right, Z and M have an effect in play (jump and throw oil expected; function of each not proven). Read by pressing keys in the simulator, not from the recording.
- Gameplay reached: yes, the whole of course 1 in the recording.
- Recording proof: 159/163 chunks of City Connection (1988)(Lemos, Manuel)(PT)(en).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes. The car, police cars, cats and pickups over scrolling city scenery (preview frames).
- GATE: CHECK (1 CALL site not reached). Clash: clear (18.4% of frames).
- Open call 31549 -> 33024 (0x7B3D -> 0x8100): none. the survey reads screen copier from a code signature (read the code), 13728000 pixel / 0 attribute bytes; machine search: 722083 frames explored from 5 start(s); nearest code run: 126 bytes away at 31423 (0x7ABF); prompts answered: 168. Disposition: not yet (stage B1)
- Machine-played calls: 0 (a person's recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x8100 copies the back buffer (0x8000-0x81FF area) to the screen, 99% of pixel bytes; 0x86FD copies attributes; 0x7C99 draws a whole view once; 0x8D07 and 0x96D7 and the interrupt handler compose into 0x8000-0x813F. 96 instruction bytes written during play (44 opcode): check patch sites. LD A,R used as a random number at 0x9636, 0x9D25, 0xA1A3, 0xA40B, 0xA7CD: keep R. Printer buffer 0x5B00-0x5BFF is read before written: keep_printer_buffer. Pace: frame wait; 15730 interrupts in 18799 frames. 48K, no paging.
- observed: kb code match for the attribute copier 0x86FD (army_moves and other games' screen copiers, similarity 1.00): read games/army_moves.md before design.
- inferred: figures are drawn into the back buffer before the copy, so sprites need the composing routines, not the copier.
- unknown: the figure plotter addresses (read the writers of 0x8000-0x81FF), how the painted road state is kept, what Z and M do.

## Patch plan (STANDARD 4-5)
- Routine lines: not yet (stage 1)
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: the survey measured 2 figure plotters, none draws scenery through its figures; the default (solid) stands
- Player colour: dark white
- Player figure: frame 2349, 115,88-139,103: the car that faces the way O and P steer and drives along the roads
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [none: no approach failed this stage] failed: none
- [local: keys found by pressing each key from a saved state] worked: comparing each key against an idle run from the same saved state showed which keys the play reads (O, P, Z, M).

## Friction
- reuse: [none: toolkit survey and machine player used as they are]
- retries: [none: no counted attempt lost in this stage]
- environment: [none: no network or harness workaround needed]
- hand-rolled: [none: key meanings found by a short scratch script around nexclash.machine]
- scratch: [none: scratch key-press scripts dropped, not needed again]

## Technique use
- [none: stage 0 used no technique card or probe]

## Lesson use
- [none: no shared lesson card was read beyond the stage page's list]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
