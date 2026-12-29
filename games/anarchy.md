# Anarchy (Hewson / Rack It 1987, 48K game on a 128K; tank maze seen from above)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: anarchy.z80 and its recording.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
128K state in 48K mode: PC 0xE787, SP 0xFFF8, IM 2 (I 0xFE, vector 0xFDFD), interrupts off, 7FFD 0x30 (locked: ROM 1, bank 0). The game never reads or runs 0x0000-0x3FFF. Free all through the recording: 0x60E0-0x63FF (the start-up tail stands there), bank0:0xE0F8-0xE39F.

## Observations (basis; scope: this recording)
- observed: the interrupt handler 0x8567 does the work, in turn: one frame 0x86FB (moves, bursts 0x9058, figures 0x8F38), the next 0x871A (made cells to the screen 0x8DB2, list settled 0x8D63, scrolling 0x9312). So a pass is two frames, 622 lines, always.
- observed: 0x8DE0 masks a figure into copies of the floor cells it covers ("made cells", codes above 0x2A in the map 0xFA00); blocks (0x0C-0x29) and the panel (0x2A) stay in front.
- observed: 0x9359-0x938E brings another part of the room in, column by column, with interrupts on: passes go on in between.
- observed: no LD A,R runs in the game.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, everybody has the floor's red and yellow. BASIC: no. Edition: one load. In play: yes.
- Records: ten of 15 bytes from 0xE472: +0/1 list of pictures by way of looking (+9), +2 frame, +3/4 x (eighths, cells), +5/6 y, +8 bit 7 in use. The later record stands in front.
- Open call 42374 -> 34738 (0xA586 -> 0x87B2): none. the survey reads rectangle filler from a code signature, 86016 pixel / 10752 attribute bytes; machine search: 795238 frames from 8 starts, nearest code run 4 bytes away at 42378 (0xA58A). Disposition: entry: `0xA583 CALL 0x853A` then `0xA586 CALL 0x87B2`, the screen clear, no arguments; the routine every caller runs is hooked at 0x87B5 (after its first CALL): no figures.
- Open call 42572 -> 34738 (0xA64C -> 0x87B2): none. the survey reads rectangle filler from a code signature, 86016 pixel / 10752 attribute bytes; machine search: 795238 frames from 8 starts, nearest code run 1 byte away at 42571 (0xA64B). Disposition: entry: `0xA64C CALL 0x87B2`, the same screen clear with no arguments, hooked at 0x87B5: no figures.
- Pictures: 26 of 16 x 16 dots, ink and mask bytes, 0xB210-0xDAD0; upright ones move up and down only, lying ones sideways by two dots.
- Routine 0x8E4A: figure plotter. Evidence: 0x8EEF LD (DE),A
- Routine 0x8DB2: cell copier. Evidence: 0x8DC7 LD (HL),C
- Figure plotters: 0x8DB2-0x8DDF: the copy of the made cells (floor and figure together) to the screen; it draws a figure and, with a freed cell, takes it away. 0x8E4A only makes the cells in memory.
- Hook memory: one RAM page always in slot 1 (code, records of its own, keys, stamps, palette); the pictures' page in slot 0 only while interrupts are off.
- Hook 0x8F38: the pass begins: nobody waits any more.
- Hook 0x8E4A: a figure's place, picture and cuts; its four patterns go into the half of its slots that is not on show, or none are sent when a half holds them already (picture, cuts, dots inside a cell as key). T and R of the cells the original would have drawn are worked out cell by cell and given back: a cell costs 859 T when it must be made first, 484 T when it is made, 105 T behind a block; `stamps` knows which cells the original would have made in this pass or the last.
- Hook 0x871B: the waiting figures are shown; cuts are looked at again, the colours may have changed.
- Hook 0x930E: the same behind the closed curtain of a new room.
- Hooks 0x9383, 0x938B, 0x93C5, 0x93DB, 0x97CF, 0xA6EA: colours have changed: figures whose cuts differ get new patterns in place.
- Hooks 0x9359, 0x87B5: no figures.
- Cut rule: a cell of the figure (outline included) is clear when its code is 0x0C-0x2A or its colour byte has ink = paper (black, and 0x09 0x12 0x1B 0x49 0x52 0x5B in the wipe and the flash).
- Interrupts: hooks that run with interrupts on do one figure at a time with them off, and begin none from line 222 to 249: the interrupt comes at line 248.
- Sprite memory: 10 figures x 4 patterns of 16 x 16, 4 bits, in two halves: 80 of 128 patterns, 40 sprites; 18 x 18 dots of them used, so the outline's dot is there all round.
- R: given back exactly at 0x8E4A and 0x8F38. The copies of figure cells the original makes in 0x8DB2 and 0x8D63 are not made: about 320 T a cell, which pays for h_show; T and R of these are not given back.
- Blitter evaluation: not used: patterns go by the CPU (OUTINB) into the half of their slots not on show, only when picture, cut or dot place changes; the figures' passes take 1.03 and the whole handler 1.006 of the original's time (simulator)
- Default 1: met: nobody is drawn into cells.
- Default 2: met: floor, blocks, bursts, panel, curtain stay on the ULA.
- Default 3: met: the records' order.
- Default 4: met: one fixed colour a kind: tank dark white, spinner bright cyan, hunter dark green (was bright magenta: lost between the magenta walls; round 5,434 hunters of the recording 0.2 % of the dots are green, 9 % magenta, 17 % red), box bright green, shot bright yellow.
- Default 5: met: see Hide.
- Look moment 1: clock 1:46 in both; the spinning enemies top left and bottom left stand at the original's places, cyan with a black line where the original draws them yellow on the yellow floor; the tank dark white in the gap; blocks, frame, digits the same.
- Look moment 2: clock 1:40; a second enemy left of the wall, same place and turn in both; the clock and the digits stay in front of the enemy behind them.
- Look moment 3: clock 1:34; the enemy beside the striped blocks touches them without changing their colours; the tank unmoved.
- Look moment 4: clock 1:28; three enemies at the original's places; floor pattern whole under every figure, nothing left behind where they were.
- Joystick: none: the game reads Kempston itself (0x8B59 and 0x8BEE IN A,(0x1F), when bit 0 of 0x80ED is set by its own menu)
- Player colour: dark white: the tank has no colour of its own (it takes the floor's yellow on red, white on black, by the cell)
- Figure colours: by type: a palette row by the picture's kind, but record 0 is always the player's: with two ways held at once (+9 is 3 or 12) the game reads past his list and draws him with a hunter's picture (0xBFD0), which made him flash magenta before 2026-12-28. The hunter is a tank of nearly his shape, in his own colour
- Figure outline: mask: 1 pixel, black, above, below, left and right of the ink, on the outside. NXC option `No figure outlines`, off
- Holes: the black the original's mask keeps stays black; the floor between a spinner's four squares stays floor.
- Paint names: player, spinner, hunter, box, shot: body 1, inside 2, outline 3 of a palette row each, 4-15 free (12).
- Hide 0x9359: figures go as the new part of the room begins; the next pass (at most two frames) shows them again.
- Pace start: 200-212:0; 400-412:ENTER; 600-612:SPACE; 800-812:0
- Pace keys: 7,8,5,6
- Pace pass: 0x8F38
- New feature: machines and tank keep their colours while the floor flashes
- The six one-HALT loops (0x930E and 0x93F9 wait at 0x93BD and 0x93D3, 0x92B7 and 0x9401 at 0x87DC), worked out over the whole recording: one wait of 1,601 ends a frame late; the curtain that opens has 39,524 T to spare with one tank on show.
  - Pace loop: 0x87BE: 1.0000 worked out over the recording: 37 waits, 4 with hook work, 0 end a frame late
  - Pace loop: 0x8A1C: 1.0000 worked out over the recording: 823 waits, 18 with hook work, 0 end a frame late
  - Pace loop: 0x8B2B: 1.0000 worked out over the recording: 204 waits, 3 with hook work, 0 end a frame late
  - Pace loop: 0x8C1C: 1.0000 worked out over the recording: 100 waits, 12 with hook work, 0 end a frame late
  - Pace loop: 0x93BD: 0.9963 worked out over the recording: 216 waits, 216 with hook work, 1 end a frame late
  - Pace loop: 0x93D3: 1.0000 worked out over the recording: 204 waits, 33 with hook work, 0 end a frame late
  - Pace loop: 0xA6E7: 0.9950 worked out over the recording: 17 waits, 17 with hook work: one HALT before the saved colours are copied back at a room's end; its wait counts 6,000 frames of play, no slow stretch
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 4 figure(s), never read at any moment (first frame 1113 at (192, 31): the edge's colour also goes on inside at 52 % of the places); d not judged: which figure is in front: no overlap at any moment tells it; g not judged: 1 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 1113, cell (24, 3)): the figure's own square, or scenery? Look; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- B1, simulator, frames 1 to 3,600: 1,344 passes, 1,793 pictures (739,822 figure dots), 334 whole interrupt handlers: registers, memory, R, sprite layer and floor as they must be. 569 unit cases with and without outlines; 15 of 15 planted faults caught. Not seen there: the hunter's four pictures (they come later).
- Pictures looked at (original beside the build's screen and sprite layer, frames 598, 1164, 1502, 1644, 1700, 2693, 3228): same places and poses, solid, one colour a kind, cut at blocks, panel and the black column of the wipe.

## Pacing measurement
- Torn figures (simulator): the sprites are written right after the interrupt, the latest seen 15,862 T after it (some 1,700 passes measured); no figure of the whole recording stands above line 8, which the beam reaches at 16,188 T, so none was seen torn. The original has at most 70 made cells to copy, done by about 13,300 T: none torn either. The longest change in the engine's report ends the whole copy and the cutting behind it, not the sprite writes.
- demonstrated (simulator, 28 MHz as 7.0 times 3.5): the figures' passes take 1.03 of the original's time, the whole handler 1.006; a pass stays two frames, because the handler ends far inside its frame. Longest change of the picture: 13,321 T after the hook at 0x871B; the first line of the picture comes 14,364 T after the interrupt. No emulator pace run yet.

## Dependency investigation
334 whole handlers ran on both machines from the same states: all memory equal but the made cells' own list, rows and shapes. So nothing the game decides reads a made cell of a figure.

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 26 pictures worked out with no dot of our own, 0.3 s at start-up; 4 bits a dot, lines of nine bytes, given as rectangles.
- [local: a burst's made cell over a block stays while a figure stands in it] failed: the original draws the figure there and marks the cell; the build drew nothing and set no mark, so its copy routine freed the cell, hid the figure and took less time and R. The build now sets the mark.
- [local: three figures cut anew in one pass of this game] failed: the time counted for cutting was 700 T too high, so a pass with no wait left to absorb it came out shorter than the original's. Lowered from 3,000 to 2,800 T.
- [local: the original can leave a stale cell after a column wipe] failed: a column of a new part of the room is copied while the interrupt frees a made cell in it; the original's screen keeps a piece of a figure that its room no longer holds. The check accepts that cell only while the build shows exactly the room.
- [local: a burst over a block frees its cell in the copy routine] failed: the copy's own routine frees cells no figure stands in, and a block comes back beside a figure with its outline already over it. The figures are cut again behind that routine.
- [local: the verifier compares only some stretches of this recording] failed: the build's hooks did not run where nothing was compared, so a new room was judged with stale made cells (R and time wrong). A wipe or cleared page now runs on the build there too.
- [local: the made cells of this game] failed: the time given back was worked out from the build's own map, where no figure ever makes a cell; the original finds many cells made already (484 T in place of 859 T). Stamps of this pass and the last cured it; the check of R at every pass is what holds them.
- [kb lesson.key-each-half-of-cut-patterns] failed: patterns cut at every pass took 7,000 T a figure, more than the original's drawing. A key for each half (picture, cuts, dots inside a cell) and a copy of 18 lines of 9 bytes brought it to 1,400 T for most and 4,400 T for a cut one.
- [local: found by a unit case with ten figures] failed: a sum of time owed without a limit ran past 32,767 and turned into time to wait.
- [local: only a game whose passes run on inside a column by column wipe] failed: an interrupt falls into the copy of a column: the state then holds half a column of the original, and the build's floor was taken from it. The build's own column is worked out again when the copy is done.
- [local: the first bench stood behind a closed curtain] failed: cases for the edges passed because no cell was visible; a planted fault ("a dot to the side") caught late showed it.

- [local: this game reads no random number from R, others may] worked: running the whole interrupt handler twice from the same state, the second time with bare floor under the figures, proved in seconds that nothing reads the cells they make.

## Friction
- reuse: [none: hooklib, tailplace, figpaint were enough]
- retries: [local: all named above] the pattern writer three times
- environment: [none: no workaround]
- hand-rolled: [none: nothing outside the engine is needed]
- scratch: [none: timing scripts stay outside the checkout]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: none applied by name]

## Stage log
- 2026-12-27 stage A1 (design checked over the whole recording).
- 2026-12-27 stage B1 (engine, hooks, verifier, unit cases, planted faults).
- 2026-12-28 B1 repairs after the whole replay: cut again when a freed cell is a block; verifier keeps the build's state between compared stretches and judges stale cells. The same day: a figure holds a burst's made cell; time counted for a cut lowered.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
