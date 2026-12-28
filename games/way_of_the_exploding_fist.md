# way_of_the_exploding_fist (48K, Melbourne House martial arts fighting game, 1985)

## Next session
Stage: B2 passed 2026-12-28 (beta). Next: a test on a board; B3 is optional. Inputs: Way of the Exploding Fist, The (1985)(Melbourne House).tzx md5 2ada8e0d, way_of_the_exploding_fist.rzx (61,349 frames, a person's play).

Techniques: none (cards used: see Technique use)

## Snapshot and start (0b)
48K, PC 0x8973 (RAM), IM 1, DI, SP 0x5BE3 (printer buffer), border 5; BASIC REM line with USR targets 0x5AFF and 0x8800. Plain-.nex boot: simulated boot OK (tail 0x5B00, converter default); SP in the printer buffer so the 0x5B00 strategy is unavailable.
- The start state stands inside fighter 1's draw (0x8973): the sprite build goes back to the start of that pass (0xC101, which works everything out again) and takes the two fighters off the start picture (rows 72-135 from the clean scenery at 0x8000, the floor below empty).

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 94% of the analysed seconds). GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (the recording is a person's play; GATE OK, no open call)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xC3E4 writes 97% of the pixel bytes, 100% of them by block copy (back buffer to screen); no interrupt was accepted in 15001 frames (game runs with interrupts off, no frame sync, so hook time changes game speed); clash NONE (0.1% of frames, worst 184 cells).
- observed (pixel and colour writes, 3,300 frames): apart from the copier only the scene set-up (0x5F22-0x6029: two clears, the scenery, its colours) and the text printers (0x924B, 0x92DA: rows 0-41) write the screen. The judge sits in the scenery: he is never drawn again, so he is no moving figure and stays the scenery's, his colours his own cells'.
- observed: the game's picture table (0xC440) holds 59 pictures, all of a fighter (53-56: standing, no headband); the recording shows 57 of them for fighter 1 and 54 for fighter 2. No bull and no other moving thing is among them, and no other code draws one.
- unknown: whether a code path outside the recording draws something else: the draw's two callers and the copier's three are the only ones in the code.

## Build (rebuilt 2026-12-27)
- The first design (sprites cut at run time from two more runs of the game's draw at 28 MHz) was given up: nothing in the .nex to paint, the space between the legs filled with the figure's paper, the fighters still on the screen memory under their sprites, a pace that hung on a factor measured at run time.
- Now: the CALLs of the draw 0xC34F (0xC1C8 fighter 1, 0xC1F2 fighter 2) go to a hook that lists his sprites and leaves the draw out; the game's window fill 0xC234 and copier 0xC3E4 then put the bare scenery on the screen. After each copy (0xC0FD, 0xC14E, 0xC19E) the sprites change in one run of 160 bytes. 0x5F22 (LD HL,0x5800 of the scene's clearing) hides them.
- A picture: parts, steps across (28 = 56 dots), rows; a part = x, y (255: on the ground, row 178), bytes, bytes a row, rows of ONE span each: left edge through table 0xB500, right edge through 0xB600, bytes between them whole. So the game wipes everything between a row's first and last dot. Looking left: table 0xB700; the sprites' own mirror does it. Fighter 2's cloth: tables 0xB800 / 0xB900 by odd and even row leave dots out.
- Made at build time: 59 pictures for each fighter, 13 tiles at most, 482 in all, 64K a fighter, in banks 14-21; the tables (lists, time, R) in page 25; hooks and state in page 24 at slot 1 (0x2000-0x29FF; the ROM's own bytes above, which the game reads as tables: 0x3100-0x33FF, 0x3900-0x3AFF).
- The build brings Sinclair's own 48K ROM (alternate ROM, record `plain_rom`: sinclair), in the plain and the sprite .nex: the beeper's noise routine (0xB261, 0xB29D) reads ROM bytes 0x000A-0x03FF, where the Next's own ROM differs at 27 addresses. Hooks and state are in RAM at slot 1 and are never in that range.
- The stack is at 0x5BE3 (printer buffer) and the build starts one pass back, at 0xC101: the record's `start_pc` says so, and the toolkit's start check goes there; the engine's own boot check goes through NEXLOAD to 0xC101 too and compares all of RAM.
- What is body: ink and what it encloses. The ground shadow is told by its hatch (two of three dots, one to the left a row down) and is no wall for the ground: the space between the legs over it is open. Three pictures needed a place named by hand (1 and 19: the belt's open end, 42: a foot whose edges are the hatch).
- Pictures 5, 23, 42 and 43: the original cuts the feet off at the picture's right edge (column 55). Both fighters' feet get a black end in column 56, their fill and their outline (list `ENDS`); the turned picture follows. Checked in every unit case of these pictures.
- What is in front: the game's flag 0xC427 (0: fighter 1 is drawn last); the last one takes the higher sprite numbers. A shadow on the ground lies behind its own fighter.
- Tiles go to the half of his patterns that is not on show, only when his picture changes. At most 24 sprites in 4,200 frames, 26 possible.
- R: the game reads it (0x9CA8, 0xA3FF, 0x97D2). The table holds the draw's own count for each picture, fighter, side and shift; the rows' part (one instruction for each set bit in the draw's multiplication 0xC319) is added. Checked at every pass.
- Figure buffer: 0xF730-0xFF2F: drawn by 0xC234-0xC3E3, 0x8803-0x8AE8; copied by 0xC3E4-0xC406: the fighters are sprites, not drawn into the window
- Build's own bytes: 0x8AE9-0x8B17: written by 0x8803-0x8AE8; read by 0x8803-0x8AE8: work bytes of the part plotter, which the build leaves out
- Build's own bytes: 0x8B1B-0x8B1C: written by 0x8803-0x8AE8; read by 0x8803-0x8AE8: work bytes of the part plotter, which the build leaves out
- Build's own bytes: 0xC407-0xC408: written by 0xC2B5-0xC3E3; read by 0xC2B5-0xC3E3, 0x8803-0x8AE8: work bytes of the draw, which the build leaves out
- Build's own bytes: 0xC40B-0xC40E: written by 0xC2B5-0xC3E3; read by 0xC2B5-0xC3E3, 0x8803-0x8AE8: work bytes of the draw, which the build leaves out
- Build's own bytes: 0xC412-0xC419: written by 0xC2B5-0xC3E3; read by 0xC2B5-0xC3E3, 0x8803-0x8AE8: work bytes of the draw, which the build leaves out
- Only the draw used, so not kept: the window 0xF730, the plotter's 0x8AE9-0x8B1E, 0xC407-0xC408, 0xC40B-0xC40E, 0xC412-0xC419, the bytes under the stack, the other register set (each other user loads it first: 0x5FCB, 0x9D69, 0x9D7F).

## Look
- Player colour: game ink 0, bright 0: black: his cloth and lines are the ink of the ground he stands on, black in all three scenes; skin and belt had the ground's yellow for want of a colour of their own: dark white, as player sprites have it (bright white was the other choice)
- Figure colours: fixed: fighter 1 black, fighter 2 black with red dots where the original's cloth pattern leaves dots out, so the pattern that tells them apart stays and is a colour; skin and belts dark white, shadows black. Red only in whole black areas (a dot of a 3 x 3 block of fighter 1's ink, not beside skin on two sides): the lines of face, hands and shoes, which the original's pattern breaks up, are black and whole as fighter 1's; all 59 pictures looked at
- Figure outline: shape: 1 pixel, bright yellow (RRRGGGBB 0xFC), above, below, left and right of the body: the colour of the ground the fighters stand on, which is attribute 0x70 in all three scenes (read from each scene's set-up by the unit cases), so one palette entry serves them all. It shows where he jumps in front of dark bushes and where the two overlap. Its own paint entry. NXC option `No figure outlines`, off
- Figure mask: second fighter, arm out frame all 13,3-24,12 body: inside of his forearm: the original's cloth pattern breaks up the line above it; fighter 1 shows the same arm with a whole line
- Figure mask: fighter, arm out frame all 4,5-12,12 body: inside of the forearm, as above
- See-through effect: no: every row is wiped between its first and last dot; solid here inside the drawing, open gaps show the scenery
- Attribute squares: none: the fighters never coloured a cell, and the cells' colours no longer reach them
- Paint names: player, opponent, a palette row each: body 1, inside 2, outline 3, shadow 4, cloth dots 5 (fighter 2), entries 6-15 free (10). Pixels: KIND:picture[g]:x,y; the turned picture follows
- Visible colour cells: method: each cell a fighter stands in (from the game's own draw): 1,000 frames: 12,167 checked, build 0, original 12,167

## Pace
- Pace start: 90-110:1
- Pace keys: D,E,X,W
- Pace pass: 0xC007
- Pace third: quiet 0.8574: drift: for the first 60 updates both runs show the same fight (1.033); then the game's random choices part and two different fights are compared. The whole run is 1.0509, and each run's thirds sorted alone are 1.109, 1.035 and 1.026; from equal states (4,200 frames, below) the worst pass is 1.010.
- No frame sync, no interrupts: the game's speed is its code's time. The draw takes 50 to 959 lines (mean 423) by picture, side and shift: measured from the game's routine at build time (profile `draw`: `measure()`), waited out on the video line, less what the copy's hook used. 4,200 frames: 1.003 of the original's time, the worst pass 1.010.

## Patch plan (STANDARD 4-5)
- Routine 0xC3E4: screen copier. Evidence: 0xC3F0 LDIR
- Routine 0xC234: back buffer writer. Evidence: 0xC264 LDIR
- Routine 0x8803: figure plotter. Evidence: 0x88D4 LD (DE),A
- Figure plotters: none: the game draws the fighters into its window buffer in RAM, which 0xC3E4 copies to the screen
- Chosen: patch.preserve-r (the game reads R). patch.pace-limiter (no frame sync: the draw's time is waited out).
- Rejected: patch.xor-overlay-keep-ula (no XOR in the fighter path). Rejected: patch.scratch-redirect (the window buffer is re-filled from the clean copy every frame, so redirecting it gains nothing; the hooks read it instead). Rejected: patch.attribute-shadow (no attribute writes in play).
- Blitter evaluation: not used: a new picture is at most 13 tiles (1,664 bytes) by OTIR at 28 MHz, about 20 lines of the 423 the draw left free.
- Defaults: 1 both fighters sprites; 2 scenery, judge, HUD, score and text stay on the ULA; 3 depth: the game's own flag; 4 one fixed colour set a fighter; 5 sprites off when a scene is cleared.
- Default 1: met: both fighters in every pass; a pass without its sprite is counted and fails the verify: 0.
- Default 2: met: the screen memory holds the game's own bare scenery, dot for dot (its pass with the draws taken out), all other memory the original's.
- Default 3: met: checked against 0xC427 and the original's own screen at every pass.
- Look moment 1: start of round 1: both fighters at the same places in the same stance; black and red suits, dark white skin and feet, belts whole, shadows under them; pagoda, mountain, gate, water, panel the same.
- Look moment 2: the fight runs apart by the game's random choices: the original's fighter 1 lies on the ground, the build shows the bow after a point (yin-yang top right); figures whole.
- Look moment 3: same clock (23) and yin-yang; both in guard, fighter 2 nearer in the build; his right foot, cut off in the original, is whole.
- Look moment 4: fighter 1 lies, fighter 2 in guard in front of the gate; scenery untouched behind them.
- Default 4: met: one fixed colour set a fighter, made at build time: fighter 1 black with dark white skin, fighter 2 the same with red dots in his cloth, both outlined in the ground's bright yellow; nothing is read from screen cells.
- Default 5: met: 0x5F22, before the clear.
- Design asks: colour differs
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9762 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 4 of 15 figure(s), never read at any moment (first frame 411 at (51, 183): the edge's colour is 2 pixels deep: a 2-pixel outline, or one pixel round a line of the graphic); holes in 1 figure(s) the original never shows in the same place and pose (frame 711 (build frame 700): 2 open pixel(s) at (68, 182)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 111, (88, 148): look there); e not judged: not comparable at frame 1011 (build frame 995): the game takes its figures' places from its timing and the two pictures are in different states (the original shows figures the build has no sprite on, and the other way round): a sprite left behind cannot be told there; compare the pictures; h not judged: the gaps of 5 of 14 figure(s), never told from the scenery in the sprite's place and pose (first frame 711 (build frame 700) at (169, 140)); 1 figure(s) with a closed plain region, body or hole? Look (frame 411: the figure at (59, 148), 9,4-19,10 in it: `- Figure mask: NAME frame all 9,4-19,10 hole|body: <evidence>` settles it); 4 moments, pace 0.98 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 0.98 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: this game's figure rows hold one span each, so its mask covers the gaps] worked: the game wipes from a row's first dot to its last, so its mask is no figure mask: ink plus what it encloses, with the shadow's hatch found by its beat and left out of the walls, gave 56 of 59 pictures right.
- [kb lesson.left-out-draw-time-and-r-table: time and R of the draw] worked: its time and R depend only on picture, side and shift: 944 runs of the game's routine at build time (half a second) replace a factor measured at run time; 1.003 of the original's time.
- [local: this game works out its windows before the draw, posed states start there] failed then worked: states posed at the draw itself had windows of other pictures; started where the game works the windows out, with the last places set too, all 241 agree.
- [local: this engine's kept hook page holds code and state together] failed then worked: the kept hook page carried the good build's code, so eight faults of ten passed; only state and lists are carried now: 12 of 12 caught.
- [local: this game's noise is the ROM's own bytes] failed then worked: the ROM path check found 27 other bytes under the beeper's noise (0x000A-0x03FF); hooks in RAM and Sinclair's ROM as alternate ROM give the recording's bytes, a unit case with a planted fault guards it.
- [local: this engine wrote its 9-bit palette a byte an entry] failed then worked: the set-up sent two bytes a colour through NR 0x41, which takes one, so the first fighter was all black and the second had the computer's colours; every unit case compared palette numbers, none colours. NR 0x44 now, and a case runs the set-up and reads back the colours, with planted faults.

## Friction
- reuse: [local: nexclash/saboteur.py] ready-made pictures, checker and auto skeleton; the first design's tail restore kept.
- retries: [local: start keys of the notes, one look at the older engine's red outline, notes left from the survey] no counted check used for this build
- environment: [none: light runs only]
- hand-rolled: [none: hooklib, figpaint, figoutline used]
- scratch: [none: nothing kept outside the engine]

## Technique use
- patch.preserve-r: used (R from the table, checked at every pass)
- patch.pace-limiter: used (hlib_pace lean: a window for each draw, the copy's hook as debt)

## Lesson use
- lesson.left-out-draw-time-and-r-table: used: new card from this game.
- lesson.a-page-over-the-rom-hides-its-font: used: the ROM's tables stay in the hook page.
- lesson.look-holes-inside-original-figure: used: open gaps are the ground, not holes.

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-22 B1, B2 of the first design (run-time cut); one counted check failed on the look.
- 2026-12-27 engine rebuilt: ready-made pictures, bare scenery on the screen, time and R from a table; 4,200 frames identical (544 passes), 241 unit cases, 12 of 12 planted faults caught; the whole verify owed.
- 2026-12-28 ROM path fault cured (Sinclair's ROM brought); 242 unit cases, 13 planted faults.
- 2026-12-28 palette fault cured (NR 0x44); outline the ground's bright yellow, skin dark white; 246 unit cases, 16 planted faults.
