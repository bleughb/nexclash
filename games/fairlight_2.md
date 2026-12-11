# fairlight_2 (128K, isometric adventure, one colour a room; Fairlight II - A Trail of Darkness)

Engine `fairlight_2` (nexclash/fairlight_2.py, asm/fairlight_2_hooks.asm, docs/profiles/fairlight_2.json, record
docs/records/fairlight_2.json). The same author's engine as Fairlight 1 (games/fairlight.md), relocated: the design,
the hooks and the verifier follow it; what differs is below.

## Presentation

- `fairlight_2_part1.nex` (Plain): the original game (both parts are in the 128K release), its six paging writes sent
  to port 0x7FFD by alt ROM hooks (the game's OUT (FD),A at A = 0x10..0x14 is 1FFD on a Next), slowdown removed (the
  update every 2 frames at 28 MHz; the script and its beeper at 3.5 MHz).
- `fairlight_2_part1_sprites.nex` (Sprites, the build the .nxc gives): the same, and every object with a behaviour
  (record byte 14 not 0: the player, the creatures, the things that move or can be pushed) is shown as 4-bit hardware
  sprites in front of the unchanged screen, in the room's ink and paper; G and H together: the in-game menu (Infinite
  energy, No weight limit, No locked doors). No Original graphics choice (one-colour game, owner 2026-12-08).

## Snapshot and start (0b)
Part 1: 128K, 7FFD 0x10 (ROM 1, bank 0 at C000), PC 0xBF01 in RAM (the IM 2 handler's first instruction), IM 2 with
I = 0xBE (vector at 0xBEFF -> 0xBF01; the table is not uniform, so the bus byte matters on a Next), interrupts off, SP
0x6107, border 0. The handler pages with OUT (FD) (LD A,19 / OUT (253),A / CALL 0xC01D / LD A,(0xBFFF) / OUT (253),A): a
7FFD write in the ISR (lesson.7ffd-write-maps-rom-over-slot-1). Part 2's start snapshot is the same program (banks 1,
6, 7 equal; the rest differ in state: records, buffers, the composer's self-modified switches); one set of sites
serves both. Tail at 0x60A7 (part 1; checked safe).

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 94% of part 1's 472 s). GATE CHECK: one CALL site never reached,
0x7455 to 0x74EA, writes 72 x 8 pixels at the top left (the HUD's text): not a figure path.

## Observations (basis; scope: these recordings)
- observed: one composer (0x8E1E) draws every object, entered only from the region pass; the room build copies the
  back buffer (0xA100) to the screen (0x6A2F, block copy mode 1: 72 + 70 times, nothing else); writers in the play
  window (columns 2-29, rows 24-175) besides the composer: that copy, a row-24 line in each room build (0x7034, before
  the room's first composer run) and the end of part 1's picture (bank 4, 0xC0F0 / 0xC10A).
- observed: the play window is one attribute at every update (both recordings: 0x38, 0x30, 0x28, 0x20, 0x10).
- observed: the IM 2 handler never touches 0x8000-0x9FFF (probes/isr_mem.py, 4,000 frames).
- unknown: rooms never visited in the recordings.

## Facts

- Engine in bank 2 (0x8000-0xBFFF, both parts) and bank 5; part 1's script and graphics in bank 0, part 2's in bank 1
  (paged at 0xC000 by the script). The script interpreter is at 0x6CB1 (commands from 0xC0 up through the table at
  0x6C31; machine calls by command 0xD8, 0x70BF: the in-room loop 0x7BF2 is one; it returns to 0x70CB).
- In-room loop: 0x8915 keys -> the object loop (0x8A4E: LD HL,0x9D90, then 0x7CF4 for each record, 20 bytes apart,
  the player first) -> 0x8467 -> 0x8911. One pass = one update: 1 to 6+ frames (no frame lock; part 1: 230 at 1, 572
  at 2, 381 at 3).
- Object record (20 bytes): 0-11 the region (4/5 the graphic), 12 flags (low nibble 1: inactive), 14 the behaviour
  (low nibble: 8 the player, 6 / 7 / 9 creatures, ...; bit 7: the second behaviour in byte 18; bit 4: pushable),
  16 flags (bit 5: skip), 18 a door's key id (0 open, 0xFF never opens), 19 an item's id. The update copies 19 bytes
  to 0x7BD4 and dispatches on byte 14 (0x7D1A).
- Energy (0x7B85, at most 99): damage 0x7CDF / 0x7CE3 (10 or 1 off at 0x7CEA SUB E); instant deaths 0x85B0, 0x85E6
  (set 0); zero tested at 0x8A78.
- Weight: 0x806B-0x807D (the item's byte 16 - 0x10 plus the load in (IY+0x12) against (IY+0x13); too heavy: IY+7 =
  3). Doors: 0x833B-0x8361 (the door's byte 18 + 1 against the held item's byte 19; locked: IY+7 = 2).
- Paging: OUT (FD),A at 0xBF04, 0xBF0C (the IM 2 handler), 0xBF28, 0xBF59, 0xBF68, 0xBF9B (the tape loader, not run
  in the recordings); (0xBFFF) is the game's 7FFD copy. No other port 7FFD write in any bank; the script's own OUT
  command (0x725E) is not used in the recordings.
- Sound: the AY music in bank 3 (the handler's CALL 0xC01D); beeps through the ROM's BEEPER (0x67C8 CALL 0x03B6, the
  script's command 0xF9). ROM use (probes/rom_use.py, both recordings): 0013, 007C (one byte each), 03B6-03F7,
  22B0-22CA.
- The game reads R (0x7E9D, a creature's random turn).

## Original renderer

The composer is Fairlight 1's (0xE3E4) instruction for instruction, relocated: per row, per byte, screen =
(screen AND d8) OR (image combined with the background (the screen address + 0x6100) under d9 / da / db), tables
0xB900 / 0xBA00 / 0xBB00 / 0xBC00 indexed by C; the row's da / db pass when the JR at 0x8F36 (offset 0x8F37) is 0, the
last byte's at 0x8F84. New: it clips to the play window. Left (the JR at 0x8F48, offset 0 = on, 8 = off): the row's
first (0x7BC3) - 1 bytes are not written and L does not move for them (a countdown in 0x7BC4 reloaded each row); right
(the JR at 0x8F66, offset 0x0B = the last byte, 0 = the skip loop at 0x8F68): no last byte, C runs on (0x7BC2) - 1
more. The row ends at 0x8FA1 (POP HL / INC C / INC H) with C = the first index + n (+ the right clip's skips), D = the
last byte's keep mask.

## Design

As Fairlight 1's hardware-sprite rework (games/fairlight.md "Design"), owner 2026-12-08 ("Fairlight 1 to sprites like
La Abadia/WTSS; Enhanced colours pass on all these games later"; Fairlight II: "finish up fairlight 2"): an owner plane
(a bit a screen pixel, data page 38 at slot 4 while a hook runs) set where the composer writes an animate object's
pixels; once an update the marked 16 x 16 cells become 4-bit sprites (pool 64) showing exactly those pixels in the
room's ink and paper; the screen stays the original's. The row hook reads the composer's four switches before it
maps the data page (they are in slot 4) and models the clipping from them.

## Decisions

- Sprites for objects with a behaviour (as Fairlight 1, owner 2026-12-08): the region owner's byte 14 not 0 (the
  update's dispatch byte; Fairlight 1's is byte 16). Census over both recordings (probes/census.py): byte 14 = 0 owns
  153 region passes (items picked up or dropped); every kind that moves has it set (the player 8, creatures, the
  pushable 0x91C0 with 0x10).
- Pace (as Fairlight 1, owner 2026-11-30: slowdown removed): every update PACE_K = 2 frames at 28 MHz, the wait at the
  object loop's start with the commit; the script (room builds, messages, pictures) back at 3.5 MHz where a machine
  call returns (0x70CB), and the ROM's BEEPER at 3.5 MHz (0x67C8).
- Trainers (memory rule: always POKEs; no archive list could be read: World of Spectrum's and Spectrum Computing's
  pages refuse automated reads, the mirrors were down), at the places of Fairlight 1's three, found by their own
  instructions: Infinite energy 0x7CEA SUB E -> NOP (a hit takes no energy; the two instant deaths stay), No weight
  limit 0x807B JR C -> JR, No locked doors 0x835B JR Z -> JR (doors marked 0xFF, never opening, stay shut). Reports
  online say the Spectrum version cannot be finished without POKEs (a locked door): the door trainer is the one for it.
  Two of the three are in slot 4: the menu maps page 4 at slot 7 to switch them.
- The .nxc's base is the part 1 recording's start snapshot (as Fairlight 1). No release tape loads near it (17,386 to
  66,039 start bytes not on any tape: the recording starts after the game built its tables and buffers), and TOSEC's
  128K .z80 snapshots are 12,207 bytes away (screen and back buffer): for the owner (delivery).

## Hooks

| Site | Original bytes | Hook | Rejoins |
|---|---|---|---|
| 8FA1 | E1 0C 24 (POP HL / INC C / INC H, the row's end) | h_row | 8FA4 |
| 8A98 | 11 D4 7B (LD DE,7BD4: the region pass) | h_pass, flag | 8A9B |
| 6A2F (bank 5) | FD 70 7E (LD (IY+7E),B: the window block copy) | h_clear | 6A32 |
| 8A4E | 21 90 9D (LD HL,9D90: the object loop) | h_commit (sprites, menu, pace, 28 MHz); plain h_pace | 8A51 |
| BF02 / BF09 (IM 2 handler) | 3E 13 / 3A FF BF, D3 FD | h_pg6 (also the tick), h_pg7 | BF06 / BF0E |
| BF26 | 3E 13 D3 FD | h_pg3 | BF2A |
| BF54 | 3E 14 32 FF BF D3 FD (bank 4's pictures) | h_pg4 (every sprite hidden too) | BF5B |
| BF65 | 32 FF BF D3 FD | h_pg5 | BF6A |
| BF9B | D3 FD DD 21 00 40 (the tape loader) | h_pg8 | BFA1 |
| 70CB (bank 5) | DD E1 FD 21 00 C0 (back to the script) | h_slow (3.5 MHz) | 70D1 |
| 67C8 (bank 5) | CD B6 03 (CALL BEEPER) | h_snd (3.5 MHz) | 03B6 |

Both builds have the paging and speed rows (8A4E: h_pace in the plain build); the others are Sprites only. The patch
checks every site's bytes and 7FFD & 0x17 = 0x10. The alt ROM image: Sinclair's 48K ROM, the sprite code at
0x0400-0x079B (above the BEEPER), the hook entries at 0x386E.

## Recipe (.nxcr)

features(): the in-game menu; 59 graphics drawn for objects with a behaviour and 42 for furniture and items (or named
by the type tables, bank 5 0x7768-0x7A1D, and not drawn), each `nxcr.mono@1` (picture then mask) at its bank (0xC000
up: bank 0 for part 1, bank 1 for part 2); the 19 fill patterns (bank 5 0x6340); rooms, pictures, HUD and music
described, not mapped.

## Dependency investigation

Both recordings traced: screen writers by instruction and area (probes/writers.py, wtimes.py), the play window's
attribute at every update (winattr.py), the IM 2 handler's memory by slot (isr_mem.py), ROM use (rom_use.py), the
object records at every visit and region pass (census.py, owners.py), port writes (ports.py), the block copies and
picture calls (blockops.py). Result: one composer writes every object; only the room build's copy, its row-24 line and
the end-of-part picture write the window besides it; the handler never touches 0x8000-0x9FFF; nothing reads NR 0x7F,
the sprite registers or the hook area.

## Evidence and limitations

- Quick runs (2026-12-09, `auto --quick 3000` on both recordings): both builds PASSED, boot checks OK; part 1: 653
  commits, 860 animate region passes, at most 15 sprites; part 2: 886 commits, 1,262 animate passes, at most 15;
  unit tests clean, 21 negative controls caught.
- Limits: as Fairlight 1 (R off by one if an interrupt lands between `ld a,r` and `ld r,a`; the sprites follow the
  screen once an update). Not run on a Next.

## Patch plan (STANDARD 4-5)
- Chosen: owner plane + hardware sprites (patch.pixel-ownership, patch.xor-overlay-keep-ula), preserve R, restore
  speed, whole alt ROM image, IFF-safe reads (as Fairlight 1). Rejected: Layer 2 overlay (Fairlight 1's first
  engine: replaced by sprites, owner 2026-12-08). DDMA not needed (one commit an update through the sprite ports).

## Enhanced colours (test build, 2026-12-09; not stamped)
Owner, 2026-12-09: "do all four games ... with enhanced colours"; the .nxc option is "Enhanced colours" ON / OFF, OFF the
sprite build as released ("so the option should be enhanced colour on or off. original is off right?").
- Build: FairlightIIPatch(enhanced=True), asm/fairlight_2_enh_hooks.asm (the sprite build's source with the colour work
  added; the sprite and plain builds unchanged: MD5s 945d2e67 / 74b986f6 as before), profile fairlight_2_enh. Colours: the
  Fairlight series library export (~/nxc-intake/fairlight_series/out: palette.txt, 190 colours, entries 3-192; F2/*.png,
  101 graphics, 33,270 coloured pixels), read from $NXC_F2_PAINT (game art: never in the repo). auto makes the
  Enhanced build when it is set; outputs.json lists it as colour set "Enhanced" (the menu's line: Enhanced colours).
- Design: a colour table (24 pages, 40-63) of 8 colours a picture byte by address (0x8000-0x9FFF; 0xE000-0xFFFF with
  bank 0 or 1 at 0xC000); h_mirror at 0x7C82 (the mirror's entry: its pass loop re-enters 0x7C8F, so 0x7C8E cannot be
  a site) mirrors the table with the game's in-place turn (C' passes of (IX+3) rows; only the picture passes); crow (in
  h_row) puts each owned pixel's colour in a cell-major colour plane (6 pages, 64-69): pixel x of a row is source pixel
  x - s (s = 7 - (0x8F1A)); pat8 (the commit) uploads 8-bit patterns, an owned pixel its colour, 0 (transparent: the
  screen's own pixel, which the sprite build's 1 / 2 show the same) where it has none. The colour code runs in slot 1
  (0x2300-0x385F of the alt ROM image) and maps its pages at slot 0: the IM 2 handler never reads below 0x4000
  (probes/enh/rom_readers.py, both recordings: only 0x6597's PIXEL-ADD and 0x8354's one read of 0x0013, outside it).
- Not coloured: where two figures overlap, the region pass merges the other's mask and picture into da / db (the
  fixed pixels): 3.1% of owned pixels, 504 of 8,000 frames (probes/enh/f2_fixed.py); they show their original pixels.
- Verified (auto, exports/enhanced, PASSED): part 1 (23,645 frames, 16 chunks) and part 2 (46,487, 24 chunks) whole:
  every hook against the original, the owner plane, the colour table (172 / 293 turns), the colour plane and 3,100,561 /
  6,659,218 sprite pixels against the model (verify: the composer's IX and shift at each write; the table's bytes
  checked against the game's at every row); unit cases (random rows in every region, guard edges, commits with colours,
  12 mirror geometries each way) and negative controls (cput.neg_col, pat8.neg_pc, crev.neg_mirror besides the
  sprite build's). OverSpec (probes/enh/fl2_os_enh.py): the .nex and the .nxc with "Enhanced colours" on: four
  checkpoints of walking and turning, the sprites the owned pixels in their colours, the palette the painted one, two
  turns. The .nxc (47,817 bytes) gives 3a812f6a (OFF) and ba88f5e7 (ON) byte for byte.
- Found on the way: the first mirror site (0x7C8E) is re-entered by the game's loop (verify: "jump into a changed
  instruction"); the speed macro takes BC (h_mirror read the row width from the stack); a chunk can start inside a
  mirror (the verifier takes its table at the first update start).
- Speed (probes/enh/f2_budget.py, part 1, 6,000 frames; the game's own time as the original's frames / 8): game +
  hooks over 2 frames in 2.2% of updates (the sprite build 0.4%); hooks a median 0.61 frames an update (0.43).
  pat8 was 0.26 frames an update with a per-pixel ink fallback; transparent instead and whole-byte copies: 0.13.
- Test build: ~/Dev_Projects/nexclash/intake/fairlight_2/play_enhanced_TEST (README_TEST.txt). Open: hardware; the overlap colours;
  the stamp and the record (an Enhanced output) on the owner's word.

## Lessons
- [none: stage 0 gathered inputs and ran the survey; nothing reusable found yet]

## Friction
- reuse: [none: the survey and the recordings were enough so far]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- patch.scratch-redirect: no help: stage 0, no patch plan yet

## Lesson use
- lesson.7ffd-write-maps-rom-over-slot-1: helped: the handler's OUT (FD) rules out a hook page in slots 0-1 with interrupts on (it corrected Fairlight 1's plan too)

## Stage log

## Next session
Stage: 2 built 2026-12-09 (engine, quick runs PASS on both recordings, record written); next: stage 3, the full
verification `NEXCLASH_REFERENCE=$WORK/reference NEXCLASH_ROM_PATHS_CACHE=off selftest.py --game fairlight_2 --verify
--stamp`, then the pair, OverSpec, notes, kb, stage close. Work folder ~/nxc-intake/fairlight_2 (source env.sh);
worktree wt-fairlight_2, branch add-fairlight-2 (fairlight-sprites merged in).
