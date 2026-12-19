# Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (Mirrorsoft, 1986, 48K) - engine `dynamite_dan_2`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.xor-overlay-keep-ula`, `patch.display-atomic-switch`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `verify.update-locked-pace`, `verify.frame-layer-capture`

## Next session
Stage: 4   State: 1.0 published (jattree/nxc); 1.1 test copy with the owner (`~/nxc-test/Dynamite Dan II 1.1 test/`): Enhanced
colours paints Dan only (branch dynamite-dan-2-enhanced, not merged, no PR).
Inputs (private, nexclash-upstream/reference-local/dynamite_dan_2): as below, plus the approved painting and its layout.
Next: the owner plays 1.1 with Enhanced on; then publish 1.1 (nxc repo), or first the enemy layer ("Version 1.1": what is
left). The painting's six figures mostly black inside (below) go to the owner before that layer is built.
Start with: "Version 1.1" here, then nexclash/dynamite_dan_2_paint.py.
Open: hardware; no ZXDB id in the .nxc; two working archive cheats left out (the menu shows 8); the enemy layer

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft).tzx (TOSEC; the patch target) | 46,482 | c9485e5da096085181c8a7b77e6c0d39 |
| Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft).pok (the archive cheats, 12 entries) | 450 | a24210c43bf12f2f11b835b4146825a9 |
| dynamite_dan_2.z80 (dynamitedan2-start.z80: the title, PC in the ROM BEEPER called by the game's sound player) | 40,069 | f2e0362acd3fc5df433c4de7c80ece22 |
| dynamitedan2.rzx: 1 segment, 90,625 frames, islands 0-6, 8 airship flights, 20 bombs, 4 ray gun hits, energy out at frame 90,005 (game over), the title from 90,056 | 254,379 | 5843f6b67ce96762d15b4420d0136506 |
| dynamite_dan_2_nxc.pok: the 8 menu cheats with their original bytes (below) | 290 | 921557f0d3ef03d99af894684d57edcb |

Release and start (the stage 0 intake in the pilot evidence folder, checked here): TOSEC holds one release; the TZX is BASIC,
Taff's 400-byte loader, the SCREEN$ (6,915-byte block, the screen at TZX offset 652, MD5 e6710d86) and the code block
0x66FF-0xFEFC (entry 0x6C90). The start snapshot equals the tape's code in 38,893 of 38,910 bytes (the 17 others are run-time
variables). `nxc make` takes 40,071 bytes of the start from the TZX and carries 1,070 (108 sites).

## Facts
- 48K, IM 1, DI throughout play: 7 interrupts in 90,624 frames, each in the ROM BEEPER's EI / RET window (27537-27540),
  never at a hook site (the verifier checks IFF at every site). No frame sync: a pass of the main loop 27826-27886 takes
  80,000 to 1.2 M T (median 150,841, about 2.2 frames); the sound player 27389 either plays a tone through the ROM BEEPER
  (70% of passes) or runs a delay loop of 1,352 x 26 T (30%). The only beeper output is that CALL 949 (27537).
- R is read for random numbers at 29473 (LD A,R): R is kept as the original's at every hook exit.
- The game's variables live in the printer buffer 0x5B00-0x5BFF (NEXLOAD overwrites it: keep_printer_buffer). Untouched in
  the whole recording: 0x5C7A-0x5DD4 (the tail goes at 0x5DC0, write-first stack below that), 0x5E0B-0x5FFF, 0xFEEE-0xFFFF.
  ROM read only at 0x0001-0x042C (BEEPER, the 0x0038 handler) and 0x3D00-0x3D07.
- Controls: Sinclair keys 6-0 (0 jump), or Kempston when detected at the title; P pauses, Q quits to the title.
- Game over: energy out (29006), drowning (33111), 63667 (airship code) and Q all JP 27795: a 7-step attribute fade, then
  29088 redraws the title ("ANY KEY TO PLAY") and waits for a key. No high-score table or name entry exists in the code.

## Rendering model (observed)
- Dan: inline in 30957 (Dan's update, CALLed once a pass from 27832). 31780 stores his row (H) and column (L) at 23529,
  32519 picks his composed graphic DE in 0x6500-0x669F (4 pre-shifted copies of 104 bytes; 3 columns x 32 rows, column-major),
  and 31796-31883 plots the 3 x 4 cell block: per cell, below the clip row (23550: 17 or 18) not drawn; attribute 69 or 0
  (0 painted 69 at 31835): screen = background (0x66A0, captured from the screen when he moves) XOR graphic; BRIGHT cells: OR
  plus the pixel collision test (31893, items and hazards by the cell's ink); other ink: XOR in that colour (the clash);
  black ink on a coloured paper: not drawn (pipes, pillars stand in front of him). 32091 then clears the 69s in the ring
  around the block. Clash census (whole recording, 37,640 plots): Dan's ink pixels in his own 69 cells 2,992,553, painted
  from 0 48,683, other inks 478,229 (12.6%; ink 5 468,964: ladders, cables), BRIGHT 51,286, behind cells 275,147.
- Enemies (29544 -> 30623), Blitzen (33785 / 33799), bombs, items, text: the cell printer 26930 writes the cell's attribute
  first, then 8 pixel bytes (a 3 x 3 cell box). The ray beam (33711 / 33724) does the same. They keep their own colours: of
  691,461 enemy cell prints, 69,086 changed an empty cell and 110 another colour. They stay on the ULA.
- Room: 27904 (room set-up) draws the play area (26429); 32232 puts Dan's background back (Dan erased: a bomb blast 28543,
  the airship 63742); 27795 the fade. Dan's old cells outside a new block never keep his pixels (1,790 moves checked).
- Readers of the screen and attributes: the collision test 31893, the background capture 32416, attribute tests 27185,
  30609, 30695, 31825, 33775 (logic depends on Dan's pixels and colours on the ULA: nothing there may change).

## Shared graphics with Dynamite Dan (checked by bitmap)
None to reuse. Dan's 33 distinct images (24 rows, 10-14 wide) match none of the first game's 8 frames exactly, shifted or
mirrored (the silhouettes are near: he was redrawn); of 2,789 enemy / Blitzen cells with 12 or more pixels, 4 occur in
the first game's memory (coincidence). So no painted colours carry over; Dan takes the owner's colour for him, bright cyan.

## Design (the first game's choices, carried over; the stage-1 defaults)
1. Sprites: Dan, from his one plotter. Enemies, Blitzen, the ray, bombs and items keep their own colours on the ULA (the
   cell printer paints their cells), as Dynamite Dan's enemies did.
2. Colour: bright cyan (palette 0x1F, the ink of an empty cell), solid: the XOR holes where he crosses scenery ink are
   covered. No outline.
3. Depth: the game's own rule for scenery: he stays behind the cells the game leaves him out of (black ink on a coloured
   paper) and below the clip row; in front of everything else, enemies included (in the original an enemy's cell print
   replaced his pixels until his next plot; Dynamite Dan's sprite is in front too).
4. Pace: ORIGINAL. Standing rules: loading picture while patching, archive cheats checked and offered off, a new cheat.

## Feasibility
- Pacing (card detect.pacing-structure): above (Facts). The hooks may not add time; the ring 32091-32132 (14 calls of
  27170, 3,465 T a plot, near constant) is run at 28 MHz by the exit hook and repays the entry hook's conversion.
  Simulator (x8 at 28 MHz): e_dan 2,764 T real a plot, e_ring 707 against the original's 3,475: -4 T a plot. At x6.5:
  +676 T (+0.45%). JNext measured -0.08% (below): no pad (PAD = 0 in the source).
- Screen readers (card detect.gameplay-screen-readers): the game reads Dan's pixels and attributes (above), so the ULA
  stays as the original draws it (patch.xor-overlay-keep-ula); no attribute painting is removed.
- DMA / DDMA (docs/DDMA.md): the work is the 1-bit to 4-bit conversion (96 source bytes -> 384 pattern bytes through a 1K
  table), which no DMA mode does; a DMA of the converted bytes would only replace OUTs with stores of the same cost. CPU
  route only, no core requirement.

## Build (asm/dynamite_dan_2_hooks.asm, nexclash/dynamite_dan_2.py, docs/profiles/dynamite_dan_2.json)
- Alt ROM image 1 = Sinclair's ROM + 665 bytes of hooks at 0x386E-0x3B06. Hook page = the stub bank's upper page 21
  (hook_page_data: the four 256-byte conversion tables, the masked image, the shown set, a speed latch), mapped at 0x0000
  (NR 0x50) only inside e_dan and e_ring. Tail 0x5DC0-0x5DF4 (never read before written); printer buffer kept.
- Sites (original bytes checked): 31796 `LD BC,26272` -> e_dan; 31883 `JP 32091` -> e_ring; 27904 `LD HL,23513` -> e_room;
  32232 `LD DE,26272` -> e_bg; 27798 `LD HL,0` -> e_rst (in the fade loop: 7 passes a game over).
- e_dan (28 MHz): per cell, the graphic's 8 bytes or 0 by the plot's own rules (clip row, attribute), into four 4-bit
  16 x 16 patterns (TL, TR = column 2 + 8 clear pixels, BL, BR) of the set not shown, then its four attributes in one
  burst; the old set stays on show. e_ring: the old set off, then the ring at 28 MHz, the caller's speed back, R set.
  e_room / e_bg / e_rst: sprites 0-7 off at the caller's speed. Sprites 0-7 only; palette index 1 = 0x1F; NR 0x4B = 0.
- R: e_dan and the hides read R at entry and set entry - 6 (D_SITE); e_ring reads R after the ring and subtracts its own
  M1s (D_RING). Speed: every hook gives back the caller's NR 7 (stack or latch).

## Verification (selftest --game dynamite_dan_2 --verify --stamp)
- The recording, at every site: original and patched code from the same state to the same point (e_ring: the return of
  30957); every register with R, all RAM but the dead stack below SP, ports, the alt ROM never written, the hook page
  unmapped, the caller's speed back; e_dan's new sprites against the ORIGINAL plot run on a blank screen and a blank
  background buffer (its ink = Dan's visible pixels); the old set kept until the exit; after e_ring only the new set; after
  every hide none; at every main-loop head the shown sprites = the last plot's ink; no pattern upload into a shown slot;
  no jump into a site's interior; interrupts off at every site.
- Stamped run (2026-11-30, `selftest --game dynamite_dan_2 --verify --stamp`: SELFTEST PASSED; plain bd2f61c4, sprites
  970de29c): 90,624 frames, 37,640 plots (3,569,751 sprite pixels), 37,640 rings, 287 room set-ups, 28 backgrounds put
  back, 7 fade passes (the one game over; the report line calls them game overs), 37,641 loop-head checks: IDENTICAL.
  Hook time at x8: +522,046 T over the recording (+0.008%).
  Other writers over Dan's shown pixels (counted, not failures: the sprite stays in front): the cell printer 25,984 bytes,
  the bomb blast's dissolve 323, the ray 148, the 2 x 2 XOR blit 27085 127.
- Unit cases: 192 plot cases (rows 255, 0-20, columns 0-29, clip rows 17 / 18 / 23, every attribute kind in every cell,
  recorded and full graphics, four speeds), 16 ring cases, the three hides from recorded states with all sprites shown at
  four speeds (hooklib.hide_cases), the every-site clock matrix (hooklib.every_site). Negative controls, each caught: hidden
  cells shown, sprites a line low, the hook page left mapped, the old set never hidden, the ring leaving 28 MHz, each hide
  skipped (3), R one off after a room set-up, the exit site not applied.
- Boot: both builds with and without NEXLOAD; ROM paths: every byte the game runs as recorded, the tail never read before
  written.

## Play checks (JNext, docs/CHECKS.md; profile checks/dd2-play.json in the session scratch, keys 6-0)
Build 970de29c against the plain build bd2f61c4 (JNext 1.2 headless, card cspect-next-1gb-fixed.img):
- Pace (`python -m nexclash.pace`, probe 27826, input keyed to updates, seed 1; lockstep on position, room, energy,
  score): -0.11% over 300 updates (quiet -0.03%, busy -0.08%, worst window +0.15%); game state equal at every update to
  300; hooks 1.03 ms an update (2.64% of the time at 28 MHz).
- Flicker (frames 1400-1699): no flicker (0 out of step, 0 vanished, 0 one-frame transients, 0 attribute flashes; 1.44
  picture changes an update, the original 1.47).
- Soak (15 emulated minutes against the .z80, seed 1): no freeze, loop or crash; 1,769 distinct pictures of 1,801 (the
  original 1,768); the sheet shows play on several islands, game overs and new games from the title.
- OverSpec headless from the .nxc's menu: the menu (8 cheats off, then all on), the loading picture while patching, the
  title, play in the airship room with Dan cyan on the deck and the ladder.

## Cheats (archive .pok and code; each checked with and without, free runs or the recording's own inputs from replay states)
| Menu name | POKEs (original) | Check |
|---|---|---|
| Infinite energy | 29002=182 (53): `DEC (HL)` on the energy -> `OR (HL)` | state 5000, key 7, 300 frames: energy drops 5 -> 0 |
| Water is harmless | 33101=0 (7): `JR NZ,33109` after the item-124 test -> `JR NZ,+0` | state 52500: drowning (33111, then game over) 1 -> 0 |
| No enemies | 30920=201 (229), 29544=201 (58) | state 5000: enemy cell plots 4,411 -> 27 (stills until the next room) |
| No Blitzen (the menu shows "No blitzen") | 33170=201 (253) | state 32500: Blitzen's path 94 -> 0, ray hits 1 -> 0, energy drops 4 -> 0 |
| All items immediately | 31269=24 (48): the items' `JR NC,31279` -> `JR` | state 5000: item 100 collected without touching |
| No bombs needed | 31217=0 (29) | state 60000: a bomb set with no dynamite (fuse 48) |
| No fuel needed | 63488=0 (192) | state 16790, fuel taken out, the recording's inputs: the airship flies 192 -> 180 as with fuel; without the POKE it stays |
| Super jump (new) | 31058=0 (40), 31059=0 (4) | state 5000, key 0: jump 14 -> 28 steps, 3 -> 6 rows high |
- Super jump is not in the archive: 31052-31074 sets Dan's jump length (IX+7) to 14, or 28 when bit 1 of 23546 (the game's
  jump power-up) is set, or energy + 4 when energy is under 10. The POKE takes the 28 always.
- Changed from the archive: "Water is harmless" was 32587=201 (RET from the inventory search, which answers every item
  test, so it also set bombs with no dynamite); "All items immediately" was 32541=201 (RET from the overlap test, also used
  by the bomb spot and the airship console: it set a bomb unasked, state 52500). Both replaced by the targeted jumps above.
- Working, left out (the menu shows 8 cheats): "You are not affected by the ray gun" 31951=238 (the stun never set; No
  Blitzen removes the ray), "Able to move while falling" 31622=66 (input read during falls; also lets him jump in mid-air).
- Left out: "No sound" 27509=201 (the tone path is the pace: the game runs about 22% more passes while a sound plays),
  "No items" 28245=201 (rooms come up empty: the fuel and dynamite the game needs too), "Bombs turned off" 28464=201
  (Dan's own fuse never runs out: doors he must blow open stay shut).

## NXC and test copy
- `python -m nexclash.dynamite_dan_2 nxc REFERENCE_DIR BUILD_DIR OUT.nxc [FIELDS.json]`: base = the stamped
  _sprites.nex, the TZX with --start dynamite_dan_2.z80 (40,071 bytes from the tape, 1,070 carried); build_screen = 652
  (the SCREEN$ in the TZX); the 8 cheats from dynamite_dan_2_nxc.pok as trainers. Checked on writing: the .nxc rebuilds the
  base byte for byte (nxc.apply) and each trainer changes exactly its POKEs' bytes. No ZXDB id given (unknown here).
- 1.0 test copy (2026-11-30): MD5 8b65c7b2 (published ff657206), the TZX, the .nfo (the nxc repo's make_nfo.py), README,
  OverSpec captures from the menu.
- 1.1 (2026-12-01): FIELDS.json adds version 1.1, enhanced true, tool = the nxc repo's nxc tool: colour set
  Enhanced = _enhanced.nex (banks 13, 14 added), INF1 enhanced_1; 29,260 bytes, MD5 5c038eea339dd916665bbe7fcb7ceb88;
  every cheat rebuilt exactly with and without Enhanced. Test copy `~/nxc-test/Dynamite Dan II 1.1 test/`.

## Version 1.1. Enhanced colours (Dan)
The owner approved the painting 2026-11-30 ("dynamite dan 2 is good"): `Dynamite_Dan_II_PAINTING_SPRITES_painted.png` and
its layout (reference files), read back (clear) into docs/profiles/dynamite_dan_2_enhanced_colours.json (12,690 graphics
bytes; `read_painting`); his one painted hole (375,101, D32) stays see-through as he asked. A colour set, a menu line that
starts off; the default is 1.0 byte for byte (970de29c). Only banks 10, 12 and the new 13-14 differ. Dan only (48 poses);
the rest of the painting waits for the enemy layer (below).
- Poses: the composer 34158 fills 0x6500-0x669F (four 104-byte copies, the walk frames; 32519 picks copy B, row offset
  8 - C) from five flag bits ((IX+0) b0, (IX+1) b4 b6 b7, (IX+19) b2); the mirror 32485 maps state to state.
  `dynamite_dan_2_paint.compose_states` runs all 32 combinations: 12 states, 48 poses = every pose on the sheet (the
  recording's 10 buffers among them). Key as the layout: 'D' + sha256 of the trimmed picture; ink in copy rows 8-31.
- Hooks (asm/dynamite_dan_2_enhanced.asm, the same entry points; e_dan's LD DE,MIMG becomes JP ex_pat): ex_pat (alt ROM
  0x3B07-0x3C97) takes the window's Fletcher sum, copy c and offset k (0-8) from DE, finds the state among 12 sums (hook
  page 0x0800 + 32 (9c + k)), maps its plane page (table 0x0D00) at 0xE000 (MMU slot 7, read via NR 0x57 and put back)
  and sends each nonzero masked byte's 4 pen bytes (OUTI), a zero byte clear; not found: 1.0's upload (pen 1, cyan). The
  register block moves with the hook length: recolour rewrites the stub's three words (LD DE, LD BC, LD SP; one copy each).
- Data: 48 planes x 416 bytes in pages 26-28. Pens 1 = 0x1F (cyan: unpainted, unknown window), 2-7 = 0x02, 0x03, 0xA0,
  0xB4, 0xE0, 0xF5: six of the first game's seven Enhanced Dan colours, same values (its green eye has no pixel here).
- Recolour: identity keys dd2-composed-and-source-v1, inputs the start snapshot (by the 12 buffers' MD5); the painting on
  1.0 = Enhanced, Enhanced with no map = 1.0, byte for byte (auto checks it).
- Painting (`sheet_checks`, 480 figures): nothing outside a figure but the hole; no white edge; black inside the outline
  Dan 0%; over half: enemies 3.6a, 3.6c, 6.3a, 6.3d, 8.1d (52%), item 101 (64%): for the owner before the enemy layer.

Verification (selftest --verify --stamp, 2026-12-01, both sets): 1.0 as 2026-11-30; Enhanced (84bdbe4d) IDENTICAL, 37,640
plots, each of 3,569,751 pixels in the painting's colour (`painted`), hook time +0.244% of the frames (1.0 +0.008%);
unit: 432 pose cases (12 states x 4 copies x offsets 0-8), 3 unknown windows, the palette, the identity, the painting
read back = the map; 15 of 15 negatives (1.0's ten, blank planes, blank sums, offset left out, MMU 7 left, 1.0 palette);
ROM paths (ROM3) as recorded.

JNext (profile dd2-play.json, seed 1, plain build as control): pace over 300 updates in lockstep, Enhanced 84bdbe4d
+0.35% (quiet +0.42%, busy +0.11%, worst 20 updates +2.08%; hook 1.16 ms an update), 1.0 -0.11% as published; flicker
1400-1699 Enhanced: none (1.48 changes an update, the original 1.47); soak 15 min: no freeze, loop or crash. OverSpec
(offscreen) from the 1.1 menu, 0 for Enhanced: menu, loading picture, title, Dan painted on the airship deck, down the
ladder into room BE (the mock-up's) with enemies, the ray and items.

Left for the enemy layer: enemies (64 x 4), Blitzen (5), ray (8), bombs (26), items (36), dissolve (101) come from the
cell printer 26930 (3 x 3 cells through the clip and scenery tests; the ray inverted, 33711) and are read back for
collisions: on the ULA. Their paint needs a sprite layer following every print and erase (record, phase, mirror, the
cells drawn; dissolve bits at 0x6230; Blitzen's mirror; the ray; pickup, fuse, blast), slots per room, depth, hides,
pace and a verifier per path: an engine round of its own (Dynamite Dan 1.4's simpler enemies took one).

## Hardware checklist
1.1: Enhanced colours on (0 on the menu): Dan in the painting's colours in every pose, never cyan; off: 1.0 exactly.
Open the .nxc with the TOSEC TZX beside it on a Next (1MB). Check: the loading picture while patching; the title; a key
starts in the airship room; Dan bright cyan and solid everywhere: over ladders and cables (cyan / green cells in the
original), in front of enemies and Blitzen, partly hidden behind white pipes and coloured pillars as in the original, cut
off at the bottom of the play area; no Dan left behind on a room change, a bomb blast, an airship flight or the game-over
fade; the score panel and the enemies in their own colours; each cheat; game over (energy out or water) and back to the
title, then a second game; speed and sound as the original; F8 speed choices kept.

## Open
- Hardware: not tried.
- No ZXDB id passed to the .nxc (spectrumcomputing refused the automated lookup); the OverSpec attract preview needs no
  new reel (no new recording was made).
- Enhanced colours for the enemies, Blitzen, the ray, bombs and items (Version 1.1: the enemy layer).

## Lessons
- [local: a composer of a few flag bits is enumerable] Running the composer for every flag combination at build time gives
  every pose it can make (12 states, the painting's 48 poses), so the hook looks the drawn window up by a sum instead of
  hooking the composer and the mirror's five callers (observed: 0 unknown windows over 37,640 plots).
- [backlog C2 #20] recolour.guard raises KeyError when the painted build has banks the blank lacks (13-14 here):
  RECOLOUR guards the 1.0 output only; auto proves recolour both ways each build instead.
- [local: the register block follows the hook length] A longer Enhanced hook moves the alt ROM register block, so the
  stub's LD DE / LD BC / LD SP differ between colour sets: recolour rewrites them (found once each, else refused).
- [local: the overlay's truth is the plotter on a blank canvas] Running the original plot on a zeroed screen and a zeroed
  background buffer (attributes kept) gives exactly Dan's visible ink, so the verifier never models the per-cell rules it
  checks (observed: 3.57 M pixels, the negative "hidden cells shown" caught).
- [local: repay from a near-constant neighbour; deferred to a card once a second game uses it] A hook that adds time in a game with no frame sync
  can pay for itself by running a fixed-length piece of the original next to it at 28 MHz (the 14-call ring: 3,465 T), no
  pace wait needed (observed: JNext -0.08%).
- [local: archive cheats that RET from a shared test] Two .pok entries returned from a routine many callers share (the
  inventory search, the overlap test): side effects elsewhere (bombs set unasked). Replace with the one jump that matters.
- [local: a sequence of recorded INs drifts] Feeding the recording's IN values in order from a replay state follows the
  recording for a few hundred frames, then drifts; fine for short with/without checks (the airship flight), not as a replay.

## Technique use
- detect.pacing-structure: helped (tone or delay each pass; the ring as the repayment, measured)
- detect.gameplay-screen-readers: helped (Dan's pixels and colours read back: the ULA kept)
- patch.xor-overlay-keep-ula: used (sprites over the original plot; the per-cell rules from the plot itself)
- patch.display-atomic-switch: used (two sets; new shown beside the old until the plot's exit)
- patch.whole-altrom-image: used (Sinclair's ROM, hooks at 0x386E; the start inside its BEEPER)
- patch.restore-speed: used (every hook; the every-site matrix at four speeds)
- patch.preserve-r: used (every hook; R compared at every event, a one-off negative caught)
- verify.update-locked-pace: used (JNext pace, lockstep to 300 updates)
- verify.frame-layer-capture: used (JNext flicker, 300 frames)
- patch.runtime-colour-map: used (1.1: one composed buffer, the composer run on every combination, as the card says)

## Friction
- reuse: [tool nexclash.hooklib] hide_cases and every_site for the hides and the clock matrix; nextboot boot / NEXLOAD /
  rom_paths unchanged; finders_keepers as the event-runner template
- retries: [local: the first unit run put the "old" set where the hook writes the new one (the shown-set byte starts at 0)]
- environment: [local: JNext card /home/jon/.jnext/sdcard/cspect-next-1gb-fixed.img; NEXCLASH_NEXT_ROM enNextZX.rom of the
  26.11 card; the ZXDB site refuses automated fetches]
- hand-rolled: [local: cheat runs (free runs and recorded-input runs from replay states) in the session scratch]
- scratch: [none: scratch scripts stay in the session scratch, none added to the repo]
- retries: [local: 1.1: a unit case at an odd row offset failed (even offsets tabled only; now 0-8); the first stamp read
  the painting outside the staged inputs; the second the rom_paths cache (kb lesson stamp-reads-rom-paths-cache)]
- reuse: [tool nexclash.coloursheet] 1.1: read / save / set_state; `_rebank` copied from renegade_3 (C2 #20)

## Stage log
- 2026-11-30: stages 1-3 (design from the first game's choices, census, engine, verifier, cheats, record, .nxc, JNext pace /
  flicker / soak, test copy), about 4 h, about 150 tool calls, 0 owner rounds.
- 2026-12-01: 1.1 Enhanced colours for Dan (painting read-back, composer states, hooks, verifier, recolour, stamp, JNext,
  .nxc 1.1, OverSpec, test copy), about 3 h, about 150 tool calls, 0 owner rounds.
