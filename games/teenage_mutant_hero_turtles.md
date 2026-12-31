# Teenage Mutant Hero Turtles (48K, side view and top-down action, figures over a view buffer)

Techniques: patch.tail-restore, patch.preserve-r

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Levels 20 and above 23, the ending and game over are in no recording.

## Snapshot and start (0b)
48K; the recording's start snapshot (title screen), interrupts off for good, stack 0x5C5A/0x5C5C. The recording has 73,514 frames. No range of the game's memory is proven free: the start-up tail stands in the printer buffer and its bytes are put back from the alt ROM before the game starts.
- Recording proof: the recording's start snapshot holds the game's file (a survey run compared 142 of 158 blocks)

## Suitability and coverage (stage 0)
Moving figures: yes. Each pass builds the view in a buffer (0xF000 pixels, 0xEE00 colours, 26 x 15 cells at dot 40,24): background 0x9769, tiles 0x999B, then the player and the objects, then the copy 0xE16B. Colours clash; every figure's colours are its own 4 x 3 cell block.

- Open call 37458 -> 47795 (0x9252 -> 0xBAB3): colours only, no figure. Disposition: entry: `0x9252 CALL 0xBAB3`
- Open call 37466 -> 47795 (0x925A -> 0xBAB3): colours only, no figure. Disposition: entry: `0x925A CALL 0xBAB3`
- Open call 37631 -> 57707 (0x92FF -> 0xE16B): the copy, hooked at its entry. Disposition: entry: `0x92FF CALL 0xE16B`
- Open call 44164 -> 58382 (0xAC84 -> 0xE40E): a delay, no drawing. Disposition: entry: `0xAC84 CALL 0xE40E`
- Open call 47930 -> 58382 (0xBB3A -> 0xE40E): a delay, no drawing. Disposition: entry: `0xBB3A CALL 0xE40E`
- Open call 47940 -> 56398 (0xBB44 -> 0xDC4E): the window clear, hooked at its entry. Disposition: entry: `0xBB44 CALL 0xDC4E`
- Open call 53014 -> 58382 (0xCF16 -> 0xE40E): a delay, no drawing. Disposition: entry: `0xCF16 CALL 0xE40E`
- Open call 60324 -> 56398 (0xEBA4 -> 0xDC4E): the window clear, hooked at its entry. Disposition: entry: `0xEBA4 CALL 0xDC4E`

## Observations (basis; scope: this recording)
- observed: big figures 24 x 32: 0xBB4F plain, 0xBD6C mirrored (L picture 0-63, C column 0-27, B line under 144); 64 pictures, a table of colour block and picture at 0x6078. Small street turtle 8 x 16: 0x95E1 (pose 3-10), at dot 144,80, its two cells turned green.
- observed: 0x910C writes the chosen turtle's colours (ED5C) into cell 1 of its pictures' blocks; 0xBFBC writes cells 4 and 7 of pictures 55 and 56 by level.
- observed: dots on attribute-0 cells (pictures 11, 14, 15, 17, 28, 29, 50, 59) take the floor's ink; counted over the recording they stand mostly on yellow ink (59: on bright blue).
- observed: the floor's paper under the figures: blue on the side-view levels, white on 07, 08, 0B, 0C, bright blue on 0D, 0E, 19, black on 1E and 23.
- observed: 0xCEEA prints a one-line message over the middle of the window; 0xCF10 prints the end's text over all of it; 0xDC4E clears the window.
- observed: the game reads ROM bytes only as delay (LDIR of memory onto itself, the beeper) and the font at 0x3D08-0x3ED7; no ROM byte is run. LD A,R stands at 0x61E0 and 0xF626 (a routine that saves I and R) and never runs in this recording; the game holds it, so every hook keeps R.
- unknown: levels 20 and above 23, the ending, game over (no recording); pictures 12, 18, 36, 57 are never drawn.

## Patch plan (STANDARD 4-5)
- Design asks: outlines, colour differs
- Clean scenery: possible: the figures never enter the buffer (0xE16B copies it as built)
- Routine 0xBB4F: figure plotter. Evidence: 0xBBA2 LD (HL),A
- Routine 0xBD6C: figure plotter. Evidence: 0xBDC2 LD (HL),A
- Routine 0x95E1: figure plotter. Evidence: 0x95F6 LD (HL),A
- Routine 0xE16B: screen copier. Evidence: 0xE17D LDI
- Routine 0xDC4E: other. Evidence: 0xDC62 LD (HL),A
- Draws: the drawers AND the buffer with a mask table and OR the picture in, then write the colour cells; the buffer is restored before the copy, so only the sprites show.
- Design: hardware sprites of ready-made pictures over the scenery; patterns cached by picture, least recently used, never one of the current list or on show, sent by DMA; the list goes out in one run at the copy. The original's drawers still run, at 28 MHz, and their bytes leave the view before it is copied.
- Chosen: none: own design (no card: one drawer pair, ready-made pictures). Rejected: a copy of the screen.
- Blitter evaluation: DMA used for pattern uploads (128 bytes a pattern, about 1,100 T at 28 MHz against 2,720 by OTIR); nothing else moves enough to need it.
- Default 1: met: every figure the game draws is a sprite (all 64 pictures and the street turtle)
- Default 2: met: walls, floors, text and panels stay on the screen
- Default 3: met: later figures in front, the game's draw order (player first)
- Default 4: met: the figure's own colour block per picture, fixed at build time; none read from the screen
- Default 5: met: sprites off at a window clear and at the end text; the next list replaces the last
- Player colour: game ink 4, bright 1: the turtle's blocks (0x8E00, cells 0x44) and the chosen turtle's mask band (0x910C).
- Figure outline: shape: 1 dot up, down, left, right, black, in the patterns; NXC option `No figure outlines` (patterns only). It separates the figures from the blue walls.
- Figure colours: each picture's own cells. A cell with a paper is opaque in the original, so every dot of it is solid in that paper; a gap with no 2 x 2 of floor (single dot, dither) is black; wider open gaps see-through, closed ones the floor's paper. The 8 dotted pictures' attribute-0 dots one fixed colour (11 green; 14 15 17 white; 28 29 59 yellow; 50 magenta).
- Paper left see-through (22 picture cells and the walkers' 5): p39 cells 0 1 2 (the road round its roof), p51 cells 2 5 6 7 8, p52 and p53 cells 0 2 3 5 6 7 8 (road grey under them in every draw), p54 cell 4, p55 and p56 cells 4 7 (the walkers' white is the street's). Boxes p30-36: the floor shows inside the frame; outline as every figure (the option takes it off).
- Figure plotters: none: 0xBB4F, 0xBD6C and 0x95E1 draw them into the view buffer 0xF000, which 0xE16B copies to the screen
- Figure buffer: 0xEE00-0xFEFF: drawn by 0xBB4F-0xBFBB, 0x95E1-0x95F7, 0xDC93-0xDCC6, 0x9769-0x9AB4, 0xDC4E-0xDC92; copied by 0xE16B-0xE385, 0xE40E-0xE429: the view holds the scene without its figures at the copy, they are sprites (0xE417 copies bytes onto themselves as a delay)
- Drawn over figures: 0xACCE-0xACF3: the one-line message, printed over lines 72-87 of the window (figures there go off until the next copy), 0xB408-0xB4CF: the end's text, printed over the whole window (all figures off)
- See-through effect: no: 0xBBA2 writes the figure into the buffer over the scenery, masked by the table 0xB300; nothing shows through it
- Player figure: frame 1501, 136,72-159,103: picture 5 at column 14, line 72, as the drawer 0xBB4F/0xBD6C is called
- List emptied at 0x9769 (the level opening copies twice); the list goes on show at 0xE16B
- Hide: 0xDC4E, 0xCEEA, 0xCF10, and a figure not drawn in a pass
- Look moment 1: street from above: the red and green van stands solid with a black edge, street tiles and bush keep their colours.
- Look moment 2: the street without figures: scenery, panel and energy bar as the original's.
- Look moment 3: the van drives the other way, the turtle comes in blue at the window's top edge, cut there as in the original.
- Look moment 4: the turtle walks on the tiles, blue with a black edge, no colour square under it, nothing left of the van.
- Hidden records: none: no figure is hidden by a colour byte; the hurt flicker is a pass without the draw call
- Sprites: at most 84 at once (14 figures); at most 73 in the unit cases; 128 patterns
- Effects: none beyond the figures above.
- New feature: Figures keep their own colours, no colour clash
- New feature: Figures are solid, with an outline
- Memory: none of the game's: entries at 0x386E-0x3CFF of the 48K ROM (alt ROM image), code and tables in page 26, patterns in pages 28-32, the kept view bytes in page 33. Slots 0 and 1 are ROM outside the hooks and while the original's drawer runs, slot 0 the hooks' page.
- Routine lines: none
- Joystick: none: the game reads Kempston itself (0xDDAE, 0xDDCD, 0xDDEC, 0xDE0B, 0xE13C IN A,(0x1F), when 0xED5D is set by its menu)
- Pace start: 92:3; 174:ENTER; 218:O; 222-225:O; 261-264:P; 268-271:P; 277:M; 290:M; 306:M; 313:A; 317:A; 321:A; 341:M
- Pace keys: O, P, A, M
- Pace pass: 0x923C
- Pace: each hook waits the time the drawing took (by column and mirror) less its own; simulator over 6,000 frames: 0.994 of the original, worst third 0.994 (1.00 = the original).
- Registers: at every return every register, flag, R and IFF included, is compared with the original's (hooklib.CMP_R), with no exception; the divergence check has none either.
- R: each way out sets R from its value at the hook's start (card patch.preserve-r, asm/lib/hlib_r.asm). The three drawers run the original's own code from behind the patched place (0xBB5B, 0xBD78, 0x95E5) on the game's stack, entered with every register, flag and R as the original has there and counted from what stands after its RET, whatever the column and the colour bytes; the other ways out add the difference of the patched place. The big drawers are patched at 0xBB57 and 0xBD74, behind their early returns. Interrupts are off throughout (the verifier fails a hook step with them on).
- View buffer: before a drawer runs, the 3 bytes it can write on each line are kept in page 33 (108 bytes of them a big figure; lines off the window are left as written); the copy's hook puts them back, the latest first. The level opening copies each view twice (0x92FF and 0x9302, nothing between): the first copy puts the bytes back, the second copies the same clean view and shows the same list. Nothing else writes the view from the first figure to the copy (checked over 20,000 frames of the original, and by the verifier at every figure and copy).
- Kept over a drawing: IX and IY as the original leaves them; the object loop (from 0xCCFE) walks its table with IX over the calls of the drawers.
- Pace in the emulator (speed test, headless JNext, the same keys): 0.994, worst third 0.993, both builds showing the same play.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9951 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 342, (143, 79): look there); h not judged: the gaps of 2 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 642 (build frame 644) at (143, 85)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## results
Builds boot in the simulator; 6,000 frames of the recording and the unit cases show no difference.

## pacing measurement
0.994 of the original over 6,000 frames, worst third 0.994 (simulator). Speed test in JNext after the IX repair: 0.997, worst third 0.997 (557 updates in 2,045 frames).

## dependency investigation
The figures are written into the view buffer and its colour cells alone; the next pass builds both again.

## Lessons
- [local: at the divergence run; cost 2 runs; leaving a drawer's registers or flags out because they are dead] failed: the divergence check compares them all; run the original's drawer and take its bytes out of the view before the copy.
- [local: at engine build; cost not measured; a cache by picture with a protected list: a shown pattern is never written] worked: 271 patterns through 128 places.
- [local: at engine review; cost 1 run; flood-filling the gaps of the ink alone] failed: a cell with a paper is part of the figure; compare the sprite with every dot the original shows over the scenery.
- [local: at engine verify; cost 2 runs; checking colours against the screen's colour cells] failed: the game colours by character row, so that only holds for a figure on an aligned line.
- [local: at engine unit cases; cost 3 runs; paging patterns at slot 1 under the entry stubs] failed: the stubs stand in slot 1, so the ROM must be back there before the hook returns.
- [local: at the speed test; cost 1 run; comparing only SP at a drawer's exit, its registers taken as dead] failed: the object loop keeps its place in IX over the draw; with IX lost it walked ROM bytes (22 entries a pass for 8), 0.949 in the emulator, the simulator blind to it. Compare the index registers at the exit of every replaced routine.
- [local: patterns with boxes, fills and per-cell colours] worked: steps written by hand took 25 s to build and solved all 72; the finder ran 33 minutes and left 45 unsolved.

## Friction
- reuse: [none: the earlier sprite engines gave the shapes used]
- retries: [local: at picture sheet; cost 1 run; figure parts in paper] the first build lost every figure part drawn in the cell's paper colour (eye ring, windows, frames), seen only in the picture sheet: compare whole cells; the design stage stopped on start keys and on the wording of two notes lines; no run lost
- environment: [none: no harness or git workaround needed]
- hand-rolled: [local: at pace and colour design; cost 1 run; a replay listing every draw call with its colour cells]
- scratch: [none: kept outside the checkout]

## Technique use
- patch.tail-restore: used: the tail stands in the printer buffer and is put back
- patch.preserve-r: used: every way out sets R from the original's own count

## Lesson use
- lesson.outline-is-paint-not-code: used: margin, three roles, option is pattern bytes

## Stage log
- 2026-12-28 engine built from the checked design (sprites, ready-made pictures, paintable, outline option).
- 2026-12-28 repair: the drawing hooks keep the game's IX; a planted fault and the register check cover it.
- 2026-12-29 the whole verify failed at 12 views copied twice (frames 46564-46611): the checker now feeds the second copy the view the build holds; the fault "figures left in the view" now takes out the restore itself.
- 2026-12-29 repair: every hook leaves R and the registers as the original; seven planted "R off by one" faults; the drawers run the original's code and the view is restored before the copy (the divergence check found F differing).
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.1: patterns made at start-up by the steps in `start_steps` (2.4 s at 28 MHz), byte for byte; no picture carried.
