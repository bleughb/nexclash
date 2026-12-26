# Fantastic Voyage (128K, miniaturised explorer inside a human body, flip-screen)

Techniques: `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B1 (hooks) closes with this check; B2 (verify) is next. Inputs: fantastic_voyage.z80 sha256 72a3149085a9, fantastic_voyage.rzx sha256 2d03691565b6, 15001 frames surveyed. Start with: Build (B1) below, then `python nexclash.py auto` with --quick 2000.

## Snapshot and start (0b)
128K; PC 54902 (0xD676); IM 1, DI, I = 0x3F; up to 26 bytes below the interrupted SP; border 0. Plain: fantastic_voyage.nex: tail at 0x5C7A (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (12 bytes the game reads there, first 0x5B03); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 134/139 chunks of Fantastic Voyage (1984)(Quicksilva).z80 in the recording's start RAM (96%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn in 100% of the 300 s analysed). Clash: CLEAR, 7.8% of 15001 frames.
GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 6080 bytes executed, 492 statically reached instructions never ran; 0xE123 names screen 0x5020 and never ran. The recording is 108048 frames; only the first 15000 were surveyed; at A1 all 108048 were replayed with a probe on every call of the plotter and the painter (108048 frames, no desync): no CALL site is left unrun.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: plotters 0xDDBB (OR, store 0xDDC5) and 0xDDA8 (AND-NOT erase, store 0xDDAD), both called only from the clipped figure routine around 0xDD48 (0xDD94, 0xDD9E); 0xDD48 uses the object at IX (+1 x, +2 y, +3 attribute) and is called from the object handlers (0xD2EA, 0xF14C, 0xF337 and others). Erase and redraw are interleaved in one pass, direct to screen; no back buffer seen.
- observed: 0xD61B is the 8x8 cell plotter used for the room and panel (callers 0xD577, 0xD5F0, 0xDAA2, 0xE372). 0xDE16 (and 0xDE06) paint the figures' attribute rectangles; 7 of 8 CALL sites reached.
- observed: main loop 0xD0E0: reads input (0xD726), runs the object handler from the word table at 0xD104 by (IX+0); object records from 0x6D00 and 0x6D30 (12 slots of 8 bytes at 0x6D30). Pace: no HALT found in the loop; it compares FRAMES (0x5C78) with 0x6DD4 and calls 0xD344 (DI) once per new frame. IM 1, ROM handler.
- observed: collision reads ATTRIBUTES, not pixels: 0xD785-0xD860 form attribute addresses (0xD5B7) and 0xD86A accepts cells with attribute 199 or (attribute and 0xF8) = 64. Removing or moving figure attribute paint must be checked against this.
- observed: 0xD3BF reads R (random seed at 0x6DCE). The object handler paints the figure bright white, red or black by the temperature byte 0x6DE7 (0xD2ED-0xD30D).
- observed: start keys, tested in the simulator from the file: the menu shows 1 Keyboard, 2 Kempston, 3 Cursor, K redefine, S start; S starts (keyboard); 2 then S starts with Kempston and K:LEFT / K:RIGHT move the walking figure. Keyboard table 0xD74F: P right, O left, Q up, A pick up and put down (bit 2 of the control byte, 0xF0D3 and 0xF588), SPACE fire (read from the table, not pressed).
- inferred: the player is the white walking figure that leaves the craft (it follows K:LEFT / K:RIGHT); the handler at 0xD12C (calls 0xD713, collision 0xD785) is the player or vehicle handler. Other figures are a handful of creatures a room from the same object table.
- unknown: 128K use: no game bank paged over the recording (7FFD = 0x10, bank 0); the survey lists 7FFD writes in the interrupt path at ROM addresses 0x3888-0x389C, not examined. Largest number of figures on screen at once not counted. Rooms past frame 15000 of the recording not surveyed. 0x5B00-0x5BFF is read (12 bytes), so keep_printer_buffer and a tail elsewhere (plain build used 0x5C7A).

## Patch plan (STANDARD 4-5)
- Engine family (read at A1): the plotter is Jetpac's, routine for routine, at other addresses: 0xDD48 move (erase old and draw new row by row), 0xDDFA draw only, 0xDE06 and 0xDE09 erase only, 0xDD4F the move body, 0xD87C / 0xD894 the set-ups (old place from 0x6DC0-0x6DC2, new from IX), 0xDDA8 erase (AND of the complement), 0xDDBB draw (OR), 0xDE16 paint. A graphic is [x offset, W bytes, H lines, W*H bytes, bottom line first], four copies by x AND 6, table 0xD8F4. Nearest finished game: Jetpac 1.1 (same plotter, stores removed); Pssst and Cookie next. What differs: this game's collision reads the attribute cells, and one plotter also draws room fixtures.
- Routine 0xDDBB: figure plotter. Evidence: 0xDDC5 LD (HL),A
- Routine 0xDDA8: erase. Evidence: 0xDDAD LD (HL),A
- Routine 0xDE16: attribute writer. Evidence: 0xDE3B LD (HL),D
- Routine 0xD61B: character printer. Evidence: 0xD61F LD (HL),A
- Objects (type = (IX+0) AND 31, 8 bytes a record: +1 x, +2 y of the bottom line, +3 attribute), from the whole recording: 1 and 2 the explorer (0x6D00, swimming / walking, 24 lines; as the small ship 0x72C8, 8 lines), 3 infection creatures (0x6D50-0x6D70), 4 the two items (0x6D30, 0x6D38), 5 the green cell (0x6D40, grows 8 to 16 lines), 6 the red cell (0x6D48), 7 the long worm (0x6D90), 8 the craft part (0x6D98), 14 the puff when something dies, 9 the craft being built, 10 room barriers, 15 room fixtures. Types 9, 10 and 15 never move. At most 18 records are in use at once, fixtures included.
- Logic that reads the screen: only attribute cells, and only their class: 0xD86A accepts (attribute AND 0xF8) = 64 as empty and 199 as deadly, 0xDA91 asks for 112. Readers 0xD7BD, 0xD7FB, 0xD82C, 0xD84F, 0xDA89, 0xF788, 0xF791, 0xF79A. Pixels are read at 0xEA54 only (the body map in the panel). So figure pixels may leave the screen; the cells' class may not change.
- Measured, whole recording: nearly every cell a figure paints is already empty class (0x40-0x47), so its paint changes the ink only; about 200 paints go over a barrier's cell (0x01-0x06) and open it. The barrier's own paint (0xFB02) switches 0x41 and 0x01: that is the game's door.
- Design: the figures leave the ULA and become sprites; room, fixtures, barriers, laser and panel stay. Stores 0xDDAD and 0xDDC5 are LD A,(HL) (0x7E) in the file: same 7 T, same reads, no pixel written (A is reloaded before use at 0xDDAA / 0xDDC3). The routines that must draw on the ULA switch both to 0x77 and back: the draw-only body CALL at 0xDE02, the fixture at 0xEFA0 and its erase at 0xEFC1, the barrier at 0xFB02. The craft and its parts (0xF6C2, 0xF6E8, 0xF6F7, 0xF745, 0xF754) and the body map (0xE2D7) go through 0xDDFA, so 0xDE02 covers them.
- Hook e_move at 0xDD48 (JP; the 12 figure CALLs): sets the record's sprites from (IX+1), (IX+2) and the picture the game's own table (0xD8F4) gives, runs both set-ups and goes on at 0xDD4F. Hook e_carry at 0xF19E and 0xF621 (item or part changing room). Hook e_erase at 0xDE06 (the 6 erase CALLs): the record's sprites off. Hook e_puff at 0xEBDF and e_unpuff at 0xEBCD: the puff over the figure, which stays under it as in the original (three pictures ORed over each other, then taken out one by one). A new room is printed over the old one with no clear, 20 rows of cells in about 4 frames: hook e_row at 0xE335 takes the sprites of each row off as the print reaches it, e_done at 0xE38C what is left; e_clear at 0xD5CD runs the game's own fill in thirds and takes the sprites of each third off behind it (0xD5CD, not 0xD58C: the menu calls it directly).
- Hook e_paint: the 9 figure paint sites 0xD311, 0xEB9D, 0xED85, 0xF14F, 0xF33A, 0xF347, 0xF481, 0xF507, 0xF5A3 go to a copy of 0xDE16 in hook memory whose store keeps the cell's own ink and writes only the class: new = (old AND 7) OR (colour AND 0xF8). No attribute square is left, the collision reads exactly the class the original gives. 0xF6CB, 0xEFA3, 0xEFC8 and 0xF7C0 keep the original paint (scenery).
- Hook e_make at 0xDBEA (E5 EB D9; HL = source graphic, DE = RAM copy): when the game makes one of its 32 shifted copies (0x6E00-0x745F), the unshifted picture goes to that copy's place in the sprite memory; mirrored copies use the sprite's own flag.
- Patterns: made from the file at build time (body, black inside, outline), equal parts once: 75 of 16x16 for the graphics in the file (explorer, items, worm, puff), up from the start; 38 places for the copied graphics of the moment (infection in two halves, so what is left of the last one on the screen keeps its picture, green and red cell, craft part, ship): 113 of 128, so no cache is needed. 102 sprites, a fixed group a record.
- Chosen: Jetpac's store removal, which has no card of its own, with a fixed pattern plan. Rejected: optimise.pattern-cache (chosen at A1; B1 counted 113 patterns with equal and empty parts sent once, so nothing has to be evicted); patch.xor-overlay-keep-ula (not XOR: 0xDDC4 OR (HL); keeping the pixels would also keep the holes the erase cuts in the scenery); patch.attribute-shadow (not needed: the class write above keeps every read right); patch.pixel-ownership (no pixel reader in the play area).
- Blitter evaluation: CPU: a figure's turn writes 20 to 30 sprite bytes in blocks of 5 (1.4 turns a frame, about 40 bytes a frame), a room or a new infection sends 512 to 2,048 pattern bytes in blocks of 128 by OTIR at 28 MHz (at most 9,600 T of 3.5 MHz, once), below the crossover.
- See-through effect: no: read at A1: 0xDDC4 OR (HL) adds ink only, and the figures move over black passages (all pictures of the player command); figures cross each other rarely. The survey's doubt comes from the cells' ink, which is the clash to remove.
- Default 1: every moving figure a sprite: explorer, ship, infection, items, craft part, both cells, worm, puff; all CALL sites of the plotter are listed above and all ran.
- Default 2: room, fixtures (type 15), barriers (type 10), the craft being built (type 9), laser, panel, body map and text stay on the ULA.
- Default 3: depth: all figures in front of the scenery; among themselves by the record's place in the table, later records in front, as the main loop draws them; a carried item is over the explorer.
- Default 4: one fixed colour per figure: explorer, ship, items and craft part bright white (their records' colour byte is always 0x47; the design said yellow for the items, which the original never shows), green cell bright green, red cell bright red; infection, worm and puff carry the colour byte of their own record, set by the game when it makes them.
- Default 5: sprites off in the menu, as a new room is printed over them, on text screens and at game over; a pause leaves them, as the original does.
- Default 1: met: both stores of the plotter are loads, so no figure can be on the ULA; at every pass of the replay each figure pixel the original shows is in a sprite.
- Default 2: met: e_still, e_plot and e_rub put the stores back for fixtures, barriers, the craft being built and the body map; the replay finds no pixel on the build's own screen that the original has not drawn, and every cell's class the same.
- Default 3: met: each record has its own group of sprites, in the order of the record table, its puff in front of it, a higher number in front (USE in nexclash/fantastic_voyage.py).
- Default 4: met: the palette offset is the record's own colour byte, the explorer's from the game's temperature rule; nothing is read from the screen; checked at every pass.
- Default 5: met: e_row (0xE335), e_done (0xE38C) and e_clear (0xD5CD) turn the sprites off as the original's picture of them goes; the controls without them, and one with all off at the first row, are caught.
- Figure colours: game: infection, worm, puff, explorer: 0xDE2D LD D,(IX+3), the record's own colour byte; the explorer's is written at 0xD2ED (normal), 0xD305 (red, temperature 118-119) and 0xD30D (black, below 118)
- Explorer states: normal = the game's bright white; red when the game writes 66; when it writes 64 the original shows a black man on black, so his sprites and those of what he carries are off, as there (kept as the default: the game hides him on purpose). This is the game's own temperature rule (0xD2ED: 0x6DE7, state bit 0, room 0x34), read by the hook, never the screen.
- Player colour: game ink 7, bright 1: the explorer is bright white in the original (dark white in 1.0; owner 2026-12-26: "not every game should have a white character").
- Player figure: frame 5765, 128,105-143,128: the swimming man, record 0x6D00, moved by the control byte 0x6DD8 (0xD150)
- Figure outline: shape: black, 1 pixel, up/down/left/right only, one colour for every figure; it shows where a figure touches the wall pattern or another figure, not on the black passages.
- Body rule: no mask exists; pixels enclosed by the figure's own lines are solid black, gaps open to the outside (between the legs, under the arm) show the scenery.
- Items: the two items, the craft part and all creatures are sprites; no figure paints a cell's ink any more.
- Unconvertible: the laser (0xDABF, whole cells of eight pixels with its own colour) stays as the original; fixtures and barriers stay scenery.
- Effects in this game: the laser beam stays on the ULA; the puff keeps its picture, time and colour but is drawn by sprites, because its paint would leave coloured squares.
- Paint names: explorer, ship, infection, item, craft_part, green_cell, red_cell, worm, puff.
- Scenery hook: an empty stub after the room draw (the end of 0xDFC7's screen build) for painted scenery later, keyed by the room number 0x6DC9.
- NXC options: `No figure outlines`.
- Controls: the menu has keyboard, Kempston (0xD781 IN A,(31)), cursor and redefine; nothing to add.
- Interrupts and pace: IM 1, the ROM handler; each new FRAMES value runs the explorer's records once with interrupts off (0xD344), the other records run as fast as the processor goes. So hook time is game speed: the hook and the set-ups it stands in for (0xD87C, 0xD894) run at 28 MHz, then a wait at the caller's speed makes up the original's time (Jetpac 1.1 and Pssst do the same). The paint copy takes the original's T and instruction count exactly, at the game's speed. Target 1.00, floor 0.96.
- R: 0xD3BF LD A,R feeds the random byte 0x6DCE: the hooks keep R (as Jetpac 1.1).
- Memory: hook code, tables and variables in one RAM page at slot 1 for the whole run (the game reads and calls no ROM; the interrupt handler gets Sinclair's ROM in slot 0 and needs nothing in slot 1); nothing in game memory but the patched bytes. The start-up tail at 0x6000 (zero, untouched). Stack: SP 0x6CBE lowest; the hooks use up to 12 bytes more. 0x5B00-0x5BFF is read (12 bytes): keep_printer_buffer.
- Machine: the run's start state is a 128K snapshot (0x7FFD = 0x10: bank 0, ROM 1) of a 48K game: no bank paged over the recording, no write to 0x7FFD by the game (the survey's writes in the interrupt path are the 128K ROM's keypad code at 0x3888-0x389C on the sound chip's ports). The file to process (7281f900) is a 48K snapshot of the same code taken at another moment (0xDEA3): every site and every graphic byte equal; a build made from it passes its boot check, but the sites table names a 128K machine, so `auto` and the .nxc accept the start state only (owed at the hand-in).
- Design asks: effects, see-through, outlines, items, colour differs, unconvertible
- Pace start: 43-43:S; 173-217:P; 243-251:A; 295-324:O; 325-332:O+Q; 333-353:O; 355-378:P; 385-403:P; 427-431:P; 439-440:P; 450-495:P; 496-499:P+Q; 500-505:Q; 506-516:P+Q; 517-556:Q; 575-586:Q; 605-618:O; 668-677:P; 678-690:P+Q; 691-743:P; 750-779:P; 795-827:P; 845-857:O; 872-887:P; 902-904:O; 922-934:O; 935-946:O+Q; 947-966:O; 968-981:P; 982-989:P+Q; 990-1012:P; 1021-1038:O
- Pace keys: P
- Pace pass: 0xD39A
- Look moment 1: build 457f6098, original beside it: the same room (ESOPHAGUS), walls, yellow cells and panel alike; the explorer in the same place and pose, solid, dark white where the original is bright white, clear on black; no other figure in the room, nothing left behind; the clocks 2 seconds apart, the moments are aligned by passes
- Look moment 2: build 457f6098, original beside it: the same room (ESOPHAGUS), walls, yellow cells and panel alike; the explorer in the same place and pose, solid, dark white where the original is bright white, clear on black; no other figure in the room, nothing left behind
- Look moment 3: build 457f6098, original beside it: the same room (ESOPHAGUS), walls, yellow cells and panel alike; the explorer in the same place and pose, solid, dark white where the original is bright white, clear on black; no other figure in the room, nothing left behind
- Look moment 4: build 457f6098, original beside it: the same room (ESOPHAGUS), walls, yellow cells and panel alike; the explorer in the same place and pose, solid, dark white where the original is bright white, clear on black; no other figure in the room, nothing left behind; the clocks 9 seconds apart, for the same reason
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Engine `fantastic_voyage` (nexclash/fantastic_voyage.py, asm/fantastic_voyage_hooks.asm): 14 hooked places, the two stores of the plotter as loads, the 9 figure paints to a copy that writes only a cell's class. Builds: plain, sprites, no outline, player in the game's bright white.
- Time a hook adds, simulator, 3.5 MHz T: a figure's turn within about 300 of the original's (the wait makes up the mean), a rub-out and a puff's step under 300, a fixture or barrier 180, a paint 0; a room print about 600 a row, a clear under 3,000; a set of copied graphics 4,000 to 9,600 (once a room or a new infection). When the beam is on a figure its sprites wait for the end of its turn.
- Untouched areas, whole recording (108,048 frames): 0x5D00-0x6BFF never read or written (tail 0x6000; zero in the file); the game executes no ROM of its own, the interrupt handler runs 0x0038-0x0052, 0x028E-0x036D and, on a 128K, the keypad code from 0x386E. One read of ROM as data: 0x0020-0x0052 at 0xDBF0, when all 8 craft parts are found and the game makes a ninth from the bytes behind its table: never drawn; the hook marks it as no picture.
- Whole recording, 2026-12-23 (108,047 frames, 147,912 passes over the records, 142,569 figures drawn): the build equals the original at the end of every pass: registers with R, all game memory, the class of every colour cell, the sprite layer against the model, every pixel. At every row of the 483 rooms printed over standing figures the sprites above it are off and those below still on. No sprite changes while the beam shows it. Pace 1.0001 (simulator), 0.980 in the slowest 60 passes (a room print). Left out on purpose: dots the original leaves in the column right of the play area when the explorer walks out to the right (a room print covers 26 columns only); no sprite shows them. 5,853 figure pixels of 29.3 million the original loses to the laser, a door or a fixture stay whole here.
- Pictures looked at (recording, original beside build, 25 moments to frame 23,500, every figure type and colour): the explorer dark white, red and gone when the original shows him black; two creatures over each other keep their own colours where the original gives both one; a carried item lies in front of him; a puff has the creature's colour; walls, doors, laser and panel as in the original. No fault seen.
- Frame by frame, 2026-12-23, emulator paused after every frame, original beside build, the same keys: a room left with a carried craft part (he and the part stay until the new room's rows reach them, as in the original), a lost life with two creatures standing on, the restart, a creature shot, the red cell sinking, the explorer red and then black on black, the laser. No fault left.
- The survey named no open call: every CALL of the plotter and the painter ran.
- Not covered: none known. Shapes seen in the picture sheet of every graphic in the file: no inside-out picture, none missing.

## Lessons
- [local: the main character in dark white by rule] failed: the owner saw at once that a character with a colour of its own had lost it; measure the original's colour first, dark white only where it has none
- [none: reading and one replay; no approach was tried and dropped] failed: none
- [local: one replay of this game, a method the shared lesson figure-colour-cells-read-back-as-map already names] worked: logging old and new value of every painted cell showed which bits the collision needs, so the paint keeps its class and loses its ink

- [kb lesson.other-screen-writers-hide-figures] failed: the design hid the sprites at the two screen clears; a room is printed over the old one with no clear (0xE32E), found by reading every caller of the clear before writing the hook. Cost: none. Warning sign: the clear routine's callers are menu and text screens only
- [local: the design's own table of colour bytes had it] failed: the design made the items yellow; the census shows 0x47 (bright white) in every one of their 2,265 paints. Cost: none, a palette line. Warning sign: a colour in the design that no census line has
- [kb lesson.other-screen-writers-hide-figures] failed: the first B2 build took all sprites off at the start of a room print, so the swimmer and what he carried were gone about 4 frames before the new room reached them, and a full clear did the same; B2 passed (one counted check), because the replay compares at the end of a pass and the look at four still moments. Found by a tester with the emulator paused after every frame, original beside build. Now the sprites go row by row, with a check in the replay at every row and two negative controls. Cost: a second build, replay and check. Warning sign: a hide hook in front of a loop that takes more than a frame
- [local: frame by frame, original beside build] worked: 4 plays of 620 to 1,900 frames with the same keys and a few poked variables (an infection in this room, the temperature) show room changes, lost lives, shots, the red cell and the black explorer in minutes; no recording is needed
- [kb lesson.pattern-cache-not-needed-when-live-tiles-fit] failed: the design planned a pattern cache for 160 graphics; sent once each, with equal and empty 16x16 parts shared and the copied graphics placed when the game copies them, 113 patterns are enough. Cost: none, less code
- [local: the shared lesson nop-stores-keep-timing says it already and holds its six cases] worked: with the stores as loads the whole build runs in step with the recording, hook instructions not counted: registers, R and all memory equal at 5,000 frames on the first run
- [kb lesson.lockstep-count-hook-instructions-out] worked: a build whose stores are loads runs the game's own instructions one for one, so the recording drives it as it is: 140 frames a second in the simulator, and the first difference it found in 108,048 frames was a dot of the original's own, left at the panel when the explorer leaves to the right

## Friction
- reuse: [none: nothing to reuse from a survey of an unknown engine]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no environment workaround was needed]
- hand-rolled: [none: a scratch key-schedule screen render outside the checkout]
- scratch: [none: scratch scripts stayed outside the checkout and are dropped]

## Technique use
- patch.restore-speed: used: every hook at 28 MHz with the caller's speed back
- patch.preserve-r: used: R equal at every pass of the recording

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used: the painted cells are the collision map here, so the design keeps their class
- lesson.nop-stores-keep-timing: helped: both plotter stores become reads of the same length; the whole game stays in step
- lesson.lockstep-count-hook-instructions-out: helped: the verifier's method

## Stage log
- 2026-12-26 1.1: explorer and ship bright white, as in the original; the option for it is gone; hooks unchanged.
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: plotter family, whole-recording call census, plan).
- 2026-12-23 stage B1 (hooks, engine, verifier in step with the original, 15 negative controls).
- 2026-12-23 stage B2 (verifier, whole recording, frame by frame against the original, record, pace, look: beta): survey skipped: the survey of A0 is in the research database already.
