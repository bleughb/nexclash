# Super Tank Simulator (Code Masters, 1989, 48K)

Techniques: `detect.pacing-structure`

## Next session
Stage: 0 done, stage 1 (design) next   State: intake and a machine-played recording only; no engine code
Inputs (private, nexclash-upstream/reference-local/super_tank_simulator): the TOSEC .tap / .tzx / .z80, the archive .pok,
super_tank_simulator-loaded.z80, super_tank_simulator-start.z80, super_tank_simulator_loading.scr,
super_tank_simulator-bot.rzx (MD5s below)
Branch: add-super-tank-simulator   Commit: the maintainer's   Checks: survey run, kb entry; no doccheck of an engine yet
Pending user answers: the colour question (Colour answer below) and the stage-1 design question
Start with: the design question; then the removal experiment on the figure plotter's pixel writes
Read: "Rendering model", "Colour answer", "Design notes" below
Open: how figure pixels leave the buffer; a longer or human recording (later levels, pickups); Enhanced painting round

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Super Tank Simulator (1989)(Codemasters).tap (TOSEC; the patch target) | 44,848 | 3ae7b167f53fc2e0e2bd45bb48cbd5d0 |
| the same .tzx (TOSEC; same blocks) | 44,879 | 29053f51588f2b774172f63c0b1a2afb |
| the same .z80 (TOSEC; a title-menu snapshot) | 35,712 | d7a367271a67f51b5750db389f5068bd |
| Super Tank Simulator (1989)(Code Masters Ltd).pok (2011 Super Collection, the archive cheats) | 52 | 77638ddbf4fbe3d6c925b8c83e95ce9f |
| super_tank_simulator-loaded.z80: `tap2sna.py TZX` (SkoolKit 10.1), the tape loaded to its end, title menu, PC 0xA007 | 35,777 | 99470652edf60d1fa4afcec9cd02bd82 |
| super_tank_simulator-start.z80: `tap2sna.py --tape-stop 5 --start 24576 TZX`, the BASIC loader at the 62-byte loader's entry | 1,481 | 4043b03c0cd83a6efc95f597393f4873 |
| super_tank_simulator_loading.scr: the SCREEN$ block (data at .tap offset 191) | 6,912 | 6148a66b5d9c16a4087d4ee69ad1a279 |
| super_tank_simulator-bot.rzx: 3 episodes, 13,117 frames (the survey analyses 13,120) | 272,205 | 6ae0d00c92975fce993f29ff00adb65e |

## Original release (stage 0 step 1)
TOSEC holds one release: the 1989 Code Masters tape (no Kixx / Hit Squad / MCM, no [a] [t] [h] [m] flags). The
.tap and .tzx load to the same memory (24 stack and clock bytes differ). The TOSEC .z80 and the archive's .z80 differ
from the tape-loaded state in 45 and 43 bytes (stack, BASIC and system variables, interrupt state): both are title-menu
snapshots of the same code, not a game in progress. The 2011 Super Collection folder holds the same .tap and .tzx
byte for byte, a .sna, a second .z80 and the .pok.

Tape: BASIC `CLEAR 24575: LOAD ""CODE: RUN USR 24576`; a 62-byte loader at 0x6000 (clears the screen, loads the
SCREEN$ 6,912 bytes to 0x4000 and the main block 35,764 bytes to 0x6F40 with ROM LD-BYTES, JP 0x9045). The main block
is plain, not packed (984 of its bytes differ in the loaded state, game variables). The game itself loads a third
block, 1,972 bytes to 0xC000 (more game code: JP 0xC76E / 0xC081 entries), with ROM LD-BYTES at 0x9071 (`CALL 1366`).
Keyboard controls are the default (the menu says CONTROL: KEYBOARD; a Kempston test at 0x9083 reads port 0x1F).

Packaging for the patch (the target is the tape plus a start snapshot, no game code carried): the start state is
super_tank_simulator-start.z80 (BASIC and system variables, 1,246 non-zero bytes, no game code); the SCREEN$,
main block and the 1,972-byte block come from the tape. The game's own LD-BYTES call at 0x9071 needs a fed loader as
in Seymour. The loading picture is on the tape as a plain SCREEN$ block: `build_screen` = .tap offset 191.

## Facts (stage 0)
- Survey (survey/, `--full`, 3 recorder episodes, 13,120 frames, no desync): GATE CHECK, one unreached CALL site,
  0x9FDB -> 0xA745: `LD A,1; CALL 0xA745` in the high-scores / credits path of the menu. 0xA745 is a wait /
  text routine (T max 1.4 M, over 20 frames, no pixel plotter): text or one-off, not a figure path.
- Known code: no match in docs/kb; engine unknown. kb entry: docs/kb/games/super_tank_simulator.json.
- Machine 48K. IM 2, I 0xFE, table 0xFE00 of 0xFD, vector 0xFEFF, handler 0xFDFD -> JP 0x9BFD: DI, saves all
  registers, steps a note table and plays each note with ROM BEEPER (`CALL 949`), EI, RETI. 11,180 interrupts accepted
  in 13,120 frames (85%): the beeper note and the blit's DI hold interrupts off. IX is read by the handler (the
  interrupted value is saved), SP up to 18 bytes below the interrupted SP.
- Pacing: unlocked. The main loop (0x90D0, 0xCDEA hit test, 0xA176) runs once every 3 to 8 frames (gaps of 4: 767,
  5: 536, 6: 362, 3: 337, 7: 234, 8: 75; 2,346 updates), there is no HALT or counter wait: the speed of the game is the
  CPU time of one update. Measure with `cost` before any hook (restore speed).
- Screen readers: the survey lists one reader of the screen range, 0x94BF (the attribute fill's LDIR in the flash path);
  no game logic read of the figures' pixels was seen. The hit tests (0xCDEA) compare record coordinates.
- No `LD A,R` / `LD R,A` pair in the game code (to confirm by `scan` in the engine round).

## Rendering model (observed)
- Back buffer. Pixel buffer 0x6000-0x6D1F: 144 rows of 23 bytes (20 visible + 3 margin; blit sources 0x602B ...
  0x6D04, a 23-byte stride). Attribute buffer 0x8CF8-0x8F6C: 18 rows of 23 bytes.
- 0x946E (38000): `DI`, SP saved, `LD SP,0x9563` (a table of screen row addresses), 144 rows x 20 `LDI` into the
  screen, then 18 rows x 20 `LDI` of attributes into 0x5841-: the whole play area (x 8-167, y 16-159) every update
  (2,346 times). Scrolling uses LDIR row slices: 0xA85C / 0xA8D9 (3,959 calls, 332,584 pixel bytes, y 16-159).
- The HUD (score, lives, top, y 168-183) is drawn straight to the screen: 0xA419 (7,248 calls) and 0xA3B5 (digits).
- Figures: one masked plotter, 0xCA77 (51831), 12,942 calls over 75 shapes. Entry: DE = descriptor {mask pointer
  (2 bytes), flag (1 byte), then 72 bytes of picture inline, or when the flag is 1 a 2-byte picture pointer}, HL =
  address in the pixel buffer, A = 24 rows, B = 3 bytes, C bit 0 = a 4-pixel shift (nibble shift through
  `RLD`-style code at 0xCABA and 0xCB59). Byte 0xC86F (51311) set = the second picture (+72) of the descriptor.
  Per byte: `AND (HL)` with the mask, OR the picture, `LD (HL),A` at 0xCAA7 (and 0xCB10 / 0xCB13 / 0xCB3D for the
  shifted and flag-1 paths). Callers seen: 0xC95E (RET 0xC961), 0x90E7, 0xDC63 / 0xDCAB, and a JP at 0xC841.
- Object records seen in code: 0xD1CF (53711) 10 records of 12 bytes (loops at 0xC9DD, 0xCDEA), 0xD8F6 (55542)
  8 records of 8 bytes (shells; hit test 0xCE9E 52899), 0xD8D6 (55510) 4 of 8 (the player's shots), the hero's
  position 0x8FB8 / 0x8FB9 (36792 / 36793), heading 0x901A (36890, 0-15; 16 = exploding, then a life goes about 32
  frames later), lives 0x8FB4 (BCD), score text 0x9CCE.
- Pixel-buffer writers other than the figure plotter: tile pixels 0x9AB0-0x9AE8 (scroll-in rows), the fine scroll
  0xCC02-0xCD66 (RLD / LDI passes), the edge copy 0xCBB5, the HUD 0xA423 / 0xABBA, text 0xD972-. How the old figure
  pixels leave the buffer before the next update is not established (a clean copy? the scroll passes?): the first
  thing to settle in stage 1 (`scan --writers` on the buffer, one update).
- Scenery: a tile map; each tile's attribute comes from a table (pages 0xF5 / 0xF6: `LD D,245`, `LD D,246`) written by
  0x9A62 / 0x99CA as rows scroll in (0xCD8C and 0xDF5E fill a whole zone).

## Colour answer (owner's question 4)
Figures (the player's tank, enemies, shots, explosions) carry no colour of their own: they take each cell's colour.
- The figure plotter writes no attribute. The attribute buffer (0x8CF8-0x8F6C) has only these writers over the 13,120
  frames: 0xCD8C 138,380 writes (260 frames, a zone fill at area start), 0x9A62 61,522 (2,665 frames, tile attributes as
  rows scroll in), 0xDF5E 54,720 (200 frames, the front-view scenes), 0xABD4 8,177 and 0xAB10 / 0xAB18 2,094 (text and
  title screens), 0x99CA 3,916. Every writer is scenery or text code; none is called from the figure code.
- In 13,119 frame steps only 735 change any attribute in the play area (rows scrolling in or a scene change), while
  figures move in about 1,300 of the 13,119: moving figures never change a cell colour. The small changes (1 to 6
  cells) are two-cell tile columns sliding across (0x72 / 0x70, 0x68 / 0x78), scenery.
- So a figure shows in the ink of the tile it stands on: black (0x70) over the yellow desert, blue (0x71) in the
  blue-ink wire bands, red ink (0x72), white / green in the base scenes. This is the colour clash the patch removes.
  Pictures: work/attrsheet.png (eight frames, screen above and its attribute map below), work/recording_overview.png
  (24 frames across the recording), work/shapes_sheet.png (the shapes; blue = see-through).
- Decision for the owner at stage 1: sprites in the colour the original shows at that spot (the cell ink changes with
  position, so a sprite would need a per-frame colour) or one colour per shape (the usual rule). Enhanced colours
  (a painted sheet later) need the shape list below.

## Figure shapes (every shape the recording draws: 75 shapes, 65 descriptors, all 24x24 with a mask)
Descriptors (hex address; the picture is 3 + 72 bytes after it; the flag-1 ones point to a shared picture). Grouped by
eye from shapes_sheet.png; numbers in brackets are plot calls.
- Player's tank and turret turns: E5E0 (469, body, ret 0x90E7), E148, ECDB, E54D, E1DB, E4BA, E26E, E427, E301 (1,089,
  the turret that moves most), E394, and the hull / turret set E6BB, E796, EC00, EB25, E94C, EA4A, E871 (rotations).
- Hull overlays (flag 1, picture pointer): EA27, EA2C, EA31, EA36, EA3B, EA40, EA45. Shown dark on the sheet: the
  picture is drawn with its own mask, to be checked when the atlas is built.
- Enemy tanks and cars: 7C36, 7C81, 7CCC (tracked), 7D62, 7DAD, 7DF8 (cars / trucks), 7BEB, 7D17 (turret towers).
- Aircraft and missiles: 6F40, 6F8B, 7021, 706C, 70B7, 714D, 7102, 743B, 6FD6, 7486 (the last four are guns / shells).
- Scenery pieces and installations: 72C4 (shield), 730F (cross-shaped target), 7FBA (iron cross), 7A2C, 7A77, 7AC2, 7B0D
  (gun emplacements), 7B58 (bridge or rail), 79E1, 829C.
- Explosions and bursts: 7198, 71E3, 722E, 7279, 7E43, 7E8E, 7ED9, 7F24, 8005.
- Intro banner pieces (frames 308-338 and 12,424-12,436 only): 8050, 80E3, 8176, 8209.
No pickup was recognised (72C4 and 7FBA may be bonuses; not confirmed). The list is what the recording reaches.

## Recording (owner's choice: machine-played; no human recording exists anywhere, none in the RZX archive)
Made without `nexclash.py record`'s random explorer: the tank is killed within about 300 frames of plain driving, so a
look-ahead driver was used (scripts in the run folder, scripts/beam.py and scripts/segC.py), on the same Machine class.
Keys: Q forward, A reverse, O / P turn left / right, SPACE fire, 1 starts a game; the start key is `1` at frame 100.
- Segment A (4,336 frames, from super_tank_simulator-loaded.z80, no POKEs): 100 idle, `1` for 6 frames, 594 idle (the level
  banner), then a beam search: from each saved machine state, 9 key macros of 12 frames are run (each a combination of
  Q, O, P, A, SPACE), children where the explosion flag (0x901A = 16) or lives change are dropped, up to 40 nodes are
  kept by world progress (vertical scroll measured on the screen) plus score plus novelty of (scroll, x, y) cells, each
  kept node must survive a 40-frame probe, and a dead end backs the search up 5 generations. The best node's frames are
  the recording. Score 25, three lives kept.
- Segment B (6,200 frames, from A's end): the same search with the archive's Infinite Lives (0xA24C = 0) and Immunity
  (0xCE07 = 0xC3) POKEs applied to the snapshot, no death filter. It reaches the later scenes and 900 points, then
  stalls at the fortress (two gun tanks and a central building). The POKEs change the game's code in this segment.
- Segment C (2,581 frames, from A's end, no POKEs): drive with Q and random O / P turns and SPACE until all three lives
  are lost (3 deaths, frames 277, 608, 974), GAME OVER, 600 idle (the title), `1`, 700 idle (the banner), 300 frames of play
  (one more death).
Reaches (recording_overview.png): the desert with bunker towers, trench lines and wire bands, the red-brick base, three
front-view assault scenes (green hills with a tank, a white wall with a truck, a red building), a yellow fort with
turrets, a blue grid base, the blue tiled fortress; 75 shapes; the player's shots and the enemies' shells and many
explosions; the player's death (segment C only), GAME OVER, the title and the start of a second game.
Not reached: later levels past the fortress, a boss, any pickup, the high-score entry, the Kempston path, redefined keys.
Replay: the survey replays all three episodes end to end with no desync (13,120 frames).

## Cheats (archive .pok; checked against the code and in play)
| Name | POKE | Original | Instruction | In play |
|---|---|---|---|---|
| Infinite Lives | 0xA24C (41548) = 0 | 0x01 (the .pok guard is 0, none) | the operand of `SUB 1` at 0xA24B, before `DAA` and `LD (0x8FB4),A` | from A's end, 1,500 frames: without it 3 explosions, lives 3 -> 0; with it 5 explosions, lives stay 3 |
| Immunity | 0xCE07 (52743) = 195 | 0xC2 (guard 0, none) | `JP NZ,0xCE3F` -> `JP 0xCE3F` in the hit test 0xCDEA after the player-shot loop: skips the enemy-shell and contact loops always (the game does it for 50 updates after a respawn) | same drive: 0 explosions; the player's own shots still score |
The main block is plain on the tape, so the original bytes at both addresses are 0x01 and 0xC2 in the tape, in the
TOSEC and archive snapshots and in the loaded state. Both are kept as candidates. As in Seymour the POKEs cannot be
trainers on the start state (the loader overwrites them): the installer applies them after the main block loads. An
immunity-only search run lost a few branches near the road between the brick bases; the cause was not checked. New
cheats not looked for yet (a fuel / time limit is not in the HUD: score, lives, top only).

## Plain conversion
survey/stank-loaded.nex: tail at 0x5B00 (converter default, checked safe), simulated boot OK (registers, RAM, ROM view,
paging). The start is the title menu with keyboard controls. Not tried on hardware.

## Design notes for the engine round
1. Sprites: every shape drawn by 0xCA77 (player, enemies, shots, explosions). Scenery, HUD, text stay on the ULA.
   Each 24x24 figure = 4 hardware sprites (16x16 x 2 x 2) or a 32x32 with a transparent margin; atlas built ahead from
   the game's own plotter on a blank buffer (as Seymour), 75 shapes x up to 2 pictures x the 4-pixel shift.
2. Remove the plot's pixel writes (0xCAA7, 0xCB10, 0xCB13, 0xCB3D) with the removal experiment before trusting it
   (`detect.routine-removal`): only the buffer pixels are display-only if nothing reads them back; the survey saw no
   reader, the hit test uses record coordinates.
3. Depth: figures over scenery; among figures by slot. Check whether any scene draws scenery over a figure (the
   front-view scenes) with the pixel-ownership renderer's test.
4. Timing: the loop is unlocked; hooks must keep the update at 3 to 8 frames as the original (restore speed, the
   pace gate); the handler plays beeper notes through ROM BEEPER with interrupts off: the alt ROM must keep that path.
5. The second tape block (1,972 bytes to 0xC000) is read by the game with ROM LD-BYTES: the tape target feeds it like
   Seymour's loader (or the game would wait for a real tape).
6. DDMA / DMA: evaluate per the repo rules for the patterns (up to 4 sprites a figure, about 14 figures at most in sight).
7. Unknown: the buffer's figure removal; a second recording (a human, later levels) before the engine is final.

## Open
- The colour decision and the stage-1 design question for the owner.
- A longer or human recording: later levels past the fortress, bosses, pickups, the high-score entry.
- Enhanced painting round (the shape list above).
- New cheats nobody has published.

## Lessons
- [local: a random explorer cannot play this game] The stock recorder's random keys die in about 300 frames; a
  look-ahead beam over saved machine states plus a survival probe and backing up on dead ends played 4,336 frames
  without a death (observed; scripts in the run folder).
- [local: a poked segment is a new snapshot] A recording of several segments can carry a POKE in one segment's snapshot
  (Immunity, Infinite Lives) to reach further scenes and still replay in step (observed, survey no desync).
- [local: unlocked game, no lockstep counter] The game is unlocked and CPU-paced, so pace lockstep has no
  counter to read: measure the update period (3 to 8 frames) with a free run (observed).
- [local: SkoolKit's view(lo, hi) takes an end address] Passing a length returns nothing and breaks a search in a
  worker only (observed).

## Technique use
- detect.pacing-structure: helped (no wait in the loop: unlocked 3 to 8 frame updates)

## Friction
- reuse: [tool nexclash.simrun] the census scripts (writers, shapes, attribute changes) are hooks on the shared runner
  and the shared Machine; nothing new in the toolkit
- environment: [none: SkoolKit 10.1 tap2sna, the C simulator, as other runs]
- hand-rolled: [local: the look-ahead recording driver (scripts/beam.py, segC.py) and the census hooks in the run folder]
- retries: [local: the first search stalled in a trench field and in a turret gate; a novelty term, a survival probe
  and backtracking fixed it]
- scratch: [local: kept in the pilot run folder runs/super_tank_simulator/to-test/scripts and work]

## Stage log
- 2026-11-29: stage 0 (original release, start state, machine-played recording, survey, intake, cheats, colour
  census), about 3 h, about 150 tool calls, 0 user rounds.
