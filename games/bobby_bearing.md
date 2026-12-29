# bobby_bearing (128K, isometric rolling-ball maze drawn into a back buffer)

Techniques: `patch.scratch-redirect`, `patch.scenery-edge-masks`, `patch.restore-speed`

## Next session
Stage: B1 and B2 passed, beta (earned on 1.0, 2026-12-27); the build is 1.1. Next: a check on a board; B3 is optional. Inputs: bobby_bearing.z80 sha256 72cfb78e6546, bobby_bearing.rzx sha256 fdec22748507.

## Snapshot and start (0b)
- Snapshot code: keep, no patch found. The differing bytes are live variables (zero in this start state), a routine at 0xD6D0-0xDA2F that the tape loads (found in a simulated tape load) and the file to process holds as FF, and 0xF6B1-0xF6C4, where this start state equals the tape load and the file to process does not (the file looks damaged there).
128K; PC 55464 (0xD8A8); IM 1, DI, I = 0x3F; up to 18 bytes below the interrupted SP; border 0. Plain: bobby_bearing.nex: tail at 0x5C82 (free only in the 15,000 frames surveyed; the kept backgrounds grow over it later: the build moves it to 0x5E60, see Memory scan); 0x5B00-0x5BFF kept (50 bytes the game reads there, first 0x5B09); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 94/143 chunks of Bobby Bearing (1986)(Edge, The).z80 in the recording's start RAM (66%; needs 64): proved, the recording holds the file to process
- The file to process is a 48K snapshot; the recording and this start state are a 128K machine locked in 48K mode (7FFD = 0x30, ROM 1, bank 0), with nothing paged during play.
- The snapshot waits on the title menu (6 / 7 choose the control, 0 starts). Start keys (tested in the simulator): `0` (frames 100-130) starts in keyboard mode; the clock then runs; P, Q and A move the ball. The recording pages the menu with 7 and plays with 6 to 9.

## Suitability and coverage (stage 0)
Moving figures: yes (the player bearing, the other bearings and moving blocks in isometric rooms of one ink). GATE: OK (every CALL to the top plot routines in code that ran was reached; first 15000 of 135880 frames). No open calls. Clash SLIGHT (0.5% of frames).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop: ... 0x761D, 0x762C CALL 0x7F81 (back buffer to screen, 73% of pixel bytes), 0x762F CALL 0xF23F, 0x7632 CALL 0x71AC, JP 0x751E (425 passes of 0x71AC in the dry run). Buffer at 0xD5C0-0xE0BF (plus 0x5B00-0x5BFF as work space). Buffer writers 0x9281 (under 0x8DE1) and 0x8052 lead. 0x93BD draws 8x8 cells to the screen (title and panel), 0x745B the panel digits, 0x78DD attributes. IM 1 style handler entered at 0xFB08 (port 254 writes). No R reads. 19 bytes of code are self-modified.
- inferred: the balls are entries in the depth-sorted draw list composed by 0x9281 with the scenery, so sprites need the entry that draws each figure; the menu at 0xD6D0 is loaded by the tape but not present in the file to process.
- unknown at A0, settled in the plan below: which routine draws each bearing, depth, timing, hook memory.

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: a room is black and one bright colour, and Bobby, his brothers and the evil bearings have the same; telling them apart is the gain. BASIC: no. Edition: one load, 48K code. In play: yes. Relative: none in code; nearest by build: inside_outing, hydrofool (all composed in a buffer, then rectangles to the screen).
- Seen: the whole recording, 135,879 frames from the menu to the happy ending and the menu after it; compared after every pass and at every interrupt between.
- Structure (read at A1): the main loop from 0x751E moves Bobby (0x7582), the brother (0x75E0) and the evil bearings (0x7AD6); each puts an entry into the draw list; 0x8DCC adds the scenery that stands in front; then 0x7F81: 0x7F8D sorts by depth, 0x92D4 keeps the backgrounds, 0x7FE4 plots back to front into the buffer 0xCDE7 (192 lines of 32 bytes), 0x91F6 copies one rectangle an entry to the screen, 0x9362 puts the backgrounds back. No waiting for the frame: the loop runs flat out; with fewer than two entries 0x7648 copies memory onto itself as a delay.
- Draw list 0xC9A4 (count), then 5 bytes each: depth, picture, line, column, kind of entry. Entries: 0 and 0x80 ball; 1 and 6 moving block; 2 scenery in front (plotted, not kept, not copied by itself); 3 ball behind something; 4 and 0x84 only the place to restore; 5 the same for a block; 10 crushed ball.
- Pictures: 16 x 16 at 0xBA00 + 32 x number, one round mask at 0xC600 for all balls (from 0x60 on, but 0x69 and 0x6A, the mask follows the picture); 32 x 32 at 0x9A00 + 256 x number, ink and mask in halves. A set bit is black, a clear bit shows the room's bright paper.
- Kinds: Bobby 0x00-0x1F; brothers 0x20-0x3F (dizzy eyes); evil bearings 0x40-0x5F (black with bright teeth); question mark 0x6B and arrow 0x6D. A STUNNED Bobby wears 0x20-0x3F too (2,994 times in the recording and the forced runs together) and a crushed ball has no number of its own (0xFF): these two are told by place: the hook keeps line and column from 0xFDE8 when Bobby's own entry is made (0x7585, 0x7642; not the question mark's, 0xFE2F = 0x6B) and compares them with the entry's.
- On the ULA: blocks, lifts, rings and slopes (32 x 32) belong to the room. The five balls of the panel come through the same plotter with fixed places (column and line 5,168 shift 2; 0,168 shift 6; 3,176 shift 0; 4,173 shift 5; 1,173 shift 3): they stay on the ULA as well.
- Routine 0x809D: figure plotter. Evidence: 0x80DA LD (HL),A
- Routine 0x8052: back buffer writer. Evidence: 0x807D LD (HL),A
- Routine 0x9407: screen copier. Evidence: 0x9456 LDIR
- Routine 0x9362: erase. Evidence: 0x9377 LDIR
- Routine 0x93BD: screen copier. Evidence: 0x93C2 LD (HL),A
- Routine 0x7CD6: attribute writer. Evidence: 0x7CDD LD (DE),A
- Routine 0x745B: character printer. Evidence: 0x746E LD (HL),A
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0x9456 LDIR copies from the buffer 0xCDE7; plot.call_target_redirectable true: every ball passes 0x80C9 LD DE,$FF00; screen.gameplay_reads_figure_pixels false: the trial below); patch.scenery-edge-masks (what is plotted after a ball cuts it); patch.pace-limiter (hook.faster_than_original true: the plot the hook leaves out costs the game more than the hook). Rejected: patch.preserve-r (no LD A,R in code that ran); patch.xor-shadow (mask and ink, no XOR); optimise.pattern-cache (at most five figures at once).
- Design, hook 1 (0x80C9, 11 00 FF): HL place in the buffer; ink at 0xFF00, mask at 0xFF40 already shifted, rows in 0x80CD, bytes wide in 0x80CE. Ball or mark: into a second buffer in the hook's pages (ink, solid, kind), then return to the caller as 0x80E8 does; the game plots nothing. A panel ball, or a call from the room builder (0x7C90): LD DE,0xFF00 and on.
- Design, hook 2 (0x806F, 01 20 04): a 32 x 32 picture of the draw list: the second buffer is cleared where its mask or ink is set, the game plots.
- Design, hook 3 (0x91FB, 47 21 A5 C9): the copy: the hook goes over the list as 0x91FF-0x923B does (same clipping, 0x944F, 0x9454), the clean room to the screen and the same rectangles of the second buffer to a second screen; the sprites are made from that second screen (a rectangle not copied keeps its old figure, as in the original) and change half way through the rectangles that hold them. Back at 0x923D.
- Design, hook 4 (0x93BD, E5 D5 06): a new room opens in 8 x 8 cells from the middle, 47,000 T a ring; each cell opened takes the figure's pixels in it off in the same moment. 525 of 531 openings meet figures.
- Order: the game's own depth order, every pass.
- replay proof: 59417 pictures (copies to the screen; 111952 interrupts between them), 99216 figures, 0 unexplained; changes 47306 (sprites change half way through the copying of the rectangles that hold them), early 0, late 0 by more than one frame (1405 with lines one frame early, 3491 one frame late); scenes forced: 42 runs of real play from 42 places (167,885 frames between 120,247 copies, 0 differ): stunned and crushed balls, 475 room changes, pause, quit, Q, game over with the clock set low, menu, second game; not reached: none known; not understood: none
- Trial of the route: the whole recording with the ink and mask of 99,216 balls and marks emptied at 0x80CC: every frame replays, the screen equals the design's clean room at all 11,213 moments compared (0 differ); memory equal at 136 moments but for the buffer and the shift room 0xFF00-0xFF7F.
- Beam 0x91FB: a pass copies for 7,959 to 207,497 T, 17,627 in the middle. Sprites changed half way through their own rectangles: of 47,306 changes 1,405 have lines one frame early, 3,491 one frame late, none more. (All at the end: 9,757 one late.) Counted without memory waits.
- Beam 0x93BD: cell by cell with the original's own writes: no difference.
- Interrupts: IM 2, 0xFB08: saves AF, BC, DE, HL; counts nothing for the main loop; sounds only (port 254, up to a frame long: one can be interrupted by the next). No paging by the game: 0x7FFD stays 0x30. A hook holds interrupts off; one that comes then is taken at the hook's exit, at the game's speed (1.1, hlib_late.asm).
- R: not read by code that ran.
- Sprite memory: at most five figures of 16 x 16 (crushed: 24 x 16), any pixel place.
- Time: the hook leaves out the plot of a ball (48 bytes at 85 T: 4,100 T of 3.5 MHz) and needs 48 x 600 T at 28 MHz = 3,600 T of 3.5 MHz, the second screen and the sprites 1,000 more; the rectangles copied at 28 MHz give back 15,000 T a pass. Busiest pass: 288 bytes. Paper count.
- Pace: a pass lasts 1.70 frames in the middle, 2.67 at 90 percent; the 100 busiest with memory waits 5.22 frames against 4.77 counted without. The loop has no clock of its own: what the hooks win has to be waited out, or the game and its clock run faster. Expected 1.00.
- Memory scan: the kept backgrounds grow from 0x5B0A; highest end 0x5D31 in the recording, 0x5D4D in forced play: the survey's tail at 0x5C82 lies IN them and has to move. Free over the whole recording: 0x5D32-0x5EEB (442 zeros). Take 0x5E60-0x5EEB for the start-up tail. The hooks need no other game memory.
- Start: PC 0xD8A8, the menu's code inside the later buffer; not in the ROM. No ROM code runs; the ROM is only read by the delay 0x7648 (its bytes copied onto themselves).
- Reads its own picture: no: see the trial of the route.
- Patched places: 0x80C9-0x80CB, 0x806F-0x8071, 0x91FB-0x91FE, 0x93BD-0x93BF and the tail; the game reads them only in the delay 0x7648, which writes the same byte back. The game writes operands and opcodes at 0x79A1, 0x7B57, 0x7F57, 0x7F58, 0x804B, 0x80AC-0x80E0 (sizes of a crushed ball, by 0xF400), 0x80FD, 0x944F, 0x9454, 0x9459, 0x9461.
- Default 1: met: balls and marks are sprites, solid, cut by what stands in front.
- Default 2: met: rooms, moving blocks, lifts, panel and texts stay on the ULA.
- Default 3: met: the game's own order and masks.
- Default 4: met: one fixed colour a kind: Bobby dark white, brothers bright cyan, evil bearings black with bright red eyes and teeth, question mark and arrow bright yellow. All but Bobby's are colours the game shows. Provisional.
- Default 5: met: kept as the original: frame 2300 Bobby in play, on show as the original shows him; in the whole recording 525 room openings take each figure off with the cell that takes it in the original
- Player colour: dark white: the original gives him none: he is a black drawing with the room's one bright paper showing through, so his colour changes with the room
- Player figure: frame 2300, 73,134-88,149: Bobby, pictures 0x00-0x1F, stunned 0x20-0x3F by place
- Figure outline: mask: every ball carries its own black ring (at most one pixel of a picture has none); the question mark and the arrow have none, the build adds it, 1 pixel up, down, left and right (48-52 pixels). NXC option `No figure outlines`, off
- Holes: outside the round mask: open
- See-through effect: no: every ball is masked
- Attribute squares: none: the game colours no cell for a figure
- Figure colours: fixed by picture number; stunned and crushed balls by place
- Items: none to pick up; brothers are the things to find: bright cyan
- Paint names from the start: RECOLOUR (bobby, brother, enemy, mark), COLOURS, colour_identity, scenery_map (32 x 32 pictures 0-29; 3, 19, 23 moving blocks, 27 ring, 29 pad).
- Cells that hide a figure: none: every room is bright paper on black
- Controls: menu: keyboard, Kempston, cursor, Sinclair by rolling Bobby on a ring; Sinclair 6, 7, 8, 9; SPACE pauses and goes on, 1 with 4 in the pause gives up; Q is the game's own cheat. Read from the code and the menu's text and tried in the simulator; no person confirmed them.
- Hide 0x93BD: the original keeps its figures +0 frames (recording): each cell of the new room takes them with it.
- Rooms: all that a playthrough to the ending with all brothers needs; other rooms use the same three plotters.
- Clean scenery: possible: with the balls' plots left out the ULA holds the room without them all the time
- Smooth redesign: rooms do not scroll. Balls move once a pass, every one to three frames; a glide is possible as a later option.
- Blitter evaluation: CPU: a ball is one copy of a 144 byte ready figure (0.56 calls a frame), a changed tile one 256 byte pattern (at most 20 sprites shown, 5,120 bytes), the rectangles are 5 bytes wide: blocks below the crossover, no DMA. T a call at 3.5 MHz, mean / worst over 4,000 frames: ball 755 / 1,543 (the game's own plot 3,945), scenery 459 / 1,933, pass 637 / 1,195, cell open 480 / 1,508, sprites 2,115 / 4,510, rectangle copy with the game's own rows 8,209 / 13,939.
- Draws 0x9456: rectangles to the screen, stays, clean room.
- Draws 0x93C2: a room opens, stays, clean room.
- Draws 0x7CDD: colours of a room, stays.
- Draws 0x72C4, 0x7D27, 0x7D3B, 0x71D6, 0x71D9: colours of menu and end screens, stays.
- Draws 0x746E: clock digits, stays.
- Draws 0x7282: name of the control, stays.
- Draws 0x80DA: balls into the buffer: figures: sprite; panel: stays.
- Draws 0x807D: 32 x 32 pictures into the buffer, stays.
- Draws 0x9377: backgrounds put back, stays, clean room.
- Draws 0x8093, 0x7D13: buffer cleared for a new room, erases.
- Event first start: the title (code at 0xD6D0, no figures), then the first room opens.
- Event menu: 0x720C: Bobby rolls on the rings, a figure as in play; it is the menu after a game too.
- Event room change: 0x7856: room built, colours, then it opens over the old one; old figures stand until their cells are taken.
- Event stunned: 0x7538: dizzy eyes and a question mark; the colour stays Bobby's.
- Event crushed: 0xF248: a flat ball of 24 x 16; Bobby or a brother, told by place.
- Event lost life: none: only the clock counts.
- Event brother home: 0xF57C: the panel is drawn anew in one long pass.
- Event game over: 0x7494: clock at zero: text and panel open over the room, figures go cell by cell; then the menu (forced, clock set low).
- Event second game: as the first start (forced).
- Event pause: 0x73C0: the picture stands, figures stay, no text.
- Event box: none.
- Event pick-up: none.
- Event level end: none.
- Event ending: 0x7CF4: text and the five balls of the panel, no figures; then the menu.
- Not understood: none. Not reached: none known.
- Biggest risk: pace: the loop has no clock, so the time the hooks win or lose is felt at once and has to be measured on the machine.
- Planned look 1: a magenta slope with Bobby, a brother and an evil bearing side by side.
- Planned look 2: a stunned Bobby under his question mark, still in his own colour.
- Planned look 3: a room opening over a ball.
- Look moment 1: frame 431: same room in both; Bobby stands by the round hole, solid dark white with his black ring and face, the same shape as the original; nothing left behind; no other figure, so no overlap is shown
- Look moment 2: frame 731: the same room and place; Bobby solid and dark white, clear on the bright floor; clock equal; nothing left behind; no other figure
- Look moment 3: frame 1031: the same as moment 2; Bobby whole, no stray dots round him; no other figure
- Look moment 4: frame 1331: the same room and place; Bobby whole and dark white; the clock is two units further in the original (the pictures were aligned by passes); no other figure
- Design asks: effects, outlines, colour differs
- Pace start: 100-130:0
- Pace keys: P, A
- Pace pass: 0x71AC
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9897 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; g not judged: items the notes keep on the ULA ("rooms, moving blocks, lifts, panel and texts stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
The whole recording on this build (sprites 5e17fdc5): 135,880 frames, 59,417 passes, registers, memory, screen and sprite layer equal, 0 differences; all 402 crushed balls drawn. 591 unit cases pass with and without outlines; 24 planted faults caught.
An earlier build (sprites e3a21897) had left a crushed ball to the game (366 passes without its sprite) and the test had shown a false interrupt difference three times; both are dealt with (Lessons).
Speed 0.993 of the plain conversion, worst third 0.989 (Pacing measurement).
JNext and OverSpec: played from the menu with key 0, the plain and sprite builds beside each other; the pictures were looked at and both passes are logged. More moments of the recording were looked at: Bobby, brothers, evil bearings, all three together, stunned Bobby and brother, a ball behind a wall. No person has judged the look and it was not run on a board.
Paint: a throwaway paint file ("figures" section, `nexclash.py recolour`) gave Bobby a yellow body and a cyan ring, changed the evil bearings' ring and took the brothers' and marks' rings off, with no assembling; seen in OverSpec (Bobby). Not committed.

## Engine (as built; replaces the dot-by-dot hooks of the first build)
- Figures lie ready in five pages (two dot positions each), made at build time from the game's own pictures and the paint table: a repaint needs no code. A ball is one copy; over another figure mask and picture; crushed, clipped or unknown: dot by dot.
- Lists of boxes tell where figures are: scenery, copy and pass touch only boxes, and only changed 16 x 16 tiles get a new pattern.
- The rectangle hook now rejoins at the end of the game's row loop (0x9476) or, with nothing to copy, at its start; the cell hook at 0x93CE. The verifier compares there, so screen and registers cover the hooks' own copies.
- A crushed ball comes from another call (0x802C, returns to 0xF3F3), 4 bytes wide and up to 2 lines below its entry; the hook reads its place in the draw list. The room builder's call (returns to 0x7C93) stays the game's.
- Palette entries 13-15 are free. A paint file changes each kind's body, inside and outline entry (outline 0: none); the figures are made anew from them, no code changes.

## Pacing measurement
Speed test, sprites 5e17fdc5, 1,500 frames, 2026-12-27: 0.993 of the plain conversion, worst third 0.989. Before: first build 0.763 (worst third 0.708); the fast engine without the account 1.118.
The loop has no clock, so the hooks keep an account (v_owe) of the time they took less the ball plots left out; the rectangle copy pays it by doing that many character rows at 28 MHz and leaving the rest to the game. The OWE_ values are measured in the simulator. Extra T a frame in the model (4,000 frames): scenery +460, ball -1,797, cell open -182, marks +73, Bobby's place +59, pass +327, copy -26, end +994: -90 of 70,908; no 500-frame stretch beyond 325.

## Dependency investigation
The trial of the route (Patch plan) emptied every ball at the plotter over the whole recording: the screen equals the clean room, memory differs only in the game's buffer and shift room. The verifier repeats it at every hooked place.

## Lessons
- [kb lesson.di-in-a-hook-loses-interrupts] worked: the line noted at the entry and checked at the exit (hlib_late) took back three lost ticks in four. failed first: some paths leave with the state page already unmapped, so the check read the screen; the exit maps it again. A note taken at 3.5 MHz made the game 7 % slower: take it at 28 MHz.
- [local: loading the tape in the simulator] worked: comparing told apart a menu the file lacks, a damaged run at 0xF6B1 and live variables from a patch; none was a patch.
- [local: guessing the movement keys] failed: 6 to 9 did nothing in the default keyboard mode. Warning: the recording had paged the menu to another control first. Cost: one dry run.
- [local: a picture number is not a figure] failed: a stunned Bobby wears his brothers' pictures and would have changed colour for a moment. Warning: force every state of the player and look at his colour. Cost: 15 minutes.
- [local: the draw list holds only what changed] failed: sprites rebuilt from one pass's list lost every figure that had not moved; a second screen kept beside the game's fixed it. Warning: find out what a list leaves out before building from it. Cost: a redesign of the upload.
- [local: a place word shared by two entries] failed: the question mark overwrites the word that held Bobby's place; his place is now kept where the entry is written. Warning: check who else writes the word. Cost: one run.
- [local: counting hook time on paper] failed: the estimate said the hooks give time back, the speed test says 0.76. Warning: measure the hooks' T in the model before building on a budget. Cost: the dot-by-dot hooks were rewritten.
- [local: fast hooks in a loop with no clock] failed at first: the game ran at 1.118. An account of time owed, paid by running part of the game's own copy at 28 MHz, brought 0.993. Warning: too fast is a fault as well. Cost: one more round of checks.
- [local: a planted fault that nothing caught] worked: old figures left in the buffer went unseen until a unit case had two figures on one place. Warning: plant a fault for each new part of a method. Cost: none.
- [local: a unit case that calls the plotter itself] failed: the crushed ball was plotted from the usual caller, so nobody saw that the game uses another, a wider picture and a shifted line. The cases now run the game's own list walk, and the verifier asks at every plot whether the hook took the figure. Warning: enter a case where the game does, not at the hook. Cost: one whole replay.
- [local: LD A,I in a test without interrupts] failed: SkoolKit reads "off" in the first 32 T of a frame, both times, as the test never takes the interrupt; hooks that ran over a frame's edge seemed to leave interrupts off. On a machine the second read is right. The test's interrupt line is now up, and a unit case takes an interrupt at the first read of every hook. Cost: 3 false faults.
- [local: emptying a figure in the shift room] worked: the trial of the route needs no spare memory; it also showed that crushed balls are wider than the others.

## 1.1 (2026-12-29): sound ticks no longer dropped

The hooks hold interrupts off for their whole length, so the handler's sound tick that came inside one was lost (about 5 % of them) and the loop ran that much faster. A hook now notes the beam's line when it starts (`ENTER`) and, when the interrupt's line passed, takes it at its exit at the game's speed (`LEAVE`, asm/lib/hlib_late.asm). `LEAVE` maps the state page first: some paths reach it with the game's page back. The verifier's line stands still, as no interrupt falls into an event.

JNext, one scene, 771 frames: 1.0 lost 39 interrupts the original takes, 1.1 loses 10 (the few dozen clocks before the hook's note and after its look). Passes a second 36.12 against the original's 36.73 and 1.0's 36.31: the ticks now run. Longest gap between accepted interrupts 61 ms (a held-off one is entered, not accepted).

## Friction
- reuse: [local: the replay core of the inside_outing design]
- retries: [local: two rebuilds of the hooks] first dot by dot (0.763), then ready figures (1.118 before the time account); one whole replay found two faults
- environment: [none: no workaround]
- hand-rolled: [local: proof, forced play, route trial, hook time model] kept out of the repo
- scratch: [none: nothing kept]

## Technique use
- patch.scratch-redirect: used
- patch.scenery-edge-masks: used
- patch.restore-speed: used

## Lesson use
- [none: no shared lesson was applied]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 work: verifier, unit cases and planted faults pass on 4,000 frames; record written; speed 0.763, open.
- 2026-12-27 stage B1 work: drawing rewritten (ready figures, boxes, tiles, time account); 4,000 frames, unit cases and planted faults pass; speed 0.993; whole recording open.
- 2026-12-27 stage B1 work: crushed balls and the interrupt test after the first whole replay; windows, 4,000 frames, unit cases, planted faults pass; speed 0.993; whole replay of this build open.
- 2026-12-27 stage B1 work: the whole recording of this build equal; JNext and OverSpec; paint file proof; record stamped.
- 2026-12-27 stages B1 and B2: counted checks passed, first attempt each.
