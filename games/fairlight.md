# Fairlight

Techniques: `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`

The Edge, 1985, 128K version (fairlight128.rzx, a full playthrough to the end and the title).
Software gates pass and both builds play in CSpect and JNext; no hardware result is claimed (the earlier NR 0x82
builds crashed on the owner's Next, see Facts). The input is the RZX's own embedded snapshot
(user decision 2026-11-29), staged as `fairlight.z80`.

## Presentation

Two builds from the same snapshot:
- `fairlight.nex` (Plain): the original game; only its seven paging `OUT (FD),A` are hooked (alt ROM) to write
  the same value to port 0x7FFD, without which the game crashes on a Next (see Facts).
- `fairlight_colour.nex` (Colour): the room is drawn exactly as the original (the room's one ink on its
  paper, ULA untouched), and every figure, object and piece of furniture the game composes is
  repainted in a body colour on a Layer 2 overlay above the ULA. The body colour is the first of
  white, cyan, yellow whose ULA colour is neither the room's ink nor its paper, so a yellow room
  has white figures and a white room cyan ones. Everything else on Layer 2 is transparent, so the
  ULA (room walls, floor, HUD) shows through. There is no attribute clash in either build: the
  original has none either (one attribute for the whole room, FF8E).

The overlay is on only for the object pass (the composer entered from ED44); the HUD's calls into
the same composer turn it off, so the HUD stays the original's. Layer 2 is cleared with zxnDMA on every room clear and on the title copy.

## Hardware-sprite rework (owner, 2026-12-08)

The owner: "hardware sprite as we'll do a enhanced colour run on all these games later". The build becomes hardware
sprites only (no Layer 2 overlay, no Original graphics choice: a one-colour game), with the NXC checklist
(docs/NXC_PATCHES.md section 7): G+H in-game menu, trainers, release tapes, INF1 tested, a recipe.
- Measured (probes/cells.py in the work folder, the composer's owned rule): the composer draws everything, furniture,
  doors and items as well as the characters. 16 x 16 cells holding owned pixels: 90-124 at the start (frames 0-20,000;
  peak 124), 60-88 later (frames 70,000-90,000). All of it as sprites would take nearly all 128, so only the moving
  characters become sprites; furniture, doors and items stay on the ULA as the original draws them.
- Where the object is known: the object pass (ED44 -> the composer E3E4) runs with IX = the object's record; EE8D
  reads IX+2..IX+5 (size, graphic pointer), EE78 compares IX+6..IX+8 (position); ED47 tests IX+12's low nibble.
- Object records: 20-byte slots from BC90 (BC90 the player's), refilled for each room. Over the whole recording (186
  rooms; probes/movers.py) every object that moved in a room has byte 16 != 0 (its behaviour), and no object with
  byte 16 = 0 ever moved: 135 room-slots moved (all b16), 179 stayed with b16 (creatures standing), 556 stayed with b16 = 0.
- Sprite budget with only b16 objects' owned pixels (probes/anim_cells.py, the whole recording): peak 37 cells of
  16 x 16, usually under 15 (0-4: 653 samples, 5-9: 342, 10-14: 89, 15-19: 58, 20-34: 111, 35-37: 2).
- Design: at the object pass (ED44, IX = the record) a flag = (IX+16) != 0; the HUD's calls (ECA0, EC3F, EC72) clear it.
  The row hook (E4DA) keeps an owner plane (a bit a screen pixel, in a Next page): owned pixels of a flagged object set
  their bits, every other written pixel clears it, and the row's 16 x 16 cells are marked. At the update's end (FF26's
  CALL E038 returns) the marked cells are committed: a cell with owner bits gets a sprite whose 4-bit pattern is ink
  where the screen bit is set and paper where clear (owned pixels only, the rest transparent), new patterns into
  sprites not on show, then one run of attribute writes; a cell with none gives its sprite back. Sprite palette
  entries 1 and 2 follow the room's attribute (FF8E). The room clear (E5BA) and the title copy (7C3B) hide every
  sprite and clear the plane. The screen stays the original's; the sprites show the same pixels in front (the look as
  released until the colour pass).
- Owner, 2026-12-08: "scenery will get colours so that needs to be an option in the nxcr": the recipe maps every scenery and
  object graphic with its mask, the room layouts and where each room's colour (FF8E) comes from, so a colour option can be
  built from the .nxcr alone. Defaults kept (not contradicted): characters as sprites; furniture, doors, items and HUD as drawn.
- Inputs: ~/nxc-intake/fairlight (media/fairlight128.rzx = the reference recording, 102,512 frames; media/tapes: every
  release dump from the Super Collection and the TOSEC database); worktree wt-fairlight, branch fairlight-sprites (Dean's
  main 9b2cfe67 + the intake-kit branch, for nexclash/chunkverify.py).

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

One composer (E4A0 / E4D9) writes every figure into the screen a row at a time, per byte:
`screen = (screen & d8) | ...` from four tables at D800 (keep mask), D900, DA00, DB00. The pass
switches E487 (row bytes) and E4BD (last byte) select the D900/DA00/DB00 terms (0 = on). E4AD = 0
adds a last byte at HL with keep mask D; FFF3 is the bytes per row. At 0xE4DA the row start is on
top of the stack; row byte k is at `start+k` with table index `(C-n+k)&255`.

Owned pixels of a written byte: `w = ~d8; owned = w & (~d9 | (d9 & da & pass))`. Owned paper
pixels (`owned & ~V`, V the new screen byte) are the figure's body: they get the body colour on
Layer 2. Every other written pixel becomes transparent (E3), so a figure moving away leaves
nothing behind.

## Design

- Setup (0xD000, the converter's setup_call, Colour only): Layer 2 as below.
- Paging hooks h_pg1..h_pg7 (both builds; the plain build's patch is `FairlightPatch(paging_only=True)`, only
  these sites): the original's `LD` (A or (0xB733)), then `OUT (C),A` with BC = 0x7FFD, then the original's
  next instruction; R by RLEAVE -11.
- Hooks (alt ROM 0x386E..0x3D00, body table at 0x3C00, setup at 0xD000):
  - h_row at the composer row's end (site E4DA) mirrors the row onto Layer 2, 8 pixels per screen byte,
    through the 0x123B write-over window, then rejoins the original at E4DD with every register,
    R, and the stack as the original.
  - h_clear (E5BA) and h_title (7C3B) clear the six Layer 2 pages with zxnDMA through slot 4 with
    interrupts held off (IFF put back from `LD A,I`), so the IM 2 handler never sees a Layer 2 page there.
  - h_obj / h_hud / h_hud3 set the mode (NR 0x7F) on for the object pass, off for the HUD's calls.
- R: RENTRY / RLEAVE k with k = o - m - 6 (original M1s from site to target minus hook M1s after
  RLEAVE): h_row -8, h_clear and h_title -7, mode hooks -6. Speed is latched and restored with the
  hlib_speed stack forms.
- Pace hooks (both builds; owner's choice 2026-11-30: slowdown removed, characters at their walking speed):
  every figure moves 2 units an update, so character speed is updates a second. The original takes 2 frames an
  update in quiet rooms and up to 20+ in busy ones (mean 3.58 over the recording). h_pg6 (in the IM 2 handler)
  counts frames in a tick byte on page 38 (bank 19, unused by the game), saturating at 255. h_pace at FF26
  (`CALL E038`, once an update) waits until 2 frames have passed since the last update, zeroes the count and
  runs the update at 28 MHz. It HALTs between checks (at most 8); with interrupts off at the site it does not
  wait. h_snd at C049 (the beeper engine's only entry) sets 3.5 MHz, so sound keeps its pitch; the next
  update sets 28 MHz again. The room build and screen copy run inside the update at 28 MHz, which is what
  shortens the black time between rooms.
- Layer 2: 256x192, bank 16 (pages 32..37), transparency E3, on top of the ULA (NR 0x15 = 0).
- Body table: 256 entries, `body(attr) ^ TRANS`, filled by the patch at build time.

## Decisions

- No clash removal is needed (the original has none); the gain is colour figures that stay clash
  free (`lesson.clash-by-layer-and-no-clash`).
- DMA / DDMA: the row mirror is per-pixel compositing (owned vs not), so DMA does not apply there.
  The clears are constant fills: plain zxnDMA, one program per 8K page. DDMA is not needed.
- Pace: fixed 2 frames an update (the quiet rooms' measured pace), not the original's variable pace and not
  uncapped turbo; the one game-visible timing read is LD A,R at F3DE (random), which counts instructions and
  so does not change with CPU speed.
- One body colour per room; per-object colours are a follow-up (a hook at 0xEE8D, where the object
  id is known).

## Hooks

| Site | Original bytes | Hook | Rejoins |
|---|---|---|---|
| E4DA | E1 0C 24 (POP HL / INC C / INC H, the row's end) | h_row | E4DD |
| E5BA | 21 00 5B (the room clear) | h_clear | E5BD |
| 7C3B (bank 5) | 21 00 C0 (the title copy) | h_title | 7C3E |
| ED44 | C3 E4 E3 (the object pass) | h_obj, mode on | E3E4 |
| ECA0 | CD E4 E3 (HUD item box) | h_hud, mode off | E3E4 |
| EC3F / EC72 | CD / C3 F3 E3 (HUD text / icons) | h_hud3, mode off | E3F3 |
| 7C18 / 7C21 / 7C2F (bank 5) | 32 33 B7 D3 FD (LD (B733),A / OUT (FD),A) | h_pg1..3 | 7C1D / 7C26 / 7C34 |
| 7C46 / 7C4D (bank 5) | 3E 13 / 3E 10, D3 FD | h_pg4, h_pg5 | 7C4A / 7C51 |
| B709 / B710 (bank 2, IM 2 handler) | 3E 13 / 3A 33 B7, D3 FD | h_pg6 (also the frame tick), h_pg7 | B70D / B715 |
| FF26 (main loop) | CD 38 E0 (CALL E038, one update) | h_pace | E038, returning to FF29 |
| C049 (bank 0, beeper engine entry) | 21 1D C0 (LD HL,C01D) | h_snd | C04C |

Both builds have the paging and pace rows; the others are Colour only. The bytes a site replaces after its JP are 0x00
(never run: the verify fails a jump into them).

The patch checks the site bytes (profile signature) and requires 7FFD & 0x17 = 0x10.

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

Coverage: the whole recording (102,513 frames) traced for writers to the screen, ROM reads, the
ISR's writes and all PCs in 0x3800..0x3FFF. Result: one composer writes the figures; the ULA
picture is left to the original; nothing reads Layer 2, NR 0x7F or the alt ROM hook area.

## Evidence and limitations

- Verify (`fairlight.verify`, the whole recording, 102,512 frames, 6 minutes): 1,815,316 hooks (184,863 paging), 0 failures,
  80 billion Layer 2 bytes compared, 8 room attributes. Method: at every hook the patched run must equal the
  original in every register including R, every RAM write (scratch bytes below SP allowed and
  counted), MMU slot 4, port 0x123B, speed and I/O; the whole 48K Layer 2 must equal a model built
  from the original's own writes after every hook.
- Unit tests: body table; 400 random rows against the model; ABI at 4 speeds x IFF x 8 R values on
  collected states (1,792 cases) and 70 paging cases, plus paging port and paging R controls; negative controls (pass switch ignored on pass-off rows; RLEAVE -8 -> -7) are
  both caught.
- Paging: every paging hook writes the original's value to 0x7FFD once and nothing else (verify and 70 unit
  cases); negative controls with the port 0x13FD and with RLEAVE -10 are caught.
- Boot check: both builds, with and without NEXLOAD, reach the game's state.
- Real Next (owner, 2026-11-30): the NR 0x82 builds crashed on ENTER. CSpect (MCP debugger): the crash there is
  its IM 2 bus byte (Facts); single-stepping showed the first interrupt after ENTER jumping to 0x302D. With B600
  patched in emulator memory both current builds play past ENTER through the intro into the first room; Colour
  white figures, no trail. The same check found h_title / h_clear running the DMA clear with interrupts on and
  slot 4 on a Layer 2 page; they now hold interrupts off there. JNext (headless, 2026-11-30): both current builds
  play through the intro into the first room.
- Limits: R can be off by one on hardware if an interrupt lands between `ld a,r` and `ld r,a`
  (the hooks run with interrupts as the original). The verify runs each hook whole, so it cannot see an
  interrupt inside a hook; the DMA clear is the one place that mattered (slot 4) and is now closed. These builds
  are untested on hardware; the emulators covered the intro and one room only.

## Lessons

- [kb lesson.clash-by-layer-and-no-clash: Fairlight has one attribute per room] Check FF8E-style room attributes first: there is no clash to remove, so the work is colour on a layer above an untouched ULA. Observed over the whole recording.
- [kb lesson.nexload-printer-buffer: Fairlight keeps data at 0x5B00] The boot check failed on 0x5B00 after NEXLOAD until the build kept the printer buffer. Demonstrated by the boot check.
- [kb lesson.negative-control-must-reach-path: the pass switch matters only on pass-off rows] A broken mirror (`AND E'` read as `AND A`) passed a control built from pass-on rows; the control now selects rows with E487 != 0. Demonstrated.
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

- [local: Fairlight's composer] The composer draws everything in a room (furniture, doors, items and characters): all its
  owned pixels as sprites would take 90-124 cells of 16 x 16 at the start, so only objects with record byte 16 != 0 (the
  animate ones: peak 37 cells over the recording) become sprites. Measured with probes/cells.py and anim_cells.py.

## Technique use

- patch.preserve-r: used (RENTRY / RLEAVE with per-hook k, checked by the ABI tests and a negative control).
- patch.restore-speed: used (hlib_speed stack forms in h_row, h_clear, h_title).
- patch.whole-altrom-image: used (the default fill; nothing executes in the hook area in the recording).

## Lesson use
- [none: the rework's stage 1 measured the game directly; no shared lesson read yet]

## Friction

- reuse: [local: the row mirror is specific to this composer's four-table format] The Runner / Model / View verifier pattern was adapted from existing engines; nothing new was general enough to share.
- retries: [local: the SkoolKit state's SP2 register must be 0 in synthetic fixtures] Random register 13 broke ADD HL,SP in the unit-test fixtures; fixtures now set it to 0.
- environment: [local: this machine's main reference folder lacks the canary's Chuckie Egg recording] The canary ran against the fuller scratch reference set (refall); Fairlight's own verify used the main folder.
- hand-rolled: [tool nextboot.boot] The engine's boot check bisects to the tail step (fairlight._boot_to_game); the shared checks now take `after=` instead.
- environment: [local: one JNext process per card image] Two JNext runs at once failed with the card in use; play
  checks ran one at a time.
- environment: [local: CSpect's IM 2 bus byte and stale breakpoints] Every build crashed in CSpect until B600 was
  patched in its memory; breakpoints set before load_nex sometimes survived at shifted addresses and needed
  clearing one by one.
- scratch: [none: surveys and previews kept outside the repo in C:\1NEXT\fairlight_survey with their outputs] Not reusable by another game as they stand.

## Stage log

2026-11-29: intake from the RZX's own snapshot, survey of the composer and screen writers, hooks,
verifier, unit tests with negative controls, boot checks, full-recording verify, record and stamp.
2026-11-30 (later): slowdown removed (owner's request): pace hooks h_pace / h_snd and the frame tick in h_pg6,
JNext measurement, re-verify and re-stamp.
2026-11-30: JNext and CSpect showed both builds crashing (port 1FFD decoding); NR 0x82 paging fix, JNext play
check, re-stamp. The owner's Next crashed on ENTER with it; replaced by seven paging hooks writing 0x7FFD,
the verifier taught paging I/O and interrupt-time sites, the DMA clear made interrupt-safe after a CSpect debug
session, CSpect and JNext play checks of both builds, re-verify and re-stamp.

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
