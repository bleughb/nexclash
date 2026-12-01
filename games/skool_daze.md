# Skool Daze (48K, Microsphere 1985, David and Helen Reidy)

## Next session
Stage: 4 (owner's play test + colour answer)   State: test copy built 2026-12-01 (Results below)
Inputs: reference-local/skool_daze: skooldaze-start.z80 (d0ab34e2...), skooldaze.rzx (133,033 frames), skool_daze_loading.scr; target TAP 4e86dd02...
Branch: add-skool-daze    Commit: see git log    Checks: auto + full replay (Results)    Pending user answers: colours, menu
Start with: the owner's notes from ~/nxc-test/Skool Daze 1.0 test/README.txt
Read: this file, asm/skool_hooks.inc, nexclash/skool_daze.py
Open: Enhanced painting (sheet in ~/nxc-test/Skool Daze colours/); Back to Skool as a second engine on the same parts

## Facts (basis: the intake, the survey, work/model.py over the whole recording, disassembly)
- 48K, IM 1, interrupts on; the main loop waits for FRAMES to change (0x67C2): one update per frame at most.
- Target: the unflagged TOSEC `[TAP]/Skool Daze (1985)(Microsphere).tap` (4e86dd0291cc0114c4e48d9915639b57), a BASIC
  loader and one CODE block 0x5EE0-0xFFFF. The unflagged TOSEC .z80 is the re-release code (intake). The loading screen
  is only on the TZX (its first 6,912 bytes): skool_daze_loading.scr, carried by the patch (the TAP has none).
- Rendering (observed): one composer draws every play-area cell, 0x610B: the background tile (map byte at page D, column
  E; tiles at page 0x80 + 8 x (E AND 0x60) / 32 + line) into the scratch 0x7F01, then each of the 21 characters that
  covers the cell, (scratch OR graphic) AND mask, character 0 first, then the scratch to the screen (loop 0x6177).
- Characters: buffer page 152 + k (+0x60 state, +0x61 y = skool row, +0x62 x = skool column). A frame is 3 x 4 tiles:
  tile id at page 173 + 4 c + r, byte = state (0 = blank); tile graphics at page G + 2n, mask at G + 2n + 1 (G = 201 for
  the teachers, pages 163-166; 185 for everyone else). k: 0-10 little boys, 11 Mr Wacker, 12 Mr Rockitt, 13 Mr Withit,
  14 Mr Creak, 15 Boy Wander, 16 Angelface, 17 Einstein, 18 and 19 the two pellets, 20 Eric.
- Pixel classes: mask 1 + graphic 1 = ink, mask 0 = paper (the cell's paper), mask 1 + graphic 0 = clear. Most figures
  are ink silhouettes with a paper ring (the mask edge) around them and paper details inside (faces, the white coats).
- The view: LEFTCOL 0x7F00 = skool column at screen column 0. Refresh 0x6992 redraws dirty cells (bitmap 0x7F0C); scroll
  steps 0x6000 (view left) and 0x609B (view right) move 21 x 31 cells one column (about 190k T, 2.7 frames each) and draw
  the new column. Eight steps make a scroll.
- Model (work/model.py, every refresh and scroll-step return of the whole recording, 23,005 samples): the screen equals
  background + characters from their buffers, except cells drawn by others: speech bubbles, the start-up question.
  Characters overlap such cells in 69 of 1.6 million cell samples (19 seconds of the 44-minute recording), most of them
  the start-up scroll-in.
- Colour clash (observed, screenshots): characters are black and take each cell's paper: yellow walls, green room,
  white maps, black boards. That is the clash removed.
- Screen readers (survey): the scroll copies, the bubble save 0x74D0 (screen -> 0xEA00, put back by 0x7519), the bubble
  text scroll 0x7DD8, and the RNG 0x61A1: A = FRAMES XOR (pointer 0x7FFE), the pointer walking all 64K by 0x0101 a call.
- R: no LD A,R in code (the one ED 5F, 0xC0A2, is data).

## Decisions
- 2026-12-01 (brief): every character a sprite; scenery, bubbles, panel on the ULA; depth among characters the game's
  (character order); characters in front of speech bubbles (the rare overlap above); colours = the proposal in
  ~/nxc-test/Skool Daze colours/ until the owner answers; mask edge black (the game's own edge, not an added outline).
- Hooks keep every register, R and memory but the screen (exact); one exception, the RNG (Equivalence below).

## Design (built)
- 0x6177 (LD B,8 / LD DE,0x7F01, first 3 bytes) -> JP e_fin: the cell's background tile to the screen; the scratch keeps
  the composed cell; A, B, DE, HL, F and R as the original loop leaves them (43 M1). Caller speed, no stack.
- CALL 0x6992 at 0x6518, 0x67BC, 0x7EDD and JP 0x6992 at 0xB4FC -> e_ref; CALL 0x6000 at 0x64D5 -> e_sr; CALL 0x609B at
  0x64DF -> e_sl: the game's routine at the caller's speed, then the commit at 28 MHz (speed kept on the stack, R put
  back).
- Commit: character k = sprites 4k..4k+3 (2 x 2 of 16 x 16, 4-bit), palette bank = its kind. A changed state copies
  its frame's four patterns from the frame store (Next pages 25-51, mapped at slot 3 for the copy; the IM 1 handler uses
  slots 0 and 2 only) into a free set of a 32-set pool, then the sprites point at it (no upload into a shown pattern).
- Frame store (built with the patch, frame_store): every state of both graphic sets, 410 distinct frames; codes 1 ink,
  2 enclosed paper, 3 the mask edge (paper reached from the box edge), 0 clear.
- Start-up question: v_cut = 32 at boot, one less per view-right step; the clip window starts at column v_cut (the
  start scrolls the school in over the names question). Clip y 0-167: the panel never covered.
- Memory: hook page = page 24 at slot 1 for the whole game (a copy of ROM 0x2000-0x3FFF, hooks + state at 0x386E-0x3B4x);
  alt ROM = Sinclair's (slot 0); keep_printer_buffer (the RNG reads 0x5B4C); tail 0x5DA0.
- Every game address is in docs/profiles/skool_daze.json "skool" (and the asm EQUs); the shared parts are named:
  frame_pixels / frame_patterns / frame_store (12 tiles -> sprite image), asm/skool_hooks.inc commit/spr (placement),
  frame_key / sheets (painting sheet).

## Equivalence
- RNG (0x61A1): it reads one byte a call from a pointer walking all memory. The build's screen lacks the character
  pixels, the slot-1 page holds the hooks where the ROM has 0xFF, and the tail and printer buffer differ, so some random
  numbers differ: other choices by the characters, the same game. Measured: 2 of 48 screen reads hit a character pixel
  in 3,000 frames (verify counts the whole recording). Replay treatment: the verifier runs both codes from the
  original's state at each site, so the recording stays in step. Natural play: OverSpec (Results).
- Bubble save buffer 0xEA00 holds the screen under a bubble: the build's has no characters (put back to the screen
  only). Not compared beyond the hook events.

## Back to Skool (the sequel; its intake 2026-12-01, model-test/back_to_skool/sonnet)
Same design, other code: 32 objects, record fields in another order (+0 graphic with bit 7 = flip, +1 column, +2 row),
frames mirrored at run time through a bit-reverse table, scroll by whole cells. So a second engine on the same parts:
frame_pixels (with a mirror flag), the frame store and pool upload, the commit's placement and the sheet keys carry over;
the sites, the record layout, the mirror and the scroll hooks are new. 68 of its 118 frames are Skool Daze frames byte
for byte; frame_key is canonical over mirroring, so one painting serves both.

## Results
(filled at the end of the round)

## Lessons
- [kb] A cell composer's last loop leaves A = the last byte it wrote: removing figures from the cells by NOPping the
  overlay store changed A after the refresh (5 events in 700 frames); hooking the copy loop instead kept the scratch
  and every register.
- [local] Masked figures are ink silhouettes with a paper ring: "lines black, body coloured" was wrong; three classes
  (ink, enclosed paper, edge) need a flood fill, so the patterns come from a build-time frame store, not the hook.
- [doc docs/NXC_PATCHES.md] A tape whose loading screen is only on another dump of the same release (TZX) and a TAP
  target: carry SCR1 (build_screen nex), as Chase H.Q.
- [deferred: needs a lockstep-free pace mode] pace.py's lockstep and keyed input assume the same random choices; a game
  whose RNG reads the screen cannot be in lockstep.

## Friction
- reuse: [local] work/model.py (background + characters vs the screen at commit points) answered the design question
  in minutes; the same check is the verifier's screen_check.
- retries: [local] the first pace run used a build without automap off (build() direct): the game never read a key.
- hand-rolled: [local] the frame census and the proposal renderer are scripts in the run folder.
- scratch: [none kept as probes]

## Technique use
- patch.display-atomic-switch: the pool of free pattern sets.
- patch.restore-speed, patch.preserve-r: the commit and e_fin.

## Stage log
- 2026-12-01, stages 1-3 in one session (brief-driven), ~5 h, ~150 tool calls, 0 owner rounds.
