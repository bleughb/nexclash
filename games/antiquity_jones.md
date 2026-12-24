# antiquity_jones (128K, Antiquity Jones: platform game by Paul Jenkinson, 2012, 16x16 one-bit XOR figures over tile rooms)

Techniques: `patch.xor-overlay-keep-ula`

## Next session
Version 1.1, 2026-12-24: both builds bring both of the 128K's ROMs; 1.0 reset at the first key on a Next ("The ROMs under it" below); each figure keeps its one colour while a room or the title wipes the old picture ("The wipes" below); Jones is dark white.
Stage: engine built (nexclash/antiquity_jones.py, asm/antiquity_jones_hooks.asm, profile, record, detector, registry row); the full verify runs once and is stamped, PR #536 draft. Next: owner play of antiquity_jones_sprites.nex (JNext or hardware); a recording past the first game (later rooms, pause).
Open: the spawn call site 0x8F96 is never reached by the recording (unit test only); X >= 240 is not reached (the plotter wraps its third column there, sprites do not).

## Identity
The BASIC loader's REM lines read "Antiquity Jones" and "(c) Paul Jenkinson 2012"; the title screen (frame 29672) shows ANTIQUITY JONES and "(c) Paul Jenkinson 2012", and the HUD row shows the same name. The title agrees with the inputs folder.

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at C000, screen 5). PC 0xFFFF in RAM, IM 2, DI, I 0xFE, SP 0x8476 (top word 0x8521, the return into the title loop), border 0. The snapshot was taken at an interrupt entry: 0xFFFF holds JR whose operand is ROM byte 0x0000 (0xF3), so it lands on 0xFFF4 (JP 0x86EE, the game's IM 2 handler in bank 0): start at 0xFFF4. The BASIC loader is still in the snapshot but is not running.
Plain game.nex: WARNING no proven-safe tail place; the printer buffer 0x5B00 is read before written (the 128K ROM's ROM-switch trampolines live there), so it needs keep_printer_buffer and the tail goes elsewhere.

## Is it really 128K? (measured on the whole recording, 29,672 frames)
Yes, but only through ROM paging, AY and the 128K ROM 1, never RAM banks.
- AY: the game writes the AY itself (OUT 0xFFFD / 0xBFFD from 0x8D6E / 0x8D73: 198,758 data writes) and the 128K ROM 1 handler writes it too (0x3888-0x38A2).
- 7FFD writes after the start: 436 pairs, values 0x00 and 0x10 only (ROM 0 / ROM 1), all from the ROM trampoline at 0x5B0E. The bank at C000 is always 0, the screen always 5.
- ROM 1 is the 128K ROM 1: its IM 1 handler (0x0038 -> 0x004A -> CALL 0x386E) is 128K-only code, run on 29,370 interrupts; 302 interrupts are IM 2 (title screen, handler 0x86EE).
- Banks: bank 0 holds code (0xF100-0xF4FF), the IM 2 table and handler; bank 7 has 198 stray bytes; banks 1, 3, 4, 6 are empty and never paged.
So the usual alt-ROM hook area 0x386E-0x3CFE is live 128K ROM 1 code here: no alt-ROM hooks. Hooks go in the free RAM hole 0x63C5-0x8453 (zero in the snapshot, never read, written or run in the recording; banks 5 and 2, never paged).

## What the repo can verify
- Survey, scan, cost, inspect and play_rzx accept this snapshot and recording (128K paging works); the survey covers the whole recording.
- The generic verify.py and nextboot.check are 48K only: the engine brings its own 128K verifier and boot_check, as renegade128 (class M128, RZX-exact frames), fwd128, tid128 and robocop do. The floating bus is not needed (the game polls FRAMES). No shared change is needed.
- z80tonex builds 128K snapshots (banks, 7FFD, AY restore); the tail must end below 0xC000.
- On the Next, ROM 1 is NextZXOS's ROM 3, not the 128K ROM 1: the IM 1 keypad poll and its AY writes are absent. The game does not read the keypad, so this is a hardware difference to list, not a blocker.

## Suitability and coverage
Moving figures: yes. Scope: the one recording (29,673 frames: title, 68 room draws, game over, title). Not covered: later levels or rooms the player did not enter, pause (not reachable in the machine code), the spawn routine (unit-tested only) 0x8F5F (call site 0x8F96 never reached), X >= 240 (the plotter's third column would wrap into the next pixel row; the recording's largest X is 232), a second game after game over.

## Observations (basis; scope: this recording)
- observed: row plotter 0x9592 (LD A,(DE) / AND C / XOR (HL) / LD (HL),A; two data bytes a row, masks C and B only cut the shift edge): a pure XOR straight onto the ULA, 16 rows a figure, no attribute write, no buffer, no scrolling. Three entries: 0x9563 (old fields), 0x9572 (new fields), 0x957A (old and new, rows interleaved by EXX). Callers: the record pass 0x94A9 (sites 0x94EC erase, 0x9506 draw, 0x94F9 pair) and the spawn routine 0x8F5F (0x8F96, unreached).
- observed: 12 figure records of 15 bytes at 0x9885 (+0 type, +1 image, +2 frame, +3 Y, +4 X, +5..+9 the same NEW, +10..+14 state); the pass takes 6 records 30 bytes apart (two groups) and ends each record by copying +5..+9 over +0..+4. 56,716 pair plots, 274 draw-only, 1 erase-only in the whole recording; 1.92 plots a frame. Types 0-7 (images: 0 -> 0-5, 1 -> 7, 2 -> 8 and 9, 3 -> 10, 4 -> 12, 5 -> 13, 6 -> 1 and 14, 7 -> 6 and 11); 54 distinct frames, all used.
- observed: graphics at 0x99BC + frame*128 via the image table 0x999E; all 54 frames x 4 shifts checked: shift k is the shift-0 picture moved 2k pixels right (3,456 rows, 0 differences). So a sprite pattern is the shift-0 32 bytes and the sprite X is X AND 0xFE (X always even in the recording). Y 30-176, rows reach 191: no clipping.
- observed: room change (68 draws): kill all records except type 0 with NO erase (0x97B8), respawn at old Y 200, room redraw 0x912C 9-10 frames with no figure plots (the old figures' ink stands till the redraw covers it), then draw-only plots (174 of 175 first plots). Game start (frame 153) and game over (frame 29496) clear the screen through the ROM CLS.
- observed: pacing = spin on FRAMES at 0x8D00, twice a main-loop pass; idle 62% of the frame (2% of frames have no idle: the room draws). Not HALT, no floating-bus wait.
- observed: attribute area read only by the ROM CLS; pixels read only by the XOR plotters themselves, the ROM CLS, ROM PRINT with OVER and ROM PLOT (game-over wipe). Collision is by record positions. No shadow needed.
- observed: depth: none, a figure is XORed over everything; items (0x8E9D / 0x8EAC via 0x909B), tiles (0x9064), the ENERGY row and text stay on the ULA.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (xor yes, no screen reads, figures in front): every ULA write stays; each figure is a 16x16 sprite on its ink; the plot CALL sites are wrapped (entry: show the new sprite in the spare slot; exit: hide the old one) so the sprite covers the ink from the first plot row to the last.
- Chosen: patch.tail-restore (the tail goes in the free RAM hole; printer buffer kept).
- Rejected: patch.whole-altrom-image (the 0x386E-0x3CFE hook area is the 128K ROM 1's live code, and no hook needs ROM); patch.pace-limiter (frame-locked, 62% idle, hooks add about 1.1% of a frame); patch.xor-shadow, patch.attribute-shadow, patch.ink-rectangle-sprites (no reads, no figure attributes); patch.preserve-r (R is not read).
- DDMA: evaluated per docs/DDMA.md; not used: a plot costs a few sprite attribute writes (about 400 T), the pattern upload is once at start; a blitter has nothing to move.

## Design (decided; one change proven by the verify)
Hooks wrap the plot CALL sites (pair 0x94F9, draw 0x9506, erase 0x94EC, spawn 0x8F96). A figure owns a PAIR of hardware sprites (2q, 2q+1, one live, one spare, parity byte V_PAR[q]); a map V_MAP[record] gives the record's pair. Draw: show the new appearance in the spare, run the plot, hide the live one, flip; pair: the same; erase: run the plot, hide the live one; spawn: show the current appearance, run the plot, flip. Sprite X = (X AND 0xFE) + 32, Y + 32, pattern number = the game's own frame number (54 patterns, ink index 1, the 32 shift-0 bytes), palette offset = the figure type, 0 for images 0-5 (Jones).
CHANGE (found by the verify, 84 of 6,031 pair plots in the first 3,000 frames): the game depth-sorts the 12 records by swapping whole 15-byte records (routine 0x9453 from the bubble sort 0x9419), so a figure moves between records with its current fields and a sprite slot tied to the record index covers the wrong place. The sort swap is hooked (JP at 0x9453, displaced PUSH IX / POP HL): it swaps the two map entries, so the pair follows the figure. 0 failures after.
Hide-all hook: the start clear call 0x8C48 (then JP 0xF105). The room draw call 0x8C6F and the one exit of the machine code to the BASIC program (0x8CF5) have the hooks of "The wipes". Start of the NEX: PC 0xFFF4 (the snapshot's PC 0xFFFF is a JR onto it). Patterns ride in the loader stub bank's upper page and the stub's setup (0xD000) uploads them with the palette (entry 1 of each 16-block) and enables sprites.

Hook time (measured in the verify): about 1,100 T an event, worst 5,627 T (the exit to BASIC, once), 3.1 percent of a 70,908 T frame; the game idles 62 percent of every frame in its frame wait, so the pace is unchanged.

## Clash (a), game over (b), menus (c), colours (d)
(a) The game's figure drawing writes pixels only, never an attribute (verified at every plot: 0 attribute writes), so scenery cells keep their own colours: the clash is the figure's ink taking the cell's ink colour. The ULA stays byte for byte the game's; at every plot every pixel the game's own plotter changes (old and new figure, XOR holes where a figure crosses scenery ink included) is under an opaque sprite pixel, and the sprite pixels in the figure's colour equal the pixels the plotter itself sets on a screen that reads 0. Clash removed, not "clash not removed". What is NOT removed: the game's own XOR artefacts are covered, not erased (a figure overlapping scenery ink shows the sprite's colour, as the card intends); X >= 240 would wrap the plotter's third column into the next pixel row, the sprite does not (not reached, max X 232).
(b) The game-over screen clear is not game code: at frame 29,496 the machine code RETURNS to the BASIC program (its one exit 0x8CF1: LD HL,0x2758 / EXX / LD BC,36769 / RET) and BASIC's CLS runs through the 0x5B00 ROM trampoline. The sprites stand until that CLS has wiped the picture ("The wipes").
(c) The machine code has no pause or menu: the only keys it reads are the title's IM 2 handler (0x86F9), the ENTER row inside the main loop (0x8CC6) and a key-row routine (0x93CC); the title and BASIC screens are outside the machine code (sprites hidden at start and after the exit). Not reachable, not covered.
(d) One fixed colour a figure, from a table in the build: the next section.

## Colours
Palette entry 1 of a block; the game sets no figure colours. Block 0, Jones (images 0-5): dark white, 0xB6 with the ninth bit, the default for a player since 1.1 (bright yellow in 1.0). The others as in 1.0, chosen away from the blue and cyan scenery: 1 birds (image 7) bright red, 2 snakes (8, 9) bright magenta, 3 bubble (10) white, 4 arrows (12) orange, 5 boulders (13) bright green, 6 the idol (14) pink.
The water's surface (type 7, image 6) is scenery drawn as a figure: black holes in the blue paper of its upper cells (attribute 0x48), blue ink in the lower ones (0x41, 0x01). No one colour shows that, so its patterns are empty and the game's own drawing stays (1.0 had pale dots there). The spikes (type 7, image 11) likewise: in all 8 rooms that have them they never change place, white with red tips (0x47, 0x42); 1.0 painted them pale, over the red tips too in some rooms. Jones and the arrows pass in front of them as sprites; the original XORs all figures and has no front or back.
The block is the record's type, except that images 0-5 are always block 0: in the last room (24) the game gives Jones himself type 6 for 40 frames of the recording, and he stood there pink in 1.0.

- Player colour: dark white
- Pace start: 20-29:K
- Pace keys: O, P, Q, A, SPACE
- Pace pass: 0x94A9

## The wipes (1.1, 2026-12-24)
- Fault, on both emulators: at every GAME OVER Jones and the birds white for 8 frames, then right. Not a sampled colour and not a flash of the game's: the hook took all sprites away BEFORE the room draw, and the game never erases the old figures: their ink stands on the ULA until the draw reaches it (9-10 frames, 20 rows from row 3 down). The same at every room change and lost life (68 room draws in the recording) and for 3 frames at the exit to BASIC, until its CLS.
- Room draw: the sprites stand; at the end of each row (0x9159) the sprite clip window closes down to the row's lower edge, so a figure goes row by row as its ink does; after the draw all are hidden and the window opens. A figure's lower part can stand one frame longer than plain's (the row the beam meets half drawn). A few white pixels for one frame in a room draw are the game's own, in the plain build too: a tile's colour is written before its picture.
- Exit to BASIC: the CLS is the ROM's, pixel line by pixel line in all rows at once. The exit hook sets IM 2 with a handler in the RAM hole; at each interrupt it looks at pixel line 6 of the top text line, hides the sprites when it is empty (after 8 interrupts in any case), puts I and IM 1 back and always goes on in the ROM's own routine. The figures stay whole for the frames in which the CLS thins the room out.
- The verify follows the clip window row by row, runs the handler at every interrupt after the exit and holds each figure to one colour over the whole recording. New controls: Jones in the colour of his type, a hide before the room draw, no clip window, no handler.

## The ROMs under it (1.1, 2026-12-24)
- 1.0, seen on JNext with NextZXOS's ROMs, default and plain build: the title shows, the first key resets the machine. Traced: the key ends the machine code's title loop and the game goes back to its BASIC program; the ROM switch at 0x5B00 runs (the 128K's own, in the printer buffer) and selects ROM 0; one frame later the machine runs 0x0000 and starts again. The recording runs 350 addresses of ROM 0. On the 128K they are its BASIC editor; NextZXOS has another program there.
- 1.1: ROM 1 and ROM 0 of the 128K are the build's own alternate ROMs, in both builds (`tailplace.bring_rom128`; the record's `plain_rom` 128). The start-up's register block takes 20 of ROM 1's unused bytes at 0x3CA0. 
- From cold on JNext, both builds: a key, a game played until the energy is gone, GAME OVER, the return to BASIC, the title without figures, a second game.
- Why no check said it: the ROM paths check compared only the 48K BASIC ROM; what ran in ROM 0 was not judged. It is a fault now.

## Lessons
- [kb lesson.start-and-interrupt-on-the-nexts-own-rom: the same fault with the 128K's ROM 0] failed: a 128K game that works from its BASIC program was released on NextZXOS's ROMs and reset at the first key. worked: both of the 128K's ROMs as the build's own
- [local: the old picture's figures] A hide before a wipe shows the game's own figure ink in the cells' colours until the wipe is there: hide with the wipe. The sprite clip window follows a wipe that runs in rows, for all figures at once and without a pattern write.
- [local: a figure under another type] The colour by the record's type gave the player another colour in one room: list type against image over the whole recording and give the player one block by his images.
- [local: 128K ROM 1 owns the usual hook area] A 128K game that keeps ROM 1 selected runs the 128K ROM 1's 0x386E-0x3CFE code from its IM 1 handler, so the alt-ROM hook area is not free there; hooks in a proven-untouched RAM hole avoid it.
- [local: snapshot at an interrupt entry] PC 0xFFFF with a relative jump that reads ROM byte 0 lands on 0xFFF4: start there.
- [local: figures are swapped by a depth sort] Sprite slots keyed by a figure's table index break when the game swaps whole entries: hook the swap and keep an entry-to-pair map; the differential check that every pixel a plot changes is under a sprite found it in the first 3,000 frames.
- [local: game over is a return to BASIC] The screen clear at game over is BASIC's CLS through the ROM trampoline; the hide waits for it from the machine code's one exit.
- [local: a 128K recording starts in BASIC] The rom_paths check cannot model the 128K ROM 0 of the BASIC loader: the engine names UNPACKED_PC (the game's first IM 2 entry) so the observation starts there; a plain build's tail goes in the proven-empty RAM hole, not the ROM trampoline's buffer.
- [local: wrap call sites] One plot routine erases from the pass and draws from the spawn: hook the call sites, not the routine, so each hook knows which it is.

## Friction
- reuse: [none: the survey and the sites tools were enough; three small probe scripts on simrun hooks]
- retries: [local: 1 - the per-record sprite slots failed the first verify (the game depth-sorts whole records); fixed with a record-to-pair map and a swap hook]
- environment: [local: a scratch script named dis.py shadows the stdlib dis module and breaks the skoolkit import; name scratch scripts otherwise]
- hand-rolled: [none: disassembly with the shared disasm helper]
- scratch: [none: probe scripts stay outside the repo]

## Technique use
- patch.xor-overlay-keep-ula: helped: fixed the sprite-over-unchanged-ULA design; the every-changed-pixel-under-a-sprite check found the record-swap flaw

## Lesson use
- lesson.recorder-128k-not-in-toolkit: used: the verifier and boot check are per engine
- lesson.paging-write-hides-hook-code: used: no hook in ROM or in a paged slot

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-13 stage 2 (analysis: 128K answer, design, sites table): usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (engine, hooks, verify, full replay stamped): usage none recorded.
- 2026-12-24 version 1.1 (both of the 128K's ROMs come with both builds; the wipes; Jones dark white).
