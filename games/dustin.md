# dustin (48K, prison escape action adventure through side-view rooms)

Techniques: `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B1 built; see the stage log. Files: nexclash/dustin.py, asm/dustin_hooks.asm, docs/sites/dustin.json. Inputs: dustin.z80 sha256 c4114b021794, dustin.rzx sha256 463d92371298 (38,044 frames).

## Snapshot and start (0b)
48K; PC 56 (0x0038); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: dustin.nex: tail at 0x5F8C (below the stack, checked safe); 0x5B00-0x5BFF kept (54 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 154/157 chunks of Dustin (1987)(Dinamic)(ES)(en).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes: the player and others walk the rooms (preview.png). GATE: CHECK - 2 CALL sites never reached (open calls below; neither draws figures by the survey's reading).
- Coverage: first 15000 recording frames surveyed; 23 screen writers/callers never ran. Clash CLEAR (20.1% of frames): colour sprites worthwhile.
- Open call 52334 -> 55710 (0xCC6E -> 0xD99E): none. attribute-only: draws no pixels; machine search: 997306 frames explored from 8 start(s) (the snapshot; dustin.rzx frame 13496; dustin.rzx frame 13498; dustin.rzx frame 14696; dustin.rzx frame 14698; dustin.rzx frame 14971; dustin.rzx frame 14973; dustin.rzx frame 14999); nearest code run: 10 bytes away at 52324 (0xCC64); prompts answered: 87. Disposition: fallback: it writes 3 colour cells of a new room's picture (0xCC66 LD HL,0x5941 / 0xCC69 LD BC,0x0103 / 0xCC6E CALL 0xD99E), no figure and no pixel; the hooks touch neither it nor the cells, so it runs as in the original
- Open call 53737 -> 34978 (0xD1E9 -> 0x88A2): none. the survey reads screen copier from a code signature (read the code), 12245656 pixel / 0 attribute bytes; machine search: 997306 frames explored from 8 start(s) (the snapshot; dustin.rzx frame 13496; dustin.rzx frame 13498; dustin.rzx frame 14696; dustin.rzx frame 14698; dustin.rzx frame 14971; dustin.rzx frame 14973; dustin.rzx frame 14999); nearest code run: 16 bytes away at 53753 (0xD1F9); prompts answered: 87. Disposition: own-site: local.copy.message in docs/sites/dustin.json: the CALL goes to the same hook as the play copy (0xD1E9 CD A2 88 -> CALL e_copy); the whole recording runs it once, at frame 37,854, and the verify checks it there
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: play draws into a back buffer 0xE380-0xFCFF; copiers 0x88A2 (via jump 0x894C, callers 0xCCB9, 0xCE75, 0xD1E9; 94% of pixel bytes) and 0xDDE4 (caller 0xCC41) put it on screen. Main sequencing at 0xF563 up (buffer 0xE500 copied to 0x5CE9 at 0xF566).
- observed: 0xDC3C is a shifted two-source (graphic and mask) composer into the buffer, DI, self-modified opcode by 0xCCC5; callers 0x8D2D, 0xC142 (JP), 0xD42B and address loads at 0xCC06, 0xCC1D, 0xCCC2. 0xC12A wraps it (graphic numbers 11/12 special-cased through 0xD98F), called 0xD315, address load 0xCC10. 0xDCC3 (from 0x88FB) and 0xDCE7 (from 0x891B) are plain rectangle copies into buffers; 0xDDD6 clears 0xE500.
- observed: 0xF3F8 and 0xF456 write the screen with RR / RL along rows (callers 0xF39F, 0xF3AE, 0xF37C, 0xF387): the menu's sliding-text intro, 27 and 14 calls, not a play-time bypass.
- observed: pacing: interrupts mostly off (501 in 15001 frames); no frame sync in play; R not read.
- observed: keys tested in the simulator from the recording's start snapshot (the menu intro): once the menu is up (about frame 500), `0` starts play (600-610:0 reached the first cell by frame 700). The recording first redefines the keys (D, then Q A O P Z SPACE ENTER T) and starts with 0 at 860; play then uses those.
- observed: the recording's start RAM holds 154/157 chunks of the file; differences are system variables, stack and 0x5CF9-0x5FFB work area: no patched code seen.
- inferred: figures are composed by 0xDC3C (masked) over tile copies, so the plotter is the hook point; figures take the room's ink (red on black in the recording's rooms).
- observed (A1): play is the loop 0xCD12-0xCEB4 (interrupts off): keys, moves, a depth-sorted list, 0x8F50 draws it, 0xCE75 copies the buffer to the screen, 0xCE7B puts the scenery back. A pass takes 3 to 8 frames, mostly 4 (1,197 of 2,300) or 5 (749): it runs as fast as its code does, nothing waits for the frame.
- observed (A1): in play the composer's entry 0xDC3C holds JP 0xC18E (written by 0xCCC5); while a room is built it holds NOP / RES 0,E (written by 0xCC09) and the code after it. So every figure in play is drawn by 0xC18E. (Corrected at B1: 0x8D2D is not its only play caller; see front scenery below.)
- observed (A1): frames 1-12000: 3,674 draws in 2,300 passes; 1 figure in 1,358 passes, 2 in 738, 3 to 7 in 201. Sizes in cells: 3 x 5 (2,966), 6 x 2 lying (345), 1 x 1 shots (351), 4 x 5 (12). One draw takes 22,766 T in the middle case.
- observed (B1, whole recording, 38,044 frames): scenery in front. After each figure 0x8A77 walks the room's list at (0x5B00) and, where a piece stands in front of the figure, 0x8B22 JP 0xD2CE draws it again over the figure (2,396 times, first at frame 15,477). A1 looked at frames 1-12000 and missed it. Object table 0xBD28 + 6 * (number - 1): graphic, mask, columns, rows; bit 7 of the number mirrored.
- observed (B1): 41 graphics, drawn as a sheet: 0-7 and 32-34 Dustin; 11-18 guards, 38 a guard lying (black clothes); 8-10 small blow marks; 19 a man sitting, 20 a man bent over, 21-22 a man in stripes, 23-24 a smoker, 25-26 a bird-like creature, 27-28 a spotted one, 29-31 a dog, 35 an ape, 36-37 a snake, 40 another walker, 39 a shot. Each number belongs to one type (32 is drawn only at Dustin's place, 38 never but by chance), so the colour needs only the number.
- observed (A1): graphic numbers: 0-7 Dustin, 11-18 guards (they share Dustin's masks), the rest above. Bit 6 of the number is the mirrored side (built into 0xD674 / 0xD7DC before the draw).
- observed (A1): buffer readers over frames 1-12000: the plotter itself (0xC1CB-0xC1EC), the save 0xDCD4, the copiers, room building. No logic reads figure pixels. No figure writes a colour cell: the cells come once a room from 0xFD20 (0xD9AE).

## Patch plan (STANDARD 4-5)
- Routine 0xC18E: figure plotter. Evidence: 0xC1D2 LD (DE),A
- Routine 0xDCC3: other. Evidence: 0xDCD5 LD (HL),A
- Routine 0xDDED: screen copier. Evidence: 0xDDF8 LDI
- Routine 0xDC3C: back buffer writer. Evidence: 0xDC78 LD (HL),A
- Routine 0xD9AE: attribute writer. Evidence: 0xD9B7 LDIR
- Routine 0xDDD6: rectangle filler. Evidence: 0xDDE1 LDIR
- Routine notes:
  - 0x8D2D CALL 0xDC3C: at the call E = x in pixels (even), D = y in lines, C = columns, B = cell rows, IX = graphic, IY = mask (for a mirrored figure the copies at 0xD674 / 0xD7DC), 0x5BDF = graphic number with bit 6 mirrored. Table 0xC22E + 4 * number: [graphic][mask]; sizes other than 3 x 5 in the list at 0xC2F6 (number, columns, rows, x and y shift, 0 ends it).
  - 0x88EB saves the scenery under each figure on a stack of its own (pointer 0x5BCD, bytes below 0xF53C, data from 0xF565); 0x890C pops it last in, first out and writes it back after the copy.
  - 0x894C (through 0x88A2) copies 128 lines from 0xE500 with the line table 0xE3C0; callers 0xCE75 (play), 0xCCB9 (first picture of a room), 0xD1E9 (open call: a message box, not run).
  - 0x8CA7 takes HL = place, A = number, from 0x8F6E only; Dustin's record is 0xCEE5, his place 0xCEEE.
- Design: Three Weeks in Paradise's build moved onto this game: the game's code and buffer run unchanged. The figure call only logs the figure, then draws it as before. At the copy the hook first writes the saved scenery back over the figures (walking 0x890C's list without changing it), so the screen gets the room alone; then it puts the logged figures up as sprites; the game's own 0x890C later writes the same bytes again. No game memory differs from the original, only the screen. What differs from Three Weeks: one plotter instead of five, no colour cells to clean, mirrored figures use the sprite's own mirror bit, the patterns are made by the build from the game's graphics, and scenery in front of a figure (0x8B22) is noted too and cut out of the sprites behind it.
- Hooks (as built): 0x8D2D (CD 3C DC) notes a figure; 0x8B22 (C3 CE D2) notes scenery in front; 0xCE75, 0xCCB9 and 0xD1E9 (CD A2 88) restore, copy, commit; hides 0xCC41 (CD E4 DD, a new room) and 0x91E4 (C3 20 95, the fade at the start and end of a game). Only the targets change: three bytes each, no jump into them.
- Pace: 4 to 5 frames a pass with nothing to wait for, so every added T slows the game. The commit's work (list walk, up to 7 figures of 6 tiles, a pattern miss 128 bytes a tile) is done at 28 MHz and paid for by running the 128-line copy (about 80,000 T) at 28 MHz too, padded to its original time less the work done (one window; the shared limiter is read at least once a frame inside it). The note hooks' few T go into the same account. Target 1.00, minimum 0.96.
- Memory: stubs in the alt ROM; the state page at MMU slot 0 and the pattern pages (26-29) at slot 1 while a hook runs, the hooks' own stack in the state page; interrupts are off in play. The room copy 0xDDE4 writes its first 8 lines to address 0 up, so the state page is unmapped before it. Tail: as the plain build, 0x5F8C. The spans the survey calls untouched (0x6ED8-0x77BF, 0x8363-0x888F) lie inside graphics and code of rooms not met: not free. Stack: SP near 0x5CE0 in play, 0x5FEC on the menu, 16 bytes below it used by the handler.
- Chosen: patch.pace-limiter (hook.faster_than_original true: the copy 0xDDF8 LDI runs at 28 MHz inside the hook); patch.display-atomic-switch (hook.updates_visible_image true: one screen, 0xDDF8 LDI writes it). Rejected: optimise.pattern-cache (B1: a pass uploads its own tiles, 6 a figure, into the half of the pattern memory not shown; the copy's time pays for it several times over); patch.scratch-redirect (not needed, the scenery under each figure is saved by the game itself); patch.attribute-shadow (no figure writes a cell).
- Blitter evaluation: CPU: a pass moves 4,096 bytes of screen in blocks of 32 (the game's own LDI rows at 28 MHz, about 9,700 T of 3.5 MHz time), clears nothing, puts back 160 to 200 bytes a figure in blocks of 4 and uploads 128 bytes a tile, 6 tiles a figure, in blocks of 128 (768 bytes a figure; most seen 24 tiles, 3,072 bytes). Below the crossover: the whole pass's hook work fits in the time the copy saves, and the window is padded to it, so a DMA would save nothing the player sees. Calls a pass: figure 1.5 mean, 7 worst (336 T each over the original); front scenery 0.4 mean (377 T); one copy.
- See-through effect: no: the survey's candidate 0xF4A0 is the menu's sliding text; figures in play are masked (0xC1CD AND (HL))
- Player colour: dark white
- Player figure: frame 9224, 71,60-88,99: the only figure in the yard, graphics 0-7 from the record at 0xCEE5, whose place 0xCEEE the keys change
- Figure outline: mask: the game's mask leaves a surround of paper; trimmed to 1 pixel, up, down, left and right only, one fixed colour, dark white
- Colours: the graphics are black lines and dark parts on the cell's paper. Black stays black, as thin as drawn; the light pixels of a body get the figure's colour: Dustin dark white, guards cyan, other walkers yellow, a shot black as drawn. All are colours the original shows. By graphic number alone (table `TYPES` in nexclash/dustin.py).
- Items: things lying in a room are part of the room picture drawn once (0xD98F) and have no colour squares of their own that move; they stay on the ULA. Shots are sprites.
- Paint: `RECOLOUR` (map key = graphics byte), `COLOURS`, `colour_identity`, `recolour`, `scenery_map`; no painting yet.
- NXC options: `No figure outlines`. No `Player in game colour`: the game gives Dustin no colour of his own (black lines on the paper of the cell he stands in).
- Controls: the game's own menu keeps its keys and joystick (0xCD63 IN A,(223)); nothing to add.
- Figure mask: Dustin frame 0 11,12-18,23 body: his chest; the game's own mask (table 0xC22E, second word) clears every pixel of it, and it lies inside his drawn lines
- Figure mask: Dustin frame 0 8,22-16,34 body: his trousers; the game's own mask (table 0xC22E, second word) clears every pixel of it, and it lies inside his drawn lines
- Figure mask: Dustin frame 4 6,20-15,33 body: the seat of his trousers, from behind; the game's own mask (table 0xC22E, second word) clears every pixel of it, and it lies inside his drawn lines
- Figure mask: Dustin frame 5 4,20-14,35 body: the seat of his trousers and a leg, from behind; the game's own mask (table 0xC22E, second word) clears every pixel of it, and it lies inside his drawn lines
- Figure mask: Dustin frame 7 5,10-14,19 body: his chest, from the front; the game's own mask (table 0xC22E, second word) clears every pixel of it, and it lies inside his drawn lines
- Look moment 1: same room (window, cyan side door); Dustin seen from behind against the brick wall, solid dark white with his thin black lines and a 1-pixel outline, the wall shows beside his raised leg; easier to see than in the original, where he mixes with the bricks. He stands about 8 pixels further left than in the original's picture (the keys are held by frame and the build is a little slower in this meter)
- Look moment 2: same room, Dustin alone at the wall in the same pose, solid, nothing left behind on the floor
- Look moment 3: same room, Dustin at the wall and a guard in front on the floor; the guard black with cyan hands, face and shoe and a thin light outline, the floor shows between his legs; both in one colour each; they do not overlap
- Look moment 4: same room, Dustin alone again, the guard gone with no trace of him
- Default 1: met: every figure the plotter draws in play is a sprite, solid inside the game's own mask; whole recording, 9,539 figures (nexclash/dustin.py `figure_check`, `_copy_check`).
- Default 2: met: rooms, doors, things on the floor and the panel stay on the ULA; the copy shows the game's own clean room, 6,648 copies compared byte for byte.
- Default 3: met: sprites are numbered in the order the game draws, later in front, and scenery drawn again in front of a figure is cut out of it; sprite pixels equal to a separate model of that order over the recording and 24 random crowds.
- Default 4: met: one fixed colour per figure type from the table `TYPES`: Dustin dark white, guards cyan, others yellow, a shot black; outline 1 pixel, up, down, left and right, dark white; no colour cell is written.
- Default 5: met: sprites off at each new room (0xCC41) and at the fade before the menu and after the end (0x91E4); the end picture's copy shows only what was drawn for it.
- Design asks: effects, outlines, colour none, unconvertible, items
- Unconvertible: nothing known in play. The message box (open call 0xD1E9) and the outdoor scenes after frame 12000 are not proven yet; what the hooks do not reach stays as the original.
- Pace start: 600-610:0; 680-765:A; 766-1750:P
- Pace keys: Q
- Pace pass: 0xCD12
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-22, pace 0.9852 (simulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 2051 (build frame 2072): 2 open pixel(s) at (157, 72)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1751, (143, 117): look there); h not judged: the gaps of 1 of 2 figure(s), never told from the scenery in the sprite's place and pose (first frame 2051 (build frame 2072) at (142, 68)); 4 moments, pace 0.99 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (the released build, 73f3359f, all 38,044 frames; the verify function by hand, not B3's stamp): 9,539 figures, 2,396 pieces of front scenery, 6,648 copies: registers, memory and the clean room equal at every hook; 4,630,158 sprite pixels equal to an independent model of the draw order; 4,647,432 picture pixels against the original's own screen: every line drawn by the original is there, none is covered or added.
- Visible colour: method: the attribute byte of every cell under a sprite pixel after each copy; 156,540 cells checked; 0 hold a figure colour; the original had 0 (its figures paint no cells: they show in the room's colours).
- Unit cases: 41 graphics both ways round against the original's plotter; 24 random crowds with scenery in front at all four speeds; every hide with 64 sprites shown. 6 of 6 broken builds caught.
- Pace: nothing in the game waits for a frame. In the emulator (JNext, 48K wait states) the build's passes take 1.7% less time than the original's; the toolkit's simulator, which has no wait states, reads them 1.5 to 3% slower. The copy's window (`TGT16`) is set so that both stay inside 0.96 to 1.02; the emulator is the nearer to a real machine.
- Look of the player: his lines stay as thin as drawn, the gaps between his legs and under his arms show the floor. On a white floor he looks exactly as in the original: the dark white body and outline are the floor's own colour, so only his black lines show, no worse and no better. Against walls, doors, the sea, yellow rooms and the jungle he stands out more than in the original.
- Not covered: graphics 33 and 34 (Dustin's other punches) and the 10 that are drawn at most a few times were met only in the unit cases; the see-through menu text stays the game's.

## Open
- The bulk look's item g can take two look-alike rooms for one, and a door's colour in one for a figure's colour square in the other: compare the rooms' pixels too, or leave out a cell the build and the original hold alike. Not fixed; the start keys avoid it here.
- Player colour sheet of line-art figures: fixed in the toolkit after this design; kept here to watch for the next such game.

## Lessons
- [none: survey only, no approach tried] failed: nothing
- [kb lesson.survey-misses-plotters] worked: the two direct screen writers named by the earlier survey are the menu intro scroller (call counts and RR/RL code)
- [local: this game switches its composer by writing over its first bytes; no other game here does it yet] failed: the start snapshot shows a composer at 0xDC3C that play never runs: 0xCCC5 writes a jump to 0xC18E over it. Reading only the snapshot would have put the hook on dead code. Sign: three address loads of the routine's own entry.
- [kb lesson.survey-misses-plotters] failed: A1 looked at frames 1-12,000 and wrote that nothing but 0x8D2D draws in play; the game also draws scenery again in front of figures, first at frame 15,477. Sign missed: 0x8F77 calls a routine right after the figure's draw, with the figure's number. Cost: none, a count of every caller over the whole recording (2.5 minutes) before the hooks were written found it.
- [kb lesson.front-scenery-redrawn-over-figures] worked: each front piece noted with the number of figures drawn before it, its masked shape cut out of their tiles; no second layer needed.
- [kb lesson.original-time-by-running-it] failed: the copy's window padded to its counted 77,368 T ran 3.1% fast in the emulator: the count has no wait states for the 4,096 screen writes. One more build.
- [kb lesson.identical-picture-does-not-prove-speed] process: a window set only by the emulator failed the simulator's 0.96 (0.957); two meters that model different things need one setting inside both limits.
- [deferred Open: reconsider when a toolkit change next opens the bulk look's attribute-square test] failed: the bulk look's item g called two look-alike rooms one room and took a door's cyan for a figure's colour square (two prechecks); the start keys now keep all four moments in one room. The build writes no colour cell.
- [card patch.preserve-r §Contract] process: nothing reads R, so the hooks first left it changed; the divergence check compares it, so every hook gives it back now (one more build).
- [kb lesson.rom-claim-whole-recording] failed: the hooks at 0x386E covered 0x3900-0x391F, which the game's print loop reads as a graphic; the ROM path check named it. Moved to 0x3920.
- [deferred Open: reconsider when another line-art player's colour sheet does not look like its build] failed: A1's player colour sheet drew a black outline round black line art and filled his legs in. The toolkit has fixed it since (the outline is the notes' colour): drawn again on 2026-12-23 it shows his thin lines and open gaps, as the build does.
- [kb lesson.save-under-restored-before-copy] worked: finding that the game saves the scenery under each figure led straight to a finished game with the same loop (Three Weeks in Paradise), whose restore-before-copy trick leaves all game memory unchanged.

## Friction
- reuse: [doc docs/ENGINE_TEMPLATES.md §New engine checklist]: ranarama.py's machine model and patch object, three_weeks' restore-before-copy, hlib_pace, hlib_speed, hlib_r and figoutline.trim used as they are.
- retries: [kb lesson.original-time-by-running-it]: three builds for the pace window; [card patch.preserve-r §Contract]: one more to give R back; [kb lesson.rom-claim-whole-recording]: one move of the alt ROM hooks.
- environment: [tool tools/runner.py]: the quick window ran to the first call of every site (37,904 frames), so B1's step 15 took about 25 minutes.
- hand-rolled: [tool tools/bulkmode.py]: the before and after picture maker over the recording; the bulk look plays its own keys and cannot show later rooms.
- scratch: [none: scripts stay in the run folder]

## Technique use
- patch.pace-limiter: used: the copy at 28 MHz, one padded window
- patch.display-atomic-switch: used: patterns to the hidden half, attributes after the copy
- patch.restore-speed: used
- patch.preserve-r: used

## Lesson use
- lesson.back-buffer-displayed-frame: used, sprites change at the copy, not at the draw
- lesson.back-buffer-copy-and-sprite-commit-timing: used, the attributes are written after the copy

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (play loop, composer switch, save list and pace read; nothing built).
- 2026-12-22 stage 2 (B1: hooks, engine, whole recording identical; front scenery found and added to the design).
- 2026-12-23 stage 3 (B2 pass: whole recording identical in B1, 20,000-frame verify, bulk look a-h; front scenery cut out, R given back).
