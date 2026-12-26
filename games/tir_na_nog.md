# Tir Na Nog (48K, side-view walking adventure with a scrolling landscape)

Techniques: `patch.display-atomic-switch`, `patch.isr-deferral`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed 2026-12-23; next: a board test, the owner's look, B3. Inputs: Tir Na Nog (1984)(Gargoyle Games)[aka Arabesque].z80 sha256 34721f1baa36, rec.rzx sha256 20121320e837. Model engine: dun_darach. Files: nexclash/tir_na_nog.py, asm/tir_na_nog_hooks.asm, docs/sites/tir_na_nog.json. Start with: `python tools/runner.py -d FOLDER next`.
- Pace start: 50-59:1
- Pace keys: X
- Pace pass: 0xF510

## New features
- New feature: Joystick plays the game's keys (option)

## Snapshot and start (0b)
48K; PC 0x8F28 (options menu "1. enter tir na nog / 2. save / 3. restore", waits on LAST-K); IM 1, EI, I = 0x3F; SP 0x5E19; border 0.
Tested in the simulator from the snapshot: key 1 enters play (0xF429 runs 211 times in 900 frames; the picture shows the player at the Altar of the Seal). Held X makes the player walk (0x5ECF runs).
Plain .nex: tail at 0x5CB8, simulated boot OK.
- Recording proof: 153/161 chunks of Tir Na Nog (1984)(Gargoyle Games)[aka Arabesque].z80 in the recording's start RAM (95%; needs 64): proved, the recording holds the file to process
- The recording starts from its own snapshot (PC 0x0038): 1110 RAM bytes differ from the run's (system variables first). The run snapshot's menu path is not in the recording.

## Suitability and coverage (stage 0)
Moving figures: yes (the player walks in the centre of a scrolling back buffer; a second character is in the first preview picture). Figures share the scenery ink; clash measured SLIGHT (0.4% of frames).
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF429 is the view copier: LDI runs from the buffer at 0xF609 to the screen from 0x4800 (39799 T a call).
- observed: IM 1 ROM interrupt, 14649 accepted in 15232 frames; a main-loop pass 0x65BF runs about once in 4 frames; no 128K paging; the game does not read R.
- observed: the player is Cuchulainn, fixed at the centre of the view; the Sidhe and the objects come through 0x85E4.

## Patch plan (STANDARD 4-5)
- Routine 0xF429: screen copier. Evidence: 0xF43B LDI
  (64 lines of 32 bytes from the back buffer 0xF609, 34-byte stride, to 0x4800: the play window, x 0-255, y 64-127; callers 0xF507 in the main loop and 0xDF85 JP, reached from 0x652F after a turn or an area change)
- Routine 0x7FAA: figure plotter. Evidence: 0x80BF LD (HL),A
  (the player, Cuchulainn: picture number 0xDFBF, 1-19 walking, standing and turning, 20 the sword thrust; saves the buffer under him to 0x5B00, then mask-then-graphic; fixed place: x 112, y 67, 32x56 pixels (15-17 are 16 wide, x 120; 20 is 48x48 at 104, 75); entries 0x7B27 and 0x7B2A, "same picture again")
- Routine 0x85E4: figure plotter. Evidence: 0x872E LD (HL),A
  (every other figure and object, IX = its record: +4 zero for the Sidhe, +5..8 position, +9 row, +11 picture; half cells, 0x8718 JP NZ to the shifted loop; clipped at both window edges; IX+4 = 0 plants OR and saves the buffer under it to 0xF53A, else XOR)
- Routine 0x80D0: erase. Evidence: 0x8125 LDI
  (puts the player's 0x5B00 save back, then 0x8136 CALL 0x8798 the Sidhe's, then 0x8139 the objects by drawing them again in XOR through 0x6A32)
- Routine 0x5ECF: scroller. Evidence: 0x5F19 RLD
  (4 pixels a step to the left, 0x5FE1 RRD to the right; it runs after the erase, so it never moves a figure; the RL (HL) at 0x5F51 is the hill line at y 48-55 on the screen: the survey's "figure plotter" lead is the scenery)
- Order of a pass (main loop 0xF4B2): wait until FRAMES has moved 4 (0xF4FB), copy 0xF507, erase 0xF50A, sky 0xF50D, game step 0xF510: scroll, new edge, objects, Sidhe, player.
- Measured over the first 60,000 frames (14,227 passes): busy 148,654 T a pass (median; 95 % under 203,193) of the 279,552 T four frames give; besides the player 0 figures in 12,529 passes, 1 in 1,692, 2 in 7.
- Buffer readers: the scroll, the fill 0x62B9, the scenery XORs, the plotters and the copier: no game logic (screen.gameplay_reads_figure_pixels false).
- Nearest finished game: dun_darach (same authors, one game later), then marsport. Different here: only the player has a mask, the wait is 4 frames, the window has one of twelve colour pairs (black on yellow 84 % of the time; colour on black in the caves), 0x751F turns the pictures round in place.
- Chosen: none: no card fits a masked plotter on a buffer erased by save-under every pass; the dun_darach design with patterns made by the build, and patch.isr-deferral, patch.preserve-r, patch.display-atomic-switch. Rejected: patch.xor-overlay-keep-ula (the player and the Sidhe are not XORed: 0x80BB AND (HL)); patch.pixel-ownership (every figure is erased each pass: 0x8125 LDI); patch.ink-rectangle-sprites (no figure routine writes an attribute); patch.figure-glide (the player stands still, the world moves).
- Figures as sprites (Default 1): the build makes patterns from the table at 0x9034 for every valid picture but the skylines 207-213, all in one facing; the hardware mirror bit gives the other. A figure's patterns are streamed from a Next bank each time it is drawn (at most 1,280 bytes).
- Hook sites (B1): 0x80AF the player (picture 0xDFBF, facing from bit 7 of the picture table), 0x8716 every other figure (IX = record, DE = x in half cells), 0xF507 and 0x652F the copy, 0xF50D (after the erase) and 0x6399 (buffer emptied for a new view) a new list, 0x8ECF the options menu's clear, 0x8F75, 0x8F8A and 0x8FD4 save and restore; the stores 0x80BF, 0x872E, 0x876B, 0x8785 are NOP, put back by the hooks for the pictures that stay with the game. The erase (0x6A32) runs as before: plots between a copy and 0xF50D are not listed.
- Invisible player: 0x80AB plants NOPs over OR (IX+0) when he holds object 110 (the torc) and the bit 3 test at 0x80A4 fails: the original then only clears his shape, so on open ground nothing is seen. The build shows no sprite then and lets the game's own loop clear the shape in the buffer.
- Memory: hook entries in the alt ROM image (0x386E-0x39C0, free bytes of the 48K ROM; no variable there), the work, its variables and tables in 8K page 21 at slot 0 inside the hooks, pictures in banks 16-23 at slot 1 while they are sent, alt ROM image in bank 12; no byte of the game's RAM is used beside the patched sites; start-up tail at 0x5DD3 (54 bytes under the stack).
- Saved games: "save game" writes 0x5E24-0xF535 to tape: the whole program. The save hook puts the game's own bytes back at every site for the tape and the hooks again after it; the load hook patches what came back: saves go both ways between the original and this build. No saving to SD card (toolkit: not with a sprite build yet).
- Pace: the hooks at 28 MHz with the caller's speed kept; player about 2,700 T a pass, another figure 1,200-2,900 T, the two list hooks 550 T each; the copy runs at 28 MHz and the pass then waits until line 129 (the original goes on at 143; the 14 lines pay for the hooks later in the pass), so the hills and the sky, drawn on the screen itself, keep their place in the frame.
- Blitter evaluation: CPU: 214 bytes a frame in blocks of 128 (patterns: 852 a player plot, 270 another plot, at most 1,280) and 5 (a sprite), below the crossover; the window copy (2,048 bytes, 0xF43B) runs as the game's own LDI at 28 MHz, 25 lines, ahead of the beam: a DMA would gain nothing that shows.
- Default 1: the player from both entries of 0x7FAA, the Sidhe (0x85DD) and every object drawn through 0x85E4 (0x6A12's handlers: 0x7924, 0x7981, 0x7A31, 0x7AFD, 0x885F, 0x8902, 0x8D4C, 0x8DA2, 0x6CC0, 0x6CC9) become sprites, solid inside their body; most at once in the whole recording 4 figures.
- Land pictures: 26-30 (the moving eyes and mouth of Nathair, XORed over a drawn face), 84 (falling water) and 198-199 (an eye in a wall; not in the recording) go through the same plotter but are parts of the land: drawn and erased by the game.
- The sword in his hand (0x6534, called from 0x68E7, 0x68F8, 0x6929, 0x69A6: XOR into the buffer through 0x77AC) stays with the game, in the view's ink, as in the original.
- Default 2: the scrolling land, the hills, sky, birds, compass, names and carried items stay on the ULA, drawn by the game.
- Default 2: met: every byte of the land and the panel is written by the game's own code; the verifier compares RAM at every hook, the buffer too
- Default 3: met: sprites are listed in the order the game draws and a higher sprite number is in front (NEXTREG 0x15 = 1); a unit case lays the player over the Sidhe, and the build with the order turned round is caught
- Default 4: every figure is drawn as in the original since 1.1: its lines in the view's ink, inside and outline in the view's paper.
- Default 4: met: palette entries LINE 1, INSIDE 2, OUTLINE 3; the hooks (asm `ground`, `flash`) write only these, from the game's own colour byte 0xDFEE (0xDFEC zero: the open land, 0x30), when a new view or the capture's flash is coloured (0x63E5, 0x6CDC); no screen cell is read or written. Entries 4-15 are free: 12 for painting.
- Default 5: figures stay as long as the original shows them: at a turn or a new area the old view, the player in it, stays for about 27 frames while the new one is drawn in the buffer; the new view's figures are drawn at 0x63DA / 0x63E2, before the copy at 0x652F, so they appear with it.
- Default 5: met: hide_sprites runs in the options menu's screen clear; at a new view the old figures stay until the copy; a pause (key 5) and texts in the panel leave them, as in the original
- Hide 0x652F: the original keeps its figures +0 frames (recording): the copy of the new view replaces the window; its own figures come with it (720 of 814 new views)
- Hide 0xF507: the original keeps its figures +0 frames (recording): a figure no longer in the buffer goes with this copy
- Hide 0x8ECF: the original keeps its figures +1 frames (random keys): key 6, paused single frames; the menu's clear reaches the window a frame later, and the sprites go just then
- Beam: a pass starts at line -58 (99.4 % of 73,852 passes; later only just after a new view), but the original's copy takes until line 143, not 119, because of contended memory: the beam passes it near line 110, so on the original the lowest lines of the window are a frame old for one frame of each step. A new view is copied at any line. The build shows the list and copies at 28 MHz, about 25 lines, never started in lines 34-127, so figures and land change in the same frame.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects: no shots or explosions exist; the torc's invisibility (above) is as in the original. The colour flash at 0x6CDC stays as the original, figures included.
- Unconvertible: none known.
- See-through effect: yes: the Sidhe is ORed (0x872D) and the objects XORed (0x85F7 plants 0xAE) with no mask, so bushes show through them; the player is masked and solid. The default shows all solid; the option `Original see-through` (off) keeps the game's own stores for those two kinds.
- Player colour: game ink 0, bright 0: the window has one colour pair in all 256 cells at every copy of the recording (313,442 frames): black on yellow in 62,328 copies; in caves and halls the view's own pair (cyan, green, blue, magenta, yellow, white lines). The hooks' colour equals the cells at all 1,796 changes, 170 flashes among them
- Player figure: frame 11530, 112,67-143,122: buffer place 0xF67D of the player plotter (row 3, column 14 of the window), the figure held keys walk
- Figure outline: shape: the player's mask is the figure's own edge (frames 1-4, 18, 19: every edge pixel of the mask is ink), so his black lines touch black bushes, where the outline keeps him seen; 1 pixel, 4 neighbours, the view's paper for every figure; option `No figure outlines` (pattern bytes only, same tiles): pattern data alone (figpaint)
- Paintable: lines 1, inside 2 (hollow pictures have none), outline 3; 4-15 free.
- Figure mask: none left open: the body is the lines and what they enclose; for the player only where his mask picture (31-40) covers it, so the gaps between arms and sides stay see-through; body parts with open lines (the raised feet of 6, 13, 15, 17, 185, the hand of 13, the chest of 19, the idol 178, the robed 177) are filled row by row in given boxes (SPANS in the engine), looked at frame by frame
- Figure mask: PLAYER frame 1 2,46-9,53 body: his rear boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 1 6,42-10,46 body: the cuff of his boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 3 2,45-6,52 body: his raised boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 3 17,48-23,54 body: his front boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 6 14,13-18,25 body: his upper arm; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 7 23,46-30,51 body: his front boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 16 7,45-12,48 body: the cuff of his boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: PLAYER frame 18 23,52-26,54 body: the toe of his boot; the game's own mask picture (table 0x7F87) covers it, and it lies inside his drawn lines
- Figure mask: SIDHE frame 181 1,31-7,36 body: the rear foot; closed by its drawn lines in this picture; the game has no mask for it
- Figure mask: SIDHE frame 182 2,29-6,36 body: the rear foot; closed by its drawn lines in this picture; the game has no mask for it
- Figure mask: SIDHE frame 183 12,35-18,38 body: the front foot; closed by its drawn lines in this picture; the game has no mask for it
- Figure mask: OBJECT frame 177 2,2-13,39 body: the robe; closed by its drawn lines; the game has no mask for it
- Paint names: RECOLOUR and COLOURS keyed by figure type (PLAYER, SIDHE, OBJECT) and frame number, recolour(), colour_identity(), from the first build; scenery_map = scenerypaint.ula_map as the scenery hook (the land is the buffer at 0xF609, scrolled 4 pixels a step).
- Joystick: keys:right=X,left=Z,up=SHIFT,down=S,fire=2: the game reads no Kempston port and spreads each action over half a keyboard (0x770D builds 0xDFBA from the rows at 0xDFB2), so no Sinclair or cursor mode fits; right and left walk, up enters, down turns the view, fire thrusts; an NXC option, off by default
- Speed: the game's own 12.5 passes a second are kept; any faster play is an NXC option only.
- Smoothness: the window moves 4 pixels a step, 12.5 steps a second, as in the original; the hills above it are scrolled on the screen two frames later.
- Smooth redesign: possible: the land is one strip of 4-pixel steps; a hardware scroll of the window with the game's own logic, the way R-Type did it, needs the next 4 pixels ahead of the step.
- Scroll 1: how: by 0x5ECF as above, 12.5 steps a second; hills and skyline on the screen by 0x5F51 / 0x601B.
- Scroll 2: map: paths and doors by position (0xDFC3, 0xDFC5), object list at 0x93D0 (pointer 0xDFC1), pictures in the table at 0x9034 / 0x9436; a new edge column is drawn by the XOR writers 0x6EB9, 0x7182, 0x71BA, 0x77F8, 0x7813, 0x7825.
- Scroll 3: writers of the window: the copier 0xF43B only, and the colour flash 0x6CE5; nothing reads the screen back.
- Scroll 4: free here: banks 24 up; slots 0 and 1 inside hooks only; used: page 21, banks 12 and 16-23, all 128 pattern slots in two halves of 64.
- Scroll 5: timing: the pass waits for 4 frames on the ROM's frame counter (0xF4FB); no sound in the interrupt; the beeper only at a capture (0x693D).
- Clean scenery: possible: the land, the hills and the panel are drawn by the game's own routines, one colour pair a band, and no figure is left in them.
- In play: yes. Clash: slight (one colour pair a view). BASIC: no. Edition: 48K, one.
- Draws 0xF43B-0xF449: the window copied from the buffer, stays.
- Draws 0x80BF: the player, sprite.
- Draws 0x872E, 0x876B, 0x8785: the Sidhe and every object, sprite.
- Draws 0x80EB-0x80F3, 0x810B-0x812B, 0x87AB: the save-under put back, erases.
- Draws 0x8707: the save-under of the Sidhe taken, erases.
- Draws 0x5F19-0x5F2E, 0x5FE1-0x5FF6, 0x62B9: buffer scrolled and emptied, stays.
- Draws 0x6EBA, 0x6F2B, 0x7183, 0x71BB, 0x77F9, 0x7815-0x7827: land, plants, doors, signs into the buffer, stays.
- Draws 0x5F51-0x5F66, 0x5F7F-0x5F9B, 0x601B-0x6030, 0x6049-0x606B: hills and skyline scrolled on the screen (rows 1-7), stays.
- Draws 0x6401-0x6454, 0x6469-0x646B, 0x648F-0x64A2: colours and skyline of a new view, stays.
- Draws 0x7BAB, 0x7BC2: small pictures: compass, birds, clouds, carried things, stays.
- Draws 0x7B92: a small picture blanked (only in the recording), erases.
- Draws 0x89BA, 0x65D4, 0x6268-0x6270, 0x7C4A-0x7C5F, 0x7C74-0x7C8E: colours and texts of the lower panel, stays.
- Draws 0x6C48-0x6C53: a line of text saved and put back at the bottom (only in the recording), stays.
- Draws 0x6CE5: the window's colour flash (0x6CDC, 170 times in the recording), stays; the sprites take the flash's colours with it.
- Draws 0x8ECD-0x8ECF: whole screen cleared for the options menu, erases.
- The ROM draws for 0x8D0E: texts, stays.
- Event first start: figures none, options menu, then the first view. Event second game: the same.
- Event menu: figures go with the screen clear at 0x8ECF (key 6).
- Event room change: turn or new area: figures stay about 27 frames, the new view's appear with the copy at 0x652F.
- Event lost life: caught by the Sidhe: the player vanishes, the things he held lie on the ground, the Sidhe walks on, then the altar again as at a room change.
- Event game over: none known: 0x8F78, first read as one, is the tape saver's "abandoned" message; a capture sends him back to the altar.
- Event pause: key 5 holds the main loop (0xF4CD-0xF4DD); figures stay.
- Event pick-up: figures stay; the thing goes from the list and appears in the panel.
- Event ending, level end, box: not reached / none / none.
- Reads its own picture: no (no-trace trial of both plotters over 100,000 recorded frames: only the two save-under areas differ, 0x5B00 and 0xF53A).
- Not understood: what pictures 177, 196-199 are drawn for (never in the recording).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 60, (115, 83): look there); g not judged: items the notes keep on the ULA ("the scrolling land, the hills, sky, birds, compass, names and carried items stay on the ULA, drawn by the game"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 1.00 (simulator; emulator 1.0004); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0004); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (313,442 frames, on the build of this record): 83,036 plots, 7,274 erase plots, 1,044 land pictures, 74,666 window copies (814 new views; 66 waited for the beam), 370 plots of the invisible player: registers with R, RAM, sprites, the line each copy starts on: no difference; 29,001,596 line pixels equal the original's own drawing. That was 1.0; 1.1: 4,000 frames identical, 23 of 23 negative controls caught.
- Visible colour cells: 1,667,898 checked, 0 under figure pixels, all in the original.
- Unit cases: every picture through both plotters, both facings, cut at the edges, odd half cells; the four clocks; a full list; a new view at any line; an interrupt in each hook; save and restore.
- Pace 1.1: emulator 1.0006.
- Single frames in an emulator beside the original (1.0; ten states of the recording for 300 frames each): no figure early, late or cut.
- Look moment 1: build 95c915e3: the light blue altar room, same place: he walks in the same pose and spot, black lines on light blue as in the original; land and panel the same.
- Look moment 2: build 95c915e3: the yellow plain: black on yellow as in the original, easy to see; hills, hedges and panel the same.
- Look moment 3: build 95c915e3: as moment 2, walking; nothing left behind.
- Look moment 4: build 95c915e3: the hardest grounds, redrawn from the replay (black hedge, magenta, red, green, coloured lines on black, the Sidhe): the outline parts him from hedge and door.

## Lessons
- [local: a figure of lines on a ground of one colour a view] worked: lines in the view's ink, inside and outline in its paper keep the original's drawing and still hide the scenery behind; two hooks where the game colours a view write three palette entries. Sign: a white figure looks pasted on.
- [local: a new view's figures are drawn before its copy] failed: the design said the list is empty at 0x652F; 0x63DA / 0x63E2 draw them just before it. A replay that counted the plots since the last erase at each copy showed it in 6,000 frames, before any hook
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: measure the copy's end with contended memory] failed: the plan's beam numbers (copy ends at line 119, always ahead) came from a replay without contended memory; the contended simulator says 143, behind the beam from about line 110. Worked: the copy at 28 MHz, then a wait for the line where the original goes on, so later drawing on the screen keeps its place
- [local: a saved game that is the whole program] failed: neither survey nor design looked at what "save game" writes; it is 0x5E24-0xF535 with every hook in it. Worked: the game's own bytes on the tape, the hooks back after save and load
- [local: pictures XORed onto a drawn face] failed: every picture of the shared plotter as a sprite put white rings into Nathair's face and a block into the water; found by looking at one emulator picture for each picture number of the whole recording
- [local: two reads of the raster line] failed: high byte first, then low: line 311 turning to 0 reads as 256 and passes a wait; low byte first is safe. Found by a unit case at one of the four clocks
- [kb lesson.survey-misses-plotters: the scroller ranked first] failed: the survey named the scroller 0x5ECF as the figure plotter; the real ones (0x7FAA, 0x85E4) write only the back buffer; reading the main loop from the copier's caller found both.
- [local: the same authors' later game was already converted] worked: the same buffer stride, save-under and mask table proved dun_darach a relative the code match had missed.
- [local: a hide written as "at every full redraw"] failed: the original shows the old view with its figure for 27 frames more
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.

## Friction
- reuse: [local: no shared helper for a hook page in the alternate ROM's build] the patched-machine helpers of the verifier were taken from dun_darach and adapted.
- retries: [none: no attempt was lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: picture scripts dropped]
- scratch: [none: scripts dropped]

## Technique use
- patch.display-atomic-switch: used: sprites change just before a fast copy, both off the beam
- patch.isr-deferral: used: one frame for all hooks; the handler's fetches stay in R
- patch.preserve-r: used: a constant a hook, measured by the verifier

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.back-buffer-copy-and-sprite-commit-timing: used: the copy's end measured with contended memory
- lesson.figure-body-mask-not-box: used: body from the drawn lines and the player's mask picture

## Stage log
- 2026-12-22 stage 0 (intake).
- 2026-12-22 stage A1 (design from the code: player 0x7FAA, shared plotter 0x85E4, copier 0xF429; dun_darach design with build-made patterns; bulk).
- 2026-12-23 A1 corrected from the game's own file and the whole recording: figures stay through a redraw; sprites change before the copy.
- 2026-12-23 stage B1 (sites, hooks, engine, five builds; the design's copy, menu, beam, save, invisible player and land pictures corrected; 20 negative controls caught over 2,500 frames).
- 2026-12-23 stage B2 (B2 passed at the first counted check: 21 of 21 negatives, pace 0.9993 / emulator 1.0004, look a-h; beta).
- 2026-12-26 1.1: figures in the view's own two colours, outline in the ground's colour (owner on Fist II: "the outline should be the primary colour of the background").
- 2026-12-27: outline and colours are paint; default build as before.
