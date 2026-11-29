# Stormbringer (Mastertronic Added Dimension 1987, 128K edition) - engine `stormbringer` (Knight Tyme's, relocated)

## Next session
Stage: 4 (hardware + colour)    Branch: white-outline-off (PR #344, the no-white-outline round)
State: 1.2b built 2026-11-29 after the owner's report on 1.2 ("stormbringer colour clash fix doesnt work", KS3,
  System/Next 26.11a): the game starts in its PLAYER ATTRIBUTE UPDATE mode, which paints each figure's colour into the
  scenery cells under it; the build now holds IGNORE (below). Test copy ~/nxc-test/Stormbringer 1.2b test; the owner's
  play on the KS3 is pending; then publish 1.2b on jattree/nxc in place of 1.1.
Inputs: specnext/reference/stormbringer/ (stormbringer.z80 md5 d462589b, sb_walk / sb_rooms / sb_cmds / sb_cmds2 .rzx,
  stormbringer.tap = the archive's [128K] tape).
Read: this file; games/knight_tyme.md for the method (rendering model, sites, hooks, verification).

## Port (how the engine was made)
The same engine as Knight Tyme, moved: instruction-skeleton windows and operand votes mapped every game address the
Knight Tyme engine names (hex and decimal) to Stormbringer's (32 code, 36 data; data wins where both). By hand:
0x6D7B / 0x6D81 -> 0x6E18 / 0x6E1E (either side of the room-build site), the Knight loop's HALT 0xAD48 -> 0xA8B2, the
96-byte buffer 0x64E0-0x6540 -> 0x63DA-0x643A (LD DE at 0xACEA / 0xA857), the window table's first entry (own windows).
Not mapped: hook-page addresses (0x80xx, 0x9440 = PAGE_ORG / HSTK, 0xA0xx). Site and signature bytes re-read from
Stormbringer. The Knight blit's continuation is 0xA8C7, not the matched 0xA8CE: Stormbringer adds LD A,(43162):
OR A: CALL Z,0x8EC7 after the blit CALL (the map's window match skipped them; fixed 2026-11-21, found by a full trace).
Knight Tyme only, off here (no 'overlay' in the profile): the Bridge crew tiles and their three negatives.

## Stormbringer's own
Flying things: 0x8EC7 (after the Knight loop's HALT and after the blit) XOR-plots up to 4 8 x 8 graphics through
0xAE0A in rooms 21-26 and 35 (table 0x8EA7: x, y, ...). They stay on the ULA, behind the sprites. Where one crosses the
Knight the original's XOR inverts his pixels and leaves screen bytes in A'; the sprite build shows him whole and A'
holds the clean screen's bytes. 0xAE4C / 0xAE51 / 0xAE70 discard A' before any use in these routines; across the
recordings the difference never reaches another register, RAM or the PC. Counted exceptions (flyer_boxes).
Lightning: 0x7240 draws a line from the sky to the Knight with ROM DRAW (0x24BA): identical (sb_cmds, sb_cmds2).

## PLAYER ATTRIBUTE (owner's report on 1.2, 2026-11-29)
- What he saw, in OverSpec and JNext too (pilot runs/stormbringer/clash-report): the Knight is a white sprite, but the
  cells under him turn white in a 3 x 4 block that walks with him (Robin's hut: bricks and door; the tree's trunk), and
  under Robin they turn green. The original game looks the same, so the fix seemed to do nothing. Not a hardware
  difference: 1.2's NEX header, banks layout and .nxc blocks match Knight Tyme 1.6 (good on the KS3 the same day),
  and its hook code differs only in game addresses.
- Cause: 23705 = 1 (UPDATE). 0xA8DD saves the Knight's 3 x 4 cells to 24037 and writes his colour (24974) into each
  cell whose room-map byte (24064 + cell) has bit 5 clear; 0xA93A puts them back; characters 0x7187 (2 x 4 cells, the
  colour at 0x7191), objects 0x94DB (2 x 2, 23695). Knight Tyme's snapshot holds 0 (IGNORE) and only its menu sets 1,
  so its port changes the menu's LD A,1 (0x6892). Stormbringer sets 1 at load (0x6806 LD A,1 / LD (23705),A) and its
  snapshot holds 1, so the menu-only change (0x68A8) never took effect: 1.0-1.2 played in UPDATE all the time (23705
  is 1 in every frame of the four recordings; the menu option is never chosen).
- Why the verification passed: the lockstep compares with the original, which paints the same cells; the screen check
  compares pixels, attributes only original against patched.
- Fix (1.2b): data sites 0x6807 01 -> 00 (load) and the snapshot's 23705 1 -> 0, beside 0x68A8: IGNORE everywhere.
  The verifier's original holds the same three bytes (the game's own IGNORE mode is the reference). The four
  recordings were made in UPDATE; replayed in IGNORE they stay in step (sb_walk, two original machines: same rooms,
  no port reads short; 8 frames where an interrupt lands mid-drawing in one and not the other, gone a frame later).
  New check: the patched machine must never reach a painter (0xA8DD, 0xA93A, 0x7187, 0x94DB); negative 'figures paint
  the scenery (1.2 build)' (1.2's data sites) is caught by that check alone. Each option's .nex differs from 1.2 in
  two bytes of bank 5 (0x5C99, 0x6807), Enhanced the same.

## Results
| Output | MD5 | Status |
|---|---|---|
| stormbringer.nex (plain) | 74f64c67 (record) | boot OK |
| stormbringer_sprites.nex (1.2b, record build) | 7cc084bd | stamped 2026-11-29: 4 RZX IDENTICAL (sb_walk 5,538, sb_rooms 8,820, sb_cmds 22,506, sb_cmds2 25,586 frames), unit PASS (42 figure cases), 18/18 negatives, ROM paths as recorded |
| 1.2b test copy .nxc | 9fff4df6 | default .nex 6738139b, Enhanced f2baee3d: the record build's banks plus 1.2's loading picture; each differs from 1.2 at 0x5C99 and 0x6807 only |

sb_rooms: 256 key reads fall before the end of a recorded frame (the game does less per frame in IGNORE than in the
UPDATE recording); both machines get the keyboard row as last recorded, counted, not failed (_Ports.extra).

## Hardware checklist
1. Menu (Z down, SPACE): PLAY GAME; the Knight walks (N, M) and the command window opens (SPACE).
2. Rooms 21-26 and 35: the flying things pass behind the Knight.
3. Characters and objects keep their colours; a window hides the figures under it.
4. Robin's hut and the tree (first rooms): the bricks, the door and the trunk keep their colours behind the Knight and
   Robin (1.2 turned the cells under them white / green in blocks).

## Lessons
- [kb lesson.address-map-matches-following-code: an address map matches code that follows, not code that was inserted] A return address taken from a window
  match landed 7 bytes late; check every "after the call" address is the call site + 3 in the new game.
- [deferred Open: reconsider when a maintainer extends lesson.address-map-matches-following-code (shared lesson files are outside this round)]
  An address map moves only the sites the source engine names: a write the new game adds is missed (Stormbringer
  sets PLAYER ATTRIBUTE at load and its snapshot holds UPDATE). For every flag a port holds, list all its writers and
  read its value in the snapshot.
- [deferred Open: reconsider when a maintainer adds a scenery-colour check to the release gate (shared docs)] A
  lockstep against the original copies whatever the original does to the scenery's colours, so 1.0-1.2 passed
  while the scenery took the figures' colours. Before release, look at a figure crossing differently coloured
  scenery, and where the game can paint cells, check that the cells under a figure keep the scenery's colour.
- [local: this engine's own check] The verifier fails when the patched machine reaches any of the game's four
  attribute painters; its negative control is 1.2's own data sites.

## Friction
- reuse: [local: Knight Tyme's engine relocated by address map; its loading-screen code came with Knight Tyme's checksum, found by the Codex review and replaced with Stormbringer's own]
- retries: [local: the review's recolour finding reproduced only with a normalised map (entries + palette): the engine's own map form is not what recolour.run reads]
- environment: [local: Stormbringer's reference files are not in the shared reference folder; staged from the scratchpad by MD5 for the rebuild check]
- hand-rolled: [none: the fixes use the engine's own functions and recolour.run as they are]
- scratch: [none: the recolour check ran inline; nothing added to tools/]
- reuse: [local: 1.2b reuses the option site the port already had and the 1.2 test copy's package (only two bytes per option move)]
- retries: [none: the cause showed in the first emulator run once the cells around the Knight were compared with the original's]
- environment: [local: OverSpec's nxc menu does not toggle the fix with its number key in a UI script; the original was run from its .z80]
- hand-rolled: [local: model pictures (ULA + sprite layer from the patched machine) and the 1.2b packaging live in the pilot run folder]
- scratch: [local: probes in pilot runs/stormbringer/clash-report/scripts (flag replay, attribute probes, renders); nothing added to tools/]

## Technique use
- detect.gameplay-screen-readers: helped: found the flying things' XOR (0xAE0A) as the one figure-pixel reader.
- detect.gameplay-screen-readers: no help: the 1.2b fault was game code writing attributes, not reading figure pixels;
  found by comparing the cells under the Knight in 1.2 and the original, then reading the references to 23705.

## Open
- 1.2b on the owner's KS3 (hardware checklist 4); then publish it in place of 1.1.
- The two deferred lessons above (shared lesson file, release gate).
- Flying things in rooms 21-26 and 35 stay on the ULA in the cells' colours (white XOR shapes over black in the
  pictures checked): a figure the design left as drawn; ask the owner if he wants them as sprites.

## Stage log
- 2026-11-29 owner's report on 1.2 (clash fix "doesn't work"): PLAYER ATTRIBUTE UPDATE left on found and held at
  IGNORE (1.2b), verifier and negative added, re-verified and stamped, test copy made; 1 user round.
