# Spellbound Dizzy (Dizzy V) - engine `dizzy5`

48K, BASIC loader-stage snapshot. Code: nexclash/dizzy5.py, nexclash/loader.py (REQUIRED),
asm/dizzy5_hooks.asm. Profile: docs/profiles/dizzy5_spellbound_dizzy.json. Reference files (private repo,
specnext/reference/spellbound_dizzy/): Dizzy_V.z80 (md5 703c934a; optional selftest input dizzy5.z80)
and Dizzy_V_auto.rzx.

| Output | MD5 | Status |
|---|---|---|
| Dizzy_V_sprites.nex (altrom) | 1f33c467e6aa55585cea79cfbb24bcfe | verified; hardware untested |
| Dizzy_V.nex | c99189f3274a4803f0b25b0217206bdb | |
| `--strategy slot1` | a59c1fd91ec5c32e549526dbc08d2e69 | (00a7c496... had an EMPTY font page: blank dialogue on hardware) |

## Loader-stage snapshots
Symptoms: PC in ROM (BASIC `PAUSE 0` before `RANDOMIZE USR`), engine found only as an inert
copy or not at all. Fix: pre-run the recording to the first frame boundary where the engine is
identified and live, finish any LDIR, and take THAT state - before hardware detection (Kempston
checks), or the detection result gets baked in (phantom input). The sprite build starts from
that state; the plain build keeps the original snapshot. The Dizzy V session wrote
`loader.prerun(rzx, test)` for this.

BASIC loader snapshot: `PAUSE 0` before `USR 24180`; 45725 copies 21,501 bytes 24192 -> 23296;
Kempston detect at 45807; IM2 with I=149. Engine: ISR 38036 draws OR erases one action per
interrupt from a request/state flag pair (44748/44749) - so no deferred hide; plotter 40060,
eraser 40386; frame table 61194 (height, pointer; rows of 3 mask/graphic pairs); X in 4-px
units, mirrored when bit 7 of 44739 is clear; undo buffer 46088, size 4 x max frame height
(96 bytes; variables follow at 46192+, so do not assume 128); 37 frames (48K). Visual-only
overwrites while drawn: 37671, 52211-52222. Room wipe 52104 runs only while Dizzy is erased.
Reads only the ROM font. At the plot hook AF, BC, DE, HL and the alternate set are dead, but
EXX / EX AF,AF' parity must stay even (the ISR restores registers by set). Verified against
Dean's RZX (below); still wanted: a recording with the inventory and a lost life, and a hardware
test. Built by dizzy5.py + loader.py (loader.prerun replays the RZX until
the engine is live, writes GAME_start.z80). Slot-1 page = ROM copy (from skoolkit.ROM48) with hooks at
0x3800-0x3CFF (altrom default: the same bytes 0x3800-0x3A1E into alt image 1); tail in the undo buffer (0xB408); 102 patterns. Verified: auto RZX (470 plots) and
Dean's RZX (dzzy5rzx, 1,400 plots, dialogue boxes) - all identical. Output MD5s in
docs/VERIFICATION.md. Dean's RZX is NOT in specnext/reference (only Dizzy_V_auto.rzx): upload it so
selftest can repeat that verification.
FIRST HARDWARE BUILD HAD BLANK DIALOGUE TEXT: the slot-1 page had been built from
Snapshot.memory[0:0x4000], which is ZEROS for .z80 files - always take ROM bytes from skoolkit.ROM48.

## Dizzy series colours, v1.1 (2026-11-30, Jon Attree)
The owner's wish after playing every Dizzy patch on his KS3 (2026-11-27): "make Dizzy better coloured, more uniform across the series". Code: nexclash/dizzy_series.py; proposal sheet and test copies in ~/nxc-test.
- Default (rework v11, NEXCLASH_DIZZY_WHITE=1): palette index 2 = 0xFF, Dizzy bright white with black detail as the
  original draws him. 1.0 drew him RGB 182,182,182 (the episode triage of 2026-11-30, section 1).
- Enhanced (rework v11_enhanced, Treasure Island Dizzy's colour source): 28 of the 37 frames are Treasure Island's
  poses one pixel to the left (alignment: same pose, 84-92 percent of the pixels of the same kind): those take its
  colours where the kinds agree; Spellbound's wider black outline (20-38 pixels a frame) stays black. 8 poses Treasure
  Island lacks (frames 22-25, 32-35) stay white: left to paint; frame 36 is empty. 6,972 pixels carried, 3,354 at the
  default; read back from the built patterns and palette: 0 wrong.
- Results: selftest --verify --stamp 2026-11-30: stamped verified. The record's recording (6,227 frames) on v11 and v11_enhanced: 1,479 plots pixel-perfect (the whole screen compared at each), 1,463 erases, IDENTICAL.
- Package: the builds + the patch's ULA screen; both dumps 1.0 accepted still rebuild it. Test copy ~/nxc-test/Spellbound
  Dizzy 1.1 test (.nxc c129f078).
- Coverage: the record's recording (title start, three rooms, room changes) has no lost life; a 20,000-frame machine
  walk lost none either. So a second walk (toolkit recorder, 8,328 frames, seed 3) on a copy with the death check
  forced (0xC847 JR Z -> JR: Dizzy dies at once; snapshot md5 d3c51040, recording dizzy5_die.rzx md5 8efc98d9, kept in
  scratch-keep/803dad54/dizzy-colours/rec) loses 9 lives, reaches game over and starts a new game: both 1.1 builds
  replay it IDENTICAL (1,150 plots pixel-perfect, 1,129 erases; the builds byte-identical to the record's). Not in the
  record: its snapshot is not the game's; upload both for a later record.
- Hardware checklist (1.1): default Dizzy white; Enhanced coloured, white only in the 8 unpainted poses; dialogue still
  hides him.

## Painting sheet (2026-11-30)
- `python -m nexclash.dizzy_sheets sheet ENHANCED.nex -o PREFIX`: Dizzy's 37 frames (36 drawn, frame 36 empty), 28 carried from Treasure Island with differences (the wider outline kept black), 8 left to paint (22-25, 32-35); the reference sheet shows each frame both ways (Spellbound mirrors at run time). dizzy5 RECOLOUR (rework v11_enhanced): the unchanged sheet gives the published Enhanced .nex back byte for byte (2805a888); painting left pose 34 changed its 295 pixels only.
- Left on the ULA: the Yolkfolk (on the title screen: reference picture from the death walk's title, frames 300 / 1950; no recording reaches them in play). The object drawing is not mapped: a blitter at 0x92D0 (rows through the table at 0xB000, a mode table at 0x9303, source in HL'), not the TID object table. Engine plan (not built): find the object list and the Yolkfolk's images (a recording or a poke that reaches them), then the overlay of the TID games' plan (sprites over the ULA draw, hidden on room changes and dialogue); patterns: Dizzy takes 102 of 128.

## Open / hardware checklist
1. Dialogue text visible (font-page fix), inventory and dialogue boxes hide Dizzy.
2. The game writes 7FFD every interrupt: hooks must survive it (altrom: yes by design).
3. Player animates, mirrored correctly, no clash; room changes clean.

## Lessons
- [local: the object drawing is not the TID engine's (no object table by Treasure Island's selector code); the Yolkfolk show on the title screen only in the recordings]
- [kb lesson.carry-paint-across-series: Spellbound's frames are Treasure Island's drawings with a wider outline and 8 new
  poses: carried by alignment, the extra outline pixels kept black (observed: 28 of 37 frames)]
- [tool dizzy_series.kinds] The TID-format verifiers read ink as palette index 2: an Enhanced bank is checked through
  the pixel kinds kept beside it; the first Enhanced replay failed every plot until it was (observed).

## Technique use
- patch.runtime-colour-map: no help: patterns here are built at build time

## Friction
- reuse: [tool nexclash.dizzy_series] the carrying (exact frames, then shifted / mirrored / near by alignment), the
  palette loader after a build's own set-up and the read-back check, shared by the six Dizzy engines
- retries: [tool dizzy_series.kinds] the first Enhanced replays failed every plot: the verifiers read ink as palette
  index 2
- environment: [none: selftest with its own TMPDIR under ~/.cache, the reference folder staged by MD5 as symlinks]
- hand-rolled: [local: the loading-screen bytes of the published 1.2 builds put on the new builds by a scratch step
  checked disjoint from the colour change; the patch packaged from the published one]
- scratch: [none: survey, sheet and packaging scripts stay in the session scratchpad; nothing reusable beyond
  dizzy_series]

## Next session
1.1 (2026-11-30): default white, Enhanced carried; test copy in ~/nxc-test, waiting on the owner.
Still wanted: a natural recording with a lost life and game over (the forced-death walk is not the game).
Painting sheet (2026-11-30): ~/nxc-test/Dizzy series painting sheets; a painting comes back with `nexclash.py recolour`
on the Enhanced build. The Yolkfolk need the object drawing mapped first (Painting sheet above).
