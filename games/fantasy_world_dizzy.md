# Fantasy World Dizzy (Dizzy 3, Codemasters) - TID engine, generic builder

## Next session
2026-12-26: v1.6 (reworks v16 / v16_enhanced): section "v1.6" below. Published .nxc: 1.5 (jattree/nxc).
Open: .nxc 1.6, the owner's look, hardware, speed 0.9999 (below 1.00, flagged).

48K. Engine facts shared with Treasure Island / Magicland: games/tid_engine.md.
Builder: generic (nexclash/build.py, identify.py, templates.json; strategy altrom by default).
Profile: docs/profiles/dizzy3_fantasy_world_dizzy.json; signatures.json (`tid_engine`).
Reference files (private repo, specnext/reference/fantasy_world_dizzy/): the "(a)" keyboard
snapshot (md5 876f474b; selftest input fantasy_world_dizzy.z80) and dizzy3rzx.

| Output | MD5 | Status |
|---|---|---|
| fantasy_world_dizzy_sprites.nex (altrom) | 9182f2f8b4b0dc55b59a69728568b403 | verified; baselined 2026-10-11; hardware untested |
| fantasy_world_dizzy.nex (plain) | cd620010e2f61af0002e76718945716f | |
| `--strategy printer` (old build) | c09213beaec1572c0228985dae89bd77 | reproduced by selftest |

Verified: dizzy3rzx 8,761 frames - 1,613 plots, 1,591 erases, 3,319 ISR, 44 wipes, 40 boxes;
30,976 pixel tests unaffected: all identical (docs/VERIFICATION.md).

## Facts (addresses; engine routines described in tid_engine.md)
- Figure plotters: 0xDD81-0xDEF1: the 128K release's object plotter
- Plotter 56705, eraser 57020; plot site JP at 63940; undo buffer 57083; frame table 57183.
- Room wipe 61865; box 62343; ISR hide call 63725; pixel test 64672.
- No game logic reads the player's pixels (no virtual read: boxes overwrite the player).
- Printer buffer free; ROM not used; stack SP 0x5FF2.
- Byte 62569 = 255 enables Kempston: use the keyboard snapshot ("(a)").
- Executes `LD R,A` (machine.py re-runs such frames with exact counting).

## Open
- Hardware test of the altrom build.
- The toolkit's pace / flicker / soak drive JNext only; this round's OverSpec checks were a scratch harness.

## Hardware checklist
1. Game starts with keyboard controls; music and timing unchanged.
2. Dizzy is sprites: animates, faces both ways, no clash, no leftovers on moves / room changes.
3. Inventory and dialogue boxes: Dizzy hidden behind them as in the original.
4. Lives lost / respawn: no stale sprite.
5. Faults: Fuse "Record from snapshot", autosave off, send the RZX (+ where).

## Rework (opt-in) v128: the 128K release (engine `fwd128`; Jon Attree, 2026-11-05)
Dean's builds (cd620010 / 9182f2f8, and the printer repro c09213be) are untouched and stay his record's;
`selftest --game fantasy_world_dizzy` rebuilds them and this rework = recorded.
- Why: the 128K release plays AY music from bank 3 (0x6176 pages it in, CALL 0xC003). The 48K-128K program is one
  program: identify() finds the same profile in banks 5 / 2 / 0 as in Dean's 48K snapshot, every patch site the same.
- Input: TOSEC `Dizzy 3 - Fantasy World Dizzy (1989)(Code Masters)(128K)[a2][a2].z80` (2f84d85c): the 128K release
  saved at the title (PC 0xF419, SP 0x5FF2, EI), like Dean's 48K snapshot. The main dump (128K).z80 (c7d3e567) has the
  same code but was saved in play, mid-plot (DI, SP 0xDFC3 inside the plotter's graphics: no place for the tail).
  Byte 62569 = 255 in every 128K dump: Kempston is read as well as the keys (0xF449); the keyboard always works.
- `nexclash/fwd128.py` (Dean's build.TidPatch, templates.json slot1 hooks: used, not copied): 128K detector / apply;
  tail at 0x5B00 and a speed latch at 0x5BFF in the printer buffer (128K ROM 0's paging routines, which this game
  never calls; the verifier fails any read or write of it by the game); whole alt ROM image as the build's own complete
  image 1 in bank 12 (Sinclair's ROM + the hook bytes, as tid128 / Cauldron: no bank 47, so a loading screen's stub
  fits in bank 13); a 128K copy of nexclash/verify.py that ends the ISR event where the hook hands over to 0x6176,
  fails bank paging inside an event and alt ROM hook bytes read by the game; the plot site goes to a wrapper that
  latches NR 7, runs Dean's plot hook at 28 MHz and restores the speed before JP plotter (the other four hooks are
  1-3 NEXTREGs each, shorter than a speed switch, and never touch NR 7); the every-site clock matrix.
- Keys: SPACE starts at the title and jumps, Z / X walk, ENTER the inventory (a tap: held, it reopens), Q quits.
- Game loop: 0xA705 waits for 3 frames on the ISR counter 0xF931; 0xA711 runs once per update (the pace probe).
  Dialogue / death boxes and the title poll 0xF42E with no update: the pace trials tap SPACE after 400 polls.
- R: no LD A,R executed in any recording (the two ED 5F / ED 4F byte pairs are graphics), so R needs no preserving.
- Results (2026-11-05): plain 9efc6a20, sprites 4dc1f8c6, boot OK; walk1-3 (12,010 / 12,007 / 12,004 frames)
  IDENTICAL: 5,983 plots pixel-perfect, 5,935 erases, 12,122 ISR (104 on the hide path, 2 hiding a shown Dizzy),
  100 wipes, 96 boxes, every hook; 4 negatives detected (nibbles, frame table, ISR never hides: on walk2 only, wipe
  never hides); clock matrix 5 sites x 4 clocks PASS, forced 3.5 MHz exit detected; ROM paths pass; tail never read
  before written. JNext: pace ORIGINAL (probe 0xA711, 10 trials a scene, lockstep throughout: quiet +0.00 %, busy mean
  +0.02 % (max +0.09 %), sound +0.00 %; AY 540-550 writes a second as the original), flicker: 3 out-of-step frames,
  all Dizzy standing in the animated fire (its ULA redraw under the sprite on its own cycle; Dizzy whole), 0 vanished,
  0 transients; soak 15 min clean. Pace was measured on 80735319 (the bank-47 fill), whose booted ROM view, RAM,
  registers (all but the stub's T), alt images and paging equal 4dc1f8c6's (work/equiv_b0_b2.log).
  Cheats (.pok of the dump): Infinite lives, Immune to flame (play, the start room's fire); Immune to rat, dragon's
  fire, armorog, gator, sharp daggers (their rooms not reached: unit run at each POKE site with the collision flag set);
  Lives dropped (asks for a value). Loading screen: the tape's (fe04d9, the all2 batch's DIZZY3), stub in bank 13.
- Enhanced: EASY for Dizzy. No Fantasy World .256, but FWD's 39 frames (4,556 bytes from 0xDFAD) are byte-identical to
  Treasure Island Dizzy's, whose .256 (Spec256-256-all38) colours all of them. The scenery stays 2-colour (bitmap
  rooms, no .256). Mock-up: pilot runs/dean_fantasy_world_dizzy/out/fwd_enhanced_mockup.png.
- Seen: Dizzy shows light grey (Dean's palette entry), the original's cell bright white (as Treasure Island).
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
- Results: the 3 walks of the 128K release (12,010 / 12,007 / 12,004 frames: the dungeon, the troll's dialogue, deaths in the fire, a game over and restart, the inventory, the Smuggler's Hideout) IDENTICAL on v13 and v13_enhanced: 5,983 plots pixel-perfect, 5,935 erases, 12,122 ISR (104 on the hide path), 100 wipes, 96 boxes; 4 negatives detected; clock matrix 20 cases PASS, forced 3.5 MHz exit detected; ROM paths pass. selftest --verify --stamp 2026-11-30: stamped verified (v128 superseded: rebuilt, not replayed).
- Package: the new builds + 1.2's loading-screen bytes (stub bank 13, bank 5 screen, entry), checked disjoint from the
  colour change. Test copy ~/nxc-test/Fantasy World Dizzy 1.3 test (.nxc 77946eef). Pace: hook code unchanged, 1.2's measurements hold.
- Hardware checklist (1.3): default Dizzy bright white in every room; Enhanced Dizzy coloured in every pose, no stray
  pixels, boxes still hide him; a cheat with Enhanced on.

## Painting sheet (2026-11-30)
- `python -m nexclash.dizzy_sheets sheet ENHANCED.nex -o PREFIX`: Dizzy's 39 frames, all carried exactly, pre-filled with the published Enhanced colours; the same picture as the series sheet (games/tid_engine.md). fwd128 RECOLOUR (rework v13_enhanced): the unchanged sheet gives the published Enhanced .nex back byte for byte (84ce84a8); a painting of one pose changes that frame's pixels only (84 of 84). Selftest: rework_recolour_guard.
- Left on the ULA: the Yolkfolk, object images 32-37 (table 0xBEF9, graphics 0xC0F9; 24 x 19 to 24 x 28); reference picture in ~/nxc-test/Dizzy series painting sheets.
  Engine plan (not built): a sprite overlay as Crystal Kingdom's. Hook the object renderer where it selects the image (Treasure Island's selector code, here at 0xBB71) for those image numbers only; lay sprites over the ULA draw from build-time patterns (the ULA write stays: the pixel test reads the screen); hide them with Dizzy's hide hooks (room wipe, box, ISR) and when the object is drawn again or erased; a sheet group keyed by graphics byte; recordings that reach each Yolkfolk (a room skip). Patterns: Dizzy takes 103 of 128 4-bit patterns, so the Yolkfolk need their own bank or uploads on demand.

## Every graphic in colour, v1.4 (2026-11-30, Jon Attree)
The owner: "the ask was for more sprites, items etc. so its a real colour enhanced". Rework v14_enhanced (version 1.4;
NEXCLASH_DIZZY_OBJECTS=1 with the series' colour source): v13_enhanced plus the Layer 2 colour surface of
nexclash/tid_layer2.py over everything the object renderer, the room wipe and the box clear draw (design and addresses:
games/tid_engine.md "Every graphic in colour"). The default set stays v13 (1.3's bytes).
- Colours carried from Treasure Island Dizzy's Spec256 source by bitmap: 59 of 196 images (12 byte for byte, 39 the same
  picture moved, 1 mirrored, 7 a few pixels apart): 39 of the 43 letters and digits, the coin, bucket, bag, key, water,
  torch, a tree top, branches, grass tufts, cherries and two more; 136 left to paint (the Yolkfolk, images 32-37, among them), 1 blank. 38 images
  appear in the three walks. Inventory: ~/nxc-test/Dizzy full colour/Fantasy_World_Dizzy_inventory.txt.
- Proof, the 3 walks (36,021 frames): every colour event IDENTICAL: 1,037,016 whole-byte rows, 661,238 half-byte rows,
  13,600 wipe rows, 3,648 box rows against the original's displaced instructions (registers, memory, speed, MMU) and
  the independent model (1,715,502 Layer 2 rows; 3,939,496 ULA bytes the game wrote as the model's 1-bit image); no ULA
  write under a coloured pixel; 148,749 renderer entries at 28 MHz. Unit: 64 clock / interrupt-state cases, the
  latched-interrupt, stale-latch, LD A,I glitch and renderer-scope (4 clocks) cases; 7 broken builds caught.
- Pace, flicker, soak, pictures: games/tid_engine.md "Painted Enhanced" (OverSpec, the painted test copy; the
  carried build's earlier OverSpec lockstep spans were cut short by state reads inside colour hooks); JNext 1.3.5 on
  the carried build: games/tid_engine.md "Pace".
- Sheet: the painting sheet now has the object images too (carried and left to paint in their own rows, the Layer 2
  palette as swatches; keys I<image MD5>R<row>B<byte>, so a painting reaches every game with the same image); the
  unchanged sheet gives the build back byte for byte; one Yolkfolk image painted changed its 12 pixels and 2 skip flags.
- Hardware checklist (1.4, painted): Enhanced: every picture in its painted colours (Dizzy, the Yolkfolk, items,
  creatures, scenery), black outlines kept; the letters and digits in the game's own colours; flames keep their
  painted colours (they move, no colour flashing); no painted remains after a room change, the inventory or a death;
  music and speed as before; a cheat with Enhanced on. Default: as 1.3.

## v1.5: the upside-down world and the message boxes (2026-12-20, player report)
Report: "in upside-down screens Dizzy walks on ceilings, when you use items Dizzy disappears, Dizzy is orange".
Reproduced in OverSpec headless (--cold, fresh data folder), the published 1.4 against the plain .nex in the same
state: Dizzy put in the well shaft (room 39, X 17, top) falls out of its bottom and the game turns the world over
(room 23, "A STRANGE NEW WORLD!").
- Upside-down world: 0xF879 swaps row-table entries 0x62A4.. with 0x63B2.. (68 pairs: play-area rows 48-183
  reversed); F942 = the table's state, F943 = the wanted one, toggled only at 0xA6E9 (room 39 to 23); F870 syncs at
  every room draw, F868 / F870 un-flip and re-flip around text. The plotter draws through the table, so the original
  shows Dizzy upside down; the plot hook placed the sprites as if the table were plain (upright, on the ceiling). Fix
  (fwd128 `_wrap_fix`, after T_PLOT): when row 48's entry holds row 183's address (high byte 0x57), sprites 2, 3 go to
  Y 264 - L and 0, 1 to Y 280 - L with the Y mirror bit. Residual: the one frame Dizzy's box crosses row 48 or 183 at
  a room change there, the original draws the outside rows unreversed; the sprite mirrors the whole figure.
- No second draw path (Dean's lead "a missed jump in that room"): the plotter 0xDD81 has one entry, the hooked JP at
  0xF9C4; the eraser 0xDEBC is CALLed from 0xA74C and 0xFA2F, all run in the walks (rzxplay --map); every other
  CALL/JP pattern into either is data or an instruction's interior. OverSpec breakpoints in room 23 upside down agree.
  What the walks never ran: the reversal 0xF879 and its trigger 0xA6D4 / 0xA6E9.
- Message boxes: T_BOX switched the sprites off for every box until the next plot, so Dizzy vanished for a whole
  dialogue where the original keeps him beside the box. v1.5 (`_wrap_box`) hid him only when the box met his
  32 x 32 sprite square; v1.6 below replaces that.
- Orange Dizzy: the published 1.4 Enhanced shows him white with red gloves; 1.3 Enhanced (nxc 05fd979) and any
  unpainted v14_enhanced / v15_enhanced show him orange (Treasure Island's Spec256 Dizzy). The palette load has no
  path to orange.
- Siblings: no row-table reversal in Treasure Island, Magicland or Prince (byte search); Magicland and Prince share
  the box hook (by the code they hide Dizzy behind boxes clear of him; their OverSpec probe reached only covering
  boxes); tid128 has no box hook. Their fixes go in their own engines.
- Verifier: sprite pixels honour the mirror bits; a box event fails on a visible sprite pixel under the box or on
  sprites off with Dizzy clear of it; `v15_cases`: 0xF879 on captured plot states and the original plotter at 9
  positions, plain and upside down; captured box states clear of and over the box, both worlds; negative control:
  the v1.4 hooks (`FwdPatch128(prof, fix=False)`).
- Results (`selftest.py --game fantasy_world_dizzy --verify --stamp` PASSED, stamped 2026-12-20; v13 / v13_enhanced /
  v14_enhanced superseded): rework v15 on the three walks IDENTICAL, 5,983 plots pixel-perfect, 5,935 erases,
  12,122 ISR, 100 wipes, 96 boxes (80 kept clear of Dizzy, 16 hidden over him), 4 negatives, clock matrix 20 cases;
  unit: 54 plain + 54 upside-down plots, 72 box cases; the v1.4 hooks caught at 54 + 36 cases. v15_enhanced: the
  same plus the Layer 2 checks.
- Builds: v15 sprites 4e1e882ed2d4bd213bfc4647ae96287d (plain 5c664b76785e20e2d52851aa17da064e as v13), v15_enhanced
  sprites 07bd43865a1770b2555a45f352970d58 (unpainted); with V15 unset v13 and v14_enhanced rebuild byte-identical.
  The 1.4 painting read back from the published Enhanced and recoloured onto v15_enhanced:
  fcd9b1a5ffa422c1400374d3be4800ea, differing from 1.4 Enhanced only in the hook bank and the box site.

## v1.6: a window takes only its own bytes from Dizzy (2026-12-26)
- Fault left in 1.5: a box meeting part of his square hid all of him, and the rope frame was ignored.
- Fix (nexclash/tid_box.py, asm/dizzy_box_hooks.asm, NEXCLASH_DIZZY_BOX=1 on top of v1.5): at each window the hook
  takes from copies of his patterns (places 124-127) exactly the bytes the original's rope and clear routines store.
  No clip window, no whole-figure hide; a second window adds to the first; the next plot shows him whole.
- Proof: the recordings replayed on v16 and v16_enhanced pass (selftest --verify); window check on a cut with an
  inventory: v15 FAULT, v16 PASS; pictures in JNext and OverSpec.
- Builds: v16 sprites 48093826f5a8f5832d91e1c1eec948e5, v16_enhanced sprites 1a218cf6b48cee9631f3a760314b025a. Speed (JNext): 0.9999 (below 1.00, flagged).
- Not yet done: .nxc 1.6, the owner's look, hardware.
- Open: the same look fault (Dizzy hidden beside a window) is measured by nexclash.windowcheck in Crystal Kingdom
  Dizzy (a few pixels), Spellbound Dizzy (dizzy5), Treasure Island Dizzy and Prince's own 48K build. Not repaired.

## Lessons
- [local: one module, nexclash/tid_box.py, serves the three TID 128K games] A window over a hardware sprite: cut the covered bytes out of copies of its patterns. The sprite clip
  window cannot leave a hole, so hiding the rest of the figure was the fault (demonstrated: window check PASS).
- [local: windowcheck] failed (v1.5): Dizzy hidden beside the CHOOSE ITEM box, 44 frames.
- [local: a game can rewrite its own row table (Fantasy World's 0xF879 reverses rows 48-183): a plot hook that places
  sprites from the game's Y must read the table the plotter uses; the verifier caught it the moment a state reached it,
  but no recording left the castle, so `v15_cases` runs the game's own routine on captured states]
- [local: an Enhanced set carried from another game's source can read as a wrong colour to players (1.3's orange
  Dizzy, Treasure Island's Spec256 Dizzy); 1.4's painting had already replaced it]
- [tool dizzy_sheets.Tid] The four TID-frame games hold the same 39 frames in the same order, so one sheet and one map serve all four (demonstrated: one painting recoloured each build).
- [deferred Open: reconsider when nexclash.pace / flicker / soak can drive OverSpec] OverSpec (the owner's emulator
  for pace, flicker, soaks and captures from 2026-11-30) was driven here through its MCP server (headless, stdio): game
  updates and interrupts counted by breakpoints that never stop (hits 10^9, read back as 'met' counts), keys a frame
  at a time, the build keyed to the control's updates, save_state / load_state for the same frame with Layer 2
  hidden and shown; it has no cycle counter or AY write count, so cycles and music tempo stayed in JNext.
- [local: OverSpec lockstep: a frame can end inside a colour hook, whose pages hide 0xC000-0xFFFF, so a state read
  there is not the game's: read with the PC at 0x4000 or above only, take each update's last read, and give every run
  a fresh data folder (a used one carries a session on); some earlier partings at the first death were these]
- [local: a one-frame change the flicker check flags can be the game's own animation: this fire's shapes go A, B, A
  while its attributes flash; the painted flame covers the flash, so A-B-A shows (each layer captured alone)]
- [local: the owner's painting gave all four games Treasure Island's font; the letters and digits (images 48-90) of
  the other three are left see-through, so each shows its own text colours (274 map entries left out)]
- [deferred Open: reconsider when a Series painting next goes into a game lacking some of its pictures] recolour
  refuses it (those pictures' pixels conflict as "the build now has default"); --onto a map with starting colours
  for them, checked to reproduce the build, works.
- [kb lesson.carry-paint-across-series: the note "3, 4, 6 reuse Treasure Island's paint" was wrong (1.2 had no Enhanced
  set); its 39 frames are Treasure Island's byte for byte, so the paint carried whole (demonstrated)]
- [tool dizzy_series.kinds] The TID-format verifiers read ink as palette index 2: an Enhanced bank is checked through
  the pixel kinds kept beside it (9 where a coloured pixel has no kind), so a broken bank still fails (demonstrated:
  the nibble-swap negative caught).
- [local: a 128K dump saved mid-routine (SP inside the plotter's data) leaves no tail place; an alternate dump of the
  same release saved at the title is the clean target]
- [local: the whole fill's Sinclair ROM bank 47 blocks the loading-screen tool's stub bank (it needs the top bank);
  a rework that wants a loading screen uses the build's own complete image 1 instead]
- [local: pace trials keyed to updates need a way past screens with no update (boxes, title): key it to the game's
  own input poll, release held keys first, never press a key that opens a menu]
- [deferred Open: reconsider when another TID-family 128K rework needs it: fold verify.py's 128K paths into the shared
  verifier] fwd128 and tid128 each carry a 128K copy.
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
- patch.restore-speed: used (the plot wrapper's latch / restore, as hlib_speed)
- verify.update-locked-pace: helped (probe 0xA711)
- patch.isr-deferral: corrected (r2: the latch read just before EI)
- patch.restore-speed: used (the renderer's 28 MHz scope keeps the caller's speed on the stack)

## Lesson use
- [none: v1.5 started from the player report and the game's own code; the OverSpec MCP lesson above (keys a frame at a
  time, breakpoints for the update phase) shaped the lockstep]

## Friction
- hand-rolled: [local: OverSpec lockstep (two headless instances, the same keys a frame at a time, paused load, started
  at the update breakpoint 0xA711; the ULA difference is the original's Dizzy) found the hidden-sprite frames; the
  Enhanced build drifts from the plain one, so it was checked by pictures; scripts stayed in the run folder]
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
- environment: [local: nexclash.records views rewrote STATUS.md with LF line ends on Linux (it reads and writes in
  text mode); put back to CRLF by bytes]
- environment: [local: JNext 1.3.5 on PATH; Fantasy World's pace profile keeps 60-200 updates in lockstep in 1.3.5 and
  1.1.104, for the 1.3 build too]
- hand-rolled: [local: the 1.4 test copies packaged from the published 1.3 patch by a scratch script: its loading-screen
  bytes transplanted onto the new Enhanced build, checked disjoint from the colour change]
