# karnov (48K, Karnov: platform action, tile-cell back buffer copied to screen)

Techniques: `patch.ink-rectangle-sprites`, `optimise.pattern-cache`

## Next session
Stage: 1.2 built, short check passed; the whole recording, the speed of this build and pictures on emulators are open.
Version 1.2, 2026-12-30: Karnov in the game's own colours, bright yellow with bright red trousers; every figure with a whole 1-pixel outline, open gaps between limbs, a solid inside; the pictures are made at start-up from the player's own copy. (1.1: plays on a Next, where 1.0 hung.) Scope: the snapshot's level (forest, house, castle wall): later levels load from tape.

## Snapshot and start (0b)
48K, PC 0x87F0 in RAM (game running, not a loader snapshot), IM 1, DI, I 0x3F, SP 0x6E2A, border 0, no inspect warning. Plain game.nex boots in the simulated check (tail at 0x6DCA); the printer buffer 0x5B00-0x5BFF is read before written, so the tail cannot go there and the build needs keep_printer_buffer or another tail address.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixel memory redrawn in 100% of the 100 s analysed, longest still stretch 0 s; the preview shows Karnov (yellow and red) walking and jumping over multi-colour scenery, plus enemies. GATE: CHECK, 3 unreached CALL sites (0x91E4 to 0x91B6, 0x91AB to 0x91AF, 0x929F to 0x92A8). Those plotters draw only the HUD rows (y 0-7 and y 168-191: score, time, inventory icons), so they are text/icon printers: note only. No desync WARNING. Recording is human-made. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: the game builds a frame in a back buffer at 0x6400-0x76FF (4864 bytes touched) and a copier at 0x86D0 (SP set to 0x6400, POP DE / LD (HL),E rows at 0x8783-0x87FF, LDI run at 0x872D) writes it to the screen; this accounts for 6.6M of the pixel writes in the survey.
- observed: the buffer is written by a tile-cell composer at 0xA2A2-0xA2C6 (tile id from a map, pattern table at page 0x77, 19799 runs) and 0xA0C2-0xA19A (stack-pop row blits), plus 0x8A8A-0x8AAE and the 0x8ACD / 0x8B20 pair (82944 writes each).
- observed: 0x91B6 (and 0x91AF, 0x92A8, 0x92B4, 0x933E) write the screen directly in the HUD rows only (121960 bytes for 0x91B6).
- observed: interrupts accepted 1362 in 5001 frames, IM 1 handler reads IY (IY+1, IY+7), never touches slots 1, 3, 5, 6, 7; survey pace "frame-wait".
- observed: 0x8A8A-0x8B20 are NOT figure code: 0x8A8A is a tile writer, 0x8ACD / 0x8B20 are LDIR / LDDR whole-buffer scrolls (0x6500 to 0x6400, 0x1200 bytes; row counter 0x6151) used by the vertical room transition.
- observed: figures are drawn by 0x9F48 (one call per entity record, IY, 0x13 bytes, 48 records from 0x611D down; loop at 0x9EB9 and 0x9EDA). It clips against the scroll position (0x6151 / 0x6176), pops compiled sprite data (SP = frame data) and stores rows into the buffer, with colour-attribute opcodes (ink 1-7, bright 0x40) into an attribute map at 0x61A0+cell. Erase is by recompose: 0xA215 marks cells and the tile composer 0xA29D redraws scenery.
- observed: record fields: IY+1 x, IY+3 y, IY+4 width and IY+5 height in cells, IY+8/9 previous x/y, IY+0A flags (bit0 skip draw, bit5 erase pending, bits7/6 select), IY+0B type, IY+0C frame.
- observed (whole recording): plotted entities per frame: max 16, mean about 4.5; types 0-2 and 6 Karnov-size 5x5 cells, types 8 and 10 one-cell objects (5944 plots, the commonest), 13-17,21,23,24 2x2 cells, larger 4x4 to 6x7 cells (types 29, 33, 35, 37, 38 appear later in the recording).
- observed: nothing but the copier and the whole-buffer scroll LDIRs reads figure pixels back; the attribute map at 0x5520 is read by no logic. The only game-logic map read is the tile map at 0x5B00-0x5D3F (0x996F compares tiles to a solid threshold at 0xC009), which figures never write. Attribute reads in 0x5800 (0x938A, 0x9398, 0x9581) are HUD flash toggles. So this is NOT the attribute-shadow class.
- observed: game data lives in the screen pixel area 0x4440-0x461F and pages 0x44/0x45 (read by 0x83A4 script interpreter); the ULA screen must stay as the game leaves it.
- observed: LD A,R at 0x9BF0 / 0x9C13 (3350 executions) is sound noise only, not gameplay.
- observed: pacing: HALT at 0x8637 area, 2716 interrupts in 10287 frames, game ticks every 3-6 frames (gaps: 3 x1285, 4 x1139, 5 x218, 6 x71), so hook time can be repaid.
- observed: identity from own bytes: text at 0x95E0-0x9640 reads Data East USA 1987 and 1988 Electric Dreams Software; 48K, no 128K paging.
- inferred: a cell-map composer means scenery and figures share the buffer: separating figures needs a scratch redirect so their pixels do not reach the screen copy.
- unknown: peak hardware sprites after splitting figures into 16x16 pieces (estimate 16 entities x up to 9 pieces over 128 in the worst frame: needs the decoder); draw order of overlapping entities.

## Patch plan (STANDARD 4-5)
- Chosen: patch.scratch-redirect (render.target.back_buffer true): the note hook takes a figure instead of the plot into the buffer.
- Chosen: patch.ink-rectangle-sprites (render.paints_figure_attributes true: the figures' own colour cells go with the plot).
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: the copier writes the shown screen; the sprites change at 0x8706 inside it). Chosen: patch.pace-limiter (the plotter's own time waited out).
- Rejected: patch.attribute-shadow: only the hit flash reads the figures' colour map. Rejected: patch.xor-shadow, patch.xor-overlay-keep-ula: a cell composer, no XOR. Rejected: patch.isr-deferral: the interrupt routine is the ROM's.
- Blitter evaluation: CPU at 28 MHz: a pass sends 0.2 pictures of 256 bytes in the mean, and they are sent in time the original spends drawing (docs/DDMA.md).

## Design (1.1; colours and pictures: 1.2 below)
- Hooks: 0x9ED6 (plot loop begins: list cleared), 0x9FB3 (inside the plotter, after the game's own mirror and x clip: the figure's chunks are noted), 0x863B (the frame wait after a plot loop: pictures into pattern slots no sprite on show uses, the sprites' five bytes into a table), 0x8706 (the copier steps to the last third: the table goes to the sprites), 0x82CE (the screen wipe).
- The copier's order: 14 rows of cells, all colour cells, 5 rows. It comes to 0x8706 with A = 0x50 at the same time in every pass, 6 lines before the display and 22 before the play window (13,129 T after the interrupt, 127 passes timed with contention). The table takes 190 T + 28 T a sprite there, 1,120 T at most.
- A figure is keyed by the stream pointer the frame lookup returns, not by type and frame: the game rewrites the entry of type 4 frame 1 (six streams in the recording).
- Colours by figure TYPE (record + 0x0B), a table of 256 bytes at 0x3700 of the hooks' page. Record 0x5DA0 is Karnov (the player's code moves it); over the whole recording he has types 0 to 6 (type 7 lies dead), 2,716 plots of 17 streams, and no other of the 13,219 plots has one of these types or streams.
- Time: the hooks run at 28 MHz; what the plotter would take more (290 T a set cell, 477 a table cell, 93 a skipped one, fitted to 551 whole plots with contention) is waited out per chunk on show, a byte in the figure's entry.
- Routine 0x9F48: figure plotter. Evidence: 0xA03F LD (HL),n of a cell's colour and the row stores up to 0xA19A, all reached from its jump to the stream at 0xA1DB
- Default 1: met: one call (0x9EE5) for all 48 records; every figure of the recording is noted, none falls back to the plotter
- Default 2: met: the hooks write no byte of the display or its colours; the game's copier and its own text code do, as they were
- Default 3: met: sprites are numbered in the order of the plot loop, a later figure in front, as the game paints
- Default 4: met: Karnov by the cells of his own streams, every other figure one colour a type; the verify fails on another
- Default 5: not covered: the owner's rule of 2026-12-23 replaces it: figures stay exactly as long as the original shows them, and go with the wipe at 0x82CE
- Player colour: game ink 6, bright 1: his streams set his colour cells themselves: bright yellow (06, 46) for the body, bright red (42) for the trousers; taken from them when the pictures are made, never from the screen. In every pose the split is at the belt
- Player figure: record 0x5DA0, types 0 to 7
- Figure colours: fixed: Karnov two (above), the others one a type: the colour most of its pixels have in the game's own streams (red fire, green birds, swordsmen and boss, white statue and ostrich rider, yellow discs, ladder, bursts and archer, cyan K and boomerang). A burst (24) is a figure of its own.
- Figure outline: 1 pixel, black, above, below, left and right: the play area's main colour is black. The menu line `No figure outlines` gives the build without it.
- NXC options: `No figure outlines`: only the pictures' pages differ, no place and no time.
- Attribute squares: none: the figures' colour cells are never written.
- Items: sprites, as all records.
- Clean scenery: possible: tiles from a list (0xA29D), the ULA holds the scenery alone
- Sinclair's ROM in slot 0; the page in slot 1 carries the font 0x3D00-0x3FFF whole.
- Pace start: 20-24:P
- Pace keys: P,O
- Pace pass: 0x9ED6

## 1.2 (2026-12-30)
- Picture rule (`figure_picture`, the same in steps in `startup_recipe`): the stream's drawn dots; black beside each of them; what the black encloses is solid. The game's own mask is no longer used: it left black areas under blades, between legs and round items.
- By eye, all 69 pictures enlarged on a patterned floor: 17 pictures have gaps opened (`GAPS`: legs, blade and body, neck and reins, wings, lightning), 4 keep black their drawing does not enclose (`KEPT`: two flasks, the crackle he appears in). Kept solid: the middle of the bursts, the inside of the lizard's wing, the holes of the ladder.
- Own black on dark ground: lines of 1 or 2 pixels inside figures, and flasks and bursts with a light rim: readable as they are, no dark shade.
- Palette: an offset a colour: entry 1 the figure's own, the others alike in all: 2 inside, 3 outline (both black), 4 bright red (trousers), 5 bright cyan and 6 bright white (lightning), 7 to 15 free: 9 entries for painting. No hook writes the palette after the start.
- Room: a figure's chunks begin up to 15 pixels left of and above its cells, two bytes in its entry, where they are fewest: 254 distinct chunks (288 in 1.1), the outline never cut.
- Pictures at start-up: 13.8 KB of steps, 2.0 s before the game starts (aim 1 s, limit 3 s); no picture is in the .nex. startauto.py did not work it out (it stops on a picture with no found read), so the recipe is the engine's own: every address is known from the stream.
- Paint file: outline taken off as data gives the option's pictures; a painted build keeps its recipe.
- New feature: Karnov in his own yellow and red, all figures solid

## Events
- Hide 0x82CE: the original keeps its figures +0 frames (keys to the title and four lost lives): the one wipe every picture goes with (title, new life, new level, tape pages). It is done in six parts; the figures of a third of the display go when half its lines are black. In the original they go line by line in the same frames.
- Hide 0x8706: the original keeps its figures +0 frames (recording): sprites beyond the pass's own go with the copy of the new picture.
- Event lost life, game over: 0x93F3 / 0x93B6 wipe; figures as above. Event title: "Press 1 or 2" with Karnov and K drawn by the game itself (0x941B, straight to the screen): they stay as the original. Event second game: as the first. Event pause: ENTER or SPACE-side keys set 0x6146 to 3: the picture stands, figures stay. Event level end: frame 10,237 of the recording, four wipes.

## Design changes
- 1.1, the moment the sprites change: from the copier's return to a step inside it (0x8706). Why: after the return, whatever stands above line 132 came a frame late. Earlier sign: the copier was timed without contended memory.
- 1.1, what takes figures away: from a flag seen at the frame wait to the wipe routine itself (0x82CE). Why: title and black page never wait there. Earlier sign: neither page is in the recording.
- 1.1, colour: from the picture's size to the record's type. Why: Karnov changed colour with his pose. Earlier sign: colours were judged from single pictures.

## Results (1.2)
- Build b24c46e6. Short check, the recording's first 4,500 frames: IDENTICAL: 1,230 passes, 5,828 figures as 13,603 chunks, 663,924 drawn and 624,669 black pixels, Karnov 1,230 times and always in his own two colours, 30 sprites and 20 pictures a pass at most; no wipe lies in these frames (30 unit cases have it); 8,030 edge cases, 16 of 16 planted faults caught
- Run on this build: the whole recording, no difference; JNext (48 moments beside the plain build) and OverSpec: plays, colours and gaps as designed.
- Speed: 0.9955 of the original's in play (worst third 0.9917); 1.000 over 453 updates that each start from the same state. A free-running pair shows one stretch at 0.85: by then the two runs are in different scenes.
- One torn frame at each scroll step (dots new, colours old) is the original's own: left for a later version.

## Results (1.1)
- Verify, whole recording, the Next's ROM set: IDENTICAL: 10,287 frames, 2,716 passes, 15,935 plots (12,590 figures as 37,798 chunks, 3,345 off the screen), 1,388,947 ink and 1,409,331 black pixels, Karnov 2,716 times and always dark white, 4 wipes, 34 sprites and 26 pictures a pass at most; 13 negative controls caught, one of them a figure in two colours
- Seen frame by frame on JNext and OverSpec beside the plain build (cold start, walk with scrolling, five lost lives, game over, title, second game): figures leave with the picture, none on a black page or the title, all lower-case letters there, Karnov dark white in every pose, the next game starts. One note: in the single frame the wipe takes, a disc of the chain can stand whole where the original has wiped part of it.
- Speed: whole recording on OverSpec against the plain build 1.002, worst 1,000 frames 0.996 (0.942 before), worst 300 0.987; JNext, 1,442 frames with scrolling: 0.9985.
- Divergence check, 500 passes: no byte of the game differs outside the back buffer, its colour map and the plotter's scratch words (0x6137-0x613C, 0x9F46-0x9F47). R differs at every pass: the plotter's fetches hang on the colour map, which is no longer filled, so they cannot be counted back. The game reads R seven times (0x9BBC, 0x9BC3, 0x9BF0, 0x9C13 noise; 0x9D8A, 0x9E01 in the sound code; 0xBDF3 a random number 0 to 9), never as a count.
- Documented exception: R is not restored. What it could change was measured: the one random number (0xBDF3) picks which of ten items drops at two places. About 2,820 reads each on JNext: every item within 2.3 points of the plain build (the K 12.4 % plain, 11.5 % here); 1,120 each on a second emulator: neither stuck.
- Not covered: later levels (they load from tape), a board. The hit flash of a struck figure is dropped (as in 1.0).

## The ROM's interrupt (2026-12-24)
- 1.0, seen on JNext with NextZXOS's ROM: it hangs in the first frames. The frame wait's hook halts with interrupts on while page 24 stands in slot 1; NextZXOS's interrupt routine calls 0x386E (0x004A: CD 6E 38), and the page was empty there. Sinclair's routine calls 0x02BF, so every check on Sinclair's ROM passed.
- 1.1: Sinclair's ROM in slot 0 (alternate ROM image 1), the page stays in slot 1. The game also reads 581 ROM bytes that differ in NextZXOS's.
- A trial build between the two played and failed an independent run: figures stayed on the title and on the black page of a lost life; the title's lower-case letters were gone; Karnov yellow, green or orange by the size of his pose; worst 1,000 frames of the recording 0.942. Cured, below.

## Lessons
- [local: one colour a figure where the game gives two] failed: 1.1 made Karnov dark white by a default rule, though his streams carry their colours. worked: read the colour words of the player's own data first; the split needs no hook
- [local: a check that asked for an outline beside the window] failed: 36 edge cases: a figure wholly beside the window is left by the plotter at once, but its outline would reach one pixel in, and the check wanted that pixel. The build was right. 1.1 never showed it: its outline stopped at the figure's cells. worked: the truth has the plotter's horizontal test too; new cases for every figure just gone and one cell left at the left edge
- [local: planted faults caught by luck] failed: three were missed once the number of pictures changed: the random lists drew another sequence, and the one before the wipe was empty. worked: every length in each eight rounds, never empty before a wipe, and a figure that stands while others change. Warning sign: a fault is caught or not by a number that has nothing to do with it
- [local: this game's mask is a blit box, not the body] failed: a compiled figure's mask is made for a blit, not for a shape: blades, legs and items stood in black patches. worked: the shape from the drawing alone, gaps chosen by eye
- [kb lesson.start-and-interrupt-on-the-nexts-own-rom: a page of the build in slot 1 while the ROM's interrupt runs] failed: the released default build hung on a Next. worked: Sinclair's ROM under the page that stays in slot 1; the ROM paths check with the Next's ROM names the fault, with Sinclair's it cannot
- [kb lesson.survey-frames-are-where-it-stopped: another game met the same stop point] process: the stage-0 notes said 5,001 frames and rec.rzx covers 10,287; the whole-recording survey is the one to use.
- [kb lesson.figure-colour-cells-read-back-as-map: counter-case with provenance probe] worked: checked reader and writer sites of every map before choosing a class; the figure attribute map is read only by the hit-flash routine, so no shadow is needed.
- [local: this game's plotter hides behind a scroll LDIR pair] failed: the stage-1 lead named 0x8A8A, 0x8ACD and 0x8B20 as figure plotters; they are a tile writer and two whole-buffer scroll copies. Find figure code from the entity loop (the IY entries), not from write counts.
- [local: figure data is a POP-driven compiled stream, not bitmaps] failed: assumed figure data is bitmap rows; it is a POP-driven token stream, so a build-time decoder was needed.
- [local: stream decoder proof, 2026-12-13] worked: the decoder was proved by predicting the whole buffer and attribute map after every plot (17,263 plots exact); x = 255 is -1 (signed difference). Predict the whole destination so clipping and op meaning are proved together.
- [local: the attribute map is at 0x61A0, not 0x5520] failed: the analyst put it at 0x5520 and read by nobody; the plotter adds 0x5520 to buffer address >> 3 (an offset, not a base). Warning sign: a constant in a shift-and-add address.
- [local: figures are flipped in RAM] worked: 0x99EB mirrors the stream in RAM when the entity's direction bit differs from the flag byte at stream - 2 (bit 3); one pattern set serves both directions with the sprite X-mirror; the runtime mirror is the RAM flag XOR the build's flag.
- [local: figure pointer table is rewritten at run time] failed: the first engine keyed figures by (type, frame); the first replay showed 4 of 4 failures on type 4 frame 1 because the game points that entry at six streams. A census of the pointers the lookup returns over the recording plus a scan of the snapshot for complete streams fixed it. Warning sign: the same type and frame with different pictures; count distinct returned pointers before choosing the key.
- [kb lesson.sprite-vs-pattern-limit: the same limit met again] worked: 255 distinct chunks against 128 pattern slots was met by the existing content cache (asm/lib/hlib_pcache.asm, keys from hooklib.pcache_key, CPU upload), found at once through the card and the lesson; only the slot choice (round robin skipping this commit's slots) is the engine's own.
- [local: rom reads confine the hook page] worked: ROM reads only in pages 0x00-0x15 and 0x3D-0x3E, so the slot 1 page carries the ROM font bytes. failed: only 0x3D00-0x3EFF, all the recording reads; the title, not in the recording, reads the lower-case letters at 0x3F08 on. Carry the font whole.
- [local: ISR is the ROM IM 1 handler] failed: the usual interrupt hook to hide sprites in menus cannot be used (the handler is in ROM at 0x38); a hook on the frame wait with a seen flag does the job. Warning sign: IM 1 and no handler in RAM.
- [local: tail address proven by read-first scan] worked: over all 10,287 frames 0x9C7B-0x9E26 was never read before written, so the start-up tail goes there; a read-first scan per address, not a guess at free memory.
- [local: composition order and commit time] worked: traced one tick with pc probes: plot loop, frame wait, then the copier one or two frames later; sprites belong after the copier return (1.0: a frame late for whatever stands above line 132).
- [kb lesson.figure-ends-without-its-drawer: title and black page] failed: a "no plot loop since the last wait" flag hid the sprites only at a wait, and the title and the black page of a new life never call it. worked: hook the one routine that wipes the display.
- [local: commit inside a copier that keeps ahead of the beam; lesson.back-buffer-copy-and-sprite-commit-timing holds its six examples already] worked: a copier that keeps ahead of the beam has one moment, just before the window, at which sprites can change with the picture; find it by timing the original with contention, and send the pictures before the wait, into slots nothing on show uses.
- [local: hook sites inside self-modified code] failed on paper: 0x872C looked free, but its second byte is a jump target of the copier's generated run; 0x8706 is not.
- [kb lesson.colour-by-character-not-graphic: colour by the size of the picture] failed: 1.0 chose a figure's colour from the size of the picture, so poses changed it. The type byte is the key; which record is the player comes from the code that moves it.
- [local: a verify that listens at an LDIR] failed: the first whole run reported 24,572 wipes for 4: the block copy comes back to its own address for every byte, and only the recording's end has one. worked: one event a copy (BC one less than at the last visit is the same copy).

## Friction
- retries: [local: the two lessons on checks above] 1.2: 2 counted checks failed, both by the check, not the build
- environment: [none: no environment fault in 1.2]
- hand-rolled: [local: the start-up recipe, since the automatic one did not work it out]
- reuse: [local: the shared content cache library and the Majikazo engine as structure model, both reused as they are]
- retries: [local: the figure pointer table is rewritten by this game at run time] 1 in stage 2: design-change (figures keyed by type and frame, found by the first replay)
- environment: [none: no environment lesson]
- hand-rolled: [local: the slot allocator and the pointer hash are the engine's own; the library has no slot choice]
- scratch: [local: pointer census, tail probe and pass probe scripts kept in the scratch folder]

## Technique use
- patch.ink-rectangle-sprites: helped: figures as colour sprites, one colour per type; here in 16 x 16 chunks
- optimise.pattern-cache: helped: read the card first as the coordinator asked; the shared library did the upload and key check, the engine only chose slots

## Lesson use
- lesson.sprite-vs-pattern-limit: helped: it named the helper at once

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis gate: HARD, decoder needed): about 1.5 h, about 70 tool calls, 1 user round, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (engine, hooks, record, full verify stamped): about 3 h, about 200 tool calls, 0 user rounds, 1 retry (design-change).
- 2026-12-24 the sprite build 1.0 found broken on NextZXOS (it hangs at the start); a trial repair failed an independent run on an emulator.
- 2026-12-24 version 1.1: wipe hook, commit inside the copier, colours by type, body and outline, time given back; about 60 tool calls.
- 2026-12-26 version 1.2 begun: own colours, whole outlines, palette entries for body, inside and outline; stopped after two failed checks.
- 2026-12-30 version 1.2: both faults found in the checks and cured, gaps opened by eye, pictures made at start-up; short check passed.
