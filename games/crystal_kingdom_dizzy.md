# Crystal Kingdom Dizzy (Dizzy 7, Codemasters) - 128K sprite engine `crystal_kingdom_dizzy_sprites`

Reference files (private repo, specnext/reference/crystal_kingdom_dizzy/): dizzy7128k.z80 (128K,
md5 0cb1cb26), the 48K version (md5 9297ffd6), dizzy7_auto.rzx, and the built plain
crystal_kingdom_dizzy.nex (99975f65172dc86ecefbac07db2c0c00, the record's output name; was dizzy7.nex
until 2026-10-14).
dizzy7_auto.rzx is NOT usable for sprite work (dry run 2026-10-13): made by the 48K recorder, it
desyncs at frame 883 of 6,369, and the part that replays sits in the inventory menu. A sprite build
needs a Fuse recording from dizzy7128k.z80 (docs/RECORDING_CHECKLIST.md) - ask Dean first.
Known so far: IM 2 with a NON-uniform vector table (I=0xFD, the bus byte matters), handler at
0xFDFD uses IX, IY, EXX and EX AF,AF' (saved), 28 bytes of stack; ISR never touches slots 1/2/3/5;
screen writers 0xFC74 / 0xFAE0 / 0xFB56 (isr / scan --writers, 850 frames).

## Build
Plain: dizzy7128k.z80, `nexclash.py convert` (128K; the start-up tail must end below 0xC000, `--tail ADDR` if
needed); runs on hardware (2026-09-28). Sprite build: below; the record (since 2026-11-22) covers the sprite
build only (`auto` writes no plain .nex).


## Sprite build (2026-11-21, engine `crystal_kingdom_dizzy_sprites`)
- Draw model: every frame (DI at 0xDDC3) 0xF433 puts back the saved backgrounds, then the object list at 33639
  (record IX, 32 bytes, 0x7E00-0x7FFF) is drawn through the routine patched into the CALL at 0xF50C: masked
  save-under 0xF52D (1 byte), 0xF5EE (3, odd lines stored right to left), 0xF63E (4), 0xF6A4 / 0xF718 (3 / 4
  mirrored via the bit-reverse table at 0x8000); plain copies 0xF55D / 0xF5BE (record flag bit 5; 0xF55D paints
  its cells ink 7). Objects are monochrome and take the cells' ink: the clash.
- Hooks: 0xF508 shows the record's 4 sprites (white, 16 x 16 tiles) from the bytes the game ORs in, with a pattern
  cache (page 26 at 0x0000 inside the hook: pointer, routine, rows, signature; expansion table at 0x1000);
  0xF433 hides the records shown; 0xF8DD (room drawn) and 0xFBE1 (window) hide all. Plain copies stay on the ULA.
- Recordings: the pilot's 128K recorder (m128.py), walks ck_w1-4 (seeds 1-4, 9,000 frames each). Keys Z, X,
  SPACE, ENTER (found from the key test at 0xFA1F). Cheats: hearts DEC (HL) 0xED88, lives 0xDFB3.
- Results: IDENTICAL on ck_w1-4 (36,183 frames, 38,886 draws checked against the game's own writes, 4.7M sprite
  pixels); 840 unit cases; negatives 8/8. Hook cost about 28K T at 28 MHz a frame (estimated up to 5% slower).
  OverSpec from the .nxc menu: plays. Tang board: not reached (board offline 2026-11-21).
- Review fixes (2026-11-22): the cache signature is order-sensitive (a sum with RLCA and an XOR with RRCA: two rows
  swapped no longer hit the cache); site 0xF508's original bytes pinned; the detector reads 128K banks and SkoolKit
  snapshots; auto checks that draws were compared against the game; the window and room-drawn hooks get unit cases
  from captured states (every sprite shown, all hidden after), so their negative controls are caught on every walk.
  Re-verified: IDENTICAL on ck_w1-4, negatives 8/8. Record docs/records/crystal_kingdom_dizzy.json upgraded from
  plain-only to the sprite build (ad1e85b0), verified and stamped.

## Dizzy series colours, v1.3 (2026-11-30, Jon Attree)
The owner's wish after playing every Dizzy patch on his KS3 (2026-11-27): "make Dizzy better coloured, more uniform across the series". Code: nexclash/dizzy_series.py; proposal sheet and test copies in ~/nxc-test.
- Default colours unchanged (already bright white, palette offset 15). Fixed: the game wipes the whole screen at a game
  over (0xDF20 CALL 0xFB3E, which falls into 0xFB41; other callers 0x8219, 0x8221, 0xDE43, 0xDE61, 0xDEF5, 0xDB55,
  0xDC09) with no hook hiding the sprites, so 1.2 left Dizzy and the other figures over the black screen and the title.
  A new site at 0xFB41 (LD HL,0x4000 -> JP e_wp) hides all 64 first, in both builds. Found by the first recording that
  reaches a game over (ck_die.rzx below: 120 screen writes under shown sprites at frame 1990 before the fix).
- Enhanced (rework v13_enhanced; hooks assembled with ENHANCED, profile enhanced_hooks): the game composes Dizzy in a
  buffer at 0x8200 from 24 x 20 source frames (0xF337: tables at (0xFF34), 8 entries each; shifted by x & 7 in 0-6,
  mirrored by 6 - (x & 7); the mask grown from the graphics). The build runs that composer on every source frame of
  his six tables (21) at every shift both ways, carries each source from Treasure Island's Enhanced Dizzy, and stores
  each coloured buffer as 4 patterns (banks 14-17) under the hook's own signature and the mirror flag (CTAB at 0x1400
  of the cache page; no two buffers share one). The object hook looks Dizzy's buffer up when its patterns change and
  sends the block instead of the expansion, in palette offset 14; his mask's opaque pixels are covered too, as the
  other Dizzy games draw them. 13 of 21 sources carried (7 pixel for pixel, 6 with 2-4 pixels at the default), 104 buffers; 8 poses stay white (left to
  paint); the 7 other entries of the 0x8570 table are other figures. Read back by signature: 0 wrong.
- Results: selftest --verify --stamp 2026-11-30: stamped verified. 5 recordings (ck_w1-4 and ck_die), 42,197 frames, IDENTICAL on the default and v13_enhanced: 42,558 draws checked (14,877 of Dizzy in Enhanced colours), 5,167,870 sprite pixels compared in the default, 13 screen wipes, 852 unit cases a recording, 10 / 10 negatives (12 / 12 Enhanced). Hook cost from the replay: 22,838 T a frame at 28 MHz (default), 16,943 (Enhanced: the block upload is cheaper than the expansion).
- Package: the build + the patch's ULA screen; Enhanced is a SET3 (banks 14-17). Test copy ~/nxc-test/Crystal Kingdom
  Dizzy 1.3 test (.nxc bd7f6eeb).
- Hardware checklist (1.3): Enhanced Dizzy coloured through Tree Roots and Daisy's House, white only in the 8 unpainted
  poses; the other figures white; default as 1.2.

## Painting sheet (2026-11-30)
- `python -m nexclash.dizzy_sheets capture` (the 5 walks) then `sheet ENHANCED.nex --capture`: Dizzy's 19 source frames (13 carried, 6 left to paint: 8D5D, 8D99, 8DD5, 8E11, 8E4D, 8E89) and the 5 other figures the walks reach (the worm 93BD / 941D, 947D, the score 94C5, the cherries 9BA7); no walk reaches the Yolkfolk. Correction: 2 of the 8 sources called left to paint (9555, 95B5) are not Dizzy frames (other data in his tables, as the 0x8570 table's 7; never composed in the walks): 6 poses are left, CK_SPEC not_figures.
- RECOLOUR (rework v13_enhanced): a source's paint goes to all 8 buffers the composer makes of it; the unchanged sheet gives the published Enhanced .nex back byte for byte (23bcd965); painting left pose 8D99 adds its 8 buffers (112) and changes nothing else; all six left poses need 152 blocks: bank 18 is added (the build has 14-17). The other figures' paint is kept in the map, not shown: the hooks look colours up for Dizzy's buffer (0x8200) only. Engine plan for them (not built): look every masked draw's data address up in a second table (their graphics are fixed: by address, no signature), blocks in their own pages, palette offset 13.

## Lessons
- [local: Dizzy's frame tables also point at other data (9555, 95B5 and the 0x8570 table's 7): count source frames by eye or by the walks, not by table entries (8 left to paint was 6)]
- [tool dizzy_sheets.add_banks] A recolour that needs more colour blocks than the build has adds banks (152 blocks: bank 18).
- [card patch.runtime-colour-map §Use / do not use] A figure the game composes in one buffer: list every buffer by
  running the game's composer on every source and shift (all 60 captured buffers were among the 224 made), key whole
  coloured patterns by the hook's own signature (demonstrated: 104 buffers, no collision)
- [kb lesson.carry-paint-across-series: 13 of 21 sources carried (7 pixel for pixel, 6 with 2-4 pixels at the default);
  8 poses Treasure Island lacks are left to paint (observed)]
- [local: the verifier's expectation of a draw is now a colour per pixel (expect_draw), so the default's white and
  Enhanced's offset-14 colours are checked by one comparison; two Enhanced negatives (never found, white offset)]
- [kb lesson.reach-states-by-poke: a death-forcing poke (0xED89 JR Z -> JR: one heart takes a life) gave the first
  recording with a game over; it found the unhooked screen wipe there (observed)]
- [kb lesson.fades-need-sprites-off: the game-over wipe (0xFB41) cleared the screen under shown sprites; a hide-all
  hook at the wipe fixes 1.2's sprites left over the black screen (demonstrated: 3 wipes, IDENTICAL)]
- [local: the walks reach hide hooks rarely] the window control was caught on one walk of four; hide hooks need
  unit cases from captured states, not luck in the recording (queued as a shared helper for all engines).
- [kb lesson.graphic-keys-collide-or-move: a sum is not a signature] an additive pattern signature matched rows in another order; signatures mix
  the position (rotate before add / xor).

## Friction
- reuse: [tool nexclash.dizzy_series] the carrying (exact frames, then shifted / mirrored / near by alignment), the
  palette loader after a build's own set-up and the read-back check, shared by the six Dizzy engines
- retries: [kb lesson.fades-need-sprites-off: the stamp run was stopped and restarted once, to add the game-over
  recording and the wipe hook it called for]
- environment: [none: selftest with its own TMPDIR under ~/.cache, the reference folder staged by MD5 as symlinks]
- hand-rolled: [local: the loading-screen bytes of the published 1.2 builds put on the new builds by a scratch step
  checked disjoint from the colour change; the patch packaged from the published one]
- scratch: [none: survey, sheet and packaging scripts stay in the session scratchpad; nothing reusable beyond
  dizzy_series]

## Technique use
- patch.runtime-colour-map: used (Crystal Kingdom only: the coloured patterns keyed by the hook's signature)
- detect.gameplay-screen-readers: helped: scan --writers found the save-under routines and the plain copies.
- patch.xor-overlay-keep-ula: used in spirit: every pixel write kept, white sprites from the bytes the game ORs in.
- patch.restore-speed: corrected: the hooks forced 3.5 MHz on exit; the caller's NR 7 is now kept on the stack and put back.

## Next session
1.3 (2026-11-30): screen-wipe hook; Enhanced Dizzy carried from Treasure Island; test copy in ~/nxc-test,
waiting on the owner. The Yolkfolk need a recording that reaches them. ck_die.rzx (6,013 frames, md5 58960499) and its snapshot
(dizzy7128k_die.z80) are in scratch-keep/803dad54/dizzy-colours/rec: to specnext with the walks.
Painting sheet (2026-11-30): ~/nxc-test/Dizzy series painting sheets; a painting comes back with
`nexclash.py recolour` on the Enhanced build. Stage 4: owner play; Tang board run of the sprite build; walks and the .pok to specnext; republish the nxc patch
(hook bytes changed) after the owner's quick test.
