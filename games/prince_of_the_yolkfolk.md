# Prince of the Yolkfolk (Dizzy 6) - engine `tid_mirror`

## Next session
2026-12-26: v1.6 (reworks v16 / v16_enhanced): section "v1.6" below. Published .nxc: 1.4 (1.5 was not packaged).
Open: .nxc 1.6, the owner's look, hardware, speed 0.9999 (below 1.00, flagged).

48K. Code: nexclash/dizzy6.py (TidPatch slot1 + unpatched plotter/eraser copy at 0x2000 for the
mirror calls; nexclash.py _auto_dizzy6). Profile: docs/profiles/dizzy6_prince_of_the_yolkfolk.json.
Reference files (private repo,
specnext/reference/prince_of_the_yolkfolk/): Dizzy6.z80 (md5 dd6cd7a3), try1.rzx, try2.rzx, try3.rzx.
In selftest (docs/records/dizzy6.json): rebuild from stored decisions; verify against try1.rzx (~3 min).

| Output | MD5 | Status |
|---|---|---|
| Dizzy6.nex | e02faca34df9504cc1f2f162e0ef791e | |
| Dizzy6_sprites.nex (slot1) | f491e1f6621559ccc4d36de3535ff5d0 | verified (try1.rzx 1,537 plots, auto RZX 29, 780-case mirror selftest); hardware untested |

Stays slot1: the self-modifying plotter copy needs RAM at 0x2000; tail in the player undo buffer
23552 (88 bytes, write-first). Relies on locked 7FFD writes not remapping MMU (VHDL; hardware to
confirm with this build).

## Facts
Dizzy 6 / Prince of the Yolkfolk (48K .z80 v1, PC 65021 = IM2 vector -> JP 61478, SP 40085,
DI; full map in dizzy6_prince_of_the_yolkfolk.json): plotter 38351 / eraser 38667 (code ends
38721; variables 38721-38740 follow), player plot site JP at 38974, undo buffer selected by
pointer 38731 (eraser `LD SP,(38731)`, plotter `LD DE,(38731)`): player 23552, mirror 23652;
frame table 25849; wipe 36389 (IX 23848); box 36988 (var 38348); ISR hide call 61507 (tick
37108); pixel test 39792. SECOND FIGURE: actor handlers 33655/33669 (reached via room/actor
tables, not CALLs) draw a MIRRORED player copy (X = 58 - X, frame via map at 33757) with
CALL plotter at 33741 and CALL eraser at 33680 after `LD BC,23652 / LD (38731),BC`, then restore
the pointer to 23552. Printer buffer USED; ROM not read and never written (0x0000-0x3FFF, both RZX); dead stack 48 bytes (low-water 40037);
no player-dependent pixel tests; screen writers over the player at 36213-36273 are xor/keep
(object plot), 36074/37030 overwrite. No RZX has reached the mirror actor yet (room unknown).

## Open
- Record a pass through the mirror room (verify that path against real play).
- evidence.json not updated for 'tid_mirror' (_auto_dizzy6 skips _learn).
- Possible hybrid: alt ROM hooks + plotter copy in a slot-0 RAM page (IM2 game).

## Rework (opt-in) v128: the 128K release (engine `yolk128`; Jon Attree, 2026-11-06)
Dean's builds (e02faca3 / f491e1f6) are untouched and stay his record's; `selftest --game dizzy6` rebuilds them and
this rework = recorded.
- Why: the 128K release plays AY music. The game ISR (0xF026) CALLs 0x78DA after the hide call at 0xF043, which pages
  bank 3 (OUT 0x7FFD = 0x13), CALLs 0xC0E4 and pages bank 0 back (0x10): an unlocked 7FFD write every frame, which
  resets MMU slots 0/1 to ROM, so Dean's slot-1 RAM page cannot stay mapped. identify() finds Dean's profile in banks
  5 / 2 / 0, every patch site and the mirror calls the same bytes.
- Input: TOSEC `...(128K)[a][a][aka Dizzy VI - Prince of the Yolkfolk].z80` (292c1b1c): saved at the title in the
  game's key test 0x90B2 (DI, SP 0x9C8F). The main dump (f48f63cc) is saved inside the interrupt handler (return
  0xF046 on the stack, interrupts already re-enabled by that key test) and carries the Infinite Lives POKE (0x78AB =
  0xB6); the [a2] dump (f9a741d2) is saved in the BASIC loader at the loading screen and runs the 128K ROMs first.
- `nexclash/yolk128.py` (Dean's build.TidPatch altrom and dizzy6.layout / relocated_copy: used, not copied): whole alt
  ROM image 1 = Sinclair's ROM + Dean's hooks at 0x386E + his mirror copy at 0x2000 (the game never runs or reads that
  ROM: the verifier counts every ROM access); image 0 = the 128K ROM 0. The actor's plot CALL (0x83CD) goes to the
  copy in the alt ROM (the plotter half never writes to itself). The actor's erase CALL (0x8390, always after the
  actor's own DI) goes to a trampoline: NEXTREG 0x51,24 (RAM page 24, the alt ROM's copy source: the same bytes) and
  JP the eraser copy, whose self-modified operand then lands in RAM; its last six bytes (LD SP,(spsave) / EI / RET)
  JP to their copy behind NEXTREG 0x51,0xFF, so the eraser runs on the original's stack. Tail in the undo buffer
  0x5C00 (Dean's decision, 53 of 88 bytes; never read before written in any recording); the printer buffer (the
  bit-reverse table at 0x5B00) put back after NEXLOAD; the plot hook at 28 MHz between Magicland's head / tail
  (incoming speed latched on the stack, restored before JP plotter); the other hooks and the trampoline never touch
  NR 7. A 128K copy of the TID verifier with the mirror events (the original routine on the patched-screen model
  against the copy; the model then follows the mirrored Dizzy, who stays on the ULA), guards for ROM access, R, the
  hook stack (above the code end 0x9C32), slot 1 left on page 24, alt ROM writes and the tail.
- The mirror: room 40 "DOUBLE TROUBLE!", object 54 (0x7DD8, type 18; handlers 0x8377 first draw / 0x8385 update via
  the tables 0x7F31 / 0x7F69). Rooms: 0x9763 (start room 31 "TRAPPED"); objects 0x7AAE, 77 x 15 bytes (room, type).
  The game's developer room skip: 0x77C2 = 0, then hold C with X / Z (room +-1) or M / K (+-25); SPACE leaves it.
  The mirror recordings poke 0x77C2 = 0 into their first snapshot and use it to reach room 40.
- Keys: SPACE starts at the title and jumps, Z / X walk, ENTER the inventory, Q quits. Game loop: 0x7864 waits for 4
  frames on the ISR counter 0x976F; 0x786E runs once per update (the pace probe). Dizzy x / y: 0x974D / 0x974E.
- R: no LD A,R / LD R,A runs in any recording.
- Results (2026-11-06): plain 6ace08da, sprites 74e0da60, boot OK. mirror1 / mirror2 (6,013 / 6,330 frames in room 40)
  and walk1-3 (12,008 / 12,015 / 12,163 frames): every hook event identical (8,182 plots, 8,779 sprite pictures
  pixel-perfect, 8,686 erases, 18,603 ISR, 130 wipes, 90 boxes, 1,022 mirror plots, 989 mirror erases); mirror1,
  mirror2, walk2 IDENTICAL; walk1 / walk3 FAILED on 5 of 171,382 pixel tests (0x48C5 / 0x4DC6, PC 0x9B78 / 0x9B7D):
  an object drawn over Dizzy (0x8D76 / 0x8D7E) and then his eraser's XOR (0x972C) leaves a hole or a ghost pixel in
  the original that the build does not have (Magicland's PARTIAL; Dean's 48K build has the same design). 2 mirror1
  plots differ only in B (the original plots over the mirrored Dizzy's pixels): B is dead (20,000 instructions on
  with either value: same RAM and registers). 8 negatives detected; clock matrix 7 sites x 4 clocks = 28 PASS, forced
  3.5 MHz exit detected; ROM paths pass; tail never read before written; hook stack low water 0x9C5F.
  JNext: pace ORIGINAL (probe 0x786E, 10 trials a scene, lockstep in all 30: +0.00 % everywhere; AY 700 data writes a
  second, as the original); flicker 0 / 0 / 0; soak 15 min: no freeze, one LOOP warning on the 4-frame wait 0x7864 with
  Dizzy moving (viewed). Cheats: Infinite Lives, five immunities, Extra energy, 20 cherries kept (simulator);
  Animation speed (asks a value) and the second Infinite lives (writes into the AY paging routine 0x78B2: the game
  stops) dropped. Loading screen from the tape (headerless 6,912-byte block), stub in bank 13.
- Enhanced: EASY for Dizzy: all 39 frames (4,602 bytes) byte-identical to Treasure Island Dizzy's, which the .256
  colours. The mirrored Dizzy stays on the ULA (2-colour) in an Enhanced set too. Mock-up: pilot
  runs/dean_prince_of_the_yolkfolk/out/yolk_enhanced_mockup.png.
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
- Results: the 5 recordings (mirror1 / mirror2 in Double Trouble, walk1-3 from the start) on v13 and v13_enhanced: every hook event identical (8,617 plots, 8,686 erases, 1,022 mirror plots, 989 mirror erases, 18,603 ISR, 90 boxes), but walk1 / walk3 hold the same 5 of 171,382 pixel tests as v128 (the eraser holes), so selftest reports FAILED and the record keeps its 2026-11-05 stamp, as with v128; 8 negatives detected; clock matrix 28 cases PASS.
- Package: the new builds + 1.2's loading-screen bytes (stub bank 13, bank 5 screen, entry), checked disjoint from the
  colour change. Test copy ~/nxc-test/Prince of the Yolkfolk 1.3 test (.nxc 29fd6d69). Pace: hook code unchanged, 1.2's measurements hold. The mirrored Dizzy of Double Trouble stays on the ULA in both sets.
- Hardware checklist (1.3): default Dizzy bright white in every room; Enhanced Dizzy coloured in every pose, no stray
  pixels, boxes still hide him; a cheat with Enhanced on.

## Painting sheet (2026-11-30)
- `python -m nexclash.dizzy_sheets sheet ENHANCED.nex -o PREFIX`: Dizzy's 39 frames, all carried exactly, pre-filled with the published Enhanced colours; the same picture as the series sheet (games/tid_engine.md). yolk128 RECOLOUR (rework v13_enhanced): the unchanged sheet gives the published Enhanced .nex back byte for byte (da5a7f80); a painting of one pose changes that frame's pixels only (84 of 84). Selftest: rework_recolour_guard.
- Left on the ULA: the Yolkfolk, object images 148, 149, 161, 162, 223, 224 and 247 (table 0xAE87, graphics 0xB087; up to 48 x 24, 6 sprites); reference picture in ~/nxc-test/Dizzy series painting sheets.
  Engine plan (not built): a sprite overlay as Crystal Kingdom's. Hook the object renderer where it selects the image (Treasure Island's selector code, here at 0x8AA5) for those image numbers only; lay sprites over the ULA draw from build-time patterns (the ULA write stays: the pixel test reads the screen); hide them with Dizzy's hide hooks (room wipe, box, ISR) and when the object is drawn again or erased; a sheet group keyed by graphics byte; recordings that reach each Yolkfolk (a room skip). Patterns: Dizzy takes 103 of 128 4-bit patterns, so the Yolkfolk need their own bank or uploads on demand.
- The mirrored Dizzy of Double Trouble (room 40) draws Dizzy's own frames: the actor picks the opposite pose through the map at 33757 (0-1 kept, 2-8 reversed, 9-16 and 17-24 swapped, 25-31 and 32-38 swapped). Reference picture: mirror1 frames 1500 / 1800 / 2100. Engine plan (not built): at the actor's plot CALL (0x83CD) and erase CALL (0x8390, already hooked to the copy and the trampoline) show and hide sprites 4-7 with Dizzy's own table entry for the mapped frame at X = 58 - X, keep or drop the copy's ULA writes as the pixel tests require (mirror1 shows the original plots over his pixels), verify on mirror1 / mirror2. He then takes Dizzy's paint with no sheet of his own.

## Every graphic in colour, v1.4 (2026-11-30, Jon Attree)
The owner: "the ask was for more sprites, items etc. so its a real colour enhanced". Rework v14_enhanced (version 1.4;
NEXCLASH_DIZZY_OBJECTS=1 with the series' colour source): v13_enhanced plus the Layer 2 colour surface of
nexclash/tid_layer2.py over everything the object renderer, the room wipe and the box clear draw (games/tid_engine.md
"Every graphic in colour"). The default set stays v13.
- Colours carried from Treasure Island Dizzy's Spec256 source by bitmap: 53 of 218 images (10 byte for byte, 37 moved,
  1 mirrored, 5 a few pixels apart): 39 of the 43 letters and digits, the water, branches, grass tufts, cherries and two
  more; 164 left to paint (the Yolkfolk, images 148, 149, 161, 162, 223, 224 and 247, among them), 1 blank. 45 images
  appear in the five recordings. Inventory: ~/nxc-test/Dizzy full colour/Prince_of_the_Yolkfolk_inventory.txt.
- Proof, the 5 recordings: every colour event IDENTICAL: 1,145,149 whole-byte rows, 276,712 half-byte rows, 17,680 wipe
  rows, 3,584 box rows (registers, memory, speed, MMU; 1,443,125 Layer 2 rows as the model; 2,997,807 ULA bytes as its
  1-bit image); no ULA write under a coloured pixel, the mirrored Dizzy of Double Trouble and the energy bar included;
  141,186 renderer entries at 28 MHz. The 5 pixel tests on walk1 / walk3 (the original eraser's holes) are untouched:
  the colour surface never changes the ULA or Dizzy's handling, so it neither fixes nor worsens them (PARTIAL as before).
- Pace, flicker, soak, pictures: games/tid_engine.md "Painted Enhanced" (OverSpec, the painted test copy; the
  carried build's earlier OverSpec lockstep spans were cut short by state reads inside colour hooks); JNext 1.3.5 on
  the carried build: games/tid_engine.md "Pace".
- The mirrored Dizzy of Double Trouble stays on the ULA (its frames are Dizzy's; sprites for him: games notes above).
- Hardware checklist (1.4, painted): Enhanced: every picture in its painted colours (Dizzy, the Yolkfolk, items,
  creatures, scenery), black outlines kept; the letters and digits in the game's own colours; flames keep their
  painted colours (they move, no colour flashing); Double Trouble's mirrored Dizzy whole (as the game draws him); no
  painted remains after a room change, the inventory or a death;
  music and speed as before; a cheat with Enhanced on. Default: as 1.3.

## v1.5: Dizzy kept beside the inventory boxes (2026-12-21)
The hook differential tester (nexclash.hookdiff, 600 frames, 3 samples) on the 1.3 sprites build: FAULT, "missing at
hook 0x907C" (the box clear, Dean's T_BOX), 8 frames from frame 217, 14 px at (46, 148)-(50, 151), and 442 frames in
all: T_BOX switched the sprites off for every box until the next plot, so Dizzy's body bottom and feet below the
inventory's first box vanished where the original keeps them (Fantasy World's v1.5 fault, games/fantasy_world_dizzy.md
"v1.5"; the idea carried, not the code).
- The game draws every box as a window: 0x8F50 CALL 0x8FE7 (rope lines 8 rows above and below), CALL 0x9040 (rope
  columns 16 rows beyond, a byte or two each side), CALL 0x907C (the clear), all stores; the inventory opens two boxes,
  the second's rope line over the first's kept part. So a box can cover part of Dizzy, and a sprite cannot be partly
  on: Fantasy World's test (the box against his 32 x 32 sprite box) hides him whole there, as 1.3 did.
- Fix (yolk128 `wrap_box`, box site 0x907C, NEXCLASH_YOLK_V15=1): from the undo record (0x5C00) the hook marks, per
  byte column of his last plot, the rows the frame and the clear cover; the kept ink cells' bounding box goes to the
  sprite clip window (NEXTREG 0x1C,2 then four writes to 0x19) when no covered cell lies inside it, else the sprites go
  off (NEXTREG 0x15,0), and a box clear of him keeps him whole. The kept rectangle stays in RAM page 24 (4 bytes, mapped
  at slot 1 with interrupts off; NR 0x7F bit 1 = valid) so the second box narrows it; the plot hook resets the window.
  The wrapper (26-byte frame on the game's stack) sits after the mirror plotter copy at 0x2000 (the hooks' space at
  0x386E is full); stack use stays inside the verifier's dead window.
- Verifier: a clip model in the replay (NR 0x1C / 0x19 and the page-24 rectangle), box events checked against
  `box_policy` (hide / keep / clip with the expected rectangle) and no visible sprite pixel on a frame or clear byte;
  `box_cases`: captured box states with Dizzy at 7 tops x 8 columns x 3 ink and rectangle variants; negative control:
  the v1.4 box hook (`v15_negative`).
- Results: rework v15 on the 5 recordings: every hook event IDENTICAL (8,617 plots, 8,779 sprite pictures pixel-perfect, 1,022 mirror plots), 90 boxes: 25 clipped to the kept part, 40 hidden, 6 kept whole, 19 with the sprites already off;
  the same 5 pixel tests as v128 (PARTIAL); unit 1,680 box cases as the model, the v1.4 hook caught at 1,315; 8
  negatives; clock matrix 28 cases PASS. v15_enhanced: the same plus the Layer 2 checks as v14_enhanced (1,443,125
  rows as modelled, 3,584 box rows). `selftest.py --game dizzy6 --verify --stamp` PASSED, stamped 2026-12-21;
  v13 / v13_enhanced / v14_enhanced superseded.
- Tester on the v1.5 sprites build e4dccdb94fe40f80133891c782fc7282: PASS (600 frames, 4 sites, 60 variations); on 1.3:
  FAULT as above.
- Pace (JNext, probe 0x786E, 600 updates; the pace profile Magicland's keys: SPACE start / jump, Z / X, ENTER):
  +0.05 % all, -0.03 % quiet, +0.17 % busy (worst ratio 0.99835, below 1.00: flagged to revisit), hook time 0.07 %;
  AY 700 a second, interrupts 50, as the original.
- Builds: v15 sprites e4dccdb94fe40f80133891c782fc7282 (plain 60a5a9ebaaa317c09cc74a8c1662b364 as v13), v15_enhanced
  sprites c6d99694b4ac99c9da0284b4b0ed57cf (unpainted); with V15 unset the older reworks rebuild byte-identical.
- Hardware checklist (1.5): open the inventory with Dizzy at the box's edge: the part of him below the rope shows,
  nothing over the rope or the box; a box clear of him leaves him whole; no clipped Dizzy after the box closes.

## v1.6: a window takes only its own bytes from Dizzy (2026-12-26)
- Fault left in 1.5: the same box model as Magicland's (outer rope columns taken as solid; all of him hidden
  where the kept part was no rectangle).
- Fix (nexclash/tid_box.py, asm/dizzy_box_hooks.asm, NEXCLASH_DIZZY_BOX=1 on top of v1.5): at each window the hook
  takes from copies of his patterns (places 124-127) exactly the bytes the original's rope and clear routines store.
  No clip window, no whole-figure hide; a second window adds to the first; the next plot shows him whole.
- Proof: the recording replayed in full (selftest --verify: v16 and v16_enhanced pass); window check on a cut with
  an inventory: v15 FAULT, v16 PASS; pictures in JNext and OverSpec. No full-length replay of v16.
- Builds: v16 sprites 9842f3f83f53b9170000768c49abb2a4, v16_enhanced sprites 7927ac9a42decf2fc0c4512bf0a6da13. Speed (JNext): 0.9999 (below 1.00, flagged).
- Not yet done: .nxc 1.6, the owner's look, hardware.
- Open: the same look fault (Dizzy hidden beside a window) is measured by nexclash.windowcheck in Crystal Kingdom
  Dizzy (a few pixels), Spellbound Dizzy (dizzy5), Treasure Island Dizzy and Prince's own 48K build. Not repaired.

## Lessons
- [kb lesson.clip-window-keeps-figure-part] failed: as Magicland's v1.6: one clip rectangle cannot follow a window's
  frame. Cut the bytes from the patterns (nexclash/tid_box.py).
- [kb lesson.clip-window-keeps-figure-part] A box that covers part of the figure: the sprite clip window shows the kept
  part (bounding box of the kept ink cells, else hide), the kept rectangle stored between the inventory's two boxes
  (demonstrated: tester PASS, 25 clipped boxes in the recordings).
- [local: a hook's local frame on the game's stack must stay inside the verifier's dead window (40 bytes below the
  return SP): a 32-byte frame plus pushes wrote 0x9C5F-0x9C66 below it (box MISMATCH); 26 bytes and one saved register fixed it]
- [local: the hooks' space at 0x386E was full (661-byte box wrapper); the mirror plotter copy's page at 0x2000 has room
  after the copy, which the game never runs or reads]
- [none: the painted round's findings are in games/fantasy_world_dizzy.md Lessons (the same engine and harness)]
- [local: the mirrored Dizzy draws Dizzy's own frames through a pose map (33757), so sprites for him would carry his paint with no sheet of their own]
- [kb lesson.carry-paint-across-series: the note "3, 4, 6 reuse Treasure Island's paint" was wrong (1.2 had no Enhanced
  set); its 39 frames are Treasure Island's byte for byte, so the paint carried whole (demonstrated)]
- [tool dizzy_series.kinds] The TID-format verifiers read ink as palette index 2: an Enhanced bank is checked through
  the pixel kinds kept beside it (9 where a coloured pixel has no kind), so a broken bank still fails (demonstrated:
  the nibble-swap negative caught).
- [local: a self-modifying routine copy can run from the alt ROM image when its RAM twin (the stub's copy source page)
  is mapped at slot 1 only around the call, with interrupts already off; identical bytes in both views make the switch
  safe]
- [local: the TOSEC main 128K dump carries the Infinite Lives POKE (0x78AB = 0xB6): diff dumps before choosing]
- [kb lesson.recording-room-skip: a game's developer room skip (0x77C2 = 0, C + direction) reaches a far room for a recording honestly] 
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
- patch.restore-speed: used (the plot hook's head / tail, Magicland's: the incoming speed latched on the stack)
- verify.update-locked-pace: helped (probe 0x786E)
- patch.isr-deferral: corrected (r2: the latch read just before EI)
- patch.restore-speed: used (the renderer's 28 MHz scope keeps the caller's speed on the stack)

## Lesson use
- [none: v1.5 started from the hook differential tester's fault and Fantasy World's v1.5 notes (a game's notes, not a
  shared lesson); no shared lesson covered a box over part of a figure]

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
