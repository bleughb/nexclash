# roller_coaster (Elite Systems 1986, 128K, flip-screen platform game, XOR figures)

Techniques: none (no card applied as a recipe: the game's screen stays its own; a second screen without the figures is shown under ready-made sprites).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Looked at in JNext and OverSpec.

## Snapshot and start (0b)
- Snapshot code: keep the recording: its 7 differing bytes are run-time state, not a patch (operands of LD B,n the game writes: 0xB300, 0xB406, 0xB6B4, 0xB6D2, 0xB6D6, 0xB721, 0xB73D).
- 128K, ROM 1 and bank 0; IM 1 with DI (every patched place runs with interrupts off), SP 0x60D0. Plain .nex: the 128K's own ROMs as its alternate ROM; 0x5B00-0x5BFF is read by the game and kept.
- Hook entries: 82 bytes in the zeros behind ROM 1's keypad code (0x3C97), the start-up register block moved to 0x3CEC (inside the keypad code is not free, rom_paths shows it).
- Recording proof: 141 of 160 chunks of the file to process (Roller Coaster (1986)(Elite Systems).z80) are in the recording's start RAM.
- Recorded machine: the game reads ROM bytes as pictures (moving lines, 0x07D0-0x0BCF and 0x3A98-0x3B0F). ROM 1 of the 128K differs from the 48K ROM at 0x3A98-0x3B0F: on a 48K those lines are solid bars. This build shows and plays the 128K's.

## Suitability and coverage (stage 0)
- Moving figures: yes (the player, ride cars, carts, lines). GATE: OK, every CALL site to the top plot routines in code that ran was reached (first 15,000 frames).
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xAB18: figure plotter. Evidence: 0xB6C5 LD (HL),A
- Routine 0xB522: attribute writer. Evidence: 0xB536 LD (HL),E
- Routine 0xA110: rectangle filler. Evidence: 0xA143 LD (HL),A
- Routine 0x9640: pixel plotter. Evidence: 0x9653 LD (HL),A
- Render model: the figure routine 0xAB18 XORs one object's old picture off and its new one on, straight on the screen (record 0xAFC8: +0 colour, +2 address, +4 shift, +5 picture, +9/+11/+12 the old ones); the game reads dots and colours back from the screen.
- Chosen: none: no card shows figures over a second screen for a game that reads its own screen. Rejected: render.clean-back-buffer (the game has no back buffer to take the clean rows from).
- Design: bank 5 stays the game's, byte for byte. Bank 7 is shown (NextReg 0x69): copied when a room stands (first figure call after the clear 0xA110), a ride that stood as drawn is XORed out of it at its first move, a taken bag too; at every pass its colours follow the screen except where a figure's own paint lies (the colour under it is kept), and a quarter of the panel's lines is copied. Sprites go on show once a pass of the main loop (0x84D3) and once a step of a jump or a fall: the jump and the fall run in loops of their own (0x86F6, 0x9088, 0x943E, 0x8CBE), whose steps all end in the wait 0x899E, hooked too (a ride's first move at once). The main loop can also go from its rides' step (0x8530) straight into a jump with no pass between (at once after a fall), and the figures move twice more before the first wait: the head of the jump's loop (0x8CBA) puts the sprites too. While the game's own screen is shown, its figures on it, no sprite is put: not before a new room's first pass (a room can flash before it) and not after the death splash until the next pass. The death splash and game over show the game's own screen.
- Figure plotters: 0xA1CF-0xA20F: the XOR plotter of up to 3 shifted bytes, 0xB0CC-0xB10D: of long lines, 0xB6B0-0xB6F9: unshifted big pictures, 0xB6FB-0xB75E: shifted big pictures
- Drawn over figures: 0x891C-0x8950: takes the player's lowest lines off and on again to look at the dots, the sprite stays
- Pictures: 182 ready-made (body, inside, outline as palette entries of their own; 431 patterns), loaded into the pattern memory as needed.
- Depth: rides and lines, then the player, the cart in front.
- Scenery in front: the game keeps two colours a room (0x5B12, 0x5B13) from its painter; those cells are its scenery. An XORed figure there takes the cell's colours and is part of the drawing. Cut: a protected cell with 16 of 64 dots or more (water, waterfall, rock, bricks, planks, girders, bags) hides the figure whole; with fewer (lines, fringes) by its own dots; empty, not at all. Judged on the room when it stands, a bag's cell empty once taken; the waterfall moves by FLASH only, so the cut holds.
- Census (whole recording, 87,793 passes, 100 rooms, 348 room+kind pairs, 30,316 room+kind+cell places): never hidden 29,205, always 1,018, sometimes 93 (lines cells, bags taken); 79 rooms and 32 kinds have a hidden place. Every protected cell with a drawing cuts (judged depth; the drop ride's tower hides its own canopy rings too). Where a cell is NOT protected, a figure XORed into scenery the painter did not recolour merges with it (frame 77060: the player before the carousel): the original's clash, not depth, and the figure stays whole.
- Cut copies: a sprite over front cells is a copy of its piece with those dots out, keyed by the dots in the cell and which cells (by the place where lines hide), kept in the 128 pattern places; wholly hidden pieces are not put. Where 4 or more sprites are cut in a draw, the figure routine runs at 14 MHz in three calls of seven, else 7 MHz.
- Default 1: met: every object the figure routine and the cart plotter draw is a sprite from ready-made pictures
- Default 2: met: rooms, text, bags and panel stay on the ULA (the second screen)
- Default 3: met: XOR has no order; chosen: cart before player before the rest
- Default 4: met: each object the ink of its own colour byte, never read from the screen; player yellow
- Default 5: met: a figure shows while the game's picture of it stands; ink = paper has no sprite
- Design asks: outlines, colour differs
- See-through effect: no: every figure is XORed with no mask (0xA1E3 XOR (HL)); over scenery and over each other that garbles both, how the plotter draws and no designed effect; here a figure is solid, its open gaps show the room
- Clean scenery: not: the rooms are drawn by code with the rides already in them
- Player figure: frame 1163, 24,112-31,127: record picture 0x7D00-0x7D70, seen in the look sheet
- Figure outline: shape: 1 pixel up, down, left, right, black (the play area's background); option "No figure outlines"
- Player colour: game ink 6, bright 1: the game paints his cells with 0x5B0D (0x46, at times 0x06); shown bright yellow
- Figure colours: by type: the record's ink byte (+0; 0x63: the player's 0x5B0D, the ride's 0x5B25, the pig its last). The pig's cyan (picture 0xE16C and its three others) is fixed. The turning posts (0xD900-0xD930) keep bright white: the original shows it over black in the log flume room (recording frame 5001). Where the original protects a cell from the paint (0x5B12, 0x5B13) and draws in it, the sprite is cut (Scenery in front); over an empty protected cell it keeps its own colour.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each sixteen are free for painting.
- Speed: the attribute painter runs at 28 MHz and the figure routine at 7 MHz in two calls of three (no port and no sound in either); that pays the hooks.
- Blitter evaluation: not used because a hook copies 768 colour bytes and 384 panel bytes a pass, under 3 % of a pass
- New feature: Solid figures over the scenery, no colour clash
- New feature: Figure outlines (option: none)
- Joystick: none: the game reads its joystick port itself (0xE617 IN D,(C), port 31)
- Pace start: 300-310:ENTER
- Pace keys: O, P
- Pace pass: 0x84D3
- Pace third: quiet 0.5279: drift: the recorded keys, updates 0 to 90 take the same time in both (within 10 % a stretch of ten); from update 90 on two different games: the original is in long jumps or falls (90 to 140, up to 5 times a walking pass) where the build walks, the build in one at 140 to 150; walking passes cost the same later too
- How late a sprite is: a slow pass of the game's own moves the player up to 6 times in 5 frames before its next step; the sprite follows once a step (JNext: 5 of 6,000 frames of play 4 frames late or more; before the repair 636).
- Look moment 1: the start room (two waterfalls): stalls, huts, palms and signs as the original's; the player yellow and whole at the blue stall, in the original at the first one in the stall's colours; the hippo in the water solid cyan and further right, in the original a white patch in the waves (another moment of its walk); the fish each in a colour of their own.
- Look moment 2: the log flume room: ride, barrels, planks and stall as the original's; the player yellow and whole at the left; the red cart tumbles down the slope, in the original it still stands at the top; the white figure half out of its barrel, in the original only the tip (another moment of its bounce).
- Look moment 3: the start room again: the player yellow and whole at the last stall, in the original red and lost in the stall's cells; the hippo solid cyan at the same end of the water where the original has a white patch.
- Look moment 4: the log flume room again: the cart red and whole lower on the slope, in the original at the top; the barrel clean with the figure's tip over it, in the original scribbled over in yellow; everything else the same.
- Pace: JNext against the plain build, 3 of 7 calls of the figure plotter at 14 MHz: standing in the start room 0.991, the log flume room 1.015, walking between the two 1.033 and 1.019; the emulator meter over its whole run 1.032. With 4 of 7 calls the walk was up to 1.06, too fast. Other rooms not measured. Jumps and falls (JNext, 40 jumps by key, 352 steps): 1.03 of the original's time a step; in random play through 22 rooms 0.99. Before the repair of 2026-12-30 they ran at 1.31.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Runs fast: 2026-12-30, ratio 1.0213 (emulator) is above 1.02: the game runs faster than the original (the overall timing rule); hold it to the original's time with a pace window round the code that got faster
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 13 figure(s), never read at any moment (first frame 911 (build frame 922) at (179, 71)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 325, (78, 110): look there); e not judged: not comparable at frame 611 (build frame 648): the game takes its figures' places from its timing and the two pictures are in different states (the original shows figures the build has no sprite on, and the other way round): a sprite left behind cannot be told there; compare the pictures; g not judged: 2 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 911 (build frame 922), cell (22, 6)): the figure's own square, or scenery? Look; h not judged: the gaps of 13 of 15 figure(s), never told from the scenery in the sprite's place and pose (first frame 611 (build frame 648) at (37, 126)); 2 figure(s) with a closed plain region, body or hole? Look (frame 911 (build frame 922): the figure at (175, 61), 2,2-15,15 in it: `- Figure mask: NAME frame all 2,2-15,15 hole|body: <evidence>` settles it); 4 moments, pace 1.02 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.02 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Observations (basis; scope: this recording)
- observed: a moving cart is painted by a second painter (0xA794, entered at 0xA79A by CALL 0x9625 in 0x9600) over the scenery; the game saves the colours under it at 0x8D36 (0x9F60) and puts them back (0xA7F8). Left unhooked it reddened the scenery on the second screen; its cells are held like any figure paint.
- observed: at most 12 figures and about 70 sprites (designer's census); a wrap over the right edge (column 31 to column 0, by address) never happens.
- observed: the right-edge wrap is placed 8 lines lower; the game's address rule differs in character rows 7 and 15 (lines 56-63, 120-127). Never seen in play.
- not seen: game over (0x8F1E never runs in the recording).
- Since 1.1 the sprite patterns are made at start-up (2.7 s) from your own copy: the recipe is written by hand beside
  look() in the engine (picture_recipe); the file carries no pictures (nexclash.derived: pictures 0).

## Lessons
- [kb lesson.protected-colours-mark-scenery-in-front: ask at the design which scenery is drawn after the figures] failed: the old check passed because its model compared sprites with the list's whole pictures, never with what the original shows where scenery is in front.
- [local: at the JNext pace step; cost 4 runs; a cut copy a new place] failed: a cut copy made anew at each new place gave pace 0.55; keys by cell dots and cells, a sum to find them and three row masks a copy brought it back with a faster figure routine.
- [local: at the whole verify; cost 1 whole run; the held list cut from 256 to 192 cells to make code room] failed: 250 cells are held at once (frame 19684); quick runs never reach it. The list now holds every play cell (576, in page 15) and the verify fails by name when it is full; the most held is counted.
- [local: restored attribute clash by following the game's own paints] worked: a second screen whose colours follow the screen except under figure paint.
- [local: at the pace step; cost 3 runs; all hooks at 3.5 MHz with a full sprite list per figure call] failed: pace 0.82; showing the sprites once a pass and running the game's plotter faster gave 1.00.

- [local: the checker's colour model named the same two painters as the build and passed; a check against the game's own store of covered colours (0x8D36) sees an unknown painter] worked: judge held colours by what the game itself saves, too.
- [local: found by eye in emulator pictures 3 frames apart at a room change, after a whole verify] failed: the second screen was shown when its dots were copied; its colours came at the next pass, so a new room stood for some frames in the last one's colours. Now the pass shows it, and the verify fails when it is shown sooner.

- [kb lesson.sprites-follow-in-every-loop] failed: the sprites were put once a pass of the main loop only; the jump and the fall run in loops of their own, up to 30 figure moves without it (a figure two moves or more ahead of its sprite in 26,887 of 161,553 recorded frames; 5,647 now, 6 moves at most, the game's own double moves in a pass): figures stood still, and in a new room (962 frames) they were seen twice, on the game's own screen and as sprites of the first moment. JNext and OverSpec show it alike: the build's fault, no emulator's.
- [local: at the look check of the emulator pictures; cost 2 whole runs; the verify compared the pictures at 0x84D3 alone, the very place where the build refreshes them, so the model of the sprites was right each time it was asked and the whole recording passed] failed: it now follows the original's own figure calls: more than 6 moves or 6 frames before the sprites are put again fails by name, and so does a sprite beside the game's own screen. The old build fails within 200 frames.
- [local: at the 1.1 pictures; cost 1 run; hand-written start-up recipe] failed: a picture 226 dots wide does not fit the maker's canvas; the moving lines are made one pattern at a time from the bytes that reach it.

## Friction
- reuse: [local: the hook page and verifier scheme of technician_ted] taken over; the second screen is new.
- retries: [local: at B1 assembly; cost 2 attempts; sjasmplus ends a local label scope at a marker label] one assembly round lost.
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: at speedtest.py --pair; cost 1 run; it could not pair the two runs] passes were counted by a JNext script.
- scratch: [local: JNext pass counter] would help games whose runs drift apart.

## Technique use
- [none: no card applied]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-28 A1 and B1: design checked, hooks built, plain and sprite builds start in OverSpec and JNext.
- 2026-12-29 repair: the cart's painter at 0xA79A hooked (engine, checker, planted faults); the colour copy to bank 7 no longer shows a held paint between copy and correction (the look check caught it at one frame).
- 2026-12-29 repair: scenery in front hides figures (engine, checker's model of it, unit cases, five planted faults); census over the whole recording.
- 2026-12-29 repair: the held-paint list overflowed in the whole run (65 passes); 576 cells in page 15, overflow fails by name, planted fault.
- 2026-12-30 repair: figures seen twice in a new room and frozen in jumps and falls: the wait of such a step (0x899E) hooked; the checker follows the original's figure calls; three planted faults more.
- 2026-12-30 repair: two single moments of the whole recording: a jump begun straight after a fall (0x8CBA hooked: of the rides' step's 13 callers, 12 end in the wait and the 13th is this way), and a flash before a new room's first pass put two sprites on the game's own screen (no sprite is put while it is shown, the splash included); three planted faults more. Lesson: count the callers of the step that moves figures against the callers of the wait that is hooked, and guard the one place sprites are put, not each caller of it.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
