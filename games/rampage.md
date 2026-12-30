# Rampage (Activision 1987, 48K; pictures made at start-up)

Techniques: none (no card applied: the game's screen stays its own, sprites stand where its plotter would have drawn).

## Next session
Stage: B1, engine built and checked on cut recordings. Next: the whole recording, emulator pictures, the evidence record.

## Snapshot and start (0b)
- 48K, IM 1 (the ROM's routine; FRAMES counts the pass). Start file: the recording's own start state. The state a tape load ends in is not a proven running game yet.
- Both builds carry Sinclair's 48K ROM: the random numbers (0xDA36) read ROM 0x0000-0x27FF, the noise 0xFF77 ROM 0x0001-0x00FA. The entries of the hooks lie in its free bytes from 0x386E.
- The tail stands at 0x5DD8 (zeros between the start's jump and the stack). The list of a pass lies at 0x5B00-0x5BFF.

## Patch plan
- Routine 0xD6C9: figure plotter. Evidence: 0xD721 LD (BC),A
- Routine 0xD604: screen copier. Evidence: 0xD688 LDI
- Routine 0xD5F8: attribute writer. Evidence: 0xD601 LDIR
- Routine 0xFB5B: character printer, into the buffer. Evidence: 0xFB80
- Render model: the game puts marked cells of a back buffer 0x6B00 back (0xD409), draws every figure into it (0xD6C9; 0xD7F6 turned) and copies it to the screen (0xD604).
- Chosen: none: own design: the plotter runs as it did, its 48 stores LD (BC),A are LD A,(BC) (7 T both, registers and flags the same); the hooks note picture, turned, column and row; the copy puts the list up as sprites.
- Design: design/design.json and design/model.py. Changed from it: tables and the copy's hook in pages of their own at slots 6 and 7; a monster of several pictures is one figure (60 groups), so no piece needs a variant; a shot keeps its light ring (its line alone would be one black dot, not to be seen on black).
- Figure plotters: 0xD6C9-0xD97D: both ways in, plain and turned
- Pictures: 206 figures (104 pictures, 60 groups, 42 in front of an energy bar) in 454 patterns, made at start-up from the game's own bytes (2.6 s); 128 pattern places, the one unused longest goes first.
- Depth: the later drawn in front, as the game.
- Default 1: met: every figure the plotter gets is a sprite
- Default 2: met: city, texts and panel stay the game's own screen
- Default 3: met: the game's order of drawing
- Default 4: met: one fixed colour a kind, the artist's black line as the outline
- Default 5: met: the list is emptied where the game empties its buffer (0xD409, 0xF9FC) and at the program's start (0xDE01)
- Design asks: outlines
- See-through effect: no: the mask at 0xD71D clears a figure's whole body
- Clean scenery: not: the game composes its own buffer and it is kept
- Figure outline: shape: the artist's own black line; where the body reaches the edge with no line that dot is black; the paper ring outside the line is not shown
- Figure colours: George red, Lizzy green (the game's own energy bars), Ralph dark white; people, vehicles, explosions, shots yellow; the shrunk person bright white; helicopters dark white, far ones black. In front of an energy bar a far helicopter or shot takes the bar's ink, as in the original.
- Player colour: game ink 2, bright 0: George's energy bar is red; in the original he takes the colour of the cells he stands on
- Roles: body 1, inside 2 (the lines inside, a dark shade), outline 3; entries 4-15 free for painting (5-7 the bars' inks at far helicopters and shots).
- Blitter evaluation: not used: median 1 and at most 28 patterns (3,584 bytes) a pass, by the DMA at 28 MHz
- R: not kept: the game holds no LD A,R (the verify fails on one).
- Picture 161 (a leg of Ralph): one cell of 8 x 8 dots has a drawing and no mask, so the original shows a plain square beside his knee, and so does the build. Not decided: leave it out with an option for the original look.
- New feature: Each monster in its own colour on every building
- SD save: not added: the game loads and saves nothing in play (no call of the ROM's tape routines)
- Pace start: 700-715:S
- Pace pass: 0xDE77

## Results
- 24,000 frames: 3,225 copies, 29,317 draws, registers and memory as the original's, the sprite layer dot for dot as the original's plotter draws (6.6 million dots). All 38,933 passes of the recording from their lists of draws: the same, no figure without its sprite.
- 13,305 unit cases (every picture and group both ways round, ten places at every edge, the bars at every column, a full list, four speeds); 16 planted faults, all caught.
- Most in a pass: 39 draws, 59 sprites, 16 on a line, 41 patterns on show, 28 loaded.

## Pacing measurement
- Simulator, all passes in order: 0.9937; the 600 with most sprites 0.9736; worst 50 passes in a row 0.9712. T added a pass (3.5 MHz): median 6,399, at most 17,858. No emulator run yet.

## Lessons
- [local: at the lists of pictures; cost 0 runs; a monster drawn as body, head and mouth] worked: the pieces of one figure that occur together are few (20 for each monster): each such group as one picture, patterns that come out alike kept once, gives one outline round all and fewer sprites than pieces with variants.
- [local: at the start-up pictures; cost 5 runs; 206 figures in 4.9 s] worked: read each picture once, dress it on the same canvas, work out only the new patterns of a group, and place the few odd edge dots by hand: 2.6 s.

## Stage log
- 2026-12-30: engine built from the checked design.
