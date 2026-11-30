# Magicland Dizzy (Dizzy 4, Codemasters) - TID engine, generic builder

## Next session
2026-11-30: 1.4 test copy in ~/nxc-test/Magicland Dizzy 1.4 test (rework v14_enhanced: Enhanced colours every graphic the game shares
with Treasure Island Dizzy, on Layer 2; the default is 1.3's). Sheets, inventory and the left-to-paint list in
~/nxc-test/Dizzy full colour. Open: the owner's look on hardware (the 1.4 checklist below), the painting round (most
object images and every Yolkfolk image are left to paint), the room-change flash (Lessons).

48K. Engine facts shared with Treasure Island / Fantasy World: games/tid_engine.md.
Builder: generic (nexclash/build.py, identify.py, templates.json; strategy altrom by default).
Profile: docs/profiles/dizzy4_magicland_dizzy.json; signatures.json (`tid_engine`).
Reference files (private repo, specnext/reference/magicland_dizzy/): snapshot (md5 53078ac6;
selftest input magicland_dizzy.z80) and dizzy4rzx.

| Output | MD5 | Status |
|---|---|---|
| magicland_dizzy_sprites.nex (altrom) | bf137d41d3cc08221bf6fdda153c9de2 | verified; baselined 2026-10-11; hardware untested |
| magicland_dizzy.nex (plain) | 09eb18496cff334ea17bfc0b0c94585d | |
| `--strategy slot1` (old build) | d3b37c05d4c47ada07294fa2d7c1ae76 | reproduced by selftest |

Verified: dizzy4rzx 10,074 frames - 1,690 plots, 1,670 erases, 3,486 ISR, 51 wipes, 44 boxes;
33,294 pixel tests unaffected: identical except 4 undo-buffer-only differences (the original's
ghost pixels; nothing else reads that buffer) (docs/VERIFICATION.md).

## Facts (addresses; engine routines described in tid_engine.md)
- Plotter 39744, eraser 40059; plot site JP at 40445; undo buffer 23552 (system-variables area);
  frame table 24644.
- Room wipe 37091; box 37690; ISR hide call 65380; pixel test 41268.
- No game logic reads the player's pixels.
- Printer buffer USED (bit-reverse table for mirrored objects); ROM not used; stack SP 0xA2F9,
  low-water 0xA2BD, code directly below it (the default "below SP" tail would hit code).
- The object plotter self-modifies: 36775 (NOP / XOR (HL)) and 36772 (JP 36795 = mirrored path via
  the 0x5B00 table) - model the op in force.

## Open
- Hardware test of the altrom build.

## Hardware checklist
1. Game starts; music and timing unchanged.
2. Dizzy is sprites: animates, faces both ways, no clash, no leftovers on moves / room changes.
3. Mirrored objects still drawn correctly (the printer-buffer table is the game's own).
4. Inventory and dialogue boxes: Dizzy hidden behind them as in the original.
5. Faults: Fuse "Record from snapshot", autosave off, send the RZX (+ where).

## Rework (opt-in) v128: the 128K release (engine `magicland128`; Jon Attree, 2026-11-05)
Dean's builds (09eb1849 / bf137d41, slot1 d3b37c05) are untouched and stay his record's; `selftest --game magicland_dizzy`
rebuilds them and this rework = recorded.
- Why: TOSEC `Dizzy 4 - Magicland Dizzy (1990)(Code Masters)(128K).z80` (7ebfab28) is the same program as the 48K file
  (banks 5 / 2 / 0 byte-identical but for state); its ISR plays the AY music when 0x728E = 1 (CALL NZ,0x9CC9 pages
  bank 3 at 0xC000, OUT 0x7FFD = 0x13, and bank 0 back, 0x10, before the hide call 0xFF64). ROM 1 throughout.
- `nexclash/magicland128.py`: Dean's TidPatch (strategy altrom) on the 128K snapshot; whole alt ROM image (image 1 =
  Sinclair's ROM + hooks at 0x386E, image 0 = the 128K ROM 0); tail in the dead stack 0xA2BD (Dean's decision; the
  128K walks' low water 0xA2C1); the printer buffer (the game's bit-reverse table, read before written) put back after
  NEXLOAD for plain and sprites; the plot hook through a head (latch NR 7 into the dead stack, 28 MHz) and a tail
  (latched speed back, JP plotter); a 128K copy of verify.py + box, pixel tests, guards; clock matrix.
- Keys: SPACE starts at the title and jumps, Z / X walk, ENTER inventory. Probe 0x9DFD (the player plot site).
- Results (2026-11-05): plain 36e1a1c8, sprites 67808068, boot OK. walk1-3 (12,013 / 12,028 / 12,020 frames): every
  hook event identical (4,684 plots, 4,695 erases, 21,245 ISR, 135 wipes, 47 boxes; 4,713 plots pixel-perfect), but
  5 of 101,594 pixel tests (0xA134, callers 0xA10C) DIFFER: the original's eraser (0x9CA0) XOR-restores a stale undo
  after another routine (0x906F / 0x90DE) drew over Dizzy, leaving a hole in the background; the build keeps the pixel.
  Dean's 48K build has the same property (same code; dizzy4rzx never hit it). Status PARTIAL until a virtual read
  reproduces the holes or the owner accepts the difference. Negatives: 6, 5 by their own signal (the wipe hide alone
  is masked by the ISR hide). Clock matrix 20 cases PASS, forced 3.5 MHz exit detected. ROM paths pass, tail never
  read before written. JNext: pace ORIGINAL (10 trials a scene: quiet +0.00 %, busy -0.01 % mean, sound +0.03 %
  mean; interrupt losses in both runs), flicker clean, soak 15 min clean, AY 750 writes/s.
  Cheats: all 8 of the 128K .pok kept, each proved in the simulator.
- Enhanced: EASY. Dizzy's 39 frames are byte-identical to Treasure Island Dizzy's, all matched by Treasure Island
  Dizzy.256; no Magicland .256. Mock-up: pilot runs/dean_magicland_dizzy/out/ml_enhanced_mockup.png.
- Found: Dean's 48K build gets the ROM path check's printer-buffer warning (170 bytes read before written, PC 36799):
  on a real Next the mirrored-object table at 0x5B00 starts as NEXLOAD left it. Frozen; for the owner.
- Hardware: none.

## Dizzy series colours, v1.3 (2026-11-30, Jon Attree)
The owner's wish after playing every Dizzy patch on his KS3 (2026-11-27): "make Dizzy better coloured, more uniform across the series". Code: nexclash/dizzy_series.py; proposal sheet and test copies in ~/nxc-test.
- Default (rework v13, NEXCLASH_DIZZY_WHITE=1): Dizzy's sprite palette index 2 = 0xFF, bright white as the original
  draws him; Dean's set-up writes 0xB6 (5/7 grey). Hooks, patterns and game bytes as rework v128.
- Enhanced (rework v13_enhanced; NEXCLASH_DIZZY_COLOURS / _PALETTE name Treasure Island Dizzy's colour-source.256 and
  source-palette.pal, private inputs): the 39 frames are byte-identical to Treasure Island's, so its Enhanced Dizzy
  (Jao Paulo's Spec256 colours, 15) is carried whole: 9,529 pixels; the patterns, table and palette read back against
  the carried colours: 0 wrong. The palette loads after Dean's set-up. Yolkfolk and objects stay on the ULA.
- Correction: the owner's note "3, 4, 6 already reuse Treasure Island's paint" was wrong: 1.2 had no Enhanced set.
- Results: the 3 walks (12,013 / 12,028 / 12,020 frames: the first rooms, the inventory, deaths and game over) on v13 and v13_enhanced: every hook event identical (4,684 plots pixel-perfect, 4,695 erases, 21,245 ISR, 47 boxes), but the same 5 of 101,594 pixel tests as v128 (the original eraser's holes), so selftest reports FAILED and the record stays unstamped, as with v128: PARTIAL until the owner accepts the difference or a virtual read reproduces the holes; 6 negatives detected; clock matrix 20 cases PASS.
- Package: the new builds + 1.2's loading-screen bytes (stub bank 13, bank 5 screen, entry), checked disjoint from the
  colour change. Test copy ~/nxc-test/Magicland Dizzy 1.3 test (.nxc d13ff9eb). Pace: hook code unchanged, 1.2's measurements hold. Status stays PARTIAL as v128 (the eraser holes).
- Hardware checklist (1.3): default Dizzy bright white in every room; Enhanced Dizzy coloured in every pose, no stray
  pixels, boxes still hide him; a cheat with Enhanced on.

## Painting sheet (2026-11-30)
- `python -m nexclash.dizzy_sheets sheet ENHANCED.nex -o PREFIX`: Dizzy's 39 frames, all carried exactly, pre-filled with the published Enhanced colours; the same picture as the series sheet (games/tid_engine.md). magicland128 RECOLOUR (rework v13_enhanced): the unchanged sheet gives the published Enhanced .nex back byte for byte (7d803377); a painting of one pose changes that frame's pixels only (84 of 84). Selftest: rework_recolour_guard.
- Left on the ULA: the Yolkfolk, object images 35-37 and 247-251 (table 0xC20F, graphics 0xC40F; 24 x 15 to 24 x 21); reference picture in ~/nxc-test/Dizzy series painting sheets.
  Engine plan (not built): a sprite overlay as Crystal Kingdom's. Hook the object renderer where it selects the image (Treasure Island's selector code, here at 0x8D63) for those image numbers only; lay sprites over the ULA draw from build-time patterns (the ULA write stays: the pixel test reads the screen); hide them with Dizzy's hide hooks (room wipe, box, ISR) and when the object is drawn again or erased; a sheet group keyed by graphics byte; recordings that reach each Yolkfolk (a room skip). Patterns: Dizzy takes 103 of 128 4-bit patterns, so the Yolkfolk need their own bank or uploads on demand.

## Every graphic in colour, v1.4 (2026-11-30, Jon Attree)
The owner: "the ask was for more sprites, items etc. so its a real colour enhanced". Rework v14_enhanced (version 1.4;
NEXCLASH_DIZZY_OBJECTS=1 with the series' colour source): v13_enhanced plus the Layer 2 colour surface of
nexclash/tid_layer2.py over everything the object renderer (its self-modified XOR / mirror bytes read at each row),
the room wipe and the box clear draw (games/tid_engine.md "Every graphic in colour"). The default set stays v13.
- Colours carried from Treasure Island Dizzy's Spec256 source by bitmap: 54 of 242 images (10 byte for byte, 37 moved,
  1 mirrored, 6 a few pixels apart): 39 of the 43 letters and digits, the water, the torch, branches, grass tufts,
  cherries and two more;
  187 left to paint (the Yolkfolk, images 35-37 and 247-251, among them), 1 blank. 36 images appear in the three walks.
  Inventory: ~/nxc-test/Dizzy full colour/Magicland_Dizzy_inventory.txt.
- Proof, the 3 walks (36,061 frames): every colour event IDENTICAL: 648,301 whole-byte rows, 295,288 half-byte rows,
  18,296 wipe rows, 1,984 box rows (registers, memory, speed, MMU; 963,869 Layer 2 rows as the model; 2,435,183 ULA
  bytes as its 1-bit image); no ULA write under a coloured pixel (the energy bar never lies under colour); 95,990
  renderer entries at 28 MHz. Unit and broken-build cases as games/tid_engine.md. The 5 pixel tests of v128 / v13 (the
  original eraser's holes) are untouched by this work: the colour surface never changes the ULA or Dizzy's handling, so
  it neither fixes nor worsens them; the rework stays PARTIAL as before.
- Pace, OverSpec headless (the plain .nex as control, the build's input keyed to the control's updates, every frame
  sampled; 6 seeds x 5000 frames + the packaged Enhanced 2 seeds): lockstep to the end in 2 (987 and 922 updates:
  -0.02 / -0.12 %, busy -0.30 %), 159-290 updates in the rest: +0.09 to +1.08 % overall, quiet +0.00 / -0.28 %, busy
  +0.29 to +2.31 % (the 1.3 build: +0.00 to +0.45 %, busy to +1.39 %, also parting from the control in 2 of 3).
  Interrupts served in lockstep: as the control, or 1-4 fewer in a busy span (788 frames). Flicker (every frame, 2
  windows of 300): no one-frame transients, 2.36-2.46 picture changes a game update (1.3: 2.44-2.62). Soak 45,000
  frames: no still picture, PC loop or update stall. End to end (the 1.4 .nxc, menu 0, ENTER): Layer 2 on, playing.
  JNext 1.3.5 (cycles, AY writes): -4.17 to +1.16 % overall, busy -10 % (room changes) to +3 %, AY 750 a second in both.
- Sheet: as Fantasy World's (object rows, Layer 2 palette swatches; the unchanged sheet gives the build back byte for byte).
- Hardware checklist (1.4): Enhanced: letters, digits, the water and the carried items in colour; the rest in the game's
  own colours; no coloured remains after a room change, the inventory or a death; music and speed as before; a cheat
  with Enhanced on. Default: as 1.3.

## Lessons
- [tool dizzy_sheets.tid_identity] Identity game 'dizzy_series' for the shared frames, so the series sheet validates against this build (demonstrated).
- [kb lesson.carry-paint-across-series: the note "3, 4, 6 reuse Treasure Island's paint" was wrong (1.2 had no Enhanced
  set); its 39 frames are Treasure Island's byte for byte, so the paint carried whole (demonstrated)]
- [tool dizzy_series.kinds] The TID-format verifiers read ink as palette index 2: an Enhanced bank is checked through
  the pixel kinds kept beside it (9 where a coloured pixel has no kind), so a broken bank still fails (demonstrated:
  the nibble-swap negative caught).
- [deferred Open: reconsider when a third 128K rework needs it: z80tonex keep_printer_buffer for 128K snapshots]
  magicland128 restores 0x5B00-0x5BFF in its own set-up because keep_printer_buffer is 48K only.
- [deferred Open: reconsider when the owner rules on the 5 tests: a virtual read for the TID pixel test that reproduces the original's ghost
  holes] more recordings found 5 pixel tests that depend on them; Dean's single recording had none.
- [card patch.isr-deferral §Failure lookup] r2: a hook under DI reads the interrupt latch (NR 0xC8) just before its EI,
  after the speed restore: JNext's ULA pulse is 32 T at the current clock, so the first colour hooks, which read it
  before restoring registers and speed, lost interrupts (Prince: AY 688 of 700 a second; after: 700 of 700)
- [local: per-row colour hooks spent most of their time in the 3.5 MHz preamble before NEXTREG 7: 28 MHz from the
  stub's fourth instruction and the renderer under a 28 MHz scope took Magicland from +2.2-4.2 % to +0.16-0.28 %]
- [local: the colour verifier keyed an event by (site, T); the replay restarts T each frame, so an event at the same T
  a frame later was skipped (8 unpredicted ULA writes on Fantasy World walk2): the key holds the frame too]
- [deferred Open: reconsider when the owner reports it on hardware: Layer 2 shows the colours black attributes hide while
  a room is drawn (under a second a room change); a fix needs a second Layer 2 copy and hooks on the attribute writers]
- [kb lesson.carry-paint-across-series: by bitmap about a quarter of each game's object images match Treasure Island's
  (53-59 of 196-242: the fonts, water, branches and a few items; no Yolkfolk), so most of the painting is still to do]

## Technique use
- patch.restore-speed: used (head / tail latch round Dean's plot hook)
- verify.update-locked-pace: helped (probe 0x9DFD, the player plot site)
- patch.isr-deferral: corrected (r2: the latch read just before EI)
- patch.restore-speed: used (the renderer's 28 MHz scope keeps the caller's speed on the stack)

## Friction
- reuse: [tool nexclash.dizzy_series] the carrying (exact frames, then shifted / mirrored / near by alignment), the
  palette loader after a build's own set-up and the read-back check, shared by the six Dizzy engines
- retries: [tool dizzy_series.kinds] the first Enhanced replays failed every plot: the verifiers read ink as palette
  index 2
- environment: [none: selftest with its own TMPDIR under ~/.cache, the reference folder staged by MD5 as symlinks]
- hand-rolled: [local: the loading-screen bytes of the published 1.2 builds put on the new builds by a scratch step
  checked disjoint from the colour change; the patch packaged from the published one]
- scratch: [none: survey, sheet and packaging scripts stay in the session scratchpad; nothing reusable beyond
  dizzy_series]
- reuse: [tool nexclash.tid_layer2] one colour surface, one asm (assembled per game), one verifier for the three
  engines; Treasure Island's tid128_colour design (row hooks, IM 2 servicing at the exit) read, not copied
- retries: [local: the stub's push depth (AF, BC, DE) checked against each game's stack low water first]
- environment: [local: JNext 1.3.5 on PATH; Fantasy World's pace profile keeps 60-200 updates in lockstep in 1.3.5 and
  1.1.104, for the 1.3 build too]
- hand-rolled: [local: the 1.4 test copies packaged from the published 1.3 patch by a scratch script: its loading-screen
  bytes transplanted onto the new Enhanced build, checked disjoint from the colour change]
