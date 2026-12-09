# Fairlight

Techniques: `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`, `patch.pixel-ownership`,
`patch.xor-overlay-keep-ula`, `patch.iff-safe-read`

The Edge, 1985, 128K version (fairlight128.rzx, a full playthrough to the end and the title). The input is the RZX's
own embedded snapshot (user decision 2026-11-29), staged as `fairlight.z80`. Hardware-sprite rework (owner,
2026-12-08: "hardware sprite as we'll do a enhanced colour run on all these games later"); the Layer 2 build before it
is in git history (main's games/fairlight.md).

## Presentation

Two builds from the same snapshot:
- `fairlight.nex` (Plain): the original game; its seven paging `OUT (FD),A` write the same value to 0x7FFD from alt
  ROM hooks (a Next crashes otherwise, see Facts); slowdown removed (pace hooks).
- `fairlight_sprites.nex` (Sprites, the build the .nxc gives): the same, and every object with a behaviour (record
  byte 16 not 0: the player, guards, monks, creatures, doors, things to push or carry) is shown as 4-bit hardware
  sprites in front of the unchanged screen, in the room's own ink and paper: the look as released (one attribute a
  room, so no clash to remove), ready for the colour pass. G and H together in play: the in-game menu (Options:
  Infinite energy, No weight limit, No locked doors). No Original graphics choice (one-colour game, owner 2026-12-08).
- The .nxcr maps where everything is (owner, 2026-12-08: "scenery will get colours so that needs to be an option in
  the nxcr"): see Recipe.

## Facts

- Snapshot: 128K, 7FFD = 0x10, PC = 0xC085, IM 1, DI; the game keeps data in the printer buffer
  (0x5B00), so the NEX must keep it (`keep_printer_buffer`).
- In play: IM 2, I = 0xB6; the ISR never writes below 0x4000.
- One attribute per room, at FF8E; the recording shows 8: 06, 08, 10, 30, 38, 48, 68, 78.
- Room clear: E5BA (`LD HL,5B00`, jumps to E5BD). Title copy: 7C39 / 7C3B in bank 5 (HL=C000,
  DE=4000, BC=1B00 from bank 4, called from F065).
- Paging: the game pages with `OUT (FD),A` at A = 0x14, 0x11, 0x10, 0x13 (7C18..7C4D in bank 5, and the IM 2
  handler at B709 / B710), so the ports are 0x10FD..0x14FD. A 128K Spectrum decodes them all as 7FFD. A Next
  (zxnext.vhd) decodes them as 1FFD when 1FFD decoding is on (A15..A12 = 0001), and as 7FFD only when 1FFD
  decoding is off and the timing is not +3 (A14 = 0). The first fix (NR 0x82 bit 3 cleared) played in JNext but
  crashed on ENTER on the owner's Next (2026-11-30), so the cause there is not proven (+3 timing is the likely one).
  Both builds now send every paging write to 0x7FFD (A14 = 1, decoded as 7FFD under every timing and 1FFD
  setting) with seven alt ROM hooks; the verify checks each hook writes the original's value to 0x7FFD, once.
- IM 2: I = 0xB6 and the handler is B701 from the vector at B6FF. A real Next puts 0xFF on the bus at the
  interrupt acknowledge (zxnext.vhd, unless a hardware IM 2 device answers). CSpect puts 0x00, so its vector is
  B600 (game data, 0x302D) and every build, the original too, runs off into the ROM at the first interrupt after
  ENTER. The CSpect checks wrote 01 B7 at B600 in the emulator's memory only; the builds do not change it.
- ROM use: 47 ROM PCs (0x028E..0x22CA) and reads of the font pages 0x3D..0x3F; nothing executes
  in 0x3800..0x3FFF, so the hook area is free.

## Original renderer

A region pass (0xECBD, from 0xF556 / 0xF77E / 0xF9E4 / 0xFE0E with HL = an object record) copies that record's first
12 bytes to the region (0xFFE4..), merges the owner and every object overlapping it into the tables (0xEE8D per object:
IX+2 width, IX+3 height, IX+4/5 the graphic, picture then mask), then 0xED44 sends the region to the composer. IX at
0xED44 is the overlap loop's last record, not the owner. The composer (E4A0 / E4D9) writes the screen a row at a time,
per byte `screen = (screen & d8) | ...` from the tables at D800 (keep), D900, DA00, DB00; the pass switches E487 (row
bytes) and E4BD (last byte) select the D900/DA00/DB00 terms (0 = on); E4AD = 0 adds a last byte at HL with keep mask D;
FFF3 is the bytes per row. At 0xE4DA the row start is on top of the stack; byte k is at `start+k`, table index
`(C-n+k)&255`. Owned pixels of a written byte: `w = ~d8; owned = w & (~d9 | (d9 & da & pass))`.
Rooms: a table of length-prefixed records at 0x68B0 (bank 5), room n the n-th (0xE55F): the room's attribute (to
0xFF8E: the whole play area's colour), then items to 0xE5: lines below 0xC0 (the walls), pen moves (0xC0, 0xCF, 0xD0,
0xD6), objects placed from the type tables (0xB734, 11 bytes an entry; 0xB9AA, 9 bytes; copied from 0xD2F0 at
start-up), and 0xE6 + k flood-fills with pattern k (26 of 8 x 32 at 0xE0A4).

## Design

- Owner plane: a bit for every screen pixel in DATA_PAGE (38, bank 19) at 0x8000, mapped at slot 4 while a hook runs,
  interrupts on: the IM 2 handler never touches 0x8000-0x9FFF (probes/isr_mem.py), and its OUT (FD) maps the ROM back
  over slots 0-1 (lesson.7ffd-write-maps-rom-over-slot-1), so all hook code is in alt ROM image 1: the entries at
  0x386E-0x3D00, the sprite code at 0x0300 (the game runs or reads ROM only at 000C, 0013, 028E-02B2, 22B0-22CA and the
  font rows: probes/rom_use.py). h_pg6 (in the handler) counts the frame tick in the data page and puts page 4 back
  only when V_MAPPED is 0; dmap / dunmap set and clear V_MAPPED around the mapping with interrupts off.
- h_pass (0xECBD): the animate flag (NR 0x7F) = the region owner's byte 16 != 0; the HUD's composer calls clear it.
  h_row (0xE4DA): the row's written pixels become 1 in the plane where owned and the flag is on, else 0; its 16 x 16
  cells are marked. h_commit (0xFF29, after the update): each marked cell with owner bits gets a sprite from a pool of
  64 (pattern: 2 where the screen pixel is ink, 1 paper, 0 elsewhere), a cell without gives it back; patterns go into
  sprites not on show, then one run of attribute writes; sprite palette 1 / 2 = the room's paper / ink. The room
  clear (0xE5BA) and the title copy (0x7C3B) hide every sprite and clear the plane. Then the G+H chord.
- In-game menu (asm/pause): on G+H at h_commit, interrupts off, the menu page (39) in slot 4 with its own stack, the
  runtime (it keeps slots 2 and 6, hides the sprites), the AY's three volumes off and back, 0xBEF0 (game data) kept;
  Options flips the three trainer bytes (bank 0, slot 7). Pictures written by the engine (nexclash/pausemenu.py).
- Pace (owner, 2026-11-30: slowdown removed): every figure moves 2 units an update, so h_pace (0xFF26) waits until
  PACE_K = 2 frames have passed since the last update (HALT between checks, at most 8; no wait with interrupts off) and
  runs the update at 28 MHz; h_snd (0xC049, the beeper engine) sets 3.5 MHz so sound keeps its pitch.
- R: RENTRY / RLEAVE k = o - m - 6 (h_row -8; h_clear, h_title, h_pass, h_commit -7; HUD -6; paging -11; h_pace -9).

## Decisions

- Sprites for objects with a behaviour only (owner, 2026-12-08): the composer draws furniture, doors and items too, and
  all of it as sprites would take 90-124 cells. The flag is the region owner's: an object overlapping a moving one's
  region (a table it passes) has its pixels there owned until a region without a behaviour redraws them; in this
  one-colour build that looks the same, and the colour pass decides per object (0xEE8D knows each).
- Trainers: the archive POKEs of the 128K release (Super Collection, `Fairlight - A Prelude - 128K.pok`), each byte
  checked and seen running in the recording (probes/poke_reach.py): Infinite energy 0xF1C5 0x10->0x00 (the hit test
  reads IX+0 for IX+16), No weight limit 0xF54D 0xFF->0x18, No locked doors 0xF7F6 0x78->0x18. Dropped: Blindfold
  baddies (0xF2F7 never runs as code in this release) and See rooms draw (a display change).
- DMA / DDMA: one commit an update through the sprite ports (patterns 128 bytes a cell); no bulk copy to offload.
- Pace: fixed 2 frames an update (the quiet rooms' pace); the one game-visible timing read is LD A,R at F3DE (random).

## Hooks

| Site | Original bytes | Hook | Rejoins |
|---|---|---|---|
| E4DA | E1 0C 24 (POP HL / INC C / INC H, the row's end) | h_row | E4DD |
| ECBD | 11 E4 FF (LD DE,FFE4: a region pass) | h_pass, flag | ECC0 |
| ECA0 / EC3F / EC72 | CD E4 E3 / CD F3 E3 / C3 F3 E3 (HUD) | h_hud / h_hud3, flag 0 | E3E4 / E3F3 |
| E5BA | 21 00 5B (the room clear) | h_clear | E5BD |
| 7C3B (bank 5) | 21 00 C0 (the title copy) | h_title | 7C3E |
| FF29 | 21 90 BC (after the update) | h_commit, menu | FF2C |
| 7C18 / 7C21 / 7C2F (bank 5) | 32 33 B7 D3 FD | h_pg1..3 | 7C1D / 7C26 / 7C34 |
| 7C46 / 7C4D (bank 5) | 3E 13 / 3E 10, D3 FD | h_pg4, h_pg5 | 7C4A / 7C51 |
| B709 / B710 (IM 2 handler) | 3E 13 / 3A 33 B7, D3 FD | h_pg6 (also the tick), h_pg7 | B70D / B715 |
| FF26 | CD 38 E0 (CALL E038, one update) | h_pace | E038, returning to FF29 |
| C049 (beeper entry) | 21 1D C0 | h_snd | C04C |

Both builds have the paging and pace rows; the others are Sprites only. The patch checks every site's bytes and
7FFD & 0x17 = 0x10.

## Recipe (.nxcr)

- 91 graphics (every one the object pass draws over the recording, probes/graphics.py; the type tables point at no
  other; picture then mask, 1 bit a pixel): 75 drawn for objects with a behaviour, 16 fixed furniture. The first 19 are
  mapped at 0xA924 in bank 2, where the start image holds them (0xC48C copies 0x686 bytes to 0x5B00 at start-up).
  Every one decoded and looked at (a sheet of all 91, picture beside mask, from the recipe's own spans).
- The 26 fill patterns (floors and wall faces), 8 x 32 each, bank 0 0x20A4.
- Described with exact places, no codec yet: the room table (91 rooms, bank 5 0x28B0; each room's colour its record's
  third byte: the recording's 47 rooms, numbers 1-69, each coloured as its record says), the title picture (bank 4,
  offset 0; not the loading picture), the HUD (ROM font, the carried item's graphic), the music (bank 3 0x0000-0x0996).
- The loading picture, from the player's tape. Tapes accepted (probes/tapes.py): the 128K `.Tap` and the 128K `[a]` /
  `[h]` `.tzx` (two releases, each under two names); 1,423 start-state bytes are not on them (TAPE_RESIDUAL 0x800).

## Pacing measurement

Recording (whole RZX, SkoolKit): updates take 1 to 20+ frames, mean 3.58; quiet rooms 2; 144 room changes
with a mean of 88 frames of black (49-150). Every figure moves 2 units an update.

JNext 1.4.26 (plain builds, same keys: ENTER at frame 1000, then P, O, A held for 1,500 frames each; the original
is the build before the pace hooks; the colour build was not timed):

| | start room, P held | start room, O held | next room, A held | the one room change |
|---|---|---|---|---|
| original | 4.39 frames an update | 4.55 | 2.22 (1-5) | 60 frames |
| paced | 2.00 (all 555) | 2.00 (all 750) | 2.01 (745 of 746 at 2) | 10 frames |

Beeper: port 0xFE writes 48 / 52 T apart (3.5 MHz T) in both builds; sound keeps its pitch. Not measured on
hardware. The figure hooks run at 28 MHz (speed latched and restored), so the added time per row is small. Coverage: none native; the software
replay counts hook calls only (1,630,453 over the recording; 716 million hook instructions).

## Dependency investigation

Coverage: the whole recording traced for screen writers, ROM reads, the ISR's memory use and PCs in 0x3800..0x3FFF.
Result: one composer writes every object; the ULA picture is left to the original; the handler never touches
0x8000-0x9FFF; nothing reads NR 0x7F, the sprite registers or the hook areas.

## Evidence and limitations

- Quick runs (2,000 frames): 0 failures, 388 commits, 298,889 sprite pixels compared, at most 27 sprites on show.
  Full verification: see Next session (pending at the time of writing).
- Unit tests: 300 random rows (plane, marks, R at every refresh phase), 21 commits (1 to 90 cells: a full pool and past
  NPEND), 21 room clears, ABI on replay states, 70 paging and 20 pace cases, 4 menu cases (three trainers on and off,
  registers, RAM, MMU, display registers and sprites put back); 14 negative controls caught.
- OverSpec 0.8.20261207, headless (probes/fl_os_check.py, 2026-12-08): played into the first room; at four commits the
  sprites OverSpec shows equal the pixels its own owner plane and screen ask for (1,250-1,415 pixels, 20-26 sprites,
  0 differ), palette the room's; the G+H menu: Home byte for byte, Options, the three trainers on, off, on, every
  NextREG, 0xBEF0 and the sprite palette back after ENTER, play on with the trainers.
- Boot check: both builds, with and without NEXLOAD, reach the game's state.
- Limits: R can be off by one on hardware if an interrupt lands between `ld a,r` and `ld r,a`. The sprites follow the
  screen at each update's end: a moving figure's sprite trails the drawing by under one update. Not run on a Next.

## Lessons

- [kb lesson.clash-by-layer-and-no-clash: Fairlight has one attribute per room] Check FF8E-style room attributes first: there is no clash to remove. Observed over the whole recording.
- [kb lesson.nexload-printer-buffer: Fairlight keeps data at 0x5B00] The boot check failed on 0x5B00 after NEXLOAD until the build kept the printer buffer. Demonstrated by the boot check.
- [kb lesson.model-skips-boot-stub: the boot stub runs the game's entry PC itself] The boot check stopped in the stub at 0xC085; bisect the boot limit to the tail step and require more steps. Demonstrated.
- [local: the composer's row start is on top of the stack at E4DA] A fixture that pushed the return address first read the wrong row start; the hook reads it at SP+22 after its own pushes. Demonstrated by the unit tests.
- [tool nextboot.boot] A game PC inside the loader stub's range: the shared automap and NEXLOAD boot checks stopped at 0xC085 inside the stub (bank 10 at C000), so both builds failed; `boot(after=)` now counts the stop only after the start-up tail. Demonstrated; canary passes.
- [local: a 128K game that pages through port xxFD with A15..A12 = 0001 and A14 = 0 is not 7FFD on a Next] Clearing
  NR 0x82 bit 3 fixed it in JNext but not on the owner's Next (crash on ENTER), since 7FFD with A14 = 0 also needs
  non-+3 timing. Send the value to 0x7FFD from a hook instead of relying on port decoding. Demonstrated in JNext
  and CSpect; hardware pending.
- [local: CSpect's IM 2 vector byte is 0x00, a real Next's 0xFF] An IM 2 game whose table is not a full 257-byte
  table crashes in CSpect at the first interrupt; read the vector word at I*256 before blaming a patch.
  Demonstrated by single-stepping in CSpect.
- [local: an interrupt can land inside a hook] The verify runs hooks whole; a hook that remaps a slot the game's
  IM 2 handler uses must hold interrupts off and put IFF back. Found in CSpect (slot 4 left on a Layer 2 page).
- [local: SkoolKit's LD A,I reads P/V = 0 when an interrupt is accepted at its end] A hook that saves IFF with
  one LD A,I came back with interrupts off at frame 925 of the quick verify. Read it twice (`ld a,i / jp pe,.on /
  ld a,i`): a false 1 never happens, and after a false 0 the interrupt is taken before the second read. The
  hook simulation sets `int_active = 0`, as no interrupt is accepted inside a hook run. Demonstrated by the verify.
- [local: at 28 MHz a wait loop that holds interrupts off for part of each poll misses interrupts] h_pace's first
  wait polled TICK with DI around the slot 4 read; JNext showed 3-4 frames an update instead of 2. HALT between
  checks instead. Demonstrated in JNext.
- [local: measure pace as frames per update from the recording] Every figure moves 2 units an update, so
  "the same character speed" means a fixed number of frames an update; the quiet rooms set it (2).
  Observed over the whole recording.
- [kb lesson.rzx-own-start-snapshot: the RZX's embedded snapshot is the input] The user chose it; it starts in play, so the recording's first frame is the first verified frame.

- [local: Fairlight's composer] It draws everything in a room: all its owned pixels as sprites would take 90-124 cells
  of 16 x 16 at the start, so only objects with a behaviour become sprites. Measured with probes/cells.py.
- [kb lesson.model-shares-the-hooks-source] The animate flag from IX at 0xED44 passed the replay: hook and model both
  read the overlap loop's last record, not the region's owner. In OverSpec the sprites stayed empty in play. The flag now
  comes from 0xECBD's HL (the owner), checked over 20,000 frames (probes/regions.py). Demonstrated in OverSpec.
- [doc docs/NXC_PATCHES.md §7. Delivery checklist] An archive POKE can match a byte by chance: Blindfold baddies'
  0xF2F7 holds the expected byte but never runs as code in this release. Check each POKE runs in the recording.
- [doc docs/NXC_PATCHES.md §7. Delivery checklist] Map a graphic where the start image holds it: 19 of Fairlight's
  are copied to 0x5B00 at start-up and are noise there in the snapshot. Look at the sheet from the recipe's spans.
- [local: alt ROM code cannot modify itself] The first pattern loop patched its own ADD operand; in the alt ROM the
  write is lost. Caught reading the source; the verifier's View fails any write below 0x4000.

## Technique use

- patch.preserve-r: used (RENTRY / RLEAVE with per-hook k, checked by the ABI tests and negative controls).
- patch.restore-speed: used (hlib_speed stack forms in h_row, h_clear, h_title).
- patch.whole-altrom-image: used (both halves: the sprite code at 0x0300, the entries at 0x386E).
- patch.pixel-ownership: used (the owner plane, set by the region owner's flag).
- patch.xor-overlay-keep-ula: used (the screen keeps every write; the sprites show the owned pixels in front).
- patch.iff-safe-read: used (dmap / dunmap, h_pace and the menu read IFF twice before DI).

## Lesson use
- lesson.7ffd-write-maps-rom-over-slot-1: helped: the memory plan (all hook code in the alt ROM, data in slot 4).

## Friction

- environment: [local: OverSpec's debugger keeps the machine after a breakpoint] Keys and runs are refused until
  continue, step or detach; the check script detaches after each commit read.
- environment: [local: OverSpec's sprite_patterns reads at most 4,096 bytes] The 16K is read in four parts.
- reuse: [local: the tape check stays a probe until a second game needs it] probes/tapes.py (which release dumps a
  .nxc accepts, with the measured residual) is what every NXC delivery does by hand; BRIEFING has no room for an item.
- retries: [local: the region-owner fix] One build round: the flag read at 0xED44 passed every software check and
  failed in OverSpec; fixed (0xECBD), the quick runs and the OverSpec check repeated.
- hand-rolled: [local: the OverSpec check drives OverSpec over MCP with ~/nxc-intake/tools/mcp_steps.py] The step
  driver is outside the repository (intake log: ship it); probes/fl_os_check.py is built on it.
- scratch: [none: the probes stay in ~/nxc-intake/fairlight/probes] graphics, regions, rooms, typetab, poke_reach,
  tapes, fl_os_check: Fairlight-specific or a backlog item above.

## Stage log

2026-11-29: intake from the RZX's own snapshot, composer survey, hooks, verifier, unit tests, boot checks, record, stamp.
2026-11-30: slowdown removed (pace hooks); paging hooks writing 0x7FFD after the Next crashed; re-verify, re-stamp.
2026-12-08: hardware-sprite rework (stage 1 design, stage 2 build): owner plane, sprite commit, region-owner flag,
G+H menu with three trainers, .nxc packaging (trainers, two tapes, INF1 tested), recipe (91 graphics, fills, rooms),
OverSpec check.

## Next session
Stage: 1 done 2026-12-08 for the hardware-sprite rework (section "Hardware-sprite rework": the owner's decision, the
measurements, the design); stage 2 (build) next. Work folder ~/nxc-intake/fairlight (source env.sh): media/fairlight.z80
and media/fairlight128.rzx (the reference pair, MD5s as the record), media/late70k.rzx (frames 70,000 on), media/tapes/
(every release dump), probes/cells.py, objects.py, movers.py, anim_cells.py (the measurements). Worktree wt-fairlight,
branch fairlight-sprites (Dean's main 9b2cfe67 + branch intake-kit: nexclash/chunkverify.py, the NXC checklist in
docs/NXC_PATCHES.md section 7). The earlier builds' plan is in git history (main's games/fairlight.md).
Build plan, each step checked before the next:
1. Memory (measured, probes/isr_mem.py over the whole recording: 92,069 interrupts): the IM 2 handler and the music it
   CALLs (bank 3 at 0xC000) touch 0x6000-0x7FFF, 0xA000-0xBFFF and 0xC000-0xDFFF, 0x4000-0x5FFF 90 times, and never
   0x0000-0x3FFF, 0x8000-0x9FFF or 0xE000-0xFFFF. Its OUT (FD) (a 7FFD write) maps the ROM back over slots 0-1 and the
   bank over 6-7 (lesson.7ffd-write-maps-rom-over-slot-1), so: hook code in the alt ROM image 1 (the game keeps ROM 1;
   probes/rom_use.py over the whole recording: it runs or reads 133 ROM bytes, 000C, 0013, 028E-02B2, 22B0-22CA and
   font rows in 3D00-3F15; free: 0014-028D, 02B3-22AF (8,189 bytes) and 22CB-3CFF (6,709)), and the data (owner plane, sprite tables, variables) in a Next page at slot 4 (0x8000) while a hook
   runs, interrupts left on (MMU4 is not touched by a 7FFD write, nor 0x8000-0x9FFF by the handler).
   One catch: the handler runs a hook of ours, h_pg6 (the frame tick), which maps slot 4 itself and restores page 4.
   So TICK moves into the data page beside a flag V_MAPPED: a main-line hook maps the page then sets the flag, and
   clears it then maps page 4 back, each pair with interrupts off (a few instructions); h_pg6 maps the data page,
   counts, and puts page 4 back only when V_MAPPED is 0. The verifier checks at every hook instruction run with
   interrupts on that MMU4 is the data page exactly when V_MAPPED is 1.
2. h_obj (ED44): the flag = (IX+16) != 0; the HUD hooks clear it. h_row (E4DA): the owner plane and the row's cells
   (fairlight.model_write's owned rule), in place of the Layer 2 mirror.
3. At the update's end in h_pace (after E038 returns): commit the marked cells as 4-bit sprites (palette 1 paper, 2 ink
   from FF8E), a pool of 64; the room clear (E5BA) and the title copy (7C3B) hide all and clear the plane. La Abadia del
   Crimen's cell / pattern / commit / show / hide (bleughb/nexclash #496) is the model: put the shared part in an
   asm/lib include rather than copying it.
4. Verifier: the Runner's Layer 2 model becomes the owner plane and the sprite layer (compared at every commit with the
   pixels the plane and the screen give), chunked with nexclash/chunkverify.py; unit cases (pool full, cells at the
   edges), negatives.
5. The checklist: G+H in-game menu (asm/pause) at the update's end, archive POKEs as trainers (find a .pok), the release
   tapes (nxc.add_target), INF1 tested, a recipe mapping the figures, the scenery and object graphics with their masks,
   the room layouts and each room's colour (owner: the scenery gets colours later from the .nxcr), all decoded and
   looked at. Outputs: the plain build and the sprite build (no Layer 2 build, no Original graphics choice).
