# Bubble Bobble (Firebird, 1987, 48K / 128K) - engine `bubble_bobble` (not built yet)

Techniques (planned): `detect.gameplay-screen-readers`, `detect.pacing-structure`, `patch.xor-overlay-keep-ula`,
`patch.display-atomic-switch`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`,
`optimise.pattern-cache`, `patch.runtime-colour-map`

## Next session
Stage: 2 (build)   State: stage 0 checked, stage 1 analysis and design written 2026-11-30 (below); no engine code yet
Inputs (private, nexclash-upstream/reference-local/bubble_bobble): bubble.rzx, bubblelevel80.rzx, bubblelevel80-start.z80,
the archive .pok; the TOSEC TZX in overspec/testing/tosec/files/Games/[TZX]/ (MD5s below)
Branch: add-bubble-bobble (from origin/main 362ff119)   Commit: none (uncommitted, this file only)
Checks: census of every draw path over both recordings (pilot runs/bubble_bobble/stage1/census_*.json)
Pending user answers: none for the build (owner 2026-11-30: figure colours = the arcade's, one per kind; Complete mod
later as menu options; Enhanced painting later from the painting sheet)
Start with: the hook source and the engine module (ENGINE_CONTRACT names) for draw path A (the masked figure engine) only,
`--quick 2000`, then paths B to F one at a time ("Design" below)
Read: "Rendering model", "Design" below; ENGINE_TEMPLATES checklist; nexclash/dynamite_dan_2.py (overlay keep-ULA
verify loop, NextState) and nexclash/road_runner.py (128K, masked figures, black lines)
Open: everything from the build on (engine, verify, pace, arcade colour values, gate recordings, NXC 1.0, test copy);
the kind names of the object graphics (path B) and of the slot 34-45 / struct 37456 figures; "Open" below

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Bubble Bobble (1987)(Firebird Software)[48-128K].tzx (TOSEC; the patch target) | 55,592 | 05d19da37f3af12f91b1aa8f7a069809 |
| Bubble Bobble (1987)(Firebird Software).pok (archive cheats, 15 entries) | 642 | f8385027c602d190ed25086eb1c28d69 |
| bubble.rzx: 128K, 145,152 frames, rounds 1 to 80, start MD5 8107eef492f0d906c833c8254be340a0 | 505,428 | 3199418469fe2e94b7b0c372479b9a30 |
| bubblelevel80.rzx: 128K, 5,889 frames, round 80 (the boss), then 81 | 45,434 | 870daeea8f4b38b181e446d0c0f71674 |
| bubblelevel80-start.z80 (= bubblelevel80.rzx's start) | 44,989 | be55d8b4ba7fc06d9ae5a4c712dc0166 |

Release (stage 0 intake, pilot model-test/bubble_bobble/opus/INTAKE.md, checked): Firebird's own tape, BASIC + a 512-byte
loader + 193 Bleepload blocks loaded in one pass: no multiload (tap2sna loads the whole tape to the game; both recordings
start from that load, the code bytes equal). The loading picture is unpacked at block 53 to bank 0 at 0xCF00
(bubble_bobble_loading.scr in the intake folder, MD5 1c0871df3bdcbd2bb013b29c3803b73e); the TZX holds it packed, so the
.nxc needs the `_loading` SCR1 route (NXC_PATCHES 3), not build_screen.

## Facts
- 128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000). IM 2, I = 0xFC, vector 0xFFFF -> JR -> 36210 (0x8D72). The handler saves
  every register (EXX, AF', IX, IY), DI, and alternates: odd interrupts run the figure engine (CALL 41901, then 43616),
  even ones the game logic (46636); every third interrupt 36292 pages bank 1 at 0xC000 for the AY player (53120) and
  pages (39655) back. EI / RET at 36256.
- The main loop (36142-36190, about once a frame) runs with interrupts ON: the boss (43501), 39265, 37215, 38031, 32384,
  37852, 40528, 41114, the giant item (43044), bank 0 code 49154, the object loop (34409), ... It draws through 41685
  with interrupts on (IFF 1 at 34409 and 41685); the figure engine's draws run inside the handler (IFF 0).
- Variables: round 34313 (0x8609; 0 at load, the game start 38650 clears it, 38904 adds 1 before every round, 82 wraps
  to (65223), round 81 picks 30 + R & 31); P1 struct 0xFD80, P2 0xFD8A (10 bytes each, flags at +90 = 0xFDDA / 0xFDE4);
  lives (IY+92) = 64988 for P1. Figure engine struct count (43607).
- Background copy: the clean play area is kept in bank 0 at 0xE000-0xF7FF (pixels, screen address + 0xA000) and
  0xF800-0xFAFF (attributes, 44764 maps a position to it); erasers copy it back.
- Keys: 1 starts a one-player game from the title (free run from state_5000 after a forced game over).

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
5. Show / hide rule: a sprite is shown from its path's draw to its erase (A: 42081; erase-only calls with 42457 patched
   to RET at 35921 / 48781 / 48926 = hide; the blink RET NZ at 42495 = hidden that pass, as the original). Hide every
   sprite at the round change (38403 entry), the screen clear (38891), game over and the title.
6. Pace ORIGINAL; hooks at 28 MHz with the caller's speed and R kept (hlib_speed, hlib_r); the figure engine has a time
   budget of its own (42032 adds per draw, carry = over budget), so measure pace in JNext before and after.
7. Patterns: converted at run time from game memory (the .nxc carries no game graphics); a cache keyed by (graphic,
   shift) in pattern RAM, no upload into a shown pattern (patch.display-atomic-switch). Budget: path A frames seen 47
   graphics x up to 4 copies; 4-bit 16 x 16 = 128 bytes; 24-wide figures = 2 sprites. Sprite numbers: path A slots
   0-8 + 34-45 + struct 37456 = 22 figures x 2, B 32, C 4, D 7, E 4.
8. DMA / DDMA (docs/DDMA.md): the work is the 1-bit to 4-bit conversion through a table, which no DMA mode does; DMA
   could only copy converted 128-byte patterns (cache hits need no copy at all). CPU route first; measure a hook before
   adding DMA.

## Colours (owner 2026-11-30: the arcade's colours, approved; Enhanced painting later)
- Source: MAME set /home/jon/nas-files/Games/Mame/Roms/bublbobl.zip, headless (-video none, SDL dummy), palette RAM and
  object RAM read by a Lua script (the method of pilot runs/cabal/enhanced capture.lua), values only. Not done yet.
- Painting sheet and recolour importer: the engine's `sheet` / `recolour` (docs/COLOURS.md) to be written with the build;
  the sheets are made from the owner's own recording on his machine (they hold game graphics: specnext/reference only).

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
- New cheat candidate "Continue on the same round": 38650-38653 AF 32 09 86 (XOR A; LD (34313),A) -> 21 09 86 35
  (LD HL,34313; DEC (HL)); A is already 0 (43593 returns XOR A) and HL is reloaded at 38891. Free run from state_5000
  (round 5, lives forced to 0, key 1 at 1,200-1,260): without it the next game starts at round 1 (34313 = 0 at the next
  game over); with it the next game plays round 5 (34313 = 4 at the next game over, DEC then INC). Needs 34313 = 1 in
  the start state too (0 at load would make the first round 0), and a check of the title's demo, if any, before it goes
  on the menu.

## Notes for the Complete mod options (Stuart Campbell, ZXDB 46469; file awaited)
- Rounds: the count is the immediate 82 at 38912 / 38926 (CP 82) and the wrap at 38915 (65223) / 38929 (R & 31 + 30);
  the Complete mod's 100 levels change these and the level data, so hook sites must stay off 38904-38940 and off the
  level tables.
- The hooks proposed above sit on drawing code only (42496, 42081, 41666 / 41685, 41583, 43201, 43305, 47624, 38403,
  38891); a mod that moves drawing code needs its own site table. Look up each site's bytes in the mod's file first.
- Intro and end screens: new screens in the mod are scenery for the ULA; hide the sprites on their entry (the rule of
  item 5 above).
- AY effects: the mod moves some beeper effects to the AY player in bank 1 (53120): nothing in the design touches it.

## Gates and recordings still needed
- Game over and the high-score entry, the title, two-player (Bob, struct 0xFD8A), a round change (in bubble.rzx), the
  boss (bubblelevel80.rzx), the giant item (bubble.rzx from 53,818). New recordings for game over, high-score entry and
  two-player, each also as an OverSpec attract clip (rzx_clip, ZXDB id).

## Open
- Engine, verify, unit cases and negative controls, pace, boot checks: not started.
- Arcade colour values per kind (MAME, numbers only) and the kind names of path B graphics, slots 34-45 (0xC780) and
  struct 37456 (0xC700 / 0xFF50).
- Path A' entry (47624) is reached by a computed jump: find the dispatcher before choosing its site.

## Lessons
- [local: check which file a survey covers] The level-80 survey was taken as bubble.rzx's in GAME.md. A whole-recording
  census of every draw path with the C simulator (census.py, 145K frames in about 6 minutes) answered the coverage
  question the survey left (observed: 46 path / struct rows, every JP-only path reached).
- [deferred Open: reconsider when the engine converts the shifted copies (a line for patch.xor-overlay-keep-ula)] Pre-shifted copies are not always shifts
  of the aligned image (observed: 11 of 15 graphics differ): convert the copy the game draws.

## Technique use
- detect.gameplay-screen-readers: helped (every pixel reader is a drawer's own read-modify-write; the attribute test
  37785 reads water / fire: the ULA kept whole)
- detect.pacing-structure: helped (the odd / even interrupt split and the figure engine's own time budget at 42032;
  pace not measured yet)
- patch.xor-overlay-keep-ula: no help: chosen for the build, not used yet
- patch.display-atomic-switch: no help: chosen for the build, not used yet
- optimise.pattern-cache: no help: chosen for the build, not used yet

## Friction
- reuse: [tool nexclash.rzx] its C-simulator trace for the census and the interrupt-state check; `scan --writers`
  on 20,000 frames for the readers
- retries: [local: a census key that read the stack at mid-routine PCs gave junk callers; entries only]
- environment: [local: the intake's helper scripts need PYTHONPATH set to a toolkit checkout]
- hand-rolled: [local: census.py, iff.py in pilot runs/bubble_bobble/stage1; a probe candidate if a second game needs a
  per-path census]
- scratch: [none: scratch scripts stay in the pilot folder, none added to the repo]

## Stage log
- 2026-11-30, stages 0-1 (analysis and design), about 3 h, ~70 tool calls, 1 owner round (colours: the arcade's).
