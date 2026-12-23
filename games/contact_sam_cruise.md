# Contact Sam Cruise (48K, side-view detective game in a street, cell engine)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: Contact Sam Cruise (1986)(Microsphere).z80 sha256 2106e714d12a, rec.rzx sha256 c039f2f31f6c (a person's, 67735 frames; A0 surveyed the first 15000 plus the machine's aim run). Start with: `python tools/runner.py -d FOLDER next` (stage A1); the figure composer 0xE721-0xE7DA and the figure list at 0x7F00 are the first reading.

## Snapshot and start (0b)
48K; PC 31046 (0x7946); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 1. Plain: Contact Sam Cruise (1986)(Microsphere).nex: tail at 0x5C7B (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (69 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 115/165 chunks of Contact Sam Cruise (1986)(Microsphere).z80 in the recording's start RAM (70%; needs 64): proved, the recording holds the file to process
- Start keys (simulator, from the snapshot): the game types a story at about 4 steps a second; a key at frame 200 moves on, the street demo follows with "PRESS A KEY TO PLAY"; a key then (frame 1300) starts the case story, and play begins by itself near frame 2550 (`200-205:N; 1300-1305:N`; holding O or P after that scrolls the view). No key skips the second story.
- Controls (read from 0xEAB2 and the table at 0xC300, and the recording's key codes at 0xEAF3): Q up, A down, O left, P right; other letters are actions (the table holds separate codes for upper and lower case, so CAPS SHIFT changes the move); K on the menu at 0x6189 selects Kempston (0x7FFA), read at 0xEABC.

## Suitability and coverage (stage 0)
- Moving figures: yes (Sam, passers-by and people in windows move over the street; preview.png and the screens seen in the simulator).
- GATE: OK after the machine's aim run (survey/open_calls.json); the first survey's line was CHECK with one unreached CALL, 0x6610 -> 0xE70C (the cell plotter).
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Clash: 3.3% of frames repaint a cell drawn in another ink (mean 0.10 cells a frame): little clash.
- Not in the survey window: frames 15001-67735 of the recording.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 48K, no paging. The screen is a 32x20 cell window over a cell map; 0xEA80 walks 80 dirty bytes at 0x7F10 (one bit a cell) and calls 0xE70C once per dirty cell; 0xE721-0xE7DA composes that cell in an 8-byte-row buffer at 0xA01E (scenery byte, then OR / AND pairs from pages 0x80-0x83 for figure layers) and 0xE700 copies it to the screen.
- observed: 0xE7E8 scrolls the window by one cell column with LDDR / LDIR over the screen itself (no back buffer; the direction is patched at 0xE7EE), 160 calls a step, then 0xE70C draws the new column. Measured: 0xE845 (one direction) ran 39 times in 15000 frames, never closer than 94 frames; 0x7FFE is the window's column.
- observed: main loop 0xF02B waits one interrupt (FRAMES 0x5C78, 0xF073) and ran 10293 times in 15000 frames (9464 gaps of 1 frame); the story and menu loop 0x7946 waits 12 frames. IM 1, ROM handler; keys come from ROM LAST K (0x5C08).
- observed: attributes are written by 0x701F-0x702E and 0xF080; the status panel is rows 20-23.
- observed: self-modified code at 0x7363, 0x750B, 0x7522, 0xE7EB, 0xE7EE, 0xF1B7, 0xF1E0 (survey).
- inferred: a figure is a set of cell layers merged with the scenery at compose time, so a sprite route has to take the figure layers out of 0xE721-0xE7DA and draw them from the figure's own position records.
- unknown: where each figure's position and frame are kept (the records feeding the dirty bits); whether the scroll moves every frame of a long walk.

## Patch plan (STANDARD 4-5)
not yet (stage A1): no routine is chosen in this stage. Leads: figure layers are composed per cell at 0xE721-0xE7DA (not a masked sprite plotter); the cell copy is 0xE700; the window scroll is 0xE7E8 (scroll in whole cells, 8 pixels a step, about one step in 100 frames of walking measured: the smooth-view route is possible here).
- See-through effect: no: no plotter draws the scenery through its figures (survey line)
- Player colour: none: not yet (stage A1), one ink per cell in the original
- Player figure: not told: not yet (stage A1); Sam is the man with the hat walking the street
- Figure outline: none: not yet (stage A1)
- Figure mask: none
- Blitter evaluation: not used because the design is not chosen yet (docs/DDMA.md).

## Lessons
- [local: start path of this game only, kept here for stage A1] worked: the start keys were found by running the snapshot in the simulator and saving screens; two story screens stand before play and only the first can be cut short.
- [local: this game's story screens only, no shared lesson in it] failed: start keys guessed two seconds apart landed in the second story, which ignores keys; found by saving a screen every few hundred frames.

## Friction
- reuse: [none: no missing shared part met]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: scratch screen-shot and gap scripts outside the checkout]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used beyond the survey and rzx_census]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
