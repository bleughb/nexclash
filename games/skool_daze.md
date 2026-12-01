# Skool Daze (48K, Microsphere 1985, David and Helen Reidy)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`, `patch.whole-altrom-image`

## Next session
Stage: 4 (owner's play test + colour answer)   State: test copy built 2026-12-01 (Results below)
Inputs: reference-local/skool_daze: skooldaze-start.z80 (d0ab34e2...), skooldaze.rzx (133,033 frames), skool_daze_loading.scr; target TAP 4e86dd02...
Branch: add-skool-daze    Commit: the branch head (record stamped 2026-12-01)    Checks: selftest --verify --stamp PASSED
Pending user answers: colours per kind, the black mask edge, Enhanced painting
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
  alt ROM = Sinclair's (slot 0); keep_printer_buffer (the RNG reads 0x5B4C); tail 0x5E58: the RNG walks all memory 0x0101 a call, so
  each page has one run it never reached in the recording (work/rngwalk.py: 0x5E51-0x5ECC unread); 0x5DA0 was read
  at frame 132,744 (the full ROM-path check).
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

## Hardware risk review (PLAYBOOK 6b, 2026-12-01)
- DivMMC automap: every output starts with automap off (finish_outputs; boot check from $0A = 0x11 passed).
- Sprites left shown by a previous program: setup hides all 128 and sets transparency 0, clip, palette.
- Interrupts inside hooks: the verifier checks IX, IY, I, IFF at every hook instruction and the stack depth; the
  hooks never DI. MMU slot 3 is remapped only for a 512-byte copy; the IM 1 handler uses slots 0 and 2 (survey isr).
- Speed: the commit at 28 MHz, the caller's NR 7 restored (verified at four incoming speeds); e_fin runs at the
  caller's speed. Hook code ends below 0x3D00.
- Not covered by a check: the real Next (not played); raster tearing of a sprite moved mid-frame (the commit is after
  the refresh: a character can be one frame ahead of a cell redrawn under it).

## Results (2026-12-01)
- Builds (automap off, tail 0x5E58): skool_daze.nex 5a7e3a54..., skool_daze_sprites.nex 6050a1fc...,
  skool_daze_sprites_loading.nex 1dee3124... (= the .nxc applied to the TAP, byte for byte). Test copy: Skool Daze
  (1985)(Microsphere).nxc ece4039b3a9bfe16af9092ab77d65f1b. Pace was measured on the same build with the tail at 0x5DA0
  (09180740) against its control (fe317722): only the tail's place differs.
- Replay (whole recording, 133,033 frames): IDENTICAL: 107,539 refreshes and 1,560 + 1,576 scroll steps as events
  (registers with R, memory, the screen with characters left out), 3,962,020 sprites against the model, 2,213 screen
  checks (1,482,424 cells = background + sprites), 3,210,325 screen bytes with a character left out; units and 9 of 9
  negatives; RNG reads of a character pixel 70 of 3,168. The full ROM-path check then found the tail at 0x5DA0 read by
  the RNG at frame 132,744: moved to 0x5E58 and stamped again (record).
- Quick runs: 3,000 frames IDENTICAL (2,049 refreshes, 112 scroll steps, 51,768 sprites, 216 screen checks of 144,549
  cells, 603 non-composer cells counted); unit cases: composer under a character 68, refresh edges 186 (four speeds,
  cut columns 0/5/32, pool turnover), scroll steps 3; negative controls 9 of 9 caught.
- RNG: 2 of 48 screen reads hit a character pixel in 3,000 frames (Equivalence).
- Pace (JNext, 600 updates keyed to 0x67BF, against the control): quiet third -0.02%, all -8.50% (busy -21.50%), hook
  1.06 ms an update (5.2% of the time, worst second 9.3%); interrupts 50/s both, none held off. Not lockstep (RNG):
  the busy windows hold different events; beeper writes 9,630 control, 9,286 build. The plain .nex never got past the
  names question in JNext (keys); in OverSpec it plays.
- OverSpec (headless, the .nxc and the TAP): menu (Infinite lines, No lines, Colour clash fix), loading picture while
  patching, the names question, play with the view scrolling; the plain build plays too.
- Cheats: Infinite Lines (archive, 0xF9BF/0xF9C1) kept; No lines (new, 0x7737 ADD HL,DE -> NOP: lines 0 -> 0 instead
  of 50, score 150 -> 200 either way) added; Immunity, the four letters and the other dump's No lines left out.
- Sheets: 71 distinct frames (canonical over mirroring) from 253 character/state pairs in the recording.

## Open
- Enhanced colours: the painting sheet is ready (~/nxc-test/Skool Daze colours/).
- Hardware: not played; pace measured in JNext only if the start keys reach play (Results).
- Pace lockstep for a game whose RNG reads the screen (Lessons).

## Lessons
- [kb lesson.composer-last-loop-registers] A cell composer's last loop leaves A = the last byte it wrote: removing
  figures by NOPping the overlay store changed A after the refresh (5 events in 700 frames); hooking the copy loop kept
  the scratch and every register (a unit case of the composer alone then caught C).
- [local: one game's figure style] Masked figures here are ink silhouettes with a paper ring: "lines black, body
  coloured" was wrong; three classes (ink, enclosed paper, edge) need a flood fill, so the patterns come from a frame
  store built with the patch, not from the hook.
- [doc docs/NXC_PATCHES.md §3. The loading screen at ENTER] A TAP target with no screen block, the screen only on the
  release's TZX: the patch carries it (SCR1, build_screen nex).
- [local: this game's RNG] A tail left in RAM is read by an RNG that walks all memory; the walk's step (0x0101) leaves
  one unread run per page, found from the recording. The 3,000-frame check passed, the full one did not.
- [deferred Open: reconsider when a second game's RNG reads the screen] pace.py's lockstep and keyed input assume the same
  random choices; this game's RNG reads screen bytes, so the two runs cannot stay in lockstep.

## Friction
- reuse: [local: a run-folder script, now the verifier's screen_check] work/model.py (background + characters vs the
  screen at commit points) settled the design in minutes.
- retries: [local: build() direct skips finish_outputs] the first pace run used a build without automap off: no key read.
- hand-rolled: [local: one-off renders] the frame census, the proposal renderer and the OverSpec scenario are run-folder
  scripts.
- environment: [local: JNext key timing] pace's start keys reached the question on one build and not the other in JNext;
  OverSpec took them on both.
- scratch: [none: the kept findings are in the engine (screen_check, sheets) and this file]

## Technique use
- patch.display-atomic-switch: used: a changed character's frame goes into a free set of a 32-set pool, then its sprites
  switch.
- patch.restore-speed: used: the commit at 28 MHz, the caller's NR 7 on the stack.
- patch.preserve-r: used: R put back after the commit and in e_fin; hooklib-style counts checked by the verifier.
- patch.whole-altrom-image: used: Sinclair's ROM in slot 0, the hook page (ROM copy + hooks) at slot 1.

## Stage log
- 2026-12-01, stages 1-3 in one session (brief-driven), ~5 h, ~150 tool calls, 0 owner rounds.
