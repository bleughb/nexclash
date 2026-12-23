# Frank N Stein Re-booted (48K, single-screen platform game, Colin Stewart 2011)

## Next session
Stage: A0 closes with this check; A1 (the design) is open. Recording: machine-played (level 1, then game over and the title).
Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K (a .tzx tape, loaded by `init`). File to process: the .tzx tape, MD5 a8091543ffc1c3e02a5ff811c3c4dcce. PC 0xFCFC (in RAM); IM 2, DI,
I = 0xFB (vector 0xFBFF -> 0xFCFC); up to 36 bytes below the interrupted SP. The title screen waits: S starts; A keyboard,
B Kempston, C cursor, D Sinclair (tested: S, then Z left, X right, M jump/activate).
- Controls: Z left, X right, M jump

## Suitability and coverage (stage 0)
Moving figures: yes (the player, the snake, the spinning drum and the rolling pair move over the platforms; preview and frame
sheet). GATE: CHECK, 1 CALL site never reached. Colour clash: yes (22.8% of frames; figures take the cells they cross).
- Gameplay reached: yes, level 1 played with score 6, lives lost, game over, title again (rooms seen 1)
- Open call 51028 -> 48857 (0xC754 -> 0xBED9): none. role unknown (read the code), 18432 pixel / 2304 attribute bytes; machine search: 627815 frames explored from 4 start(s); nearest code run: 15 bytes away at 51013 (0xC745); prompts answered: 0. Disposition: not yet (stage B1)
- Machine-played calls: 10 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xE1FA draws the figures (called once, from 0xDF45, for every figure): it reads an object block at (HL) into a work
  area at 0xFEC0 (position, graphic, previous position) and draws with XOR; 2,956 calls, 25,117 pixel bytes.
- observed: 0xE17E writes single pixels (74% of pixel bytes: 125,525 calls of one byte from 0xE059 / 0xE06C, loop 0xE000);
  0xE0C4 writes attributes under it (0xE025 / 0xE02C); 0xBED9 is the whole-screen copy (level start); 0xF0D9 writes
  attributes only.
- observed: IM 2 handler at 0xFCFC (alternate set used, AF' used, up to 36 stack bytes, OUT 0xFE); the survey's pace fact is
  "cpu" (no frame wait found for the main loop).
- inferred: 0xE000 is the figure update loop that XORs a figure out and in pixel by pixel; the object block's table is what
  A1 should hook for sprite positions.
- unknown: the object table's address and figure types; levels 2 and up; which object is which at 0xDF45.

## Patch plan (STANDARD 4-5)
- no A1 yet: smooth steps at most; no clash seen in level 1 (machine recording, later levels not seen) (looked at 4 to 12 moments, 2026-12-23).
- Routine 0xE1FA: figure plotter. Evidence: 0xDF45 CALL 0xE1FA; the survey measured XOR composition there (stage 0 lead)
- Chosen: not yet (stage 1)
- See-through effect: yes: the figures stored at 0xE30C and 0xE314 toggle scenery ink (XOR), an NXC option `Original see-through`; the default build stays solid
- Player colour: dark white
- Player figure: frame 922, 34,16-41,31: the white figure the keys move (it walks and climbs the platforms between sheet frames)
- Figure outline: none: not yet (stage 1)
- Figure mask: none
- Blitter evaluation: not used because stage 0 only

## Lessons
- [none: the first survey reached play with the keys read from the title screen] failed: none this stage
- [local: the title screen of this game prints its controls] worked: the start key and controls given from that screen reached play at once.

## Friction
- reuse: [none: the runner and preview were enough]
- retries: [none: no counted attempt was lost]
- environment: [none: no environment workaround]
- hand-rolled: [none: nothing was done by hand]
- scratch: [none: no scratch script was kept]

## Technique use
- [none: stage 0 only]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
