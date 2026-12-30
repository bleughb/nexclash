# Mag the Magician (48K, maze adventure of 42 rooms, Radastan, 2017)

Techniques: `patch.figure-glide`, `patch.whole-altrom-image`, `patch.restore-speed`

## Next session
Stage: B2 passed 2026-12-30 (beta). Next: a test on a board; B3 is optional. Inputs: mag_the_magician.z80 (made from the tape with `nexclash.tape2snap`), mag_the_magician.rzx (14,718 frames, one game to its end).

## Snapshot and start (0b)
48K, PC 0x0038 (an interrupt is about to run), resumes at 0x9D8C (its key wait), IM 1, SP 0x5E29, border 0; the game has loaded and waits for a key. Plain-.nex boot: simulated boot OK (tail 0x5B00, converter default, checked safe). The recording was made on the tape file whose code block is 21,870 bytes; its start differs from this file in 24 bytes of stack, clock and unused memory.
- Other files of the game: a second tape image and a cartridge ROM are other builds of the program (4,779 of 21,870 code bytes alike in the first; about half in the second): other addresses, not taken by this engine.
- Recording proof: 64/67 chunks of m2.z80 in the recording's start RAM (96%; needs 34): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes: the player and up to two creatures a room (troll, green knight, skeleton), 16 x 16 dots, a step of 8 dots every 4 frames. GATE: CHECK, 1 CALL site never reached.
- Open call 33229 -> 27783 (0x81CD -> 0x6C87): none. Puts back a tile of scenery beside the player (the picture's address is 0x5F8A + 36 x the map's cell, 0x81BB-0x81C9), as the calls round it do. Disposition: fallback: the CALL is the game's own, unhooked: it draws scenery on the screen as the original does; no figure can come from it
- Machine-played calls: 0 (the recording is a person's play)
- Later parts: none: the state holds the tape's only code block (21,870 bytes); nothing loads later
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: every key is read twice, as a letter (Q, A, O, P) and as a digit (4, 3, 1, 2; 5 beside Space): the Sinclair joystick 2 of the original; the recording was played on the digits
- observed: all pictures are opaque tiles of 16 x 16 dots with four colour cells (36 bytes, table 0x5F8A, the player's four at 0x5EFA), drawn at any colour cell by 0x6C87 (row, column, address on the stack); 1,409 T, 1,419 when the lower half stands in the next third
- observed: the main loop 0x7E87 is 4 frames long in 3,061 of 3,150 passes: keys and the player's step (0x83BF), HALT, HALT, the creatures (0x8E27), hits (0x8903), HALT; the rest are changes of room (14 to 16 frames)
- observed: before a figure is drawn at its new place the game draws the scenery back itself: tiles for the player (0x7F82), black strips for the creatures (0x6CE8, 0x6DA1), which walk over empty cells only
- observed: the player is drawn over scenery (grass, stones) in 180 of 793 drawings: a black box in the original
- observed: the fade 0x6C28 takes one from every ink 16 times, 2.2 frames each; it runs at a start, at the last life's end and at the won game
- inferred: no HALT is met late: at least 4,000 T are left before each
- unknown: nothing the build needs

## Patch plan (STANDARD 4-5)
- Routine 0x6C87: figure plotter. Evidence: 0x6CCB LDI
- Routine 0x6CE8: erase. Evidence: 0x6D3A LDI
- Routine 0x6DA1: erase. Evidence: 0x6DDE LDI
- Routine 0x6C28: attribute writer. Evidence: 0x6C4D LD (HL),A
- Figure plotters: 0x6C87-0x6CE6, 0x6CE8-0x6DE8: the tile drawer, and the two strips that wipe a creature's old place just before its next drawing (called only from the creatures' code, 0x8EFE-0x92D4)
- Chosen: patch.figure-glide (steps of 8 dots every 4 frames, pace frame-wait), patch.whole-altrom-image (the ROM's interrupt routine runs once a frame), patch.restore-speed (28 MHz in the hooks). Rejected: patch.clean-scenery (the game puts its scenery back itself).
- Design: nine CALLs that draw a figure (player 0x7E81, 0x87EA, 0x8803, 0x9D6B, 0x9D84; first creature 0x904E, 0x9076; second 0x9313, 0x933B) set a sprite's goal and picture and draw nothing; the time of the tile is waited out. Three CALLs that draw a room's tiles (0x9880, 0x98A3, 0x98D7) take a sprite away as soon as a tile goes over it, and turn a creature's first picture, a tile of the room, into its sprite over an empty tile. 0x6C2A (the fade's step) fades the sprites' colours. The ROM's interrupt routine moves every sprite 2 dots a frame towards its goal, above the picture.
- Sprites: 3 figures of 32 x 32 dots (the tile with room for its outline), 12 sprites, 40 patterns, all made at start-up; clipped to the room, x 48-207, y 32-159
- Depth: draw order kept: the player, the first creature, the second in front
- Default 1: not covered: the call at 0x81CD draws a tile of scenery (tile 0, 0x5F8A, beside the player), no figure, and no run reached it: it stays as the game draws it. Every call that draws a figure is hooked: player and creatures are solid sprites
- Default 2: met: rooms, water and flames that move in their place, things to take, panel, title and end pages stay on the ULA
- Default 3: met: draw order kept: the second creature over the first over the player
- Default 4: met: each figure has the fixed colours of its own tile, taken from the game's picture data: player bright white; troll and knight bright and dark green, the troll's feet red; skeleton cyan and white; no cell of the screen is read
- Default 5: met: a figure is shown as long as the original shows it; in the fade it goes through the inks with the room
- See-through effect: no: 0 figure plotters draw the scenery through a figure; tiles are opaque
- Figure colours: game: player, troll, knight, skeleton: each has the fixed colours of its own tile; only the game's fade 0x6C28 changes them, one ink down a step with the whole room (white, yellow, cyan, ... black), as the original does
- Player colour: game ink 7, bright 1: the four colours of each of its pictures are 0x47
- Player figure: frame 864, 160,96-175,111: the small wizard, the only figure the keys move, drawn at 0x87EA, 0x8803, 0x9D6B, 0x9D84
- Figure outline: shape: 1 pixel, up / down / left / right, black, the paper of every tile and of the room; NXC option `No figure outlines`, off
- Figure mask: none
- Clean scenery: not: the game draws the scenery back itself, tile by tile
- Attribute squares: none: the black boxes and white cells the figures laid over the scenery are gone
- New feature: Figures glide smoothly, 2 dots a frame
- New feature: No black box round the figures on grass and stones
- NXC options: `Original steps` (no gliding), `No figure outlines`
- Draws 0x6C87: every other CALL of it draws scenery, things, panel or pages: stays
- Draws 0x6C18-0x6C25: the screen cleared: stays
- Hide 0x98A3: the original shows a creature of the last room until the new room's tiles go over it (up to 10 frames); the build takes it away then or, when the new room's creature comes first, at once
- Hide 0x6C2A: the fade: black on black from its eighth step
- Event room change: the room is drawn over the old one tile by tile, figures go with the tiles
- Event lost life: a flash of the border (0x8880), the room drawn anew, the player at the door
- Event game over: the fade (0x887B), the title, a new game with Space
- Event ending: the fade (0x7EDD), then a page of tiles: figures none
- Event pause: none. Event box: none. Event level end: none.
- Event pick-up: its tile is drawn empty, figures stay
- Reads its own picture: no: hits and ways are found in the map (0xBB80) and the places (0xBB72-0xBB7D); only the fade reads colours, to change them
- Controls: Q (or 4) up, A (or 3) down, O (or 1) left, P (or 2) right, SPACE (or 5) start
- Joystick: sinclair2: the game reads 1 to 5 beside its letters (0x83F4 reads row 0xF7FE, bit 3 = up); the recording was played on them
- Design check faults: the step plants its faults in figures drawn anew every pass; here a figure stands on the screen until it moves, so it finds none. The engine's own 16 planted faults (tiles still drawn, sprites left on, a step short, wrong pattern, time not given back) are all caught
- Design check edges: no figure can leave the room: rows 4 to 19 and columns 6 to 25 of cells are its 160 x 128 dots, a frame of tiles stands round them, and the map (0xBB80) stops a step out of it or changes the room; 0 of 6,074 drawings lie outside; ink = paper never
- Design check kinds: figures stand still on the screen between the two addresses, so none is seen as drawn there; the kinds come from the picture tables 0x5EFA (player), 0x67B2 (troll), 0x67FA (knight), 0x6842 (skeleton), looked at in identity.png, all ten right
- Design check hidden: three ways off, each followed by the build: the strips 0x6CE8 / 0x6DA1 and the tiles 0x7F82 before a figure's next drawing (the sprite glides on), the room's own tiles over it (0x9880, 0x98A3, 0x98D7: off), the fade 0x6C2A (off when black)
- Design check list: the game has no list; a figure that stands is not drawn again (player 4,865 passes, creatures 2,024). The sprite stays on until its next drawing, a room's tile over it or the fade
- Design asks: none
- Not understood: none. LD A,R: none runs.
- Blitter evaluation: not used: a drawing sets one record of 16 bytes; nothing is copied in play, the ten pictures are loaded once at the start
- Pace start: 60-70:SPACE; 300-310:SPACE
- Pace keys: O, P, Q, A
- Pace pass: 0x7E87
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 599, (104, 134): look there); f not judged: the notes say the game sets the colours of player, troll, knight, skeleton: 1 figure(s) change colour (one figure in two colours at different times: #FFFFFF at frame 371 (136, 104), #00B6B6 at frame 1040 (104, 112)); h not judged: the gaps of 1 of 2 figure(s), never told from the scenery in the sprite's place and pose (first frame 611 (build frame 605) at (146, 70)); 4 moments, pace 1.00 (simulator; emulator 1.0008); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0008); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Files: `asm/mag_the_magician_hooks.asm`, `docs/profiles/mag_the_magician.json`, `docs/sites/mag_the_magician.json`, `nexclash/mag_the_magician.py`. Hooks: 286 bytes in the ROM image from 0x386E, one page in slot 6 while a hook runs; three bytes at 0x0038 of the ROM image jump to the interrupt hook, whose end runs what stood there (`rom_paths_known`)
- Memory the build uses for itself in the game's: the start-up tail 0x5B00-0x5B34 (printer buffer), all zero in the file and never read

## Results
- MD5: plain 6a1494e2ea50a1b4d24828d19ac977bf, sprites 0ac73893a585706224767b51ae0e05ba, no outlines a330c2816011c6fb33ceb5c31faa3f66, original steps 5c06506defac52acc9e27a2d0b4fd997
- Whole recording (14,718 frames, one game to its end, 3,151 passes), original and build whole and in step: registers, all memory, 6,239,359 figure dots and 4,095 whole pictures equal; 6,074 drawings held against the original's own screen
- Visible colour cells: method: the finished picture after every interrupt; checked 30,200; cells still holding a figure's colour 0; in the original 30,200
- Scenes the recording does not show: all 42 rooms, a life lost in each, three lost games with their fade (5,538 frames, 2,713 whole pictures): equal
- Unit cases: 180 new figures, 1,296 steps frame by frame, 1,187 interrupts inside a hook, 288 fades. 16 of 16 planted faults caught
- Pace: 0.9997 of the original in JNext (356 updates, worst third 0.9992); with two creatures on show a pass is 279,552 T in both, one interrupt a frame
- CSpect, this build answered with the recording's keys: the first 1,934 passes (then stopped for time), looked at up to pass 1,100: 3 books, creatures, houses, rivers, right at the six places looked at (its debugger was used to answer the key reads)
- MAME 0.289, this build and the plain one answered with the recording's keys: both play the whole game to the won page; 24 moments at the same pass side by side show the same rooms, figures, places and colours. MAME runs it slower (0.88 over the game): it loses interrupts at the hooks' speed switch (Lessons)

- Look moment 1: forest room with two skeletons and the player, all solid with a thin black edge, cyan and white as in the original; they stand a step or two further on because the frames are 6 apart
- Look moment 2: first room, 1 life left, the player bright white and whole among the plants, no box round it, scenery as the original
- Look moment 3: black in both: the end of the fade after the last life, no figure left on it
- Look moment 4: first room again in the new game, 3 lives, player white beside the bush, nothing left of the game before

## Hardware checklist (not yet run on a board)
- [ ] the default build starts, Space starts a game
- [ ] player and creatures glide evenly, solid, no box round them, no flicker
- [ ] a room change and a lost life leave no figure behind
- [ ] game over: the figures fade with the room; the title and a new game are clean
- [ ] menu: "Original steps", "No figure outlines", "Joystick: Sinclair 2" each do as they say
- [ ] speed and sound as the original

## Lessons
- [kb lesson.screen-reading-loop-breaks-lock-step] failed: the first whole replay in step stopped at frame 14,275 of 14,718: the fade's loop skips an instruction for a black cell, and a figure's cells are black in the build. Cost: one run. Warning sign: the survey names 0x6C30 as a reader of the colours
- [kb lesson.start-up-recipe-worked-out-by-content] failed: the recipe found by itself solved 6 of 10 pictures and took three minutes; tiles with another colour in each of their four cells were left. Written by hand, one read for each cell's eight bytes, all ten are made in 0.2 s
- [local: at B1's first replay in step; cost 2 runs; compiled C reserves its variables on the stack without writing them] failed: memory and BC differed at a few places of the first replay: the game takes room on the stack without writing it, so it holds what was dead below SP, where a hook had been. The verify follows those bytes: no value of them is used
- [kb lesson.figure-glide-whole-cell-games] worked: goals set by the drawing hooks, every sprite moved and written in the frame interrupt: steps of 8 dots in 4 frames become an even 2 dots a frame, no upload in play
- [kb lesson.mame-speed-switch-loses-interrupts] failed: in MAME 0.289 the build made 0.88 of the original's passes, 5 to 7 frames each with creatures on show, and 0.9997 in JNext. MAME's own time went back by 18,600 T across one hook and the next frame interrupt was lost (279,552 T a pass in JNext, in both builds). The hooks' switch to 28 MHz was the cause: with that alone taken out every pass is 4 frames again. Cost: 5 runs
- [kb lesson.replay-by-key-read] worked: the recording answered at the game's own key reads plays the whole game to its end in an emulator, whatever its start or pace; keys pressed by frame went another way within 700 frames
- [local: here the room's own tile loop draws the creatures first] worked: one hook at the loop's CALL both turns a creature's tile into its sprite and takes the last room's sprites away where the new room is drawn over them

## Friction
- reuse: [doc docs/ENGINE_CONTRACT.md §Hook library (new engines; old ones keep theirs)]: hlib_speed as it is
- retries: [local: at the notes and window checks of A0 and B1; cost 4 runs; a template left unfilled, a lesson's area, an address given where a range is asked, and the creatures' erasers left out of `Figure plotters`]
- retries: [repair: tools/runner.py `_b1_own` asks for a `.git` folder; in a git worktree `.git` is a file, so the own-files test says "no git history"; run through a wrapper that answers for that one path]
- environment: [local: at the emulator and replay runs; cost not measured; the computer was busy with other work, so runs took two to three times as long]
- hand-rolled: [local: scripts that answer the game's key reads in MAME and CSpect; the method is lesson.replay-by-key-read; cost about 1 h]
- scratch: [none: scratch scripts outside the checkout, dropped]

## Technique use
- patch.figure-glide: used
- patch.whole-altrom-image: used
- patch.restore-speed: used

## Lesson use
- lesson.figure-glide-whole-cell-games: used
- lesson.fades-need-sprites-off: used

## Stage log
- 2026-12-30 stage 0 (intake: survey, gate, notes).
- 2026-12-30 stage B2 (full verify, look, pace; JNext, MAME and CSpect on the exact build; beta).
