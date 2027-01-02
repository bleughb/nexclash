# Arkanoid - Revenge of Doh (128K, bat-and-ball brick breaker with enemies and capsules)

Techniques: `patch.figure-glide`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. The whole recording replayed identical; JNext and OverSpec looked at, menu and play.

## Snapshot and start (0b)
128K; PC 7997 (0x1F3D); IM 1, EI, I = 0x00; up to 36 bytes below the interrupted SP; border 0. Plain: Arkanoid - Revenge of Doh (1988)(Imagine)(128K)[aka Arkanoid 2].nex: tail at 0x5E20 (below the stack, checked safe); 0x5B00-0x5BFF kept (108 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory) | 128K BASIC: every statement pages ROM 0 - the Next build must not run it (Commando: loader run in the toolkit + a front end, games/commando.md). Handled by: the file is a BASIC loader paused at ROM PAUSE with the code in memory; the simulator reaches play from it with Y then ENTER. The build needs the loader run in the toolkit and a front end (games/commando.md); not yet (stage B1)
- Snapshot code: 14 bytes differ from the clean dump and the game writes all of them itself, so nothing is patched: keep them. 0x986D-0x9877 (PUSH BC / PUSH DE switch) by the LDI run 0x983B-0x984F, 13,744 times each in the recording's first 4,000 frames; 0x914D by 0x99E6 and 0x9173 by 0x99EB, 5 times each; 0x7FA9 is no code but the lives counter: set to 4 by 0x8120 at a new game before anything reads it, DEC at 0x92D2, INC at 0x8AB6. No other writers. The recording is the design's evidence.
- Recording proof: 137/164 chunks of Arkanoid - Revenge of Doh (1988)(Imagine)(128K)[aka Arkanoid 2].z80 in the recording's start RAM (84%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (survey: likely, 85% of 326 s; bat, balls, creatures, capsules seen in play). GATE: CHECK (1 CALL site never reached, below). COVERAGE: 42 screen writers or callers never ran in the first 15,000 frames. Clash: CLEAR, 4.2% of 16334 frames.
- Open call 38388 -> 63401 (0x95F4 -> 0xF7A9): none. a text page after the last boss (0xF822 clears the screen, 0x9AFC prints); machine search: 189167 frames explored from 5 start(s), nearest code run 12 bytes away at 38400 (0x9600). Disposition: fallback: a text page the ULA shows as in the original; no hook changes its screen writes, and the clear before it (0xF822) takes the sprites off (the recording runs this call once, at its end)
- Machine-played calls: 0 (the person's recording reaches every other call; the aim search added none)
- Decision: suitable
- Gameplay reached: yes, preview.png shows the playfield, score panel, round 01 and the bat, then the high-score table and a second game

## Observations (basis; scope: this recording)
- observed: 0x912F draws the bat (Vaus): LD DE,0x50C0 at 0x9140 fixes the pixel row, preshift chosen by AND 7, graphics at 0xAC6C popped through SP (POP HL, AND L, OR H mask/data), DI. Called from 0x8EB9 (one bat) and 0x8EDB (loop of 3)
- observed: 0x90CC is a masked plotter on the screen (LD SP,HL; POP HL; LD A,(DE); AND L; OR H; LD (DE),A, 3 bytes a line, DI), called from the object loop at 0x87E9: count at 0x9C24, records from 0xA100, graphic picked by an animation counter
- observed: 0x980E copies the playfield to the screen by LDI runs and switches to PUSH fills at 0x986D (C5/D5 written by the game); 86% of pixel bytes, sources 0x9B40-0x9C3F and 0x9F80-0x9FFF; 43849 T a call at most
- observed: 0x7E94 prints small glyphs (score, round); 0xF822 and 0xF7A9 are screen set-up copiers
- observed: IM 2, I=0x80, vector 0x80FF, handler 0x7F7F: pages bank 1 (LD A,17; OUT 0x7FFD), CALL 0xC0C9, pages bank 0 back (0x10); uses EXX; IM 1 only while loading
- observed: banks paged at 0xC000: 0 and 1; screen bank 5 only; stack moves in the handler; lowest SP 0x4029 (SP used as data pointer)
- observed: LD A,R at 0x96C0 (random), LD R,A at 0x83CA; 34 self-modified instruction bytes (PUSH switch at 0x986D-0x9877, jump offsets at 0x914D and 0x9173)
- observed: start keys that the machine found: Y then ENTER; in play: 2 left, SHIFT right, A down (ports 0x7FFE, 0xBDFE, 0xF7FE, 0xFEFE; keyboard)
- inferred: the bat is the player; ball, enemies and capsules are object records drawn by 0x90CC
- settled at A1: 0x84AD HALT once a pass; a pass is 2 frames
- settled at A1: figures are drawn straight on the screen after the whole field was redrawn; nothing is restored
- observed: the person's recording was dropped at first for self-modified bytes and taken back after the writers were measured (Snapshot code line)

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the main loop 0x83C9-0x844D redraws the whole playfield behind the beam (0x980E, 43,866 T, interrupts off) and then draws every figure on it with masks, so nothing is erased. Order: sliding bricks 0x8FAA, lasers 0x8B76, creatures 0x87E9, balls 0x975B, capsules 0x890C, spare bats 0x8472, bat 0x8E7D. All go through three plotters: 0x9076 (2 bytes wide), 0x90CC (3 wide) and 0x912F (the bat, always at row 0x50C0). Pictures are pairs of mask and data read through SP.
- Figure plotters: 0x9076-0x90CB, 0x90CC-0x912E, 0x912F-0x91A6: masked plotters, straight to the screen
- Drawn over figures: 0x986D-0x99AE: the whole field, painted again before the figures in every pass; its ground lies under them in the original too
- Drawn over figures: 0x9B28-0x9B28: cell printer; in a round's end it redraws the side gate's cells before the bat of each pass, the bat is drawn over them again, so the sprite in front is the same
- Routine 0x9076: figure plotter. Evidence: 0x9082 LD (DE),A
- Routine 0x90CC: figure plotter. Evidence: 0x90D8 LD (DE),A
- Routine 0x912F: figure plotter. Evidence: 0x9152 LD (DE),A
- Routine 0x980E: screen copier. Evidence: 0x986D PUSH DE
- Routine 0xF822: rectangle filler. Evidence: 0xF82B LD (HL),0
- Routine 0x8F42: attribute writer. Evidence: 0x8F65 LD (BC),A
- Census (whole recording, 111,625 frames, 46,863 passes, rounds with both bosses in it):
  - bat 0xAC6C (10 shapes made by 0x99B6; 28 pixels and up; normal 0x8EE7, changing 0x8EB9, three trailing copies 0x8EDB), balls 0xAB4C (8 shifts, 9 lines, at most 16), creatures 0xB14C on (19 lines, 4 shifts; type at record +5: 0, 16, 40, 72 are four families of 4 to 8 poses, 148 the boss round's ball), capsules 0xA146-0xA356 (13 kinds, 11 lines, at most 2), lasers 0x780A (4 shifts, 10 lines), sliding bricks 0xA9A4 and 0xAA54 with their shifts (8 lines).
  - stay on the ULA: the creatures' burst (type 104), the boss's face, the hatch 0x855B, bricks, playfield, panel, text.
- Settled at A1: render.target.back_buffer false (0x986D PUSH DE writes the shown screen); render.composition.xor false (0x9080 AND L, 0x9081 OR H); render.paints_figure_attributes false (over 20,000 frames no colour cell changed in the steps that draw figures; the colours that change are bricks and shadows, 0x8F65 LD (BC),A); screen.gameplay_reads_figure_pixels false (hits are tested on the record tables, 0x8BD9, 0x957A, and the brick map 0x9C26); mem.hook_page_slot_free true (interrupts are off from 0x980F to the next pass; stack at 0xFFF2 in slot 7); exec.game_reads_r true and strict: 0x83CA LD R,A sets it each pass, 0x84BD LD A,R times the notes with it, 0x8610, 0x958E, 0x959B and 0x96C0 take random numbers from it.
- Design: the pictures themselves are emptied in the file (mask 255, data 0: 0x780A, 0xA146, 0xA3A2, 0xA9A4, 0xAB04, 0xAB28, 0xB14C-0xE163, 0xF4D6), so the three plotters run in full, keep their time and their count of instructions and change nothing, and the shifts the game makes of them in play (ball 0xAB4C, bat 0xAC6C) are empty too. Not the plotters but their CALLs are hooked (0x9780 balls, 0x882E creatures, 0x8C3F lasers, 0x904A and 0x9068 bricks, 0x8482 spare bats, 0x8EB9, 0x8EDB, 0x8EE7 bats, and the JP 0x89CF of the capsules): each goes through one gate of 19 bytes in the start-up code 0xF836, which runs once before this state; the hook, in a page at slot 5, knows the place by its return address and the figure by its record. The burst's pictures keep their bytes.
- The spare bats (0x8482, line 186) become sprites as well: the original draws them over the capsules that fall behind them, which a ULA row under a sprite cannot show.
- When it shows: at its plot, when the beam is on neither its old nor its new lines; what the beam holds up is tried again at the next figure and, at the bat, the last figure of every pass, waited for.
- Sprite window (NextReg 0x19, columns 64-255, set once at start): left of the field the original's cells are black on black, so a figure leaving by the side gate vanishes behind the wall (frames 5436-5512).
- Glide: a pass is 2 frames, so ball, creatures, capsules and bat move 25 times a second. Each sprite goes half the way at its plot and the whole way behind the next pass's wait (hook at 0x83D0, LD DE,0x7C3A): 50 steps a second from the game's own two moments, no interrupt code. Moves over 16 pixels are not halved. Display only. NXC option `Original movement steps`, off.
- Pictures: shift 0 of each picture from the file: 26 creature poses and the boss round's ball (4 patterns each), 13 capsules, 10 bats of 3, two balls (the one that goes through bricks, 0xAB04, has its own), laser bullet, 2 bricks, spare bat: 157 patterns in all, over the 128. 19 creature poses are held at a time; another one goes up (512 bytes at 28 MHz) when a creature first needs it, to a place no creature shows or waits to show: six creatures use twelve at most.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x84BD LD A,R times the pass; exact at every hook); patch.figure-glide (design.figures_in_front true: 0x9152 LD (DE),A, figures are drawn after the whole field and only cover each other). Rejected: optimise.pattern-cache (19 poses, round-robin); patch.display-atomic-switch as a burst at one moment (the plots run one after another; each sprite changes off the beam); patch.pace-limiter (the plotters keep their time, 0x84AD HALT keeps the pass); patch.xor-overlay-keep-ula and patch.xor-shadow (0x9080 AND L, no XOR); patch.scratch-redirect (the empty picture does it with no page); patch.attribute-shadow (no figure paints a cell); patch.inbetween-views (the field does not move).
- Nearest finished game: Preliminary Monty (masked plotters, shape and place noted at the plot entry). Arkanoid, the first game, shares no engine (XOR, pixel hit tests, floating bus, overlay); only the kinds of figure and the front-to-back order.
- Blitter evaluation: not used because the field copy 0x980E is timed to the beam and the pattern uploads are a few hundred bytes a pass at 28 MHz (docs/DDMA.md).
- Pace: 45,678 of 46,863 passes take 2 frames, 1,118 take 3. The pass ends at 29,483 T of its second frame (median), 45,118 T at the 99 % mark, of 70,908. The hooks add about 200-400 T a figure at 28 MHz, at most 25 figures. Expected 0.99 or more. The empty picture matters for speed too: without the plotters' time a light pass would fit in one frame and the game would run at double speed.
- Default 1: bat, trailing bats, spare bats, balls, creatures, capsules, lasers and sliding bricks become solid sprites, every caller included.
- Default 2: field, bricks, their shadows, hatch, boss's face, panel and text stay on the ULA.
- Default 3: depth is the original's draw order, last in front: bricks, lasers, creatures, balls, the boss's face, capsules, spare bats, bat.
- Default 4: one fixed colour per figure type from a table in the build: bat dark white, trailing bats cyan, ball bright white, creature families magenta (0), bright green (16), yellow (40), cyan (72), boss's ball bright red (148), lasers yellow, sliding bricks cyan and yellow; capsules one colour by letter: T green, G bright green, C cyan, L bright red, M dark cyan, D deep yellow, S yellow, E blue, B magenta, R dark magenta, SD red, P bright white, skull red. No bright magenta, yellow or cyan where the colour is our choice.
- Default 5: figures stay exactly as long as the original shows them: every pass draws the field over them, so a figure goes when a pass did not draw it; between rounds they stand until the new field is drawn; at a cleared screen they go with their third of it.
- Hide 0x8EE7: the original keeps its figures +0 frames (recording): the field was drawn over every figure at the start of the pass; what this pass did not draw goes at its last figure, the bat. 1,701 of 1,721 figures +0. Above 1: 5 trailing bats counted +2 because the bat itself stood on their place; 7 creatures caught half way through the hatch at a round's end count over 60, because the frame above the field (lines 0-7) is not drawn again and the original leaves their upper rows standing there until the next round. The build does not keep that remnant.
- Hide 0x92C2: not reached: the person never lost a life; the code (0x92BD CALL 0x97EF) draws the field with no figure and waits. Forced on the emulator by letting the ball fall: the bat goes at the same picture in both.
- Hide 0xF822: the original keeps its figures +2 frames (recording): why this address is right: the hook clears the screen itself by thirds, in the original's time, and a figure goes with its own third.
- Reads the ROM: the creatures above the screen are plotted at 0x3800-0x3FFF (0x8803 SUB 0x20): the plotter reads ROM bytes there and writes them back; no branch depends on them. The build replaces no ROM byte (its code is in RAM pages, slots 0 and 1 are never touched), so the fault of the first Arkanoid (its creature's draw tested ROM bytes the build had replaced) cannot arise.
- See-through effect: yes: the figures' data bits show the paper or ink of the cell under them (0x9081 OR H stores pixels only), so a creature is red on red, green on green; the masks themselves are solid. Kept as the NXC option `Original see-through`, off
- Player colour: dark white: the original gives the bat no colour of its own (0x9152 writes pixels only, no colour cell changes under it: it shows the cells of the field it is over, a different colour each round)
- Player figure: frame 4275, 181,176-213,188: the bat, x at 0x9E58, moved by the keys (0x8CD0 reads them), always on row 176
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures; the figures are single colour on busy fields. The original's wider black rim and drop shadow go with the default and come back with `Original see-through`. NXC option `No figure outlines`, off
- Figure holes: the gaps between a creature's parts (the molecule family's rods, the disc on its stand) stay open where the original's mask is open
- Attribute squares: kept: no figure writes a colour cell; what changes colour is the game's own wall where a hatch at the top opens, the same in the original (look moment at frame 2209: the build's colour cells agree with the original's, 100 %)
- Figure mask: bat frame all 4,1-25,8 body: the original's mask clears these pixels to paper, the field does not show through there (every dot of the bat's sprites lies inside the dots its picture's mask or data write)
- Left wall: when a bat beside it becomes two, the original draws one three dots inside the wall (x 69-71) for a pass and never draws the wall again; the build's wall stays whole.
- Look moment 1: round 1, one creature over the top of the field as a yellow sprite with its outline, the bat grey with its ball, two spare bats; the original's picture at this instant has its bat and ball not drawn yet
- Look moment 2: three creatures, the ball and the bat solid; the original's screen is caught between its field copy and its figures, so only the spare bats show there
- Look moment 3: the same three creatures, ball, bat and spare bats solid; the build's frame and the original's are in different states here, so places are not compared
- Look moment 4: the open hatch at the top with a creature coming through, two more creatures, bat, ball and one spare bat: the same figures at the same places as the original
- The boss's face: in a boss round (0x9E49 = 1) the original copies the face (x 120-199, lines 40-87) over the balls after drawing them (0x9790). A ball under it is shown with a copy of its picture cut off at the face's edge, in one of the three free patterns (a pattern no sprite shows; more than two balls under the face at once would be shown whole; the recording has one ball in its boss round). Checked: the replay of frames 46,100-50,700 (the whole recorded boss round, 93 passes with the ball at the face) has no fault in memory, registers, sprites, beam or picture; a made-up case and a planted fault are in the unit tests.
- Not as the original: where a creature's burst (on the ULA) stands over another figure, the original has the later drawn one in front, the build always the sprite: a few passes in a hundred, for the burst's half second.
- Effects: left as the original on the ULA: the creatures' burst (type 104), brick flashes and shadows (0x8F42, 0x8EEB), the laser's hit marks
- Paint names from the start: RECOLOUR (one table and pattern set per figure type), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the field's pattern 0x9FA0-0x9FFF and the brick map 0x9C26 are the hooks for a later field and brick paint).
- Controls: the game's own keys stay (1 or the CAPS SHIFT row left, 2 or the SPACE row right, 5, the A row or the ENTER row fire; 0x8CD0, tried on OverSpec). NXC option `Joystick to keys`, mode `sinclair2` (1, 2 and 5 are read at 0x8CD0), no patch needed, off.
- Pace start: 100-108:ENTER; 250-258:ENTER; 400-408:ENTER; 1000-1008:SPACE
- Mouse: patch x 8D93 a; left+right+middle 8D04 (9E55)|04; org FB10; ram FC00; paged back: 0x8D93 `LD HL,0x9E58` is where both key branches (and no key) bring A, this pass's signed step of the bat, before it is added to its place at 0x9E58; the left wall 0x48, the right wall by the bat's width and the open side gate are tested after it. 0x8D04 stores the input byte after the keys; bit 2 is fire (0x8E0D laser, 0x91D9 launch). Every round and both boss rounds run the one loop 0x83C9-0x844D with this routine (0x8420); the other writers of 0x9E58 are the change of width 0x99C9, the walk out by the gate 0x8DBC, the following bat 0x8E6A/0x8E77 and the resets. 0xFB0E-0xFDFF of bank 0: a pattern there was untouched at 1,116 moments of the whole recording (111,625 frames, both bosses) and the rest of memory stayed the same; the score table ends at 0xFB0D. Bank 1 is paged only by the interrupt 0x7F7F and the sound calls 0x7EEF and 0x7F02, which put bank 0 back
- Player keys: mouse: moves the bat, any of its three buttons launches and fires
- Player keys: switch: tick Mouse on the patch's menu
- Player keys: start: any key, then 1 or CAPS SHIFT left, 2 or SPACE right, 5, A or ENTER launches and fires
- Pace keys: 2
- Pace pass: 0x83DF
- Default 2: met: the field, bricks, their shadows, hatch, boss's face, panel and text are the game's own screen: the hooks write no screen byte but the clear the game itself makes (by thirds, in its time)
- Default 3: met: sprite numbers follow the draw order (bricks, lasers, creatures, balls, capsules, spare bats, bat), and a ball under the boss's face is cut at its edge (window 46,100-50,700: no fault)
- Default 4: met: one fixed colour a figure type and one a capsule letter from the build's table, the bat dark white, one black 1-pixel outline, no attribute squares
- Default 5: met: kept as the original: frame 4275 the bat and the figures show while the field holds them; a figure goes when a pass did not draw it and with its third at the screen's clear (0xF822), so no switch for all sprites is needed
- Pace loop: 0x8363: not measured: the bat growing at a round's start: bat alone, counted delays; one hook's few hundred T add no frame
- Pace loop: 0x8DA2: not measured: HALT and 630 counted rounds; the hooks only flush
- Pace loop: 0x92AA: not measured: the lost-life animation: field, bat, 6,200 counted rounds
- Pace loop: 0x92DA: not measured: a pure wait of 50 or 150 frames, nothing drawn
- Clean scenery: possible: the field is a 16 x 8 pattern and bricks of 2 x 1 cells with a colour byte each from the brick map 0x9C26.
- Not covered: rounds and events the person did not meet; the boss's end 0x95F4 -> 0xF7A9 is a text page.
- Design asks: effects, see-through, outlines, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 0.9962 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1220, (147, 169): look there); h not judged: the gaps of 3 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 1309 (build frame 1312) at (217, 179)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Mouse option
Off by default: two hooks at 0xFB10, 6 bytes of RAM at 0xFC00, and the two sites. The published patch is 1.2, so the option comes with patch version 1.3.
- 0x8D93: A is the pass's signed step, before the walls. Stops as with the keys: 72 and 217, the long bat (40 wide) 209, the double bat 181, and out by the open side gate.
- No free place for the hooks in 4000-BFFF: 0x9D17-0x9DDE looks empty but is the list of flashing bricks (0x8F46, 0x968B); a pattern there was written over from frame 12,199 of the recording. So they lie in bank 0, which needs the part `paged back`.
- Played with a made-up mouse on OverSpec and MAME 0.289 (build 643e4965): both walls, normal, long and double bat; each button launches and fires the laser; out by the gate; both boss rounds 17 and 34. The bat's states and the jump to those rounds were set in memory. Still mouse: 1,600 frames with keys as the release build on OverSpec. Not tried: a real mouse or board, the name entry, the whole game.

## Lessons
- [local: at the mouse option's place; cost not measured; a zero area taken for free] failed: 0x9D17-0x9DDE looks empty but is the list of flashing bricks, written from frame 12,199 of the recording; a pattern kept over the whole recording shows it, a look at the start file does not.
- [local: at paint names; cost 2 short runs; a new constant took a hooked address's name] failed: the capsule inks were named CAPS, the name of the capsule draw site: that hook was built with CALL for its JP and the replay stopped returning at the first capsule. Warning sign: "no return" in one event after an edit with no assembly change.
- [local: a picture copied over the figures] worked: the boss's face is a plain copy drawn after the balls, so sprites must be cut at its edge: the cut picture goes to a free pattern that no sprite shows, two slots taking turns for one ball; no extra patterns per position. Warning sign: a copy or fill of the field after a figure plotter in the main loop.
- [local: at A1 design; cost 1 replay; which creatures share a round] failed: A1 said one round uses one creature family, so the first build held one family's pictures. From frame 17,550 on two families are on the screen together: wrong pictures on 7,800 passes, and patterns written while shown. Only the whole-recording replay found it. Warning sign: a claim about every round proved on the first rounds.
- [local: at B1 work; cost not measured; the second ball] failed: 36 bytes at 0xAB04 between two known pictures were left as data; they are the ball that goes through bricks (0x8A3E), first seen at frame 64,974, by the check that runs every plot on the emptied pictures to its end.
- [local: at B1 first replay; cost 1 run; this game's own record layout] failed: A1 took the ball's x from C at the plotter's CALL; 0x977A LD BC,0xAB4C has overwritten it. Caught by the model of the first replay (the ball drawn at one x). The place comes from the screen address and the picture's shift.
- [local: at B1 boot check and replay; cost 2 runs; the round pictures at 0x5B80 under a loader's workspace] failed: the start-up tail in the printer buffer leaves the game's data from 0x5B80 on to whatever a .nex loader does with it (the boot check with NEXLOAD caught it), and its first 33 bytes are read by the game: the shading of a new round looks one row past the colours (0x825D; the ROM path check caught it at frame 2,097). The tail stands at 0x5B28 now and the start-up code puts the rest back.
- [local: at A1 design; cost not measured; spare bats of this game] failed: A1 left the spare bats on the ULA; the original draws them over the capsules that fall behind them, which no sprite can do from there. They are sprites too.
- [local: one gate for twelve places, the return address tells them apart] worked: 19 bytes in the game's memory are enough where no free room was found.
- [local: at A0 survey; cost one wasted 20-minute survey; survey drop of a good recording, for the toolkit] failed: the proven recording was dropped for 14 bytes that differ from the dump (Snapshot code); cost a second survey. Settled by the writers (`scan --writers` over 4,000 frames): all 14 are written by the game itself, and one is not code at all but the lives counter behind a RET. Warning sign: differing bytes that `refs` shows as write targets.
- [local: per-game observation from the survey] worked: the object loop at 0x87E9 gives the figure list directly (count, table 0xA100).
- [local: figures drawn after a full redraw, R as the game's clock] worked: an empty mask-and-data picture given to the plotters removes the figures and keeps time and R exact, where skipping the plotters would double the game's speed in light passes
- [local: at a picture look; cost 1 repair; a figure hidden by ink = paper cells] failed: the original draws the bat into the score panel's black-on-black cells as it leaves by the side gate; the sprite slid over the panel. Warning sign: ink = paper cells beside moving figures. Clip the sprites there and compare what is seen, not what is written.
- [local: window check past frame 6,000; cost 2 runs] failed: 9 "left over" faults (14454-14808) were one outline pixel holding an episode open over mid-draw samples. Print each frame's pixels before repairing.
- [local: the originals must stay in the file and are emptied by the setup] worked: maker reads the pairs, then the setup fills mask 255 data 0.

## Friction
- reuse: [none: nothing this stage]
- retries: [local: B1, 5 one-dot mismatches] a front figure's 1-pixel outline lay on the lit dot of a figure behind (frames 6258-8854); the own-dots check counted only masks as cover. It now counts a front figure's shown outline too; planted: an outline over a figure's own dot.
- environment: [none: nothing this stage]
- hand-rolled: [none: nothing this stage]
- scratch: [none: nothing this stage]

## Technique use
- [none: no card or probe used in this survey stage]

## Lesson use
- [none: no shared lesson applied in this survey stage]

## Stage log
- 2026-12-29 paint names: one black and one outline entry in every figure (a capsule's colour by letter is its ink, palette entries 1 and 4-15); every figure shows the same colours as before (8,970 pattern pixels compared).
- 2026-12-29 the ball goes behind the boss's face; bright magenta, yellow and cyan replaced by calmer shades. The whole-recording replay is still to run on this build.
- 2026-12-30 sprites clipped at column 64 (side gate); the verify compares what is seen; planted: the window left out.
- 2026-12-22 stage A0 again with the person's recording (Snapshot code settled), stage A1 (design: empty picture for three plotters, sprites at each plot, half steps).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.1: pictures made at start-up from the player's copy; derived 26,820 bytes before, 330 after.
