# strike_force_cobra (48K, isometric commando rescue through rooms, four soldiers)

Techniques: `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 (verify, look) done; the whole-recording verify and stamp (B3) and a board are open. Inputs: strike_force_cobra.z80 sha256 e5db5819c10d, strike_force_cobra.rzx sha256 d69cfde63d9c, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 14 bytes below the interrupted SP; border 2. Plain: strike_force_cobra.nex: tail at 0x8F89 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (127 bytes the game reads there, first 0x5B01); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): stack in the printer buffer (0x5B00 strategy unavailable). Handled by: stack stays in the printer buffer (keep 0x5B00-0x5BFF; no hook strategy there); hooks page slot 0 only with DI (IM 1)
- Recording proof: 152/157 chunks of Strike Force Cobra (1986)(Piranha).z80 in the recording's start RAM (97%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes: the player's soldier and others walk the isometric rooms (preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls. Little colour clash (0.1% of frames): the smoothness route counts as well as sprites.
- Coverage: first 15000 of 123201 recording frames surveyed (the rest not analysed); COVERAGE lists 69 screen writers/callers never run.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: jump table 0xF700-0xF729 fronts the draw and input code. 0xF703 -> 0xF844 is the biggest screen writer (A0 took it for a figure plotter; corrected below), 4204 calls, 91% of pixel bytes; callers seen 0x9025 and 0xB4DA. 0xF706 -> 0xF7DB fills through SP; callers 0x8FAB, 0xB4BF. Other entries: 0xF709 -> 0xF7C8 (table lookup), 0xF70F -> 0xF94B (11+ callers), 0xF71B -> 0xF911 (controls), 0xF71E -> 0xF758 (screen address from x, y). Variables at 0xDE00 up (0xDED2 x, 0xDED4 y, 0xDED8).
- observed: 0x64B6 is the proportional TEXT printer of the team-select and biography screens (1682 calls, none after play starts), not a figure.
- observed: pacing: interrupts mostly off (729 accepted in 15001 frames, the menus); no HALT pacing in play; LD A,R at 0xBEA9/0xBEB4 is the random source; 96 self-modified instruction bytes, writer 0x8381 among them (0x61B9 up).
- observed: keys tested in the simulator from the recording's start snapshot (it sits on the team-select screen): the recording's first keys (Kempston FIRE/RIGHT picking four soldiers, FIRE on ATTACK by frame 729) reach a room by frame 820. `- Pace start:` schedule: 239:K:FIRE; 277-282:K:RIGHT; 297:K:FIRE; 325-328:K:RIGHT; 345:K:FIRE; 379-382:K:RIGHT; 405:K:FIRE; 433-434:K:RIGHT; 449:K:FIRE; 481-484:K:RIGHT; 501:K:FIRE; 529-532:K:RIGHT; 555:K:FIRE; 593-596:K:RIGHT; 614:K:FIRE; 641-644:K:RIGHT; 651-656:K:RIGHT; 663-668:K:RIGHT; 675-682:K:RIGHT; 695-698:K:RIGHT; 729:K:FIRE
- observed: in play the recording uses Kempston directions plus keys Q, C, X, Z and 2.
- observed: the recording's start RAM differs from the file to process only in system variables, BASIC stack 0x609B-0x60AE, leftover data 0x6186-0x61A6 (below the entry code at 0x61A7) and 0xFF00-0xFFFF: no patched instruction seen.
- corrected at A1 (read from the code): there IS a back buffer, 0xDF00-0xF6FF, 32 bytes a row, 192 rows (row table 0xFB22). 0xF844 is not a figure plotter: it copies one dirty rectangle of it to the display (POP DE / LD (HL),E / INC L). 0xF7DB fills the same rectangle with zeros first (PUSH DE). 0xF70F is a self-linking CALL: it replaces the two bytes after `CALL 0xF70F` by the target address.
- observed (A1): the update loop is 0xB448-0xB477; `CALL 0xB4B2` at 0xB448 runs once a pass (2,046 passes in the first 15,000 frames, 2-13 frames each, median about 4.5; median 318,190 T, p10 134,105, p90 830,380). 0xB4B2: 0xB501 builds the list of up to 21 dirty rectangles (0xDED0, count 0xDE2E), 0xF706 clears each, 0x698E and 0x70FD depth-sort and draw the objects that touch them, 0xF703 copies each. 1-7 rectangles a pass; 1-3 in 91% of passes. 0xDEBF not 0 = whole room redrawn (up to 156 plots), attributes copied from 0xFD00 by 0x8DE7.
- observed (A1): objects are 34-byte records (table of pointers 0x7735; IX+0 type, +2/+3/+4 room position, +5/+6/+7 size, +20 body graphic). 0x7279 draws one: type below 0x80 = a soldier (0x7326: two plots, legs graphic type - 2, body graphic IX+20, +24 when facing the other way; graphics table 0x925B); type 0x80 up = everything else, graphics table 0x9D89: 0x80-0xA0 robots, guns, drones and loose furniture (0x72D4), 0xA1-0xB3 walls, doors and windows (jump table 0x73AF).
- observed (A1): every picture goes through one plotter, 0x65A7 (graphic number 0xDE00, mirror flag 0xDE02 bit 7, x 0xDED2, bottom row y 0xDED4; rows go up). A row is one run: low nibble = bytes skipped, high nibble = bytes. Ink is ORed in and the row is cleared first from one pixel left of its leftmost ink to one pixel right of its rightmost (tables 0x6200 and 0x6300): masked, solid, no scenery inside a figure. No figure writes an attribute. 13,967 plots in 6,000 frames, median 6,832 T.
- observed (A1): in 40,000 frames one soldier is drawn in nearly every pass; moving non-soldier types are 0x81, 0x83, 0x84, 0x88, 0x89, 0x90-0x94, 0x96, 0x98, 0x99, 0x9E; doors 0xA7 and lift part 0xAD move too; at most 10 objects moved in a pass, 3 or fewer in 97%.
- observed (A1): collisions compare the record boxes (0x7186); the buffer's readers in 15,000 frames are the plotter, the copier and the text and panel routines, no game logic.
- observed (A1): play runs with interrupts off; 0xF911 reads the keyboard row 0xEFFE (0, 9, 8, 7, 6) and Kempston port 0x1F, so a joystick works in the original.
- settled (B1): 0x76BD writes panel digits and the window's text, never over a figure; 0x8D3E paints wall tiles in the game's depth order, also in front of a figure.
- corrected (B1): rows count upwards from the bottom of the screen and a picture's stream starts with its top row; the clear and the copy work on rows y1 to y0 (their counter is two more, but the loops start with the DJNZ).

## Patch plan (STANDARD 4-5)
- Routine 0x65A7: figure plotter. Evidence: 0x6638 LD (DE),A
- Routine 0xF844: screen copier. Evidence: 0xF8EA LD (HL),E
- Routine 0xF7DB: erase. Evidence: 0xF836 PUSH DE
- Routine 0x8DE7: attribute writer. Evidence: 0x8DF0 LDIR
- Route: Layer 2 companion of the game's own composed buffer. Nearest finished game: movie (isometric rooms, dirty rectangles, one stream-fed plotter, Layer 2 colour from a scratch canvas); then great_escape. Differences here: figures only (rooms stay on the ULA), a 32 x 192 buffer copied straight, one plotter with one run a row instead of eight chunk plotters, and the pass is not frame-locked.
- Chosen: patch.pace-limiter (hook.faster_than_original true: 0x65A7 at 28 MHz takes an eighth of its 6,832 T, play has no HALT). Chosen: patch.restore-speed, patch.preserve-r (exec.game_reads_r true: 0xBEA9 LD A,R). Rejected: patch.scratch-redirect (the canvas is a second, 8-bit picture, the game's own buffer keeps every pixel), patch.xor-overlay-keep-ula (0x6638 masks, no XOR), patch.ink-rectangle-sprites (no figure writes an attribute), patch.pixel-ownership (the draw order into the canvas already settles ownership).
- Design: a canvas of 8-bit pixels in Next pages mirrors the buffer. Each rectangle clear clears it there too. Each plot also draws in the canvas, in the game's own order: a figure writes its picture; a wall, door, piece of furniture or effect writes transparent over the rows it clears, so what stands in front hides the figure pixel by pixel. Each pixel row the game copies to the screen is followed at once by the same row of the canvas to Layer 2. The game's buffer, screen, attributes and RAM stay the original's: the ULA still holds the black-ink figure under its Layer 2 copy.
- Figures stay exactly as long as the original shows them (owner, 2026-12-23; the design first switched Layer 2 off at 0xB479 and in menus): Layer 2 is never switched off. It is empty until the first room is drawn; a room change, a lost soldier and the biography window replace figures by the game's own rectangle copy, row by row in step; at the end of a game the original shifts the screen's pixels out of their cells in eight rounds (0xB480) and Layer 2 melts with it, row by row.
- Hide: none, the original never removes its figures apart from a rectangle copy (0xF844) or the melt (0xB480), and the build has no address that takes figures off by itself: both change Layer 2 in the same picture row as the ULA (checked after every pass and every melt round of the recording, and line by line against the beam).
- Drawing places (whole recording, 123,199 frames; every one of them ran, none is left untaken in the code): Draws 0xF836: rectangle clear, followed. Draws 0x6638: the one plotter, all pictures, followed. Draws 0x8D3E and 0x8D7D: wall tiles straight into the buffer, 16 columns wide, erase in the canvas (the design left this open: they do run after a figure and hide it). Draws 0x76D8: panel digits and window text, over no figure. Draws 0xF8EA: the copy, followed row by row. Draws 0x8DF0: the room's attributes after a whole-room copy, stays. Draws 0x9015: the window's attributes, stays. Draws 0xB486: the melt, followed. Draws 0x61BF, 0x6244, 0x626E, 0x64E3, 0x639C, 0x6460: menus before and after play, stay.
- Hooks (interrupts are off at every site in the whole recording; stubs in the alt ROM at 0x386E, code, variables, own stack and the picture directory in one page at slot 0 while a hook runs, the game's routine included: it returns into the hook, which waits and hands the true return address back):
  - 0xF7DB (CD 8E F9): JP e_clear: the canvas rectangle, and the outline pixels in the ring of one pixel round it; then the game's own fill at 28 MHz.
  - 0x65AE (08 3A E0 DE, just after the clip): JP e_plot: the graphic's picture (0xDE00, table 0xDECE, mirror 0xDE02) at 0xDED2, 0xDED4; then the game's own plot at 28 MHz.
  - 0x8D25 (CD 24 F7): JP e_wall: the wall column transparent in the canvas.
  - 0xF844 (CD 8E F9): JP e_copy; 0xF8F3 (DD F9 24, the end of each row of the copy, there only while e_copy has the page in slot 0): JP h_row: the same row to Layer 2.
  - 0xB480 (21 00 40): JP e_melt: one round of the melt, the ULA row and then its Layer 2 row.
- Colours: 8-bit pictures of the 88 figure graphics, both ways round, made at build time from the user's file: the ink takes the figure's one fixed colour, the paper enclosed in it is black. Soldiers black with dark white inside (dark white with black in 1.0); droid (13) bright cyan; saucer, mine, drone, ball (15, 16, 22, 34) bright magenta; dart, gun, gunner, turret, walker (17, 21, 29, 45, 33, 49, 37, 53, 61) bright red; shot, grenade, bullet (30, 46, 31, 32) bright white; the scientist (41, 42, 58, 66, 70) has a bright white coat: he is drawn as an outline, so there the paper takes the colour and the ink stays black. All five colours are the game's own.
- Two halves, one figure: a soldier is two plots, legs then body. The upper half's picture has no outline across the join: the pixels under its last row are written only where the canvas does not hold the soldier's colour.
- Default 1: met: every soldier, robot, gun, drone, shot and scientist is drawn on Layer 2 from the one plotter 0x65A7, all its callers. Furniture (types 0x80, 0x82, 0x86, 0x87, 0x8B, 0x8C, 0x98, 0x9C, 0x9D) stays scenery on the ULA: of 113,000 sightings 337 moved, pushed or falling; it has no clash.
- Default 2: met: rooms, doors, panel and text stay on the ULA.
- Default 3: met: the game's own depth sort (0x70FD) orders the canvas, a front object cuts the figure per pixel.
- Default 4: met: one fixed colour a figure type from a table in the build, player black; no screen cell is read.
- Default 5: met: figures stay on show as long as the original's: no address hides them; the biography window (0x8FAB) clears its rectangle in the canvas through 0xF7DB and covers the figures with its own copy.
- Attribute squares: none: no figure or object writes an attribute (attributes come whole from 0xFD00 at a room redraw).
- See-through effect: no: 0x65A7 clears each row from edge to edge before it draws (0x6636 AND (HL) with table 0x6300); the survey's candidate at 0x64E3 is the text font.
- Player colour: game ink 0, bright 0: soldiers are black ink on the room's colours everywhere (attributes only from 0xFD00 at a room redraw); dark white in 1.0 (owner 2026-12-26: "not every game should have a white character"). Since 1.1 black, his inside and a 1-pixel line dark white. Chosen from pictures of 16 places: the floor's own colour (table 0x8E99 by level 0xDE5F) is the original's look on the bare floor, but loses him before crates, bricks and doors as the original does; dark white reads in every room.
- Player figure: frame 4612, 163,125-177,159: the soldier the Kempston directions walk; record number 0xDE60
- Figure outline: shape: 1 pixel, up / down / left / right neighbours of the figure only, dark white round the soldiers, black round the others; the menu line `No figure outlines` gives the build without it
- Holes: rows are cleared edge to edge in the original, so a gap between the legs shows bare paper there. Rule for the build: a non-ink pixel that no path of non-ink pixels joins to the figure's outside is body (black line); one that is joined to the outside is transparent, except the 1-pixel outline (all pictures looked at on one sheet: right). The scientist's and one turret's lines have gaps: there paper with ink on all four sides counts as inside.
- Paint: `RECOLOUR` (map key set:graphic:row, set 0 the soldiers, 1 the rest; 8-bit colours a pixel), `COLOURS`, `colour_identity`, `recolour`, `scenery_map` (scenerypaint.ula_map); no painting yet. Palette entries of their own: 0x00 a soldier's outline, 0x20 his body, 0x24 his inside, 0x01 the others' outline, 0x04 black in a figure; the other 251 are free for paint (a painted one of the five near blacks becomes black).
- Pace plan: plotter, fills and copies run at 28 MHz with their hook, then wait until the original's time for that call has passed (a line a pixel row and a byte, fitted to 4,700 of the original's own calls; what is over goes to the next wait). The plotter's code lies in contended memory: its time is 1.23 times the plain sum of T states on a machine with contention, so the first hook measures whether this machine has it.
- Controls: the game reads Kempston itself (0xF932): kept.
- Pace start: 239:K:FIRE; 277-282:K:RIGHT; 297:K:FIRE; 325-328:K:RIGHT; 345:K:FIRE; 379-382:K:RIGHT; 405:K:FIRE; 433-434:K:RIGHT; 449:K:FIRE; 481-484:K:RIGHT; 501:K:FIRE; 529-532:K:RIGHT; 555:K:FIRE; 593-596:K:RIGHT; 614:K:FIRE; 641-644:K:RIGHT; 651-656:K:RIGHT; 663-668:K:RIGHT; 675-682:K:RIGHT; 695-698:K:RIGHT; 729:K:FIRE
- Pace keys: K:DOWN,K:RIGHT
- Pace pass: 0xB448
- Not covered: doors (0xA7), the lift part (0xAD) and pushed furniture move as scenery on the ULA; graphics 41, 48 and 62, which no run drew (41 has its colour); explosions (25-28, 43, 44) and laser beams (20) stay the original's black drawing, which hides the figures behind it.
- Clean scenery: possible: rooms are drawn from wall tiles, one plotter and an attribute map, and figures are on a layer of their own.
- Design asks: effects
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Files: asm/strike_force_cobra_hooks.asm (stubs in the alt ROM, one page of code, the start-up), nexclash/strike_force_cobra.py, docs/sites/strike_force_cobra.json. Next pages: 24 ROM image, 26 code and directory, 32-37 Layer 2, 38-43 canvas, 44 up the pictures (80 KB, 88 figure graphics and the erasers, both ways round).
- The ring: the game's rectangles hug the ink, the outline lies one pixel further out. A clear also takes outline pixels out of the one-pixel ring round its rectangle, and a copy brings outline pixels there and takes them away; a figure's own pixels in the ring are never touched, because outside a rectangle the canvas (as the game's buffer) holds no whole picture.
- The game's clear takes whole pairs of bytes ending at the last one, its copy pairs beginning at the first: with an odd number of bytes they differ by a column. The canvas follows both.

## Results
- Whole recording (123,199 frames, one game to its end "Mission accomplished", 285 rooms drawn, 14,131 passes), the build in step with the original on its port reads: registers (R too), all memory outside the patched bytes and the dead stack, and the whole screen with its colours equal after every pass and every one of the eight melt rounds. Run in three parts (frames 0-45,000, 45,000-86,000, 86,000-123,199).
- Figures: 7,900,000 pixels that the original's own plotter left visible have the figure's colour on Layer 2, no other pixel has one. Exception, reported and capped: one or two pixels beside a rectangle in 54 of the 14,131 passes, each gone with the next copy there.
- Unit cases: every graphic both ways round at six places over the edges, at all four speeds (1,500 plots); 6 clears, wall columns and copies from play; the copy with the beam started at six lines: no line of the picture shows half of a change; the melt from a made-up picture. 8 of 8 broken builds caught (1.1: the set-up's palette too).
- Divergence check (own keys, 622 passes, the screen compared too): no divergence.
- Pace: no frame wait in the game; every hook pads to the original's time. Simulator 1.01; emulator 1.007; a second emulator, the recording from frame 4,672 to its end on both builds: 0.996 with the constants of an earlier build (then a line more a plot), 14,000 passes with every port read as recorded.
- Blitter evaluation: CPU: 128 to 49,152 bytes a copy in rows of 34 to 256, a row with its ULA row; the whole-room copy (285 in 123,199 frames) is the only block above the crossover, and it has to follow the ULA row by row: candidate: none.
- Screen compared: the hooks write nothing on the ULA screen; every pixel and colour cell stays the game's own.
- Look moment 1: same room (the green wall in the yellow yard, clock 991), (1.0) the soldier solid dark white with his black lines and outline, legs and body one figure, in front of the wall; he is one leg pose on, and one or two pixels along, from the original's; nothing left behind.
- Look moment 2: same room and clock (979), the soldier in the same stride, solid, no line across the waist; wall, border and panel as in the original; nothing left behind.
- Look moment 3: same room and clock (967), the soldier solid, one step further in his stride than the original's; clear on the yellow ground and on the wall's black foot; nothing left behind.
- Look moment 4: same room, clock (955) and pose, the soldier solid, the gap between his legs open to the ground; nothing left behind. All four moments show one soldier in one room: robots, guns and overlaps are judged by the build's own checks and the emulator pictures, not here.
- Seen by eye beside the original: two room changes frame by frame (the old soldier stays until the new room's rows pass over him, both show in the one frame that is half drawn, as in the original); rooms with droid, saucer, drones, walker, ball, scientist, grenade, explosion; the end of the game with its melt.

## Lessons
- [local: this game's figure found in saved screens by its own pixels] worked: every colour candidate on 16 places of the recording in one sheet, without a replay or a build; the rooms with crates decided against the floor's own colour
- [local: the see-through candidate named a text printer, game specific] failed: survey line `See-through effect: yes` points at 0x64B6, which is the menu text printer (calls stop when play starts)
- [local: the recording of this game starts on its team-select screen] worked: the recording's own first keys, played from that screen, reach play.

- [local: A0 named the dirty-rectangle copier 0xF844 a figure plotter, game specific] failed: the design would have hooked a copier; reading its store loop (POP DE, LD (HL),E with no OR) and its source table 0xFB22 at A1 showed the back buffer and the real plotter 0x65A7. Cost: none beyond A1 reading. Early sign: callers pass only a rectangle number.
- [local: this game's design read the loop counter, not the loop's entry] failed: the design gave the clear and the copy one row more than they work on (B = y1 - y0 + 2, but both loops are entered at their DJNZ). The build and its first check shared the mistake and agreed; a check of the copied rectangle alone found it. Sign missed: a whole-room copy of 193 rows would have written into the attributes.
- [kb lesson.second-picture-follows-the-copy-row-by-row] failed: the outline first went with the rectangle and left single pixels behind; the ring round every rectangle needs its own rule: outline pixels come and go there, nothing else. Three builds. Early sign: 515 of 3,800 figures touch the top of their rectangle.
- [kb lesson.approved-defaults-are-requirements] worked: the design's place where Layer 2 went off (0xB479) was replaced before the first hook: the original shifts its figures to pieces for 24 frames there, so Layer 2 does the same shift, row by row.
- [kb lesson.second-picture-follows-the-copy-row-by-row] worked: one row of the screen, then the same row of Layer 2: at most one picture line shows half a change, at any place of the beam.
- [local: the lesson card on original times is full, and says this already] worked: the plotter's time was fitted on SkoolKit's contended simulator: 1.23 times the plain T states; the build measures at the start whether the machine slows video memory down.
- [local: this game's self-linking CALL 0xF70F hides callees from a static caller search] worked: dumping RAM from a frame in play and disassembling that, not the start snapshot, shows the linked CALL targets.

## Friction
- reuse: [doc docs/ENGINE_CONTRACT.md §Hook library (new engines; old ones keep theirs)]: hlib_pace and hlib_speed as they are; the step-by-step twin of Quadrax's verify was the pattern for this one
- retries: [kb lesson.second-picture-follows-the-copy-row-by-row]: three builds, found by the whole recording, not by the first 2,000 frames
- environment: [local: a source file changed while the stage check ran, so its child was stopped by hand] one counted B1 attempt lost, not to the build
- hand-rolled: [local: timing of 4,700 captured calls with and without contention] a script outside the repository
- scratch: [none: scripts stay outside the repository]

## Technique use
- patch.pace-limiter: used: clear, plot, copy and melt padded, debt carried on
- patch.display-atomic-switch: used: Layer 2 changes with the ULA row
- patch.restore-speed: used
- patch.preserve-r: used

## Lesson use
- lesson.back-buffer-copy-and-sprite-commit-timing: used
- lesson.mmu-slot-0-with-interrupts: used: interrupts are off at all 555,000 hook calls of the recording, menus included

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: Layer 2 companion of the composed buffer).
- 2026-12-23 stage B1 (hooks, engine; design corrected: Layer 2 never goes off, wall tiles and the melt hooked).
- 2026-12-23 stage B2 (full verify, look, pace; beta).
- 2026-12-26 1.1: the soldiers black, dark white inside and round them; outline, body and inside palette entries of their own.
