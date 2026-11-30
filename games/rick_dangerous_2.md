# Rick Dangerous 2 (Micro Style / Core Design, 1990, 128K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.restore-speed`, `patch.iff-safe-read`, `verify.update-locked-pace`

## Next session

Stage: 4 (hardware + colour rounds)   State: 1.0 verified and stamped 2026-11-30; test copy delivered, untested by the owner
Inputs: reference-local/rick_dangerous_2 (the Micro Style TAP = the .nxc target, Side A / B TZX = the original tape,
rick_dangerous_2_start.z80 = the original tape's handover, rick2-1..5.rzx = the RZX archive's five levels, rick2-gates.rzx =
machine-played title to GAME OVER and a second game, rick_dangerous_2-checked.pok)
Branch: add-rick-dangerous-2 (base 7940c27a; this work uncommitted, for the maintainer to commit)
Checks: "Status" below
Pending user answers: the owner's test of ~/nxc-test/Rick Dangerous 2 1.0 test (README.txt there); the figure colours
(a proposal, built in: ~/nxc-test/Rick Dangerous 2 colours)
Start with: the owner's hardware list and colour answers (PALETTE / WALKERS in the module: a data change, then rebuild
and stamp); then colour sheets + recolour for the Enhanced round
Read: this file, docs/records/rick_dangerous_2.json, nexclash/rick_dangerous_2.py (module docstring)
Open: listed under "Open"

## Intake (stage 0)

| Private reference file | Bytes | MD5 | What |
|---|---:|---|---|
| Rick Dangerous 2 (1990)(Micro Style).tap | 157,081 | c17a9e368a24030bd625458d39112910 | the .nxc target: the Micro Style tape as plain blocks (Super Collection) |
| Rick Dangerous 2 (1990)(Micro Style)(Side A).tzx | 48,193 | 3481ff6dbe9c6727ca3e6b89b032ae7b | the original tape, side A ("Origin: Original") |
| Rick Dangerous 2 (1990)(Micro Style)(Side B).tzx | 109,007 | 80cb5c4df33634b75324431d5975b4ed | side B: the five level blocks |
| Rick Dangerous 2 (1990)(Micro Style)(128k).slt | 143,004 | bf75c20841c05e3cdc34524d1d0c0aed | not used |
| Rick Dangerous 2 (1990)(Micro Style).pok | 302 | 8dbcdb38b8cbd9eb318bcd9453b7ef71 | the archive trainers ("Cheats") |
| rick2-1.rzx .. rick2-5.rzx | see the record | | the RZX archive: one per level, 133,191 frames, one session |
| rick_dangerous_2_start.z80 | | 1ea8e2db5aa8d72a98dcc1c4d3a9c2fb | the build's start: SkoolKit tap2sna's 128K load of side A, PC set to the loader's handover (0xFF29 EI; JP 0x7B8F) |
| rick2-gates.rzx | | 146838c9741ad77c287e6da4ce87e1a7 | machine-played from the start: title, keyboard, level 1, six lives lost, GAME OVER, the title, a second game (5,321 frames) |
| rick_dangerous_2-checked.pok | | 2d4bb364849cc900d2ae7654f4905877 | the trainers of the .nxc, original bytes checked |

- Release: the original is the Micro Style tape (ZXDB 4137; Erbe, Kixx and MCM re-released it). Its loader (256 bytes at
  0xFF00, decrypted with IYh) reads each byte's bits from the other end, so the TZX's data bytes are the memory bytes
  bit-reversed. The TAP holds the same blocks as they land in memory, for the ROM loader, so it is the target: BASIC
  RICK-II, the loader, the loading screen (6,912 bytes), the main block (40,702 bytes at 0x6000-0xFEFD), the five level
  blocks (21,760 bytes each at 0xA800-0xFCFF). The TAP is not a byte-for-byte copy: its main block calls ROM LD-BYTES at
  0x8479 (13 bytes), its level 2 differs at 0xE2AE-0xE2B5 (8 bytes of one figure's graphics) and its level 5 at
  0xF7F0-0xFAE5 (64 bytes of tables, each 17 or 24 lower). The recordings match the TZX in both levels (21,760 of
  21,760 bytes), so the build carries the original's level bytes: the .nxc takes the levels from the TAP and those 72
  bytes as its own (SIT1).
- The recordings were made on a hacked copy: a trainer BASIC ("Pedro Jose Rodriguez-90", its cheats answered no) and
  another level loader at 0x846A-0x8510 (disk or headered tape blocks through the ROM). The game's code is otherwise the
  original's (rick2-1's start against the original after 300 frames: only that loader, the trainer's unused bytes at
  0xFF21-0xFFFE and game state differ).
- Every recording replays in step to its end (C replay: 26,685, 24,380, 11,739, 20,126, 26,258 frames; no desync). The
  five are one session: each ends inside the load of the next level and the next starts at STOP TAPE AND PRESS FIRE
  (end n against start n + 1: only the input byte 0x7253 and that loader's header buffer differ). rick2-5 ends at the
  ending text.
- Survey (survey-full/rick2-N, the run folder): 128K, IM 2 (handler 0xFEFE), interrupts on; coverage gate OK in all
  five; an unknown engine (Rick Dangerous's renderer, below).
- Multiload: yes. 0x7CC5 compares the level wanted (0x7EF1) with the level block in memory (0xC20C); a different one is
  loaded by 0x840C: screen clear, START TAPE ON SIDE TWO, the load (custom loader 0x8479, 21,760 bytes at 0xA800), the
  block's number checked (a wrong one: load the next), STOP TAPE AND PRESS FIRE, a wait for fire. The main block holds
  level 1, so a game from level 1 loads nothing; a level end loads the next.
- Loading screen: the TAP's 6,912-byte block (offset 642): the .nxc shows it from the player's own file (build_screen).
- Plain conversion: rick_dangerous_2.nex from the start; boots to the loading screen, then the title (boot check OK).
- No high-score table: the game has no name entry or score table (no such text or routine); after GAME OVER it returns
  to the title.
- The game never reads R (no LD A,R in the main block, the levels or bank 6) and never reads the screen.

## Engine

- Main loop 0x7D2D: input, 0x865D object logic, 0x85FA the figure walk, 0x7A53 a wait for 2 interrupts since the last
  update, 0x76D4 the copier; room changes 0x78A5 (down) and 0x7905 (up). Interrupt handler 0xFEFE: a frame counter
  (0x7A60), music (bank 6), input.
- Rick Dangerous's renderer at other addresses (1,487 bytes of code in runs of 10 or more shared with Rick Dangerous;
  the masked draw and the copier almost unchanged): tile map 0x6B00 (screen 0x6C00-0x6EFF), dirty map = tile - 0x500
  (screen 0x6700-0x69FF; 0 clean, 1 restore from the tile, 2 or more a composite), tile flags 0xA800 + tile (bit 7:
  foreground), tile graphics 0xA900, tile attributes 0xB100, composite cells 0x5DF0 + 8 x index (counter 0x77B0, 2 at
  each update).
- 0x85FA walks 0x9BB4, Rick 0x9BAB, 0x9BBD (shot and bomb), four 23-byte records from 0x7C20, six 24-byte records from
  0x7B8F; 0x7329 each (+1 x, +2/3 y, +4/5 graphics, +6 bit 7 mirrored). A figure gets 3 or 4 columns x 3 or 4 rows of
  composite cells (cell preparation 0x7755); the draw is aligned 0x7442 or shifted 0x75DC (by x AND 7), through IY,
  graphics read with SP under DI. Graphics: 128-byte slots from 0xC26D in the level block, the first row and the row
  count then 6 bytes a row; slots 0-26 are the same in every level (Rick 0-16, his shot 17, the bomb 18-19, the blast
  20-24, objects 25-26).
- Copier 0x76D4: rows 1-23 (row 0 is the HUD, never copied); every composite copied and marked 1, every 1 restored.
- Room change: the walk, 0x786B marks cells 2, 6 and 8 rows on as 1, three passes of 0x77B1 show the dirty and tile maps
  moved 2, 6 then 8 rows (DE, HL), the camera moves 8 rows, the objects 64 pixels, the walk and 0x76D4 again. 0x77B1
  rewrites a cell only when it holds a composite or its tile changes: the original leaves earlier pictures' figure
  pixels in the cells it does not rewrite (seen by the verify, below).
- Life lost: 0x8A2D (lives 0x8B3B); GAME OVER 0x7E1E: music, the dirty map cleared (0x7E2C CALL 0x8985), a box drawn
  over the play area, the last figures left frozen in the ULA around it, a wait, the title.
- Death routine 0x93D0 (dying flag 0x9B9C): from enemies 0x8C67, moving objects 0xA475, bomb blasts 0x93B4 and three
  deadly-tile tests 0x9668, 0x96A6, 0x9988.
- Colour clash: figures have no colour of their own; each cell shows the scenery's ink (census below).

## Decisions (the owner's standing decisions, applied)

- Every figure the walk draws is a hardware sprite: Rick, enemies, shots, the bomb, blasts, traps, lifts and objects.
  Scenery, HUD and text stay on the ULA.
- Colour: every figure kind its own colour (the 2026-11-29 rule): a table by level and graphics slot (nexclash/
  rick_dangerous_2.py COLOURS: PALETTE, WALKERS). A PROPOSAL, built in: Rick khaki, his shot yellow, the bomb red, blasts
  orange, the objects of every level cyan, each level's walkers and objects a colour of their own ("Figure colours").
  Black lines: the mask's cleared pixels are opaque black. No outline.
- Depth: the game's own rule, cell by cell: the sprite pixels in a cell the copier does not show (a foreground tile, row
  0) are cleared; later objects over earlier ones (sprite 51 on top).
- Multiload: the five level blocks in banks 16-22 (from the tape); the level loader's CALL serves the level from memory
  with no tape messages and no wait for fire (the 2026-11-29 rule).
- GAME OVER: every figure hidden while the box is up (default 5; Rick Dangerous's choice). The original leaves the last
  figures frozen around the box.
- Timing: the game's own code keeps running with its own T-states; DivMMC automap off, 128 sprites cleared at the start.
  Trainers off by default.
- Enhanced colours: a later round (no colour sheet or recolour yet: open).

## Design (asm/rick_dangerous_2_hooks.asm, nexclash/rick_dangerous_2.py)

- The seven stores of the masked draw, LD (IY+d),A (0x77 at 0x749B, 0x74A3, 0x74AB, 0x76AD, 0x76B6, 0x76BE, 0x76C6),
  become LD A,(IY+d): the same T-states and contended accesses, nothing written; the composites keep the scenery.
- 0x7443 / 0x75DD (the draw's LD (nn),SP after its DI) -> JP e_al / e_sh: record only: the object (index by the walk's
  order: 0x9BB4 0, 0x9BAB 1, 0x9BBD 2, 0x7C20 list 3-6, 0x7B8F list 7-12), place, graphics, mirror, the level block's
  number (0xC20C) and which cells got a composite (dirty entry = its index); with interrupts on (the game's DI guards
  the SP borrowing after the hook, and the draw ends with EI).
- 0x7D82 (LD A,(0x7A76), the main loop right after the walk) -> JP e_pr: each record derived: the cells the copier will
  show (row 0 and off-screen cells clipped too), the colour (the table by level and graphics slot), a check cell, and
  the 32 x 32 4-bit image: built from the graphics (first row and count from the slot's header; rows of no shown
  cell left blank, mixed rows masked by per-cell-row keep-masks) into the pattern half its sprites do not show,
  unless that half holds the same key (graphics, mirror, clipping, level). A record whose inputs and window equal its
  last derive's is kept as it is. This runs before the game's wait for its interrupts, which absorbs it.
- 0x76D4 (LD A,0xFF; LD (0x6A00),A) -> JP e_cp: any record not yet derived is derived, then the commit: a figure whose
  check cell still holds its index or a later one is shown as four 16 x 16 sprites (object i = sprites 4i..4i+3);
  sprites are written only for a figure derived since the last commit or changing visibility; the records dropped.
  With nothing to show and nothing on show it writes nothing (the title calls the copier every frame).
- 0x77B1 (EXX; LD DE,0x4020) -> JP e_rd: a room pass: the shift = (DE - 0x6720) / 32 rows; each record derived again
  for that window, shown 8 x shift pixels up; records kept.
- 0x7A61 (LD HL,0x4000; menus, level text, the ending) -> JP e_cl, and 0x7E2C (CALL 0x8985, GAME OVER) -> CALL e_go:
  every figure hidden, records dropped.
- 0x7CD8 (CALL 0x840C) -> CALL e_lv: every figure hidden, the screen cleared as 0x840C's 0x7A61 does, level (0x7EF1)
  copied to 0xA800 from pages 32-45 (85 chunks of 256 bytes through MMU slot 0), straight back to 0x7CDB.
- Interrupts: the game paces itself by counting interrupts (0x7A53) and holds them off 16% of the time; the copier,
  prepare and room-pass hooks restore the caller's interrupts for their work (iffon); the clear, game over and level
  hooks keep them off (short or rare).
- DMA / DDMA (docs/DDMA.md): evaluated, not used: 336 bytes a new image by OTIR, the level copy (21,760 bytes, about
  16 ms once a level) by LDIR at 28 MHz; the pace gate passed with CPU uploads; a DMA upload is open.
- Memory: code and the colour table in alt ROM images 0 and 1 from 0x2800 (to 0x34AD; tables 0x2000-0x27FF); state,
  stack, the pattern buffer and the kept derives in Next page 26 at MMU slot 2 while a hook runs (the handler never
  touches slot 2; the graphics at 0xC26D-0xE3ED stay in slots 6 / 7); the caller's CPU speed kept. Start-up tail at
  0x5D20 (0x5B00-0x5DFF never touched); printer buffer kept.

## Verification (verify)

Lockstep replay: the original and the patched machine replay each recording side by side up to the level loader's CALL
(the rest is the tape load). The patched machine does not count the hooks' fetches, so interrupts land at the same
game instruction. At each frame end: every register but R and T, and all RAM but the screen bitmap and the composite
cells. At each copier return and every second frame end with no copy (outside a copy or the clear): the original's
screen bitmap against the patched ULA under the sprites, every figure the copier shows on the screen in its model
colour, nothing else shown; no draw store may write. Allowed, each counted, with its reason: stack bytes below SP; A / F
at a frame end inside the walk or a copy (a composite byte, dead); a pair site split by a frame end; the GAME OVER box's
frozen figures (inside the last shown figures' boxes, after 0x7E2C); figure pixels in a screen byte the current copy did
not write (the verifier stamps every original screen write with its copy: a figure the picture shows is always written
by its copy; the room passes leave earlier pictures' pixels); a figure's column past the right edge, which the original
puts on the next row's left edge (the build: off screen).
The level loads without the tape (notape_check): from level n's recording at the loader's CALL the patched machine runs
CALL e_lv; the original replays level n + 1's recording to the player's fire (0x7CDB); RAM compared.

## Cheats

The archive .pok's addresses hold what it names (its original-value fields are 0 or the new value: corrected in
rick_dangerous_2-checked.pok). Checked in the unconverted game from level 1's start (the gates recording, frame 1,180),
cheatplay*.py in the run folder:

| Trainer | Code (archive address) | Check in play |
|---|---|---|
| Infinite lives | 0x8A30 DEC A -> NOP before LD (0x8B3B),A (35376) | holding right + up 3,000 frames: 10 deaths, lives stay 6 (without: 6 deaths, GAME OVER at 1,744) |
| Infinite ammo | 0x86ED, 0x959F DEC A -> NOP before LD (0x8B3C),A (34541, 38303) | fire + up 1,200 frames: 6 stays 6 (without: 5) |
| Infinite bombs | 0x870E, 0x9B41 DEC A -> NOP before LD (0x8B3D),A (34574, 39745) | fire + down every 60 frames: 6 stays 6 (without: 5) |
| 255 ammo and bombs | 0x7CF3: the level start's LD A,6 -> 255 (31987) | a new game: 255 and 255 (each life restart sets 6 again: 0x8A3F) |
| Immune to enemies | 0x8C67 CALL 0x93D0 -> LD A,(nn) (35943) | with the other three immunities on: the walk's enemy deaths stop |
| Immune to moving objects | 0xA475 CALL C,0x93D0 -> LD A,(nn) (42101) | the same for moving objects |
| Immune to bomb blasts | 0x93B4 JP C,0x93D0 -> LD A,(nn) (37812) | fire + down every 60 frames, 1,500 frames: 6 deaths and GAME OVER without, 0 with it (enemy and moving-object immunities alone: 6) |
| Immunity (new) | 0x93D0 LD A,(0x9B9C) -> RET: the death routine returns at once | the walk: 0 deaths (each archive immunity alone: 6 deaths, GAME OVER); covers the three deadly-tile deaths no archive POKE covers |

All 256 combinations: each ran 3,000 frames from level 1's start with fire and moves in the unconverted game and kept
running its main loop; applied from the .nxc each differs from the bare build only in its trainer bytes (0 to 10).
Dropped: Lives = 255 (31937: 0x7CC1 LD A,6 -> 255): the level start adds a life up to six (0x7CE6), so 255 wraps to 0
lives at the first level start (seen in play: lives 0); Infinite lives covers it.

## Figure colours

A proposal, built in (PALETTE, WALKERS in the module): Rick khaki, his shot yellow, the bomb red, blasts orange, the
objects every level has cyan, each level's walkers and objects a colour of their own. The original's inks per kind
(census of six recordings) beside each: ~/nxc-test/Rick Dangerous 2 colours. Kinds come from the game's own lists.

## Status

Rick Dangerous 2 1.0, built 2026-11-30: plain ec9e41fd3bc47d8adb62816261acdf76, sprites 7f70ced103b2c4a7a6f91e962bfcc451
(both after automap off; verified and stamped). Release `Rick Dangerous 2.nxc` (30,989 bytes, MD5
6996a7fcc9bd0677e2f855c444cc1710) against the Micro Style TAP, trainers off by default; test copy in ~/nxc-test/Rick
Dangerous 2 1.0 test (README.txt); colour proposal in ~/nxc-test/Rick Dangerous 2 colours. OverSpec attract reel
~/.local/share/overspec/previews/4137.rzx (the gates recording from frame 1,170, 2,000 frames; not yet looked at).

| Check | Result |
|---|---|
| Boot (Next model, with and without NEXLOAD) | plain and sprites: registers, banks, RAM, MMU, paging, $8C, alt images, level banks: OK |
| Lockstep replay, six recordings | 113,127 frames IDENTICAL (rick2-1..4 to their tape loads, rick2-5 to the ending, the gates recording): 172,474 draws (81,885 clipped), 40,633 copies + 639 room passes, 240,302 figures shown, 64,697,359 sprite pixels and 31,412,510 ULA pixels under sprites against the original; no draw store wrote. Allowed (counted): stack bytes below SP, A / F mid-routine, one pair site split by a frame end, 70 hook pushes below the entry SP; the original's own pixels the build does not show: 80,523 earlier pictures' figure pixels no copy rewrote (room passes), 77,584 frozen around the GAME OVER box, 26 of a column wrapped to the left edge |
| No tape (level n's end against level n + 1's start) | 4 of 4 PASS: the served block equals the tape's; RAM equal but the input byte, the 140 bytes of the tape message, dead stack and the recordings' own loader workspace |
| Unit cases | every site at the four CPU speeds (76), the dirty-map reset (3), the screen clear after shown figures (3, 8 sprites), the level server for each level at two speeds (10, 40 sprites): PASS |
| Negative controls | 11 of 11 detected (draw stores kept, commit silent, no clipping, mirror ignored, one colour, cache never misses, speed not given back, room pass not followed, row 0 not clipped; screen clear and level server by unit cases) |
| JNext pace (600 updates, lockstep, keyboard play, control: the build with no sites) | +1.89% all, +1.67% quiet third, +1.46% busy third, worst window +20.4% (u81-100); interrupts taken 43.56 / 44.15 a second; interrupts off 15.8% both; longest interrupt gap 60.8 ms (original 81.0); hooks 2.97 ms an update |
| JNext soak, 15 min | no freeze, loop or crash |
| JNext flicker, frames 2100-2399 | no out-of-step picture, vanished figure or transient |
| .nxc | bare apply to the TAP = the sprite build (49,456 start bytes from the tape, 552 carried; levels from the TAP, its 72 differing bytes carried); 256 trainer combinations differ only at their bytes |

## Open

- The owner's figure colours (the proposal is built in) and colour sheets + recolour (Enhanced round).
- Physical Spectrum Next.
- A tile-only immunity: no deadly-tile death happened in 35 scenes of the recordings with the three archive immunities
  on, so only the complete Immunity is offered.
- Pace has little margin (+1.89% against 2%); a DMA upload and a faster image build would add some.
- The nxc repo's Z80 loader harness was not run (no `z80` package here); the .nxc was checked by applying it.
- The OverSpec attract reel (ZXDB 4137) is not yet looked at by eye.

## Hardware checklist

Start "Rick Dangerous 2.nxc" with the TAP beside it; the loading screen shows while it patches. 1 keyboard (Z / X left /
right, O up, K down, Enter or Space fire; fire + up shoots, fire + down drops a bomb), 0 START GAME, 1-4 the level.
Check: Rick and the enemies in their colours against every kind of scenery, black lines kept; figures cut at foreground
tiles exactly as in the original; a room change both ways (the scroll in three steps) with figures on the screen; shots,
bombs, blasts; a level end straight into the next level (no START / STOP TAPE, no fire wait); a lost life; GAME OVER (the
box with no figures over it) and a new game; the music and effects (AY); each trainer alone and all together.

## Lessons

- [local: the original tape's bytes are bit-reversed] Rick Dangerous 2's loader reads each byte from the other end, so
  a TZX of the original holds no byte of the game as it lands in memory; the .nxc copies tape bytes as they are, so
  the plain-block TAP is the target and the TZX the reference for the original's level bytes (observed).
- [doc docs/NXC_PATCHES.md §2. A tape target] The Super Collection TAP differs from the original in its level loader
  call and 72 bytes of two level blocks; the recordings decided which is the original; the patch carries those
  bytes (demonstrated: the .nxc rebuilds the stamped build from the TAP).
- [kb lesson.interrupts-taken-is-a-pace: a game that holds interrupts off 16% of the time] The game paces itself by
  counting interrupts and its own draws and handler already lose 6 of 50 a second; hook time right after its wait
  moved those windows onto interrupts the original caught (JNext: 0.8 fewer a second, +2.35 to +2.64%). Deriving
  the figures after the walk, before the wait, and letting the commit run with interrupts on (state page in slot 2,
  which the handler never touches) gave +1.89% (demonstrated, JNext 600 updates in lockstep).
- [kb lesson.disable-layers-on-nonplay-screens: GAME OVER box] The original leaves its last figures frozen around the
  GAME OVER box (it clears the dirty map, then draws the box); the build hides them (demonstrated: the gates
  recording; the verify allows differences only inside those figures' boxes).
- [local: the original leaves figure pixels behind] A room pass rewrites only cells with a composite or a changed
  tile, so earlier pictures' figure pixels stay in the original's ULA; stamping each original screen write with its
  copy separates them from a missing sprite (a figure the picture shows is always written by its copy).
- [local: a figure's column past the right edge] The cell arithmetic puts it on the next row's left edge in the
  original; the sprite keeps it off screen (rick2-5, 26 pixels).
- [doc docs/LEARNINGS.md §2.3 Our toolkit (nexclash) and host tools] A hook state page in MMU slot 0 or 1 needs the
  writable simulator in the verifier: the commit loop's counter stayed 0 and the hook never returned (observed).
- [local: unit states with nothing shown prove nothing] The first copier states of each recording had no figure
  recorded, so the hide cases hid zero sprites and a negative passed; the verifier collects copier states only with
  figures recorded, and the units require shown sprites before a clear and a level load (demonstrated).
- [doc docs/RECORDING_CHECKLIST.md §Making a recording (Fuse)] The archive recordings never lose a life; a game over
  recording made from the start by searching, per life, the hold that loses it soonest reached GAME OVER and a
  second game and found the frozen-figures box (demonstrated).
- [local: rows not built still advance the graphics] Skipping hidden rows of an image must not skip their graphics
  bytes: the first build of that kind read row 0 for row 18 (the verify's pictures caught it).

## Friction

- reuse: [local: Rick Dangerous's engine (branch add-rick-dangerous) ported, not shared: its module is not on main]
- retries: [local: a kill loop matched by pattern and ended its own shell: PIDs only since]
- environment: [local: Python 3.14's process pool start method re-imports a script: the engine's pool uses fork]
- hand-rolled: [local: the TAP-target .nxc by a run-folder script (release.py), as docs/NXC_PATCHES.md describes]
- scratch: [none: the run folder's scripts (census, cheats, pace profile, recorder) stay there as evidence]

## Technique use

- detect.pacing-structure: helped: the wait for 2 interrupts before the copy (0x7A53) leaves the hooks room.
- detect.gameplay-screen-readers: helped: nothing reads the screen or the composites but the drawer and the copiers.
- patch.restore-speed: used: every hook keeps the caller's NR 7 (units at the four speeds, a negative control).
- patch.iff-safe-read: used: the copier, room pass, clear, level and game over hooks save IFF.
- verify.update-locked-pace: used: probe 0x7D7F (the walk's call in the main loop), keyboard play, 600 updates.

## Stage log

- 2026-11-30, stages 0-3 and the test copy in one session (one brief): about 9 hours, about 330 tool calls, no user rounds
  (standing decisions applied; colours a proposal). Most time went to pace (interrupts lost to the game's own DI windows).
