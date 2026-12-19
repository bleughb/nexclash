# Back to Skool (48K, Microsphere 1985, David and Helen Reidy)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`, `patch.whole-altrom-image`

## Next session
Stage: 4 (owner's play test)   State: test copy built 2026-12-01 (Results below)
Inputs: reference-local/back_to_skool: back_to_skool.z80 (4d0b03ff...), bak2skool.rzx (157,034 frames), bts_gameover.rzx
  (22,227 frames, machine-played), the owner's painting (both games' painted sheets, his painted school, REF picture and
  layout), back_to_skool_loading.scr; target TAP 503ca15d...
Branch: add-back-to-skool (from add-skool-daze)    Commit: the branch head    Checks: a --verify run PASSED then; no stamp
  in the record
Pending user answers: his play test; anything in his painting he wants changed (rebuild: README in his test folder)
Start with: the owner's notes from his 1.0 test copy
Read: this file, asm/back_to_skool_hooks.asm, nexclash/back_to_skool.py, asm/back_to_skool_layer.inc (its own copy of the
  Skool layer, as built; Skool Daze's asm/skool_layer.inc has moved on)
Open: the shared layer's update_cell speed (bubbles), pace in quiet updates (Results)
Blocked (2026-12-19): the reference files are in no reference folder and the record carries no stamp, so it is marked
`blocked` and not rebuilt or verified by the checks; clear the flag and run `selftest.py --game back_to_skool --verify
--stamp` once they are.

## Facts (basis: the intake, the census scripts in the run folder, disassembly)
- 48K, IM 1, interrupts on; the main loop (0xF6EA) waits for FRAMES to change (0xF741): one update per frame at most.
- Target: the unflagged TOSEC `[TAP]/Back to Skool (1985)(Microsphere).tap` (503ca15d...): BASIC, `b2s-1` (the
  loading screen + 256 bytes at 0x4000), `b2s-2` (0x6100-0xFFFF). Its loader (0x81B4, code hidden in the screen block)
  moves 0x6100-0x7FFF down to 0x6000 and builds the rest; the intake's "8,322 bytes decoded" was that move. The start
  (the recording's own start, the countdown before the first demo) is on the tape but for 989 bytes of screen and
  system variables, so the .nxc takes the TAP (TAP1) and carries those. The TOSEC .z80 is that TAP loaded and not yet
  run (a BASIC state: registers can't come from it); the TZX's turbo block is scrambled: neither is a target.
- The recording's snapshot says 128K (7FFD 0x10, ROM 1, never paged): back_to_skool.z80 is it rewritten as 48K
  (banks 5, 2, 0 equal). The recording machine's ROM 1 has keypad code at 0x386E-0x3CFF where a 48K ROM has 0xFF.
- Rendering (observed): the composer 0x606C draws every play-area cell: the map's attribute (0x60C6) and tile into
  the scratch 0xE170 (fill 0x60EB-0x60F5), then the objects the scroll column selects (0x60F9: below 80 objects 7-31,
  80-119 0-2 and 10-31, 120 up 0-6 and 15-31), (scratch OR pixels) AND mask, mirrored through 0xB600 for graphic bit 7
  (0x6050), then the scratch to the screen (0x6121). Before the first game 0x60F0 is XOR A and 0x60C6 NOP (no school):
  the start-up code in the screen block (0x53A7) sets them at frame 665.
- Objects: page 0xB7 + k, +0 graphic (bit 7 = mirrored), +1 school column, +2 screen row; frame tiles at page
  0xD7 + 4c + r, byte graphic OR 0x80; tile pixels/masks at G + 2n / G + 2n + 1, G = 0xB7 below graphic 0x50, else 0xC7.
- The view: 0x7FFF = school column at screen column 0. Redraw 0x62A0 (game dirty flags 0x7F00, 84 bytes) at 0x6E24,
  0x6E30, 0xF2C0, 0xF733; scrolls 0x61C2 (view right) / 0x61F8, 8 column steps a call, from 0x6E27, 0x6E33 and the new
  game's scroll-in (0xF6A2: 0x7FFF = 88, 4 calls).
- Other drawing over the school (census of both whole recordings, every PC writing the play area): speech bubbles
  (0x693D cells via 0x6125, text 0x6A7E, tail 0x69D8; position 0x7FF8 = row * 4 + column / 8 of the speaker),
  message boxes 0x6AE4 (3 x 8 cells), the new game's screen clear. Blackboards, doors, shields and the playground's
  changes go through the map and the composer.
- RNG 0x6291: A = FRAMES XOR (pointer 0x7FFD), the pointer + 0x0101 a call: it reads all memory, screen included.
  Over the whole recording each page keeps one 66-byte run it never reads (rngwalk.py). No LD A,R in the game.
- Code in 0x2000-0x3FFF: the game runs none (both recordings; only the recording machine's keypad code at frame 1).

## Decisions
- 2026-12-01 (brief): every object a sprite in the owner's painting (shape and colours from his sheets; the 68
  pictures both games share from Skool Daze's sheet by the mirror-safe key), over his painted school on Layer 2
  following the scroll, the game's own drawing (bubbles, messages, blackboards, doors, shields) over the painting by
  the shared layer's rules. One look: no Enhanced line. With the fix off: the original game with the cheats.
- Palette bank per painted character (15 used), chosen by the graphic, not by the object: a picture keeps his colours
  whoever shows it.

## Design (built)
- 0x60EB (LD HL,0xE170) -> JP h_bg: the background fill at 28 MHz into the scratch and into v_bg, then the game's
  0x60F6. 0x6121 (LD HL,0xE170) -> JP e_fin: v_bg to the screen (the scratch keeps the composed cell), every register
  and F as the original's loop leaves them; the cell is marked for Layer 2 only when its bytes change (attribute
  shadow ATTR_SH).
- CALL 0x62A0 at its 4 sites -> e_ref; the scroll steps' POP BC / DJNZ (0x61E3, 0x6219) -> h_stl / h_str; the new
  game's LD (0x7FFF),A (0xF6A4) -> h_new (32 cut columns, every object hidden); the message box's PUSH DE / LD A,3
  (0x6AE4) -> h_box (its 3 x 8 cells marked).
- Commit (28 MHz, caller's speed kept): object k = sprites 4k..4k+3, mirrored in hardware (the right half's pattern
  at X - 8); a changed graphic copies its four patterns from the frame store into a free set of a 32-set pool (an
  object holds a set only while shown); objects whose record and the view are unchanged are skipped. Then the shared
  l2_commit (the Layer 2 ring follows 0x7FFF), the bubble's cells compared with a copy, and every marked cell through
  update_cell. FLASH's every-cell pass is skipped while no cell flashes.
- Memory: hook page = page 24 at slot 1 (ROM 0x2000-0x29FF kept; state 0x2A00, helpers, the shared layer 0x3000, hooks
  up to 0x3C91); frame table page 25, frames 26-33, REF 34-41, the painted school 42-73 (column major, 6 columns a
  page), Layer 2 74-79. Tails (57 and 79 bytes) at 0x7F00, the dirty flags the new game's init clears before any read. Not
  0x5E95, the run the RNG walk never reads: it is code the game runs (frames 1,975 and 11,178), and the plain tail ran
  past it into bytes the RNG reads at frames 150,775-156,966 (tailcheck.py; the stamp's ROM path check).

## Equivalence
- RNG: it reads object pixels on the screen (the build's ULA has none) and the hook page (state, layer, hooks where
  the recording's ROM 1 had keypad code). Random choices differ; the verifier runs both codes from the original's
  state at each event, so the recording stays in step. The record lists the hook page range as rom_paths_known.
- The verifier carries the build's own ULA between events (the original's screen writes outside events merged in), so
  Layer 2 is checked against what the real build's ULA holds.

## Hardware risk review (PLAYBOOK 6b, 2026-12-01)
- DivMMC automap: every output starts with automap off (finish_outputs). Hook code ends below 0x3D00 (asserted); the
  helpers below 0x3000 are outside the automap addresses.
- Sprites left shown by a previous program: setup hides all 128, transparency 0, clip, both palettes (9-bit), Layer 2
  off until the school is on screen.
- Interrupts inside hooks: the verifier checks IX, IY, I, IFF at every hook instruction and the stack depth; hooks
  never DI. Slots 3-5 are remapped only inside the commit and update_cell; the IM 1 handler uses slots 0 and 2.
- Speed: every hook reads NR 7 and puts it back (four incoming speeds in the unit cases).
- Not covered by a check: the real Next (not played); DMA not used (CPU OTIR for 512-byte uploads).

## Results (2026-12-01)
- Builds (automap off, tails 0x7F00): back_to_skool.nex d157d4fd..., back_to_skool_sprites.nex 928ab6bb...,
  back_to_skool_sprites_loading.nex 15ba66e6... (= the .nxc applied to the TAP).
- Target: the TOSEC TAP 503ca15d...: TAP1 takes 47,866 bytes of the start from it (59 copies), carries 979 bytes in
  8 sites (screen, system variables).
- Replay (whole recordings, the final hook code): bak2skool.rzx 157,034 frames, 130,953 redraws, 201 + 197 scroll
  calls, 3 new games, 151 message boxes, 4,591,532 sprites checked, 2,626 screen checks (1,757,339 cells, 1,764,168
  Layer 2 cells), RNG reads of an object pixel 379 of 4,560 -> IDENTICAL; bts_gameover.rzx 22,227 frames, 17,742
  redraws, 23 + 26 scroll calls, 3 new games, 62 message boxes, 336,220 sprites, 355 screen checks (238,407 cells,
  238,560 Layer 2 cells) -> IDENTICAL; units (the composer under each object, edges, four speeds, the pool, the Layer 2
  marks, a box erased over ring column 31) and 17 of 17 negatives. ROM paths pass on all three builds (the hook page's
  RNG reads listed as known). Stamp: the record's checked/verified (selftest --verify --stamp).
- Pace (JNext headless, probe 0xF6EA, 1,200 updates keyed to updates, against the same build with no sites applied):
  in lockstep with the RNG made deterministic in both (0x629A LD A,L / XOR H): +1.43%, +1.40%, +1.70% (seeds 2-4;
  quiet thirds 0 to +0.4%, busy +2.4 to +2.8%; seed 1 left lockstep at update 138). Unpatched RNG, not in lockstep:
  +1.29%, +1.54%, +1.66% at 1,200 updates, +2.25% and +3.63% at 600. Lockstep model over the whole recordings
  (run-folder pacemodel.py: each recorded update's busy time plus the hooks' extra from the paired event runs, the
  wait for the frame kept): +1.50% (quiet +0.67%, busy +2.82%) and +0.63% (the game-over recording). Hook time about
  1.9 ms an update (6% of the time). The costs left: scroll steps (a painted column and its 21 cells into Layer 2)
  and speech bubbles.
- OverSpec 72e9179 headless from the .nxc's menu (os_shots.py, scenes picked by script from memory reads): the
  boys' school, the playground with the bike, the girls' school, a lesson, a blackboard written on, a door open;
  trainer 6 through the menu (items 0xEB after the game's start) with the fix on, and the fix off through
  nxc.py --original (the menu's fix line did not switch off in OverSpec, as for Skool Daze).
- Cheats (machine-played, cheats.py; the kiss routine run from a recorded state): Never expelled 1,219 lines and no
  expulsion where the same play is expelled at 1,070; No lines and No tellings off 0 lines over 16,500 frames;
  Infinite kisses (kisses stay 20), A kiss clears all lines (250 -> 0); new: Pistol, bombs and keys (items 0xEB).
  Left out: Pause, No noise for lines, the door POKE, the teachers' numbers (games notes in the .nfo).
- The machine-played recording's preview reel (frames 14,200-17,199: the last lines and the expulsion) is in the run
  folder's preview/; its ZXDB id was not found here (Spectrum Computing refuses automated reads).

## Hardware checklist (the owner, KS3)
- From the .nxc menu with nothing changed: the loading picture while patching, the countdown, the demo, his school
  scrolling in from the right with nobody showing over the black part.
- A game (any key in the demo): his figures in front of his school as Eric walks; the school follows each column of
  the scroll with no tear; the panel below stays the original's.
- A lesson: the blackboard writing appears on his board; a speech bubble and its text scroll; a message box
  (hit someone in front of a teacher).
- The boys' school doors opening and closing; a shield hit; the bike taken from the tree.
- Trainer 6 on: the pistol, three stink bombs and both keys from the start; the fix off: the original game.
- Speed against the original on the same Next, especially while scrolling and with a long speech bubble.

## His painting as the build shows it
- Every figure picture from his sheets (shape and colours); graphics 63 and 100 have no pose on either sheet and fall
  back to the game's own shape in black; neither appears in the recordings.
- His school is on Layer 2 as painted (no tile limit, so the 512-block count does not apply). Where the game changes a
  cell the shared layer's rule draws the game's own pixels over it: blackboard writing and the doors in the cell's ink
  and paper over his painting, bubbles, messages and shields in the Spectrum's colours. The bike he painted at the
  tree: once the game takes the bike away, only the pixels the game's own bike had are redrawn (in the grass's
  colour), so the parts of his bike outside the game's bike stay painted.

## Open
- Pace: see Results.

## Lessons
- [local: this game's composer] A register the hooked routine leaves alone on one path is live: the composer keeps
  its mask in C when no object covers the cell; h_bg used C and the event compare at the redraw missed it (the caller
  saves BC); the unit case of the composer alone caught it. demonstrated.
- [kb lesson.composer-last-loop-registers: a second game] The background fill, not the last loop, was the cheap place
  to keep the cell's background: one pass writes both copies at 28 MHz and costs less than the game's own loop.
- [local: the TAP's loader] A loader that only moves code (0x6100 -> 0x6000) looks like an encrypted block when tape
  and memory are compared at the same addresses; TAP1's copies take it at any offset: 989 bytes carried.
- [deferred Open: reconsider when update_cell is optimised for Skool Daze] Speech bubbles cost about 12 cells x
  update_cell's per-pixel drawing every text step.
- [kb lesson.pace-lockstep-fixture: a second game] Skool Daze's deferred pace lesson, reconsidered as its condition
  came true (a second game whose RNG reads the screen): with the RNG made deterministic in both arms (0x629A
  LD A,L / XOR H) the control and the build stayed in lockstep for 1,200 updates, penalty +1.43%; the plain runs swing
  by a percent or two. demonstrated.
- [kb lesson.paged-memory-copy-per-event] bytes(sim.memory) on a 128K-mode replay cost a sixth
  of verify time; the slot join fixed it. demonstrated.
- [local: this game's memory] A run the RNG walk never reads is not free memory: 0x5E95 is code the game runs at
  frame 1,975 of one recording and 11,178 of the other, which only the whole-recording ROM path check showed; memory
  the game clears before its first read (the dirty flags, at the new game's init) took both tails. demonstrated.
- [kb lesson.ldir-row-end-carries-into-high-byte] [tool asm/back_to_skool_layer.inc] The layer's update_cell repainted
  a cell with LDIR, then E - 8 and INC D: in ring column 31 the LDIR carried into D, so each line went two lines down
  and a bubble or box there stayed on Layer 2 after the game erased it. Found late in the recording by the model
  check; fixed in the include (PUSH DE / POP DE); a unit case erases a box over ring column 31. demonstrated.
- [tool nexclash.skool_paint] The shared layer's hot paths (row x MAPW, the bit mask, the column copy) moved to Z80N
  MUL, SETAE and LDI, same output (asm/back_to_skool_layer.inc; Layer 2 model check cell for cell).

## Lesson use
- [none: no shared lesson was read; the lessons above were found in this game]

## Friction
- reuse: [local: run-folder scripts] census.py, writers.py (play-area writers), romuse.py, rngwalk.py, hprof.py
  (T-states per hook routine) answered the design questions; the writer census is what told the Layer 2 coverage.
- retries: [local: my bugs] a helper inserted between a fall-through and its target; CP (DE) (no such Z80
  instruction); a file opened for writing before reading it; a wait loop with pgrep -f (stopped at once); four
  stamp restarts (the plain tail, found by tailcheck.py; the new game's screen model, the shared copy loop and my
  interior check's interrupt case, found by parallel checks of the recording in parts: run those first, then the
  stamp once).
- environment: [none: no git or harness workaround]
- hand-rolled: [local: one-off] the 48K rewrite of the recording's 128K snapshot (to48.py).
- scratch: [none: scripts stay in the run folder; the kept findings are in this file and the engine]

## Technique use
- patch.display-atomic-switch: used: a changed graphic goes into a free pattern set, then the object's sprites switch.
- patch.restore-speed: used: every hook keeps the caller's NR 7 (on the stack or v_spd).
- patch.preserve-r: used: R put back in every hook (measured constants, the verifier compares R).
- patch.whole-altrom-image: used: Sinclair's ROM in slot 0, the hook page at slot 1.

## Stage log
- 2026-12-01, stages 1-3 in one session (brief-driven), about 7 h with four stamp restarts, 0 owner rounds. Test
  copy: the owner's 1.0 test folder (the .nxc 9fd5c93c...).
