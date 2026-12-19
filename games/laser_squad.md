# laser_squad (128K, turn-based squad strategy, isometric-style tile map)
## Next session
Stage: A0 done (survey, suitability); B1 open. Inputs: laser_squad.z80 md5 23b44bbc, laser_squad.rzx md5 a55ba851 (15330 frames analysed, first 15000 plus machine aim.rzx), tape md5 b7816966. Start with: stage A1 (not started here).

## Snapshot and start (0b)
128K, PC 0x028E (ROM), IM 1 DI, SP 0x5E33, border 0, 7FFD 0x10 (ROM 1, bank 0). Plain-.nex boot: laser_squad.nex converter default tail (no proven-safe tail location); 128K boot not simulated, owner tests it at stage 1.

## Suitability and coverage (stage 0)
Moving figures: yes (soldiers and shots move square by square on a scrolling tile map; turn-based, so figures are still between moves), but they are tiles of one cell-map renderer, not separate sprites: unclear whether a figure layer can be separated. GATE: CHECK (6 unreached CALL sites, report not a stop). Clash CLEAR 22.9%; no interrupts accepted (interrupts off).
- Open call 32144 -> 24620 (0x7D90 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 15 bytes away at 32159 (0x7D9F). Disposition: not yet (stage B1)
- Open call 33628 -> 24690 (0x835C -> 0x6072): none. the survey guesses plotter (read the code), 299432 pixel / 37429 attribute bytes; nearest code run: 1 bytes away at 33627 (0x835B). Disposition: not yet (stage B1)
- Open call 35156 -> 33868 (0x8954 -> 0x844C): none. the survey guesses plotter (read the code), 64262 pixel / 0 attribute bytes; nearest code run: 11 bytes away at 35167 (0x895F). Disposition: not yet (stage B1)
- Open call 42201 -> 24620 (0xA4D9 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 1 bytes away at 42200 (0xA4D8). Disposition: not yet (stage B1)
- Open call 45229 -> 24620 (0xB0AD -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 27 bytes away at 45256 (0xB0C8). Disposition: not yet (stage B1)
- Open call 45598 -> 24620 (0xB21E -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 196 bytes away at 45402 (0xB15A). Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: cell copier 0x6107 (writes 77% of pixel bytes, reads cell data 0xED00-0xEDBF, 0xE8C0-0xE93F, 0xEC40-0xEC7F) called by 0x60AF (attribute/cell loop, 12 callers); 0x64F7 draws 407136 pixel bytes plus attributes; 0x6072 and 0x602C copy larger blocks; 0x844C draws 64262 bytes. Interrupts off the whole run; pixel memory redrawn 93% of 306 s. Preview shows deploy screen, map views and unit menus in a 3-D-ish tile style.
- inferred: figures are composed into the cell buffer with terrain (XOR yes) then copied; separating soldiers from scenery will need the compositor, not the copier.
- unknown: whether figure cells carry a distinct tile/id range; figure colours (cells are multicoloured); the 7 open call sites; speed headroom with interrupts off.

## Patch plan (STANDARD 4-5)
- Routine: not yet (stage 0)
- Chosen: not yet (stage 0)
- Blitter evaluation: not yet (stage 0)
- Approved: not yet (stage 0)

## Lessons
- [none: survey ran as printed, nothing failed this stage] failed: none
- [none: nothing new beyond the printed steps] worked: none

## Friction
- reuse: [none: no earlier game with a similar cell copier in the kb]
- retries: [none: no attempts lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
