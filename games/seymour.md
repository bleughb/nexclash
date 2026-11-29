# Seymour Goes to Hollywood (Code Masters, Big Red Software, 1991, 128K)

## Next session
Stage: 1 (design)   State: stage 0 done, design written 2026-11-29; STOPPED at the figure-colour question (the player
figure has no colour of its own: owner rule 2026-11-29)
Inputs (private, nexclash-upstream/reference-local/seymour): the TZX, the .pok, seymour-loaded.z80, seymour-start.z80,
seymour_loading.scr, seymour-bot.rzx (MD5s below)
Branch: add-seymour (from origin/main 5aad87fb)   Commit: none (the maintainer commits)
Checks: survey (from the survey-recorder-segments checkout, PR #360), packaging replay, archive POKEs in play, doccheck
Pending user answers: Seymour's colour (Design question below); defaults 1-5 apply to the rest
Start with: the owner's answer, then the build (Design, Patch plan; Feasibility settles the object writes)
Read: PLAYBOOK stage 2, nexclash/yolk128.py (YolkPatch128, verify), build.TidPatch, this file's Design
Open: Seymour's colour; the message-window routine; new cheats

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Seymour at the Movies (1991)(Codemasters)[128K].tzx (TOSEC; the patch target) | 55,982 | c1d1e7fea23bc9543064d17ee3ecc917 |
| Seymour at the Movies (1991)(Code Masters Ltd).pok (archive) | 66 | 02a609589660b30be52995c10b5ed735 |
| seymour-loaded.z80: `tap2sna.py -c machine=128 TZX` (SkoolKit 10.1), byte for byte | 65,779 | 4e632265fb3bd35f43f7d5adef3166fb |
| seymour-start.z80: the same with `--start 32932` (the loader's entry; the patch's start state) | 4,034 | 92e6b93668187ff91320c291aa154151 |
| seymour_loading.scr: the game's loading picture (unpacked; 0x4000 of seymour-loaded.z80) | 6,912 | a8e188e85ca400bd35e8c07e0ae7c06d |
| seymour-bot.rzx: `nexclash.py record` from seymour-loaded.z80, 94 episodes, 41,530 frames | 7,546,986 | cde19574f1eb67a767252b1cf8f8b3a9 |

The recording has no human play: the owner chose the machine-played one (2026-11-29). Rooms reached: Welcome to
Hollywood (22), Seymour's Limo (12), Studio Entrance (23), The Main Road (21), and the title; game over twice and a
new game.

## Facts (stage 0)
- Survey (survey-full/, run from the survey-recorder-segments checkout: each episode from its own snapshot): 41,624
  frames, 41,249 interrupts; GATE OK (every CALL site of the top plot routines reached). The first-episode survey's
  unreached CALL 0x8BB6 -> 0x8A08 is the bank-call helper (HL 0xC009, bank 4: a sound entry), not a plotter.
  kb: docs/kb/games/seymour.json.
- Tape: BASIC `RANDOMIZE USR 23768` (DI, SP 0x7FFF, screen cleared, a 389-byte loader to 0x8000 and a 256-byte
  unpacker to 0x5B00, JP 0x80A4). The loader at 0x80A4 tests 128K (0x5CD0), then loads with its own LD-BYTES at
  0x8000: block 1 (5,354 bytes to 0x8200, run: the Code Masters compilation picture), block 2 (4,883, bank 1 paged,
  unpacked in place: the game's loading picture to 0x4000 and bank 1 0xE500, the first picture kept at bank 1 0xCA00,
  105 bytes 0x9D00 -> bank 1 0xC000), block 3 (32,375 to 0x8189: the packed main game), block 4 (10,191 to bank 4)
  and block 5 (2,030 to bank 6), both unpacked in place; then 18 bytes at 0x5CD0 unpack 0x8189 -> 0x5F80, write
  0xFFFF = 0xFF and JP 0xA980 (operand 0x813D, set by `LD HL,0xA980` at 0x816F). Packed blocks start "HR".
- seymour-loaded.z80 is the end of the tape, still in the loader (PC 0x808C, block 5's last bits): the game unpacks
  itself in the recording's first episode.
- Machine: 128K; in play IM 2 (I 0x89, handler 0x8888), the handler pages with unlocked 7FFD writes (bank-call helper
  0x8A01 / 0x8A08: bank 0 for 0x88B6, bank 4 for the AY player at 0xC00F) every frame, so MMU slots 0 / 1 go back to
  ROM every frame (as Prince of the Yolkfolk 128K): hooks in the whole alt ROM image. Bank 3 never touched; bank 1
  0xC040-0xE4FF never touched after the load. The handler switches SP (the plotter POPs graphics) and uses the
  alternate set, saved and restored.
- Pacing (card detect.pacing-structure): the update 0xABF2 waits at 0xAC33-0xAC3A until the handler's counter 0x88FC
  moved 4; ep42: 65 of 66 updates 4 frames, about 285,000 T each. Seymour is plotted / erased by the handler. Pace
  probe for later: 0xABF2.
- R: no LD A,R / LD R,A runs in any of the 94 episodes (the only ED 4F / ED 5F pairs, 0xF138 / 0xF13C, are graphics).

## Rendering model (observed)
- Seymour: a TID-family masked plotter with an XOR undo buffer, run by the handler: 0x88B6 runs the plot 0x8FD5 when
  0x8882 = 0 and the erase 0x9244 otherwise (JPs at 0x88D1 / 0x88D4; also JP 0x8A6F, JP 0x8C15, CALL 0x8A32). Frame
  0x8886, X 0x8800 (4-pixel units), Y 0x87FF, mirror 0x8802 bit 7 (bit-reverse table 0xA500). Frames 0-17 in bank 0
  (table 0xC27C; 0-13 24 pixels wide, 14-17 40 wide, 14-24 rows), 18-27 in bank 4 (table 0xE000, 40 wide; the plot
  pages bank 4 itself at 0x8FF1). Rows from the table 0xA8F0. Screen writes `LD (HL),B`: 0x9108, 0x9113, 0x911E,
  0x912A (24-wide path), 0x9201, 0x920D, 0x9218, 0x9223, 0x922E, 0x9239 (40-wide path); XOR deltas to the undo buffer
  0xA860 (144 bytes); the eraser XORs them back (0x927E-0x9294). It writes NO attributes: Seymour shows the ink and
  paper of whatever cells he crosses (previews below).
- Objects and scenery: Prince of the Yolkfolk's object plotter (survey: 0xA3FF = its 0x8D83, 1.00; 0xA207 / 0xA20A ~
  its 0x8B8C, 0.94). 0xA207 = frame lookup 0xA13E (table 0xCC80, data 0xCE80, bank 0) + colour fill 0xA15D + plot
  0xA20D. The colour fill paints the figure's cell rectangle with its own colour byte (0x881A = flags AND 0x47; when
  0x881D is set, XOR 0x47 and over the cell) into the screen attributes or the attribute buffer (base 0x8825). The
  plot overwrites nibbles (4-pixel steps) or XORs them (0x881C, flags bit 3: NOP / XOR (HL) self-modified at 0xA365);
  mirrored via 0xA500.
- Callers: room scenery from the room data (0xB295, static), objects (167 records of 12 bytes from 0x959B; first-draw
  table 0x94F3, update table 0x9547) through 0xB3FB (colour fill unless flags bit 4), text (0xA0F6, ROM font), the HUD
  item window (bank 4 0xC2A9 / 0xC2C7, colour 0x4E), the pocket strip at the top (0xAF68 / 0xAFA7, XOR), room clear
  0xA4A1 (attributes 0 + wipe 0xB2BD), room redraw 0xB190 and its attribute copy 0xB1A8 (buffer OR 0x40).
- Objects drawn through 0xB3FB in the recording, all with their own colour byte (bit 4 clear on every draw): items in
  room 12 (frames 11 and 4), the guard in room 23 (frame 104, cyan 0x45), and two type-37 crashing cars on The Main
  Road, room 21 (0x95BF, 0x95CB: frames 196-199 at positions from 0xBAEC, overwrite draws, then frame 199 XOR-erased
  by 0xBAF4; touching frame 199 takes all energy; colours 0x44-0x47, changing between cycles).
- Screen readers: no code reads Seymour's drawn pixels (ep01, ep05, ep42, ep88: rooms 22, 12, 23, 21); the object
  plotter overwrote drawn-player bytes 25 times (0xA366), so the original leaves XOR ghosts the build will not have
  (kb lesson.overwriters-leave-ghost-pixels). Nothing reads the screen attributes. The floor test 0x8D22-0x8DAB reads
  screen pixels in cells whose attribute-buffer byte has no BRIGHT bit; an object's colour fill written to the buffer
  changes that test.

## Packaging (the patch target is the tape; demonstrated in the simulator)
- seymour-loaded.z80 as the start would carry 19,936 bytes (TAP1 residual): both pictures and the screen, which are
  unpacked, not on the tape. seymour-start.z80 carries 565: 147 system-variable / BASIC-workspace bytes, 206 at
  0xFF25-0xFFFE (the ROM's UDGs and stack) and 212 of the 128K editor's workspace in bank 7. No game code.
- Proof (work/loaderreplay.py in the run folder): from seymour-start.z80, each CALL 0x8000 fed the next raw tape block
  (5 loads, same addresses and 7FFD as the tape), the loader and unpackers reach JP 0xA980 with all 131,072 RAM bytes
  identical to the recording's own state at that JP; registers identical but AF' (fed FF/0A, recording 00/45) and R.
- Build design: blocks 1-5 as extra banks from the player's tape (TAP1 extra, `--tape-bank`); a feeder (site: JP at
  0x8000 into the alt ROM) copies block k through an MMU slot with interrupts off as the loader has them, leaves AF'
  0x0045, carry set, the border routine's return; an installer (site: the operand of `LD HL,0xA980` at 0x8170) checks
  and applies the hook sites in the unpacked game, then JPs 0xA980. Loading picture: no raw SCREEN$ on the tape (it
  is packed), so SCR1 + `build_screen=nex` (seymour_loading.scr), as Elite and BraveStarr.

## Design (stage 1; the owner's standing decisions applied)
1. Sprites: Seymour (every plot and erase), and every object drawn through 0xB3FB (pickups, the guard, the room-21
   cars, any moving object), from every caller of 0xB3FB. Room scenery (0xB295), text, the HUD item window, the
   pocket strip, room clear and redraw stay on the ULA.
2. Scenery, HUD, score and text on the ULA.
3. Depth: Seymour in front of objects (the handler redraws him every plot), objects in front of the ULA.
4. Colours: objects use their own colour byte at each draw (ink = flags AND 0x47); their enclosed paper black (flood
   fill from outside, 4-connected: the game's black lines), the rest transparent; no white outline. Seymour: the
   question below.
5. Message windows over the play area ("GOSH! IT'S A PAIR OF MOVIE STAR SUNGLASSES!"): Layer 2 and sprites off while
   up (routine still to be found).
Start: DivMMC automap off, the 128-sprite set-up. Pace target ORIGINAL (probe 0xABF2); the game's logic, timing and
screen reads unchanged.

Patch plan (cards):
- Seymour: build.TidPatch / yolk128 pattern: the plot entry 0x8FD5 hooked (show the frame's sprites at X * 4, Y, mirror
  flag), the 10 plot writes and 6 erase writes NOPed, the erase hook hides; the undo buffer still computed (nothing
  reads his pixels). Frames from an atlas built ahead from banks 0 and 4 (28 frames; 24-wide frames 2 x 2 sprites,
  40-wide 3 x 2: 140 4-bit patterns, over the 128 that fit, so a frame's patterns go up by DMA on a frame change from
  the atlas in Next RAM, never built per update). patch.display-atomic-switch, patch.restore-speed,
  patch.whole-altrom-image, patch.preserve-r (default; no R use found).
- Objects: hook 0xB3FB's plot (0xB431 CALL 0xA20D) and colour fill (0xB42C CALL Z,0xA15D) for object draws only (the
  scenery callers keep the ULA). XOR-mode draws (flags bit 3) hide that object's sprite. Their pixel writes and the
  colour fill into the screen attributes are removed (display-only: Feasibility), the fill into the attribute buffer
  kept (the floor test reads it). No figure is merged into saved screen areas, so the pixel-ownership renderer is not
  needed (only scenery stays on the ULA).
- Hide all at room clear 0xA4A1 / wipe 0xB2BD and at room redraw 0xB190; message windows off.
- DMA / DDMA (docs/DDMA.md): pattern uploads of 4-6 patterns (512-768 bytes) on a frame change, a few per update at
  most: zxnDMA with the core gate and a CPU-copy fallback; the per-update cost is the attribute writes.
- Rejected: patch.xor-shadow (the player plot is masked, objects overwrite); patch.attribute-shadow (nothing reads the
  screen attributes).

## Design question (pending: the owner)
Seymour carries no colour of his own: his plotter writes no attributes, so in the original he takes the ink and paper
of every cell he crosses (red at the Studio Entrance's brick wall, green at the hedge, cyan by the limo). The rule of
2026-11-29 forbids copying the cell, so the owner chooses:
- A. One colour: bright white ink with his black detail kept (as the loading picture and the panel portrait show him).
  Recommended.
- B. A colour per figure type: not applicable as such (Seymour is one figure type; his walk, carry and 40-wide frames
  could each get one).
- C. A painted sheet (his 28 frames, Enhanced style) in the later colour round.
Previews (run folder): design_seymour_rooms22.png, design_seymour_room23.png, design_seymour_room21.png (left the
original, right option A; drawn from Seymour's own plot run on a 0x00 and a 0xFF screen).
The objects keep their own colours (rule satisfied); no other figure lacks one in this recording.

## Feasibility
- Removal experiment (card detect.routine-removal; run folder work/objremoval.py, 128K, C simulator): every episode
  replayed twice, as recorded and with each pixel write of an object draw (0xB3FB to 0xB434: 0xA366, 0xA3F2, 0xA3FA,
  0xA41F, 0xA42D, 0xA455, 0xA45D, 0xA48E, 0xA49C) and its colour fill into the screen attributes undone right after it
  ran; game RAM compared at each episode's end outside the screen and Seymour's undo buffer. 94 of 94 episodes
  identical, 72,525 writes undone. Negative control (the same writes undone on room-scenery draws, CALL at 0xB295):
  2 of 2 episodes leave the recording (frames 193 and 68; 388 and 395 game bytes differ: the floor test reads
  scenery). So the objects' ULA pixels and screen colours are display-only in this recording: objects become sprites
  with their ULA writes removed; fills into the attribute buffer stay. Limit: only the rooms and object types the
  recording reached.
- Budgets (measured, ep01 + ep42, uncontended T to the handler's next instruction): Seymour's plot median 11,364 T (p90
  18,234, max 19,501, 133 runs), erase median 19,169 T (max 26,820); the whole handler median 5,024 T (p90 23,741, max
  34,895). The plot hook (attribute writes, at most 6 patterns by DMA on a frame change) must stay under the plot's own
  time; the pace limiter (patch.pace-limiter) if the build runs fast.
- Pace check (docs/CHECKS.md) on the build, probe 0xABF2.

## Cheats (archive .pok; checked against the code and in play on the original)
| Name | POKE | Code | In play |
|---|---|---|---|
| Infinite Lives | 0xABA3 (bank 2) = 0 | NOPs `DEC (HL)` on lives 0x8869; the following `JP NZ,0xAB5D` stays taken (0xAA78 returns NZ) | ep87: a death leaves lives 3 and the game goes on to room 22, in step with the recording all 240 frames |
| Infinite Energy | 0xC24C (bank 0) = 0 | NOPs `SUB B` on energy 0x886B (the only decrement) | ep42: the guard's hit leaves 20 (original 15); ep88: the room-21 car no longer kills (left the recording at frame 325) |
Both kept (both together: ep87 lives 3, energy 20). New cheats: not yet found (candidates for the build session: a room
start or a developer skip, as Prince of the Yolkfolk has; no time limit exists, the clock counts up).

## Open
- Seymour's colour (the owner's answer).
- The message-window routine (sprites off while a window is up).
- New cheats nobody has published.

## Hardware checklist
None yet: no build (stage 1). The plain conversion (run folder survey-full/seymour-loaded.nex,
a92301baeaf16b44a70901cc95504277, tail 0x5F19; 128K boot not simulated by nextboot) boots in OverSpec (`overspec
--shot`): frame 400 "Codemasters presents", frames 1500 and 3000 the title with the attract demo. Not on hardware.

## Lessons
- [doc docs/NXC_PATCHES.md §2. A tape target] A packed tape: start at the loader's entry, feed its LD-BYTES from the
  tape's raw blocks held as extra banks, install the hooks at the final jump; demonstrated by all 131,072 RAM bytes
  equal at the game entry (observed, simulator only).
- [local: the player plotter writes no attributes while the object plotter fills its own colour byte] The colour rule
  splits by plotter, so the stop applies to one figure only (observed over 41,624 frames).
- [kb lesson.overwriters-leave-ghost-pixels: Seymour's eraser after an object overwrite, 25 times in 4 episodes] The
  build will not show the original's ghosts (observed).
- [local: an object's colour fill can target the attribute buffer the floor test reads] Skipping it for sprites must
  keep the buffer writes (observed in code; not yet measured in a replay).
- [kb lesson.undo-writes-removal-128k: the object writes, 94/94 episodes identical, scenery control detected] A 128K
  removal test that undoes each write keeps the recorded instruction stream (demonstrated; routine_skip.py is 48K).

## Technique use
- detect.pacing-structure: helped (the 4-tick wait at 0xAC33, the handler draws the player)
- detect.gameplay-screen-readers: helped (no reader of the player's pixels; the floor test's attribute-buffer rule)
- tools/probes/pacing_census.py: helped (frames per update; its --limiter does not fit a counter wait)
- detect.routine-removal: helped (the object writes are display-only; the scenery control proved the method)

## Friction
- reuse: [local: loader replay, cheat replay per episode and the colour preview are scripts in the run folder's work/; game-specific]
- retries: [none: one wrong register map in a scratch script, fixed at once]
- environment: [none: the survey ran from the survey-recorder-segments checkout as the brief asked]
- hand-rolled: [local: the 128K removal experiment by write undo (routine_skip.py is 48K only); kept in the run folder]
- scratch: [local: kept in the pilot run folder runs/seymour/to-test/work (packed-tape and episode tools for this game)]

## Stage log
- 2026-11-29: stages 0-1 (survey, packaging replay, cheats in play, removal experiment, design; stopped at the colour
  question), about 1 h, about 130 tool calls, 0 user rounds.
