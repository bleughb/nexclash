# Pippo (48K, grid-board collect-and-dodge game with a buffered view)

Techniques: `patch.display-atomic-switch`, `patch.figure-glide`, `patch.restore-speed`

## Next session
Stage: B2 passed (beta); open: the owner's look, a board test, then B3. Start with: `python tools/runner.py -d FOLDER next`. Inputs: the start state after the game has decoded itself (frame 300 of the recording) and the recording from there, 196,685 frames; the tape is the file to process, and `python nexclash.py load` makes an accepted start state from it.

## New features
- New feature: Smooth movement, one pixel a frame

## Snapshot and start (0b)
48K; PC 664 (0x0298); IM 1, DI, I = 0x3F; up to 20 bytes below the interrupted SP; border 0. Plain: pippo.nex: tail at 0x5C92 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (32 bytes the game reads there, first 0x5B04); simulated boot: OK (registers, RAM, ROM view, paging). 
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM). Handled by: the start keys reach play from this snapshot (simulated), so no loader run is needed.
- Recording proof: 162/162 chunks of Pippo (1986)(Mastertronic).tzx in the recording's start RAM (100%; needs 64): proved, the recording holds the file to process

- Snapshot code: the program on the tape is scrambled (0x6000: XOR with the low address byte, then more steps) and is plain from frame 185 on. So the run's snapshot is the machine at frame 300 of the recording; a start state made from the tape differs from it in 52 bytes (screen cells, system variables, stack) and is accepted too
- ROM read by the game: 0x692D reads ROM 0x386E and calls the 3-2-1-GO countdown (0xFB00, drawn with the border) only where it is 0xFF. NextZXOS's ROM has another byte there, so the plain build carries Sinclair's ROM, with the start-up's register block at 0x3880 instead of 0x386E.
- Start keys: S on the loading picture, S on the title, 0 on the menu (`0 Game`). Default controls: Q up, A down, O left, P right (menu also: 1 Def keys, 2 Kempston, 3 Sinclair, 4 Cursor).
- File to process: the listed `Pippo (1986)(Mastertronic).z80` (ba013e4d) is a mid-load state (loading screen only, waiting on tape; 3 of 162 chunks in the recording), so `Pippo (1986)(Mastertronic).tzx` of the same folder is used (162/162 chunks).

## Suitability and coverage (stage 0)
- Open call 26409 -> 64970 (0x6729 -> 0xFDCA): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 172032 pixel / 3072 attribute bytes; machine search: 780552 frames explored from 8 start(s); nearest code run: 4 bytes away at 26405 (0x6725); prompts answered: 107. Disposition: fallback: a full-screen noise and clear for the menus (0xFDE7 LD (HL),A), not a figure; it is not hooked and draws as in the original; it runs outside play, when 0xA44E or 0x9C75 has already put every sprite off
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Moving figures: yes (preview: the player bug, balls, hats and items on the grid board).
- GATE: CHECK - one CALL site (0x6729 -> 0xFDCA, a full-screen routine, not a figure plotter by its size) not reached; open call above.
- Clash: CLEAR, 5.8% of frames; board and figures share one ink a band.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: the view is built in a back buffer at 0x8000-0x927F and copied to the screen by 0xA0BC (a 32 x LDI run); 0x9BE6 and 0x9EA8 are the largest buffer writers.
- observed: a second copier 0xEBE6 (LDI run) writes the screen for the menu and level cards; LD A,R at 0xA433 gives a random 0-7 (keep R).
- observed (B1): 0xA00D, and so the picture point 0xA05A, is also called by 0xA43B with B = 0 and 0x9BE0 = 0x40: the instruction pages draw their figures straight on the screen (4,800 draws in the recording). They are not figures of play and stay on the ULA.
- observed (B1): no board cell under a figure has ink = paper anywhere in the recording (180,046 figures): the original never hides a figure on purpose.
- observed (B1): after the last view of a level the original leaves the board with its figures on the screen for about 190 frames, the BONUS banner over it.
- observed (A1): the player is record 0, type 1; the grid lines are drawn over all figures, then the player over the grid.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the pass 0x9EEE waits until the last view was shown (0x9B9A), blanks the 9 object records (0x9EC6, table 0x9B00, 5 bytes: type, flags, x, y in 4-pixel units, animation timer), draws them again (0x9EE3), draws the grid lines over them (0x9E34), then lays the player over the grid (0xA38D). The IM 2 handler 0x9B9B -> 0xA081 copies the buffer to the screen (0xA0BC) once a view is ready and 3 interrupts have gone. Every figure's picture address passes one point, 0xA05A LD E,(IX+2) with HL = 0xAC4F + 72 * (3 * type + pose), 24 x 24 pixels, no mask.
- Routine 0x9BA5: figure plotter. Evidence: 0x9BED LDI
- Routine 0xA38D: figure plotter. Evidence: 0xA3BA LD (DE),A
- Routine 0x9E34: back buffer writer. Evidence: 0x9E6F LD (HL),0xFF
- Routine 0xA0BC: screen copier. Evidence: 0xA0BC LDI
- Routine 0x9E15: attribute writer. Evidence: 0x9E29 LD (HL),C
- Routine 0x9DCA: character printer. Evidence: 0x9DE9 LD (HL),A
- Routine 0x9C70: rectangle filler. Evidence: 0x9CAD LD (HL),0
- Object census (whole recording, 196,985 frames, 38,119 passes, 9 records): record 0 is the player (type 1, 37,954 draws, always through 0xA33B); types 3-21 are the things on the board, 3 poses each: 3 grinning hat face, 4 capsule, 5 the son, 6 flying hat, 7 spring, 8 ball, 9 helmet, 10 tin, 11 wheel, 12 boot, 13 scissors, 14 dollar, 15 barrel, 16 pencils, 17-20 the figures 1 to 4, 21 clock. Type 2 (dust, a thing appears) and type 22 (burst, pictures 66-68, first drawn at frame 40,298) are effects; but while the things are springs, type 22 is drawn with the spring's pictures (3 times in the recording, 268 draws). The only callers of the plotter that ran are 0x9F22 (erase, blank picture) and 0xA067.
- Settled at A1: render.target.back_buffer true (0x9BED LDI writes 0x8000-0x97FF); hook.updates_visible_image true (0xA0BC LDI is the one visible change); render.paints_figure_attributes false (0x9E29 LD (HL),C colours board tiles, which is the game's own play); render.composition.xor false (0x9BED LDI stores, 0xA3B9 OR (HL)); exec.game_reads_r: 0xA433 LD A,R, a random 0-7, so R is kept in the hooks; the logic finds things by the record table (0xA271) and the board map 0x9B3B, not by pixels; mem.hook_page_slot_free is true for slot 3 only: the handler and the ROM key scan use slots 0, 2, 4 and 5, the stack is near 0x5FF5.
- Design (as built): the picture hook at 0xA05A notes record, picture and place of every draw of the pass and gives the plotter the game's own blank picture (0xAC97, 72 zero bytes, the one the erase uses) for a figure, so the buffer holds the bare board and the plotter takes exactly its old time. Dust, bursts and the gravestone keep their pictures. When the visible copy is complete (0xA0B5) and the beam has left the picture the noted figures become sprites in one burst; then the hook draws the pictures into the buffer after all with the game's own routines (0x9BA5, 0x9E34, 0xA33B, 0xA38D), so all game memory is the original's again before the next pass and only the screen differs. The handler's entry 0xA081 moves the sprites between two views.
- Design changes at B1 and B2: (1) no hides at the pictures: the original leaves the last view on the screen, figures and all, under its BONUS or GAME OVER banner and through the picture change that grows from the middle, so the sprites stay, in their colours, and are cut where something lies over them: the figure's patterns are sent again without the pixels inside a rectangle. Hooks at the two IM 1 places (0xA44E end of play, 0x9C75 level build), half way through and at the end of each step of the picture change (0xA5DA, 0xA51D: a figure is cut when the change has passed it) and at 0xFDCA, where the board turns to white lines and melts before the menu: there the figures go into the picture from the buffer, as the original has them, and the sprites off. (2) The speech bubble's view has its own hook (0xA3D9): no player in it, the bubble over the figures: the same cut. (3) The hooks' time is paid back: the visible copy runs at 7 MHz and the hook waits out the rest. (4) Code in the ROM's free end and in the state page (page 25), patterns in banks 13-15.
- Glide: a pass takes 4 or 5 frames (21,906 of 5, 15,528 of 4, 651 of 6) and a figure steps 4 pixels a pass, 8 steps a tile. The sprite goes the step at one pixel a frame, from the old place when the view is shown (record number and type = the figure's identity). Display only: logic, collision and speed stay. Longer steps, a new type and a new figure are not glided. NXC option `Original movement steps`, off.
- Pictures: from the game's own table at 0xAC4F at build time, 60 poses of 24 x 24 with body and outline, 4 patterns each, in banks 13-15. The spring's 3 pictures are there once for each of the 8 colour numbers. 9 figures at most; each record has a pattern place for each of its 3 poses (108 patterns), filled the first time a pose is shown.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xA0BC LDI shows the view, sprites change right after it); patch.figure-glide (design.figures_in_front true: 0xA3BA LD (DE),A lays the player over all, nothing covers a figure but another figure; 4 pixels in 4-5 frames); optimise.pattern-cache (60 poses of 4 patterns are over the 128; a place a record and pose, no search). Rejected: patch.scratch-redirect (the blank picture does the same with no page); patch.xor-overlay-keep-ula and patch.xor-shadow; patch.attribute-shadow; patch.pace-limiter (the plotters keep their time); patch.inbetween-views.
- Nearest finished game: Preliminary Monty (each plot entry notes shape and place, one list is shown at the moment the view appears), with the glide of Quazatron; the blank picture that keeps the plotter's time is Gyroscope's design (not built yet). Differences: the blank picture is the game's own, so no graphics are changed; the shown moment is inside the interrupt handler.
- Blitter evaluation: CPU: 180 attribute bytes a view in one block, 360 bytes of pictures put back into the buffer in runs of 3, 512 pattern bytes in 2 blocks when a pose is new to its record: under 600 bytes a view, below the crossover; the 6 KB view copy is the game's own and keeps its length. e_fig 9 calls a pass at most (mean 4.7), 195 T each over the original; e_tick 1,240 T at most
- Pace: the plotters, the grid and the copy run in full; the copy at 7 MHz saves about 45,000 T and the hook gives back all but the hooks' own time, so a pass stays 4-5 frames.
- Default 1: the player and types 3-21 become solid sprites, every caller included; type 22 too while it is a spring.
- Default 2: the board, its grid lines and holes, panel, text, level cards and the pictures of the instruction pages stay on the ULA. The dust, the burst and the gravestone too.
- Default 2: met: every pixel of the original's view is on the build's board or under a sprite, checked at every view (`explained` in nexclash/pippo.py); 0xA43B's draws (B = 0) pass through
- Default 3: depth is the original's: the player over all, then the later record over the earlier.
- Default 3: met: sprites 32-35 are the player's, 4 * (record - 1) the others'; the broken build with the player behind is caught
- Default 4: one fixed colour per figure type from a table in the build; the player has the board's ink (below); 3 bright yellow, 4 bright magenta, 5 cyan, 6 yellow, 7 bright cyan, 8 bright green, 9 bright red, 10 green, 11 bright white, 12 red, 13 bright cyan, 14 bright green, 15 magenta, 16 bright yellow, 17 bright magenta, 18 bright green, 19 bright cyan, 20 bright yellow, 21 bright white, 22 (only as a spring) soft green 0x9A, the owner's choice 2026-12-31. The others are provisional choices.
- Default 4: met: `figpal` in the hooks, set once at start-up, compared with FIGPAL at every build; the colour goes by the record's type (T_TYPE and LOG), no hook reads the screen; the only palette entries written in play are the player's three (9 body, 4 inside, 5 outline: `board` after a view, `tile` when his tile's number changes; the model refuses any other)
- Default 5: a figure's sprite stays as long as the original shows the figure, also under a banner; the picture change takes the sprites away ring by ring; before the board melts (0xFDCA) the figures are painted into the picture and the sprites go off; they are never set outside play (the IM 2 handler alone shows them).
- Default 5: met: `sprites_off` after `melt` and at the picture change's 16th step, `cut` before; unit cases for both banners, a lost life, the melt (the build's screen equal to the original's, byte for byte) and 24 steps of the change at the four speeds, pixel by pixel
- See-through effect: yes: the grid lines are drawn over every figure but the player (0x9E6F LD (HL),0xFF after 0x9BED LDI). Solid by default; the NXC option `Original see-through` keeps the pixels only, off
- Player colour: game ink 0, bright 0: the ink of the level's tiles (0x9B2E-0x9B30, written by 0x9E15): black on most boards, white on the blue and black one, magenta on two (dark white in 1.0). Since 1.1 his body has that ink, inside and outline the paper of the tile under his middle (board map 0x9B3B), as in the original: the outline parts him from the grid lines and is not seen on the tile. Tried and dropped: black in a dark white ring (a halo on yellow and cyan, hollow on black).
- Player figure: frame 3900, 109,69-130,91: type 1, record 0 of the table at 0x9B00, place 27,17 in units of 4 pixels, moved by the keys (0xA2FE reads them)
- Figure colours: by type: a thing in play is drawn as a spring while its flag bit 5 is set (0xA01E LD A,7: pictures 21-23 in place of its own type's, 0xA07B LD A,(IX+0)). It keeps the colour of its own type meanwhile, so one thing has one colour all its life and the spring's shape shows in each type's own fixed colour; the spring itself (type 7) is bright cyan
- Figure outline: shape: 1 pixel, up / down / left / right, black for all figures but the player (the tile's paper); they are single colour and stand on coloured tiles with grid lines. NXC option `No figure outlines`, off
- Figure holes: what a figure's lines enclose is body (face, tin, helmet, dollar, boot, scissors blades, pencils, clock face, spring coils); the gaps between the player's antennae, between the scissors' blades and round every figure stay open, and so do the spaces between the wheel's spokes, 3 to 6 pixels each, which the 1-pixel outline covers (open in the no-outline option)
- Attribute squares: none: no figure paints a cell; the coloured tiles are the player's own work on the board, the aim of the game
- Paint: one colour a type (`RECOLOUR`), the player also `player_inside` and `player_outline`; a painted one of his three stops following the board (V_FIX, a data byte). No painting by pixel yet; types 0-7 share a palette with 1, 6 and 7 free (and 8, 10: no figure); colour_identity, scenery_map (scenerypaint.ula_map; the board is drawn once a level by 0x9C70 and the tiles by 0x9E15, the hooks for a later scenery paint).
- Controls: the game's own keys and its joystick choices (menu: Kempston, Sinclair, Cursor) stay.
- Pace start: 200-210:S; 1100-1120:0; 2301-2306:H
- Pace pass: 0x9EFA
- Pace start note: play begins at frame 2036; H does nothing in play, it only ends the schedule (at 2300-2305 the look's second moment fell inside the original's own view copy)
- Not covered: a lost life is not in the recording (its player never loses one) and the end of the last board was not reached. A machine play (P held: the player walks off the board, three lives, the end of the game; 7,000 frames, 259 passes, 3 bubble views) ran through the same comparisons with no difference: the bubble's view, the gravestone, the hides. It is a probe, not part of the record.
- Design asks: effects, see-through, outlines, colour none
- Look moment 1: same board; the player dark white (1.0) with black eyes, mouth and arms and a thin black edge, easy to see on the yellow; two balls bright green, whole, on other tiles than the original's (the game's own random moves); the grid lines are whole
- Look moment 2: the player whole on his tile; both balls are springs for a while and stay green, each coil outlined; no trace where a figure was
- Look moment 3: a life is lost: the gravestone stands where the player was, black as in the original, and no player sprite is left
- Look moment 4: the next try has begun: the player alone on the clean board, nothing left of the balls or the gravestone
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: the gaps of 4 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 2607 (build frame 2619) at (131, 154)); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)

## Build (B1)
- Files: `nexclash/pippo.py`, `asm/pippo_hooks.asm` (alt ROM 0x386E-0x3AE4, state page 25 with 1,519 bytes of code), `docs/sites/pippo.json`. Outputs: default, `_nooutline`, `_original` (see-through), `_steps`, plain.
- Hooks: e_fig 0xA05A, e_tick 0xA081, e_show 0xA0B5, e_bub 0xA3D9, e_end 0xA44E, e_level 0x9C75, e_half and e_menu 0xA5DA (its operand is the game's own writing, 0xA5A1 and 0xA5C5), e_delay 0xA51D, e_noise 0xFDCA. All give R back; e_fig subtracts a constant, so an interrupt inside it changes nothing.
- Start-up tail: 53 bytes at 0x5FB6, below the stack pointer; never read before written in the replay. 0x5B00-0x5BFF kept (the game reads there).
- Verify: every pass, interrupt and step of a picture change of the replay also on the patched game, from equal state (7,000 frames: 575,212 figure pixels, identical). Unit cases: every picture, the bubble, interrupts before each instruction of the picture hook, both banners, a lost life, the melt, whole picture changes. 28 of 28 broken builds caught.
- Pace on the emulator meter (JNext, 140 updates): 1.00 for every build, interrupts taken 37.18 a second in both.
- The waits are set so that the main program finds itself where the original has it, not by counting passes: over 1,591 passes the view is ready 56 T earlier than in the original on average (spread 519 T); a fixed part, a part per picture and per gliding figure. A pass gets a frame longer when the game's sound holds interrupts off just as a view is due.
- A picture change: the game finishes a step's 24 rows of cells just behind the beam (display lines 66 to 373; 61 to 259 when most cells are painted), so no frame shows two steps. The build's rows are done at the same lines, 2 later at most plus the cuts, paid for by the delay that ends a step: all its turns, at 28 MHz. Checked at every step; a lost life's change is 1 or 2 frames of 73 shorter.
- Divergence check (1,500 frames from the first pass, through a lost life to the next board): PASS, timing only (R, the seed byte 0x5C78 copied from a register pair, once the frame counter 0x9999).
- Whole recording: census of 38,118 views and 180,046 figures; every picture 3-65 is shown at some place; 32 ends of play, 33 level builds, no lost life.

## Lessons
- [kb lesson.whole-recordings-find-rare-paths] failed (demonstrated): the burst's type 22 is drawn with the spring's pictures while the things are springs, so it became a sprite of a type without a colour: black. The first one comes at frame 40,298; the verify stopped at 20,000 and the look had never shown one. A type the build does not name now fails the verify, and the whole recording was replayed once
- [local: the verify asked for the colour a moment too early] failed: the build takes the player's colour from the game's map, which has a tile's new number up to one interrupt before the screen has its colour (2 of 128,176 interrupts, 1/50 s, colour only). The verify allows that lead only where the screen follows at the very next interrupt; two made-up cases a level prove both sides
- [local: this game's own test of the ROM under it] failed (demonstrated): the plain build passed its boot check and still left out the 3-2-1-GO countdown, because the game looks at one ROM byte (0x386E) and NextZXOS's ROM has another there; the standard start-up block for Sinclair's ROM lies on that very byte, so it was moved. Found by playing the original and the plain build side by side with the same keys. Limit: emulators only
- [local: the player's colours from the board's own tables] worked: made-up boards with every level's colours showed two faults the first board of the recording cannot: he took the next row's first tile off the right edge, and kept a tile's old colour for a view after it changed under him
- [local: the start state must hold decoded code before a design can cite it] failed: the A0 snapshot held the scrambled program; a cut of the recording after the decode step solved it
- [local: the game's own blank picture for its erase step] worked: giving the plotter the picture its erase uses removes the figure and keeps its time to the T-state, with no graphics changed
- [local: the design took the recording's first 9,000 frames for the plotter's callers] failed: the picture point also draws the instruction pages straight to the screen (B = 0); found by a census of register values at the site, not of callers
- [kb lesson.faster-view-copy-pays-for-hooks] worked: a view copy in the interrupt handler run at 7 MHz ends in the bottom border; the sprites change there, the saved time pays for the hooks and the rest is waited out, so a pass keeps its length
- [kb lesson.pictures-back-into-buffer-after-copy] failed: a build that leaves the bare board in the back buffer fails the divergence check at every pass (134 of 150), though nothing reads the buffer; the pictures drawn back after the copy make all game memory equal again
- [kb lesson.faster-view-copy-pays-for-hooks] failed: the wait was first tuned on the number of passes from a few starts; the same build then gave 1.00 and 0.97 in two prechecks. Measured per pass, the view was ready 3,000 T late: set the wait on that, with a part per moving figure
- [kb lesson.figure-glide-whole-cell-games] worked: one pixel a frame towards the new place, no division and no update length to measure, when a step is as many pixels as the shortest pass has frames
- [kb lesson.hidden-sprite-keeps-five-bytes] failed: a hidden sprite with attribute 3 = 0 takes 4 bytes from port 0x57, so a burst over all sprites went out of step; hidden is 0x40 (bit 6 stays set). Warning sign: sprites with other numbers than planned
- [kb lesson.buffer-reveal-shows-figures-outside-commits] failed: hiding the sprites at the end of play emptied the board under the BONUS banner, where the original keeps its figures for 190 frames; found by looking at the original's frames after the hide. Copying the buffer to the screen brought them back in the original's plain look, which broke one colour in every state
- [kb lesson.cut-sprites-under-a-message] worked: sprites under a banner or a growing picture change stay in their colours when their patterns are sent again without the pixels inside the rectangle that lies over them; one routine served the banners, the speech bubble and the picture change
- [local: colour by picture instead of by record, one game's borrowed pose] failed: a ball that becomes a spring for a while turned from green to cyan and back; the look's item f found it
- [kb lesson.back-buffer-copy-and-sprite-commit-timing] failed: the sprites were set when the view's copy ended, near line 127 of the picture: a figure of the lowest row that changed its pose was torn for a frame (old top over new body). The checks compared states, not the beam. Now the hook waits for the picture's end (line 195) before it touches a sprite, and verify counts every sprite write inside lines 0-191 as a fault
- [kb lesson.picture-worked-on-after-play] failed: after GAME OVER the game melts the picture's own pixels; sprites switched off there left the balls out of the melt for 11 frames or more. Painting the last view back into the screen in the same frame lets the game's melt take the figures by itself
- [kb lesson.keep-drawing-behind-the-beam] failed: the rows of the picture change run at 28 MHz to pay for the cuts overtook the beam: every other frame showed two steps, joined at mid-height. Rows at the game's own speed, the time taken from the delay after them
- [none: smooth movement is only named here for the player] process: the notes gained a list of new features.

## Friction
- reuse: [none: the printed stage steps sufficed]
- retries: [none: no counted attempt lost; one free precheck failed on a torn picture of the original]
- environment: [none: no workaround needed]
- hand-rolled: [none: runner dis and refs were enough]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.display-atomic-switch: used: all sprites change in one burst when the view's copy is complete
- patch.figure-glide: used: simpler than the card: one pixel a frame, no fractions
- patch.restore-speed: used: the speed the player chose is given back by every hook

## Lesson use
- [none: no shared lesson read in full]

## Open
- The owner's look: the figure colours, the cut at the banners.
- Board test: even glide, sound and speed as in the plain build.
- The standard verify covers the recording's first 20,000 of 196,685 frames. The whole recording was replayed for 1.2 in nine parts: 38,202 passes, 128,176 interrupts, identical.

## Stage log
- 2026-12-23 stage B2 (precheck, look, record): PASS on the fourth build; reopened 3 times (colours and torn frames; the melt; two steps in a frame); pace 1.00.
- 2026-12-23 stage B1 (six hooks, engine, verifier, five builds).
- 2026-12-22 stage A1 (design: one picture hook, sprites shown after the view copy, glide).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-26 1.1: the player in the board's own ink and paper (hook `board`), 165 board cases and three planted faults for it.
- 2026-12-31 1.2: the plain build shows the 3-2-1-GO countdown again (it was skipped: ROM byte 0x386E). JNext: 200 of 200 border frames with the original's colours, lines within 1; MAME: by eye. Sprite builds: what is drawn as a spring by the burst's type 22 is soft green, not black (3 times in the recording). Whole recording identical, 28 of 28 broken builds caught.
