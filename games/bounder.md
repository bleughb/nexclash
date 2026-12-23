# bounder (48K, Gremlin 1986 vertical-scrolling bouncing ball game)

Techniques: `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed 2026-12-23; next: a board test, the owner's look, B3. Files: nexclash/bounder.py, asm/bounder_hooks.asm, docs/sites/bounder.json. Inputs: bounder.z80 (the recording's start state) sha256 a8ec980beb96, bounder.rzx sha256 87e7b87ac8e6 (50546 frames; the whole recording traced at B1), file to process Bounder (1986)(Gremlin Graphics)[a].tzx md5 8dd842aa780c97f66a94d158fda567b6, the build's snapshot: that tape loaded by tap2sna, md5 baa6d4355f29343d4943a2612e35b877.

## Snapshot and start (0b)
48K; recording start PC 0x003A (in the IM 1 ROM handler), IM 1, I = 0x3F, SP 0x5FF5, border 0. Plain: bounder.nex; the start-up tail is outside 0x5B00-0x5BFF, which a loader may overwrite; simulated boot OK (registers, RAM, ROM view, paging).
- File to process: Bounder (1986)(Gremlin Graphics)[a].tzx: the game's main code block is the recording's program; the snapshot the target list names was not to hand.
- Tape-load state against the recording's start (compared byte for byte): no executed byte differs; 0x6000 up differs in 5 bytes at 0x9FDA only. No trainer or POKE.
- Keys from the tape-load state (tested, SkoolKit simulator): ENTER (any key, opens options), then 3 (play). Play runs 100 frames later.
- In play, Sinclair 2 / keyboard option (tested): 6 left, 7 right, 8 down, 9 up (ball x 0x8BE3, y 0x8BE4); Q also moves left, O and P move y; M stops the passes (pause). The view scrolls by itself.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: the tape loaded by tap2sna equals the recording's start but for 5 bytes, so B1 builds from the loaded-tape state (ENTER, 3 reaches play).
- Recording proof: 157/187 chunks of Bounder (1986)(Gremlin Graphics)[a].tzx in the recording's start RAM (84%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (the ball and up to 4 objects over a scrolling tiled floor). GATE: OK - every CALL site to the top plot routines in code that ran was reached. UNPROVEN 16 screen writers/callers never ran.
- Open calls: none.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0xE000-0xEFFF (30 bytes a row) copied to the screen by LDI copier 0x9453 (called 4 times a row from 0x9437).
- observed: object routine 0x9015 walks 5 records of 10 bytes from 0x8FD5 (IX), positions from (IX+0..2), and draws each with CALL 0x9545 (plotter: 0x95AB gives the graphic at 0x6000 + 72 x frame; stores at 0x95FB, 0x9600, 0x962D through an SP stream); then CALL 0x9437 (copy) and CALL 0x98F8 (LDI restore under the objects).
- observed: record 5 (0x8FFD) is loaded at 0x8A53 with the ball position 0x8BE3: the ball is the player.
- observed: 0x8DE9 writes 10 items (list 0x8E7B) into the buffer. Play loop around 0x88EA-0x8906 calls 0x8A1B once a turn; 0x9015 ran 22 times in 60 frames (about 2.7 frames a pass; candidate Pace pass).
- observed: interrupts off (1070 accepted in 15001 frames); LD A,R used for random numbers at 0x9957, 0x9BFC (keep R); a beam-chase wait at 0xA02F before the copy at 0xA041; 11 self-modified instruction bytes; clash 3.0% of frames.
- inferred: 0x9545 is the single plotter for ball and enemies, so sprites hook at its caller 0x9043.
- observed (A1): one pass = 0x9015: five plots into the buffer (0x9554-0x9046, median 16,860 T each, the same for an empty record, type 255), CALL 0x9437 copies the 30 x 128 pixel view (75,800 T), CALL 0x98F8 puts the five saved backgrounds back (17,826 T). A pass is 196,713 T median, p10 185,938, p90 224,880, min 173,088 (3,072 passes in 12,000 frames).
- observed (A1): 0x9554-0x95AA: x 0x9542, y 0x9543, picture 0x9544. 0x98CE saves 4 bytes x 24 rows of the buffer, 0x95AB draws: picture = 0x6000 + 72 x number, three columns of 24 bytes. Mask from table 0xFF00, index = this row's byte OR the row above: the cut-out is the ink grown one pixel sideways and one down. On the screen the picture is at (x, y + 8): 242 of 245 ball pictures equal the screen pixel for pixel over 7,000 frames; the other 3 not looked into.
- observed (A1): the buffer without figures is always clean: the only readers of 0xE000-0xEFFF in 9,000 frames are the plotter 0x95F8-0x962A, the background save 0x98DE, the copier 0x9456-0x94DA, the floor tile painter 0x8E19 and start-up code; collisions read the map (0x8C6A).
- observed (A1): pictures seen in 12,000 frames: 73 of 0-98; 0-15 ball, 16-23 ball burst and shrink, 24-27 bird, 28-31 stick, 32-35 roller, 36 dart, 37-40 face, 41-44 spiked ball, 45-49 mine, 51-53 explosion, 54-58 rocket, 60 horseshoe, 61-64 bubbles, 69-72 speckled square, 73-76 ring, 95-98 wheel; also in the file: 50, 59, 65-68 chomper, 77-90 blocks, 91-94 pod, 99 card.
- observed (A1): the play window has one ink and one paper a level, so no attribute square exists; the figures take the level's two colours and vanish against the floor of the same ink. Message windows (0x9145, columns 11-20, rows 7-11) and their 1-second waits (0x93A5, interrupts on) are drawn straight on the screen over the view.
- observed (A1): 0x9551 CALL 0x993D is a beeper noise inside the plot routine, before 0x9554.
- observed (B1, whole recording, 50,546 frames, all levels to the end message): 13,623 passes; the pictures 0-110 are used (111 is in the file and never drawn), 16 and 20 never shown. A1's list stopped at 98: also 65-68 a chomper, 77-78 blocks, 79-82 a dome, 83-90 chain cars, 91-94 pod, 99-102 a card, 103-106 a robot, 107-110 a clown's face; 59-60 are boxing gloves (A1: horseshoe), 51-54 the rocket forming out of dots.
- observed (B1): 0x98CE saves a piece for an empty record too, with buffer address 0: 0x98F8 then writes those 96 bytes to the ROM. A hook that runs or copies this restore with RAM at slot 0 is overwritten by it.
- observed (B1): one copy takes 70,211 T without wait states (A1's 75,800 T counts them); its fetch count has two values, so R after it depends on the scroll.
- observed (B1): boxes over the view: the message box 0x9145 (eight callers, interrupts off), the pause box (0xA549, M in play, 23 x 7 cells), and a box that closes over the whole view at the end of a game (0x9187). 0x914C itself is also the options menu's (0xA336, 0xA43C), there with interrupts on. The end of a game and BREAK go through 0x8BC0 to the title picture 0xA284.
- observed (B1): levels use attributes 0x44, 0x45, 0x47, 0x4E, 0x55, 0x56, 0x57: light ink on black, blue or red paper; no level has dark ink, so no picture is inside out.
- not shown in the recording: the end of a game with no lives left (closing box), the pause box, BREAK: unit cases only.

## Patch plan (STANDARD 4-5)
- Routine 0x9545: figure plotter. Evidence: 0x95FB LD (BC),A
- Routine 0x9453: screen copier. Evidence: 0x9456 LDI
- Routine 0x98F8: erase. Evidence: 0x990A LDI
- Routine 0x9219: attribute writer. Evidence: 0x921B LD (HL),C
- Route: the game's own plots, copy and restore keep running, so its memory, its time and R stay the original's; the hooks note the figures and at the copy show the scenery alone with the figures as sprites. Nearest finished game: Dustin (a composer that saves the scenery under each figure; restore before copy). Changed at B1: A1 had the plots left out and their time waited out, which needs a table of times and fetch counts by position for nothing the player sees.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x9456 LDI is the visible change; patterns go to the half no sprite shows and the sprites change right after the copy), patch.pace-limiter (hook.faster_than_original true: the copy 0x9456 LDI runs at 28 MHz inside the hook), patch.restore-speed, patch.preserve-r (exec.game_reads_r true: 0x8B0B LD A,R). Rejected: optimise.pattern-cache (a pass sends its own tiles, at most 20, and the copy pays for it), patch.scratch-redirect (nothing has to be drawn elsewhere), patch.xor-overlay-keep-ula (masked, 0x95F9 AND E), patch.ink-rectangle-sprites (no figure writes an attribute).
- Hooks (interrupts off at all of them but 0xA284):
  - 0x9043 (CD 45 95): CALL e_fig: picture, x, y (0x9544, 0x9542, 0x9543) noted, then the plotter as before.
  - 0x9437 (2A BA 8B): JP e_copy: the scenery saved by this pass's plots is written back first (the game writes the same bytes again at 0x98F8), the copy runs at 28 MHz, the noted figures become sprites, the time is padded to the copy's own. A copy with no plots before it (0x88E3, 0x8953, 0x939F) takes the figures away, as in the original.
  - (in e_copy) a game's very first copy comes while every colour cell of the view is still black (0x875E clears them, 0x92AD gives them their colour after the copy): the original's ball cannot be seen there, so the sprites wait for the message box that follows the colours (0x8BF1 not 0 and level 0x8BEE = 1).
  - 0x9145 (21 EB 58) and 0xA549 (CD 4C 91): a message or the pause box opens: the part of each sprite under it is cut out, the rest stays, as on the original's screen.
  - 0x91C4 (E1 18 CE): each step of the closing box moves the sprites' clip window with it.
  - 0xA284 (21 00 58): the title picture: every sprite off, the clip window whole again; maps no page (interrupts on).
- Memory: stubs in the alt ROM at 0x3920; the state page at slot 0 and the pattern pages (26 up) at slot 1 while a hook runs, the hooks' own stack in the state page. No game memory is used.
- Sprites: 24 x 24 pictures with their outline as up to four 16 x 16 4-bit tiles at (x, y + 8), 5 figures = 20 sprites, two halves of 64 patterns; the patterns are made by the build from the game's own bytes. Clip window = the view, x 8-247, y 8-135.
- Default 1: met: all five records, every caller of 0x9015, become sprites, but the speckled square, which is ground.
- Default 2: met: floor, border, windows, score and text stay on the ULA.
- Default 3: met: record order, the ball in front.
- Default 4: met: one fixed colour a picture range from a table in the build; the ball dark white. No screen cell is read.
- Default 5: met: a box cuts out what it covers, the closing box takes the sprites with it, a copy without plots and the title take all of them away.
- Colours: ink = the figure's colour, the paper it encloses black, outline black. By picture number alone (table `KINDS` in nexclash/bounder.py): ball and its burst dark white; bird, rocket (with the dots it forms from) and stars bright cyan; stick, glove, chomper, blocks, dome, chain cars and robot bright green; roller, rock, mine, pod and clown bright magenta; dart, spiked ball and wheel bright red; face, target and card bright yellow. The speckled square (69-72) is no sprite. First choices, to be changed after a look.
- Original kept: the speckled square (pictures 69-72, record type 2). It lies still on deadly ground (map cells 3-9 all 39 times in the recording), the game leaves it out of its collision test (0x9057-0x905D) and draws it like the crater ground beside it. A colour of its own would point at something the original does not let stand out, so it stays on the ULA as the original draws it: the copy hook draws it into the clean buffer by the plotter's own rule (always on a whole column: 3,511 of 3,511) and the game's restore takes it out again. A figure drawn before a square lies under it in the original (27 passes of the recording): the square's place is cut out of those sprites.
- Attribute squares: none: 0x9545 writes no attribute, the view has one attribute a level.
- See-through effect: no: 8 figure plotters measured, none draws the scenery through its figures.
- Player colour: dark white
- Player figure: frame 3459, 132,22-155,45: record 5 (0x8FFD) loaded from the ball position 0x8BE3 = 132, 0x8BE4 = 14, picture 4; the keys move that position
- Figure outline: shape: 1 pixel, up / down / left / right only, black; the menu line `No figure outlines` gives the build without it
- Holes: scenery inside the burst rings (17-19), between bird wings, in the wheels and round the rocket's dots stays visible: a non-ink pixel is black only where the ink encloses it within the original cut-out, or on the outline.
- Effects: ball burst (16-23) and the rocket's dots (51-54) come from the same plotter and records: sprites in the figure's colour; the border noise and the flashing colour cells of the big explosion (0x9BFC) stay the original's.
- Paint: `RECOLOUR` (map key = picture byte), `COLOURS`, `colour_identity`, `recolour`, `scenery_map`; no painting yet.
- Pace: the plots and the restore run unchanged; a pass moves 3,840 bytes of view and at most 2,560 pattern bytes inside the time the copy at 28 MHz saves (about 61,000 T), and one window pads it back to the copy's own time (`TGT16`). Target 1.00, minimum 0.96.
- Controls: the game takes 6 left, 7 right, 8 down, 9 up beside W, P, L; it reads no Kempston port that was found. Offer `Joystick: Sinclair 1` (NR 0x05 mode, no patch), off by default.
- Pace start: 50-60:ENTER; 150-169:3
- Pace keys: 6,7
- Pace pass: 0x9015
- Blitter evaluation: used for the pattern bytes (512 a figure, memory to port 0x5B) and tried for the 3,840-byte view copy; the CPU LDI copy stays as the fallback (docs/DDMA.md).
- Not covered: picture 111, never drawn by the recording (its colour is in the table).
- Look moment 1: level 1, the white slabs: the ball stands on a slab in both, dark white with its seam and a thin black edge where the original's white ball shows only its lines; a bird coming in at the top is bright cyan; the speckled square above the arrow is the same in both
- Look moment 2: the ball small over the dotted ground, a stick lying at the slab's edge in bright green and a bird in bright cyan on the slabs, where the original's are white on white; nothing left behind, the slabs and craters are the same in both
- Look moment 3: the ball on a slab at the right, a slanting stick and a bird, each solid in one colour with a 1-pixel edge; the original's stick is caught half drawn; the speckled square at the top is the same in both
- Look moment 4: the ball on a slab, a slanting stick on the dotted ground, a bird's first lines at the bottom edge; two speckled squares as in the original; no trace of any figure where it was before
- Design asks: effects
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 2 figure(s) the original never shows in the same place and pose (frame 1070 (build frame 1092): 2 open pixel(s) at (129, 109)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 602, (133, 28): look there); h not judged: no figure of the original could be told from its scenery at any moment (11 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (the verify by hand in six stretches, not B3's stamp): 50,546 frames, 36,986 figures, 13,640 copies, 175 boxes, 29 of them over a figure: nothing differs.
- Hooks: registers (R and the undocumented flag bits included), memory and the screen's clean scenery equal to the original's at every hook over the recording; sprite pixels equal to an independent model of the draw order; every pixel the plotter sets is there in the figure's colour. One difference is meant: a figure coming in at the top leaves one line of itself on the view's last line in the original (the plotter counts a row late); the build does not show it.
- Divergence check from the loaded tape: no divergence in 412 passes (1,500 frames, 6 and 7 held).
- Pace, two meters: the emulator has the build 1.7% faster than the original over 140 updates (a first, shorter window was 2.8% fast); the simulator, which knows no wait states, counts the same number of passes in 1,500 frames (412 and 412) and 0.976 for the work alone (divergence check, strict windows). The window holds the copy's time with wait states.
- Unit cases: all 112 pictures at six places against the original's plotter; 48 random passes of five figures at all four speeds; the message box, the pause box, the closing box and the title over them. 10 of 10 broken builds caught.
- Visible colour: method: the attribute byte of every cell under a sprite pixel after each copy; none holds a figure colour; the original has none either (one attribute a level).

## Lessons
- [local: one tape, one recording, specific to this game] worked: the recording's start state equalled the loaded tape but for 5 bytes, so the tape route and the recording agree and no patch check was needed beyond the compare.
- [local: the player box tool in a one-colour scrolling view; seen in one game so far] failed: no player box in a scrolling one-colour view (seven points tried at five frames): the scenery behind the figure cannot be told from other moments of the room; the box was taken from the game's own position variables instead. Early sign: the survey says the view is copied whole each pass.
- [local: this plotter's column order and mask rule, specific to this game] worked: decoding the pictures in Python and comparing them with the screen after each copy (242 of 245 equal) settled place, order and mask before any hook.
- [kb lesson.r-count-varies-take-it-at-run-time] worked: leaving the game's plots running keeps their time and their fetch count, so R stays right without a table by position; only the copy has to give it back, and since its count has two values the hook takes R before and after the copy and hands on the difference.
- [kb lesson.save-under-undone-before-the-copy] failed: A1 planned to skip five plots and wait their time out; with a scenery save under every figure the plots can run and be undone before the copy, at no cost to the player. Sign missed: the restore 0x98F8 is called right after the copy.
- [local: this game's save list holds pieces with the buffer address 0 for empty records] failed: the hook first called the game's own restore with its page at slot 0; the restore of an empty record wrote 96 bytes over the hook code. In the original they go to the ROM. The verify's crash report found it on the first copy.
- [kb lesson.mmu-slot-0-with-interrupts] failed: the box drawer 0x914C was hooked at its entry; the options menu calls it too, with interrupts on, and the page at slot 0 then met the interrupt handler. The recording's own menu calls had interrupts off, so 100 verified copies said nothing; the divergence check from the tape-load start caught it (a wild write at 0xB892). Sign missed: refs of the routine show two callers outside play.
- [kb lesson.original-time-by-running-it] worked: the copy's window set from its counted 70,211 T alone ran 2.8% fast in the emulator (screen writes meet wait states); set so that the simulator (no wait states) and the emulator both stay inside 0.96 to 1.02.
- [local: the first copy of this game comes before its colour cells] worked: its picture compare named one frame with the ball on a black view at the start of a game, which no memory or sprite check could see: colour cells written after the copy hide the original's figures. Fixed with two of the game's own variables.
- [local: ground drawn by the figure plotter, in this game only so far] failed: the speckled square was first a sprite in the level's own colours without an outline; the look's checklist rightly expects an outline on every sprite. Ground the plotter draws belongs on the ULA: drawn into the clean buffer after the undo, it needs no exception. One more build.
- [local: this game's slow copy, a whole frame long, met by a picture taken at a fixed frame] failed: the look took the ORIGINAL's second picture in the middle of its copy (lines to 107 new, from 108 on two lines old, by a line for line compare), and read 87 % equal scenery. The start key is held 9 frames longer (it does nothing in play), so no moment falls in a copy.
- [local: undocumented flag bits after LDI, compared by no other game so far] failed: 12 of 7,000 copies left another F': LDI puts bits 3 and 1 of A + byte into the flags, and the last byte of the view differs when a figure stands in the corner. The hook sets them from the original's byte.
- [local: a decorated ground square of this game; the rule is the coordinator's] process: every picture's map cell and collision was looked up before it got a colour; one kind turned out to be ground, and keeps the level's colours.

## Friction
- reuse: [doc docs/ENGINE_TEMPLATES.md §New engine checklist]: the undo-before-the-copy loop and machine model of Dustin's engine (a game of the same batch), hlib_pace, hlib_speed, hlib_r and figoutline used as they are.
- retries: [kb lesson.mmu-slot-0-with-interrupts]: one more build; [kb lesson.original-time-by-running-it]: one more for the pace window; [local: ground drawn by the figure plotter, in this game only so far]: one more.
- environment: [local: a check stopped by hand leaves the runner waiting for a dead step; its log must not be moved] one counted B1 attempt lost.
- hand-rolled: [local: before and after pictures of later levels] the bulk look shows level 1 only; a script drew 20 moments of the recording.
- scratch: [none: scripts stay in the run folder]

## Technique use
- patch.pace-limiter: used: the copy at 28 MHz, one padded window
- patch.display-atomic-switch: used: patterns to the hidden half, attributes after the copy
- patch.restore-speed: used
- patch.preserve-r: used

## Lesson use
- lesson.back-buffer-displayed-frame: used, sprites change at the copy, not at the draw
- lesson.original-time-by-running-it: used, the window near the contended time

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: sprites in place of the buffer plots).
- 2026-12-23 stage B1 (hooks, engine; design changed: the plots keep running, undone before the copy). Second counted check; the first was lost to a stopped run, not to the build.
- 2026-12-23 stage B2 (full verify, look agent-judged), first counted check.
