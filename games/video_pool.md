# Video Pool (48K, top-down pool game with numbered balls)

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 (verify, look) done, beta, build 913714c0 (1.1, 9932483b: only the cue ball's colour differs); an earlier build, e26bb262, had passed it too and then failed an independent emulator test (Design changes), which 913714c0 has passed in two emulators. The whole-recording verify with stamp (B3) and a board are open. Inputs: Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 sha256 9f0b74882d51, rec.rzx sha256 51520ed4555e (48,042 frames, all replayed). Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 0x0038 (interrupt handler, returns to 0xB91C); IM 1, DI in the handler, I = 0x3F; SP 0xCFF8; border 0.
Tested in the simulator from the snapshot: the intro runs by itself; key 0 goes to the options menu; B begins the standard game (table with six numbered balls and the cue ball). Menu text: left = M, right = SYMBOL SHIFT, fire = SPACE (M then SPACE moved the cue ball). Keys K keyboard, I Interface 2, J Kempston, C cursor.
Plain .nex: tail at 0x5B00 (converter default), simulated boot OK.
- Recording proof: 58/93 chunks of Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 in the recording's start RAM (62%; needs 47): proved, the recording holds the file to process
- Recording against file: 2122 bytes differ, data tables, variables and text; 0x9AAD holds 0x78 in the file and 0x2A in the recording (a character operand). No cheat seen.

## Suitability and coverage (stage 0)
Moving figures: yes (six numbered balls, the cue ball and the aim cross move over the table). Clash measured NONE (0.2% of frames): balls take the table colours.
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x959F is a 3-byte-wide XOR sprite plotter (LD A,(DE) : XOR (HL) : LD (HL),A, B rows), DE = graphics (0xD000-0xDA7F region), 71% of screen pixel bytes; reached under 0x9548, 0x8297, 0x93FF.
- observed: 0x93B3 is an XOR horizontal-span / line filler (0x93DF-0x93FC), 36 of 51 CALL sites reached: table edges, gauge and panel.
- observed: 0x9E7C prints characters (scores, pocket labels); 0x94EB fills rectangles (the table).
- observed: 0x8297 tests object flags (IX+13), stores the position to 0x95D8 and calls 0x9548 (ball redraw).
- observed: no back buffer, XOR straight to the screen; the survey reads pace as frame-wait; LD A,R runs at 0x85D4 and 0xA026.
- inferred: figures are the seven balls and the aim cross; the player is the cue ball with the cross.
- settled at A1: no rule reads the screen (the readers are the XOR plotters' own reads, the clears and one LDIR at start-up; ball meetings are worked out from the records at 0x8A88); 0x9371 draws the aim cross.
- observed (A1): the game runs inside its interrupt: 0x80F0 calls 0x9155, a list of up to 25 tasks at 0x91DF (address, period, count). During a shot the ball mover 0x86C1 and the ball drawer 0x827E run every interrupt, 50 times a second. 0x80DE runs a routine outside the interrupt with the handler cut to EI / RET.
- observed (A1): whole recording, 48,042 frames, 93,094 ball draws: kept as a list that a draw switches on or off by (ball, x, y), the list never held more than 10 balls and was empty at the end, so every ball drawn is taken off by the same draw or by one of the clears below.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): every ball on the table, every potted ball and spare cue ball in the panel and the balls of the rack go through 0x9548 (A = ball, 0 the cue ball, 1-6 numbered; (0x95D8) = x, (0x95D9) = y; graphics 0xD000 + 48 x ball + 336 x (x AND 7), 16 rows of 3 bytes, already shifted), which XORs them on the screen. The aim cross goes through 0x9371 (place at 0x86BA / 0x86BB), five short XOR lines. Drawing again takes away. No attribute is written by either.
- Routine 0x9548: figure plotter. Evidence: 0x95A2 LD (HL),A
- Routine 0x959F: figure plotter. Evidence: 0x95A7 LD (HL),A
- Routine 0x9371: figure plotter. Evidence: 0x93E1 LD (HL),A
- Routine 0x93B3: rectangle filler. Evidence: 0x93EF LD (HL),A
- Routine 0x94EB: rectangle filler. Evidence: 0x950E LD (HL),0
- Routine 0x947D: rectangle filler. Evidence: 0x94D9 LD (HL),0
- Routine 0x9E7C: character printer. Evidence: 0x9ED5 LD (HL),A
- Settled at A1: render.composition.xor true (0x95A1 XOR (HL)); render.target.back_buffer false (0x95A2 LD (HL),A on the screen); render.paints_figure_attributes false (0x9548 and 0x9371 store pixels only); screen.gameplay_reads_figure_pixels false (no reader of 0x4000-0x57FF but 0x95A1, 0x95A6, 0x95AB, 0x93DF, 0x93EC, 0x93FA and block clears over 16,400 frames); exec.game_reads_r true (0x85D4 LD A,R places the aim cross, 0xA026 LD A,R the cue ball's part pixel); mem.hook_page_slot_free true (the handler never touches slot 3; free RAM is there anyway).
- Design (as built): the ball drawer 0x9548 stores nothing any more (its XOR (HL) and LD (HL),A are NOPs) but runs on with its own R and registers. The hook at its entry switches the entry (ball, x, y) of a list on or off, as the XOR did, and the entry's sprites with it. A ball in the panel (it always stands at line 20; the test is y below 40) is the game's own blue drawing: the hook gives the drawer its six stores back for that one draw. The cross does the same at 0x9371; its lines go through a routine the gauge and the panel use too, so that routine's three stores are NOPs only while the cross is drawn. The table, cushions, gauge, panel and text stay on the ULA and are drawn as before; with no ball in the pixels, nothing under a ball can be left damaged.
- Hooks (as built): 0x9548 a draw; the CALL at 0x82AD the first half of a move: the entry is lifted, its sprites stay until the second half sets them down, so a moved ball never blinks; the same CALL for a ball just potted (bit 5 of its flags at IX + 13) has no second half and takes it off at once; the CALL at 0x9FF7 the first half when the balls roll to their places; 0x9371 the cross, the CALL at 0x85F0 its first half. Clears: 0x94E3, in the table clear 0x94C5, a line of cells: the balls whose middle stands in it go; 0x95DA, 0xACEF, 0xB22E (whole screen) run in the hook a third of the screen at a time, the figures of a third go when half its lines are black. 0x80F0, the interrupt's start: what could not be shown before is shown now, and a lifted figure never set down goes.
- Beam: a ball's sprites are written while the beam is on none of the lines they leave or come to: at once (111,770 of 111,780 draws of the recording), else at the next interrupt (10); a routine outside the interrupt waits those lines. The verify counts any other write as a fault.
- Drawing places (every writer of the screen over 48,042 frames): 0x95A2-0x95AC balls: sprite on the table, stay in the panel. 0x93E1, 0x93EF, 0x93FC lines (gauge, panel, table): stay; the cross's: sprite. 0x94D9 and 0x950E clears: stay. 0x95E3, 0xACF8, 0xA906 whole-screen clears: stay, the first two in the hook. 0x9DBD, 0x9ED5, 0x9F0A characters and gauge: stay. 0xAA15, 0xAAB4, 0xABD1, 0xABEE, 0xB157 the score table and name entry after a game: stay, no ball there. 0x94FF, 0x95F5, 0x9E8B, 0xA90F, 0xAB9F, 0xABDA, 0xAD01 colours: stay.
- Event start of a game: the balls stand in the panel, roll to their places, all by 0x9548. Event potted ball: one draw takes it off, a numbered one may be drawn again in the panel, the cue ball is not drawn again until the next shot: with all balls at rest some 72 frames without any draw. Event foul, new cue ball: the same drawer. Event end of a game: 0x9520 takes every ball off by a draw, or the balls stay with GAME OVER and go with the whole-screen clear 0x95DA. Event end of a table with two players: 0x947D draws off the balls near the edges, 0x94C5 clears the others with the table. Event pause: not reached.
- Hide 0x94E3: the original keeps its figures +0 frames (measured from three states of the recording: a ball goes with its own line of cells, the whole clear takes 1.0 frame)
- Hide 0x95DA: the original keeps its figures +0 frames (the clear takes 1.8 frames from the first third to the last; the figures of a third go when half its lines are black)
- Hide 0xACEF: not reached: with a ball on show; 0x9520 has taken every ball off before the name entry comes; the same hook as 0x95DA
- Hide 0xB22E: not reached: with a ball on show; the code belongs to the intro, which draws no ball; the same hook as 0x95DA
- Pictures: 7 balls and 1 cross, made at the build from the unshifted graphics 0xD000-0xD14F; a ball is 15 x 15, with its outline 17 x 17, so it takes three sprites: the ball with its outline's left and upper side, and one each for the outline's right and lower side (the same two patterns for all). Ten patterns in all, loaded once. At most 7 balls and the cross are on at a time; the list has room for 16 balls and the cross.
- Hook memory: 0x6000-0x6AC3 (free: 0x5D98-0x8039 was never touched in the whole recording). Start-up tail 0x5B00.
- Interrupts: the hooks run mostly inside the handler with interrupts off, sometimes after the ROM beeper has turned them on (0x9786 with the handler cut to EI / RET, which touches no hook state). The list is updated with interrupts held off and the state found is given back (patch.iff-safe-read).
- Timing: one draw takes 2,450-2,550 T in the original and as long in the build: hook, silent drawer at 28 MHz, then a wait (W_DRAW 224 rounds, set in an emulator with the 48K's memory waits: 224 and 226 put the build at most 1 frame ahead in the break shot measured; over 30,700 frames of other shots up to 2 ahead or 1 behind, 216 to 222 up to 2, 228 up to 2 behind and 231 up to 5). The original loses interrupts in its busiest frames and so does the build, in nearly the same ones. Without memory waits (simulator) an interrupt takes 600 T more on average.
- Smoothness: the balls already move 50 times a second to the pixel; what goes is the blink of the XOR erase and redraw in view of the beam.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x85D4 LD A,R; the drawer's instruction count depends only on y AND 7: 16 rows when 0, else 15); patch.restore-speed (hooks at 28 MHz, the caller's speed given back); patch.iff-safe-read (hooks run with interrupts on or off). Rejected: patch.xor-overlay-keep-ula (its pixels are read by nobody, and an overlay would leave the black balls round a gap in the digits); patch.xor-shadow (each figure is a sprite already, no shadow screen is needed); patch.figure-glide and patch.inbetween-views (already 50 steps a second); patch.pace-limiter (paced by the interrupt, 0x80F0 DI).
- Nearest finished game: Cauldron (a list of figures that a second XOR draw switches off), with That Sinking Feeling for the plotter that draws nothing any more. Differences: one plotter, 8 pictures, no screen reader, no colour cells; the game lives in the interrupt.
- Blitter evaluation: CPU: 10 patterns of 128 bytes once at the start, in play 15 attribute bytes a draw in one block (2.3 draws a frame on average, 14 at most: 35 and 210 bytes a frame): far below the crossover.
- Default 1: met: every ball on the table and the aim cross are sprites, solid, from every caller of 0x9548 and 0x9371 (111,780 draws). The balls in the panel stand still in a panel of one paper and are the game's own drawing.
- Default 2: met: table, cushions, pockets, power gauge, scores, text and the balls in the panel stay on the ULA; the screen equals the original's without its balls after every interrupt.
- Default 3: met: balls never overlap by more than their outlines (the game's own collisions keep them 16 apart); the cross meets no ball; the verify compares every sprite pixel where no two outlines cross.
- Default 4: met: one fixed colour per figure type, from a table in the build (KINDS): cue ball black as in the original (since 1.1), balls 1, 3, 5 dark blue, balls 2, 4, 6 dark red, aim cross bright green, the colour it has on the black cushions in the original; black edge round all; never read from the screen; the numbered balls' provisional. In the panel a ball is the game's own blue.
- Default 5: met: figures stay as long as the original shows them: every ball is taken off by the game's own second draw or with the clear that takes it (Hide lines).
- See-through effect: no: the balls are full discs; the XOR shows only where two balls' boxes touch or at a cushion's edge, for a frame, and is no intended effect (the survey's candidate 0x93E1-0x93FC is the line filler of the gauge and cushions)
- Player colour: game ink 0, bright 0: the cue ball is black on the green table in the original, whose cells 0x9607 LD (HL),96 colours black on bright green (dark white in 1.0; owner 2026-12-26: "not every game should have a white character").
- Player figure: frame 1153, 209,135-223,149: the cue ball, the one ball with no number (graphic 0xD000), moved by the player's shot
- Figure outline: shape: 1 pixel, up / down / left / right, black, on every ball and the cross; the cue ball, black on flat green, needs none to stand out: its line is as black as the ball and only keeps it the size of the others; the digit is a gap in the ball's ink and stays open, so the table shows through it as in the original, with no line inside it. NXC option `No figure outlines`, off; the cross keeps its line there too: it is green and crosses the green of the pockets
- Attribute squares: none: neither plotter writes colours
- Clean scenery: possible: the table is flat green with black cushions; the panel's cells have one paper
- Visible-colour proof: method: at every interrupt and draw the colour cells of the build after it against the original's; cells checked 1,443,692; cells still holding a figure colour 0; cells the original shows a ball in 1,443,692 (its balls take the table's or the panel's ink).
- NXC options: `No figure outlines`.
- Paint names from the start: RECOLOUR (cue ball, ball 1 to ball 6, cross), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the table is drawn by 0x9243 and coloured by 0x9607 LD (HL),96, the hook for a later table paint).
- Controls: the game's own menu stays: keyboard, Interface 2, Kempston and cursor.
- Pace start: 5-9:0; 40-44:B; 700-760:M; 800-860:SPACE
- Pace keys: M
- Pace pass: 0x9155
- Not covered: not reached by the independent emulator test: typing a name and the table of the best (the recording has them, with no figure on show), two players (with it the table clear 0x94C5, which the recording does not reach either), small pockets, the game variations, the table editor. The trick-shot screens in 0xA702-0xC5FF ran in part only; they draw balls through the same 0x9548 (0xC281, 0xC2F1), so the hooks take them, but no replay proves them.
- Design asks: see-through, outlines, colour differs, colour none
- Look moment 1: (build 913714c0) the same table as the original, all balls in the same places: 1, 3, 5 dark blue, 2, 4 dark red, the cue ball dark white (black since 1.1), each with a black line round it; the digits read green, as the table shows through; no ball left where one was
- Look moment 2: (build 913714c0) the same places; the panel is the original's: ball 6 and the three spare balls blue; the cross on the left cushion green as there, a step from the original's
- Look moment 3: (build 913714c0) as moment 2; the cross green on the upper cushion, clear on the black, as in the original
- Look moment 4: (build 913714c0) as moment 2; the cross on the lower middle pocket green with a black edge, where the original's is black; cushions, gauge, scores and text the original's
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 7 figure(s), never read at any moment (first frame 1461 (build frame 1459) at (0, 128)); holes in 1 figure(s) the original never shows in the same place and pose (frame 1461 (build frame 1459): 1 open pixel(s) at (3, 128)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 861, (197, 98): look there); h not judged: the gaps of 1 of 7 figure(s), never told from the scenery in the sprite's place and pose (first frame 1461 (build frame 1459) at (0, 128)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Design changes
- Independent emulator test of e26bb262 (2026-12-24), two faults. The potted cue ball stayed in the pocket for 72 frames when no other ball rolled: the first half of a move left the sprites up for a second half that a potted ball never gets, and the next draw came with the next cue ball. The spare cue balls in the panel, dark white on dark white paper, were black rings only. The dark red cross was hard to see on the black cushion.
- Repaired as a class: a potted ball goes with its own draw; a lifted figure not set down goes at the next interrupt whatever the reason; the panel's balls are the game's; the clears take each figure with its own part of the screen (GAME OVER: the balls went 1 to 2 frames too early).
- Why the verify had passed it: it left out exactly that state, "a ball is lifted", from its comparison, and compared after draws only. The recording holds no such moment (its three potted cue balls had other balls rolling), so a replay alone cannot show it. Now every ball is also potted in a made-up case with no draw after it (28 of these fail on e26bb262), and what the sprites show is compared at the end of every recorded frame, with a draw in it or not.

## Lessons
- [local: the cue ball in dark white by rule] failed: the owner's rule is the original's own colour; the numbered balls keep new colours because their numbers must be read, the cue ball has none
- [kb lesson.deferred-hide-needs-guaranteed-end] failed: a potted cue ball stayed in the pocket for 72 frames: the first half of a move kept its sprites for a second half that never came, and the verify had an exemption for that very state. A state the verify excuses must have an end that the verify proves too.
- [local: simulator key probe, specific to this snapshot] worked: key 0 skips the intro to the menu, B begins.
- [local: every ball draw is a switch] worked: replaying the whole recording with a list that each draw switches, cleared where the game clears, ended empty; that proved the list design before any hook existed
- [local: a design by the numbers of a shorter run] failed: the survey stopped at 16,400 of 48,042 frames, so its free memory was proven for those only; cost: one more scan (12 minutes), which confirmed it
- [local: the design's picture size] failed: A1 planned one 16 x 16 sprite a ball; the ball's ink is 15 x 15, with a 1-pixel outline 17 x 17. Three sprites a ball. Sign: ink size + 2 above 16.
- [local: this game's pace hangs on interrupts it loses] worked: the wait after a draw was set in an emulator with memory waits, by comparing the balls' records frame by frame over a break shot; the simulator's time alone would have been 9 frames late in 45.
- [local: two builds of a game that takes its aim from R] failed: a frame-by-frame comparison showed different shots, though the build was right: the original picks the cross's place and the cue ball's part pixel from R after a HALT. With both reads fixed in both builds the shots are the same.

## Friction
- reuse: [none: no code written]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [none: a scratch free-run key probe on nexclash.simrun, dropped]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.preserve-r: used (every hook sets R to the original's; equal after every interrupt)
- patch.restore-speed: used (the drawer runs at 28 MHz, the caller's speed given back after it)
- patch.iff-safe-read: used (draws come with interrupts on and off)

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: balls and aim cross as sprites from a switched list; nothing drawn on the ULA for them).
- 2026-12-23 stage B1 (hooks, engine, sites): see Patch plan.
- 2026-12-23 stage B2, passed at the first counted check (build e26bb262).
- 2026-12-24 stage B2 open again: an independent emulator test found the potted cue ball left in the pocket; repaired, see Design changes.
- 2026-12-24 stage B2, the repaired build 913714c0 passed at its first counted check, after the independent emulator test.
- 2026-12-26 1.1: the cue ball black as in the original, the option for it gone; no hook changed.
