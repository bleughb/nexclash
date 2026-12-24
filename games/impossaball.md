# Impossaball (48K, bouncing ball through a 3D scrolling corridor)

Techniques: `optimise.pattern-cache`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B1 (hooks, engine, first verifier) built; B2 (full verifier) open. Inputs: Impossaball (1987)(Hewson Consultants)(48K-128K).z80 sha256 2fcfa2de08ef, the machine's recording (6001 frames surveyed) and a person's recording (impossaball.rzx, 158 of 163 chunks of the file; first 15000 frames replayed in A1). Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 56 (0x0038); IM 1, DI, I = 0xFE; up to 16 bytes below the interrupted SP; border 0. Plain: the start-up tail at 0x5C80 (system variables that neither the game nor the ROM's interrupt uses). NOT at 0x5B00: the title tune's notes stand there (0xA024 LD HL,0x5B01; first read about 300 frames after the start, when the title is left alone); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording dropped: the recording impossaball.rzx runs 1 code bytes that differ from the file to process (0x8D71: 07 here, 06 in the clean dump). The machine plays the file to process instead
- Snapshot code: 0x8D71 is the game's own variable (written at 0x8DBC, 0x8DD1 and through 0x8DEC LD HL,0x8D71; never executed in 15,000 frames of the person's recording), not a changed instruction: keep the recording as evidence.

## Suitability and coverage (stage 0)
Moving figures: yes (preview: a ball that changes size and height, ladders, cylinders and spiky posts over a chequered floor and ceiling). GATE: OK - every CALL site to the top plot routines in code that ran was reached (machine recording, 5 rooms seen).
- Gameplay reached: yes, the preview frames 750-6000 show the corridor, ball, score and time (the stuck picture is the level card).
- Decision: suitable
- Machine-played calls: 7 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)

## Observations (basis; scope: this recording)
- observed: main loop around 0xA110-0xA13D: CALL 0x828A (scenery into the back buffer, SP used as data pointer), CALL 0x9CC5 with A=0 then A=1, CALL 0x953B (tail: CALL 0x8764), CALL 0x9C03, CALL 0x8153 (copier: 0x8160, 0x8172, 0x8220, 0x823A), then 0x802D.
- observed: two back buffers 0xEA00-0xF23F and 0xF240-0xFA7F, written by 0x828A and 0x8764; masked blit loops (AND E / OR D, SP source) at 0x8841 (entered from 0x9D07) and 0x87D1; 0x8764 picks its graphic through tables by position and jumps to 0x8874 or 0x8891.
- observed: interrupts mostly off (933 in 6001 frames), so the game has no frame pacing; operand bytes 0x8D43/0x8D44 are rewritten by 0x8CE6; LD A,R at 0x9FFD. Start key 0; keys found: 5/8 right, 6 7 up, ENTER down-left, 0 down.
- observed: the file is a 48K snapshot (the 48K-128K dump), survey and run are 48K. Clash measure 1.3% of frames (clear, low).
- inferred: 0x953B to 0x8764 draws the ball (position bytes 0xFD1A, 0xFD1B); 0x9CC5 (0x9D07, 8 rows of records at 0x9C4D) draws the posts or cylinders. Player: the ball. Pace pass lead: 0x8153.
- Pace pass: 0x8153
- unknown: which routine draws each figure type; keys for left (a key read by code but not seen to respond); the recording's one differing byte at 0x8D71 (07 there, 06 in this file).
- observed (A1): the pass 0xA10E waits for one frame interrupt (0x8025 EI / HALT / DI) before its sound and copy, 4 or 5 frames a pass; nothing but the plotters and the copier reads the buffers; collision uses the object list 0xFC45.

## Patch plan (STANDARD 4-5)
- Routine 0x8841: figure plotter. Evidence: 0x884D LD (HL),A
- Routine 0x880A: figure plotter. Evidence: 0x8816 LD (HL),A
- Routine 0x87D1: figure plotter. Evidence: 0x87E6 LD (HL),A
- Routine 0x8874: figure plotter. Evidence: 0x8881 LD (HL),A
- Routine 0x828A: back buffer writer. Evidence: 0x82BF LD (HL),A
- Routine 0x8172: screen copier. Evidence: 0x817C LDI
- Routine 0x9D51: attribute writer. Evidence: 0x9DB8 LD (HL),A
- Routine notes:
  - One pass is 0xA10E-0xA140: floor and ceiling 0x828A, back ladder 0x9CC5 (A = 0), 0x953B (ball shadow 0x8764, then the objects of 16 depth groups with the ball put in at its own depth by 0x9605), front ladder 0x9CC5 (A = 1), then 0x8153: sound choice, CALL 0x8025 (EI, HALT, DI), sound 0x9FAC, copier 0x8160.
  - Objects: 0x84E9 with HL = place (H = x offset from the view's middle, L = height 8 / 24 / 40 / 56), A = depth row (0, 16, 48, 32), C = type. It picks a record of 7 bytes at 0xE66A + 7 * n through the byte table 0xE602 (type * 8 + depth * 2 + 1 for ceiling): [row groups][y floor][y ceiling][half width][word: row repeat list][graphic]. At 0x859F: IX = record, C = row groups, B = bytes a row (2, 3, 4), DE = repeat list, HL = (mask, data) pairs, HL' = buffer address, 0xFD14 = ceiling (drawn upwards). It ends in 0x8841, 0x880A or 0x87DA. The callers (0x96BA, one site) pop everything afterwards.
  - Ball: 0x9619 CALL 0x86E2; at 0x8742 A = size step * 2, HL = graphic, DE = repeat list, C = row groups, HL' = buffer address; under 24 it is 2 bytes wide (0x87D1), else 4 (0x8837). 0x86E1 = 1 to 3 are the pictures of the ball bursting, 4 draws nothing.
  - Ladders: 0x9D07, eight blocks of the records at 0x9C4D, 4 bytes wide, both ends of a level only.
  - Pixels: mask bit clear with data 0 is the body (screen paper), data 1 is a line or a surround in the ground's ink. The surround ring is in the game's own graphics.
- Data read from the file (all 8 levels, no replay needed): 13 types, 64 records, 171 tiles of 16x16 in all when stored unshifted (205 different ones with ball, ladders and the second pictures); ladders repeat one block. Types 0-4: cylinder at five heights (0 is flat: nothing drawn; bouncing on it lowers it), 5: post with a spiked top, 6 / 7: plate (7 shown every other pass), 8: pole, 9 to 11: flame of three heights, 12: curled snake. At most 36 objects inside the view's width in any level (level 7), 18 in level 0, counted before the depth clip; 30 drawn in one pass is the most in the whole recording.
- Checked against the person's recording (15,000 frames, 2,776 passes, levels 0 to 2): all 64 object records drawn, at most 23 objects drawn in a pass, 4 frames a pass (255), 5 (2,108) or 6 (404), the same buffer readers and no others. Nothing in the design changes.
- Collision is by the object list at 0xFC45 (0x98A2 compares x, depth, height): over 6,000 frames the only readers of the buffers are the copier 0x817C-0x81B6 and the plotters' own read-modify-writes. Leaving the figures out changes no logic.
- Pace measured (machine recording, 724 passes): 4 frames (292) or 5 frames (417) a pass, one interrupt accepted a pass; T a pass 266,938 to 347,964 (median); idle before the HALT ends 37,380 median. Floor 58,592 T, back ladder 0 to about 25,000, objects and ball about 20,000 to 55,000, sound 19,500 to 25,800, copy 78,009.
- Design (as built, B1): the figures. An object, the ball or a ladder is not drawn into the buffer but noted, its sprites in a list in the game's own order, later in front; the list is shown at once in the middle of the copier (0x816C, see `Beam`). 4-bit patterns made from the unshifted graphics; an object at the ceiling is the same picture upside down (the sprite's mirror bit). 205 different patterns in all, at most 68 in two passes together: the 128 hardware patterns are a ring, a picture not used in this pass or the one on show makes room. At most 31 figures and 88 sprites a pass in the recording. Clip window x 8-247, y 16-143. Floor, ceiling, bands, ball shadow, panel and text stay on the ULA. Not built: views between two passes (a later option; the floor must be drawn without figures for it, and now it is).
- Hooks (as built, B1; entries in the alternative ROM image at 0x386E, the work in a Next page at slot 0; interrupts are off at all of them but the last named): 0xA10E (`21 65 FD`) the head of a pass: a new list; 0x9DB8 (`77 2C CB`) a cell of the window gets its colour as a level begins, back to 0x9DBC; 0x8566 (`DD 7E 06`) an object, behind the calculation of its place and before its graphic is looked up: address on the stack, shift in B, record in IX; 0x8742 (`FE 18 DA`) the ball, back to 0x8837 or 0x87D1; 0x9CDB (`E5 78 CD`) a ladder, before it is shifted, back to 0x9CE0; 0x816C (`11 44 F2`) the commit; 0x8D4B (`3E 00 21`) the window emptied: no sprite. The plotters are not reached any more.
- Pace: a hook waits on the video line until the time of the plotter it replaces is over (pace library, debt carried on), so the game's HALT falls in the same frame. The times are taken from the original at build time: every picture is drawn once by the game's own code in the simulator, for shifts below and from the one that needs a wider row; code and data lie above 0x8000, so no contention. A ladder is shifted bit by bit: its time grows by the shift. The hooks take about 500 T a pass less than the original. Sound 0x9FAC stays at 3.5 MHz. Target 1.00, minimum 0.96.
- Memory: 48K, no paging. The code goes to the unused block of the 48K ROM (the whole image, as the alternative ROM) and a page of its own (list, picture records, pattern ring), at slot 0 only while a hook runs. Nothing of the build lies in the game's RAM but the patched bytes and the start-up tail.
- Interrupts: the snapshot runs IM 1 with the ROM handler; 0x8003 (only from 0xA084, after BREAK out of a game) sets IM 2 with a bare RETI at 0x8023. Hooks must work in both.
- Chosen: optimise.pattern-cache (sprite.working_set_fits true: 205 patterns in all, at most 68 in two passes); patch.display-atomic-switch (hook.updates_visible_image true: one screen, sprites and floor copy must change together at 0x816C); patch.pace-limiter, patch.restore-speed, patch.preserve-r (hook library defaults; the game reads R once, 0x9FFD, as noise for the crash sound: every hook gives it back as the plotter it replaces would, by picture and shift). Rejected: patch.inbetween-views for now (a second step, see `Smooth redesign`); patch.scratch-redirect (skipping the draw is enough, nothing reads the pixels); patch.figure-glide (the floor must move with the figures, so whole views would be drawn instead).
- Smooth redesign: possible later: the buffer now holds the floor alone, and a pass has about 200,000 T of plain drawing that takes an eighth at 28 MHz; views between two passes can be drawn from the old and the new place, the figures' sprites moved with them.
- Clean scenery: not: the floor is a pattern drawn anew every pass.
- Blitter evaluation: not used because the floor is a per-line scrolled pattern with its own offset for each line pair, not a block, and the screen copy at 28 MHz takes about 10,000 T of a 266,938 T pass; pattern uploads are 128 bytes on a cache miss. Measured again in B1 only if the smooth view misses its frame.
- See-through effect: no: every figure is masked (0x884B AND E, 0x884C OR D); only the ball's shadow is ORed (0x8880 OR E) and it stays on the floor
- Player colour: dark white
- Player figure: frame 3227, 119,61-135,77: the ball; its height and depth come from 0xFD1B and 0xFD1A, which the keys move, and it stays in the middle while the level scrolls
- Figure outline: mask: the game's graphics carry a surround in the ground's ink; its pixels beside, above or below the body stay as a black line, the others go; one fixed colour, black
- Colours: body pixels (mask clear, data 0) get the figure's fixed colour, lines (data 1) black. Ball dark white; cylinders bright green (yellow vanished on the yellow walls of levels 6 and 7, red would on level 1's; all eight levels compared); spiked posts bright magenta; plates and poles bright cyan; flames bright red; rings bright green; ladders bright white. One table (KINDS) in the engine, for painting. All are colours the game shows in its levels and panel. Between the rungs of the far ladder the game sets every pixel, the wall's colour: a hole there.
- Items: the cylinders are the items; they are sprites with their own fixed colour. No figure routine writes an attribute, so there are no attribute squares.
- Paint: `RECOLOUR`, `COLOURS`, `colour_identity` (type number, plus ball and ladder), `scenery_map` from the first build; the scenery hook takes the floor, wall and ceiling bands by screen row, as 0x9D51 colours them.
- NXC options: `No figure outlines`.
- Controls: Kempston is in the game (0x805C IN A,(31)); keys as they are.
- Default 1: not covered: the ball's shadow (0x8874 and 0x8891, called from 0x9542): a mark ORed on the floor in the floor's own ink, part of the floor picture and not a figure. Ball, all object types and both ladders are sprites, solid inside their masks.
- Default 2: met: floor, ceiling, bands, ball shadow, panel and text stay on the ULA.
- Default 3: met: the game's own depth order, back ladder first, front ladder last.
- Default 4: met: one fixed colour per figure type from the hooks' table, ball dark white, inner lines black.
- Default 5: met: hide_sprites runs where the original empties the window (0x8D4B), nowhere else; the burst keeps the other figures, as in the original (the game has no pause).
- Figure buffer: 0xEA00-0xFA83: drawn by 0x828A-0x8473, 0x84E9-0x88C0; copied by 0x8160-0x8281: the figures are sprites, not drawn into it
- Figure buffer: 0x9C4D-0x9C74: drawn by 0x9C95-0x9CC3; copied by 0x9CDB-0x9D0D, 0x8841-0x8873: a ladder's rows shifted into place, not made any more
- Default 5: figures stay as long as the original shows them: until 0x8D4B clears the window, also while the ball bursts and while the colours are turned over (0x9DCD). At the start of a level the first picture is copied into a black window and 0x9D51 opens the colours cell by cell for 30 frames, one row from the left, the next from the right. The sprites are there from that first picture on, behind a curtain: a black Layer 2 over them, a cell of which becomes see-through with the game's own colour write; after the last of the 540 cells it is off. Two palettes change places from level to level, so it is never filled again.
- Hide 0x8D4B: the original keeps its figures +0 frames (recording): the strip; the number followed a moving text
- Hide 0x816C: the original keeps its figures +0 frames (recording): a figure that is not drawn in a pass goes with that pass's picture, in both
- First plan, wrong: off at 0x9D51 while the colours open; and the commit of the first pass would have shown sprites on a black window.
- Beam: the copy starts at screen line 28 to 48 and writes slower than the beam runs: its first half (rows 16-79) lies behind the beam, the second (80-143) is done before the beam comes back. So the original shows a new picture in the next frame, whole. The sprites have to change below line 143 and above line 16: between the halves, 0x816C, which runs 45 to 60 lines above the picture, in every pass looked at (1,132). At 0x815C (line 28 to 48) they would be a frame early and torn.
- Design asks: effects, outlines, unconvertible, items
- Unconvertible: the ball's shadow stays on the floor as drawn. The burst of the ball (0x86E1 = 1 to 3) is drawn by the ball's own routine and is a sprite in the ball's colour.
- Not covered: the burst never comes in the person's recording (10,183 passes; the whole of it, 56,817 frames, plays all 8 levels and draws all 64 records); it was run in an emulator beside the original.
- In play: yes. Clash: yes, low (figures take the colours of the bands). BASIC: no. Edition: the 48K dump of the 48K-128K release.
- Draws 0x817C-0x81B6: the window copied from the buffers, stays.
- Draws 0x8241-0x8281: the ends of the window's rows, stays.
- Draws 0x8C44-0x8C53: characters of panel and title, stays.
- Draws 0x8D54, 0x8D69: the window's colours and pixels cleared, erases.
- Draws 0x8D8A: colours of the title sign, stays.
- Draws 0x9DB8: the colours of a level opened over 30 frames, stays.
- Draws 0x82BF-0x8443, 0x8464-0x8473: floor, ceiling and bands into the buffers, stays.
- Draws 0x87E6-0x87EC, 0x8816-0x8822, 0x884D-0x885F: ball, objects, ladders, sprite.
- Draws 0x8881-0x8885, 0x889F-0x88AC: the ball's shadow, stays.
- Event first start: level page, black window, sprites from the first picture on, opened with the colours.
- Event menu: title page, figures none.
- Event room change: as a level's end and start.
- Event lost life: a hit: the ball bursts (0x86E1 = 1 to 3, then no ball), the colours are turned over (0x9DCD), then 0x8D4B; the other figures stay until then. Seen beside the original (hit forced at 0xA1A1): the same pictures within one frame.
- Event game over: out of time (clock set to 1; the same burst) ends the game at once, else after the last life: 0x8F40, 0x8D4B, the page without figures, the title. Seen beside the original.
- Event second game: from the title page, twice: clean.
- Event pause: the game has none. CAPS SHIFT and SPACE (0x8101) give the game up: 0x8D4B, title; seen beside the original.
- Event box: none.
- Event pick-up: a cylinder is lowered; it is drawn flat, by the same routine.
- Event level end: figures stay to 0x8D4B. Known point: at the end of a level the sprites go within the last frame before the original's wipe (5 of 5); next version: hide them when the wipe reaches them.
- Event ending: after level 8 the levels start again (seen in the recording).
- Reads its own picture: no (no-trace trial at the three hook sites: 30,000 recorded frames).
- Not understood: none. LD A,R: 0x9FFD (noise).
- Pace start: 100-110:0; 200-210:0
- Pace keys: 5
- Pace pass: 0xA10E
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: no figure of the original could be told from its scenery at any moment (8 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Verify: from the head of every pass of the recording the same state is drawn three times: by the original, by the original with its figures left out, by the build. The original's picture must be its bare floor with exactly the noted figures laid over it (lines set, bodies clear), the build's must be the bare floor; all other memory, SP, IY, I and the interrupt state equal; then the build's commit: its sprites must be the same figures in the same order, place, colour, pattern bytes. 10,175 passes, 126,318 figures, 346,447 sprites, all 8 levels: no difference. 115 single pixels belong to the game: records 34 and 38 lack one pixel in their graphic for shift 6.
- Divergence check: PASS, timing only, pace 1.000. The two figure buffers are declared (`Figure buffer` lines); over the whole recording only the plotters and the copier read them. The registers a plotter that does not run would have left are loaded anew before they are read (behind the ladder, 0xA11C: 0x953B loads A and L, 0x8764 the rest).
- Time: the drawing of a pass takes about 500 T less than the original's (of about 200,000), the commit about 1,500 T: the game's HALT falls in the same frame.
- Seen in an emulator beside the original .z80, states of the recording put into both: levels 1, 2, 3, 4 and 6 play on frame by frame alike; at a level's start the colours open over the game's own picture, the sprites come with the second pass.
- A level's start, seen beside the original frame by frame, on the first start and after a lost life (both palettes): every cell opens in the same frame, the figures in their own colours from the first cell on. The verifier looks at the curtain once a frame of all nine openings in the recording: closed exactly where the original is still black.
- Ways a figure ends: left out of a pass (gone with that pass's copy, as in the original), the window emptied (0x8D4B: level end, lost life, game over, giving up). Drawn over a figure: nothing: at none of the 56,817 frames does anything but the copier change the window while figures are on show. At a level's end the last picture stands for 200 to 540 frames, figures included, in both.
- Memory scanned over the whole recording: the start-up tail 0x5C80-0x5CCF is never read, written or run.
- Keys beside the original in an emulator, as a level opens again after a lost life: 28 taps of 2 to 25 frames: the build does what the original does with the same tap one frame earlier (it is one frame later there; the keys are read once in 5 frames). Start key after giving up: 2 and 4 frames missed, 8 and more taken, in both.
- The plain .nex breaks in an emulator that gives it the +3's 48K ROM, whose interrupt counts down 0xE600 (its disk motor): this game's pointer to its object records. The Next's own ROM has no such counter: on it the plain build plays from cold through levels 1 to 3. The sprite build brings Sinclair's ROM along.
- Look moment 1: level 1 in both, floor, ceiling and red wall the same; the ball dark white, whole, with a thin black edge, its shadow under it on the floor; the far ladder white, the red wall between its rungs, at the original's place
- Look moment 2: the ball a little lower, ladder and floor one step on, in both; nothing left behind
- Look moment 3: the same step in both; nothing new
- Look moment 4: the ladder nearer the right edge, whole, in both; the ball's edge clear against white and blue squares

## Lessons
- [local: this game's object table layout, one title only] worked: the object records, their repeat lists and the level lists were read straight from the snapshot, which gave the pattern count of all eight levels (171 tiles) and the worst view (36 objects) although the machine's recording saw one level only.
- [local: this game's one HALT a pass, seen only by reading the pass] failed: the survey's INTERRUPTS MOSTLY OFF warning and the A0 notes said "no frame pacing", but every pass holds one EI / HALT / DI at 0x8025; a design on "free running" would have paid time back by the T instead of by the frame. Sign: interrupts accepted (933) close to the count of passes (766).

- [local: a commit placed before the game's copy without asking where the beam is] failed: the copy runs behind the beam, so sprites changed before it are a frame early and torn; the free time lies between its two halves; found by the screen line at each call, cost none before the build
- [local: "sprites off while the colours are drawn"] failed: the colours are opened over a picture that is already there; leaving the first pass of a level to the game keeps the effect exactly

- [kb lesson.displaced-loop-entries] failed: two hooks went on two bytes too early, inside their own patch (0x8744 and 0x9CDD instead of 0x8747 and 0x9CE0): with a jump of three bytes over a CP n / JP C or PUSH / LD / CALL, the third byte belongs to the next instruction. The first pass of a level, the only one that takes that way, ended in the ROM. Sign: the site's bytes end in the middle of an instruction. Now a unit case checks it
- [local: this game keeps its title tune in the printer buffer] failed: "the printer buffer is untouched" was true for the 6,000 frames looked at, in which the title was never left alone; the start-up tail stood on the notes of its tune, and the plain build of stage 0 as well. Look at who points into an area, not only at who came by
- [local: a pass drawn three times, whole, without its figures, and by the build] worked: the original's picture had to be its own bare floor with exactly the noted figures laid over it; that proves places, order, masks and shifts of all figures without any emulator, 10,000 passes in minutes

## Friction
- reuse: [none: survey used as is]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: runner dis and refs used]
- scratch: [none: nothing kept]

## Technique use
- optimise.pattern-cache: used: as a ring (205 patterns, at most 68 in two passes)
- patch.display-atomic-switch: used: (one screen, commit at 0x816C)

## Lesson use
- lesson.back-buffer-displayed-frame: used, the figures are committed at the copy, not at the plot

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotters, object data of all levels, pace and buffer readers read; nothing built).
- 2026-12-23 stage B1 (hooks, engine, verifier; both versions side by side in an emulator, 8 levels).
- 2026-12-23 A1 corrected from the game's own file and the whole recording: the commit between the copy's halves, the first pass of a level left to the game.
