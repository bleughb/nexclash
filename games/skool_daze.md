# Skool Daze (48K, Microsphere 1985, David and Helen Reidy)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`, `patch.whole-altrom-image`

## Next session
Stage: 4 (owner's play test of 1.0 with his painting)   State: test copy built 2026-12-01 (Results below)
Inputs: reference-local/skool_daze: skooldaze-start.z80 (d0ab34e2...), skooldaze.rzx (133,033 frames), skool_daze_loading.scr, the owner's painting (record inputs); target TAP 4e86dd02...
Branch: add-skool-daze    Commit: the branch head (record stamped 2026-12-01)    Checks: selftest --verify --stamp PASSED
Pending user answers: the play test; characters behind speech bubbles (Open)
Start with: the owner's notes from his 1.0 test copy; edited paintings: its rebuild script
Read: this file, asm/skool_layer.inc, asm/skool_hooks.inc, nexclash/skool_daze.py, nexclash/skool_paint.py
Open: bubbles in front of characters (copper plan, Open); Back to Skool on the same shared parts
Blocked (2026-12-19): the reference files are in no reference folder, so the record is marked `blocked` and is not rebuilt
or verified by the checks; clear the flag and run `selftest.py --game skool_daze --verify --stamp` once they are.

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
  the owner's colours folder until the owner answers; mask edge black (the game's own edge, not an added outline).
- Hooks keep every register, R and memory but the screen (exact); one exception, the RNG (Equivalence below).
- 2026-12-01 (owner: "go ahead" with his painting): one look. Colour clash fix on = his painted figures over his
  painted school; off = the original. No Enhanced line, no proposal colours left. Figures: each pose's pixels from
  his painted sheet (his added pixels included), mirrored poses mirrored; palettes per character from the painted
  pixels (both sheets), 9-bit, the black mask edge kept. School: his plain picture (_SCHOOL_painted_next.png).
- The game's drawing over the school, one rule per cell against REF (the school as the game draws it, boards blank):
  equal -> his painting; same attribute, other pixels -> his painting with those pixels in the cell's own ink or
  paper (chalk, the original's board colours); another attribute, or a speech-bubble tile (map tile 0xEF-0xFF) ->
  see-through to the ULA, so bubbles, the lines box and flashing shields are the game's own, FLASH by the hardware.
- Bubbles stay under the characters (the sprites are above Layer 2 and the ULA): putting them on top needs the copper
  (Open), not done in 1.0.
- The cast of characters (names Y, no school column yet): the original's composed cells, characters in, no sprites.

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

## Design: the painted look (built 2026-12-01)
- Figures: Painting (skool_daze.py) reads both painted sheets (skool_paint.read_poses: a picture's shape is its
  layout's pixel list, the colours his); frame_store keys every state's frame by frame_key and takes his pose (or the
  game's shape in black and the second colour for a frame no picture covers: none in the recording). Palettes:
  skool_paint.palettes per character, the setup writes them as 9-bit pairs (NR 0x44); bank = the character's kind.
- School (asm/skool_layer.inc, shared): Layer 2 256 x 192 8-bit (banks 36-38, pages 72-77) under the sprites, over
  the ULA (NR 0x15 = 0x01), clipped to rows 0-20 and to the school columns (x1 = v_cut x 8). A ring of 32 map columns:
  map column m at ring column m AND 31, NR 0x16 = (LEFTCOL AND 31) x 8. A scroll step draws the one new column (from
  the store, pages 56-71, 6 columns a page) and measures its cells; any other view change redraws the window.
  Palette: 0 see-through (0xE3, the global transparency, checked unused), 1-41 his colours, 240-255 the Spectrum's.
- update_cell measures a screen cell against REF (pages 52-55, 16 bytes a map cell: 8 lines + attribute, FLASH
  masked) and the map tile, draws it by the rule (Decisions) and keeps an overlay bit (painting or not) and v_attr.
- When cells are measured: the commit after every refresh and scroll step (the ring); hooks on the game's writers
  outside the refresh, each running the original then measuring: the block routine 0x7519 (the lines box, 8 x 3 from
  its attribute address), bubble up 0x734E (3 x 8 around the lip at 0x7F64), bubble down 0x7432 (the same rectangle
  waits for the next refresh, which redraws its pixels), FLASH cleared 0xF70A (every attribute against v_attr),
  FLASH set 0xF76F and the shield toggle 0x6E1F (that attribute), and the mark routine 0x7087 (a map cell for the
  refresh: chalk written or wiped, a lip put back): that cell and the one right of it (a letter of chalk runs into it
  before the game marks it) are watched until a refresh redraws them (their dirty bit, read just before it).
- R: each writer hook sets R back as the original leaves it (verified); e_ref reads R, reads the dirty bits of the
  watched cells, writes R back before the refresh. Speed kept on the stack, 28 MHz inside. Measured cost: Results.
- A future "Painted scenery" menu line: one byte, v_scen (1 = his school; 0 = Layer 2 never on, the game's school
  with his figures); every layer routine checks it.
- Page: layer code 0x2800-0x31xx and hooks 0x386E-0x3Cxx in page 24 (ROM bytes the game never runs: no PC in
  0x2000-0x3FFF over the whole recording).

## Shared with Back to Skool (named, documented in each file's header)
- nexclash/skool_paint.py: painted pose -> 4-bit patterns + 9-bit palette (read_poses, palettes, pose_grid,
  pose_patterns, nine_bit), the school (school_palette, school_columns, layer2_palette, reference_cells, school_image)
  and the rule's expectation for the verifier (layer2_expected).
- asm/skool_layer.inc: the ring, update_cell / update_rect / update_at / attr_scan / l2_pend / watch_add, with the EQUs
  a game supplies. Game-specific: the writer hooks and their addresses (skool_hooks.inc, the profile's "skool"
  writers), the save buffer model, OWNTILE.
- The checker: pilot runs/skool_daze/painting/check_painting.py (reads only).

## Equivalence
- RNG (0x61A1): it reads one byte a call from a pointer walking all memory. The build's screen lacks the character
  pixels, the slot-1 page holds the hooks where the ROM has 0xFF, and the tail and printer buffer differ, so some random
  numbers differ: other choices by the characters, the same game. Measured: 2 of 48 screen reads hit a character pixel
  in 3,000 frames (verify counts the whole recording). Replay treatment: the verifier runs both codes from the
  original's state at each site, so the recording stays in step. Natural play: OverSpec (Results).
- Bubble save buffer 0xEA00 holds the screen under the lines box: the build's has no characters. The verifier traces
  the save (0x74D1) so the patched save holds its own screen, and compares the box's put-back against it.
- Painted look, what the verifier compares after every event: the patched screen (what the hooks left, plus every
  byte the game wrote outside them) against the original's with characters left out; after every refresh and scroll
  step each character's four sprites against his painted pose for the frame at the game's position (every pixel's
  9-bit colour through the sprite palette, clear pixels included); Layer 2 at the game's LEFTCOL against his school
  and the rule for the patched screen (skool_paint.layer2_expected), with the scroll, clip and bank registers; the
  start-up palettes against his colours and the global transparency.
- The RNG walk also reads the hook page (its variables are 0 / their initial bytes in the measurement build) and the
  stack below SP, which the hooks now write deeper: random choices drift sooner than in 1.0 (Results).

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
- Hardware: the one-colour 1.0 ran on the owner's KS3 (2026-12-01, no clash). The painted build (Layer 2, 9-bit
  palettes, the writer hooks) is not played on hardware yet.
- Not covered by a check: raster tearing of a sprite moved mid-frame (the commit is after
  the refresh: a character can be one frame ahead of a cell redrawn under it).

## Results (2026-12-01, 1.0 with the owner's painting)
- Builds (automap off, tail 0x5E58): skool_daze.nex 5a7e3a54... (the original, unchanged), skool_daze_sprites.nex
  07067083..., skool_daze_sprites_loading.nex 3113cc3f... (= the .nxc applied bare to the TAP, byte for byte). Test copy: Skool Daze (1985)(Microsphere).nxc 70c15fecf15aceb777e129ad8347c8c1.
- Replay (whole recording, 133,033 frames): IDENTICAL (selftest --verify --stamp): 107,539 refreshes, 1,560 + 1,576 scroll steps and the writers
  (block 175, bubble up 924, down 46, FLASH cleared 3, set 1, shield 30, mark 918) as events (registers with R,
  memory, the patched screen with characters left out); 3,962,020 sprites = his painted pose at the game's position,
  every pixel's 9-bit colour (0 of a frame he did not paint); 112,846 Layer 2 checks: 73,569,420 cells his painting,
  1,367,993 with the game's pixels (chalk), 884,683 see-through; 3,455,621 screen bytes with a character left out;
  8 bytes the bubble text scrolled over a character, inside see-through cells; lists never full; RNG reads of a
  character pixel 70 of 3,168.
- Units: composer (a character's cell: background, and as composed with no school column) 65 + 65, refresh edges
  186 (four speeds, cut columns 0/5/32, the pool), scroll steps 4, the ring (whole window at seven LEFTCOLs, 12 one-column
  steps, the scroll-in with cut columns 6), each writer from the commit before it to the commit after it at four speeds
  (block, bubble up and down, FLASH cleared and set, shield, mark), the start-up palettes. Negative controls: 13 of 13 caught (the 9 of 1.0, writers not measured, ring one column off,
  see-through drawn as the painting, waiting cells never measured).
- Pace (JNext, lockstep against the control = the same build with no sites; the RNG given the original's bytes):
  classroom +0.11% (100 updates, both seeds), playground -0.49% (100, both seeds), Eric walking right through one
  scroll of the view (eight steps) +1.98% (100 updates, both seeds; the 20 updates holding it +6.39%), walking left
  +0.11% (no scroll before lockstep ended). Lockstep now ends
  after 110-120 updates (1.0: 120-1,260): the hooks' deeper stack is read by the RNG walk (Equivalence). The start
  (the scroll-in) not measured in lockstep (12 updates; it was +3.9% before the first window drew only its school
  column).
- OverSpec 72e9179 headless from the .nxc's menu: the screenshots in the test copy (playtime, chalk by a boy and by
  the teacher, a wiped board, a lesson, speech bubbles, the view scrolling, a shield hit flashing, the lines box).
- 1.0 with the proposal colours (superseded): sprites 6050a1fc..., .nxc ece4039b...; its whole-recording replay
  IDENTICAL with 9 of 9 negatives.
- Hardware: that one-colour build (.nxc ece4039b) on the owner's KS3, 2026-12-01: runs, no colour clash. The owner:
  the plain sprites are not to ship; only the build with his painting will be published.

## Open
- Bubbles over the characters (the original hides a character behind a bubble): the copper can switch the ULA's
  clip window to the bubble's rectangle and the layer order to ULA-on-top for the bubble's lines, with flashing
  shields on those lines then drawn into Layer 2; not built (1.0 shows characters in front, as before).
- The second term after GO UP A YEAR and expulsion: not in the recording (v_cut never returns to 32).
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

- [card patch.layer2-scenery-ring §Use] A painted map on a Layer 2 ring under the sprites keeps the game's own drawing by
  one rule per cell against REF; "another attribute -> see-through" shows bubbles, boxes and FLASH exactly and free.
- [card patch.layer2-scenery-ring §Failure lookup] LDIR into Layer 2 at x 248-255 carries E into D: one ring column striped every other
  line. Found by dumping Layer 2 from OverSpec (scenario answers) and comparing it with the rule cell by cell.
- [card patch.layer2-scenery-ring §Failure lookup] v_l2left = 0xFF ("nothing drawn") + 1 = 0 = LEFTCOL 0 was taken for a step: test the marker
  first. A unit case at each map edge found it; the recording never starts at column 0.
- [card patch.layer2-scenery-ring §Failure lookup] The school used the bubble's attribute (0x38) in 145 cells: a bubble there was
  measured as chalk and its scrolling text left stale. The map's reserved bubble tiles (0xEF-0xFF, unused by the school)
  decide instead.
- [local: verifier model] Once the hooks keep their own screen across events, the model must keep everything the
  patched build holds otherwise: the save buffer (0xEA00) copies the patched screen, so the save is a traced event and
  the box's put-back is compared against it; scroll steps move earlier differences.
- [local: chalk timing] The chalk writer marks one cell but writes the next column's tile too: watching the marked cell
  and its right neighbour until a refresh redraws them (dirty bit) shows chalk exactly when the game shows it.
- [card patch.layer2-scenery-ring §Verification] Bugs the OverSpec picture showed (stripes, stale bubbles) were found in minutes by dumping
  Layer 2 and the ULA through scenario read_memory answers; the verifier then made each a check.

## Lesson use
- [none: no shared lesson was read; the lessons above were found in this game]

## Friction
- reuse: [local: a run-folder script, now the verifier's screen_check] work/model.py (background + characters vs the
  screen at commit points) settled the design in minutes.
- retries: [local: build() direct skips finish_outputs] the first pace run used a build without automap off: no key read.
- hand-rolled: [local: one-off renders] the frame census, the proposal renderer and the OverSpec scenario are run-folder
  scripts.
- environment: [local: JNext key timing] pace's start keys reached the question on one build and not the other in JNext;
  OverSpec took them on both.
- scratch: [none: the kept findings are in the engine (screen_check, sheets) and this file]
- environment: [local: OverSpec scenarios] steering Eric to a shield took a dozen headless runs (keys are read as
  LAST-K events only between his steps; a teacher or a boy in the way changes everything); reads of his buffer after
  each step made it a closed loop. v2/steer.py in the run folder.
- hand-rolled: [local: run folder] writers.py / tilewriters.py / cellwrites.py (who writes the screen, the map, a tile),
  dump_scn.py + l2check.py (Layer 2 from OverSpec against the rule): kept in pilot runs/skool_daze/v2.

## Technique use
- patch.display-atomic-switch: used: a changed character's frame goes into a free set of a 32-set pool, then its sprites
  switch.
- patch.restore-speed: used: the commit at 28 MHz, the caller's NR 7 on the stack.
- patch.preserve-r: used: R put back after the commit and in e_fin; hooklib-style counts checked by the verifier.
- patch.whole-altrom-image: used: Sinclair's ROM in slot 0, the hook page (ROM copy + hooks) at slot 1.
- patch.layer2-scenery-ring: used: written for this game: the painted school, the ring and the rule per cell.

## Stage log
- 2026-12-01, stages 1-3 in one session (brief-driven), ~5 h, ~150 tool calls, 0 owner rounds.
- 2026-12-01, stage 3 again with the owner's painting (his figures, his school on Layer 2, the writers hooked, the
  verifier reworked), ~9 h, ~350 tool calls, 0 owner rounds.
