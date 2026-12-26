# Rick Dangerous 2 (Micro Style / Core Design, 1990, 128K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.restore-speed`, `patch.iff-safe-read`, `verify.update-locked-pace`

## Next session

Stage: 4 (hardware + colour rounds)   State: 1.0 with the approved colours and Enhanced, stamped 2026-11-30; test copy rebuilt
Inputs: reference-local/rick_dangerous_2 (the Micro Style TAP = the .nxc target, Side A / B TZX = the original tape,
rick_dangerous_2_start.z80 = the original tape's handover, rick2-1..5.rzx = the RZX archive's five levels, rick2-gates.rzx =
machine-played title to GAME OVER and a second game, rick_dangerous_2-checked.pok)
Branch: add-rick-dangerous-2 (base 7940c27a; this work uncommitted, for the maintainer to commit)
Checks: "Status" below
Pending: the owner's test of the rebuilt copy; level 3 pace and the lightning screen in OverSpec ("Open")
Read: this file, docs/records/rick_dangerous_2.json, nexclash/rick_dangerous_2.py (module docstring)
Open: listed under "Open"

## New features
- New feature: No tape loading, every level plays from memory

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
- Every recording replays in step to its end. The five are one session: each ends inside the next level's load and
  the next starts at STOP TAPE AND PRESS FIRE. rick2-5 ends at the ending text.
- Survey: 128K, IM 2 (handler 0xFEFE), interrupts on; coverage gate OK in all five; an unknown engine.
- Multiload: 0x7CC5 compares the level wanted (0x7EF1) with the block in memory (0xC20C); another is loaded by 0x840C
  (clear, START TAPE ON SIDE TWO, load at 0xA800, number checked, STOP TAPE AND PRESS FIRE, a wait for fire). The main
  block holds level 1.
- Loading screen: the TAP's 6,912-byte block (offset 642): the .nxc shows it from the player's own file (build_screen).
- No high-score table; after GAME OVER the title.
- The game never reads R (no LD A,R in the main block, the levels or bank 6) and never reads the screen.

## Engine

- Main loop 0x7D2D: input, 0x865D object logic, 0x85FA the figure walk, 0x7A53 a wait for 2 interrupts since the last
  update, 0x76D4 the copier; room changes 0x78A5 (down) and 0x7905 (up). Interrupt handler 0xFEFE: a frame counter
  (0x7A60), music (bank 6), input.
- Rick Dangerous's renderer at other addresses: tile map 0x6B00 (screen 0x6C00-0x6EFF), dirty map = tile - 0x500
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
- Room change: 0x786B marks cells 2, 6 and 8 rows on as 1, three passes of 0x77B1 show the maps moved 2, 6 then 8
  rows (DE, HL), then the walk and 0x76D4 again. 0x77B1 rewrites only cells with a composite or a changed tile.
- Life lost: 0x8A2D (lives 0x8B3B); GAME OVER 0x7E1E: music, the dirty map cleared (0x7E2C CALL 0x8985), a box drawn
  over the play area, the last figures left frozen in the ULA around it, a wait, the title.
- Death routine 0x93D0 (dying flag 0x9B9C): from enemies 0x8C67, moving objects 0xA475, bomb blasts 0x93B4 and three
  deadly-tile tests 0x9668, 0x96A6, 0x9988.
- Colour clash: figures have no colour of their own; each cell shows the scenery's ink (census below).

## Decisions (the owner's standing decisions, applied)

- Every figure the walk draws is a hardware sprite: Rick, enemies, shots, the bomb, blasts, traps, lifts and objects.
  Scenery, HUD and text stay on the ULA.
- Colour: every figure kind its own colour (the 2026-11-29 rule): banks by level and graphics slot (COLTAB, WALKERS);
  the colours are data, docs/profiles/rick_dangerous_2_palette.json: the owner's approved table (2026-11-30, from the
  Amiga game; "Figure colours"). Black lines: the mask's cleared pixels are opaque black. No outline.
- Enhanced colours (approved by the owner 2026-11-30, used as painted): the menu line "Enhanced colours", off by
  default; every figure pixel in the painting's colour (docs/profiles/rick_dangerous_2_enhanced.json, 7,410 graphics
  bytes, one 16-colour palette).
- Depth: the game's own rule, cell by cell: the sprite pixels in a cell the copier does not show (a foreground tile, row
  0) are cleared; later objects over earlier ones (sprite 51 on top).
- Multiload: the five level blocks in banks 16-22 (from the tape); the level loader's CALL serves the level from memory
  with no tape messages and no wait for fire (the 2026-11-29 rule).
- GAME OVER: every figure hidden while the box is up (default 5; Rick Dangerous's choice).
- Timing: the game's own code keeps running with its own T-states; DivMMC automap off, 128 sprites cleared at the start.
  Trainers off by default.

## Design (asm/rick_dangerous_2_hooks.asm, nexclash/rick_dangerous_2.py)

- The seven stores of the masked draw, LD (IY+d),A (0x77 at 0x749B, 0x74A3, 0x74AB, 0x76AD, 0x76B6, 0x76BE, 0x76C6),
  become LD A,(IY+d): the same T-states and contended accesses, nothing written; the composites keep the scenery.
- 0x7443 / 0x75DD (the draw's LD (nn),SP after its DI) -> JP e_al / e_sh, at 28 MHz first: the draw queued (IX, IY,
  place, graphics, mirror, the level block's number 0xC20C, its 4 x 4 block's dirty values: a later figure can give a
  cell a new index before the walk ends). The record (object by the walk's order: 0x9BB4 0, 0x9BAB 1, 0x9BBD 2, 0x7C20
  list 3-6, 0x7B8F list 7-12; the cells that got a composite) runs at the next flush: each hook using records flushes.
- 0x7D82 (LD A,(0x7A76), the main loop right after the walk) -> JP e_pr: the queue flushed, each record derived: the cells the copier will
  show (row 0 and off-screen cells clipped too), the colour (the table by level and graphics slot), a check cell, and
  the 4-bit image into the pattern half its sprites do not show, unless that half holds the same key (graphics,
  mirror, clipping, level). Images: a graphics slot's whole image (21 rows from the slot's header; Enhanced: the kind's
  pen, then the painted pixels) is built once a level into its cache entry (Next pages 52-60, 136 entries of 512
  bytes, flags in the state page); a clipped figure's copy is masked per cell row (rows of no shown cell cleared,
  mixed rows ANDed with keep-masks); uploads by DMA (424 bytes, not in lines 246-255: the frame interrupt at 248 would
  outlast the transfer's bus hold), else OTIR. The cache and table pages go in MMU slot 0 with interrupts on; the
  handler's 7FFD writes put the ROM back there, so each piece of slot 0 work (paint's table reads, copied to the state
  page first; the copy into the cache; the upload from it) runs again when the handler's counter 0x7A60 moved during
  it. A record whose inputs and window equal its last derive's is kept.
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
  the wait. The copier, prepare, room-pass and wait hooks keep the caller's interrupts; the clear, game over and
  level hooks keep them off (short or rare).
- DMA (docs/DDMA.md): ordinary zxnDMA for the uploads (no 2D need), gated by the set-up: legacy interrupts (NR 0xC0
  bit 0 clear) and core 3.0 or later, else OTIR; the verifier models it (nexclash/dma.py), a unit case per state
  compares it with OTIR. The level copy (21,760 bytes once a level) stays LDIR.
- Enhanced tables: pages 46-51 (banks 23-25, empty in the default build): a flag, each bank's pen, an index by
  level and slot, each painted slot's graphics bytes (row, column, 8 colours); the set-up's palette (bank 10) is the
  painting's 16 in every bank. recolour (RECOLOUR) splices exactly these: the Enhanced build and the default turn
  into each other byte for byte.
- Memory: code and the colour table in alt ROM images 0 and 1 from 0x2800 (to 0x388F; tables 0x2000-0x27FF); state,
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
| Infinite lives | 0x8A30 DEC A -> NOP (35376) | 3,000 frames right + up: 10 deaths, lives stay 6 (without: GAME OVER) |
| Infinite ammo | 0x86ED, 0x959F DEC A -> NOP (34541, 38303) | fire + up 1,200 frames: 6 stays 6 |
| Infinite bombs | 0x870E, 0x9B41 DEC A -> NOP (34574, 39745) | fire + down every 60 frames: 6 stays 6 |
| 255 ammo and bombs | 0x7CF3 LD A,6 -> 255 (31987) | a new game: 255 and 255 (a life restart sets 6: 0x8A3F) |
| Immune to enemies | 0x8C67 CALL 0x93D0 -> LD A,(nn) (35943) | with the other immunities on: no enemy deaths |
| Immune to moving objects | 0xA475 CALL C,0x93D0 -> LD A,(nn) (42101) | the same for moving objects |
| Immune to bomb blasts | 0x93B4 JP C,0x93D0 -> LD A,(nn) (37812) | own bombs, 1,500 frames: 6 deaths without, 0 with |
| Immunity (new) | 0x93D0 LD A,(0x9B9C) -> RET | 0 deaths; also the three deadly-tile deaths no archive POKE covers |

All 256 combinations ran 3,000 frames from level 1's start; from the .nxc each differs from the bare build only in
its trainer bytes. Dropped: Lives = 255 (0x7CC1): the level start's extra life (0x7CE6) wraps it to 0 (seen in play).

## Figure colours

The owner's approved colours (2026-11-30), from the Amiga game: Rick peach F1, his shot blue 33, the bomb silver 92,
blasts orange CC (the same in Rick Dangerous 1.1), each level's walkers and objects a shade of their own
(~/nxc-test/Rick Dangerous 2 colours/Amiga: colour_diff.txt, the painting and its layout). Sheets: `sheets()` writes
both from the level blocks; `nexclash.py recolour BUILD PAINTED.png` reads one back (identity: the level blocks' MD5s).

## Status

Rick Dangerous 2 1.0, rebuilt 2026-11-30 (the approved colours, Enhanced, images once a level, DMA uploads): plain
ec9e41fd3bc47d8adb62816261acdf76, sprites 8b05f13d28238ba4131551de0d67adec, Enhanced 132f715d8eb5b37ba24824a7415bb6fc
(after automap off; stamped). Test copy ~/nxc-test/Rick Dangerous 2 1.0 test.

| Check | Result |
|---|---|
| Boot (Next model, with and without NEXLOAD) | plain, sprites and Enhanced: registers, banks, RAM, MMU, paging, $8C, alt images, level and table banks: OK |
| Lockstep replay, six recordings, both modes | 113,127 frames IDENTICAL each (rick2-1..4 to their tape loads, rick2-5 to the ending, the gates recording): 172,474 draws, 40,633 copies + 639 room passes, 167,408 figures shown, 45,227,202 sprite pixels against the original; Enhanced: all of them in their painted colours; no draw store wrote. Allowed (counted): stack bytes below SP, A / F mid-routine, hook pushes below the entry SP, figures the dirty-map reset hides; pixel allowances (earlier pictures, GAME OVER, wrapped column) |
| No tape | 4 of 4 PASS: the served block is the tape's; RAM equal but the input byte, the tape message, dead stack |
| Unit cases, both modes | every site at the four CPU speeds (100), DMA = OTIR (3), a warm cache = a cold one (3), an interrupt inside the slot 0 work (48), the dirty-map reset (3), the screen clear (3), the level server for each level (10): PASS |
| Negative controls | 15 of 15 (draw stores kept, commit silent, no clipping, cache never builds, no redo after an interrupt, DMA stops at 256 bytes, mirror ignored, one colour, key cache never misses, speed not given back, room pass not followed, row 0 not clipped, painting ignored; screen clear and level server by unit cases) |
| recolour | the default and the Enhanced build turn into each other byte for byte (banks 10, 23-25); the approved sheet's identity validates |
| Lightning screen, OverSpec (frame-keyed; interrupts = handler hits, AY = its sound export) | under the bolts, 1,501 frames in 48 phases (level start x walk): original 1,501 in all; 1.0 loses 14-15 in 6, this build in 10 (one every 65 frames at some of Rick's positions; JNext: none in 8); walking into them 1,476 / 1,480 / 1,482 (original / default / Enhanced) |
| JNext pace vs no sites, 600 updates in lockstep or (n); default / Enhanced / 1.0, same start | L1 (title) -0.33% / +0.02% / +0.41%; L2 from frame 11,000 +3.31% / +3.37% / +3.25% (560), 14,000 +0.90% / +0.86% / +2.18% (40); L3-5 from 2,000: L3 +4.81% / +4.40% (320) / +6.01% (300), L4 -0.89% / -1.78% / -3.52% (40), L5 +0.33% / +0.72% / -0.12% (340); hook time 11-21% below 1.0's |
| Soak 15 min (OverSpec), flicker frames 2100-2399 (JNext), both modes | no freeze, 15 different pictures as the original; no out-of-step picture, 147 / 148 updates (original 148) |

## Open

- Physical Spectrum Next.
- A tile-only immunity: no deadly-tile death in 35 scenes of the recordings, so only the complete Immunity is offered.
- Levels 2-5: the original loses 20-33% of its frame interrupts (no frame to spare): L2 +3.3%, L3 +4.8% (1.0: +3.3%,
  +6.0%); derive and record are most of the hook time; a tighter derive is next.
- Under the lightning (OverSpec only): one interrupt in 65 frames lost at some of Rick's positions, 1.0 too (fewer
  phases); the original never. Not found yet: the hook work there equals 1.0's (OverSpec profile).
- The nxc repo's Z80 loader harness was not run (no `z80` package here); the .nxc was checked by applying it.
- The OverSpec attract reel (ZXDB 4137, ~/.local/share/overspec/previews/4137.rzx) is not yet looked at by eye.

## Hardware checklist

Start "Rick Dangerous 2.nxc" with the TAP beside it; the loading screen shows while it patches. 1 keyboard (Z / X left /
right, O up, K down, Enter or Space fire; fire + up shoots, fire + down drops a bomb), 0 START GAME, 1-4 the level.
Check: figures in their colours (and Enhanced) on all scenery, black lines kept, cut at foreground tiles; the music on
the lightning screen; a room change both ways with figures; shots, bombs, blasts; a level end straight into the next
(no tape messages, no fire wait); a lost life; GAME OVER (no figures over the box), a new game; each trainer.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

- [local: the original tape's bytes are bit-reversed] So the plain-block TAP is the .nxc target and the TZX only the
  reference for the original's level bytes (observed).
- [doc docs/NXC_PATCHES.md §2. A tape target] The Super Collection TAP differs from the original in its level loader
  call and 72 bytes of two level blocks; the recordings decided which is the original; the patch carries those
  bytes (demonstrated: the .nxc rebuilds the stamped build from the TAP).
- [kb lesson.interrupts-taken-is-a-pace: a game that holds interrupts off 16% of the time] Its own draws lose 6 of 50
  frame interrupts a second on the lightning screen, and the AY music runs from them. 1.0's commit after the wait and
  its records in the walk (about 30,000 28 MHz cycles before the walk's interrupts-off draws) moved which interrupts
  were lost: the owner heard the music lag (JNext: 174 lost against 152). The commit moved into the wait and the
  draws only queued: 153 / 152 (demonstrated). Count lost interrupts per update against the original, not only the
  pace, and over many phases (the 2026-11-30 OverSpec scan).
- [kb lesson.disable-layers-on-nonplay-screens: GAME OVER box] The original leaves its last figures frozen around the
  GAME OVER box (it clears the dirty map, then draws the box); the build hides them (demonstrated: the gates
  recording; the verify allows differences only inside those figures' boxes).
- [local: the original leaves figure pixels behind] After a room pass; stamping each original screen write with its
  copy separates them from a missing sprite.
- [doc docs/LEARNINGS.md §2.3 Our toolkit (nexclash) and host tools] A hook state page in MMU slot 0 or 1 needs the
  writable simulator in the verifier: the commit loop's counter stayed 0 and the hook never returned (observed).
- [local: unit states with nothing shown prove nothing] The first commit states had no figure, so the hide cases hid
  none and a negative passed; states are collected only with figures, the units require shown sprites (demonstrated).
- [doc docs/RECORDING_CHECKLIST.md §Making a recording (Fuse)] The archive recordings never lose a life; a game over
  recording made from the start by searching, per life, the hold that loses it soonest reached GAME OVER and a
  second game and found the frozen-figures box (demonstrated).
- [local: rows not built still advance the graphics] One build read row 0 for row 18 (pictures caught it).
- [card optimise.pattern-cache §Evidence] Per-slot whole images in Next RAM (clipping on a copy) cut
  the hook time an update by 11-21% against 1.0 (JNext pace, same starts, all five levels).
- [doc docs/NEXT_REGISTERS.md §Ports] The cache in MMU slot 0 with interrupts on:
  the handler's 7FFD write put the ROM there mid-paint and painted ROM bytes under figures (seen in OverSpec only:
  the lockstep never lands an interrupt inside a hook). Now redone on the frame counter; a unit case injects it.

## Friction

- reuse: [local: Rick Dangerous's engine (branch add-rick-dangerous) ported, not shared: its module is not on main]
- retries: [local: a kill loop matched by pattern and ended its own shell: PIDs only since]
- environment: [local: Python 3.14's process pool start method re-imports a script: the engine's pool uses fork]
- hand-rolled: [local: the TAP-target .nxc by a run-folder script (release.py), as docs/NXC_PATCHES.md describes]
- scratch: [none: run-folder scripts stay as evidence, OverSpec ones (osbolt, oscount, ossoak) too]
- environment: [backlog C2 #1] OverSpec scenarios key input to frames, not updates, and save no text answer: pace
  and pattern dumps stayed on JNext

## Technique use

- detect.pacing-structure: helped: the wait for 2 interrupts (0x7A53) holds the derive and, now, the commit.
- detect.gameplay-screen-readers: helped: nothing reads the screen or the composites but the drawer and the copiers.
- patch.restore-speed: used: every hook keeps the caller's NR 7 (units at the four speeds, a negative control).
- patch.iff-safe-read: used: the copier, room pass, clear, level and game over hooks save IFF.
- verify.update-locked-pace: used: probe 0x7D8E, keyboard play, 600 updates; lost interrupts compared per update.
- optimise.pattern-cache: used: images built once a level per slot (Next pages 52-60), DMA uploads.
- patch.runtime-colour-map: used: the Enhanced override tables, applied when a cache entry is built.

## Stage log

- 2026-11-30, stages 0-3 and the test copy in one session (one brief): about 9 hours, about 330 tool calls, no user rounds
  (standing decisions applied; colours a proposal). Most time went to pace (interrupts lost to the game's own DI windows).
- 2026-11-30, the owner's music lag on the lightning screen: lost interrupts per update compared (JNext, OverSpec);
  the commit moved into the wait, the draws queued; re-verified, test copy rebuilt. About 3 hours.
- 2026-11-30, the approved colours (data files), the Enhanced line from the approved painting, the image cache and DMA
  uploads, pace on all five levels in both modes; OverSpec showed the slot 0 fault (fixed); both modes verified and
  stamped. About 5 hours.

## Lesson use
- [none: only "New feature" lines were added]
