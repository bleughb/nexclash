# Hobgoblin (128K, cell-map side-scrolling run and shoot)
## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: hobgoblin.z80 sha256 21866548e1df, hobgoblin.rzx sha256 521b8ff6a84d, 16229 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 40955 (0x9FFB); IM 2, DI, I = 0x80; up to 24 bytes below the interrupted SP; border 0. Plain: hobgoblin.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 89/118 chunks of Hobgoblin (1991)(Atlantis).tzx in the recording's start RAM (75%; needs 59): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png and the player frames: a cyan player, green and yellow enemies, projectiles). GATE: CHECK (7 CALL sites to screen writers never reached; open calls below). Clash SLIGHT (0.9% of frames): figures are whole cells with their own attributes.
- Open call 36496 -> 41617 (0x8E90 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 93 bytes away at 36589 (0x8EED); prompts answered: 10. Disposition: not yet (stage B1)
- Open call 36698 -> 41617 (0x8F5A -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 6 bytes away at 36692 (0x8F54); prompts answered: 10. Disposition: not yet (stage B1)
- Open call 36751 -> 41283 (0x8F8F -> 0xA143): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 57856 pixel / 0 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 5 bytes away at 36746 (0x8F8A); prompts answered: 10. Disposition: not yet (stage B1)
- Open call 36758 -> 41617 (0x8F96 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 10 bytes away at 36768 (0x8FA0); prompts answered: 10. Disposition: not yet (stage B1)
- Open call 37276 -> 41283 (0x919C -> 0xA143): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 57856 pixel / 0 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 15 bytes away at 37291 (0x91AB); prompts answered: 10. Disposition: not yet (stage B1)
- Open call 37283 -> 41617 (0x91A3 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 8 bytes away at 37291 (0x91AB); prompts answered: 10. Disposition: not yet (stage B1)
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: one frame is 0x8FD9 (CALL 0xA04F wait, 0x93C3, 0x9C51, 0x9411, 0x94EA); the play loop is 0x8F27-0x8F54. About 2.5 frames a frame drawn (6444 calls of 0x9411 in 16229 frames).
- observed: 0x93C3 writes a list of tile pointers (page 195 map tile, 205 for a zero map cell) from the scrolled map at 0xDBDD + (0x8237) and the buffer at 0xD7FD into 0xDC00-0xDFFB by PUSH; 0x9411 -> 0x942E pops the list and copies each tile (8 pixel pages by INC D, then one attribute page) to the screen with DI and SP moved. No back buffer and no masking: it writes the screen directly.
- observed: figures: 9 records of 23 bytes at 0x823C (bit 7 of byte 0 = live). 0x9C51 -> 0x9C6C overwrites entries of that pointer list with figure tiles (pages 177 and 186; page 186 and frame + 33 when bit 2 of x is set), rows from the table at 0x8793; only non-zero tile codes replace a cell. Frame tables 0x8CD5 and 0x8D59, frame number at record byte 6. x is record byte 1, y byte 2; drawn on the cell grid (x to 4 pixels by pre-shifted tiles).
- observed: record 0 is made by 0x9789 and 0x8F47 tests its x (0x823D); 0x964E updates the 9 records, then 12 entries of 5 bytes at 0x87B3. The player on screen is the cyan figure (player frames).
- observed: 0xA291 draws 16x8 tile strings from IX lists straight to the screen (text, status digits, title pieces; 0x9004 animates one). It is not the in-play figure drawer.
- observed: 0x94EA copies an 8-byte animated tile to 0xC372 and rotates colour bytes at 0xB960. 0xA143 clears a window; 0xA172 / 0xA1CA fade it through attribute copies at 0x5B00 and 0x5E00, so both pages are in use by the game.
- observed: controls are read in the IM 2 handler (0x8080 -> 0x9FFA): rows to 0x8205-0x820C, the method routine at (0x8201), result at 0x8203 (bit 4 fire, 3 right, 2 left, 1 down, 0 up). CAPS SHIFT + SPACE restarts. Menu 0xA0D5: 1 Kempston, 2 cursor, 3 Sinclair, 4 keyboard (Q up, A down, O left, P right, M fire). The snapshot is past that menu, keyboard chosen.
- observed: start keys tested in the simulator from hobgoblin.z80: M then M then M reaches play (0x9411 runs 80 times from frame 109); a single M does not.
- observed: 128K machine state but no 7FFD paging over the recording (bank 0 at 0xC000, screen bank 5): behaves as a 48K game.
- inferred: a sprite build can leave 0x9C51 off the list (or keep its cell writes as background) and draw each live record from 0x823C at x, y; erase then needs no work because the list is rebuilt each frame. Screen position comes from the row table 0x8793 and x >> 2.
- inferred: figure tiles carry their own attribute page, so the visible clash is the figure cell replacing the scenery cell (a box), not ink bleed.
- unknown: which records are enemies, pickups or effects; what draws the projectiles (likely the 0x87B3 list); free slot for hooks; contents of page 0xCD tiles; the drawer of each open call.

## Patch plan (STANDARD 4-5)
- Routine 0x9411: screen copier. Evidence: 0x943F LD (HL),A, the source address popped from the list by 0x943C POP DE.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: not yet (stage 0)
- Player colour: not yet (stage 0)
- Player figure: not yet (stage 0)
- Figure outline: not yet (stage 0)
- Figure mask: not yet (stage 0)
- Blitter evaluation: not yet (stage 0)

## Lessons
- [none: no approach failed, the survey ran as printed] failed: none
- [local: figures here are tiles patched into the PUSH-built tile list at 0xDC00 of this game] worked: reading the pointer-list builder 0x93C3 and the overwriter 0x9C51 showed the figures, which the role table had filed under the tile copier 0x942E; applies to compositors that patch a blit list.

## Friction
- reuse: [none: nothing built]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: the runner commands were enough]
- scratch: [none: none kept]

## Technique use
- [none: no card applied at this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
