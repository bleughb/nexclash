# Rampage (Activision 1987, 48K; pictures made at start-up)

Techniques: none (no card applied: the game's screen stays its own, sprites stand where its plotter would have drawn).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. 

## Snapshot and start (0b)
- 48K, IM 1 (the ROM's routine; FRAMES counts the pass). Start file: the file a player has, `Rampage (1987)(Activision).z80` (MD5 71ebedd5337b6bb4a5fbd053c5fdb195), not the recording's start state (145 of its 147 chunks are in that state): all 55 hooked places hold the same bytes and the pictures, lists and planes made from the two are alike. No tape of the game was at hand: a tape start is not tried.
- Both builds carry Sinclair's 48K ROM: the random numbers (0xDA36) read ROM 0x0000-0x27FF, the noise 0xFF77 ROM 0x0001-0x00FA. The entries of the hooks lie in its free bytes from 0x386E.
- The tail stands at 0x5DD8 (zeros between the start's jump and the stack; 0x5DD8-0x5E0C: not read and not written in all 260,974 frames of the recording, `python -m nexclash.wholescan`). The list of a pass lies at 0x5B00-0x5BFF, the build's own RAM (site `scratch.area`; the build stores a pointer and 0xFF there): `python -m nexclash.wholescan` over all 260,974 frames: not used and not written.

## Patch plan
- Routine 0xD6C9: figure plotter. Evidence: 0xD721 LD (BC),A
- Routine 0xD604: screen copier. Evidence: 0xD688 LDI
- Routine 0xD5F8: attribute writer. Evidence: 0xD601 LDIR
- Routine 0xFB5B: character printer. Evidence: 0xFB80 LD (DE),A
- Render model: the game puts marked cells of a back buffer 0x6B00 back (0xD409), draws every figure into it (0xD6C9; 0xD7F6 turned) and copies it to the screen (0xD604).
- Chosen: none: own design: the plotter runs as it did, its 48 stores LD (BC),A are LD A,(BC) (7 T both, registers and flags the same); the hooks note picture, turned, column and row; the copy puts the list up as sprites.
- Design: design/design.json and design/model.py. Changed from it: tables and the copy's hook in pages of their own at slots 6 and 7; a monster of several pictures is one figure (60 groups), so no piece needs a variant; a shot keeps its light ring (its line alone would be one black dot, not to be seen on black).
- Figure plotters: none: 0xD6C9 (0xD7F6 turned) draws them into the back buffer 0x6B00, which 0xD604 copies to the screen
- Pictures: 164 figures (104 pictures, 60 groups) in 413 patterns, made at start-up from the game's own bytes (2.55 s at 28 MHz, over the aim of 1 s; a key pressed meanwhile is lost); 128 pattern places, the one unused longest goes first.
- Depth: the later drawn in front, as the game.
- Default 1: met: every figure the plotter gets is a sprite
- Default 2: met: city, texts and panel stay the game's own screen
- Default 3: met: the game's order of drawing
- Default 4: met: one fixed colour a kind, the artist's black line as the outline
- Default 5: met: the list is emptied where the game empties its buffer (0xD409, 0xF9FC) and at the program's start (0xDE01)
- Design asks: outlines
- See-through effect: no: the mask at 0xD71D clears a figure's whole body
- Clean scenery: not: the game composes its own buffer and it is kept
- Figure outline: shape: the artist's own black line; where the body reaches the edge with no line that dot is black; the paper ring outside the line is not shown. The option `No figure outlines` takes away only what the build adds (147 of 6,037 line dots over the 104 pictures): those dots show as body, the artist's line stays.
- Colours kept: #004800, #480000, #484800, #484848, #6D6D6D: owner 2026-12-31, "I like them all, and if no one else does, they can ask their agent to change it easily and cheaply with the sprite sheets !"
- Figure colours: George red, Lizzy green (the game's own energy bars), Ralph dark white; people, vehicles, explosions, shots yellow; the shrunk person bright white; helicopters dark white, far ones black. One colour a figure everywhere: in front of an energy bar a far helicopter stays black and a shot yellow (the original prints them in the bar's ink, a colour clash of its cells; not copied).
- Player figure: frame 5765, 96,144-135,175: George by the game's own draws at that frame (pictures 5, 15 and 21 at column 12-13, row 18-19); he stands in front of the trees
- Player colour: game ink 2, bright 0: George's energy bar is red; in the original he takes the colour of the cells he stands on
- Roles: body 1, inside 2 (the lines inside, a dark shade), outline 3; entries 4-15 free for painting.
- Blitter evaluation: not used: median 1 and at most 28 patterns (3,584 bytes) a pass, by the DMA at 28 MHz
- R: not kept: the game holds no LD A,R (the verify fails on one); the survey of the whole recording (`nexclash.survey --whole-recording --full`) finds no read of R, so the divergence check takes R as advisory.
- Picture 161 (a leg of Ralph): its third cell has a drawing and no mask, so the original shows a plain square beside his knee. The default leaves that cell out (profile: flaws; it also loses the cell's few ink dots), alone and in the three groups, and the line closes round the knee; the option `Original Ralph leg` keeps it. The four builds number their patterns alike: the options differ from the default in 224 and 3 bytes, none in common.
- New feature: Each monster in its own colour on every building
- New feature: Ralph's knee without the square beside it (option)
- New feature: Optional: no outline dots added by the build
- SD save: not added: the game loads and saves nothing in play (no call of the ROM's tape routines)
- Pace start: 700-715:S; 1500-1530:S
- Pace keys: O, P, Q, A, SPACE
- Pace pass: 0xDE77
- Look moment 1: frame 2431: George red on the street, Lizzy green climbing the yellow house, Ralph grey at the right, each solid; people in the windows yellow; two small helicopters black, one of them over the green bar, where the original's cannot be seen.
- Look moment 2: frame 3331: Ralph in front of Lizzy on the magenta house, both whole; the original's two are cut up by the cells' colours.
- Look moment 3: frame 4231: Ralph on the yellow house, Lizzy at the magenta one, two helicopters grey; the broken walls the same as the original's.
- Look moment 4: frame 5131: the magenta house wrecked as in the original; the tank yellow, a person light, Lizzy green at the right; a shot yellow on the road.
- Pace loop: 0xF92C: 1.0000 worked out over the recording: 461 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xFDD9: 1.0000 worked out over the recording: 1230 waits, 83 with hook work, 0 end a frame late
- Pace loop: 0xDEBC: 0.9893 a pass waits there for the sixth interrupt; the figure is the JNext speed test's, over passes that wait there

- Figure buffer: 0x6B00-0x82FF: drawn by 0xD6C9-0xD9FF; copied by 0xD409-0xD6C8, 0xF9FC-0xFA2F, 0xFB5B-0xFBC7, 0xFD86-0xFD9D: the figures are not stored in the back buffer, they are sprites; the scenery and the panel's letters are as the original's
- Speed revisit: 2026-12-31, pace 0.9840 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-31, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 16 figure(s), never read at any moment (first frame 2431 (build frame 2432) at (123, 12)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1531, (72, 96): look there); h not judged: the gaps of 17 of 20 figure(s), never told from the scenery in the sprite's place and pose (first frame 2431 (build frame 2432) at (187, 72)); 4 moments, pace 0.98 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-31, B2 passed on the agent-judged look (4 moments, pace 0.98 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- 24,000 frames: 3,225 copies, 29,317 draws, registers and memory as the original's, the sprite layer dot for dot as the original's plotter draws (6.6 million dots). All 38,933 passes of the recording from their lists of draws: the same, no figure without its sprite.
- 13,305 unit cases (every picture and group both ways round, ten places at every edge, the bars at every column, a full list, four speeds); 17 planted faults, all caught.
- Most in a pass: 39 draws, 59 sprites, 16 on a line, 41 patterns on show, 28 loaded.

## Pacing measurement
- Simulator, all passes in order: 0.9937; the 600 with most sprites 0.9736; worst 50 passes in a row 0.9712. T added a pass (3.5 MHz): median 6,399, at most 17,858.
- JNext speed test (plain beside build, the notes' keys): 0.9893 of the original over 231 updates in 1,429 frames of play, worst third 0.9843, slowest stretch 0.9687. The time goes in the copy's hook, which puts the figures up once a pass.

## Technique use
- [none: no card or probe used this stage]

## Lessons
- [local: at the divergence check; cost 3 runs; registers A differ at the return of hook 0xD84F] worked: declare the back buffer (`- Figure buffer:`), and keep the list of a pass as a block of the hook binary at `scratch.area`: the check then knows both as the build's own and asks whether the changed registers are dead.
- [local: at the check of the look; cost 1 runs; pictures 206 to 164, start-up 2.65 to 2.55 s] failed: copying the original's bar ink onto a far helicopter and a shot near a bar: it is the cells' colour clash, and turned the whole helicopter green over the sky; one colour a figure.
- [local: at the finished build; cost 1 runs; box() only sets bits, it cannot take them away] failed: clearing the flawed cell after it was read; the step that reads it sets no bit instead, so all builds keep one layout.
- [local: at the lists of pictures; cost 0 runs; a monster drawn as body, head and mouth] worked: the pieces of one figure that occur together are few (20 for each monster): each such group as one picture, patterns that come out alike kept once, gives one outline round all and fewer sprites than pieces with variants.
- [local: at the start-up pictures; cost 5 runs; 206 figures, when some were drawn for the bars, in 4.9 s] worked: read each picture once, dress it on the same canvas, work out only the new patterns of a group, and place the few odd edge dots by hand: 2.6 s.

## Stage log
- 2026-12-31: bar pictures removed (one colour a figure); divergence check passes; look: items c and g left are faults of the checker (a figure cut by the screen edge, two figures joined, an energy bar that shortened).
- 2026-12-30: engine built from the checked design.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Friction
- reuse: [local: at hooks; cost not measured; the engine is its own, the start-up pictures' steps and the figure outline option are the toolkit's]
- retries: [local: at finishing; cost 2 runs; the survey for the knowledge entry over 15,000 frames did not end in the short runs, 3,000 frames were used]
- environment: [local: at finishing; cost 1 attempts; the machine was busy and heavy runs waited for a place]
- hand-rolled: [none: nothing the toolkit offers was rebuilt]
- scratch: [none: the helper scripts only call the toolkit's own functions]

## Lesson use
- [none: the list of lessons was read at the design; which of them changed it was not noted]
