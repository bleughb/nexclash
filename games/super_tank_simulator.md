# Super Tank Simulator (Code Masters, 1989, 48K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.routine-removal`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.iff-safe-read`, `patch.display-atomic-switch`, `patch.native-renderer-own-pages`, `patch.pace-limiter`

## Next session
Stage: 4 (1.3)   State: 1.3 release candidate + test build in test/Super Tank Simulator 1.3 nxb, not stamped (outputs
changed: bank 36 listed); 1.2 published   Inputs: reference-local/super_tank_simulator ("Inputs")
Branch: nxb-super-tank-simulator   Checks: the owner plays the 1.3 test build; then selftest --game
super_tank_simulator --verify --stamp, doccheck   Pending user answers: 1.3 on the Next
Start with / Read: "1.3", "Hardware checklist"

## New features
- New feature: Start at level 2 (option)

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Super Tank Simulator (1989)(Codemasters).tap (TOSEC; the patch target) | 44,848 | 3ae7b167f53fc2e0e2bd45bb48cbd5d0 |
| the same .tzx (TOSEC; same blocks) | 44,879 | 29053f51588f2b774172f63c0b1a2afb |
| the same .z80 (TOSEC; a title-menu snapshot) | 35,712 | d7a367271a67f51b5750db389f5068bd |
| Super Tank Simulator (1989)(Code Masters Ltd).pok (2011 Super Collection, the archive cheats) | 52 | 77638ddbf4fbe3d6c925b8c83e95ce9f |
| super_tank_simulator-loaded.z80: `tap2sna.py TZX` (SkoolKit 10.1), title menu, PC 0xA007 | 35,777 | 99470652edf60d1fa4afcec9cd02bd82 |
| super_tank_simulator-start.z80: `tap2sna.py --tape-stop 5 --start 24576 TZX` (the 62-byte loader's entry) | 1,481 | 4043b03c0cd83a6efc95f597393f4873 |
| super_tank_simulator_loading.scr: the SCREEN$ block (.tap offset 191) | 6,912 | 6148a66b5d9c16a4087d4ee69ad1a279 |
| super_tank_simulator-bot.rzx: 3 episodes, 13,117 frames | 272,205 | 6ae0d00c92975fce993f29ff00adb65e |
| super_tank_simulator-hiscore.rzx: 2,946 frames from segment B's end (POKEs put back): deaths, GAME OVER, the high-score entry, the title, a new game | 616,347 | f0e6ba57de07936261ff6fb0fcbab86e |
| Super_Tank_Simulator_SCENERY_TILES_PAINTED.png: the painted tiles (approved 2026-11-30) | 28,115 | 790b00833aaa08585b5ddb09354a417d |
| Super_Tank_Simulator_HUD_PAINTED.png: the painted panel, the play window see-through | 5,447 | 4e597b0393394469fec0fbb1043afe38 |
| Super_Tank_Simulator_HUD_FONT_PAINTED.png: the painted font, 70 glyphs | 2,387 | b11758175b69a493c0bb3483544d47be |
| Super_Tank_Simulator_SCENERY_TILES_layout.json (the export's, 2026-11-29) | 167,024 | cc27a4fc3633dab156346379a3896b14 |
| Super_Tank_Simulator_HUD_layout.json (the export's) | 10,012 | 21f3fae0746b0de3c08f118e8b37df6b |

## Original release and tape (stage 0)
TOSEC holds one release, the 1989 Code Masters tape (.tap and .tzx load the same memory). BASIC `CLEAR 24575: LOAD
""CODE: RUN USR 24576`; a 62-byte loader at 0x6000 clears the screen, loads the SCREEN$ (0x4000) and the main block
(35,764 bytes to 0x6F40) with ROM LD-BYTES, then JP 0x9045. The third block (1,972 bytes) is read only on a 128K
machine (0x9AFD probes bank 4): the 48K NEX locks 7FFD, so the game never asks for it.

## Facts (stage 0, stage 2)
- Survey (13,120 frames, no desync): one unreached CALL, 0x9FDB -> 0xA745 (the wipe). Known code: none (kb entry
  docs/kb/games/super_tank_simulator.json).
- 48K, IM 2 (I 0xFE, handler 0xFDFD -> 0x9BFD): DI, each note with ROM BEEPER, EI, RETI. Unlocked: the main loop
  0x90D0 runs every 3 to 8 frames, its CPU time. No reader of figure pixels (the hit tests 0xCDEA compare
  coordinates); no LD A,R / LD R,A.
- Controls: keyboard (default), Sinclair, Kempston; Z during play returns to the title. Records: objects 0xD1CF,
  shells 0xD8F6, shots 0xD8D6; player 0x8FB8 / 0x8FB9, heading 0x901A, lives 0x8FB4, score 0x8FB1-0x8FB3, level 0x8FB5.

## Rendering model
- Back buffer 0x5E00-0x6F3F, 23 bytes a row (0xCA0F: 0x5E00 + 46 * y + x / 4); the window is rows 24-167, columns
  3-22. A figure at the bottom clamp writes up to 0x6F43.
- Figures: the masked plotter 0xCA77 (DE descriptor, HL buffer, A 24 rows, B 3 bytes, C bit 0 the 4-pixel shift;
  0xC86F the second picture; stores 0xCAA7, 0xCB10, 0xCB13, 0xCB3D); shots 0xD956 (stores 0xD972, 0xD97A, 0xD994,
  0xD99C). No colour of their own: the clash. Save-under: 0x912F saves, 0x911D draws, the blit, 0x9126 restores.
- Copiers: 0x946E (the blit, 144 rows of 20 LDI and the attributes, ends 0x951D; its 0xD617 path the front view's
  hit flash), 0x944A (the menu's copy), 0xA745 (wipes, rows by 0xA8D9). 0xABAF clears the buffer.
- Scenery: 8 x 8 tiles at 0xABF8 (overhead, levels 1 / 3 / 5 / 7) and 0xB1E0 (front view, 2 / 4 / 6 / 8), drawn by
  0x9AB0 (8 LDI, stride 23) from 0x9975 / 0x9A17; metatiles 0xB3E0 / 0xBD40; colour tables 0xAABA; maps of 9 metatiles
  a row. The overhead view moves the buffer down 4 rows (0xCCFF) and a byte sideways (0xCC8D / 0xCBEF); the front
  view shifts its two bands 4 pixels (0xCBFA, RLD); the text printer 0xA3B5 / 0xA419 prints into the buffer
  (title, LEVEL, GAME OVER) or the screen (the score strip, rows 21-22).

## Recording (machine-played; none exists in the RZX archive)
A look-ahead beam over saved machine states: segment A (4,336 frames, the
desert), B (6,200 frames from A's end with Infinite Lives and Immunity POKEd: the front view, level 3, the blue
fortress), C (2,581 frames from A's end: three deaths, GAME OVER, the title, a new game). Not reached: levels 4-8,
pickups, Kempston; the high-score entry: super_tank_simulator-hiscore.rzx.

## Cheats (archive .pok; checked in the code and in play)
| Name | POKE | Original | Code | In play |
|---|---|---|---|---|
| Infinite Lives | 0xA24C = 0 | 0x01 | the operand of `SUB 1` on the lives | 1,500 frames: lives stay 3 (3 -> 0 without) |
| Immunity | 0xCE07 = 0xC3 | 0xC2 | `JP NZ,0xCE3F` -> `JP` in the hit test: shells and contact skipped | 0 explosions |
Toggles the installer writes over their checked originals after the main block loads. New: Start at level 2 (0xABF7,
the last of the start values 0xAB6D copies, 1 -> 2; s2/levelcheat.py). Rapid fire (0x93C7 `RET NZ` -> NOP, 0x93D2 4
-> 1; s2/rapid.py) is left out: the menu holds 4 toggles.

## Design (approved 2026-11-29: the owner's answers; scenery 2026-11-30)
1. Sprites: every plot of 0xCA77 and 0xD956 (player, enemies, aircraft, emplacements, pickups, explosions, the
   gunsight, the opening transport, shots and shells).
2. Default colours: one per figure kind (the approved Super_Tank_Simulator_PAINTING_SPRITES.png); black lines and
   mask holes kept; no white outline.
3. Enhanced colours: the .nxc's colours line, off; per pixel from Super_Tank_Simulator_ENHANCED_PAINTING_SPRITES.png.
4. Scenery: A, "Military scenery" (1.0), a ULA+ recolour of the scenery and panel; B, "Painted scenery" (1.1, the
   painting approved 2026-11-30: "That one looks good"): the owner's painted tiles, panel and score strip on Layer 2.
   The menu holds 4 toggles, so Painted scenery took Military scenery's place (the owner compared the two and chose
   the painting); Military scenery stays in the build (hook-page byte 0xF1) with no menu line.
5. Standing rules: the loading picture while patching; every archive cheat offered, off; a new cheat; the
   recordings reach game over, the high-score entry, level ends and the title; pace held.
Depth: figures in plot order, the later on top.

## Feasibility
- Pacing (detect.pacing-structure): unlocked, the update is its CPU time; the plotters stay at 3.5 MHz, only their
  stores change: `LD (HL),A` -> `CP (HL)` (same length, T and read cycle; flags dead), at 0xD99C `LD B,(HL)`.
- Removal (detect.routine-removal; s2/removal.py): the eight stores replaced over the bot recording: game RAM outside
  the buffer and the stack equal at 13,086 of 13,120 frame ends (34: 0x6F41 mid-update, the original's overrun);
  control (the tile writes 0x99BD / 0x9A55) desyncs at frame 800. The figures' pixels are display-only.
- DMA (docs/DDMA.md): 1.0's show uses the CPU (zxnDMA would save under 0.1%); 1.1's Layer 2 work ordinary zxnDMA; the
  3.03 blitter's 2D copy left out (OverSpec froze The Great Escape on it).

## Build (asm/super_tank_simulator_hooks.asm, nexclash/super_tank_simulator.py, docs/profiles/super_tank_simulator.json)
- Start: the tape's loader (PC 0x6000). Alt ROM image 1 = Sinclair's ROM with `JP t_feed` at LD-BYTES 0x0556 + the
  hooks at 0x386E. t_feed copies the SCREEN$ (page 32) or the main block (pages 33-37, banks 16-18 from the player's
  tape) and leaves what LD-BYTES leaves; after the main block the installer checks all 15 sites, writes them (none on
  any difference), then the options. Tail at 0x8840.
- Hook page = page 26 at slot 2 while a hook runs, interrupts off, 28 MHz, registers, IFF and NR 7 kept; R not kept.
  t_plot (0xCA77) lists the figure (X from 0xC7BB, Y from the address) and sets the stores to CP (HL), or LD (HL),A
  when it cannot list it; t_shot (0xD96E) the shot. t_bend (0x951D) and t_b2 (0x944A) show: shapes in 31 cached
  slots (one shown now or last time never overwritten), every attribute in one burst. t_clr / t_wipe hide all.
- Atlas: 85 pictures (69 descriptors) + 4 shot pictures from the game's bytes; 9 palette rows (Default and Enhanced
  pairs); pages 40-45. `python -m nexclash.super_tank_simulator colours SHEET_DIR` re-reads the sheets.
- Military scenery: FLASH on the panel's cells and the level's tile colours (t_attr 0xAA56), ULA+ palettes 2 / 3 the
  military set (SCENERY in the module).
- Memory: banks 5, 2, 0, 10 (stub), 12-13, 16-18 (tape), 20-22 (atlas); 1.1 adds runtime pages 48-71, 1.3 bank 36 (the reader) and pages 74-81: a 1MB Next.

## Painted scenery (1.1, option 'painted')
- Layers: sprites over Layer 2 over the ULA (SLU). Layer 2 256 x 192 x 8 bits, two buffers (banks 24-26, 27-29) shown
  by turns, the painting's 55 colours (entry 0 = 0xE3, see-through). The painted panel and strip cover the ULA's; the
  window is painted where the buffer holds scenery and see-through elsewhere, so title, LEVEL, GAME OVER and
  high-score text, the wipes' old picture and the front view's hit flash show the original's ULA.
- The ULA and every game byte stay the original's. Layer 2 mirrors the game's own drawing (patch.native-renderer-
  own-pages): a shadow of the buffer at 8 bits a pixel (pages 60-63, buffer byte b at 8 x (b - 0x5E00)) gets the
  painted tile for each tile draw (0x9AB0, by the level's section and the tile's number), the same moves (0xCCFF,
  0xCC8D, 0xCBEF; 0xCBFA's groups of 4 pixels 1-44 left one, 0 to 44, 45 kept, in 128 runs of 23 bytes), clears and
  see-through text bytes. Hooks queue them (256 entries, page 27); the blit's start replays the queue (zxnDMA for
  moves and clears) and copies the window into the hidden buffer (see-through in a hit flash, 0xD617); t_bend flips
  Layer 2 (NR 0x12) in the sprite burst. A wipe's rows (0xA8D9) copy the same bytes shadow -> shown buffer. The strip:
  the screen printer's characters in the painted font, both buffers, one already shown not drawn again. A figure left
  in the buffer (never in the recordings) is a see-through hole.
- Art: 20 pages (7 tile sections, the panel in both buffers, the font); 1.1-1.2 carried them ZX0-packed in the start
  state's RAM (t_feed unpacked them), 1.3 reads them from the pack. The toggle changed banks 0, 2, 10, 12 and 13.
- Pace (patch.pace-limiter): the blit (0x946E-0x951D, 68,400 T contended: OverSpec's profile; BLIT16 4,880) runs at 28
  MHz inside a window that does the Layer 2 work and waits out the original's time; the outside hooks add a constant
  a call to the debt (TILE16 22, CHR16 26 + GLYPH16 30, SHIFT16 23, PLOT16 21, SHOT16 18 sixteenths of a line,
  calibrated in OverSpec's lockstep pace), repaid by the next window. The tile hook (about 40 an update) queues at the
  caller's speed with only page 27 mapped (slot 3: the handler never reads 0x6000-0x7FFF), so it never holds
  interrupts off; so do the strip's already-shown characters and the screen printer's bytes.
- Default build: byte for byte 1.0 (8c0108dbc12e7e94855c4bc95867f67b) to 1.2; 1.3 also lists bank 36 (zeros). The painted build is its own assembly (profile
  section painted_hooks: the same source with PAINTED defined).

## Verification (selftest --game super_tank_simulator --verify --stamp)
- 1.0 build, both recordings, each segment from its own snapshot: at every hook site the original and the patched
  code from the same state to the same return: registers but R and T, all RAM but the sites, the figure's own buffer
  bytes and the dead stack; each figure against the original plot rerun on its bytes filled 0x00 and 0xFF; each show's
  sprites as listed and every opaque sprite pixel against the original's screen; sprites hidden at clears and wipes.
  bot: 12,942 plots exact, 1,024 shots, 2,345 shows (13,960 figures), 13 clears, 11 wipes. hiscore: 1,277 plots, 57
  shots, 349 shows (1,333 figures), 6 clears, 6 wipes, 1 menu copy. IDENTICAL.
  Three plots first returned IFF off: they began within a frame's first 32 T, where SkoolKit's LD A,I reads IFF
  off; events now run with that window closed.
- Painted (alone and with Enhanced), both recordings: every event as above, plus each tile draw, move, band shift,
  character and blit start; after each, the queue, the shadow, both Layer 2 buffers and the one shown against
  PaintModel (the module's model of the same operations, written from the game's routines); at every blit (a carried
  segment's first apart) each painted window pixel's bit equal to the original's buffer, its figures taken out. A
  later segment starts from the painted state of the segment end it continues. bot: 81,396 tile draws, 550 moves
  (442 down, 52 right, 56 left), 360 band shifts, 851 characters, 2,346 blit starts (274 hit flashes), 11 wipes
  (3,960 rows); hiscore: 14,124 tile draws, 9 moves, 507 characters, 348 blit starts, 1 menu copy, 6 wipes (2,160
  rows); plots, shots and shows as 1.0; 58,429,440 window pixels. IDENTICAL, both option sets.
- Loader (all three builds, with and without NEXLOAD): boot -> loader -> fed blocks -> installer -> 0x9045: RAM as
  tap2sna's load with the sites written, registers but F, HL and R. Painted: the 20 unpacked pages as built, Layer 2
  on with its palette. ROM paths: pass.
- Unit cases: every hook at 4 speeds, IFF on and off; unknown descriptor; list full; cache full; clears and wipes with
  128 sprites; the scenery option; the installer in all option combinations and with a site changed. Painted: every
  hook's speed and IFF but the wipe's (the blit's start leaves 28 MHz and DI, its end the entry speed); the queue
  full; a tile with no painting; the hit flash on a painted shadow; holes (0, 7, 8 listed; three at the window's
  edges); the strip (again, off the strip, double height, no glyph); each move, the band shift and the clear on a
  random painted shadow as the model; the model's moves against the game's routines; the installer with each option.
- Negative controls (each caught): 1.0's five; painted: the window a row low; the right move mirrored upwards; tile
  draws not queued; the band shift's end groups left out; the hit flash painted; Layer 2 not flipped; the strip a row
  low; no hole for a figure left in the buffer.
- Mock-up frames: Layer 2 shown at the end of frames 4,581, 5,504 and 10,005 of the bot recording against the painted
  masters (the panel, check_paint.py's own scene from the masters and maps, the strip in the painted font): 0 of
  49,152 pixels differ in each (l2/scripts/mockcheck.py).

## Play checks
1.1 in OverSpec, headless, through its MCP server (l2/scripts/osmcp.py).
- Pace (os_pace.py: the original against the build in lockstep, E set at the control reader's return 0x91B7 /
  0xDE13 from a seeded schedule, lives and immunity POKEd in both): level 1, 400 updates, state equal at each: +0.33% (quiet -0.66%, busy +0.90%, worst 20-update window +2.11%); with Enhanced +0.34%; the front
  view -0.27% (worst window +0.47%). 1.0 the same way: +1.48%.
- Interrupts (os_irq.py, the 1,000th handler entry): level 1 driving 40.13 a second (original 37.91), standing 37.06
  (34.25); front view 43.40 (43.22) firing, 43.07 (42.84) standing. The original loses 14-32% (notes and blit hold
  interrupts off); the shorter painted window loses fewer: the music up to 8% quicker in level 1.
- Flicker (os_flicker.py, 300 frames, keys held): level 1 78 changed frames, 21 two in a row, no one-frame transients
  (original 82, 29, none); front view 60, 23, 4 transients (original 63, 26, 3): the hit flash and the gunsight.
- Soak (os_soak.py, 15 emulated minutes, seeded keys, a picture and the PC every 25 frames): no freeze or crash;
  1,206 distinct pictures of 1,800, longest still run 26 samples (the original 1,128, 29); PCs in game code, hooks
  and ROM.
- Captures from the 1.1 menu (os_caps.py): the desert, the front view, the blue fortress (level 3 POKEd), each with
  Enhanced too.
- 1.0 (JNext, docs/CHECKS.md): pace +1.29% (hooks 0.65 ms an update), interrupts 49.82 a second in both; the
  longest interrupt gap 59.9 ms against the original's 39.9 (its notes and the blit, about 55,000 T, hold
  interrupts off; the hooks moved them and two met once in 200 updates); no flicker; soak clean.

## NXC and test copy
- `python -m nexclash.super_tank_simulator nxc REFERENCE_DIR BUILD_DIR OUT.nxc`: the TOSEC .tap, --start tape_start,
  --tape-bank 16..18; Enhanced the colours line; toggles Painted scenery (display), Infinite lives, Immunity, Start
  at level 2 (logic); build_screen = .tap offset 191. 1.2: all 31 combinations rebuilt; the Painted scenery set 17,038
  bytes stored. 1.3: the evidence folder's make_release.py (INF1 nxb last; 32 combinations).
- Notes: build, nex_md5, nexclash, changes, tested and PRF1 lines; the .nfo by the patch repo's make_nfo. OverSpec
  attract preview (previews/9434): 1.0's reel kept.

## 1.3: Painted scenery read from the picture pack (branch nxb-super-tank-simulator, 2026-12-16)
1.2's menu. The painting left the .nxc (its set now 5,375 bytes) for the one entry of the .nxb beside it, read once
at start-up by the shared reader in bank 36: about 367 ms (18.3 frames), never in play. Without a good entry P_ON is
0, the painted sites are cut, the game plays as the default build (verified: missing_view). The rest:
evidence/2026-12-16-nxb-super-tank-simulator/README.md.

The fix off, 2026-12-29: 1.3 as first packed (2026-12-16, in no release) stopped at a black screen with the clash fix off. tape_start
was a 48K state, and with the fix off nxc writes banks above 7 for a 128K start only, so the file had no banks 16-18 and the feeder
read empty memory. 1.2 as published had a 128K start, put in by hand; the engine never made one. tape_start is now that start
(machine 3, 7FFD 0x30: the 48K ROM, paging locked, so the game still finds a 48K), byte for byte the published patch's, and
make_nxc refuses a patch whose fix-off file lacks the two blocks. The builds are unchanged. In OverSpec, from the patch menu: title and
play with the fix off and on.

## Hardware checklist
1.1 Painted scenery (option 3): the painted panel from the title on; the window see-through on the title, LEVEL,
GAME OVER and high-score screens; the desert, the front view's hills and woodland and the blue fortress scrolling with
the game (scenery and figures in step, no stale edge rows); the score strip in the painted font; the front view's hit
flash in the game's colours; the wipes; with Enhanced; speed and music against 1.0.
1.0: the menu and the loading picture; figures, shots and explosions in both views, nothing left behind; Enhanced;
Military scenery (1.0 test copy); each cheat; the high-score entry; speed and sound; F8 speeds.
1.3 (test build, key 3): the painting with the .nxb beside the patch; without it the game's own scenery.

## Open
- Hardware: 1.2 played by the owner on a KS3, 2026-12-02: good. 1.3 not yet.
- 1.1: level 1 takes 6-8% more interrupts than the original in OverSpec (the music a little quicker).
- 1.1: Military scenery has no menu line (4 toggles); rapid fire left out for the same reason.
- Later levels (4-8) are in no recording: their tiles are painted and mirrored like the others.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [local: a random explorer cannot play this game] The stock recorder's random keys die in about 300 frames; a
  look-ahead beam over saved states played 4,336 frames without a death (observed).
- [local: a poked segment is a new snapshot] A segment's snapshot can carry a POKE to reach further scenes and still
  replay in step (observed).
- [local: unlocked game, no lockstep counter] CPU-paced: measure the update period with a free run (observed).
- [local: SkoolKit's view(lo, hi) takes an end address] A length returns nothing (observed).
- [kb lesson.nop-stores-keep-timing: the figure stores as CP (HL), the last one as LD B,(HL)] A store whose flags live
  on needs a flag-neutral read of the same length and T (demonstrated: shot events equal past POP BC).
- [kb lesson.sim-ld-a-i-window-in-events: three plot events] An event run without interrupts must close SkoolKit's
  LD A,I window (observed: 3 of 12,942 plots).
- [kb lesson.interrupt-pulse-in-original-di-window: the show after the blit] Hook time moves a CPU-paced game's long
  DI windows; two can meet (observed in JNext: one more lost interrupt in 200 updates).
- [kb lesson.tape-banks-need-128k-start: 1.3's fix off, and a delivery test that took the blocks from the tape] The start must be a
  128K one when the tape table makes banks above 7; the check reads the banks from the file itself (demonstrated).
- [local: the menu holds 4 toggles] A colour set is the colours line, not a toggle (observed: nxc make refused 7).
- [local: a tape target's cheats are installer options] The installer applies them after the load (observed).
- [doc docs/NXC_PATCHES.md §2. A tape target] A feeder that installs: the start has t_feed less speed, installer
  and unpack at 0x5E00, CALL 0x5E00 at 0x6034 (observed).
- [local: tap2sna reads C:\ as a URL] SkoolKit 10.1, Windows: main(), bare name (observed).
- [local: the fortress reached by trial, not by a replayed path] Open-loop keys reached it 3 times in 8 (observed).
- [tool nexclash.dma] An overlapping move upwards (the shadow's 0xCCFF / 0xCC8D) needs the zxnDMA's decrement mode;
  the model now takes WR1 0x04 / WR2 0x00 (observed: dma_check passes).
- [local: a toggle cannot add banks] nxc.py refuses it; 1.1-1.2 packed the art into the start state's own RAM,
  unpacked at the SCREEN$ (observed: all 31 combinations rebuilt); 1.3 reads it from the .nxb.
- [card patch.native-renderer-own-pages §Use] A back-buffer game needs no renderer: mirror its own buffer writes at 8
  bits a pixel; an independent model checked against the buffer's bits at every blit verifies it (observed: every
  window pixel explained, the mock-up frames equal; the card lists the game).
- [local: interrupts-off hooks spread over an update cost interrupts] Forty short ones lost more than the blit they
  shortened (level 1 standing 28.62 against 34.25 a second); the tile hook at the caller's speed with only slot 3
  mapped fixed it (observed in OverSpec).
- [doc LEARNINGS 2.5] The unit cases took a collected state's whole hook page, code too, and drove two paths on
  an empty shadow: 3 of 8 painted negative controls passed; now the patch's own code, a painted shadow (observed).
- [local: OverSpec keeps a game's state in its data folder] A second load resumed the first session: a fresh
  --data-dir a run (observed).
- [local: a simulated boot has no card: 1.3's loader and boot checks use missing_view] (1.3)

## Lesson use
- [none: 1.3 read no shared lesson; the reader's checks follow docs/formats/NXB.md]

## Technique use
- detect.pacing-structure: helped (unlocked 3 to 8 frame updates; the stores kept, not skipped)
- detect.routine-removal: helped (the figure stores display-only)
- detect.gameplay-screen-readers: helped (no reader of figure pixels)
- patch.whole-altrom-image: used (with altrom_low: LD-BYTES 0x0556 to the feeder)
- patch.restore-speed: used (every hook; unit cases at four speeds)
- patch.iff-safe-read: used (every hook but the queueing ones)
- patch.display-atomic-switch: used (a shown slot never overwritten; one burst; 1.1 flips Layer 2 in it)
- verify.update-locked-pace: used (1.0 JNext; 1.1 OverSpec, input set at the control reader's return)
- patch.native-renderer-own-pages: helped (1.1: the buffer and blit kept, the view mirrored on Layer 2)
- patch.pace-limiter: used (1.1: the blit's window at 28 MHz, the outside hooks' constant debt)

## Friction
- reuse: [tool nexclash.hooklib] NextModel (its DMA model too) under both verifiers; simpool; nextboot.boot for the
  loader and the unpacked pages; check_paint.py's own scene for the mock-up check
- retries: [local: the installer's unit case first watched ports through a replaced method the simulator had bound at
  set_tracer; 1.1: shadow_in clobbered the wipe's destination, hlib_debt_open DE (both caught by the verifier)]
- environment: [local: OverSpec's MCP server: pace with lockstep input (registers set at the control reader's return),
  flicker, soak and captures headless; its keys tool lets go when the debugger stops; 1.3's full verify ~3 h, loaded]
- hand-rolled: [local: the tape .nxc chain is make_nxc (TAP1, tape banks, colours line, toggles)]
- scratch: [local: pilot run folder runs/super_tank_simulator/to-test/s2 (1.0) and l2/scripts (1.1)]

## Stage log
- 2026-11-29/30: stages 0-3 (1.0), about 8 h, about 450 tool calls, 3 owner messages.
- 2026-11-30: 1.1 Painted scenery (Layer 2 mirror, panel and strip, pace window and debt, model, unit cases, negative
  controls, OverSpec pace / interrupts / flicker / soak / captures, mock-up check, .nxc, test copy), about 7 h,
  about 350 tool calls, 0 owner messages.
- 2026-12-01: 1.2 (tape start), 1.5 h.
- 2026-12-16: 1.3 (the .nxb picture pack).
