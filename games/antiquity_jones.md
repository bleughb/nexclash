# antiquity_jones (128K, Antiquity Jones: platform game by Paul Jenkinson, 2012, 16x16 one-bit XOR figures over tile rooms)

Techniques: `patch.xor-overlay-keep-ula`, `patch.tail-restore`

## Next session
Stage: 2 analysis done (design decided, sites table docs/sites/antiquity_jones.json committed); the engine, hooks asm, verifier, registry row, detector and record are not written. Inputs: game.z80 (sha256 bd26d48f40c0, MD5 1876f55c), rec.rzx (29,673 frames, whole recording surveyed, embedded snapshot). Start with: build the hooks into the free RAM hole 0x63C5-0x8453 (no alt ROM), start at 0xFFF4, write the 128K verifier (own M128, as renegade128), then `python selftest.py --game antiquity_jones --verify --quick 2000`.
Open: the spawn call site 0x8F96 is never reached by the recording (unit test only); pause and menus other than the title are not shown; X >= 240 is not reached.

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
Moving figures: yes. Scope: the one recording (29,673 frames: title, 68 room draws, game over, title). Not covered: later levels or rooms the player did not enter, pause (none seen), the spawn routine 0x8F5F (call site 0x8F96 never reached), X >= 240 (the plotter's third column would wrap into the next pixel row; the recording's largest X is 232), a second game after game over.

## Observations (basis; scope: this recording)
- observed: row plotter 0x9592 (LD A,(DE) / AND C / XOR (HL) / LD (HL),A; two data bytes a row, masks C and B only cut the shift edge): a pure XOR straight onto the ULA, 16 rows a figure, no attribute write, no buffer, no scrolling. Three entries: 0x9563 (old fields), 0x9572 (new fields), 0x957A (old and new, rows interleaved by EXX). Callers: the record pass 0x94A9 (sites 0x94EC erase, 0x9506 draw, 0x94F9 pair) and the spawn routine 0x8F5F (0x8F96, unreached).
- observed: 12 figure records of 15 bytes at 0x9885 (+0 type, +1 image, +2 frame, +3 Y, +4 X, +5..+9 the same NEW, +10..+14 state); the pass takes 6 records 30 bytes apart (two groups) and ends each record by copying +5..+9 over +0..+4. 56,716 pair plots, 274 draw-only, 1 erase-only in the whole recording; 1.92 plots a frame. Types 0-7 (images: 0 -> 0-5, 1 -> 7, 2 -> 8 and 9, 3 -> 10, 4 -> 12, 5 -> 13, 6 -> 1 and 14, 7 -> 6 and 11); 54 distinct frames, all used.
- observed: graphics at 0x99BC + frame*128 via the image table 0x999E; all 54 frames x 4 shifts checked: shift k is the shift-0 picture moved 2k pixels right (3,456 rows, 0 differences). So a sprite pattern is the shift-0 32 bytes and the sprite X is X AND 0xFE (X always even in the recording). Y 30-176, rows reach 191: no clipping.
- observed: room change (68 draws): kill all records except type 0 with NO erase (0x97B8), respawn at old Y 200, room redraw 0x912C 9-10 frames with no figure plots, then draw-only plots (174 of 175 first plots). Game start (frame 153) and game over (frame 29496) clear the screen through the ROM CLS.
- observed: pacing = spin on FRAMES at 0x8D00, twice a main-loop pass; idle 62% of the frame (2% of frames have no idle: the room draws). Not HALT, no floating-bus wait.
- observed: attribute area read only by the ROM CLS; pixels read only by the XOR plotters themselves, the ROM CLS, ROM PRINT with OVER and ROM PLOT (game-over wipe). Collision is by record positions. No shadow needed.
- observed: depth: none, a figure is XORed over everything; items (0x8E9D / 0x8EAC via 0x909B), tiles (0x9064), the ENERGY row and text stay on the ULA.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (xor yes, no screen reads, figures in front): every ULA write stays; each figure is a 16x16 sprite on its ink; the plot CALL sites are wrapped (entry: show the new sprite in the spare slot; exit: hide the old one) so the sprite covers the ink from the first plot row to the last.
- Chosen: patch.tail-restore (the tail goes in the free RAM hole; printer buffer kept).
- Rejected: patch.whole-altrom-image (the 0x386E-0x3CFE hook area is the 128K ROM 1's live code, and no hook needs ROM); patch.pace-limiter (frame-locked, 62% idle, hooks add about 1.1% of a frame); patch.xor-shadow, patch.attribute-shadow, patch.ink-rectangle-sprites (no reads, no figure attributes); patch.preserve-r (R is not read).
- DDMA: evaluated per docs/DDMA.md; not used: a plot costs a few sprite attribute writes (about 400 T), the pattern upload is once at start; a blitter has nothing to move.

## Design (decided)
Hooks wrap the four plot CALL sites; record r = (IX-0x9885)/15 owns hardware sprites 2r and 2r+1 (one live, one spare): draw: show the new sprite in the spare, run the plot, swap; pair: show the new in the spare, run the plot, hide the old, swap; erase: run the plot, hide; spawn (0x8F96): run the plot, show at the current fields. Hide-all hooks at the room draw (0x8C6F, then JP 0x912C) and at the screen clears, so no sprite stands over a wiped screen. Pattern = 54 frames x 4-bit 16x16 (one ink index); colour by type through the sprite palette offset; sprites over the ULA.

## Colours (proposal; owner default: one colour per figure type, sprites off in menus and pause)
Scenery is blue and cyan on dark blue, so no blue or cyan. Type 0 (images 0-5, the only type kept through room changes: the player, inferred) bright yellow; 1 bright red; 2 bright magenta; 3 white; 4 orange; 5 bright green; 6 pink; 7 white-green. The builder lists the final colours in the PR.

## Lessons
- [local: 128K ROM 1 owns the usual hook area] A 128K game that keeps ROM 1 selected runs the 128K ROM 1's 0x386E-0x3CFE code from its IM 1 handler, so the alt-ROM hook area is not free there; hooks in a proven-untouched RAM hole avoid it.
- [local: snapshot at an interrupt entry] PC 0xFFFF with a relative jump that reads ROM byte 0 lands on 0xFFF4: start there.
- [local: wrap call sites] One plot routine erases from the pass and draws from the spawn: hook the call sites, not the routine, so each hook knows which it is.

## Friction
- reuse: [none: the survey and the sites tools were enough; three small probe scripts on simrun hooks]
- retries: [none: no attempts lost]
- environment: [local: a scratch script named dis.py shadows the stdlib dis module and breaks the skoolkit import; name scratch scripts otherwise]
- hand-rolled: [none: disassembly with the shared disasm helper]
- scratch: [none: probe scripts stay outside the repo]

## Technique use
- patch.xor-overlay-keep-ula: helped: fixed the sprite-over-unchanged-ULA design and the attribute / pixel read check
- patch.tail-restore: no help: not exercised in the analysis

## Lesson use
- lesson.recorder-128k-not-in-toolkit: used: the verifier and boot check are per engine
- lesson.paging-write-hides-hook-code: used: no hook in ROM or in a paged slot

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-13 stage 2 (analysis: 128K answer, design, sites table): usage not found (no Claude Code transcript for this folder: --usage TEXT).
