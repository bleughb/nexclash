# Fantasy World Dizzy (Dizzy 3, Codemasters) - TID engine, generic builder

## Next session
2026-11-30: 1.4 test copy in ~/nxc-test/Fantasy World Dizzy 1.4 test (rework v14_enhanced: Enhanced colours every graphic the game shares
with Treasure Island Dizzy, on Layer 2; the default is 1.3's). Sheets, inventory and the left-to-paint list in
~/nxc-test/Dizzy full colour. Open: the owner's look on hardware (the 1.4 checklist below), the painting round (most
object images and every Yolkfolk image are left to paint), the room-change flash (Lessons).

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
- Pace, OverSpec headless (the plain .nex as control, the build's input keyed to the control's updates, every frame
  sampled; 6 seeds x 5000 frames + the packaged Enhanced 2 seeds): in lockstep until the first death box in each seed
  (37-101 updates): +0.00 % in five, +1.48 % (busy +4.44 %) in one; the packaged Enhanced +0.37 / +1.11 %. Timed alone
  (walk into the fire, wait, SPACE): the death box draws in 7 frames (plain and 1.3: 6), the wipe and the room redrawn
  in 17 (16), and the first room 1-2 frames later: a frame later is enough for a held key to land elsewhere, so the
  random walks part there (the 1.3 build stays in lockstep in 2 of 3). Interrupts served in lockstep: as the control,
  or up to 4 fewer in a death span (363 frames; the 1.3 build 1 fewer). Flicker (OverSpec, every frame, 3 windows of
  280-300): no one-frame transients, 2.35-2.62 picture changes a game update (1.3: 2.93-3.09). Soak 45,000 frames
  (15 min): no still picture, PC loop or update stall (the plain .nex the same). End to end (the 1.4 .nxc, menu 9 =
  Enhanced, ENTER, 6000 frames): Layer 2 on, 1,402 updates; default: Layer 2 off, 1,372. JNext 1.3.5 (cycle counts and
  AY writes, which OverSpec does not count): +0.00, -0.00, +0.65 % over 60-200 updates, AY 550 writes a second in both.
- Sheet: the painting sheet now has the object images too (carried and left to paint in their own rows, the Layer 2
  palette as swatches; keys I<image MD5>R<row>B<byte>, so a painting reaches every game with the same image); the
  unchanged sheet gives the build back byte for byte; one Yolkfolk image painted changed its 12 pixels and 2 skip flags.
- Hardware checklist (1.4): Enhanced: letters, digits, the coin and the carried items in colour in every room; the
  rooms and the uncoloured objects in the game's own colours; no coloured remains after a room change or a dialogue box;
  the music and the game at their usual speed; a cheat with Enhanced on. Default: as 1.3.

## Lessons
- [tool dizzy_sheets.Tid] The four TID-frame games hold the same 39 frames in the same order, so one sheet and one map serve all four (demonstrated: one painting recoloured each build).
- [deferred Open: reconsider when nexclash.pace / flicker / soak can drive OverSpec] OverSpec (the owner's emulator
  for pace, flicker, soaks and captures from 2026-11-30) was driven here through its MCP server (headless, stdio): game
  updates and interrupts counted by breakpoints that never stop (hits 10^9, read back as 'met' counts), keys a frame
  at a time, the build keyed to the control's updates, save_state / load_state for the same frame with Layer 2
  hidden and shown; it has no cycle counter or AY write count, so cycles and music tempo stayed in JNext.
- [local: in OverSpec the random walks part from the plain build at this game's first death: the death box and the
  redraw after it take a frame more each with the colour layer (7 / 17 frames, plain 6 / 16), enough for a held key
  to land elsewhere; pace is compared over the span in lockstep and the death sequence timed on its own]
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
- environment: [local: nexclash.records views rewrote STATUS.md with LF line ends on Linux (it reads and writes in
  text mode); put back to CRLF by bytes]
- environment: [local: JNext 1.3.5 on PATH; Fantasy World's pace profile keeps 60-200 updates in lockstep in 1.3.5 and
  1.1.104, for the 1.3 build too]
- hand-rolled: [local: the 1.4 test copies packaged from the published 1.3 patch by a scratch script: its loading-screen
  bytes transplanted onto the new Enhanced build, checked disjoint from the colour change]
