# Sai Combat (48K, one-on-one stick fighting, side view)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B1 and B2 passed, 1.0 (beta) 2026-12-27. Inputs: Sai Combat (1986)(Mirrorsoft).z80 sha256 75a80b3e4e5b, one person's recording of 45,386 frames (white belt to the sixth dan). Next: a check on a board; B3 is optional.

## Snapshot and start (0b)
48K; PC 0x1F3D (ROM PAUSE, BASIC running); IM 1, EI, I = 0x3F; SP 0x601D; RAMTOP 0x6022; border as loaded.
Tested in the simulator from the snapshot: ENTER leaves the title for the demo; a second ENTER (about 350 frames later) shows the white belt bout; a third ENTER starts it (0x6914 then keeps running; held D moved a fighter). The presses need gaps: the Pace start line gives the tested frames. Other keys seen: 2 toggles two players, S changes the control method.
Plain .nex: built with the tail at 0x5C7A (its first byte is the top byte of the ROM frame counter; use 0x5D50-0x5FCF, zeros nothing touches), 0x5B00-0x5BFF kept (184 bytes the game reads there: code runs at 0x5B01), simulated boot OK.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its statement return 0x1B76 is on the stack). Handled by: not yet (stage 1); build from a state past the first ENTER, or let the loader run to the USR target.
- Recording proof: 158/164 chunks of Sai Combat (1986)(Mirrorsoft).z80 in the recording's start RAM (96%; needs 64): proved, the recording holds the file to process
- Recording against file: 458 bytes differ (system variables, stack, 0xFE24-0xFF04). No cheat seen.

## Suitability and coverage (stage 0)
Moving figures: yes (two fighters; two seated onlookers animate). Clash measured SLIGHT (0.8% of frames): fighters take the scenery ink.
GATE: CHECK - 2 CALL site(s) to these routines, in code that ran, were never reached.
- Open call 32185 -> 32519 (0x7DB9 -> 0x7F07): none. text printer (dan / score line), machine search did not reach it. Disposition: fallback: read in the code (after 0x7CF6): six digits of 7 lines each at 0x51A6 and 0x51B9, the two scores, lines 169-175 of the panel; no figure goes below the play area (line 143), so it stays on the ULA
- Open call 32188 -> 65222 (0x7DBC -> 0xFEC6): none. character printer by its code signature. Disposition: fallback: read in the code: up to six 8-line marks and blanks at 0x50C6 and 0x50DA, lines 176-183 of the panel; it stays on the ULA
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x6914 is the view copier: DI, LDIR 0x8E20 to 0x9800 (the clean scene into the work buffer), CALL 0x97A0, composes, then LDIR to the screen; it is 226380 T a call (over 3 frames); called from 0x5B01 (the printer buffer), 0x6BB4, 0x7C7E, 0x7CA9.
- observed: 0x66DB and 0x67E8 compose the two fighters into 0x9800-0x9FFF (state at 0x66BF / 0x67CC, flags in 0x66C3 / 0x67D0); 0x6332 / 0x634D copy 8-row cells.
- observed: 0x8407 draws small items (21 pixel bytes a call) straight to the screen; 0xFEC6 / 0x7F07 print text; 63 self-modified bytes, those at 0xFEC6 written from ROM 0x05AE (a tape load writes that area during play).
- observed: DI for most of play (2064 interrupts in 15001 frames): no frame pacing, hook time slows the game.
  CORRECTED 2026-12-26: the tape load is the first 45 frames of this recording only (162 bytes written by ROM 0x05AE in the area of picture 53), after which the bytes equal the snapshot file; no picture changes in play after that.
- settled at A1: one pass is one 0x6914 call; fighters have no own colour.
- settled at A1: hit tests read records and tables only, never the picture; the whole recording replayed.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, both fighters are black lines on the ground's dark yellow, over the scenery's lines, and take red or blue when they stand in front of a woman at the side. BASIC: the snapshot stands in a BASIC PAUSE, the game itself is code. Edition: 48K, one load. In play: yes. Relative: fist_ii_the_legend_continues and samurai_warrior, finished, other engines.
- Seen: the whole recording, 45,386 frames, 18 scenes, all eight belts and the dans; the design's figures drawn by a program and compared at every picture.
- Structure: a bout's pass is 0x7C90-0x7CBF: keys 0x75BA, moves 0x6AA6, the CALL 0x6914 at 0x7CA9 (composes and copies), throwing star 0x70EF and its hit 0x7300, the other man's choice 0x7752, hits 0x79E0, sounds 0x61A8. The demo runs the same from 0x5B01, a round's end from 0x6BB4 (40 passes), a new scene from 0x7C7E.
- View: the middle third, lines 64-127, whole width. 0x6914: clean scene 0x8E20 to the work page 0x9800 (both laid out like a screen third), the two seated women 0x97A0, the two fighters, then 0x6955 copies 2,048 bytes to 0x4800. Nothing scrolls; the scene is drawn once by 0x8351.
- Records: 0x66BD (left man) and 0x67CA (right man): +0/1 work address of the bottom line, +2 column, +3 facing (0 = mirrored), +6 picture in bits 0-5; bits 6-7 ask for one step of a column, done by the plotter itself. The same after both plotters as inside them (18,772 of 18,772), so one look at 0x6955 is enough.
- Order: 0x6923-0x6953: tables 0x6964 and 0x696E by the two moves decide who is drawn last, in front.
- Pictures: table 0x658C + 4 x number: address of the rows, address of the mask. Rows from the bottom up: a count, then for each row a byte (first column, width x 16; 0 = empty) and the ink bytes; the mask bytes stand in one stream. Mirrored: from 13 columns to the right, going left. 1-52 the fighter, 53 the seated woman, drawn into a new scene by 0x612D; 642 tiles of 16 x 16 in all, each with a dot of room round the drawing.
  CORRECTED 2026-12-26: picture 53, the seated woman, decodes with the same format as the fighters (49 rows, up to 5 bytes, rows at 0xFDFB, mask at 0x7F53; drawn twice by 0x66DB, facing each way); the step that lists pictures had left it out.
- Pixel rule: left man (work AND mask) OR (ink AND mask); right man (work AND mask) OR ink. Mask 0 = the body, light; ink = black lines, trousers' pattern, stick and shadow; mask 1 without ink = scenery.
- Routine 0x66DB: figure plotter. Evidence: 0x674D LD (HL),A
- Routine 0x67E8: figure plotter. Evidence: 0x68D9 LD (HL),A
- Routine 0x6914: screen copier. Evidence: 0x695E LDIR
- Routine 0x71DD: figure plotter. Evidence: 0x71E1 LD (HL),A
- Routine 0x62CE: figure plotter. Evidence: 0x631A LD (HL),A
- Routine 0x8351: other. Evidence: 0x8414 LD (HL),A
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x695E LDIR copies to the shown screen); patch.pace-limiter (hook.faster_than_original true: that copy runs at 28 MHz, the rest of its time is waited out); patch.preserve-r (exec.game_reads_r true: 0x712B LD A,R in play). Rejected: patch.scratch-redirect (saving the clean work page is simpler and leaves the plotters alone); patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink, no XOR); patch.clean-scenery (the game keeps its own clean scene at 0x8E20).
- Design, hook 1 (0x6923 LD A,(0x66C1), 3 bytes, interrupts off): at 28 MHz copy 0x9800-0x9FFF (scene and women, no fighter yet) to a spare page; then the replaced instruction. The game's plotters then run as ever: time, steps and R are the original's.
- Design, hook 2 (0x6955-0x695F, 11 bytes, interrupts off): at 28 MHz: patterns of both men from the library to the half of sprite memory not on show (40 tiles at most, none left over from the last picture), the later-drawn man in front; wait for line 128 if the beam is between line 40 and there; copy the spare page to 0x4800; switch the sprites, star and hit mark off; wait out the original's 43,033 to 57,829 T (the LDIR under the beam: a table by the line it starts at); leave BC = 0, DE = 0x5000, HL = 0xA000, R as the original.
  OPEN 2026-12-26: the wait of 43,033 to 57,829 T is from a model of memory waits that no check has measured (the simulator used has none: 43,047 T flat from 0x6955 to its return). Measure it on an emulator with memory waits before the speed figure is trusted.
- Design, hook 3 (the CALL 0x71B2 at 0x7173, interrupts on): runs 0x71B2, then puts the star's sprite at (0x70D3) with the picture 0x70B3 + 8 x (0x70D5+3). The game's own black star stays on the ULA exactly under it, the shadow stays on the ULA.
- Design, hook 4 (0x6328 LD (DE),A and 0x6329, 5 bytes, interrupts on): the hit mark is a sprite of the 8 bytes at 0x626C at the cell DE. The game still draws its black dots (0x631A runs: its A is compared), hidden under the sprite; its coloured square is not written; (0x626A) is.
- Design, hook 5 (0x7380-0x7386, 7 bytes, and 0x73A2-0x73A6, 5 bytes): a star that hits: the original turns its cell red or green on bright yellow for the sound; here the star's sprite turns that colour and back; the second place still writes 0x30 as the original.
- Design, hook 6 (0x8399 LD BC,0x0020 in 0x8351): in the second third the sprites' window loses the row of cells just painted, from the top; at the last row the sprites are off.
- Which display lines: the original's copy starts anywhere (middle line 56) and takes 0.7 frames, first top lines of all cells, so it tears. The build changes the view in one go below line 128: figure rows against the original, none more than one frame off (one early 2,496, one late 50,714 of 236,417).
- replay proof: 9386 pictures, 18772 figures (with 3500 stars and shadows, 164 sparks), 0 unexplained; changes 18 scenes, early 0, late 0 by more than one frame (figure rows one frame early 2496, one late 50714 of 236417); scenes forced: 53 runs of real play from 15 places and from the menu with every control, one and two players (115,682 pictures, 0 differ but one passage of the game itself: two passes with picture number 0, see Not understood), lost lives, game over, high score, quit, menu, second game; not reached: none; not understood: why the game once had picture number 0
- Sprite memory: at most 40 tiles on show: two halves of 64 patterns in turn hold them with star and hit mark.
- Library: made by the build from the game's table: 642 tiles of 16 x 16 in 4 bits (128 bytes each: 80K) in extra pages; mirrored by the sprite's own mirror bit.
- Pace: its own run time, no HALT: 197,000 to 418,000 T a pass, middle 234,000 (3.4 frames). The plotters run in full; hook 1 (5,400 T) and the patterns (14,000 T) come out of the copy's time (with memory waits 51,453 T or more in the 100 longest passes): in the middle 29,422 T are left; in 305 of 9,386 passes the wait for line 128 overruns by at most 1,479 T, 0.6% of a pass. Expected 1.00.
- Pace, the wait: the first copy of a run is made by the game's own LDIR at 3.5 MHz and timed by the raster line: with memory waits the table is used from then on, without them (the toolkit's simulator, some emulators) 192 lines. Hook 1's own lines are timed each pass and taken off the wait.
- Interrupts: IM 1, the ROM's handler; off from 0x6914 to 0x6960, on elsewhere. Hooks 3 to 6 keep them off for their own short time. No hook stands over EI, HALT or DI.
- Paging: none, 48K.
- ROM (checked 2026-12-26 over the whole recording): read by 0x6203, 0x712E, 0x7392, 0x782E, 0x7AAB and the interrupt; 0x03B5 run from 0x8004.
- R: only 0x712B LD A,R reads it (height of a star, higher dans, 50 times in the recording): every hook gives back the original's R.
- Stack: 0x5FFD-0x6007 at the hooks, blank down to 0x5FE5; hooks take their own stack in their page.
- Hook memory: hook page in slot 0, library in slot 1, only while a hook runs with interrupts off; the ROM is there else: the game uses the ROM's bytes 0x0000-0x0EA0 as random numbers, for the interrupt and for sound (0x03B5). No variables in 0x2000-0x3FFF of a ROM copy.
- Sound: delay loops on port 0xFE (0x61A8, 0x7396, ROM 0x03B5), none inside a hook: they run at 3.5 MHz.
- Memory scan: 0x5D50-0x5FCF zeros: never read, written or run in the whole recording and nine runs of forced play: the place for the start-up tail. 0x5C78-0x5C7A is the ROM's frame counter.
- Reads its own picture: no: the whole recording with the fighters taken out of the work page and of the screen at every pass: all memory equal at 8,654 places but three dead bytes under the stack (0x6001, 0x6002).
- Build's own bytes: 0x5F49-0x5F4E: written by 0x5E00-0x5F47; read by 0x5E00-0x5F47, 0x0000-0x07BF: the stubs' own variables (R, the mark's colour and cell) in RAM the game never reads or writes; the patched sites differ at the start and need no range.
- Nearest finished game: fist_ii_the_legend_continues (two fighters over a still scene). Different here: the game's plotters run on and the picture before them is kept.
- Default 1: not covered: 0x71DD draws only the thrown star's shadow on the ground (its one caller is 0x7193), no figure: it stays on the screen. Both fighters, the star and the hit mark are sprites, solid.
- Default 2: met: scenery, seated women, texts, scores, life marks, the star's shadow stay on the ULA.
- Default 3: met: the game's own order of the two men; star and hit mark in front of them, as drawn.
- Default 4: met: one fixed colour a kind: left man black (the ground's colour inside), right man bright red (his side's colour in the score panel), star black as drawn (the ground's colour round it), hit mark bright red or bright green as the original's own ink. Provisional. One table, no hook knows a colour.
  CORRECTED 2026-12-26: was "left man dark white", is "left man black (the ground's colour inside)", proven by the screens of the recording and the standing colour rule.
  CORRECTED 2026-12-26: was "right man bright red", is black lines with the ground's colour inside, the same for both men; white body for the left man and red for the right only in the option `Coloured fighters` (paint tables).
- Default 5: not covered: figures stay exactly as long as the original shows them
- Player colour: game ink 0, bright 0: the game draws both men as black lines (PAPER 6 INK 0 in the view, frame 1492); the ground's dark yellow inside, a 1-pixel black outline by default (NXC option `No figure outlines`)
  CORRECTED 2026-12-26: was "dark white", is black lines on the dark yellow ground (84 %); the paragraph on Default 4 and the outline line read accordingly for the left man, proven by the screens of the recording and the standing rule (a character keeps the original's own colour). Outline and its margin stay switchable.
- Player figure: frame 1492, 96,71-167,127: the left man, record 0x66BD, picture 42, stick and shadow in the box
- Figure outline: mask: 1 pixel, black, above, below, left and right. The original already draws black lines round most of the body; the outline closes the gaps. Default on; NXC option `No figure outlines`, off
- Holes: open: mask 1 without ink stays scenery (between the legs, under a jump)
- Figure mask: picture 3 frame 0 4,7-12,28 body: the sleeve and chest; the game's own mask (stream at the address in 0x658C + 4 x 3 + 2) hides the scenery at every one of its 120 pixels
- Figure mask: picture 3 frame 0 15,12-27,24 body: the other half of the chest; the same mask hides all 111 pixels
- Figure mask: picture 6 frame 0 18,7-43,26 body: the bare chest and arm; its mask hides all 204 pixels
- Figure mask: picture 6 frame 0 2,32-37,52 body: the trousers; its mask hides all 268 pixels; the gap between the legs (142 pixels) is outside the mask and stays open. Rows count from the horizon line, 3 above his head, which touches him at frame 1121
- Figure mask: picture 6 frame 0 18,10-45,31 body: chest and arm in that same count; its mask hides 243 of 244 pixels
- Figure mask: picture 6 frame 0 1,54-7,56 body: the rear foot, same count; its mask hides all 16 pixels
- Figure mask: picture 6 frame 0 28,53-37,56 body: the front foot, same count; its mask hides all 25 pixels
- Figure mask: picture 6 frame 0 26,4-31,5 body: the headband, same count; its mask hides all 10 pixels
- Figure mask: picture 6 frame 0 24,7-31,8 body: the face, same count; its mask hides all 16 pixels
- Figure mask: picture 6 frame 0 18,23-21,29 body: the sleeve, same count; its mask hides all 16 pixels
- Figure mask: picture 6 frame 0 44,29-47,31 body: the belt end, same count; its mask hides all 9 pixels
- See-through effect: no: mask and ink; the default (solid) stands
- Attribute squares: the hit mark's square and the star's hit square go (hooks 4 and 5); fighters never wrote colours
- Figure colours: fixed: the game sets none for the fighters
- Paint: `RECOLOUR` / `recolour`; keys man|star|mark:picture:line:byte (a picture's paint is shared by both men, their colours of entries 1-4 differ). Five palettes of 15 entries in the hook page (left, right, star, red, green); entries 5-15 are never drawn by the build: 11 free in each. Any pixel inside a figure or of its outline can be painted or made see-through, no rebuild; proven with a throwaway paint file (all four builds: unpainted gives the build back, painted equals a build with the same map). The red and green of a star that hits are picked by the hooks as palettes; no paint entry is written while the game runs.
- Scenery: `scenery_map` (0x8E20, 0x5800).
- Items: none in this game
- Controls: title: 1 or 2 players, K keyboard, J Kempston, S Sinclair, C cursor, SPACE starts one belt below the last one reached, ENTER starts at the white belt with twice the lives; G and H together end a game. Read from the code and tried in the simulator, no person confirmed them.
- Hide 0x8399: the original keeps its figures +0 frames (recording): each row of cells of a new scene paints over the men's lines of that row; from 0x8351 on they stay about 4 frames, until the upper third is painted.
- Beam 0x6955: line 56 in the middle, any line; screen and sprites change below line 128 or above line 40.
- Texts over the window: none; the belt's name down the left edge is part of the clean scene.
- Cells that hide a figure: none: the view's cells keep ink and paper apart.
- Rooms: eight scenes, all in the recording.
- Clean scenery: possible: the game keeps it at 0x8E20 and copies it anew each pass
- Smooth redesign: not flagged: no scrolling. The men step by whole columns, about 15 pictures a second; a glide between steps is a later NXC choice.
- Blitter evaluation: not used because 2,048 bytes of view and at most 5,120 bytes of patterns by CPU take less than half the time the original's copy takes
- Draws 0x6748-0x674D, 0x6798-0x67AA: left man, sprite.
- Draws 0x6855-0x6859, 0x68BA-0x68D9: right man, sprite.
- Draws 0x6339, 0x6379: the two seated women, stays.
- Draws 0x691E, 0x695E: copies of the view, stays, scenery alone.
- Draws 0x71E1: star, sprite; its shadow, stays.
- Draws 0x631A-0x6328: hit mark, sprite over the game's own dots; its square is left out.
- Draws 0x7386: the hit star's square, left out, the sprite turns colour.
- Draws 0x73A5, 0x7CC8, 0x5B43, 0x6BC0: the ground's colour put back, stays.
- Draws 0x83BA-0x83E5, 0x8414, 0x83F2, 0x8A21-0x8A29, 0x8A48, 0x8A89: new scene, its colours and the belt's name, erases the men row by row, stays.
- Draws 0x6168-0x616C: the women's colours, stays.
- Draws 0x5BA8-0x5BC6: the first clearing before the title, stays.
- Draws 0xFEE4, 0xFEFA, 0x7F2C, 0x7ADD-0x7AE4, 0x7D79-0x7D7B: lives, texts, scores, life marks, belt colour in the panel, stays.
- Rewritten in the drawing code: none.
- Event first start: 0x7D81: a new scene over the demo's; the men go row by row (Hide).
- Event menu: 0x5B4C, 0x7E05: the title is the demo: men fight, sprites stay on, as in the original.
- Event room change: 0x7D81: as first start.
- Event lost life: 0x7D0E: men stay, lives and marks change.
- Event game over: 0x7DCC: 40 more passes, then the high score, men stay; then the title's scene.
- Event second game: as first start.
- Event pause: none in this game.
- Event box: none in this game.
- Event pick-up: none in this game.
- Event level end: 0x7D1B: 40 more passes, then a new scene.
- Event ending: none: after the black belt come dans 1 to 8 over the same scenes without an end.
- Not reached: none; all 53 pictures drawn, both men in both facings.
- Columns a fighter can stand in: address columns 1 to 18. Byte +2 is that column plus one (round starts 0x66CC: 3, 0x67D9: 18) and only the two plotters change it, stopping at 19 (0x66F6, 0x6803) and 2 (0x6702, 0x680F). Picture 25 (pictures 9 and 46 are wide too, but fit) is wider than the screen in column 1 (mirrored) and 18: the original writes the rest over the far edge of another line, the build leaves it out. A code-limit case never seen in play: in the whole recording (9386 passes) no fighter picture reaches past a side.
- Not understood: once in 115,682 forced pictures the right man had picture number 0 for two passes; the original then draws 256 entries past its table and fills the view with rubbish; why the number is 0 is not known. The build shows no right man for a number outside 1 to 52. The game's own plotter still runs, as in the original.
- Biggest risk: the time of the original's LDIR under the beam, which hook 2 must give back by the line it started at (43,033 to 57,829 T), as the game has no other clock.
- Design asks: effects, outlines, colour differs
- Pace start: 50-59:ENTER; 400-420:ENTER; 800-820:ENTER
- Pace keys: D
- Look moment 1: the bout at the start: both fighters whole, chest and trousers filled, black lines, the ground open between their legs
- Look moment 2: the right fighter close to the left one, sticks crossing, both whole, same places as the original
- Look moment 3: the two still close, nothing left behind them, the drummer and the panel untouched
- Look moment 4: the right fighter in front of the left one's stick, right order, both whole
- Pace pass: 0x7CA9
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9962 (simulator; emulator 0.9968) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); h not judged: 4 figure(s) with a closed plain region, body or hole? Look (frame 1121 (build frame 1122): the figure at (131, 90), 11,37-20,46 in it: `- Figure mask: NAME frame all 11,37-20,46 hole|body: <evidence>` settles it); 4 moments, pace 1.00 (simulator; emulator 0.9968); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 0.9968); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: stage A0 only, no design approach was tried yet] failed: none this stage.
- [local: simulator key probe, specific to this snapshot] worked: three ENTER presses with gaps reach a running bout.
- [local: the display switch of this game's one copy at 0x6955] worked: a game that composes scene and figures in a work page: keep that page as it stands before the first figure, let the figure plotters run on, and send the kept copy: no redirect, no changed plotter, time and R exact.
- [local: a stop on the edge of a recorded frame] failed: the replay reported one drawing twice, 10 pixels wrong in 2 pictures; the second report has to be dropped by its registers.
- [local: edge states made up for a recording's gaps] failed: values the game cannot hold made the original draw rubbish and read as build faults; take each value's limits from the code that changes it.
- [local: a snapshot taken inside a BASIC program whose game code sits at 0x5B00] failed: the .nex started with the loader's own bytes at 0x5B00-0x5BFF and the game, which runs code there (0x5B01), broke; fixed by keep_printer_buffer: the start stub puts the page back.
- [local: a wait that stands in for the original's copy, whose length depends on memory waits] worked: the build times one real copy and picks the matching wait, so it keeps the original's pace with and without memory waits; a fixed table alone read 7 % slow in the simulator.

## Friction
- reuse: [none: no code written]
- retries: [local: this game's edge test and sites table] the first edge test put each man in all 32 columns (columns the game cannot reach), and the first chained run stopped at the sites table's rules.
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [local: this game's paint proof] scratch scripts compared the builds' MD5s and painted every picture through the engine's own functions.
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.display-atomic-switch: used
- patch.pace-limiter: used
- patch.preserve-r: used

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-26 stage B1 (hooks, engine, replay and edge checks).
- 2026-12-26 B1: rule faults of the sites table fixed (same bytes); paint file support, palettes moved to the hook page (default look unchanged).
- 2026-12-26 B2 repairs: the wait fits the machine and takes off hook 1's time; the game draws the mark's dots itself again; Pace pass is the bout's pass; own bytes declared.
- 2026-12-27 stages B1 and B2: counted checks passed, first attempt each.
