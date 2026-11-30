# Bubble Bobble (Firebird, 1987, 48K / 128K) - engine `bubble_bobble` (stage 2: paths A, A', D built and verified)

Techniques: `patch.xor-overlay-keep-ula`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `optimise.pattern-cache`, `detect.gameplay-screen-readers`, `verify.update-locked-pace`
Planned for the rest of the build: `patch.display-atomic-switch`, `patch.runtime-colour-map`, `detect.pacing-structure`

## Next session
Stage: 2 (build)   State: 2026-11-30 round 2: the handler's draw paths A, A' and D are 4-bit sprites over the original ULA,
verified in lockstep on both recordings (0 differences), unit cases and 6 negative controls pass, pace within 2%,
15-minute soak clean; the record is written (stage 2, no stamp). B, C and E are still on the ULA; no .nxc yet.
Inputs (private, nexclash-upstream/reference-local/bubble_bobble): bubble.rzx, bubblelevel80.rzx, bubble_bobble.z80
(bubble.rzx's start), bubble_bobble_loading.scr, the archive .pok; the TOSEC TZX in overspec/testing/tosec/files/Games/[TZX]/
Branch: add-bubble-bobble (from origin/main 362ff119; origin/main has moved on: merge before the commit)   Commit: none
(engine, asm, profile, record, views, this file uncommitted; the owner commits)
Checks: lockstep verify of both recordings, unit cases, negatives (games "Results" below); pace (JNext 4 seeds, OverSpec);
OverSpec soak; boot checks of both builds; doccheck and the CI checks
Pending user answers: none (the arcade colours were approved; their values are not read yet: "Colours" below)
Start with: path B, the object store (34409 loop, 41666 / 41685, IY 35075) as "Design for B and C" below describes; then
C, E; then the .nxc ("NXC" below: the Bleepload tape needs the loader feeder first)
Read: "Build (stage 2)", "Design for B and C", "NXC", "Open" below; nexclash/bubble_bobble.py (verify, unit_tests).
Builds, play-check scripts: pilot runs/bubble_bobble/stage2/
Open: paths B, C, E; the arcade colour values (the build has provisional ones); the sheet and recolour commands; the
.nxc (Bleepload feeder), cheats on its menu, new recordings (game over, high-score entry, two players) and their
OverSpec attract clips; the flicker check; the test copy

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Bubble Bobble (1987)(Firebird Software)[48-128K].tzx (TOSEC; the patch target) | 55,592 | 05d19da37f3af12f91b1aa8f7a069809 |
| Bubble Bobble (1987)(Firebird Software).pok (archive cheats, 15 entries) | 642 | f8385027c602d190ed25086eb1c28d69 |
| bubble.rzx: 128K, 145,152 frames, rounds 1 to 80, start MD5 8107eef492f0d906c833c8254be340a0 | 505,428 | 3199418469fe2e94b7b0c372479b9a30 |
| bubblelevel80.rzx: 128K, 5,889 frames, round 80 (the boss), then 81 | 45,434 | 870daeea8f4b38b181e446d0c0f71674 |
| bubblelevel80-start.z80 (= bubblelevel80.rzx's start) | 44,989 | be55d8b4ba7fc06d9ae5a4c712dc0166 |

Release (stage 0 intake, INTAKE.md in the pilot's model-test folder, checked): Firebird's own tape, BASIC + a 512-byte
loader + 193 Bleepload blocks loaded in one pass: no multiload (tap2sna loads the whole tape to the game; both recordings
start from that load, the code bytes equal). The loading picture is unpacked at block 53 to bank 0 at 0xCF00
(bubble_bobble_loading.scr in the intake folder, MD5 1c0871df3bdcbd2bb013b29c3803b73e); the TZX holds it packed, so the
.nxc needs the `_loading` SCR1 route (NXC_PATCHES 3), not build_screen.

## Facts
- 128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000). IM 2, I = 0xFC, vector 0xFFFF -> JR -> 36210 (0x8D72). The handler saves
  every register (EXX, AF', IX, IY), DI, and alternates: odd interrupts run the figure engine (CALL 41901, then 43616),
  even ones the game logic (46636); every third interrupt 36292 pages bank 1 at 0xC000 for the AY player (53120) and
  pages (39655) back. EI / RET at 36256.
- The main loop (36108-36208) runs flat out with interrupts ON; its tasks wait for the handler's counter (0x8DB6). It
  draws objects through 41685 (IFF 1); the figure engine's draws run inside the handler (IFF 0).
- Variables: round 34313 (0x8609; 0 at load, the game start 38650 clears it, 38904 adds 1 before every round, 82 wraps
  to (65223), round 81 picks 30 + R & 31); P1 struct 0xFD80, P2 0xFD8A (10 bytes each, flags at +90 = 0xFDDA / 0xFDE4);
  lives (IY+92) = 64988 for P1. Figure engine struct count (43607).
- Background copy: the clean play area is kept in bank 0 at 0xE000-0xF7FF (pixels, screen address + 0xA000) and
  0xF800-0xFAFF (attributes, 44764 maps a position to it); erasers copy it back.
- Keys: 1 starts a one-player game; the recordings play with Sinclair keys 6 7 8 9 0.

## Rendering model (observed; census of both recordings, pilot runs/bubble_bobble/stage1/census.py)
All figures go straight to the ULA; there is no back buffer for the figures (the background copy above is the eraser's
source). Paths (counts over bubble.rzx, 145,152 frames; level 80 where it differs):

| Path | Code | What | Draws | Erase |
|---|---|---|---|---|
| A masked figures | 42496 (after the blink test), aligned 42521 (16 px) / shifted 42739 (24 px) | the figure engine, structs 0xFD80 + 10k: Bub (k 0), Bob (k 1, not reached: one-player recording), enemies (k 2-8), slots 34-45 (graphic 0xC780, 12 at most) and a struct at 37456 (graphics 0xC700 / 0xFF50) | 29,294 + 38,403 Bub; 15-19K aligned + 7-9K shifted per enemy slot | 42081 (old box from the background copy, masked edges 42400-42456) |
| A' wide masked | 47624-48067 (reached by a computed jump: SP is the data pointer) | draws slots 34-45 (0xC780) | 24,193 | 42081 |
| B objects | 34409 loop over 0x9603 (32 two-byte entries: x&0xF0 + type, y&0xF8 + state) -> 41666 (the OR operands patched to NOP: a STORE) -> 41685 | 16 x 16 1-bit, cell aligned, graphics 0x5D00-0x5F80 (21 seen; 0x5E40 / 0x5E60 / 0x5E80 about 27K each) | 229,227 | 34521-34576 (the state reaches 4: attributes by 34668, pixels by 41748), 34807, 37242 |
| B attr | 34640-34661 after each B draw | the 2 x 2 cells: paper kept, BRIGHT and FLASH cleared, ink = table 34333[16 + type] (entry 0: 34333[type]); bit 7 set = LD A,R AND 7 (a colour a draw) | 225,548 x 4 | 34668 ((33545) or (33546) by the background cell's bit 5) |
| C OR 16 x 16 | JP 41685 from 40000 / 40073 / 40153 / 40177 / 40720, CALL from 36187 (IY 0x5B0A) and 39683 (IY 0x5B00) | two figures with structs in the printer buffer, graphics 0x6000-0x6160 (12) | 2,648 + 2,802 | 41748 from 39869 |
| C' | 41685 from 49222 (bank 0 code 49154, IY 49246) | graphic 0xCA80 / 0xCAA0 | 8,180 | 41748 from 49239 |
| C'' | 41685 from 36163 / 40588 (IY 0xFDEE / 0xFDF8) | graphic 0xA37D (rounds with it from frame 28,634) | 286 + 39 | 41748 from 40603 |
| D OR variable height | 41583 from 43779 (IY 0xFD94-0xFDD0 = enemy slots 2-8) | graphics 0xC700 / 0xD340 / 0xD360 over enemies | 5-6K a slot | the slot's own erase |
| E 32 x 32 | 43201 (LDI blit + 4 x 4 attributes) from 43076 (giant item, 1,106 in bubble.rzx from frame 53,818) and 43561 (the boss, round 80); 43305 block copy from 43490 / 36169 | the giant bonus item, the round-80 boss | 1,168 / 3,000 | the copies themselves (save and restore) |
| F screen | 38403 code generated over 0x9603 at a round change (block copies, 290K pixel bytes); 38891-38901 LDIR clear; 32850 / 32865 tiles and text (ROM font); 33329 / 33276 / 32952 / 39184 / 38339 / 39260 / 32791 / 33349 text, score, attributes | scenery, text, the round change | - | - |

- Pre-shifted copies (path A) are NOT exact shifts of the aligned copy (of 15 graphics drawn, 11 differ, 10 to 48 rows
  of 48): a sprite must show the copy the game draws (24 px wide when x & 6 is not 0), not the aligned image moved.
- Graphic layout (path A): 352 bytes a frame: aligned 16 rows x (mask, data) x 2 at +0, shifts 2 / 4 / 6 at +64 / +160
  / +256 (16 rows x 3 x (mask, data)); the plot is (screen AND mask) OR data. Every figure has a mask (black lines inside
  the figure = mask 0, data 0).
- Interrupt state at the paths: A, A', D, E-boss and the erasers inside the handler (IFF 0); B and C from the main loop
  (IFF 1): a hook there runs with interrupts on, and the handler's 7FFD write maps the ROM over slot 1
  (lesson.7ffd-write-maps-rom-over-slot-1): no hook page at slot 0 / 1 across an EI in those hooks.

## Screen readers (scan --writers, bubble.rzx frames 0-20,000; level 80 survey)
- Pixels: every reader is a drawer's own read-modify-write (the OR plots 41735 / 41740 / 41653, the masked plots,
  the masked erase edges 42400-42456, 47736-47920, the round-change code); no game decision reads a figure pixel seen.
- Attributes: 37785-37818 (enemies and players against the cell under them: PAPER 5 = water, BRIGHT + INK 2 = fire;
  SET 4,(IX+90) on a player), 34661 (the B paint, read-modify-write), 38768 (40K reads), 32981 / 32999 / 33254 / 38901.
  The B paint never makes a match (paper kept, BRIGHT cleared) but hides fire under an object.
- Decision: the ULA stays exactly the original's (every pixel and attribute write kept): no reader can see a
  difference, and the verify compares all game memory with no screen model.

## Design (stage 1; owner's standing answers + this game's choices)
1. Every moving figure a hardware sprite, from every caller (paths A, A', B, C, C', C'', D, E); scenery, text, score and
   the round change stay on the ULA. The ULA keeps the original's writes (above); sprites cover the figures in front.
2. Colours (owner 2026-11-30): each kind one colour, the arcade figure's main colour mapped to the Next palette, black
   lines kept (path A / A' / E masks: mask 0 + data 0 = opaque black, data 1 = the kind's colour, mask 1 + data 0 =
   transparent); no white outline. Kinds by graphic address (a table in the hook page, so recolour needs no rebuild).
3. Path B objects: a STORE over a 2 x 2 cell block. Default: a transparent sprite (the object's pixels in the kind's
   colour); the ULA keeps the original's block (the scenery wiped in those cells, paper as the cell's). A composite sprite
   (the background copy at 0xE000 / 0xF800 under the object) would hide that block but needs 8-bit patterns or a palette
   per object: decide after the first build is seen (a question for the owner, with numbers: how many B draws sit over
   scenery cells).
4. Depth: path A / A' / D / E in front of path B and C (players and enemies before objects); within path A the
   figure engine's draw order (sprite number per slot, the order of 41950's band loop if a check shows overlaps differ).
5. Show / hide, pace, patterns, DMA: as built ("Build (stage 2)" below).

## Colours (owner 2026-11-30: the arcade's colours, approved; Enhanced painting later)
- The build's kinds and banks (nexclash/bubble_bobble.py KINDS; sprite palette bank b: index 1 black, index 2 the kind's
  colour; the palette and the kind tables live in the hook page, so a recolour needs no rebuild): 1 Bub, 2 Bob (struct 1
  draws the players' graphics in bank 2), 3 Zen-chan (0x5B80 / 0xC100, round 1), 4-10 the other seven enemy types, named
  for now by the first round they appear in (6: 0xD040 / 0xD1A0; 10: 0xCD80 / 0xCEE0; 22: 0xC260; 30: 0xC3C0 / 0xC520;
  40: 0xD500 / 0xD660; 50: 0xCAC0 / 0xCC20; 60: 0xC680), 11 the Baron (struct 37456: 0xFF50, 0xC700), 12 defeated enemy
  (path D), 13 bubble (0xC780, 0xC900), 14 letter bubble (0xD380, made per round).
- The colours in the build are PROVISIONAL (not read from the arcade yet). The arcade values per kind (the owner's MAME
  set, headless, palette RAM and the objects' tile colours, values only) and the table (arcade RGB, Next index) go here.
- Painting sheet and recolour (docs/COLOURS.md): not written yet (Open).

## Build (stage 2, 2026-11-30)
Hooks (asm/bubble_bobble_hooks.asm, alt ROM image 1 from 0x2000; the game runs no ROM code in either recording, the
font at 0x3D00 stays Sinclair's). Each site is a JP over whole instructions; the hook replays them:
| Site | Original | Hook | Interrupts | What it does |
|---|---|---|---|---|
| 42496 | LD A,(IY+5) | e_draw | off (handler) | path A draw: the copy the game draws (aligned 16 wide, or the pre-shifted copy at +64 / +160 / +256, 24 wide) as 1 or 2 sprites |
| 42081 | LD A,(IY+2) | e_erase | off | the figure's sprites hidden (its box is erased there, erase-only calls too) |
| 47591 | LD IX,0 | e_wide | off | path A': the wide plotter's figure (graphic as 47614-47646 pick it, copy = graphic + 48 (x AND 7), rows of 3 stored left-right / right-left) |
| 41583 | LD A,(IY+6) | e_dvar | off | path D: the OR plot over an enemy struct (a defeated enemy); its last image (struct inactive) is hidden at the next interrupt |
| 37235 | LD IY,37456 | e_baron | off (DI at 37219) | the Baron's sprites hidden where the game erases him through 41748 |
| 36210 | DI / PUSH AF / PUSH BC | e_isr | off | the handler's entry: a hide-all request (NextReg 0x7F) and the landed figures |
| 32539 | LD HL,38403 | e_round | on | the round change: NEXTREG 0x7F,1 and a run of 124 NOPs that keeps R (no memory, no stack) |
| 38891 | LD HL,16384 | e_cls | on | the screen clear (title, game start, game over): the same |
- Memory: the hook page (Next page 26, bank 13 low) at MMU slot 0 only inside the handler's hooks (interrupts off): state,
  the kind hash tables (graphic >> 5 AND 255, checked), the palette (copied by the set-up), the conversion table, the
  cache tables, a private stack at 0x1F00. No game RAM is written by any hook. The start-up tail is 53 bytes at 0x6200.
- Figures: 22 (structs 0xFD80 + 10k for k 0-8, 0xFED8 + 10j for j 0-11, 37456), sprites 64 + 2f and 65 + 2f; higher
  figures on top (the engine's draw order). Rows the original writes into the ROM through its line table (y < 16 and
  y >= 192) are cut by the sprite clip window (y 16-191).
- Patterns: a cache of 40 entries (pattern slots 0-39, one 256-byte slot an entry: N6 0 columns 0-15, N6 1 columns 16-23),
  keyed by the copy's address and the draw mode; a miss converts into the oldest entry no figure shows (never an upload
  into a shown pattern). Copies the game rewrites (0xD380-0xD4FF per round, 0xFF50-0xFFAF) are never kept. A hide-all
  empties the cache.
- Pixels: masked draws: data 1 = the kind's colour, mask 0 + data 0 = black, mask 1 + data 0 = transparent; the wide
  plotter and the OR plot: data 1 = colour, else transparent (they draw no black).
- Speed and R: every hook switches to 28 MHz and gives back the caller's NextReg 7 (hlib_speed); R is set as the
  original's (hlib_r; the main-loop request hooks by the NOP run).
- DMA / DDMA (docs/DDMA.md): not used. The work is the 1-bit to 4-bit conversion through a table, which no DMA mode does;
  cache hits need no upload at all, and a miss is 256 bytes at 28 MHz inside the handler. No blitter path to gate.

## Results (2026-11-30, sprite build 4840202a, plain 48f83ad6, _loading 2a7d6854)
| Check | Result |
|---|---|
| Lockstep, bubble.rzx | 145,152 frames IDENTICAL: registers and PC after every hook, RAM and registers at every frame end; 245,339 path A, 133,885 path A' and 36,912 path D draws, each run again as the original on a blank and a filled screen: 61,247,099 sprite pixels against those draws, 0 wrong; 295,868 erases, 83 hide-alls, 79 Baron removals, 508 landed defeated enemies; the layer at every frame end: 61,227,656 pixels, 0 wrong; no stale sprite (50 frames) |
| Lockstep, bubblelevel80.rzx | 5,889 frames IDENTICAL: 3,905 A and 6,955 A' draws, 1,274,020 pixels, 0 wrong; 2 hide-alls |
| Unit cases | every hook at the four CPU speeds (32); Bob's bank; an unknown struct; 120 draws past a full cache (no upload into a shown pattern); a rewritten mutable copy; a hide-all with all 22 figures shown; the two main-loop requests: PASS |
| Negative controls | erase leaves the sprite (2,014 failures), draw R one short (6,811), black and transparent swapped (4,206), no mutable ranges (unit), hide-all ignored (unit), speed left at 28 MHz (unit): 6 of 6 caught |
| Boot | both builds, with and without NEXLOAD: registers, banks, RAM, 7FFD 0x10 + 1FFD 4, MMU, $8C, hook bytes, sprites on: OK |
| Pace, JNext 1.2 (fallback) | 4 seeds of update-keyed play, profile pilot runs/bubble_bobble/stage2/profile.json (probe 0xB62C, the handler's even half): -1.33% (220 updates), +0.38% (260), -0.99% (200), -1.63% (240); 50.00 interrupts a second in both; hook time 2.2-2.5% of the time; the game state stays in lockstep 200-264 updates, then R-based randomness differs (the main loop's spin count follows real time: patch.preserve-r) |
| Pace, OverSpec | title play, 6,055 frames: 0.9998 interrupts a frame against 1.0000 (path A build). Missing for update-keyed pace: a per-address execution count, keys held across a debugger stop, a clock finer than the frame |
| Soak, OverSpec | 15 emulated minutes (46,032 frames) each, seeded random play, a new game every 900 frames: both ran every frame, no hang, no still stretch (1,000 frames); 172 and 169 distinct screens in 180 samples |
| Flicker | not run (Open) |
| Cache | 13.0M pattern bytes over bubble.rzx (about 50,900 misses in 416,136 draws); mean hook T at 28 MHz: draw 4,968, wide 11,201, OR 3,734, erase 1,200, entry 1,610 |

## Design for B and C (the main-loop paths, interrupts on; next round)
- B (objects) and C (OR figures) are drawn with interrupts on: a hook there can neither map the hook page (the
  handler's 7FFD write and hooks put the ROM back in slot 0) nor hold DI long enough for an upload.
- Plan: their graphics (0x5D00-0x5F80, 0x6000-0x6160, 0xCA80 / 0xCAA0, 0xA37D) never change in the recordings: upload
  the patterns from the handler side (or at boot) into slots 40-63; the main-loop hook writes only attributes through
  NEXTREG 0x34-0x39 (an index of its own), position and kind from the struct at IY (35075 for B) and alt ROM tables.
- E (32 x 32 blits, own attributes) stays on the ULA until then.

## NXC (blocked: the tape is Bleepload)
- `nxc.py make` with the TOSEC TZX refuses: 46,456 start-state bytes are on no block; the 188 turbo blocks (ID 0x11) are
  encoded (no 16-byte piece of them is in RAM). Next: NXC_PATCHES 2 (Seymour): start at the loader's entry, the
  blocks as extra banks from the tape, a feeder for its block load, hooks at its jump into the game.
- The loading picture is carried as SCR1 (the `_loading` variant from bubble_bobble_loading.scr).

## Cheats (archive .pok; intake tests, original bytes checked in both recordings)
| Cheat | Writes | Verdict |
|---|---|---|
| Infinite Lives | 43873 = 195 (F2 JP P -> JP) | keep (the counter wraps to 255) |
| Immunity | 43835 = 150 (BIT 2 -> RES 2,(IY+90)) | keep |
| Fast Bubbles | 43933 = 3 (respawn LD (IY+95),7 -> 3) | keep (from the first death on) |
| Long Bubbles | 43929 = 16 (respawn LD (IY+94),8 -> 16) | keep (from the first death on) |
| Immunity after death | 44002-44004 = C3 F4 AB | keep |
| PAUSE for next level | 36854-36858 = FF FF C3 07 8D | keep as Symbol Shift = next round, or the clean C3 09 8D (same result, no RST) |
| Always Get Heart | 35397-35398 = 3E 0A | unsure (type 10 not shown to be the heart) |
| Start on level 1 ... 70 | 34313 = 2 ... 71 | drop (cleared at game start; off by one; guard wrong) |
- New cheat "Continue on the same round": 38650-38653 AF 32 09 86 (XOR A; LD (34313),A) -> 21 09 86 35 (LD HL,34313;
  DEC (HL)); free run from state_5000 (round 5, lives 0): the next game plays round 5 instead of 1. Needs 34313 = 1 in
  the start state too and a check of the title's demo before it goes on the menu.

## Notes for the Complete mod options (Stuart Campbell, ZXDB 46469; file awaited)
- Rounds: the count is the immediate 82 at 38912 / 38926 (CP 82) and the wrap at 38915 (65223) / 38929 (R & 31 + 30);
  the Complete mod's 100 levels change these and the level data, so hook sites must stay off 38904-38940 and off the
  level tables.
- The build's sites (42496, 42081, 47591, 41583, 37235, 36210, 32539, 38891) are all off 38904-38940 and the level
  tables; a mod that moves drawing code needs its own site table. Look up each site's bytes in the mod's file first.
- Intro and end screens: new screens in the mod are scenery for the ULA; hide the sprites on their entry (the rule of
  item 5 above).
- AY effects: the mod moves some beeper effects to the AY player in bank 1 (53120): nothing in the design touches it.

## Gates and recordings still needed
- Game over and the high-score entry, two players (Bob, struct 0xFD8A), each also as an OverSpec attract clip (rzx_clip,
  ZXDB id): not made yet. The title, round changes, the giant item and the boss are in the two recordings.

## Open
- Paths B, C and E (above); the arcade colour values (the build's are provisional); `sheet` / `recolour` (RECOLOUR,
  docs/COLOURS.md) for the later Enhanced painting.
- The .nxc: the Bleepload feeder, then NXC 1.0 with the loading picture, the build / nex_md5 / nexclash fields and the
  cheats on its menu (off by default): the checked archive cheats and "Continue on the same round" (its check of the
  title's demo still to do). The test copy in ~/nxc-test/Bubble Bobble 1.0 test/ waits for it.
- New recordings: game over, the high-score entry, two players; their OverSpec attract clips.
- The flicker check (JNext's flicker command; OverSpec has no per-frame sprite-layer capture in the toolkit yet).
- The selftest full verification and stamp (stage 3), after B, C, E.
- Speed: letter bubbles (0xD380) always miss the cache (round 80: 19,047 T a draw); a flush at their rewrite would fix it.

## Lessons
- [local: check which recording an analysis file covers] The level-80 analysis was taken for the long recording's in GAME.md;
  a whole-recording census of every draw path (census.py) answered the coverage question.
- [deferred Open: reconsider when the engine converts the shifted copies (a line for patch.xor-overlay-keep-ula)] Pre-shifted copies are not always shifts
  of the aligned image (observed: 11 of 15 graphics differ): convert the copy the game draws.
- [local: the census key] The census grouped structs by (IY - 0xFD80) // 10: the wide plotter's 0xFED8 + 10j read as
  "slots 34-45". Read struct addresses at the entry before writing a figure table.
- [local: BRIEFING already names it (dizzy6._rw_simulator); read before writing a verifier] A hook page at MMU slot 0 needs
  dizzy6._rw_simulator in the verifier: with the stock Simulator the hook's stack writes vanished and its RET went to 0.
- [local: a figure removed without its erase] Two removals have no erase call: the Baron (41748 from 37235) and a
  defeated enemy turning into an item (its struct made inactive at 35715, then one last OR draw that the item's store
  overwrites). The verify's "figure the screen has not shown for 50 frames" check found both (6 and 479 cases).
- [local: Bleepload] The TOSEC tape's turbo blocks are encoded, so `nxc.py make` finds 46,456 start-state bytes on no
  block: the .nxc needs the loader feeder (NXC_PATCHES 2) before packaging.
- [local: OverSpec for pace] OverSpec ran the soak; update-keyed pace needs what it lacks (Results).

## Technique use
- detect.gameplay-screen-readers: helped (every pixel reader is a drawer's own read-modify-write; the attribute test
  37785 reads water / fire: the ULA kept whole)
- detect.pacing-structure: helped (the odd / even interrupt split: the hooks sit inside the handler, interrupts taken
  stayed 50 a second)
- patch.xor-overlay-keep-ula: helped (every ULA write kept: the lockstep compares all RAM with no screen model)
- patch.whole-altrom-image: helped (hooks from 0x2000; the game runs no ROM code)
- patch.restore-speed: helped (hlib_speed in every handler hook; the speed negative control)
- patch.preserve-r: helped (hlib_r; the main-loop requests keep R by a NOP run)
- optimise.pattern-cache: helped (about 1 miss in 8 draws; the mutable ranges and the hide-all flush)
- verify.update-locked-pace: helped (JNext, 4 seeds)
- patch.display-atomic-switch: no help: the hooks run where the original draws, under the figure engine's own beam band

## Friction
- reuse: [tool nexclash.rzx] its C-simulator trace for the census, the interrupt-state check and the struct tables;
  rick_dangerous's lockstep loop and boot check as the templates; hlib_speed / hlib_r
- retries: [local: the stock Simulator and the hook page at slot 0 (Lessons); the wide plotter's struct addresses; two
  removals without an erase]
- environment: [local: the verify's 145K-frame lockstep needs the chunks side by side (8 workers, about 10 minutes); a
  single process takes over an hour]
- hand-rolled: [local: OverSpec pace and soak scenarios (pilot runs/bubble_bobble/stage2/ospace2.py, ossoak.py); a probe
  candidate if a second game measures in OverSpec]
- scratch: [none: scratch scripts stay in the pilot folder, none added to the repo]

## Stage log
- 2026-11-30, stages 0-1 (analysis and design), about 3 h, ~70 tool calls, 1 owner round (colours: the arcade's).
- 2026-11-30, stage 2 round 2 (paths A, A', D, verify, unit, negatives, pace, soak, record), about 7 h, ~200 tool calls, 0 owner rounds.
