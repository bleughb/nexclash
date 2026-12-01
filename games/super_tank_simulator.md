# Super Tank Simulator (Code Masters, 1989, 48K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.routine-removal`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.iff-safe-read`, `patch.display-atomic-switch`

## Next session
Stage: 4 (hardware)   State: 1.0 published (OverSpec good, 2026-11-30); 1.1 (feeder in the start: the fix off
runs without a tape) built 2026-12-01, not published or on hardware
Inputs (private, nexclash-upstream/reference-local/super_tank_simulator): the TOSEC .tap, the .pok,
super_tank_simulator-start.z80, super_tank_simulator-loaded.z80, super_tank_simulator_loading.scr,
super_tank_simulator-bot.rzx, super_tank_simulator-hiscore.rzx (MD5s below); the owner's two painted sheets (their
MD5s are in docs/profiles/super_tank_simulator_colours.json)
Branch: add-super-tank-simulator   Commit: the maintainer's   Checks: selftest --game super_tank_simulator --verify
--stamp, doccheck, JNext pace / flicker / soak
Pending user answers: none
Start with: the owner's hardware notes
Read: "Design", "Build", "Verification", "Hardware checklist" below
Open: 1.1 to jattree/nxc (owner's OK) and hardware; the painted scenery round (Layer 2, notes below); rapid fire
left out (the menu holds 4 toggles)

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Super Tank Simulator (1989)(Codemasters).tap (TOSEC; the patch target) | 44,848 | 3ae7b167f53fc2e0e2bd45bb48cbd5d0 |
| the same .tzx (TOSEC; same blocks) | 44,879 | 29053f51588f2b774172f63c0b1a2afb |
| the same .z80 (TOSEC; a title-menu snapshot) | 35,712 | d7a367271a67f51b5750db389f5068bd |
| Super Tank Simulator (1989)(Code Masters Ltd).pok (2011 Super Collection, the archive cheats) | 52 | 77638ddbf4fbe3d6c925b8c83e95ce9f |
| super_tank_simulator-loaded.z80: `tap2sna.py TZX` (SkoolKit 10.1), the tape loaded to its end, title menu, PC 0xA007 | 35,777 | 99470652edf60d1fa4afcec9cd02bd82 |
| super_tank_simulator-start.z80: `tap2sna.py --tape-stop 5 --start 24576 TZX`, the BASIC loader at the 62-byte loader's entry | 1,481 | 4043b03c0cd83a6efc95f597393f4873 |
| super_tank_simulator_loading.scr: the SCREEN$ block (data at .tap offset 191) | 6,912 | 6148a66b5d9c16a4087d4ee69ad1a279 |
| super_tank_simulator-bot.rzx: 3 episodes, 13,117 frames (the survey analyses 13,120) | 272,205 | 6ae0d00c92975fce993f29ff00adb65e |
| super_tank_simulator-hiscore.rzx: 1 segment, 2,946 frames (stage 2, run folder scripts/segD.py): from segment B's end with the two POKEs put back and the score set to 1,500 (a test state: the beam found no score past 900 at the fortress), three deaths, GAME OVER, the high-score entry (N, X, C, ENTER), the table, the title, a new game | 616,347 | f0e6ba57de07936261ff6fb0fcbab86e |

## Original release and tape (stage 0)
TOSEC holds one release, the 1989 Code Masters tape (the .tap and .tzx load the same memory; the TOSEC and archive
.z80 files are title-menu snapshots of the same code). BASIC `CLEAR 24575: LOAD ""CODE: RUN USR 24576`; a 62-byte
loader at 0x6000 clears the screen and loads the SCREEN$ (to 0x4000) and the plain main block (35,764 bytes to 0x6F40)
with ROM LD-BYTES, then JP 0x9045. The third block (1,972 bytes) is read only on a 128K machine (0x9AFD pages bank 4
through 7FFD and reads 0xFD4E back; then 0x9060 loads it into bank 4 for its tune): the 48K NEX locks 7FFD, so the
game never asks for it. Loading picture: the SCREEN$ block, .tap offset 191.

## Facts (stage 0, stage 2 additions)
- Survey (13,120 frames, no desync): one unreached CALL, 0x9FDB -> 0xA745 (the screen wipe, not a figure path). Known
  code: none (kb entry docs/kb/games/super_tank_simulator.json).
- 48K, IM 2 (I 0xFE, handler 0xFDFD -> 0x9BFD): DI, every note played with ROM BEEPER, EI, RETI; 85% of interrupts
  taken (notes and the blit hold them off). Unlocked: the main loop 0x90D0 runs every 3 to 8 frames, its CPU time.
- No reader of figure pixels; the hit tests 0xCDEA compare coordinates. No LD A,R / LD R,A in the main block.
- The game's options: CONTROL keyboard (default) / Sinclair joystick / Kempston (found on the Next: port 0x1F reads 0
  when idle). No colour option. Z during play returns to the title. Records: objects 0xD1CF (10 x 12), shells 0xD8F6
  (8 x 8), the player's shots 0xD8D6 (4 x 8); player 0x8FB8 / 0x8FB9, heading 0x901A (16 = exploding), lives 0x8FB4,
  score 0x8FB1-0x8FB3 (BCD), level 0x8FB5.

## Rendering model
- Back buffer 0x5E00-0x6F3F, 168 rows of 23 bytes (0xCA0F: 0x5E00 + 46 * y + x / 4, y and x clamped to 0-0x54 and
  0-0x5C; visible rows 24-167, columns 3-22). A figure at the bottom clamp writes up to 0x6F43 (descriptor 0x6F40).
- Figures: the masked plotter 0xCA77 (DE descriptor: mask pointer, flag, 72 picture bytes inline or, flag 1, a picture
  pointer with rows backwards; 0xC86F set = the second picture; HL buffer; A 24 rows, B 3 bytes, C bit 0 the 4-pixel
  shift); stores 0xCAA7, 0xCB10, 0xCB13, 0xCB3D. Callers: 0xC95E (objects), JP 0xC841 (the player). Shots and shells:
  0xD956 (4 rows of one byte), stores 0xD972, 0xD97A, 0xD994, 0xD99C. They carry no colour: a figure shows the ink of
  the cell it stands on (black on the desert, blue in the wire bands, red at the brick base): the clash.
- Save-under: each update 0x912F saves the bytes under the player, objects and shots, 0x911D draws them, the blit runs,
  0x9126 restores. All saves come before all draws: outside that window the buffer holds scenery only.
- Copiers: 0x946E (the blit, 144 rows of 20 LDI and the attributes, ends at 0x951D; its 0xD617 path fills the play
  area's colours, the front view's hit flash), 0x944A (the menu's pixel copy), 0xA745 (wipes). 0xABAF clears the buffer.
- Scenery: 8 x 8 tiles at 0xABF8 (overhead, levels 1 / 3 / 5 / 7) and 0xB1E0 (front view, 2 / 4 / 6 / 8), 4 x 4
  metatiles at 0xB3E0 / 0xBD40, per-level colour tables (0xAABA, 6 bytes a level; 255 bytes to 0xF600), classes 0xF500
  (the collision map 0x89BC), maps of 9 metatiles a row; the front view scrolls two bands in 4-pixel steps.
- Figure shapes: 69 descriptors, 85 pictures (the owner's sheet lists them); the recording draws 75.

## Recording (machine-played; none exists in the RZX archive)
A look-ahead beam over saved machine states (run folder scripts/beam.py, segC.py): segment A (4,336 frames, no POKEs,
the desert), B (6,200 frames from A's end with the archive's Infinite Lives and Immunity POKEs: the front view, level
3, the blue fortress, 900 points), C (2,581 frames from A's end, no POKEs: three deaths, GAME OVER, the title, a new
game). Not reached: levels 4-8, pickups collected, the Kempston path; the high-score entry is in the stage 2 recording
super_tank_simulator-hiscore.rzx (Inputs).

## Cheats (archive .pok; checked in the code and in play)
| Name | POKE | Original | Code | In play |
|---|---|---|---|---|
| Infinite Lives | 0xA24C = 0 | 0x01 | the operand of `SUB 1` on the lives | 1,500 frames: lives stay 3 (3 -> 0 without) |
| Immunity | 0xCE07 = 0xC3 | 0xC2 | `JP NZ,0xCE3F` -> `JP` in the hit test: shells and contact skipped | 0 explosions |
Both are .nxc toggles the installer writes over their checked originals after the main block loads (a tape target's
trainers cannot reach the game code). New (not in the archive), checked in play: Start at level 2 (0xABF7, the last of
the start values 0xAB6D copies, 1 -> 2: the game opens in the front view; 3 would open level 3; run folder
s2/levelcheat.py), a toggle. Rapid fire (0x93C7 `RET NZ` -> NOP, the reload 0x93D2 4 -> 1: fire held gives 124 shots
in 1,000 frames against 50 tapped in the original; s2/rapid.py) is left out: the menu holds 4 toggles.

## Design (approved 2026-11-29: the owner's answers)
1. Sprites: every plot of the masked plotter 0xCA77 and of the shot plotter 0xD956 (the player, enemies, aircraft,
   emplacements, pickups, explosions, the gunsight, the opening transport, shots and shells).
2. Default colours: one per figure kind, as on the approved sheet Super_Tank_Simulator_PAINTING_SPRITES.png (copied
   again from the owner's folder before the build: MD5s in docs/profiles/super_tank_simulator_colours.json); black
   lines and mask holes kept; no white outline.
3. Enhanced colours: a menu choice (the .nxc's colours line), off; per pixel from
   Super_Tank_Simulator_ENHANCED_PAINTING_SPRITES.png (the `_previous` sheet is rejected, never read).
4. Scenery (changed 2026-11-29 by the owner): A, a "Military scenery" option, off, recolours the play area's scenery
   and the panel through the Next's palette; B, a painted Layer 2 scenery, is a later round: Layer 2 stays unused.
5. Standing rules: the loading picture while patching; every archive cheat checked and offered, off; a new cheat;
   the second tape block served from memory (moot on the 48K build: the game never asks for it); the recordings reach
   game over, the high-score entry, level ends and the title; pace held.
Depth: figures in plot order, the later on top (higher sprite number); the original's last opaque writer wins too.

## Feasibility
- Pacing (card detect.pacing-structure): unlocked, the update is its CPU time (3-8 frames). So the plotters keep
  running at 3.5 MHz and only their stores change: `LD (HL),A` -> `CP (HL)` (1 byte, 7 T, one read cycle at HL; the
  flags after each store are dead) and, at 0xD99C
  whose flags live on to the caller, `LD B,(HL)` (B is POPped at once). The hooks add list and show work at 28 MHz.
- Removal experiment (card detect.routine-removal; s2/removal.py): the eight figure stores replaced: game RAM
  outside the buffer, stack and sites equal at 13,086 of 13,120 frame ends (34 at 0x6F41 mid-update, the overrun
  restored); no desync. Control (tile-class writes 0x99BD / 0x9A55): differs from frame 281, desync at 800.
- Screen readers (card detect.gameplay-screen-readers): none of figure pixels; the hit tests compare coordinates.
- DMA / DDMA (docs/DDMA.md): a show writes at most 280 attribute bytes and uploads a 512-byte shape only when not
  cached; zxnDMA would save under 0.1% of a frame and add core gating: the CPU route only (no core requirement).

## Build (asm/super_tank_simulator_hooks.asm, nexclash/super_tank_simulator.py, docs/profiles/super_tank_simulator.json)
- Start: the tape's loader (super_tank_simulator-start.z80, PC 0x6000). Alt ROM image 1 = Sinclair's ROM with
  `JP t_feed` at LD-BYTES 0x0556 (patch.altrom_low) + 774 bytes of hooks at 0x386E. t_feed copies the SCREEN$ (page
  32) or the main block (pages 33-37: banks 16-18 from the player's tape) to IX and leaves what LD-BYTES leaves (IX past
  the data, DE 0, H 0, A 0, F 0x93, AF' the flag and LOAD carry, the border, EI); after the main block the installer
  checks all 15 game sites against their original bytes, writes them (none on any difference), then the options. Tail
  at 0x8840 (the main block's load writes it first; no recording touches 0x883F-0x8912).
- Tape start (TAP1, fix on and off; docs/NXC_PATCHES.md 2): the start + feed_code (t_feed without speed macros and
  installer, 110 bytes) at 0x5E00 + CALL 0x5E00 over the loader's CALL 0x0556 at 0x6034; installer in SIT1, builds
  unchanged. 0x5E00 is the back buffer, which the clear 0xABAF writes first. The plain .nex's tail at 0x5B00: untouched
  in both recordings and a 600-frame run from 0x9045 (`scan`). delivery_tests: 0x6000 to 0x9045 with no LD-BYTES as
  tap2sna's load (registers but F, HL, R), then on to 0xABBC all RAM equal; negatives: no CALL, a page off.
- Hook page = Next page 26 at slot 2 while a hook runs, interrupts off: the list, the descriptor hash (open
  addressing), the atlas index, the shape cache, the site table, shot patterns, both sprite palettes, the ULA+ palette,
  755 bytes of code. Every hook keeps the registers, reads IFF twice, keeps the caller's NR 7, runs at 28 MHz. R is
  not preserved (the game never reads it).
- t_plot (0xCA77): descriptor and selector -> atlas entry; listed with X (from 0xC7BB) and Y ((address - 0x5E00 -
  column) / 46); the four stores CP (HL), or LD (HL),A when the atlas lacks the descriptor or the list is full (drawn
  as the original). t_shot (0xD96E): the shot by its record and alignment.
- t_bend (0x951D, the blit's end) and t_b2 (0x944A): the show: each shape in one of 31 cached slots of four 4-bit
  16 x 16 patterns (shots resident in slot 0); a missing shape replaces the slot shown longest ago, never one shown now
  or last time; every attribute in one burst (4 sprites a figure, 1 a shot), the rest hidden. t_clr (0xABAF) and
  t_wipe (0xA745) hide every sprite.
- Atlas: 85 pictures (69 descriptors) from the descriptors' bytes as the plotter reads them, 4 shot pictures from its
  immediates; 9 palette rows (0 clear, 1 black, 2-15 pairs of Default and Enhanced colours); pages 40-45. Default and
  Enhanced differ only in the sprite palette. `python -m nexclash.super_tank_simulator colours SHEET_DIR` re-reads
  the sheets into docs/profiles/super_tank_simulator_colours.json.
- Military scenery: the installer sets FLASH on every cell outside the play area (never written by the game) and
  turns ULA+ on, palettes 0 / 1 the Spectrum's, 2 / 3 the military set; t_attr (0xAA56) sets FLASH on the level's 255
  tile colours at 0xF600. Scenery and panel use 2 / 3; title, LEVEL, GAME OVER text and the hit flash keep 0 / 1. The
  game reads neither (it never uses FLASH).
- Memory: banks 5, 2, 0, 10 (stub), 12-13, 16-18 (tape), 20-22 (atlas): a 1MB Next has it.

## Scenery recolour (option "Military scenery", approved 2026-11-29 as proposed)
Proposal picture and the colour list: the owner's folder "Super Tank Simulator colours" (Scenery recolour
proposal.png, README.txt). Next 8-bit values, palettes 2 (FLASH) / 3 (FLASH + BRIGHT), ink then paper 0-7:
normal ink 00 49 84 85 70 52 B1 96, paper 00 49 84 85 4C 52 B1 96; bright ink 00 6D A8 A9 D9 FE F9 DA, paper 00 72 A8
A9 70 97 D5 DA (nexclash/super_tank_simulator.py SCENERY).

## Painted scenery round (B, later; Layer 2 kept free)
- Exported 2026-11-29 (folder "Super Tank Simulator scenery", READY.txt): tiles by level colour set, layout JSON,
  each level rebuilt from the tiles (median 97-99% of recording pixels equal), the panel and font.
- Needs Layer 2 (3 banks), the tiles at 8 bpp (about 32K); a renderer following the tile draws (0x9AB0), the scroll
  passes and 0xABAF. Frame time from the blit (about 55,000 T of LDI) copied at 28 MHz (patch.pace-limiter).

## Verification (selftest --game super_tank_simulator --verify --stamp)
- Both recordings, each segment from its own snapshot: at every hook site the original and the patched code from the
  same state to the same return (a shot: past the caller's POP BC): registers but R and T, all RAM but the sites, the
  figure's own buffer bytes and the dead stack; the patched plot leaves the buffer as it was (an unlisted figure draws
  as the original); each figure against the original plot rerun on its bytes filled 0x00 and 0xFF (ink, black, holes;
  a figure at the bottom edge on its bytes below 0x6F40); each show's sprites as listed (position, palette, the slot's
  patterns = the atlas) and every opaque sprite pixel against the original's screen after its blit; all sprites hidden
  at clears and wipes; the alt ROM never written; no upload into a shown pattern.
  bot (13,117 frames): 12,942 plots exact (141 at the bottom edge), 1,024 shots, 2,345 shows (13,960 figures), 13
  clears, 11 wipes, 4 tile-colour copies. hiscore (2,946): 1,277 plots, 57 shots, 349 shows (1,333 figures), 6 clears,
  6 wipes, 1 menu copy. IDENTICAL.
- Three plots first returned IFF off: they began within a frame's first 32 T, where SkoolKit's LD A,I reads IFF off
  (the NMOS quirk) and an event, taking no interrupt, read it off twice; events now run with that window closed.
- Loader (both builds, with and without NEXLOAD): boot -> loader -> fed blocks -> installer -> 0x9045: all RAM as
  tap2sna's own load with the sites written, FRAMES and the dead stack apart; registers but F (the ROM's CP 1: 0x93),
  HL (H 0, the ROM's parity) and R. ROM paths (every build, both recordings): pass; tail never read before written.
- Unit cases: every hook at 4 speeds, IFF on and off; an unknown descriptor; the list full; the cache full; a clear and
  a wipe with 128 sprites shown; the scenery option's FLASH; the installer in all 32 option combinations (sites,
  cheats, palette, ULA+'s 130 port writes, the panel) and with a site changed (nothing written).
- Negative controls (each caught): the stores left on; Y two lines low; old sprites not hidden; the clear keeping the
  sprites; the tanks' pictures with their halves swapped.

## Play checks (JNext, docs/CHECKS.md; profile checks/super_tank_simulator-play.json in the run folder)
- Pace (`python -m nexclash.pace`, sprites against the plain build, probe 0x946E, input keyed to updates, seed 1;
  lockstep on position, score and lives): +1.29% over 200 updates (quiet third +1.14%, busy +1.37%, worst window
  +1.70%); game state equal at every update to 218; hooks 0.65 ms an update; interrupts taken 49.82 a second in both.
  Warning explained: the longest interrupt gap 59.9 ms against the original's 39.9 (lesson below).
- Flicker (frames 2400-2699): no flicker (0 out of step, 0 vanished, 0 one-frame transients, 0 attribute flashes;
  1.08 picture changes an update, the original 1.21).
- Soak (15 emulated minutes each, seed 1): no freeze, loop or crash; 1,524 distinct pictures of 1,801 (the original
  1,490); the sheet shows play.

## NXC and test copy
- 1.1 (2026-12-01, unpublished): `--start` the tape start; 558 bytes in 18 sites; all combinations rebuilt; fix off
  = tape start + blocks. jattree/nxc#22 `--original` in JNext: 0x9045 at frame 517, no ROM LD-BYTES, play.
- `python -m nexclash.super_tank_simulator nxc REFERENCE_DIR BUILD_DIR OUT.nxc [PATCH_BY]`: base _sprites.nex, the
  TOSEC .tap, --tape-bank 16..18; Enhanced as the colours line; toggles Military scenery (display), Infinite lives,
  Immunity, Start at level 2 (logic); build_screen = .tap offset 191. All 31 combinations rebuild exactly.
- OverSpec captures from the nxc menu (--headless --ui-script): menu, loading picture, title; level 1, the front view
  (option 6), game over, each in three colour modes; the blue fortress on level 3 (options 4-6 and an open-loop zigzag
  drive, 3 of 8 schedules reached it).
- OverSpec attract preview (previews/9434): the existing reel (segment A, desert play, no cheats) is kept; the hiscore
  recording is mostly deaths, game over and the name entry, not a better reel.

## Hardware checklist
Open the .nxc with the TOSEC .tap beside it on a Next (1MB). Check: the patch menu (options 2-6); the loading picture
while patching; the title; level 1: the cyan tank over sand and the blue wire bands, gun emplacements, jets, road
vehicles, shots and shells, explosions; nothing left on screen after a level end, game over or the menu; the front
view (option 6): the helicopter, the jeep, the gunsight, the red hit flash with the figures in their colours; level 3
(option 6 + 5, let the front view run out); Enhanced colours; Military scenery alone and with Enhanced (title and
GAME OVER text in the original colours); each cheat; GAME OVER and the high-score entry; speed and sound as the
original; F8 speed choices kept.

## Open
- Hardware: not tried (1.0 checked in OverSpec; 1.1 in JNext only).
- The painted scenery (Layer 2) round: the export is done, the painting is the owner's.
- Rapid fire: a fifth toggle needs the menu's limit raised (nxc TOGGLES_MAX 4) or one option given up.
- Later levels (4-8) are not in any recording: their tiles are exported and their figures are the same descriptors.

## Lessons
- [local: a random explorer cannot play this game] The stock recorder's random keys die in about 300 frames; a
  look-ahead beam over saved machine states plus a survival probe and backing up on dead ends played 4,336 frames
  without a death (observed; scripts in the run folder).
- [local: a poked segment is a new snapshot] A recording of several segments can carry a POKE in one segment's snapshot
  (Immunity, Infinite Lives) to reach further scenes and still replay in step (observed: no desync).
- [local: unlocked game, no lockstep counter] The game is unlocked and CPU-paced, so pace lockstep has no
  counter to read: measure the update period (3 to 8 frames) with a free run (observed).
- [local: SkoolKit's view(lo, hi) takes an end address] Passing a length returns nothing and breaks a search in a
  worker only (observed).
- [kb lesson.nop-stores-keep-timing: the figure stores as CP (HL), the last one as LD B,(HL)] A store whose flags live
  on to the caller needs a flag-neutral read of the same length and T: LD r,(HL) with r dead (0xD99C, B popped next)
  (demonstrated: shot events equal past the caller's POP BC).
- [kb lesson.sim-ld-a-i-window-in-events: three plot events] An event run without interrupts must close SkoolKit's
  LD A,I window (int_active): a hook entered in a frame's first 32 T reads IFF off twice (observed: 3 of 12,942 plots).
- [kb lesson.interrupt-pulse-in-original-di-window: the show after the blit] In a CPU-paced game with long DI windows
  (beeper notes, a 55,000 T blit) the hooks' time moves them, and two can meet: one more lost interrupt in 200 updates
  (59.9 against 39.9 ms); letting the interrupt in before the show did not change it and cost 0.3% (observed in JNext).
- [local: the menu holds 4 toggles] A colour set is the menu's colours line, not a toggle: Enhanced there left room
  for four toggles; rapid fire waits (observed: nxc make refused 7 toggles).
- [local: a tape target's cheats are installer options] With the game code fed from the tape, the archive POKEs must be
  applied by the installer after the load (as Seymour), never trainers on the start state (observed in the code).
- [local: a feeder that installs is split for the tape start] t_feed also ran the installer (enhancement), so the
  start holds its own RAM copy without it at memory the game clears first; the alt ROM keeps t_feed (observed: every
  build unchanged, delivery_tests and JNext fix-off pass).
- [local: tap2sna reads C:\ as a URL] SkoolKit 10.1 on Windows takes an absolute path for a URL (scheme c) and
  `-m skoolkit.tap2sna` does nothing; loader_reference calls main() in the reference folder with the bare name.
- [local: the fortress reached by trial, not by a replayed path] Open-loop zigzag schedules in OverSpec reached the
  blue fortress in 3 of 8 tries; the same keys with Military scenery on took another path (the game is CPU-paced, so
  a little hook time moves where a held key lands) (observed).

## Technique use
- detect.pacing-structure: helped (no wait in the loop: unlocked 3 to 8 frame updates; the stores kept, not skipped)
- detect.routine-removal: helped (the figure stores display-only; the class-map control left the recording)
- detect.gameplay-screen-readers: helped (no reader of figure pixels)
- patch.whole-altrom-image: used (with altrom_low: LD-BYTES 0x0556 to the feeder)
- patch.restore-speed: used (every hook; unit cases at four speeds)
- patch.iff-safe-read: used (every hook; the verifier's LD A,I window lesson)
- patch.display-atomic-switch: used (a slot shown now or last time never overwritten; one attribute burst)
- verify.update-locked-pace: used (JNext pace with lockstep on position, score and lives)

## Friction
- reuse: [tool nexclash.hooklib] NextModel under the verifier with an MMU; simpool for every event simulator;
  nextboot.boot carried the loader check to 0x9045 unchanged; the colour sheets' own checker read for the proposal
- retries: [local: the installer's unit case first watched ports through a replaced method the simulator had bound at
  set_tracer; the ULA+ writes appeared once the tracer was set again]
- environment: [none: OverSpec headless with --ui-script and JNext with the 26.11a card, as other runs]
- hand-rolled: [local: the tape .nxc chain is nexclash.super_tank_simulator make_nxc (TAP1 with tape banks, a colours
  line, toggles, build_screen)]
- scratch: [local: kept in the pilot run folder runs/super_tank_simulator/to-test/s2 (removal, export, proposal,
  OverSpec scripts) and checks/]

## Stage log
- 2026-11-29: stage 0 (original release, start state, machine-played recording, survey, intake, cheats, colour
  census), about 3 h, about 150 tool calls, 0 user rounds.
- 2026-11-29/30: stages 1-3 (design answers, scenery and panel export, removal experiment, engine, atlas from the
  sheets, Military scenery option, high-score recording, verifier, record, .nxc, OverSpec, JNext checks, test copy),
  about 5 h, about 300 tool calls, 3 owner messages through the coordinator.
- 2026-12-01: tape start (owner's three layers: the feeder in TAP1, the fix off runs without a tape), delivery_tests,
  the .tap as the record's tape set, NXC 1.1, JNext fix-off run; about 1 h, about 70 tool calls, 0 user rounds.
