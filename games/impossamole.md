# Impossamole (Gremlin, 1990, 128K)

Techniques: `patch.pixel-ownership`, `detect.pacing-structure`, `verify.update-locked-pace`, `verify.frame-layer-capture`

## Next session

Stage 4, Impossamole 1.1 (the level loader in the start; jattree/nxc PR) on a physical Spectrum Next, fix on and off; 1.0 was never run on one either. The test copy is in the owner's folder `nxc-test/Impossamole 1.0 test` (the .nxc, the Gremlin TZX, README.txt, OverSpec captures from the nxc menu). Start the .nxc with all cheats off, play each level, then the checklist below. Maintainer: commit, then the reference files (`impossamole-level-1..5.rzx`, `impossamole-gameover.rzx`, the tape entry and the TZX) into specnext. Enhanced colours are a later round.

## New features
- New feature: No tape loading, every level plays from memory

## Inputs and multiload

- Both supplied RZX files have MD5 `1566372a75d79cc54024a2cb57578adc`. All 6 sections replay independently to their ends (837, 48,564, 41,568, 33,821, 33,213 and 42,691 frames). The five level sections are staged as `impossamole-level-1.rzx` to `-5.rzx` (levels in play order 0, 3, 1, 2, 4). Removing the later snapshots exhausts the port inputs at frame 837.
- Target: `Impossamole (1990)(Gremlin Graphics Software).tzx`, MD5 `66208dd233f9b994ef743f50f97428d7`, 153,113 bytes, ZXDB 2460. Its 16 data blocks hold the 6,912-byte loading picture at file offset 461 (MD5 `76bdab5280ae0d96297856a307d08b23`) and five levels, each a one-byte ID block (flag $80) and $51DF bytes (flag $FF) loaded to $6C00.
- Start: the tape entry `impossamole-tape-entry.z80`, MD5 `87f938a8549d43f723bb63bfd3e9af55` (SkoolKit's 128K LOAD to BASIC's USR $CC25; all 40,704 CODE bytes match the tape).
- Levels from memory: level n in banks 16+2n and 17+2n, filled from the player's tape by the NXC tape table (40 copies, 849 carried bytes outside the CODE block). `h_load` replaces the level change at $D638 (the START TAPE message, the header search with its FOUND messages, the data load): it copies the level asked for ($FE1E) to $6C00-$BDDE, leaves IX = $BDDF as the tape loader does and goes on at $D64B ($FE8A = level, carry set). The game's own PRESS FIRE screen follows as before.
- Tape start (NXC 1.1, owner's three layers 2026-12-01): the .nxc's start is `tape_start()`, the tape entry with our own level loader, so the clash fix off (TAP1 alone, the plain .nex of jattree/nxc#22) loads every level with no tape. A trampoline over the level change at $D638-$D649 (nothing jumps into $D639-$D64A) maps page 6 into slot 1 and jumps to the loader at $2000; the loader (58 bytes, bank 3: zero in the start and never paged, the game writes only 0 and 1 to 7FFD) copies the level as h_load does through slot 0, then returns to $D641, which puts the ROM back and goes on at $D64B. Registers at the return equal h_load's. The builds are byte for byte unchanged (SIT1 restores $D638 and bank 3); 925 bytes carried instead of 849. `delivery_tests`: all five level loads on the start alone equal the tape's level and the build's own h_load (RAM, registers but R, MMU); negatives: the original level change waits for the tape, the loader a page off differs.

## Feasibility

The game composes figures into 8x8 glyphs. Eight 50-byte actor records start at $BEB4; the walkers $C044 (on-screen actors) and $C060 (all, before a scroll) call $C0B3. Per actor the cell rectangle on the 44 x 32 scenery map ($5B00): a cell whose tile has bit 7 in $7500 is in front and skipped; otherwise the display map ($6080) gets a new glyph number (from 2, $BEB3) and the glyph ($6600 + 8v) copies the scenery tile ($6C00) or the cell's earlier glyph; the glyph attribute ($6B00 + v) is the tile's paper with the actor's ink and bright (IX+9). One of four masked kernels ($C1E3 narrow, $C245 narrow shifted, $C314 wide, $C3AC wide shifted; mirror by a self-modified JR) then stores (old AND mask) OR ink with SP on the graphic and DI. The publisher $C561 writes every window cell that is dirty or a glyph (rows 5-27, columns 4-35); a scroll step publishes with $C4C0 at columns 6, 10 and 12.

| Check (all five level sections) | Result |
|---|---:|
| Published pictures, owner model against the runtime model | 54,404 |
| Owned cells, all equal | 1,383,329 |
| Owned pixels | 44,811,028 |
| Earlier-glyph references from outside the pass in the window | 0 |
| Most 16x16 tiles in one picture | 30 |

The owner model takes each pixel's owner from the original's own mask and ink registers at the 12 masked loads, the cell copies and both publishers. The runtime model recomputes the same from the graphic pointer, mirror and shift alone. Only the two publishers read glyphs and glyph attributes after the composition; no gameplay code reads the screen (readers: the menu's attribute cycle and the fills).

### Pace

The original takes 3 accepted interrupts per update, but the kernels' DI windows swallow interrupts: in JNext 70% of updates last 4 frames. Where those windows fall against the interrupts sets the pace, so any time added after the frame wait shifts it. Measured in JNext (600 updates, input keyed to updates, against the plain control with levels from memory):

| Variant | Penalty | Lockstep |
|---|---:|---|
| Publisher at 28 MHz | -4.79% | to update 167 |
| Publishers patched to copy tiles (+40 T a glyph cell), commit after the wait | -3.20% | to 174 |
| Same, no build (commit after the wait only) | -3.03% | to 168 |
| Publisher patch alone | -0.14% | 600 |
| Composition hooks alone | -0.05% | 600 |
| Release: scenery written into the glyphs, build and commit before the wait | +0.51% | to 174 |

A second input seed gave -0.87% over 220 updates (quiet +3.34%, busy -2.15%, lockstep to 231, 49.82 interrupts a second on both). Its longest gap between interrupts was 60.8 ms against 40.5 ms: two interrupts in a row lost in the kernels' DI windows, which the first seed's original also showed (60.8 ms on both).

The release adds nothing after the wait. Its build runs between the composition and the wait at 28 MHz with interrupts on (158,000 T at 28 MHz an update in the simulator, so it overruns the shortest slacks); the game's own publishers run unchanged. Interrupts taken 42.71 a second against 42.66; quiet third +0.01%, busy third -0.02%. Lockstep ends near update 174 in every variant that changes the update's timing (the game's random numbers follow its interrupt count).

## Design

- Composition hooks (3.5 MHz, a few hundred T each): `h_pass` at both walkers (LD IX,$BEB4) resets the actor list; `h_kern0-3` at the kernels' CALL $E47A record the actor, its glyph pointer IY, the graphic HL and the mirror operand. Nothing else runs inside the composition.
- `h_sync` ($CCCE, CALL $FF21), `h_syncs` ($CDC3, scroll step 1), `h_pub2` ($CE1A, the publish after a scroll) build then commit, then the game's wait or publisher runs as before. `h_sync10` / `h_sync12` ($CDD5, $CDE7) recommit the same patterns at the next scroll windows.
- Build, work page 25 at slot 4 then slot 2 (the interrupt routine only touches slots 5-7; IX is never changed with interrupts on: the music player reads the interrupted IX): each actor's rectangle again from its record; per glyph its tile, map cell and the glyph of the latest earlier actor in that cell (its base); per actor row the owned (NOT mask OR ink) and ink bits after mirror and shift (Z80N MIRROR, BSRL); every final glyph cell in the window into its 16x16 tile; per pixel the chain glyph, base, ...: owned ink = the glyph's ink and bright ($6B00), owned paper = the scenery tile's paper and bright; 4-bit patterns into the half of pattern memory no sprite shows; then every final glyph in the window gets its tile's pixels and attribute, so the publishers copy scenery to the ULA.
- Commit: up to 64 sprites (16x16, 4-bit, palette 1-15 = the 15 Spectrum colours, 8 = black), the rest hidden, the sprite layer on. `h_cls` ($C869, every screen clear: title, level choice, game over) turns the sprite layer off. `h_pause` / `h_resume` clip the sprites above the PAUSED line (row 23).
- Colours: every figure keeps the game's own colour for it (IX+9: Monty white, the enemies their own). A figure's holes show the scenery's paper as in the original (black on the black levels, blue on the sky), at the scenery's brightness: the clash fix also removes the bright box a bright figure drew round itself.
- Boot: the converter's start-up tail sits at $5D88 (BASIC's dead stack at the tape entry, later the scenery map); it jumps to `boot_resume`, which puts the snapshot's 80 bytes back and enters $CC25, so no recording can read a tail byte.
- Memory: hooks 2,310 bytes in alt ROM images 0 and 1 at $2000; work page 25; levels in banks 16-25; no extra game RAM. DMA is not used: the build computes pixels, the upload is 128 bytes a tile from the CPU.

## Results

| Check | Result |
|---|---|
| Differential, five level sections (199,857 frames) | 54,404 pictures, 44,811,028 owned pixels and 1,658,473 published glyph cells as scenery equal to the owner model and the original screen; registers but R, memory, MMU, speed and stack equal at every event; four level loads equal to the tape's levels. |
| Differential, game over (15,088 frames) | 208 pictures, 99,988 owned pixels, the clears with sprites shown; zero differences. |
| Unit and negative controls | 47 changed site bytes refused; 124 hook cases at the four CPU speeds; the clear with all 128 sprites shown; a blank ink table gives 374 failures and a skipped scenery phase 743 in 1,500 frames. |
| ROM paths | Every recording: no ROM byte used; no read of a start-up tail byte (boot_resume restores them). |
| JNext pace | +0.51% and -0.87% (two input seeds, above). |
| JNext flicker | Frames 1200-1499: no out-of-step, vanished, attribute or transient frames; 1.04 picture changes a game update (original 0.96). |
| JNext soak | 15 emulated minutes each: no freeze, loop or crash; 1,645 / 1,508 distinct pictures of 1,801 (build / original); four levels reached. |
| NXC 1.1 | The level loader in the start: 30,393 bytes (notes carried from 1.0), MD5 `509db567636d6dd8c635f0556984a798`; applied with the fix on it gives the sprite build byte for byte; with the fix off it writes the tape start and the five levels, delivery_tests pass on it. JNext, fix off (the plain .nex from jattree/nxc#22 `--original`), 2026-12-01: Klondike from memory at frame 1,010, Orient at 3,362, no ROM LD-BYTES, the game updating every 3 frames to frame 12,000. |
| NXC | `Impossamole (1990)(Gremlin Graphics Software).nxc`, 28,969 bytes, MD5 `dc30eead76e39a4a9dff0e1ba9e65cb5`; 47,905 start bytes and the five levels from the tape, 849 carried; all eight cheat selections rebuild the build with those cheats byte for byte. |
| OverSpec | From the nxc menu: three cheats off, the loading picture while patching, title, level choice, PRESS FIRE, play (Monty and the bird pass behind the tree trunk), GAME OVER with no figures left, the title with LAST SCORE. |

Rebuild: `python -m nexclash.impossamole START.z80 TAPE.tzx -o OUT.nex` (`--plain` for the control). Plain control MD5 `6efa5ef1570236a18b16e36b1ce6d000`, sprites `5f705c8398ed2c168792661d1b4edf21`. Full check: `selftest.py --game impossamole --verify --stamp`: PASSED and stamped 2026-11-30 (7 checks, boot OK) on checkout 6111909c plus this work.

## Cheats

| Menu | Bank 0 change | In play (same inputs, recorded or replayed) |
|---|---|---|
| Infinite energy (archive POKE 53432,0) | $D0B8 1 to 0: the operand $D0B4 subtracts on contact | Level 1 archive: 35 of 35 contacts cost a point off, 0 of 35 on; shots still cost 1 (4 of 4). Idle run: 108 contacts, energy stays 18, no death. |
| No damage from shots (new) | $F638 SUB B to NOP: a shot hit at $F635 subtracts the shot's damage | Level 1 archive: 4 shots cost 0 instead of 1 each; contacts unchanged. |
| Infinite lives (new) | $CD03 JR Z,$CD10 to NOP NOP: every death takes the extra-life branch (energy +50) | Idle run: 5 deaths, 5 continues, no game over (off: game over at frame 787, title at 1,918). |

All three start off. The extra life itself ($FE20) comes from a pickup ($E7B1, $EACA). Prior publication of the two new cheats is unknown.

## Hardware checklist

The loading picture while patching; the cheats menu; keyboard and joystick choice; all five levels from the level choice; scroll steps (figures move with the scenery, no tearing when the sprites switch mid-frame); figures behind trees, posts and bushes; two figures crossing; pickups and shots; pause (H) and resume; GAME OVER, the title with LAST SCORE, a second game; a finished level, the next level from memory; each cheat; speed and music against the original; no stale sprites after a clear (OverSpec and a physical Next).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

- [card detect.pacing-structure §Recognise] Interrupts missed in the game's own DI windows set this game's pace: 300 T added after the frame wait made it 3% faster, the same work before the wait +0.5% (table above).
- [local: Impossamole publishers] Writing each published glyph's scenery tile into the glyph lets the unchanged publishers write a clean ULA; patching them cost 40 T a cell and moved the pace.
- [local: Impossamole composition] Each actor's rectangle and earlier glyphs come back from its record after the pass, so the composition keeps only a graphic-pointer hook.
- [local: Impossamole cheats] The archive's Infinite energy covers contacts only; shots have their own path at $F635.
- [local: Impossamole verifier] The checkpoint model must carry the build's scenery glyphs into the next publish and scroll events, or the ULA check fails on the original's glyphs.
- [doc docs/NXC_PATCHES.md §2. A tape target] A multiload's level change can become a start loader without free main RAM: a trampoline over the dead prompt bytes maps an unused 128K bank into slot 1 and the loader copies through slot 0 (Impossamole 1.1).

## Friction

- reuse: [local: owner and runtime models] `impossamole_verify.Oracle` keeps the probe's owner model; the run folder's `owner_model.py` and `cheat_probe.py` answered game-specific questions.
- retries: [local: the pace follows this game's DI windows] Five JNext variants found what moved the pace (table above).
- environment: [none: the reference files, JNext, OverSpec and the pinned assembler were available]
- hand-rolled: [local: Next model] The verifier's MMU, alt ROM and sprite-port model is engine code; hooklib.NextModel has no MMU paging.
- scratch: [local: run folder s2] Probes, experiment builds and JNext outputs stay in the run folder.

## Technique use

- patch.pixel-ownership: used as the reference (an owner per pixel from the original's operations); the runtime keeps per-glyph owned and ink bits and an earlier-glyph chain instead of planes.
- detect.pacing-structure: helped; amended (r3) with the missed-interrupt case.
- verify.update-locked-pace: used for every variant above.
- verify.frame-layer-capture: used for 300 fields of level 1 play.

## Stage log

- 2026-11-28, stages 0 and 1, about ten minutes, one owner brief. Used checkout 3f3f1446. Stopped at renderer feasibility after measuring the failures of the two simple overlays.
- 2026-11-30, stages 1 (feasibility) to 3, about seven hours, roughly 260 tool calls, no owner rounds. Owner model against runtime model on all levels, glyph-cell sprite renderer, levels from memory, three cheats, JNext pace / flicker / soak, NXC and OverSpec, test copy, verify and stamp. No source refresh: knowledge is from main at 6111909c (no Git writes in this session).
- 2026-12-01, tape start (NXC 1.1), one session: our own level loader in the start (trampoline at $D638, loader in bank 3), delivery_tests in auto, package and selftest, JNext fix-off run to the second level load. Checkout origin/main ed5070ce.

## Lesson use
- [none: only "New feature" lines were added]
