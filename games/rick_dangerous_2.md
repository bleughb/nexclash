# Rick Dangerous 2 (Micro Style / Core Design, 1990, 128K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.restore-speed`, `patch.iff-safe-read`, `verify.update-locked-pace`

## Next session

Stage: 4 (hardware + colour rounds)   State: 1.0 with the music fix, verified and stamped 2026-11-30; test copy rebuilt
Inputs: reference-local/rick_dangerous_2 (the Micro Style TAP = the .nxc target, Side A / B TZX = the original tape,
rick_dangerous_2_start.z80 = the original tape's handover, rick2-1..5.rzx = the RZX archive's five levels, rick2-gates.rzx =
machine-played title to GAME OVER and a second game, rick_dangerous_2-checked.pok)
Branch: add-rick-dangerous-2 (base 7940c27a; this work uncommitted, for the maintainer to commit)
Checks: "Status" below
Pending: the owner's test of the rebuilt copy; the Amiga colour table as default and the Enhanced line (approved
2026-11-30: ~/nxc-test/Rick Dangerous 2 colours/Amiga); levels 2-5 pace ("Open")
Read: this file, docs/records/rick_dangerous_2.json, nexclash/rick_dangerous_2.py (module docstring)
Open: listed under "Open"

## Intake (stage 0)

| Private reference file | Bytes | MD5 | What |
|---|---:|---|---|
| Rick Dangerous 2 (1990)(Micro Style).tap | 157,081 | c17a9e368a24030bd625458d39112910 | the .nxc target: the Micro Style tape as plain blocks (Super Collection) |
| Rick Dangerous 2 (1990)(Micro Style)(Side A).tzx | 48,193 | 3481ff6dbe9c6727ca3e6b89b032ae7b | the original tape, side A ("Origin: Original") |
| Rick Dangerous 2 (1990)(Micro Style)(Side B).tzx | 109,007 | 80cb5c4df33634b75324431d5975b4ed | side B: the five level blocks |
| Rick Dangerous 2 (1990)(Micro Style).pok | 302 | 8dbcdb38b8cbd9eb318bcd9453b7ef71 | the archive trainers ("Cheats") |
| rick2-1.rzx .. rick2-5.rzx | see the record | | the RZX archive: one per level, 133,191 frames, one session |
| rick_dangerous_2_start.z80 | | 1ea8e2db5aa8d72a98dcc1c4d3a9c2fb | the build's start: SkoolKit tap2sna's 128K load of side A, PC set to the loader's handover (0xFF29 EI; JP 0x7B8F) |
| rick2-gates.rzx | | 146838c9741ad77c287e6da4ce87e1a7 | machine-played from the start: title, keyboard, level 1, six lives lost, GAME OVER, the title, a second game (5,321 frames) |
| rick_dangerous_2-checked.pok | | 2d4bb364849cc900d2ae7654f4905877 | the trainers of the .nxc, original bytes checked |

- Release: the original is the Micro Style tape (ZXDB 4137; Erbe, Kixx, MCM re-releases). Its loader (0xFF00, decrypted
  with IYh) reads each byte's bits from the other end: the TZX's bytes are the memory bytes bit-reversed. The TAP holds
  the blocks as they land in memory, so it is the target: BASIC, loader, loading screen, main block (40,702 bytes at
  0x6000), five level blocks (21,760 bytes at 0xA800). Not byte for byte: its main block calls ROM LD-BYTES at 0x8479
  (13 bytes), level 2 differs at 0xE2AE-0xE2B5 (8 graphics bytes), level 5 at 0xF7F0-0xFAE5 (64 table bytes). The
  recordings match the TZX in both levels, so the .nxc takes the levels from the TAP and those 72 bytes as its own.
- The recordings were made on a hacked copy (a trainer BASIC, cheats answered no; another level loader at
  0x846A-0x8510); the game's code is otherwise the original's (rick2-1's start against it after 300 frames).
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
- Plain conversion: rick_dangerous_2.nex from the start; boots to the loading screen, then the title.
- No high-score table: the game has no name entry or score table (no such text or routine); after GAME OVER it returns
  to the title.
- The game never reads R (no LD A,R in the main block, the levels or bank 6) and never reads the screen.

## Engine

- Main loop 0x7D2D: input, 0x865D object logic, 0x85FA the figure walk, 0x7A53 a wait for 2 interrupts since the last
  update, 0x76D4 the copier; room changes 0x78A5 (down) and 0x7905 (up). Interrupt handler 0xFEFE: a frame counter
  (0x7A60), music (bank 6), input.
- Rick Dangerous's renderer at other addresses (1,487 bytes shared in runs of 10 or more): tile map 0x6B00 (screen 0x6C00-0x6EFF), dirty map = tile - 0x500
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
  moved 2, 6 then 8 rows (DE, HL), the camera 8 rows, the objects 64 pixels, the walk and 0x76D4 again. 0x77B1
  rewrites only cells with a composite or a changed tile: earlier pictures' figure pixels stay in the others.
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
- 0x7443 / 0x75DD (the draw's LD (nn),SP after its DI) -> JP e_al / e_sh, at 28 MHz first: the draw queued (IX, IY,
  place, graphics, mirror, the level block's number 0xC20C, its 4 x 4 block's dirty values: a later figure can give a
  cell a new index before the walk ends). The record (object by the walk's order: 0x9BB4 0, 0x9BAB 1, 0x9BBD 2, 0x7C20
  list 3-6, 0x7B8F list 7-12; the cells that got a composite) runs at the next flush: each hook using records flushes.
- 0x7D82 (LD A,(0x7A76), the main loop right after the walk) -> JP e_pr: the queue flushed, each record derived: the cells the copier will
  show (row 0 and off-screen cells clipped too), the colour (the table by level and graphics slot), a check cell, and
  the 32 x 32 4-bit image: built from the graphics (first row and count from the slot's header; rows of no shown
  cell left blank, mixed rows masked by per-cell-row keep-masks) into the pattern half its sprites do not show,
  unless that half holds the same key (graphics, mirror, clipping, level). A record whose inputs and window equal its
  last derive's is kept as it is. This runs before the game's wait for its interrupts, which absorbs it.
- 0x7D8B (CALL 0x7A53, the main loop's wait for 2 interrupts) -> CALL e_wt: the loop's LD A,(0x7A60) made JP e_wl.
  With one interrupt left (none: late, at once) e_wl commits in the bottom border (NR 0x1E/0x1F lines 192-246),
  interrupts on, then puts the LD back; the copier after the wait (0x7D8E) runs unhooked. The commit: a figure whose
  check cell still holds its index or a later one is shown as four 16 x 16 sprites (object i = sprites 4i..4i+3),
  written only when derived since the last commit or changing visibility; records dropped; nothing shown, nothing
  written. The copier's other callers (scrolls, title, deaths: CALL 0x76D4) -> CALL e_cq: the commit, then the copier.
- 0x77B1 (EXX; LD DE,0x4020) -> JP e_rd: a room pass: the shift = (DE - 0x6720) / 32 rows; each record derived again
  for that window, shown 8 x shift pixels up; records kept.
- 0x7A61 (LD HL,0x4000; menus, level text, the ending) -> JP e_cl, and 0x7E2C (CALL 0x8985, GAME OVER) -> CALL e_go:
  every figure hidden, records dropped.
- 0x7CD8 (CALL 0x840C) -> CALL e_lv: every figure hidden, the screen cleared as 0x840C's 0x7A61 does, level (0x7EF1)
  copied to 0xA800 from pages 32-45 (85 chunks of 256 bytes through MMU slot 0), straight back to 0x7CDB.
- Interrupts: the game paces itself by counting interrupts (0x7A53), holds them off 16% of the time, and plays the AY
  music from the interrupt; on busy screens its draws' interrupts-off windows swallow frame interrupts. Hook time
  before those windows moves which ones (the owner heard the music lag): the draws only queue and the commit is in
  the wait. The copier, prepare, room-pass and wait hooks keep the caller's interrupts (iffon; e_wl never disables
  them); the clear, game over and level hooks keep them off (short or rare).
- DMA / DDMA (docs/DDMA.md): evaluated, not used: 336 bytes a new image by OTIR, the level copy (21,760 bytes, about
  16 ms once a level) by LDIR at 28 MHz; the pace gate passed with CPU uploads; a DMA upload is open.
- Memory: code and the colour table in alt ROM images 0 and 1 from 0x2800 (to 0x34AD; tables 0x2000-0x27FF); state,
  stack, the pattern buffer and the kept derives in Next page 26 at MMU slot 2 while a hook runs (the handler never
  touches slot 2; the graphics at 0xC26D-0xE3ED stay in slots 6 / 7); the caller's CPU speed kept. Start-up tail at
  0x5D20 (0x5B00-0x5DFF never touched); printer buffer kept.

## Verification (verify)

Lockstep replay (module docstring): both machines replay each recording up to the level loader's CALL, hook fetches
uncounted (the wait loop's run-time JP counts as its LD). Each frame end: every register but R and T, all RAM but the
screen bitmap and the composites. Each copier return and every second frame end with no copy (not inside a copy or the
clear, not in the main loop's wait, where the build has committed and the original's copier has not run): the
original's screen bitmap against the patched ULA under the sprites, each figure in its model colour; no draw store may
write. Allowed, each counted: stack bytes below SP; A / F inside the walk or a copy (a composite byte, dead); a pair
site split by a frame end; the GAME OVER box's frozen figures; figure pixels in a screen byte the current copy did not
write (every original screen write is stamped with its copy; room passes leave earlier pictures' pixels); a column past
the right edge, which the original puts on the next row's left edge.
No tape (notape_check): from level n's recording at the loader's CALL the patched machine runs CALL e_lv; the original
replays level n + 1's to the player's fire (0x7CDB); RAM compared.

## Cheats

The archive .pok's addresses hold what it names (original values corrected in rick_dangerous_2-checked.pok). Checked
in the unconverted game from level 1's start (gates recording, frame 1,180; cheatplay*.py, run folder):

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

All 256 combinations ran 3,000 frames from level 1's start (main loop kept running); from the .nxc each differs from
the bare build only in its trainer bytes. Dropped: Lives = 255 (0x7CC1): the level start adds a life up to six
(0x7CE6), so 255 wraps to 0 lives (seen in play); Infinite lives covers it.

## Figure colours

A proposal, built in (PALETTE, WALKERS in the module): Rick khaki, his shot yellow, the bomb red, blasts orange, the
objects every level has cyan, each level's walkers and objects a colour of their own. The original's inks per kind
(census of six recordings) beside each: ~/nxc-test/Rick Dangerous 2 colours. Kinds come from the game's own lists.

## Status

Rick Dangerous 2 1.0, rebuilt 2026-11-30 with the music fix: plain ec9e41fd3bc47d8adb62816261acdf76, sprites
6de819ff3cb6e4ec005b660a1ed623fb (after automap off; verified and stamped). `Rick Dangerous 2.nxc` (31,377 bytes, MD5
5fb84ac033cc717cf14a99128dda91e2) against the Micro Style TAP; test copy ~/nxc-test/Rick Dangerous 2 1.0 test. Attract
reel ~/.local/share/overspec/previews/4137.rzx (not yet looked at).

| Check | Result |
|---|---|
| Boot (Next model, with and without NEXLOAD) | plain and sprites: registers, banks, RAM, MMU, paging, $8C, alt images, level banks: OK |
| Lockstep replay, six recordings | 113,127 frames IDENTICAL (rick2-1..4 to their tape loads, rick2-5 to the ending, the gates recording): 172,474 draws (80,685 clipped), 40,633 copies + 639 room passes, 167,408 figures shown, 45,227,202 sprite and 21,943,603 ULA pixels against the original (fewer than 1.0's: no picture in the main loop's wait); no draw store wrote. Allowed (counted): stack bytes below SP, A / F mid-routine, 72 hook pushes below the entry SP, 223 figures the dirty-map reset hides; pixel allowances (earlier pictures, GAME OVER, wrapped column) inside the picture checks |
| No tape (level n's end against level n + 1's start) | 4 of 4 PASS: the served block is the tape's; RAM equal but the input byte, the tape message, dead stack, the recordings' loader workspace |
| Unit cases | every site at the four CPU speeds (100), the dirty-map reset (3), the screen clear after shown figures (3, 8 sprites), the level server for each level at two speeds (10, 40 sprites): PASS |
| Negative controls | 11 of 11 detected (draw stores kept, commit silent, no clipping, mirror ignored, one colour, cache never misses, speed not given back, room pass not followed, row 0 not clipped; screen clear and level server by unit cases) |
| Lightning screen, OverSpec headless (frame-keyed play; interrupts = handler hits, AY by frame = its sound export) | standing under the bolts 1,501 frames: interrupts 1,501 / 1,501, AY 11.00 / 11.00 a frame (1.0: 1,494); walking into them: 1,476 / 1,474 (1.0: 1,463) |
| JNext pace (600 updates, lockstep, keyboard play on that screen, control: the build with no sites) | +0.41% all, +0.37% quiet, +0.19% busy, worst window +5.0%; interrupts 44.12 / 44.15 a second, AY 485 / 486; an interrupt lost in the same updates 564 of 586 (153 / 152 lost; 1.0: 516, 174); longest gap 40 ms both in play, 61 / 81 ms in a death; hooks 4.73 ms an update (1.0: +1.89%, 2.97 ms) |
| Levels 2-5, JNext pace from frame 2,000 of each recording (Sinclair keys) | in lockstep 34-357 updates (input is read by the interrupt handler); L3 +6.0% (1.0 +5.1%), L4 -3.5% (40 updates), L5 -0.1% (1.0 +5.7%); interrupts L3 34.5 / 33.4, L4 38.7 / 40.2, L5 38.7 / 39.8 a second; longest gap equal (L4 1.0: 81 / 61 ms): "Open" |
| Soak 15 min (OverSpec, random play, a new game every 900 frames) | no freeze: updates every minute, 15 different pictures, as the original |
| JNext flicker, frames 2100-2399 | no out-of-step picture, vanished figure or transient; 148 updates as the original (1.0: 137) |
| .nxc | bare apply to the TAP = the sprite build (start and levels from the tape, 552 + 72 bytes carried); 256 trainer combinations differ only at their bytes |

## Open

- The owner's figure colours (the proposal is built in) and colour sheets + recolour (Enhanced round).
- Physical Spectrum Next.
- A tile-only immunity: no deadly-tile death happened in 35 scenes of the recordings with the three archive immunities
  on, so only the complete Immunity is offered.
- Levels 2-5 (busy): the original often reaches its wait with no frame left, so the hooks' image work (about 6 ms
  an update: build 40%, upload 10%, derive and record 35%) cannot hide there; the same interrupts are lost only in
  part (the games part within 36-360 updates: input is read by the interrupt handler). Pace L3 +6.0%, L5 -0.1%
  (1.0: +5.1%, +5.7%). Fix to try: images kept per graphics slot (built once a level), DMA uploads.
- The nxc repo's Z80 loader harness was not run (no `z80` package here); the .nxc was checked by applying it.
- The OverSpec attract reel (ZXDB 4137) is not yet looked at by eye.

## Hardware checklist

Start "Rick Dangerous 2.nxc" with the TAP beside it; the loading screen shows while it patches. 1 keyboard (Z / X left /
right, O up, K down, Enter or Space fire; fire + up shoots, fire + down drops a bomb), 0 START GAME, 1-4 the level.
Check: figures in their colours on every kind of scenery, black lines kept; figures cut at foreground tiles as in
the original; the music on the lightning screen (no lag); a room change both ways (the scroll in three steps) with figures on the screen; shots,
bombs, blasts; a level end straight into the next level (no START / STOP TAPE, no fire wait); a lost life; GAME OVER (the
box with no figures over it) and a new game; the music and effects (AY); each trainer alone and all together.

## Lessons

- [local: the original tape's bytes are bit-reversed] So the plain-block TAP is the .nxc target and the TZX only the
  reference for the original's level bytes (observed).
- [doc docs/NXC_PATCHES.md §2. A tape target] The Super Collection TAP differs from the original in its level loader
  call and 72 bytes of two level blocks; the recordings decided which is the original; the patch carries those
  bytes (demonstrated: the .nxc rebuilds the stamped build from the TAP).
- [kb lesson.interrupts-taken-is-a-pace: a game that holds interrupts off 16% of the time] Its own draws lose 6 of 50
  frame interrupts a second on the lightning screen, and the AY music runs from them. 1.0's commit after the wait and
  its records in the walk (about 30,000 28 MHz cycles before the walk's interrupts-off draws) moved which interrupts
  were lost: the owner heard the music lag (JNext: 174 lost against 152, 516 of 587 updates alike; OverSpec 394 of
  401 taken against 400). The commit moved into the wait (bottom border) and the draws only queued: 153 / 152,
  564 of 586 alike, OverSpec 400 / 400, pace +0.41% (demonstrated). Count lost interrupts per update against the
  original, not only the pace.
- [kb lesson.disable-layers-on-nonplay-screens: GAME OVER box] The original leaves its last figures frozen around the
  GAME OVER box (it clears the dirty map, then draws the box); the build hides them (demonstrated: the gates
  recording; the verify allows differences only inside those figures' boxes).
- [local: the original leaves figure pixels behind] After a room pass; stamping each original screen write with its
  copy separates them from a missing sprite.
- [local: a figure's column past the right edge] The original puts it on the next row's left edge (rick2-5).
- [doc docs/LEARNINGS.md §2.3 Our toolkit (nexclash) and host tools] A hook state page in MMU slot 0 or 1 needs the
  writable simulator in the verifier: the commit loop's counter stayed 0 and the hook never returned (observed).
- [local: unit states with nothing shown prove nothing] The first commit states had no figure, so the hide cases hid
  none and a negative passed; states are collected only with figures, the units require shown sprites (demonstrated).
- [doc docs/RECORDING_CHECKLIST.md §Making a recording (Fuse)] The archive recordings never lose a life; a game over
  recording made from the start by searching, per life, the hold that loses it soonest reached GAME OVER and a
  second game and found the frozen-figures box (demonstrated).
- [local: rows not built still advance the graphics] One build read row 0 for row 18 (pictures caught it).

## Friction

- reuse: [local: Rick Dangerous's engine (branch add-rick-dangerous) ported, not shared: its module is not on main]
- retries: [local: a kill loop matched by pattern and ended its own shell: PIDs only since]
- environment: [local: Python 3.14's process pool start method re-imports a script: the engine's pool uses fork]
- hand-rolled: [local: the TAP-target .nxc by a run-folder script (release.py), as docs/NXC_PATCHES.md describes]
- scratch: [none: run-folder scripts stay as evidence, OverSpec ones (osbolt, oscount, ossoak) too]
- environment: [backlog C2 #1] OverSpec scenarios key input to frames, not game updates: pace stayed on JNext

## Technique use

- detect.pacing-structure: helped: the wait for 2 interrupts (0x7A53) holds the derive and, now, the commit.
- detect.gameplay-screen-readers: helped: nothing reads the screen or the composites but the drawer and the copiers.
- patch.restore-speed: used: every hook keeps the caller's NR 7 (units at the four speeds, a negative control).
- patch.iff-safe-read: used: the copier, room pass, clear, level and game over hooks save IFF.
- verify.update-locked-pace: used: probe 0x7D8E, keyboard play, 600 updates; lost interrupts compared per update.

## Stage log

- 2026-11-30, stages 0-3 and the test copy in one session (one brief): about 9 hours, about 330 tool calls, no user rounds
  (standing decisions applied; colours a proposal). Most time went to pace (interrupts lost to the game's own DI windows).
- 2026-11-30, the owner's music lag on the lightning screen: lost interrupts per update compared (JNext, OverSpec);
  the commit moved into the wait, the draws queued; re-verified, test copy rebuilt. About 3 hours.
