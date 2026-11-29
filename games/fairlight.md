# Fairlight

Techniques: `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`

The Edge, 1985, 128K version (fairlight128.rzx, a full playthrough to the end and the title).
Software gates pass and both builds play in JNext; no hardware result is claimed. The input is the RZX's own embedded snapshot
(user decision 2026-11-29), staged as `fairlight.z80`.

## Presentation

Two builds from the same snapshot:
- `fairlight.nex` (Plain): the original game bytes, unchanged; its only addition is a loader setup that turns
  port 1FFD decoding off (NR 0x82 bit 3), without which the game crashes on a Next (see Facts).
- `fairlight_colour.nex` (Colour): the room is drawn exactly as the original (the room's one ink on its
  paper, ULA untouched), and every figure, object and piece of furniture the game composes is
  repainted in a body colour on a Layer 2 overlay above the ULA. The body colour is the first of
  white, cyan, yellow whose ULA colour is neither the room's ink nor its paper, so a yellow room
  has white figures and a white room cyan ones. Everything else on Layer 2 is transparent, so the
  ULA (room walls, floor, HUD) shows through. There is no attribute clash in either build: the
  original has none either (one attribute for the whole room, FF8E).

The overlay is on only for the object pass (the composer entered from ED44); the HUD's calls into
the same composer turn it off, so the HUD stays the original's. Layer 2 is cleared with zxnDMA on every room clear and on the title copy.

## Facts

- Snapshot: 128K, 7FFD = 0x10, PC = 0xC085, IM 1, DI; the game keeps data in the printer buffer
  (0x5B00), so the NEX must keep it (`keep_printer_buffer`).
- In play: IM 2, I = 0xB6; the ISR never writes below 0x4000.
- One attribute per room, at FF8E; the recording shows 8: 06, 08, 10, 30, 38, 48, 68, 78.
- Room clear: E5BA (`LD HL,5B00`, jumps to E5BD). Title copy: 7C39 / 7C3B in bank 5 (HL=C000,
  DE=4000, BC=1B00 from bank 4, called from F065).
- Paging: the game pages with `OUT (FD),A` at A = 0x14, 0x10, 0x13 (7C1B..7C4F in bank 5, and the ISR at B70B
  writes 0x13), so the ports are 0x14FD, 0x10FD and 0x13FD. A 128K Spectrum decodes them all as 7FFD. The Next also
  decodes 0x13FD as 1FFD (A15..A12 = 0001, A1 = 0), so bit 0 selects special paging and the game crashes into
  stripes as it starts (JNext and CSpect, 2026-11-30, both builds). Both builds clear NR 0x82 bit 3 (port 1FFD
  decoding off) in the loader's setup; 7FFD then takes every write, as on a 128K. The software verify cannot see
  this (its 128K model decodes the ports as a 128K), so the boot check requires the bit to be clear.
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

- Setup (0xD000, the converter's setup_call): NR 0x82 &= 0xF7 first (both builds: `fairlight.paging_fix`, the
  plain build's `PagingFix` patch has only this setup), then Layer 2 as below.
- Hooks (alt ROM 0x386E..0x3D00, body table at 0x3C00, setup at 0xD000):
  - h_row at the composer row's end (site E4DA) mirrors the row onto Layer 2, 8 pixels per screen byte,
    through the 0x123B write-over window, then rejoins the original at E4DD with every register,
    R, and the stack as the original.
  - h_clear (E5BA) and h_title (7C3B) clear the six Layer 2 pages with zxnDMA, then rejoin.
  - h_obj / h_hud / h_hud3 set the mode (NR 0x7F) on for the object pass, off for the HUD's calls.
- R: RENTRY / RLEAVE k with k = o - m - 6 (original M1s from site to target minus hook M1s after
  RLEAVE): h_row -8, h_clear and h_title -7, mode hooks -6. Speed is latched and restored with the
  hlib_speed stack forms.
- Layer 2: 256x192, bank 16 (pages 32..37), transparency E3, on top of the ULA (NR 0x15 = 0).
- Body table: 256 entries, `body(attr) ^ TRANS`, filled by the patch at build time.

## Decisions

- No clash removal is needed (the original has none); the gain is colour figures that stay clash
  free (`lesson.clash-by-layer-and-no-clash`).
- DMA / DDMA: the row mirror is per-pixel compositing (owned vs not), so DMA does not apply there.
  The clears are constant fills: plain zxnDMA, one program per 8K page. DDMA is not needed.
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

The patch checks the site bytes (profile signature) and requires 7FFD & 0x17 = 0x10.

## Pacing measurement

Not measured on hardware. The original renders at its own pace; the hooks run at 28 MHz (speed
latched and restored), so the added time per row is small. Coverage: none native; the software
replay counts hook calls only (1,630,453 over the recording; 716 million hook instructions).

## Dependency investigation

Coverage: the whole recording (102,513 frames) traced for writers to the screen, ROM reads, the
ISR's writes and all PCs in 0x3800..0x3FFF. Result: one composer writes the figures; the ULA
picture is left to the original; nothing reads Layer 2, NR 0x7F or the alt ROM hook area.

## Evidence and limitations

- Verify (`fairlight.verify`, the whole recording, 102,512 frames, 6 minutes): 1,630,453 hooks, 0 failures,
  80 billion Layer 2 bytes compared, 8 room attributes. Method: at every hook the patched run must equal the
  original in every register including R, every RAM write (scratch bytes below SP allowed and
  counted), MMU slot 4, port 0x123B, speed and I/O; the whole 48K Layer 2 must equal a model built
  from the original's own writes after every hook.
- Unit tests: body table; 400 random rows against the model; ABI at 4 speeds x IFF x 8 R values on
  collected states (896 cases); negative controls (pass switch ignored on pass-off rows; RLEAVE -8 -> -7) are
  both caught.
- Boot check: both builds, with and without NEXLOAD, reach the game's state with NR 0x82 bit 3 clear; a build
  without the paging fix is caught (negative control in `auto`).
- JNext (headless, core model, 2026-11-30): before the fix both builds crashed as the game paged; with it both play
  through the 128K intro into the first room, the player walks and fights, LIFE counts down. Colour: the figures
  are white over the cyan room with no trail behind a moving figure; Plain: the original's cyan figures. CSpect
  showed the same crash but does not model NR 0x82, so it cannot show the fix.
- Limits: R can be off by one on hardware if an interrupt lands between `ld a,r` and `ld r,a`
  (the hooks run with interrupts as the original). Hardware untested; JNext covered the intro and one room only.

## Lessons

- [kb lesson.clash-by-layer-and-no-clash: Fairlight has one attribute per room] Check FF8E-style room attributes first: there is no clash to remove, so the work is colour on a layer above an untouched ULA. Observed over the whole recording.
- [kb lesson.nexload-printer-buffer: Fairlight keeps data at 0x5B00] The boot check failed on 0x5B00 after NEXLOAD until the build kept the printer buffer. Demonstrated by the boot check.
- [kb lesson.negative-control-must-reach-path: the pass switch matters only on pass-off rows] A broken mirror (`AND E'` read as `AND A`) passed a control built from pass-on rows; the control now selects rows with E487 != 0. Demonstrated.
- [kb lesson.model-skips-boot-stub: the boot stub runs the game's entry PC itself] The boot check stopped in the stub at 0xC085; bisect the boot limit to the tail step and require more steps. Demonstrated.
- [local: the composer's row start is on top of the stack at E4DA] A fixture that pushed the return address first read the wrong row start; the hook reads it at SP+22 after its own pushes. Demonstrated by the unit tests.
- [tool nextboot.boot] A game PC inside the loader stub's range: the shared automap and NEXLOAD boot checks stopped at 0xC085 inside the stub (bank 10 at C000), so both builds failed; `boot(after=)` now counts the stop only after the start-up tail. Demonstrated; canary passes.
- [local: a 128K game that pages through port xxFD with A = 0x1x is decoded as 1FFD on the Next] Fairlight's
  `OUT (FD),A` with A = 0x13 set special paging; the software verify passed and JNext crashed. Check every paging
  OUT's full port against 1FFD (A15..A12 = 0001, A1 = 0) and clear NR 0x82 bit 3 when it matches. Demonstrated in JNext.
- [kb lesson.rzx-own-start-snapshot: the RZX's embedded snapshot is the input] The user chose it; it starts in play, so the recording's first frame is the first verified frame.

## Technique use

- patch.preserve-r: used (RENTRY / RLEAVE with per-hook k, checked by the ABI tests and a negative control).
- patch.restore-speed: used (hlib_speed stack forms in h_row, h_clear, h_title).
- patch.whole-altrom-image: used (the default fill; nothing executes in the hook area in the recording).

## Friction

- reuse: [local: the row mirror is specific to this composer's four-table format] The Runner / Model / View verifier pattern was adapted from existing engines; nothing new was general enough to share.
- retries: [local: the SkoolKit state's SP2 register must be 0 in synthetic fixtures] Random register 13 broke ADD HL,SP in the unit-test fixtures; fixtures now set it to 0.
- environment: [local: this machine's main reference folder lacks the canary's Chuckie Egg recording] The canary ran against the fuller scratch reference set (refall); Fairlight's own verify used the main folder.
- hand-rolled: [tool nextboot.boot] The engine's boot check bisects to the tail step (fairlight._boot_to_game); the shared checks now take `after=` instead.
- environment: [local: one JNext process per card image] Two JNext runs at once failed with the card in use; play
  checks ran one at a time.
- scratch: [none: surveys and previews kept outside the repo in C:\1NEXT\fairlight_survey with their outputs] Not reusable by another game as they stand.

## Stage log

2026-11-29: intake from the RZX's own snapshot, survey of the composer and screen writers, hooks,
verifier, unit tests with negative controls, boot checks, full-recording verify, record and stamp.
2026-11-30: JNext and CSpect showed both builds crashing (port 1FFD decoding); NR 0x82 paging fix in both builds,
boot check and negative control, JNext play check of both builds, re-verify and re-stamp.

## Next session

Stage: software complete, JNext play checked. Next: run both builds on a Next (figures in colour, no stray pixels when
figures move, room changes clear, title clean). Then per-object colours (hook at 0xEE8D) if the
owner wants more than one colour per room.
