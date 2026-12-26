# pinball (16K, one-table pinball with ball, four flippers and score)

Techniques: `patch.restore-speed`

## Next session
Stage: B1 (the hooks) closes with this check; B2 is open. Inputs: pinball.z80 sha256 4615da7923d0, pinball.rzx sha256 be42adf64fea, 15356 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 983 (0x03D7); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: pinball.nex: tail at 0x5C7A (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (103 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: the PC is inside the ROM BEEPER call of the title tune, not a BASIC loader (known toolkit fault); plain .nex boot passes in the simulator
- Recording proof: 50/54 chunks of Pinball Wizard (1983)(CP)(16K)[re-release].tzx in the recording's start RAM (93%; needs 27): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes: the ball and the flippers (preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls. Slight colour clash (0.5% of frames): the smoothness route counts as well as sprites.
- Coverage: 15356 recording frames; 4 screen writers/callers never ran (0x5EAE, 0x5F76, 0x720C, 0x7FDB).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: jump table 0x7200-0x720C fronts four ball routines 0x7291, 0x7345, 0x73EB, 0x74AD, each OR-writing the screen (0x72F6, 0x739C, 0x7457, 0x751F). 0x75C8 reads a byte from a copy at 0x6000 up and writes one masked screen byte (IX list): single pixel restore/plot, 159010 calls.
- observed: 0x7A19 is an OR plotter (0x7A24 OR (HL); LD (HL),A, IX row-address list), 6 callers: 0x7943, 0x7979, 0x79B8, 0x79ED (after the flipper key reads at 0x790C) and 0x7B9E, 0x7BB2. Its graphics come from 0x63C0 / 0x6780. 0x7E14 copies 8 rows (0x7E26), callers 0x7D9A, 0x7DA7.
- observed: pacing: 13940 interrupts accepted in 15356 frames; survey play facts: pace cpu, no back buffer, no XOR, R not read, hook page slot free.
- observed: keys tested in the simulator from the recording's start snapshot (title screen): ENTER starts, 0 works the plunger, then the table is in play; the recording then uses Q and P for the flippers. `- Pace start:` 439-445:ENTER; 574:0; 578-581:0; 585-588:0; 592-616:0 (the recording's frames; `ENTER then 0` should serve).
- observed: recording proof is below 64 chunks because the game is 16K (54 chunks in all); the recording's start RAM differs from the re-release .z80 snapshot of the same release in 60 bytes above 0x5B00 (system variables, stack, 0x5E15-0x5E1B, 0xFF1C-0xFF45): no patched code seen.
- observed: the listed 1983 16K .tzx was not in the game folder; the unmodified 16K re-release .tzx of the same game is the file processed (its .tap and .z80 agree).
- inferred: 0x7A19 draws the flippers; the four jump-table routines draw and move the ball by direction.
- settled at A1: main loop 0x7012 (6,610 passes in 15,355 frames, 2 to 3 frames each); the ball's old edge is put back from the tile map (0x75C8); collision reads screen pixels (0x7585 for the ball's next edge, 0x7A5C for a flipper's sweep); the table is drawn once from the tile map 0x6000 at 0x713B.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the main loop 0x7012 calls the flippers (0x7900 -> 0x790C: keys, then every pass the four flippers drawn again) and the ball (0x7200: seven part steps, each at most one pixel across and one pixel up or down, with counted delays 0x7283 between them). The ball is a list of its 12 edge pixels at 0x5B40 (address high, low, bit), a 5 x 5 disc whose inside is drawn once at 0x7067. A step ORs the new edge on (0x72F6 right, 0x739C left, 0x7457 up, 0x751F down) and puts the table back under the old edge, one pixel a call, from the tile map (0x75C8).
- The screen is the collision map: the ball tests its next edge against the screen (0x7585 AND (HL)), then takes the tile's kind from 0x6000 / 0x6400; a flipper that changes pose tests its sweep (graphics 0x6300 / 0x6700) against the screen (0x7A5C AND (HL)) and pushes the ball it finds there. So the ball and flippers must stay in the ULA pixels, and no drawing is taken away.
- Routine 0x7291: figure plotter. Evidence: 0x72F6 LD (HL),A
- Routine 0x7345: figure plotter. Evidence: 0x739C LD (HL),A
- Routine 0x73EB: figure plotter. Evidence: 0x7457 LD (HL),A
- Routine 0x74AD: figure plotter. Evidence: 0x751F LD (HL),A
- Routine 0x7067: figure plotter. Evidence: 0x7098 LD (HL),A
- Routine 0x75C8: erase. Evidence: 0x75F0 LD (HL),A
- Routine 0x7A19: figure plotter. Evidence: 0x7A25 LD (HL),A
- Routine 0x79F6: erase. Evidence: 0x7A03 LD (HL),A
- Routine 0x7AF5: erase. Evidence: 0x7B06 LD (HL),A
- Routine 0x7E14: character printer. Evidence: 0x7E27 LD (HL),A
- Design: sprites laid exactly over the game's own ball and flippers; the game is left whole. The ball sprite has the ball's own 21 pixels in black and a 1-pixel white edge (1.0: dark white in a black edge). It is moved at the end of each one-pixel step, so the pixels a step adds lie under the edge of the sprite still at the old place (a one-pixel move up, down, left or right stays inside the 4-neighbour edge) and are never seen in the wrong colour. The colour of the cells the ball crosses (paper cyan, white, yellow, magenta; inks black, blue, red) no longer reaches it.
- Hooks (as built): ball 0x7342, 0x73E8, 0x74AA, 0x7582 (each LD A,0 / RET, three bytes, the only exit of a step that moved; also reached from the flipper push 0x7A90 / 0x7AA1 and the plunger 0x7C2E): the sprite one pixel on, then A = 0 and the flags the loop's last compare left (CP 10, 4, 7, 1), which 0x7AA7 JR NZ tests. New ball 0x7003 (JP 0x7067) and 0x700C (CALL 0x7067): draw, place from the edge list, show. Ball lost 0x7B36 (CALL 0x7B8D): hide the ball first. Flippers: the six CALLs of the drawing 0x7A19 and the six of the erasing 0x79F6 (changed at B1: a pose's sprites go on when the game has drawn it and off when it starts to erase it, so they never differ from the picture while the raised flipper's sweep pushes the ball; the routines' own first bytes cannot be hooked, 0x7A38 and 0x7A16 jump to their third).
- Pictures: ball 1; flippers 2 poses for the left pair and 2 for the right pair, 2 patterns each (rest 24 x 16, raised 16 x 24): 9 patterns, 17 sprites, at most 9 shown. All loaded at the start; no cache.
- Hook memory: 0x8000-0x8B1F (hooks, then the tables at 0x8200). The game is a 16K game: 0x7FDB-0xFFFF was never touched in the whole recording, so the hooks and their state sit in plain RAM, nothing is paged and interrupts stay on. Start-up tail 0x8C00, in the same unused RAM (changed at B1: 0x5C7A lies in the system variables).
- Timing: the game is paced by the processor alone (a pass has a median of 100,939 T in 0x7200, 2 to 3 frames). A step takes about 4,500-4,900 T; the hook runs at the game's speed with NEXTREG only and adds about 75 T. It is paid back in the delay between part steps: 0x7281 LD B,64 becomes 63 (130 T in each of a pass's six delays). Measured in the simulator: 0.997 over the passes.
- Settled at A1: render.composition.xor false (0x72F5 OR (HL)); render.target.back_buffer false (0x72F6 LD (HL),A on the screen); render.paints_figure_attributes false (the ball and flipper routines store pixels only); screen.gameplay_reads_figure_pixels true (0x7A5C AND (HL)); mem.hook_page_slot_free true (nothing above 0x7FDB is used); hook.updates_visible_image true (the ball moves on the shown screen); exec.game_reads_r false (survey).
- Chosen: patch.restore-speed (the hooks never change the speed, so there is nothing to give back; every pass of the verify runs at another CPU speed). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0x72F5 OR (HL), no XOR figure); patch.pixel-ownership (the game puts the table back itself, 0x75F0); patch.virtual-read (0x7585 and 0x7A5C keep reading the real screen); patch.pace-limiter (the game's own delay at 0x7283 is shortened by the hooks' time instead); patch.inbetween-views and patch.figure-glide (the ball already moves one pixel at a time); patch.ink-rectangle-sprites (no figure paints a cell).
- Nearest finished game: Cauldron (sprites over a screen that is left as the game draws it); here the figures are OR drawn, not XOR, and there is no toggled key list: position and pose are read from the game's own variables.
- Blitter evaluation: not used: 9 patterns loaded once at the start and at most 9 sprites set, one of them a step.
- Default 1: the ball and all four flippers are sprites, solid, from every routine that draws them.
- Default 2: met: the table, plunger, targets, lights, score, bonus and text stay on the ULA: the hooks write no byte of the screen, and the verify compares all of it at every pass.
- Default 3: met: the ball is in front of the flippers, the flippers in front of the table, as the game draws them in a pass (sprite 0 on top).
- Default 4: met: one fixed colour per figure type in the build's patterns: ball black in a white edge of 1 pixel (since 1.1), flippers dark white with their own black drawing, as in the original (they stand on white cells only: attribute 0x38 in all their cells).
- Default 5: figures stay as long as the original shows them: the ball from 0x7003 / 0x700C until its pixels are erased (0x7AF5-0x7B34, right before 0x7B36); the flippers from their first drawing (0x7BC0) on, also behind "Hit ENTER to start game" (0x7B69) and into the next game, where the table is drawn again over 1 to 3 frames and they come back at 0x7160.
- Hide 0x7B36: the original keeps its figures +0 frames (random keys)
- Hide 0x79F6: the original keeps its figures +0 frames (recording): the pose is erased there, the other pose is drawn right after its sweep
- In play: yes. Clash: yes (the ball takes the colours of the cells). BASIC: no (41 % of the time is spent in ROM code). Edition: 16K, one.
- See-through effect: yes: the figures stored at 0x72F6, 0x739C, 0x7457 and 0x751F are ORed, so table ink under the ball joins it; kept as the NXC option `Original see-through`, off (the ball's sprite is left out)
- Player colour: game ink 0, bright 0: the ball is stored as ink pixels, and the cells it crosses have black ink but for some blue and red ones (dark white in 1.0; owner 2026-12-26: "not every game should have a white character").
- Ball in black: over white paper (under it in 2,133 of the 7,428 cases counted at the passes of the recording) a dark white ball shows only as its thin black edge; black with a 1-pixel white edge is seen best on all four papers it crosses (cyan, white, yellow, magenta) and is the original's own ink. An option in 1.0, the only look since 1.1.
- Player figure: frame 1153, 118,136-122,140: the ball, the 12 edge pixels of the list at 0x5B40; the keys move it through the plunger and flippers
- Figure outline: shape: 1 pixel, up / down / left / right, white, on the ball: it parts it from the black letters, lamps and slopes and is not seen on white ground; the flippers' own drawing already ends in a 1-pixel black line, which serves as theirs. NXC option `No figure outlines`, off (the ball then keeps its place one step late at most)
- Paint names from the start: RECOLOUR (ball, left flippers, right flippers), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the tile map 0x6000-0x62FF and colours 0x6800-0x6AFF are the hook for a later table paint).
- Controls: the game's own keys (any key of the Q row, any key of the P row, any key of the 0 row for the plunger). A joystick is offered through the toolkit's option, off by default: left = Q, right = P, fire = 0; keyboard reads 0x790F, 0x7984, 0x7BD4, 0x7BDC, 0x7C1A.
- Draws 0x5E99-0x5EB3, 0x5EDC-0x5EED, 0x5F10-0x5F21, 0x5F40, 0x5F7B, 0x7E6F, 0x7FC5-0x7FC8, 0x7FE2: lamps and letters of the bonus (colours only), stays.
- Draws 0x6B4C, 0x6BDC: title screen colours, stays.
- Draws 0x7098, 0x70BB: the whole ball at its start, sprite over it.
- Draws 0x715E: the table's colours, stays. The table's cells come through 0x7E27.
- Draws 0x71D8: a cell line drawn with sound at the start, stays.
- Draws 0x72F6, 0x739C, 0x7457, 0x751F: the ball's new edge, sprite over it.
- Draws 0x75F0: the table back under the ball's old edge, erases.
- Draws 0x7A25: flippers, sprite over them.
- Draws 0x7A03: a flipper's old pose, erases.
- Draws 0x7B06, 0x7B2A: the lost ball, erases.
- Draws 0x7BCF, 0x7BE7: the blinking key hint in the corner, stays.
- Draws 0x7C48: the plunger's spring, stays; the ball is drawn inside it (lines 1-5 of its 14) and goes down with it a line a step: the ball's sprite follows (hook at the CALL 0x7BEC; corrected at B2, the design took the picture for the spring alone).
- Draws 0x7DE8: a sign set blinking (only in the recording), stays.
- Draws 0x7E27: characters: table, score, texts, stays.
- Event first start: title, then the table; the ball at 0x700C, flippers at 0x7BC0.
- Event menu: title only, figures none.
- Event room change: none, one table.
- Event lost life: the ball goes at 0x7B36, flippers back to rest (0x7B8D); next ball at 0x7003.
- Event game over: figures: no ball, flippers stay; text at 0x7B53.
- Event second game: 0x7006, table drawn again, flippers stay, ball as at the first start.
- Event pause: none.
- Event box: none.
- Event pick-up: none; lamps change colour.
- Event level end: none.
- Event ending: none.
- Reads its own picture: yes at 0x7585 (the ball's next edge) and 0x7A5C (a flipper's sweep); no-trace trial: 212 of 12,000 recorded frames differ. So the game's own ball and flippers stay under the sprites, as designed.
- Not understood: none.
- Pace start: 300-700:ENTER; 800-880:0; 886-888:P
- Pace keys: P, Q, 0
- Pace pass: 0x7012
- Not covered: the ball lost at the drain (0x7AF5 never ran in the recording; random keys reach it: ball gone at once in 12 of 15 looks, the other 3 followed something else that moved) and the full bonus sequence (0x5EAE, 0x5F76, 0x7FDB never ran); it writes attributes and lights only. The unit cases lose the ball from play and bring the next one.
- Clean scenery: possible (the table is a map of tiles, 0x6000)
- Design asks: see-through, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9927 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1393, (64, 147): look there); g not judged: items the notes keep on the ULA ("the table, plunger, targets, lights, score, bonus and text stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: no figure of the original could be told from its scenery at any moment (18 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)

## Results (B1, B2)
- Speed test of 1.1 (2026-12-26): 0.9297, and exactly the same for 1.0: no measure of the hooks. The plunger is let go by the frame, so the ball starts a little otherwise and the two runs are different games (the build's ball is lost at pass 210, the original's plays on). The mean time of a pass over five runs of 210 to 401 passes each: 151,036 T in the build, 151,965 T in the original (1.006).
- Verify: from the original's state at every pass (0x7012) the original and the build play one pass side by side with the recording's keys: registers, all memory and the whole screen equal (the build changes no pixel of the game's screen); each pixel a step of the ball adds lies under the ball's sprite when it is stored; at the end the ball's sprite is exactly over the ball and each flipper's sprites over the pose the screen shows.
- Own bytes over the whole recording (15,356 frames): the hooks, tables and tail (0x8000-0x8CFF) are never read, written or run by the game.
- How the figures end and what is drawn over them: the ball is erased when lost (0x7AF5, off at 0x7B36), drawn inside the plunger's picture while it is pulled (0x7C48, the sprite follows), drawn anew at its place when it is let go (0x7003); the flippers go with a new table (0x7142, their pictures drawn over for 1 or 2 frames before 0x7160 draws them again). Each looked at in single frames.
- Unit cases: the ball stepped over the whole table in all four directions, the flippers through every order of the two keys, the ball lost and the next one. the plunger pulled line by line. 14 broken builds, each caught.
- Pace (simulator): 0.996 of the original over the passes: the hooks add about 75 T a step, the delay gives 780 T a pass back.
- Look moment 1: same scene, score 350 and four balls left on both; the ball at the lower right of the lit letter G: a black blot joined to the letter in the original, a light grey disc with a black edge in the build, two pixels further on its way and in front of the letter; lamps and bumpers the same.
- Look moment 2: score 605 on both; the ball under the blue 20 at the tip of the left field, on white and yellow: a solid black dot in the original, a grey-white disc with a one-pixel black edge in the build, a pixel right and two up; nothing left behind of its way.
- Look moment 3: score 695 on both; the ball lies between the left slope and the raised flipper at the same place on both sides, whole, its edge closed; flipper lines the same; on this white ground the ball stands out by its edge only (since 1.1 the ball is black).
- Look moment 4: the same resting ball some time later, still at the same place on both; flippers, slope and table unchanged, no dots, no second ball.
- Dependencies: the game reads the ball's and the flippers' pixels back (0x7585, 0x7A5C); they stay on its screen.

## Lessons
- [local: the ball in dark white by rule, black as an option] failed: on the white and yellow cells it was a thin ring only; the black one in a white edge is the original's own colour and is seen on every paper
- [local: the survey's loader warning does not apply to this game's title tune] failed: the start-state warning says loader snapshot while the game is in its own BEEPER call
- [local: start keys of a game with a recording] worked: replaying the recording's first keys in the simulator shows which keys start play

- [local: a game whose screen is its collision map] worked: before leaving out a plotter's stores, list who reads the screen; here two readers need the ball's own pixels, so the sprites go over them instead of replacing them
- [local: the whole ball is 12 pixel addresses] worked: a replay with a probe at the four step exits gave the shape (one shape in 31,813 steps), its range and every colour cell it crosses in 45 seconds

- [kb lesson.displaced-loop-entries] failed: a hook of four bytes at the flippers' drawing routine lay under the loop's own jump (0x7A38 -> 0x7A1B): the pass took three times as long; the calls were hooked instead. Warning sign: a routine that starts with two loop counters
- [local: the way out of a step routine carries flags its caller tests] worked: a unit case that compares all registers after each single step found two of four exits with another compare than the last one in the listing (an earlier JR Z leaves the loop)

- [kb lesson.figure-drawn-inside-another-picture] failed: the ball's sprite hung in the air while the plunger was pulled; a verify at every pass of the main loop, 13 broken builds, the look and the counted B2 check all passed, because the main loop does not run while the key is held. Found by comparing the sprites with the game's own picture at every frame of a ball's end and a new start. Warning sign: a drawing place answered with "stays" whose picture was not looked at

## Friction
- reuse: [none: nothing at survey]
- retries: [none: nothing at survey]
- environment: [none: nothing at survey]
- hand-rolled: [none: nothing at survey]
- scratch: [none: nothing at survey]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: sprites laid over the game's own ball and flippers; no drawing removed).
- 2026-12-23 A1 checked against the game's own file: every drawing place and event answered; design unchanged but for the flippers at game over.
- 2026-12-23 stage B1 (hooks, engine, verifier).
- 2026-12-24 stage B2 (verifier, looks, a fault found frame by frame (plunger), beta): survey skipped: the survey was filed at stage 0.
- 2026-12-26 1.1: the ball black in a white edge, the option for it gone; no hook changed.
