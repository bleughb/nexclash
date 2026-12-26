# Magicland Dizzy (Dizzy 4, Codemasters) - TID engine, generic builder

## Next session
2026-12-26: v1.6 (reworks v16 / v16_enhanced): section "v1.6" below. Published .nxc: 1.4 (1.5 was not packaged).
Open: .nxc 1.6, the owner's look, hardware.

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

(MD5s of 2026-10; docs/VERIFICATION.md has today's.) Plain build 2026-12-24: 36832579c31a8dc7bb77a0524e288c3a, start-up
tail in the dead stack 0xA2BD-0xA2F1 (written before it is read in all 10,074 frames of dizzy4rzx), 0x5B00-0x5BFF put
back after NEXLOAD. Two plain builds of 2026-12-20/21 were wrong, neither published: 06b7cfec, tail at 0x5B01 on the table
for mirrored objects (scenery drawn wrong); 621307dd, in the record until 2026-12-24, tail at 0x7A73
on the routine that puts a picked-up item in the inventory: the key by the Mysterious Monolith stays where it is, "YOU ARE
CARRYING NOTHING", so no item can be used and the game cannot be played through.

Verified: dizzy4rzx 10,074 frames - 1,690 plots, 1,670 erases, 3,486 ISR, 51 wipes, 44 boxes;
33,294 pixel tests unaffected: identical except 4 undo-buffer-only differences (the original's
ghost pixels; nothing else reads that buffer) (docs/VERIFICATION.md).

## Facts (addresses; engine routines described in tid_engine.md)
- Figure plotters: 0x9B40-0x9CB0: the 128K release's object plotter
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
- The 48K sprites builds (f0e32785, `--strategy slot1` 8ff3d10c, and the published bf137d41) do not put 0x5B00-0x5BFF
  back: started by NextZXOS the mirrored-object table there holds the loader's bytes (boot model, 2026-12-24: the whole
  page differs; not seen on a board, and JNext's own loader leaves the page alone and shows no fault), as in the published plain build 09eb1849. The 128K reworks and the 48K plain build restore it.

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
- Pace, flicker, soak, pictures: games/tid_engine.md "Painted Enhanced" (OverSpec, the painted test copy; the
  carried build's earlier OverSpec lockstep spans were cut short by state reads inside colour hooks); JNext 1.3.5 on
  the carried build: games/tid_engine.md "Pace".
- Sheet: as Fantasy World's (object rows, Layer 2 palette swatches; the unchanged sheet gives the build back byte for byte).
- Hardware checklist (1.4, painted): Enhanced: every picture in its painted colours (Dizzy, the Yolkfolk, items,
  creatures, scenery), black outlines kept; the letters and digits in the game's own colours; flames keep their
  painted colours (they move, no colour flashing); no painted remains after a room change, the inventory or a death;
  music and speed as before; a cheat with Enhanced on. Default: as 1.3.

## v1.5: Dizzy kept beside the inventory boxes (2026-12-21)
The hook differential tester (nexclash.hookdiff, 600 frames, 3 samples) on the 1.3 sprites build: FAULT, "missing at
hook 0x933A" (the box clear, Dean's T_BOX), 3 frames from frame 152, 117 px at (121, 144)-(134, 159), and 13 frames
at any hook: T_BOX switched the sprites off for every box until the next plot, so the part of Dizzy beside the
inventory box vanished where the original keeps it (Prince of the Yolkfolk's v1.5 fault, games/prince_of_the_yolkfolk.md
"v1.5"; the idea carried, the code written again for this engine).
- The game draws every box as a window: 0x920E CALL 0x92A5 (rope lines 8 rows above and below), CALL 0x92FE (rope
  columns 16 rows beyond, a byte or two each side), CALL 0x933A (the clear), all stores, one caller; the inventory
  opens two boxes. So a box can cover part of Dizzy, and a sprite cannot be partly on.
- Two tries that failed first. (1) Hide only when the clear's rows and byte columns meet his last plot: the tester's
  box fault went, but the replay found Dizzy visible over the rope frame at 7 of the 47 boxes (the frame is drawn
  outside the clear). (2) Hide when the frame's bounding rectangle meets him: no visible pixel on the frame, but the
  tester's fault came back (he was hidden in the rectangle's empty corner, where the original shows him).
- Fix (magicland128 `wrap_box`, box site 0x933A, NEXCLASH_ML_V15=1): from the undo record (0x5C00) the hook marks, per
  byte column of his last plot, the rows the frame and the clear cover; the kept ink cells' bounding box goes to the
  sprite clip window (NEXTREG 0x1C,2 then four writes to 0x19) when no covered cell lies inside it, else the sprites go
  off (NEXTREG 0x15,0), and a box clear of him keeps him whole. The kept rectangle stays in RAM page 24 (4 bytes, mapped
  at slot 1 with interrupts off; NR 0x7F bit 1 = valid) so the second box narrows it; the plot hook's head resets the
  window. The wrapper (677 bytes) sits at 0x2000 in the alt ROM image: the hooks' space at 0x386E is too small for it.
- Stack: the wrapper keeps a 26-byte frame on the game's stack (38 bytes with its saves) and the interrupt routine
  reaches 34 bytes (measured on the 3 recordings), over the stack area's start 0xA297. The hook tests SP first: below
  0xA2DF it hides Dizzy at once, as Dean's hook did (box entries seen: 0xA2EB-0xA2F5); the verifier fails a hook
  stack that could reach below the area with the interrupt routine on it.
- Verifier: a clip model in the replay (NR 0x1C / 0x19 and the page-24 rectangle), box events checked against
  `box_policy` (hide / keep / clip with the expected rectangle) and no visible sprite pixel on a byte the game's own
  frame and clear write (`window_writes` runs the game's three routines to list them, and the cell model is checked
  against that list); `box_cases`: captured box states with Dizzy at 7 tops x 8 columns x 3 ink and rectangle
  variants and a low-stack case; negative controls: the box hook leaving Dizzy visible, the v1.4 box hook
  (`v15_negative`). The 5 pixel tests of v128 are listed in the record (`accepted_pixel_tests`) and accepted exactly;
  a negative control must fail on something else.
- Results: rework v15 on the 3 recordings: every hook event IDENTICAL (4,684 plots, 4,713 sprite pictures
  pixel-perfect, 4,695 erases, 21,245 ISR, 135 wipes), 47 boxes: 6 clipped to the kept part, 12 hidden, 24 kept whole,
  5 with the sprites already off; the same 5 of 101,594 pixel tests as v128 (PARTIAL); unit 2,184 box cases as the
  model, the v1.4 hook caught at 1,580; 6 negatives; clock matrix 20 cases PASS. v15_enhanced: the same plus the
  Layer 2 checks as v14_enhanced. `selftest.py --game magicland_dizzy --verify --stamp`: both reworks PASSED; no
  stamp written, because the run also fails on the 48K record's plain build (Open; on main too). v13 / v13_enhanced /
  v14_enhanced superseded.
- Tester on the v1.5 sprites build 794cd166da25042643dc2dff4c0ee6d3: the two box lines gone (600 frames, 5 sites, 81
  variations). Still FAULT on the four lines 1.3 also has, which are not the box hook's: input writers 0x9422
  (via 0x9458) and 0x9C7B (via 0x9E6A), left open.
- Pace (JNext, probe 0x9DFD, 600 updates; keys SPACE start / jump, Z / X, ENTER): ratio original / build 1.0003687
  all, 1.0000061 quiet, 1.0046270 busy (worst 1.0000061, not below 1.00); the worst 20-update window 0.9615978
  (updates 441-460; the build is ahead over the busy third as a whole); hook time 0.06 %; AY 750 a second, interrupts 50.
- Builds: v15 sprites 794cd166da25042643dc2dff4c0ee6d3 (plain 9ced1dd8f9e390e274832bd73809190a as v13), v15_enhanced
  sprites 1fa6a5ddbcd486cf14701a3f2d05abef (unpainted); with V15 unset the older reworks rebuild byte-identical.
- Hardware checklist (1.5): open the inventory with Dizzy at the box's edge: the part of him beside the rope shows,
  nothing over the rope or the box; a box clear of him leaves him whole; no clipped Dizzy after the box closes.

## v1.6: a window takes only its own bytes from Dizzy (2026-12-26)
- Fault left in 1.5: the model took the outer rope columns as solid (they are written above and below only) and,
  where the kept part was no rectangle, the hook hid all of him.
- Fix (nexclash/tid_box.py, asm/dizzy_box_hooks.asm, NEXCLASH_DIZZY_BOX=1 on top of v1.5): at each window the hook
  takes from copies of his patterns (places 124-127) exactly the bytes the original's rope and clear routines store.
  No clip window, no whole-figure hide; a second window adds to the first; the next plot shows him whole.
- Proof: the recordings replayed on v16 and v16_enhanced pass (selftest --verify); window check on a cut with an
  inventory: v15 FAULT, v16 PASS; pictures in JNext and OverSpec.
- Builds: v16 sprites 28f2ed625c01a012034ac85402763b20, v16_enhanced sprites 90c58cd795cd53be300558edfe0bdead. Speed (JNext): 1.0000.
- Not yet done: .nxc 1.6, the owner's look, hardware.
- Open: the same look fault (Dizzy hidden beside a window) is measured by nexclash.windowcheck in Crystal Kingdom
  Dizzy (a few pixels), Spellbound Dizzy (dizzy5), Treasure Island Dizzy and Prince's own 48K build. Not repaired.

## Lessons
- [kb lesson.clip-window-keeps-figure-part] failed: the clip window keeps one rectangle; a box with a gap beside its frame
  leaves him in a shape that is none. v1.6 cuts the bytes from the patterns (nexclash/tid_box.py).
- [kb lesson.window-check-both-ways] failed (v1.5): 40 pixels of Dizzy beside the CHOOSE ITEM box hidden: what is left is no rectangle.
- [kb lesson.tail-place-needs-no-reader-either] failed: the record's plain build had its start-up tail on code (0x7A73). The
  builder had begun to prefer "128 bytes no instruction touched" to the dead stack; the bytes came from the toolkit's own
  recording, which picks nothing up; the person's recording runs them at frame 509. Nothing said so: stamps replay
  only the toolkit's recording (`--human` the person's), the record's pin waives the tail check, the plain build has
  no verifier, and rebuild = record held, since the bad MD5 was the record's. Now the dead stack comes first.
- [kb lesson.clip-window-keeps-figure-part] A box that covers part of the figure: the sprite clip window shows the kept
  part, tested against the frame as well as the clear (demonstrated: the tester's box fault gone, 6 clipped boxes in
  the recordings; the clear-only and frame-rectangle tests each failed one of the two checks).
- [local: the box wrapper does not fit the hook space at 0x386E; it sits at 0x2000 in the alt ROM image, and it tests
  SP before taking its frame because this game's stack area is 98 bytes]
- [none: the painted round's findings are in games/fantasy_world_dizzy.md Lessons (the same engine and harness)]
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

## Lesson use
- lesson.clip-window-keeps-figure-part: helped: the design and its limits, from Prince of the Yolkfolk's v1.5
- lesson.hook-inputs-varied-by-their-writers: helped: the tester's remaining lines name writers, not the box hook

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
