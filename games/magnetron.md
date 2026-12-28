# Magnetron (isometric droid game, plays in 48K of a 128K)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. 

## Snapshot and start (0b)
The recording and its start state were made on a Pentagon with 7FFD = 0x10 (48K ROM, bank 0); both are renamed 128K, nothing else changed (the toolkit's route for such a state). The game never pages. PC 0xE6E6, IM 2, I = 0xEB, DI, SP 0x61A4. Start-up tail at 0x8000 (128 bytes no instruction reads, writes or runs in the whole recording).
- Recording: a machine player's, 200,079 frames, 28,321 passes with 65,790 windows.
- Machine: a Pentagon frame is 71,680 T without slow memory; the Next at 128K timing has 70,908 T and slow memory at 0x4000-0x7FFF. The build therefore plays as the game does on a 128K, not as in the recording: about 1 % more interrupts a second of play, the copy to the screen a little slower. Pace is compared with the unpatched game on the same Next, never with the Pentagon.

## Suitability and coverage (stage 0)
- Moving figures: yes, up to 10 records in one pass, in the ink of the room.
- Decision: suitable (figures, floor and walls share the ink and paper of their cells)

## Patch plan
- Structure: main loop 0xA340. 0xB7FD builds the depth list 0xEC02 (8 bytes a record: depth, flags, x, y, picture word, class); 0xBFDF makes a window for each record: 0xAF28 clean room 0xF000 -> buffer 0xEF20 (4 cells, 32 or 40 lines), the walk 0xC061 over ALL records back to front, 0xAFA3 window -> screen.
- Position: 0x9F08 (x, 16 bits) and 0x9F0A (line) in the window, whose corner is 0x9F0C (cells) and 0x9F0F. Room: drawn once into 0xF000, copied whole by 0xB4D2.
- A picture (table 0x8080, 159 words): a number of columns, each dx, dy, lines (bit 7: clears dots), a byte a line.
- Routine 0xAAC8: figure plotter. Evidence: 0xABA5 LD (HL),A; replaced at its six CALLs in the walk 0xC0A6-0xC119.
- Routine 0xAFA3: screen copier. Evidence: 0xAFCF LDI; replaced at 0xC122; its CALLs at 0xA9F5 and 0xAA23 always copy to line 144, below the view (0xAAA6 LD A,144), and stay.
- Routine 0xB4D2: screen copier. Evidence: 0xB4FA LD (HL),E; the whole view: figures off first.
- Routine 0xADC1: attribute writer. Evidence: 0xADCB LDIR; the flash when the player is hit (0xA3EA) and other pages.
- Figure plotters: none: drawn into the buffer 0xEF20, which 0xAFA3 copies to the screen
- Decision Layer 2, not sprites: up to 10 figures of up to four pieces cover each other in one depth order.
- Blitter evaluation: not used: ready coloured pictures go to Layer 2 by CPU (LDIRX); with that a window takes 1.0051 of the original's time over the whole recording (65,790 windows, single ones 0.38 to 2.21, made up by the next; simulator)
- Default 1: met: every figure in its own colour, on Layer 2, in the game's order; whole recording (simulator, 200,080 frames): 214,322 figures in 65,790 windows, 0 windows with a figure without its picture
- Default 2: met: nothing of the room is ever drawn over a figure; the room is one flat picture and the depth list holds figures only
- Default 3: met: the original's order (each window compared)
- Default 4: met: one fixed colour a kind; none is read from screen cells
- Default 5: met: figures change when the game's own copy of the window ends; a page of text (0xB129) and a new view (0xB4D2) take them off; unit cases "view wiped" for both, planted fault "Layer 2 stays on under a page" (13 of 13 caught)
- Player colour: game ink 7, bright 1: the white of the game's palette, his figure has the room's ink: bright white 0xFF for the player's lit dots, his cleared dots black: the original shows him in the room's ink; dark white is lost on the dithered white floors
- Figure colours: droids bright magenta 0xE7, shots and bursts bright yellow 0xFC, the body he leaves behind bright cyan 0x1F (told from him by its own record, 0xBC8B), class plates white 0xB6. In 87 room states of the first 42,000 frames the lit dots are green 37 %, cyan 30 %, white 14 %, yellow 14 %, red 4 % (4 states), none bright, none magenta. Compared enlarged on real floors: yellow droids were lost on yellow, bright red ones are weaker on black and near the red rooms; white shots were lost on white; the cyan body was lost on a cyan wall
- Figure outline: mask: 1 pixel, up / down / left / right, black; the player's wide cleared surround is trimmed; the line goes round the whole of a figure of several pieces, never between them
- Hit: the original fills the view's cells with green, cyan, yellow or white in turn while the player is hit; all figures take that ink in step (second Layer 2 palette), then their own colours again. The data byte v_may = 0 switches it off for a painter; no painted entry is overwritten.
- Paint names from the start: RECOLOUR (player, left_body, droid, shot, burst, plate), COLOURS, colour_identity, scenery_map
- Palette: 18 entries for body, inside and line of 6 kinds and one black; 236 entries free for painting, one transparent, one is a mark in the pictures
- NXC options: no outline (the pictures' line dots open; same code, same speed)
- Reads its own picture: only the blinking stars do (0xB680, 0xB68B: a star is lit where the screen's byte is empty). A star can be lit behind a figure in the build, where Layer 2 hides it; its table then differs a little from the original's, and nothing else reads it. All else: buffer, screen and memory are compared behind every window
- Next pages as built: 24 the alternate ROM image, 25 data, 32-35 and 36-39 the two pictures, from 42 the ready coloured pictures (6 pages)
- Hook memory: alternate 48K ROM from 0x3000. The game reads 0x0000-0x03FF for its random numbers (0xAFFD) and runs over 0x0000-0x2FFE when it clears its room (LDIR 0xB190, values lost), so both see Sinclair's bytes; what that LDIR writes there is lost as on the original (the image is never opened for writing, and the hooks' pages are in slots 0 and 1 with interrupts off only).
- Controls: the game's own menu, kept: 1 keyboard, 2 cursor joystick, 3 Sinclair joystick (6 left, 7 right, 8 down, 9 up, 0 fire), 4 Kempston; then ENTER (table read from the code, 0xEE4B); nothing to add.
- Pace start: 10-20:3; 100-110:ENTER; 310-320:0
- Pace keys: 6, 7, 8, 9
- Pace pass: 0xC122
- Pace state: 0xB000, 0xB001, 0xEC02, 0xEC03, 0xEC04, 0xEC05
- Pace constant: 0xAFFB: LD A,R: the game's random numbers (0xAFFD): droids' moves and choices
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Design check
- Design check list: figures are taken at the game's own calls of its plotter, not from a list read at one place; every call of every window is compared
- Design check sheet: the pictures at 0x849F, 0x84AC, 0x84B7, 0x84C4 only clear dots: the black lines in the player's face
- Design check exits: the replay goes on with the registers the build leaves behind each window (0xC125), so a register the game still needs would throw it off; the checker's own step has not finished
- Design check beam: the picture changes when the original's copy ends; whole recording by the design's proof: 2.8 % of lines one frame late, none early, none two or more

## New features
- New feature: The player, droids and shots in colours of their own
- New feature: Black outline round the figures (option)

## Results
- demonstrated (simulator), R compared at every hook's return: recording's first 4,000 frames identical, 1,637 windows; frames 31,500 to 33,000 (first hit: 15 flashes, 93 left bodies listed, 431 windows) identical too.
- demonstrated (simulator, before R was kept), recording's first 9,000 frames: 3,388 windows, 1,276 views, 10,925 figures, 1,153,860 figure dots: registers, memory, screen and Layer 2 as the original's own pieces and order give; 0 windows with a figure without its picture.
- Lit dots on Layer 2 that the original's screen lacks at the end of a pass: 632 of 474,748 (0.13 %), in rooms with stars, whose blinking dots go through the original's figures.
- demonstrated (simulator): stars stay on the screen: original and build run on by themselves for 10 passes from a star room (frame 1,142, no interrupts): 10 stars listed in both, 9 or 10 lit after each pass in both; 86 and 87 star writes.
- Unit cases through the game's own walk (every picture at every shift, plates, the player's pieces, edges, many and none, wiped views, hit, left body, interrupts, 7 and 14 MHz callers, 200 made-up pictures for R, interrupts on and off) pass; 23 broken builds caught.
- Not proven: the rest of the recording, any board.

## Engine (as built)
- h_main, h_play, h_part, h_plate (the six CALLs): a piece is noted, not drawn; the plotter's own time for it is worked out from its columns, exactly (6,000 random pieces: none off by more than 8 T).
- h_show (0xC122): clears the window's place on the hidden picture, after taking over the last window from the shown one; draws the noted pieces, a player's lines before his pieces; waits out the plotter's time with interrupts off, as the plotter has them; lets the game copy; shows the hidden picture.
- One line more than the window is drawn: the figures' feet stand on its last line, and their outline needs the next.
- After a page or a new view each picture is wiped whole when it is next used, in the time of two windows.
- A piece without a known picture is drawn by the game as before and counted; the verify fails when the count is not 0.
- R is kept (card patch.preserve-r): each hook reads R once behind its DI and sets it before it returns (R_* in the asm, bit 7 kept). The plot hooks add the plotter's own M1 cycles: 9 a picture, per column 29 outside the window, 62 or 63 with no line inside, 48 for a column of no lines, else lines x COSTM + its base; +1 for a column that clears dots, -2 cut at the bottom, +14 (+12 cut at both ends) begun above the window. The column's own time for this is OWN_COL, taken off the plotter's time.
- After a picture that ends in a column of no lines the original leaves interrupts off and the hook does not; no picture of the game ends so (all 159 looked at).

## Pacing measurement
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for the waits), first 9,000 frames: a window 1.0004 times the original's speed over 3,388 windows, never more than 94,000 T behind in all; single windows 0.47 to 1.83, as a wiped picture or a costly window is paid back by the next ones.
- The original's plotting takes 33,800 T in a median window and 107,200 T in the busiest; the hooks' own work is about 12,000 T and 25,000 T.
- Random numbers (0xAFEF): A = R XOR a ROM byte at a counter (0xB000, 0-0x03FF). R counts instructions run; the first build's hooks did not keep it, so the meter saw two different games. The hooks now keep R (verify and unit cases compare it at every hook's return).
- The column's time for R (OWN_COL) is 44 T: without it the simulator gave 0.9796 over the first 4,000 frames; now 1.0054.
- measured (emulator, JNext, 2026-12-28), real files, build 81346798 against the plain build: not measured. The speed test finds no common play and the meter 0 updates in lockstep. What parts first is R itself: both start with R = 62, but the sprite build (a larger file) starts 5 frames later; the menu waits for the start keys, given by frame, in loops that count, so R differs at the first random number (the room drawn after the keys, frame 884: random byte 99 against 127). The hooks keep R (verify); no `Pace state` can join two runs that differ from the first random number.
- measured (emulator, JNext, 2026-12-28): build 81346798, in copies of both with only `LD A,R` at 0xAFFB made `LD A,0x5A` (the same game in both): 1,760 updates in 2 runs, the player and one droid on screen: whole 0.9993 (original time / build time, 121.13 s / 121.21 s); game state equal to update 563 of each run. 0.08 % under 1.00 there, and a larger time allowance did not move it. Not measured there: a room with more figures (the simulator covers those).

## Look
- Look moment 1: build 81346798: same first room as the original, the player alone on the lift pad at the top left; bright white with black lines, where the original has him in the room's cyan; floor, walls, stars and panel as the original's.
- Look moment 2: build 81346798: same first room as the original, the player alone on the lift pad at the top left; bright white with black lines, where the original has him in the room's cyan; floor, walls, stars and panel as the original's, the stars in the same places.
- Look moment 3: build 81346798: same first room as the original, the player alone on the lift pad at the top left; bright white with black lines, where the original has him in the room's cyan; floor, walls, stars and panel as the original's.
- Look moment 4: build 81346798: same first room as the original, the player alone on the lift pad at the top left; bright white with black lines, where the original has him in the room's cyan; floor, walls, stars and panel as the original's, nothing left behind.

## Dependency investigation
Behind every window all memory but the window's buffer, its place on the screen and the plotter's notes in its own code is the original's, so nothing but the blinking stars (see the patch plan) reads the figures back.

## Lessons
- [local: this game, a menu that waits for keys by counting] worked: to find why two emulator runs part, log every random number with R in both (execute probe behind `LD A,R`) and compare the first that differs; here R differed before the first hook had run a random number, from a start 5 frames apart.
- [local: only this plotter drops with data-dependent counts] worked: the M1 cycles of a dropped plotter that depend on the data follow the same branches as its T-states; measure both per branch in the simulator, add them up in the hook, and compare R at every return.
- [local: this game, and any whose random numbers come from R] worked: a game whose random numbers use R can be timed in the emulator by making `LD A,R` a constant in throwaway copies of both builds: same game in both runs; the real files drift (speed test and pace meter both say nothing)
- [local: only this game's plotter costs a fixed time a column] worked: the time of a dropped plotter can be reckoned column by column in the hook, exactly, from the picture's own heights and shifts; waits then need no measured table
- [local: only this game's hooks walk a list of player pieces this way] failed: DEC L between BIT and JR changed the zero flag, and the piece behind a player was drawn with the line's picture; the replay's Layer 2 comparison showed 15 wrong dots. Warning: test the flag last
- [local: only this game clears its room with an LDIR that runs on over the ROM] failed: hooks at 0x2000 of the alternate ROM were read by that LDIR; the ROM path check named it. Warning: place the hooks behind the highest ROM byte the game reads
- [local: only this game copies corner pictures with its window copy] failed: the design took two copies at 0xA9F5 and 0xAA23 for places in the view; the line set before them is 144, below it, and two hooks were dropped

## Friction
- reuse: [none: a new game with no engine]
- retries: [local: the Patch plan's form] A1 stopped once for the missing `- Clean scenery:` line
- environment: [none: no workaround was needed]
- hand-rolled: [local: the time fit and a side-by-side picture sheet; not kept]
- scratch: [none: scratch scripts were dropped]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used
- patch.preserve-r: used

## Stage log
- 2026-12-27 stage A1 (design, replay proof over the whole recording).
- 2026-12-28 stage B1 (engine, unit cases, 13 broken builds caught, short replay; no counted check yet).
- 2026-12-28 first pace in JNext (before R was kept).
- 2026-12-28 R kept by every hook (the game's random numbers): 23 broken builds caught, short replay and frames 31,500-33,000 identical; see Pacing measurement (real files not measured; a maintainer's decision is needed for the check).
- 2026-12-28 colours: droids bright magenta (were yellow), shots and bursts bright yellow (were white), left body bright cyan (was cyan); data only.

- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Lesson use
- [none: no shared lesson decided anything here; the design came with its own proofs]
