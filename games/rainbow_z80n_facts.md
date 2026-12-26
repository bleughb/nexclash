# Rainbow Islands (Ocean, 128K) - facts, decisions, open items of `rainbow_z80n`

The game notes of the live engine, beside games/rainbow_z80n.md (status, builds) and games/rainbow_z80n_design.md
(how the hooks work and why). Engine numbers and addresses hold for `rainbow_z80n`, forked 2026-10-21 from the first
engine `rainbow`, which was removed 2026-12-26 (superseded; its module, .asm, profile, record and the older notes:
`git show 82059f88:games/rainbow_islands.md`).

Recordings: rainbow.rzx, rainbownew.rzx, and a whole-game playthrough (92bbaa0a, 195,356 frames, all 7 islands and
bosses; Dean 2026-10-19: "should not be referred to in full") cut into BOOKMARKS: reference/rainbow_islands/leebee/ = one
RZX per round (leebee_rNN_islandI_roundR.rzx, 4.5k-11k frames, starting at the frame the round variable 0x636F changes)
+ leebee_ending.rzx + leebee_bookmarks.json (frame numbers). `rzx.cut` rebuilds them in ~5 min.
Faults: Fuse "Record from snapshot" on rainbow.z80, autosave off, send the RZX.

## Hardware rounds before the fork (what each build taught)
| Build | What | Hardware |
|---|---|---|
| 0c191d94, 4dce14af (2026-09-28/29) | sprites; spider's left column fixed | runs; busy scenes slower than the original |
| 78b9ed99 (09-30) | pattern cache 78b9ed99 (hardware: no visible gain, slow when moving with enemies) | |
| 7559f940 (10-01) | direct conversion, 256K pattern store, sprites per piece | hardware: still slower than the original, music slows |
| cbb5a1d4 (10-01) | FRAME LIMITER + TURBO cbb5a1d4 (hardware: very smooth; minor tearing / ghosting; sprites stay on the death/continue screens) | |
| bddea69e (10-02) | commit at the render end, sprites off on non-play screens | smooth, runs |
| eb9836fe (10-11) | collectables as sprites | enemy tearing, squares on opaque items, rainbows partly black |
| ab97c76a (10-11) | base tile under opaque items, commit synced to the beam | rainbows with black edges / blocks, fruit on full squares |
| bffd9357 (10-11) | objects on the tilemap | black lines round collectables not wanted; corruption and slowdowns seemingly at random |
| c5e1823d (10-19) | no raster wait, music queue, faster tiles and commit | "this seems better" |
| cf017271 (10-19) | no rainbow border, collectable insides, playthrough sheets | "seems to work ok" |
Never confirmed gone: the random corruption of bffd9357. Its picture on a film: the diagnostic build's border colours.

## Dean's decisions (current)
Player white with black outline; stars as now (ULA); fruit / collectables keep their own colours;
black 1-pixel border on player / creature sprites only (on rainbows too until 2026-10-19) - collectables (codes
15+: fruit, cakes, flowers, stars) have NO border and are see-through (background shows around them
and through their gaps; filling enclosed gaps black is the alternative, not chosen); objects in front
of the scenery and behind all figures;
background never removed; steady speed (frame limiter); object handling automatic with manual
overrides (profile `objects`). Dean has the most recent core (tilemap in bank 7).
2026-10-19 (Dean asked for speed + "sound slowdowns"; plan agreed in chat): the commit never waits
for the beam (at the next interrupt instead); music = one AY tick per interrupt; faster tile
composer; Next techniques from his research (OUT/OUTI sprite writes). No copper (CPU/copper
NextReg-pair conflict, TECHNIQUES 1). Tile-build cap per render ((b): items briefly on the ULA)
offered, not chosen.
2026-10-19 (after c5e1823d): rainbows WITHOUT border - all of them (tile pieces codes 1-14 and the
thrown rainbow sprite, class C3 outline transparent); collectables' INSIDE pixels (enclosed paper)
a fixed colour: white inside dark-ink items (black, blue, red, magenta), black inside the others
(automatic; per-code override `"fill": "white" | "black" | "none"` in the profile's objects, preview
collectables_inside_preview.png sent, no flips named yet). Colour SHEETS for every figure, split per
island + player + collectables, whole figures, default colours, collectables once per colour
(PLAYBOOK 3b); his painting becomes the per-pixel colours (not built yet).

## Machine facts relied on
- 128K Spectrum paging: game pages bank 1 at C000 every frame (7FFD 17 then 16); ROM select bit
  always 1 (48K ROM = Next ROM3 = alt image 1); screen bit (7FFD b3) never set.
- 128K start-up tail must end below 0xC000 (its 7FFD write remaps C000-FFFF). Tail at 0x9F00.
- Next: ULA reads bank 5 directly, so pages mapped over 0x4000-0x7FFF (slot 2/3) are invisible.
- Next: code in slot 0 cannot unmap slot 0 -> entry/exit stubs live in the alt ROM.
- Next sprites: 4-bit anchors, attr4 0x80/0xC0 = slot half 0-127/128-255; 0x303B + port 0x5B
  pattern upload; $34-$39 attributes; $4B=0; palette via $43/$40/$41; clip via $1C/$19.
- Sprite priority: NextReg $15 bit 6 = 0 (reset value, never set): the HIGHER sprite number is drawn
  on top (guide r3 p.89).
- Next tilemap (layer 3): 40x32 entries over 320x256 (ULA at +32,+32: screen char row R, column c =
  entry (R+4)*40 + c+4); 2-byte entries (tile, attribute: palette offset bits 7-4, bit 0 = 0 tile
  over the ULA); $6E/$6F bit 7 = bank 7 (first 8K only, Next page 14; core 3.1.x+); $6B bit 7 on, bit 0 tilemap over the ULA,
  bit 5 = 1-byte entries; $4C transparent index; $43 0x30 = tilemap palette; clip $1C bit 3 + $1B
  (x in 2-pixel units). Sprites are drawn over it (SLU), so figures stay in front of objects.

## Next resources used
| Resource | Use |
|---|---|
| Alt ROM image 1, 0x386E-0x3B05 (+ register block) | entry/exit stubs; since 2026-10-19 also code that never remaps slot 1: render-end control s_re / rsafe, interrupt work s_int / dcom, the AY queue (s_ay, s_ps, aywr, ayopen, aytick, ayplay, ayslot), x8bld (all $FF in the 48K ROM; game never reads it) |
| Bank 1 sites (music) | 0xD4DE `21 59 5C` -> JP e_ps (AY player entry = a tick starts); 0xD6D4 `01 FD FF` -> JP e_ay (the one AY register-write routine: A = register, D = value) |
| RAM page 24 (bank 12) | alt ROM copy source (stub fills alt ROM at boot) |
| RAM page 26 (bank 13), slot 0 during hooks | state 0x0000 (vars to 0x7F, PBUF 0x78), stack down from 0x0100, code 0x0100-0x0CF5, conversion buffers G 0x0D00 / MG 0x0E00 (row*6+col; code blocks in their free tails: 0x0D60-0x0DAF ocls/ocell/ocrow/oinkx, 0x0E60-0x0EDD raster wait + tilemap commit), bit-reversal table 0x0F00, nibble table 0x1000, class table 0x1200, plotter info 0x1300-0x1AFF (8 pages by IXl), CLIST 0x1B00, ATTRB 0x1C80, X2 0x1F00 (2 bits -> 2 nibbles), BITS 0x1F08, code block 0x1F10-0x1FBA (tile drawing odraw/cpix) |
| RAM page 27 (bank 13 upper, in the .nex), slot 1 | plotter layout tables 0x2000 (1812 bytes, from profile `plotters`); OCCM 0x27A0 (occupied cells per cell row, 22 x 32-bit masks); per back-buffer cell (704 each): TILES 0x2800 (map tile), OBJO 0x2B00 (opaque object code, FF = cell left as drawn), OBJM1/OBJM2 0x2E00/0x3100 (masked object codes as nibbles in draw order), FLAGS 0x3400 (bit 7 map tile known, 6 fixed ink, 5 item group, 4 rainbow group, 0-3 remembered item ink), CTILE 0x3700 (tile assigned this render); tile cache KEYS 0x3A00 (176 x 4), STAMP 0x3D00 (176); RCNT 0x3DC0 (22); classes MCLASS 0x3DE0 (16) / OCLASS 0x3E00 (256) and background override BGOVR 0x3F00 (256), all from the profile `objects` section |
| RAM page 14 (bank 7 first 8K) | TILEMAP: map 0x0000 (40x32 x 2 bytes), tile definitions 0x0A00 (176 x 32 bytes, tile 0 = transparent); zero in the snapshot (checked); slot 3 while hooks write it |
| RAM page 28 (not in the .nex), slot 2 during hooks | shadow map built at render start (20 rows x 64 bytes at 0x0000, copied into the tilemap at the commit) + LASTT 0x0600 (tile number of each cell last render, 704) |
| RAM page 29, slot 2 during the register run | canvas the original plotter draws into (discarded) |
| RAM page 30 (not in the .nex), slot 1 | overflow entries (this render only) |
| RAM pages 32-63 (256K, not in the .nex), slot 1 during lookup | pattern store: 256 sets x 4 ways x 256 bytes; garbage at boot is harmless (a hit needs IX + carry + the whole stream to match) |
| NextReg $1E/$1F (via ports 0x243B / 0x253B) | active video line, read once at the render end (rsafe): commit at once or at the next interrupt |
| Page 26 0x0080-0x0088, 0x0EF0-0x0EF9, 0x1FC0-0x1FFF | V_PEND (commit pending), V_N58 ((58850) at the render end), AY queue state V_AYR/N/O/W, V_AYSP, V_X8; PBUF (object rows +1..+8, +0/+9 zero); AYQ (4 ticks x 16: R0-R13, mask) |
| Page 28 0x0C00-0x0FFF (slot 2 at render start) | X8T: nibble-expansion tables for the tile composer (4 x 256), built at the first render (page 28 is not in the .nex) |
| Ports 0x303B / 0x5B / 0x57 | commit: 0x303B = pattern slot, 64 pattern bytes by OUTI to 0x5B; 0x303B = sprite, 5 attribute bytes by OUTI to 0x57 (low-byte decoded ports: B is free). No NextReg $09 lockstep |
| AY ports 0xFFFD / 0xBFFD | queued player ticks sent one per interrupt (s_int); registers >= 14 straight through |
| NextReg $07 | 3 (28 MHz) for the game frame (limiter), 0 on handler exit |
| NextReg $51/$52/$53 (MMU1-3) | store / layout / object pages while a hook works ($51 page 27, $52 page 28, $53 page 14), back to $FF / 10 / 11 before returning |
| NextReg $6B/$6C/$6E/$6F, $1B/$1C, $4C, $2F-$31 | tilemap: on ($6B = 0x81) at each render-end commit, off (0) on non-play screens and when a render's scroll is not a multiple of 8; clip x 16-143, y 48 .. 47 + (58850) |
| NextReg $7F (user register) | cache flush request: set to 1 by the sprites-off hooks (graphics may change between rounds), cleared by the next render start |
| Tilemap palette | bank 0: 0 transparent, 1 black, 2-8 inks 1-7, 9-15 bright inks 1-7 (Next default ULA levels); bank n (1-15) = bank 0 with pixel 2 = ink index n (one-ink tiles: the map entry's palette offset is the ink) |
| Sprites 0-127, pattern RAM 16K | figures only (patterns 0..V_S-1), up to 128 (V_FMAX) |
| Sprite palette | offsets 0-14: figures (ink 1, outline 2); offset 15 unused |
| Setup (stub, 0xD000) | sprite palette, $4B=0, zero all 16K pattern RAM, hide all, clip Y 16-191, $15=1, tilemap palette (16 banks), $4C=0, $6C=0, $6B=0, tilemap offsets 0 |
| Z80N SWAPNIB (ED 23) | nibble swap in the pixel converter (simulated by z80n.py; exhaustive self-test) |

## Game facts relied on
- Renderer 58851..59087 (~1 render per 3-4 frames, DI) blits the play area from back buffer
  0x9F00, then the walker 59504 (called per 8-line band) dispatches each piece at 59539
  JP (IX); every plotter ends JP 59543. Erase = next blit.
- Plotter row control lives in AF'. Stars 60176/60180 overwrite a cell and set its attribute.
- No game logic reads screen pixels (collision uses the attr buffer): no virtual read needed.
- Rainbows and collectables are back-buffer CELL objects (detail below): masked objects 60965
  (codes 1-14 = rainbow pieces, gfx + mask at 0xF600), opaque objects 60839 (codes 1-14 = the same
  rainbow pictures at 0xF700, codes 15-190 = fruit / cakes / flowers), base tiles 60853. Per band the
  blit copies 8 pixel rows + the attribute row, then the walker runs and ends at 59547 with the
  band's screen address in (59522).

## Game facts (detail)
- Code in bank 0 at C000; bank 1 = music (0xD4DE-0xD86A) via trampoline 0x5C70 (7FFD 17 then 16
  every frame, DI, SP=0). ROM bit always 1, bit 3 never. Banks 3/4/6/7 never paged in either RZX
  (probably later islands).
- IM2 I=0xB8, vector 0xFDFD -> JP 65171. Main stack top 0xFDF9, low-water 0xFDB7. Printer buffer
  0x5B07+ = code. ROM reads only 0x0000, 0x0506-050F, 0x0708+, font; never 0x386E-0x3CFF.
- Back buffer 0x9F00 (176x32, circular, offset 48782) + attrs 0xB500; blit 59210 by stack POPs.
  Write-first in both RZX -> tail site.
- Renderer 58851..59087, ~1 render per 3-4 frames, DI throughout.
- Walker 59504 per 8-line band from the blit; list IY=0x6D3C (continues across calls); code ->
  descriptor 0xB800+code-6; POP IX from 0xF3xx; 59539 LD H,245 / JP (IX); all plotters end JP 59543.
  Walker entered with SP=59567 (the CALL writes the operand of JP at 59564).
- Plotters: masked AND/OR, zig-zag, table page 245. Rightwards 59699/59741/59783/59825 (heights
  8/6/4/2); leftwards 59717/59759/59801/59843; OR-only 60105-60130 (1-6 bytes wide, 8 rows, saves
  D in C); stars 60176/60180 overwrite 8x7 and set cell ink (L=70/66), code ends 60218.
- Self-modified operands: 59522, 59565, 59085 (keep out of signatures/patch sites).
- No logic reads screen pixels; tile collision reads the attr buffer (51909, 60603).
- Figures take the cell ink (mostly attr 79); 23% of figure pixels are mask-only.
- 59111 = rising-water attribute fill; 24669 = HUD bold text (~22 chars/render).
- Player 24 rows (gfx 0xD6-0xDA); enemies 16-18 rows (0xDC-0xDE static, 0x9500-0x98FF runtime
  buffer); worst 30 pieces per render.
- Dispatch table 0xF300 (35 plotter targets). Zig-zag plotters 2/3/4 bytes wide (rightward rows
  AND/OR, leftward rows mirrored through table page 245); entries per height 8/6/4/2; the
  leftward-row entries run E..E-(w-1): 2-wide E-1, 3-wide E-2, 4-wide (59906/59951/59996/60041)
  E-3. OR-only 60105-60130 write E..E+5. Leftward entries = figure facing left. The 4-wide
  leftward entries are used by the boss spider (Insect Island round 4) only.
- Play area = (58850) rows (160; less while water rises: 59087+ paints the rows below), screen
  rows 16..; screen row y shows back-buffer row ((48782) + y) mod 176, so 16 buffer rows are off
  screen. (48782) was a multiple of 8 at every render of both RZX. Screen char row 2+kk takes its
  attributes from buffer row ((48782)/8 + kk) mod 22.
- Per band the blit writes 8 rows, copies the attribute row (59338), runs the walker; the walker's
  list end 59547 advances (59522) = the band's screen address (0x4040 = char row 2) to the next.
- Cell drawer 60633 (composition, DI) and 60543 (spawn into a drawn cell), both end JP (IY):
  a back-buffer cell = 0x9F00 + 256*k + col (k = 0-21), 8 rows at +32. Base tile 60853 (A = tile;
  gfx 0x80xx, codes >= 128 mirrored via 245); full tile 60839 (0xF700 + 8*(A-1)): codes 1-14 there
  are RAINBOW pieces drawn opaque (base tile's table bit 7 clear = plain background), >= 15 the
  collectables (see CELL OBJECT CODES below); masked object 60965 ((cell AND mask) OR gfx, (mask, gfx) pairs at 0xF600 + 16*(A-1), codes 1-14
  seen; the masks contain the gfx bits; 0xF700 tiles = the 0xF600 gfx). Object lists: pages
  0x71 (next) / 0x72 / 0x73 (code). No other writer of the back buffer in either RZX.
- Cell attribute (attr buffer 0xB500 + 32k + col): no objects -> (0xF200 + (tile|128)) & 127;
  composed with objects -> paper/bright of that entry + ink 6 (codes < 19) or table 50823 (>= 19),
  ink = paper -> 7; spawned object (60583) -> old paper + ink 0 (7 on black paper). Item inks seen:
  yellow / bright yellow, white, a few others.
- CELL OBJECT CODES: 1-14 (masked 60965 = 0xF600 pairs, and opaque 60839 = 0xF700 tiles 1-14, the
  same pictures) are RAINBOW pieces; collectables (fruit, cakes, flowers, 2x2 objects) are opaque
  60839 codes 15-190 (0xF700 + 8*(code-1)). Look at the graphics before naming a code range - two
  builds turned the rainbows into sprites and left the collectables alone.
- Composition (60633): the first object with code >= 15 drawn opaque (or, all rainbow pieces: the
  first opaque on a plain tile (F2 bit 7 clear), else the base tile), then every further object
  masked; up to 4 objects per cell seen. Cell attribute: from the LAST object (ink 6 for codes < 19,
  else table 50823 by object slot). Spawn (60543) draws one object into a drawn cell (60583 colour).
- Opaque objects are drawn over a BLANK cell: no base tile under them. The cell's map tile is the
  byte at BC' at that moment (all callers 60550 / 60577 / 60696); 60853 redraws the cell with that
  tile from the same map byte (BC' address + scroll; a new round can reuse the scroll value with a
  new map address). Keep a tile per cell to restore the background under an object.
- Up to 114 object cells (137 objects) on screen at once (rainbow.rzx bonus scene / rainbownew):
  too many for sprites next to the figures; the cell-aligned tilemap layer fits.
- Map tile colours (both RZX): sky 0x4F (bright blue paper); full bricks 0x42 (bright red on
  black); PARTIAL tiles 0x0A / 0x0C / 0x0F have NON-bright blue paper -> the dark-blue squares
  next to the bright sky (original behaviour). Red/yellow-paper tiles (0x16, 0x56) are scenery.
- After a death (65076) routines at 23309 / 24678 / 23304 write the screen before the next render.

## Open - game / software
0. NEXT (Dean's eb9836fe report item 5): (a) rainbows partly black: done in bffd9357 (rainbow pieces
   were the codes 1-14; now tiles with a 1-pixel border). (b) dark-blue squares on partial tiles = tiles with NON-bright blue paper (colours 0x0A red,
   0x0C green, 0x0F white ink; 31 distinct tiles in both RZX) next to bright-blue sky (0x4F):
   layer B = a tilemap (or sprites) behind the ULA showing the sky, ULA paper made transparent
   on those cells, paper INSIDE the object black. Proposed inside masks: rainbow_B_mask_sheet.png
   (rule: paper between ink pixels in its row or column) - waiting for Dean's review. The tilemap
   now exists: B tiles can go into the same map with attribute bit 0 = 1 (ULA over the tile) and
   ULA paper made transparent there - needs a free tile budget (176 shared) and a palette plan.
   Guide r3 review 2026-10-19 (TECHNIQUES 1): per-tile "ULA over" (attribute bit 0) is ignored
   while $6B bit 0 = 1, and tcommit writes $6B = $81 - layer B needs $6B = $80 (the current tiles
   all have bit 0 = 0, so the picture is otherwise unchanged). Alternative for "paper made
   transparent": ULA paper palette entries (16-31) are separate from inks, so the one paper colour
   to see through can be set equal to the global transparency $14 without touching inks.
1. Revisions/optimisations: 2026-10-19 build done: no raster wait (instead of (d)), OUT/OUTI commit
   ((a) without lockstep), faster tile composer, music queue. Remaining candidates from the 2026-10-19 research (TECHNIQUES 1; all documented, untested; each needs the
   simulator taught first and a hardware A/B):
   (a) piece loop: 5 NEXTREGs + $34 per sprite (~180 T) -> simplest: NextReg $09 bit 4 (lockstep)
       in setup, keep the loop, replace the 5 NEXTREGs by OUT (C),r to port $57 (~77 T per sprite;
       TECHNIQUES 1); or two passes + one OTIR of all attributes (~105 T). Pattern OTIR -> unrolled
       OUTINB (16 vs 21 T/byte, 64 bytes per piece).
   (b) hide loop (.hide): NEXTREG $34 once, then NEXTREG $78,0 per sprite.
   (c) tcommit's 20 x 64-byte LDIR (~27,000 T): keep full 80-byte rows in the shadow and copy the
       1,600 bytes with one zxnDMA transfer (~6,400 cycles); place it away from the ULA interrupt
       (~line 248) because a DMA hides the interrupt pulse.
   (d) rwait busy-polls up to 160 lines: double-buffer the map in bank 7 and let a copper list
       (WAIT 176 / MOVE $6E / HALT, mode 11) flip the base each frame; the CPU only rewrites the
       MOVE's value byte. COST: bank 7 holds only 8K, so a second 2,560-byte map takes 80 of the 176
       tile definitions (96 left) - only worth it with (f) or if fewer tiles suffice.
   (e) tilemap switched off when the scroll is not a multiple of 8: follow it with $31 (pixel
       scroll) instead; (f) dedupe tile definitions by mirror / rotation (attribute bits 3:1);
       512-tile mode does NOT help (the limit is bank 7's 8K, not the 256 index range).
   (g) tilemap TEXT mode ($6B bit 3; TECHNIQUES 1, wiki, not tested): 1-bit tile definitions, 8
       bytes instead of 32, colour = a 7-bit palette offset per tile (attribute bits 7:1) - 4x the
       definitions in bank 7's 8K. Check first that every cell the tilemap shows is ONE colour on
       paper (Spectrum cells are 1-bit + ink, but the build's cell colours / outlines may use more).
       NOT 1-byte map entries ($6B bit 5): they drop the per-tile palette offset Rainbow uses.
2. Later islands: banks 3/4/6 never paged in either RZX; need a recording past island 1 (item
   graphics change there: GCOPY invalidation is unit-proven only through the model).
3. Colours - Dean's decisions (2026-09-30): player stays WHITE (black outline); stars stay as
   now; fruit and collectables keep their own individual colours exactly as now (the ink the
   cell plotter sets) - done 2026-10-11 (palette offset 15). Per-class colours: map empty.
   Catalogue (2026-09-30, rainbow.rzx 600 frames): player = pages D6-D9, stars = DC, enemies =
   runtime buffer 95-98 (the same page holds a different enemy per island) -> trace the routine
   that copies enemy graphics into 0x9500 and key the colour on its source.
4. Headroom: 84 figure sprites, 72 items, 116 sprites in all seen (items now tiles); figures beyond 128 - items fall
   back to the ULA, items beyond 80 stay on the ULA as drawn.
5. identify.py / signatures.json entry (auto detects by detectors.is_rainbow_z80n; `identify` says unknown).
6. Boss RZX wanted (Fuse "Record from snapshot", autosave off): would verify LEFT4 against real
   play and the boss's rows/piece count. (Verified on the playthrough's boss rounds 2026-10-31.)
7. A pickups RZX (castle bricks, rainbow, sky; enemies turned to fruit and collected) would put
   the spawn paths (60543 -> 60839 / 60965) through more cases; both RZX already reach them.

## Lessons
- [none: 2026-12-26, notes of the removed first engine sorted into this file and games/rainbow_z80n_design.md]

## Friction
- reuse: [none: text moved, no build work]
- retries: [none: text moved, no build work]
- environment: [none: text moved, no build work]
- hand-rolled: [none: text moved, no build work]
- scratch: [none: text moved, no build work]

## Technique use
- [none: text moved, no build work]
