# Elevator Action (48K-128K release, agent and enemies on coloured floors)

Techniques: `patch.scratch-redirect`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B1. The design is in the Patch plan. Start with: `python tools/runner.py -d FOLDER next`.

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
- settled at A1: the agent is the figure at the cell (0xA0E2); up to five spies at 0xA785.
- settled at A1 (Patch plan): the composers are 0xC7E3 and 0xC8C3; the whole recording was used.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes: agent and spies have no colour of their own, their ink takes that of the wall, door, lift or black floor behind them, several colours in one figure; blue on black floors they are hardly seen, and all are the same blue. BASIC: no. Edition: the 48K-128K tape; a 48K game in a 128K state, no paging. In play: yes. Relative: none known.
- Seen: the whole recording, 92,832 frames: rounds 1 to 8 (all four pairs of wall colours), each from the helicopter to the car. A hit agent, the last life and stairs upwards forced.
- Structure (read at A1): a pass is 0xA7DF-0xAA49. The scenery behind the figures is put back into a buffer (0x6000-0x77FF, laid out like the screen, colours at 0x7800) from the level map (0xAC84), lifts and doors move, figures are drawn into the buffer (0xC729), shots and numbers after them, then 0xAD40 waits for the interrupt and copies rows 2 to 23. 5 frames a pass (9,252 of 15,654), up to 8 when much moves.
- The copy (0xB07D, 22 times) also plays the music: every line of 32 bytes ends with an OUT of a bit from the list at IX. It takes 2.06 to 2.14 frames: the beam passes it, so the picture changes in three pieces in three frames.
- Routine 0xC11C: figure plotter. Evidence: 0xC126 LD (HL),A; places in the start file: the program moves up by 0x06C7 before the menu, 0xC7E3 in play
- Routine 0xC1FC: figure plotter. Evidence: 0xC1FE LD (HL),A; the head on the stairs, 0xC8C3 in play
- Routine 0xB07D: screen copier. Evidence: 0xA9B7 LDI
- Routine 0xB3A6: back buffer writer. Evidence: 0xACE0 LD (HL),A
- Where the code lies: the start file holds the program 0x06C7 lower than it runs: once at the start it is moved up (0x9435), so the evidence above names the unmoved place (0xC126 is 0xC7ED in play). All other addresses here are those of play. The build has to patch the moved program: start it from a state after the move (the menu), or patch 0x06C7 lower.
- Who is who: agent: cell (0xA0E2) column, (0xA0E3) row, picture (0xA709); spies: up to five of 13 bytes at 0xA785 (byte 0 state, +3 row, +4 column, +11 lying); shots: three of 6 bytes at 0xA74F (agent) and three at 0xA761 (spies); numbers on doors: eight of 3 bytes at 0xA737; lifts at 0xA28E. Most figures at once: 6.
- Pictures: 24 x 32, 96 bytes ink and 96 bytes mask, every second line from right to left: agent 0xE48A to 0xE78A (eight), lying 0xEBAA and 0xEC0A, in the air and on the rope 0xEC6A with mask 0xF68A (made by 0xC79D from pictures two cells wide, moved and mirrored: 36 kinds, sent anew in every pass); spies 0xED2A to 0xF02A (eight), lying 0xF44A and 0xF4AA; "100" 0xF6EA. Every one that looks left is the mirror of one that looks right, bit for bit.
- Second plotter 0xC77A (and 0xC788, three rows): the agent's head on the stairs, behind the banister: 16 x 16 (0xD947, 0xD967, 0xD987, 0xD9A7, 0xD9C7, 0xD9E7) or 16 x 24 (0xDFE7, 0xDA07, 0xDA47), ink only. Seen in only 152 passes; the page's list does not name it.
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0xC7ED LD (HL),A writes the buffer, 0xB07E LDI copies it; plot.call_target_redirectable true: the places of all figures come from CALL 0xC9D4 at 0xC7E4, 0xC77A, 0xC781, 0xC788, 0xC78F, 0xC796; screen.gameplay_reads_figure_pixels false: the trial below); patch.display-atomic-switch (hook.updates_visible_image true: 0xB07E LDI; picture and sprites change in the border); patch.pace-limiter (the time of the skipped drawing pays for the hook, the rest is waited out). Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink: 0xC7EC AND (HL)); patch.attribute-shadow (0xACA8 LD (HL),A writes the map's own colour); optimise.pattern-cache (under 100 patterns); patch.preserve-r (no LD A,R in the game).
- Design, patch 1 (no hook): the six CALL 0xC9D4 above go to a copy of that routine in the ROM copy with AND 0 in place of OR 0x60 (0xC9E3, same time): every figure is drawn into the ROM, where nothing is written. Patch 2: 0xC379, 0xC3A5, 0xC3B6 (shots), 0xC340, 0xC344, 0xC350, 0xC352 (numbers on doors): LD (HL),A becomes CP (HL), same time.
- Design, hook 1 (0xC72A, CD 1B C7, then does 0xC71B): note row (D), column (E) and ink picture (BC); the agent's drawing runs at 28 MHz from here to 0xC775 (hook 6, new at B1: CC E3 C7), which wins hook 3's time back: nothing is left out; row 0xFE and the like are above the window. All callers: 0xACFF, 0xAD15, 0xAD2A, 0xD3FC, 0xD41A, 0xD44E. Hook 2 (0xC77A and 0xC788, CD D4 C9): the same for the head. Shots are read from their records, numbers from 0xA737, at hook 3.
- Design, hook 3 (0xAD45, 21 28 B3, right after the wait): at 28 MHz copy the buffer to the screen (rows 2 to 23, blocks of the same layout, 10 DMA runs of 6,336 bytes, about 4,000 T), set the sprites from the notes of this pass, empty the notes, HL = 0xB328, go on. The game's own copy follows and writes the same bytes again: its music stays as it is. IX is set before (0xAD41) and must stay. The buffer is not touched during the copy.
- Design, hook 4 (0xAF69 and 0xAE59, 21 28 B3 each): the building moves a row up or down inside the buffer, with what is drawn in it: notes made in this pass move along. Needed on the rope only (0xC5B1 after 0xC5AE); in play the notes are still empty then.
- Design, hook 5 (0xD81D, CD C2 C9: a rectangle of the screen is cleared, D row, E column, B rows, C columns): the sprites lose what lies in it. It covers all of these: the agent gets into the car (0xD78F), the "GAME OVER" box (0xAB97, 0xABC2), the whole screen (0x9D33). The agent's own place (3 columns) takes his outline along, a pixel more on each side.
- Design, added at B1: hook 7 (0xC7A6, 21 6A EC): the picture on the rope and in the air is one of six pictures of 16 x 32 (0xDC17 to 0xDE17), moved right by (0xA0E4) pixels: the sprite moves, no pattern is sent while playing. Hook 8 (0xCDD7, CD D4 C9): on the rope a new cell of rope is drawn over his head in every step: that cell is cut out of the sprite. Shots, hits and numbers are noted at 0xC365, 0xC394, 0xC337. While the hit agent drops (0xAB10, twelve copies) shots and numbers are neither rubbed out nor drawn again: hook 3 shows those of the pass before again. 0xC54B 41 becomes 46: the agent's cells on the rope take the rope's yellow, not his blue.
- Proved by drawing them: clean buffer plus figures, shots and numbers is the original's buffer in 15,600 of 15,654 copies of the recording, pixel for pixel outside the cells of shots and numbers (54,805 figures); the other 54 are single passes in which the original leaves bits of a shot spy round his "100" or a hole where a number went: gone in the build. Live with random keys: 1,655 of 1,656, forced hits among them.
- Which display lines: 0xAD45 runs 250 to 9,000 T after the interrupt (its handler plays the tune); row 2 is shown from 18,000 T on. The original shows a new step in rows 2 to about 5 at once, to about 14 one frame later, the rest two frames later; the build shows the whole step in the first of these frames.
- Pace: the waits before the copy are as short as 0.05 frame, so the hook's 4,000 to 5,000 T must be won back: the agent's own drawing onto the ROM (about 6,800 T) runs at 28 MHz; no wait is added: the game's own HALT takes up what is left. Hook 3 takes 5,500 T (at most 7,300), a note 200 T.
- Sprite memory: 4-bit patterns: as built 45 of 128: every picture that looks left is a mirrored one, none is sent while playing; the rest is for figures cut by a cleared rectangle. Most sprites: 6 figures of 4, 6 shots, 8 numbers: 38.
- Hook memory (corrected at B1): the game never writes 0x7FFD, so code, tables and variables are one RAM page at slot 1 for the whole run (as Fantastic Voyage), with the ROM's own bytes where the 128's interrupt patch runs (0x386E-0x3C96): interrupts may stay on in every hook. Figures are drawn onto 0x0000-0x1FFF: ROM.
- Memory the build uses: in the game's own RAM only the start-up tail 0x5B00-0x5BFF: scanned over the whole recording (92,832 frames): never run, never read, never written, all zero. The game runs ROM code at 0x0038, 0x0048, 0x028E-0x0369 and 0x386E-0x387E only and reads nothing above 0x0FFF there.
- R: no LD A,R or LD R,A in the code that ran (whole recording) and none in the program: the hooks do not keep R.
- Reads its own picture: no: the whole recording run twice, the second time with patches 1 and 2: at the end all memory was equal but the patched bytes and figures in the buffer and on the screen.
- Bytes the build changes in the game: the operands of patch 1, the seven bytes of patch 2, hooks 1 to 8, all 0x06C7 lower in the start file (the game moves them with its program); the buffer 0x6040-0x77FF holds scenery only (read by 0xB07D and the scroll only).
- Nearest finished game: City Connection and Gyroscope (plotters run in full on nothing). Different here: a long copy that also plays the music and must stay.
- Default 1: met: agent, spies, "100", heads, shots, numbers are sprites, solid.
- Default 2: met: walls, doors, lifts, stairs, lamps, car, helicopter, rope, panel, texts stay on the ULA. The car (0xD7C4) and the helicopter are drawn once in cells of their own colours on black: no clash.
- Default 3: met: spies in the order of their records, agent in front of them, then shots and numbers. The new cell of rope goes over the agent's head, as in the original; else no scenery is drawn over a figure; the banister is left out of the head's picture itself.
- Default 4: met: one fixed colour a kind from a table: since 1.1 agent, "100" and shots bright blue as in the original, spies bright red (owner: "red is ok in this instance"). No screen cell is read.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0xD81D: the original keeps its figures +0 frames (recording): this routine wipes the car's place and the screen.
- Beam 0xAD45: sprites change above row 2, never inside the window; at 0xD81D wherever the beam stands, as the original's own wipe.
- Cells that hide a figure: none: ink and paper differ in every cell of the window.
- Figure colours: game: the number 100 to 500 on a red door: 0xC34E LD A,0xF2: red on yellow, flashing: the sprite is a box of 16 x 8 with both colours, swapped at the flash's pace
- Attribute squares: none left: the number's two cells (0xC350, 0xC352) are no longer coloured, the agent's cells on the rope are the rope's yellow (0xC54B)
- See-through effect: no: mask and ink (0xC7EC AND (HL), 0xC7EF OR (HL)): solid figures with a ring of paper; the default stands
- Player colour: game ink 1, bright 1: 31 frames over all eight rounds: every wall, door, lift and floor cell has bright blue ink, so he is blue throughout
- Outline and inside, since 1.1: this round's wall colour (owner: "a light blue sprite outline / with light blue fill in the translarent areas would be less jarring for all the sprites"): light blue, yellow, green, magenta, two rounds each, from the game's own byte 0xA31D, written when it changes (asm `wall`).
- Player figure: frame 3100, 117,88-130,119: cell (0xA0E2), the one the keys move (0xA979 INC (HL)); the box is the ink of picture 0xE6CA
- Figure outline: mask: the ring of paper in the pictures' own masks; ring pixels above, below, left and right of the ink stay, 1 pixel, the walls' colour, one for all. The heads have no mask: ring from their ink. NXC option `No figure outlines`, off
- Holes: the masks' own: between the legs open
- Items: numbers and "100" are sprites
- Paint names from the start: RECOLOUR (agent, spy, shot, number, hundred), COLOURS, colour_identity, scenery_map (tiles 0xE1B9, level map at (0xA0EB))
- Controls: menu: 1 keyboard (O, P, Q, A, SYMBOL SHIFT fires), 2 Kempston, 3 Interface 2, 4 cursor, 0 starts; the game's own Kempston stays.
- Rooms: rounds 1 to 8 are in the recording and repeat after that.
- Clean scenery: possible: a buffer rebuilt from the map: it holds the scenery alone
- Smooth redesign: possible: the building moves by whole rows when a lift moves (0xAF69, 0xAE59: 8 pixels a pass of 5 frames), figures by whole cells. Level map 32 bytes a row at (0xA0EB), one buffer scroller, one copier. The fast copy leaves the picture free early in the first frame of five: figures could glide 2 pixels a frame between two passes, as could the lifts on a layer of their own.
- Blitter evaluation: ordinary DMA for the copy of the buffer: 6,336 bytes a pass (every 5 to 8 frames) in runs of 192 (8), 4,096 and 704, about 4,000 T; the CPU for sprite attributes (5 bytes a sprite, at most 20 sprites); no pattern is sent while playing. The runs are plain copies in one piece: the 2D blitter would save the setup of 8 runs, some 200 T
- Draws 0xC563-0xC58E: helicopter's rotor colours, stays.
- Draws 0xC716-0xC718: panel's colours, stays.
- Draws 0xD7D0-0xD7E4: car, straight to the screen, stays.
- Draws 0xD80F: colours of a rectangle, stays.
- Draws 0xD826: rectangle cleared, erases; hook 5.
- Draws 0x9D5A-0x9D6B: texts, stays; in the window only the box that hook 5 has cut out.
- Draws 0x9EB4: large letters of the title, stays.
- Draws 0xB07E-0xB311, 0xB32B-0xB369: the copy, stays, with scenery only.
- Draws 0xC340-0xC352: number on a door: sprite.
- Draws 0xC379: shot: sprite.
- Draws 0xC3A5-0xC3B6: a shot that hits a wall, three steps: sprite.
- Draws 0xC431-0xC438: digits of the round, stays.
- Draws 0xC7ED-0xC917: figures: sprite. 0xC8C3 on: the head on the stairs: sprite.
- Draws 0xCD94-0xCD9E, 0xCDBC, 0xCDE0, 0xCE01: helicopter and rope, stays.
- Draws 0xD91E, 0xB387, 0xB3A7-0xB3C3: scenery tiles into the buffer, stays.
- Draws 0x9E9E: score digits, stays.
- Draws 0xACA8, 0xACD7: colours of the tiles put back, erases, stays as it is.
- Draws 0xB85C-0xB8DC, 0xB8F1-0xB8FB: lifts and their ropes, stays.
- Draws 0x9435: code moved to its place at the start of the program, no picture.
- Rewritten in the drawing code: 0xB328 (page of the colours, set by the caller), 0x9D82 (keys off in the intro); all code from 0xC000 up is moved there once by 0x9435: patch the moved copy, not the tape's.
- Event first start: helicopter, the agent slides down the rope: 22 copies; figure with hook 4.
- Event menu: figures none.
- Event room change: none, one building a round.
- Event lost life: 0xAAE7: twelve copies in which the agent drops, then he is gone while the spies stay, the building moves up to a safe floor. In these copies shots, hits and numbers are neither rubbed out nor drawn: they stand, under the spies and the agent drawn anew. But the scenery goes back over the agent's last place first (0xAC7E: 4 rows by 3 columns at (0xA70B)): what lies there goes, the cross of the shot that hit him too. The recording never loses a life: real deaths forced from three of its states, by standing still and by random keys.
- Event game over: a red box, rows 12 to 18, over the still picture with its figures (hook 5 cuts them), 150 frames, then 0x9D21 (forced).
- Event second game: as the first start.
- Event pause: not reached: no key found that stops the game.
- Event box: GAME OVER only.
- Event pick-up: a red door: number on the door for 15 passes.
- Event level end: the lift goes down to the garage, the agent is wiped at 0xD78F, the car drives off, spies stay, then 0x9D21.
- Event ending: none, rounds go on.
- Not understood: none. Not reached: stairs upwards and the hits only by forced states; a lamp shot down on a spy; high score entry.
- Biggest risk: the time of hook 3 against waits as short as 0.05 frame, with the music in the copy.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 250-290:0
- Pace keys: O, P, Q, A, SYM
- Pace pass: 0xAD45
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look moment 1: build b661fa0f: same place on the rope; the agent dark white, whole, the rope ends at his head as in the original; no blue cells round him; house and roofs the same.
- Look moment 2: build b661fa0f: same place; the spy a solid red man in front of the yellow door, his shot white with a black ring between him and the agent, who stands whole in dark white before the grey lift: his black ring parts them.
- Look moment 3: build b661fa0f: same place; two spies overlap at the lower left as in the original, the front one whole; three white shots where the original has its blue dots; doors, lamps and lift rope untouched.
- Look moment 4: build b661fa0f: same place; two red spies before doors and wall, one colour over yellow, cyan and black alike; two shots; nothing left behind where they stood before.
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 886, (79, 88): look there); g not judged: items the notes keep on the ULA ("walls, doors, lifts, stairs, lamps, car, helicopter, rope, panel, texts stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: the gaps of 1 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 1191 (build frame 1186) at (58, 102)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Engine `elevator_action`: figures drawn onto the ROM, notes, buffer to the screen by DMA and sprites right after the game's wait.
- The picture is ready 64 lines after the interrupt at the latest (the window begins at line 79); the original shows a step in three pieces in three frames, the build whole in the first.
- NXC options: `No figure outlines`. (White and yellow agent dropped in 1.1: the light outline shows him on black.)
- Not as the original, where its XOR leaves holes or halves: bits a shot leaves behind when it is drawn over a figure's or a number's cell are gone; two shots in one spot cancel each other there, the build shows the shot; a shot before a lift's cable is a hole there, white in the build; while the agent drops, a number of which he wipes one column stays whole, a cross of which he wipes a part goes; a spy kicked down before a door leaves scraps of himself round the "150" in the original, for a hundred pictures and more: gone in the build.

## Lessons
- [local: a figure of lines without a body of its own, on walls of one colour a round] worked: owner's look: the outline and the inside in the walls' own colour keep the original's blue lines and hide the block a dark body made; the colour comes from the game's byte for the walls, never a screen cell. Sign: a white figure looks pasted on a coloured house.
- [local: a hit forced by setting this game's flag] failed: no shot had hit, so there was no cross to stay behind; and the verifier excused every pixel near a shot, for the original's XOR. The independent tester lost real lives and saw it. Forced deaths must come by the game's own way: stand still, play at random from many states
- [local: the GAME OVER box is cleared as two rectangles here] failed: a figure across the seam was cut twice from the uncut pattern, the second cut gave back what the first had taken; a cut pattern must be stored as the sprite's own
- [local: a start file that holds the program lower than it runs] worked: patch it where it lies, the game's own move carries the patched bytes; the sites table holds the start file's addresses and one value for the distance.
- [local: a picture made at run time] worked: look at what makes it before planning to send it: a shifted copy is a sprite at another pixel.
- [local: forced scenes against the design's own events] failed: shots stay on show while the hit agent drops; the recording holds no hit. Cost: half an hour. Sign: a copy whose caller is not the main loop.
- [local: nothing new was tried at this survey-only stage] worked: the A0 survey ran on the recording as the stage page says.
- [local: drawing the figures over the blanked game] worked: what stayed on the clean picture showed a second plotter (the agent's head on the stairs, 152 of 15,655 passes) that neither the survey nor the fact page had named as one.
- [local: pictures read from the end of the recording] failed: the agent in the air and on the rope is put together in memory (0xEC6A, 36 kinds); the model was wrong in 3,059 copies until his picture was read at the moment of drawing. Cost: three runs. Sign: a mask that does not fit its ink on the sheet.
- [local: the figure stood a row too low on the rope only] worked: the buffer is moved after the drawing there; the notes must move with it.
- [kb lesson.cut-sprites-under-a-message] failed: the game clears just the agent's cells when he gets into the car; his outline, a pixel outside them, stayed for 290 frames with no new picture coming. The verifier compared pictures, not frames; a look at every cleared rectangle, for sprite pixels within two pixels of it, shows it
- [local: time taken with a frame of 48K length] failed: the simulator's own frame length must be set for a 128K game, else the waits come out too long.
- [local: this game's masks clear a surround round the figure] worked: the start-up recipe takes it off layer by layer.

## Friction
- reuse: [none: toolkit commands only]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: nothing kept]

## Technique use
- patch.scratch-redirect: helped
- patch.display-atomic-switch: helped

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures drawn into the ROM, sprites and a fast copy right after the interrupt, the slow copy stays for its music).
- 2026-12-23 stage B1 (hooks, engine, forced scenes).
- 2026-12-24 stage B2 (verifier with real deaths and still frames, look, B2 passed): survey skipped: survey done at stage 0, kept in the run folder.
- 2026-12-26 1.1: the agent blue as in the original (owner: "not every game should have a white character"), outline and inside in the walls' colour.
- 2026-12-31 1.2: sprite pictures made at start-up from the player's own copy; look unchanged.
