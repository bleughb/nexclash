# la_corona_encantada (48K, flip-screen platform adventure with masked figures)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: la_corona_encantada.z80 sha256 71c6014ca4e6, la_corona_encantada.rzx sha256 e16acadec76c, 15252 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 31688 (0x7BC8); IM 2, DI, I = 0xFD; up to 30 bytes below the interrupted SP; border 0. Plain: la_corona_encantada.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/151 chunks of Corona Encantada, La (2009)(Karoshi Corporation - RELEVO Videogames)(48K-128K)(ES)(en-es).tzx in the recording's start RAM (65%; needs 64): proved, the recording holds the file to process
- Start keys (tested in the simulator from this snapshot): `0` on the menu (frames 20-25), then `SPACE` at the ready screen (frames 120-125); the room is up by frame 300. Default keys: `O` left, `P` right, `Q` jump (tried one at a time, 50 frames each); `A` also moved the figure; `SPACE` in play showed nothing.
- The snapshot waits on the title menu in Spanish; the recording presses 5 there for English.
- The file to process is a tape for 48K and 128K; the recording and this snapshot are 48K.
- Snapshot code: this snapshot carries two POKEs not in the tape: 0x844A and 0x8626 hold C9 (RET) where the tape, loaded in the simulator, holds 3A (LD A,(nn)). Both routines are called once a pass from the main loop (0x6BB0, 0x6BB3). With 3A restored the on-screen clock counts down (19:54 at frame 600, 19:36 at frame 1500); as recorded it stays at 20:00.
- Other differences from the tape load: 154 of 6636 executed bytes; some are one module moved by 8 bytes (0x6B4E and 0xFAC4 hold operands 8 lower), so the recording was made from a slightly different build of the same game.

## Suitability and coverage (stage 0)
Moving figures: yes (the player, a white caped figure, and up to three creatures a room over coloured rock). GATE: CHECK (8 open CALL sites below machine-played, 2 machine-played). Clash measured low (0.2% of frames): the gain is mainly figures as sprites in one fixed colour.
- Open call 34163 -> 34300 (0x8573 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34149 (0x8565); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 34184 -> 34300 (0x8588 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34188 (0x858C); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 34219 -> 34300 (0x85AB -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34205 (0x859D); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 34240 -> 34300 (0x85C0 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34244 (0x85C4); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 34275 -> 34300 (0x85E3 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 14 bytes away at 34261 (0x85D5); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 34296 -> 34300 (0x85F8 -> 0x85FC): none. role unknown (read the code), 2080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 4 bytes away at 34300 (0x85FC); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 37061 -> 34728 (0x90C5 -> 0x87A8): none. the survey reads screen copier from a code signature (read the code), 190080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 2 bytes away at 37059 (0x90C3); prompts answered: 51. Disposition: not yet (stage B1)
- Open call 37125 -> 34728 (0x9105 -> 0x87A8): none. the survey reads screen copier from a code signature (read the code), 190080 pixel / 0 attribute bytes; machine search: 1002209 frames explored from 8 start(s) (the snapshot; la_corona_encantada.rzx frame 13211; la_corona_encantada.rzx frame 13213; la_corona_encantada.rzx frame 14411; la_corona_encantada.rzx frame 14413; la_corona_encantada.rzx frame 14686; la_corona_encantada.rzx frame 14688; la_corona_encantada.rzx frame 14999); nearest code run: 16 bytes away at 37141 (0x9115); prompts answered: 51. Disposition: not yet (stage B1)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop: HALT at 0x6BA6, CALL 0x8B14 at 0x6BA7 (player input), 0x886F, 0x9321 (state, frame counters), 0x8626, 0x844A, then a state dispatch on (0xCD0C); play path 0x6BCD: 0x84A3, 0x9C19 (buffer address of each figure), 0x9A89 (masked draw of the figure list), 0x9A3B (copies the old and new rectangles to the screen through 0x9A71, LDI x3), 0x9BCF (takes the figures out of the buffer), 0x84D9, 0x87A8, JP 0x6BA6. Figure list at 0xCDB3, count at 0xCDB2 (4 on every recorded frame), x = 255 skips a slot. 0x9A89 draws 16-pixel figures with mask and graphic, shifted through a routine table at 0x9B13 (the CALL at 0x9AD8 is rewritten), three bytes a row: AND/OR/LD (IY+0..2) at 0x9AE0-0x9AF7. Buffer 0xE000-0xEFFF in screen layout; 0x99A7 copies it whole (LDIR) with attributes from 0xDB63 on a room change; 0x98C5 builds the room. IM 2 (I = 0xFD, handler entered at 0xFEFE -> 0x7BC8) writes port 0x7FFD (music on 128K). Pace: waits for the interrupt; 215 passes of 0x6BA7 in the dry run (about one every 2 frames).
- inferred: 0x9A89 is the only figure plotter in play (the back-buffer writers 0x9BCF and 0x9A89 write the same spans); the figure list gives position and graphic, so sprites can be taken from it. 0x8811 draws the status panel (rows 146-167), not figures.
- unknown: whether later rooms have figures outside the 0xCDB3 list (shots, a boss, the end scene); what 0x8626 counts (energy or lives); the callers of 0x85FC and 0x87A8 the recording never reached; whether hooks can use the printer buffer (NEXLOAD overwrites it and 0x5B5C is read before written).

## Patch plan (STANDARD 4-5)
- Routine 0x9A89: figure plotter (masked, list-driven). Evidence: 0x9AE5 LD (IY+0),A
- Routine 0x9A71: screen copier. Evidence: 0x9A7B LDI
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no (survey: no figure plotter draws the scenery through its figures)
- Player colour: dark white
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [local: needs a second game with the same pattern before a card] failed: the recording proof passed (98/151) but its start state froze the game clock with two RET pokes; the survey code comparison does not run for a tape, so it was found by loading the tape in the simulator and comparing executed bytes; a clock that never moves on screen was the sign.
- [local: a general habit, already asked by the batch brief] worked: comparing the clock on screen between recorded and restored bytes proved the pokes in two short simulator runs.

## Friction
- reuse: [none: nothing to report at the survey stage]
- retries: [none: nothing to report at the survey stage]
- environment: [none: nothing to report at the survey stage]
- hand-rolled: [none: nothing to report at the survey stage]
- scratch: [none: nothing to report at the survey stage]

## Technique use
- [none: survey stage only, no card or probe was applied]

## Lesson use
- [none: no shared lesson was applied during the survey]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
