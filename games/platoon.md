# Platoon (Ocean, 1988, 128K)

## Next session

Stage 4 (colours round 2, 2026-11-30), release candidate 1.1 on branch `platoon-body-colours` (uncommitted on `91da3d3b`: `asm/platoon_hooks.asm`, `nexclash/platoon.py`, the profile, the two colour maps, the record, this file, the views). Test the owner's copy in `/home/jon/nxc-test/Platoon 1.1 test/` on a physical Spectrum Next in both looks and follow the hardware checklist below. Open items: the water ambush loses interrupts, 1.0 too (see "Timing"); the pace gate's per-window rule needs lockstep (R-timed random numbers); the village booby-trap path (0x7A93) has no recording; the horizontal effect, the flat ground object and the arms-raised figures never appeared; the second final-round picture (0x8D8F) is not on the sheets. The release NXC is `Platoon (1988)(Ocean)[128K].nxc`, MD5 `cd2105afccb33786d18c6e507e76e680` (sprite NEX `55c94a6a728ac9987f583c85b20ec644`, Enhanced `1bf368b93fda12f02cc07d839865b943`; with the loading picture `fb6c244d7dd466d1de1b56346210362e` / `53c16a02d890e0db056f04166cbfcb89`).

## Intake and reachability

The archive played all 38,624 frames without desync and reaches the honourable discharge. The 128K program exchanges three overlays byte for byte at 0x7100-0xE67F with banks 3/4 and 6/7: section 0 (jungle), 1 (tunnel, rooms, light and dark bunker), 2 (3D jungle). The game's table at 0x704B / 0x704C says which overlay is loaded and which is in banks 3/4. In the original target overlay 0 is in place, overlay 1 is stored from bank 6 and overlay 2 from bank 3. Nine supplementary recordings (723 frames) cover the squad panel and eight figure calls the archive missed. The village booby-trap CALL at 0x7A93 (overlay 0, object type 0x0F) has no recording; owner decision 2026-11-29: ship without it.

## Target, loading and boot

The TOSEC Ocean [128K] snapshot (MD5 `d797e389ac1885bda1fda3998fbacf6e`) equals the RZX start in all eight RAM banks; it waits for a key at 0xFE00 with interrupts off and the game sets up its IM 2 table (0xFE00-0xFF00 filled with 0xFD, PC 0x6813) when a key is pressed. The [48-128K] TZX supplies the loading picture (MD5 `fbd7815d275e476af3afa86d275f8060`, staged as `loading.scr`). The start-up tail is 53 bytes at 0x8C00 (write-first over the whole archive); the printer buffer is restored after NEXLOAD. Both boot models pass with zero differences, DivMMC automap off.

## Design (release 1.1)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/platoon.json)

Owner's standing decisions: every masked figure a hardware sprite, black lines, no outline, timing and screen reads unchanged, 128-sprite set-up, automap off, trainers off. Platoon's figures have no colour of their own (the original shows each figure pixel in its 8x8 cell's ink or paper). 1.0 (2026-11-29): one colour per kind. Owner decision 2026-11-30: every figure pixel from two approved paintings (`~/nxc-test/Platoon Enhanced painting/`): the shaded default sheet is the default look (each kind's 1.0 colour in light and dark shades), the painted sheet is the menu line "Enhanced colours", off by default. Maps `docs/profiles/platoon_colours.json` and `platoon_enhanced_colours.json` (14,339 keys "role/overlay/image byte", 81,392 figure pixels each). Rules: a pixel is coloured only where the game draws one (mask bit clear); holes stay see-through whatever a sheet paints; the owner's sheets paint no hole or transparent pixel and every colour fits (sections 15/14/15 colours default, 27/25/25 Enhanced, of 30). Not on the sheet: the second final-round picture (0x8D8F, caller 0x7744): the kind's 1.0 white.

Kind of a draw (role, as 1.0): overlay 1 and 2 by graphic id; overlay 2 small figures by pointer; jungle pose lists by caller (0x724D squad; 0x82D3 villager when 0x5F9C is set, else patrol or sniper), so the legs the three share follow the body; direct jungle draws by id.

**Frame structure.** Each update restores scenery cells into a threaded back buffer (rows of screen address, 32 bytes, return address; 0xE5CE-0xFCEB), draws the figures into it with masks, waits for an interrupt (0x69CB) and copies the buffer to the screen with interrupts off (about 92,170 T, missing one interrupt; the game's own handler call at 0x8186 replaces it).

**Draw hooks** (`asm/platoon_hooks.asm`, alt ROM; sites 0x82F9, 0x7BF9 (loop 0x7C0B), 0x8BA6, 0x84ED, 0x8659, 0x7A6A as 1.0). The game's routine runs on the real buffer at the caller's speed (the original draw and time; the hook returns run 1's registers), then once per plane at 28 MHz with MMU slot 7 the plane page and the graphics it reads replaced by copies whose image bytes hold that plane's bit of each opaque pixel's state; masks stay the game's, so shape, holes, clipping and draw order are the game's. Six planes: P0-P3 a colour nibble, P4 the palette half (1 = half 0), PO opacity (image 0). State = nibble + 16 x half; transparent = 15 with P4 set (sprite transparency index 15). A section in one palette half (every default section) skips P4's run and scan. Graphics copies (pages 46-90, 360K; with the planes the NEX carries banks 16-19 and 23-45): the jungle's 0xCD52-0xE623 per variant (squad, patrol, villager) moved to slot 0 (base operands 0x833E / 0x8452 zero during plane runs), shots 0x879E-0x881D and overlay 2's small figures 0x8D65-0x8D9A to slot 0 (operands redirected), overlay 1 masked and OR variants (the bunker attackers' OR mode runs masked with mask = NOT image, 0x8C1F = 00), overlay 2 normal and mirrored; two graphics whose data overlaps get a relocated copy through a fake descriptor: overlay 2 id 0x12 (table entry 0x5E24) and overlay 1 id 0x22, the water ambush, whose data runs over the id table 0xDEC5 (page table entry 0xDF09). Kept from 1.0: inputs saved apart and copied back before each run; an interrupt in a plane run goes through `isr_w` (vector 0xFDFD in every plane page); `newcyc` empties the planes at a draw 6 or more interrupts after an uncopied one; the bunker's nine-row column (0x851F) clears its bytes from the planes; overlays 1 and 2 are patched in the banks that store them. DI windows stay under the /INT pulse at 28 MHz (`runk` / `rk_back`): longer ones lost interrupts (37.98 a second).

**Copy hook** (0x812A, 0x8A7C, 0x88E4, interrupts off as the original). Section start (`newsec`): the section's half-1 flag, its slot-7 graphics (0xE000 up to its buffer, overlays 1 and 2) copied into the planes only when another section's are there, and the buffer area cleared where PO has a figure byte. Then scan PO only (one plane), per touched 16x16 tile a 4-bit pattern from P0-P3 through two nibble tables; P4 decides the half: a tile in one half is one sprite, a tile in both two (each with the other half's pixels transparent). Patterns: 128 4-bit, shown and building halves of 64 (as 1.0, which had 3 planes, 7 states and one 16-entry palette); sprite palette 96 entries (section x half x 16, offset 2 x section + half). Most sprites in a picture: 29 default, 51 Enhanced (the water ambush). Palette halves: each kind a home half, chosen over all assignments for the least cost: its share of graphics with a colour off the home half times its tiles over the archive (`TILES_SEEN`), plus tiles two kinds of different homes share (`PAIRS_SEEN`). Enhanced overlay 1 keeps the bunker attackers, sight and close attackers in one half (bunker tiles one sprite each); the water ambush and tunnel rifleman are painted in 16 colours each and span both. Then publish, copy at 28 MHz in the bottom border and wait for the original copy's time less the plane runs' debt (run 1's lines x K_RUN2 / 2 + A_HOOK).

**Recolour.** `nexclash.py recolour` reads a repainted sheet (wide layout: 15 Spectrum colours, the paintings' 43, then the rest of the 512) back into the map and rewrites pages 46-90 and the stub's palette, no rebuild; the build refuses a snapshot whose graphics differ (`colour_inputs`). Unchanged sheets give identical builds in both looks; the painted sheet on the default build gives the Enhanced build exactly; a one-pixel repaint changes 7 bytes.

DMA / DDMA (docs/DDMA.md): not used. The plane runs and the pattern build are bitwise per pixel; the copy is 162 separate 32-byte rows; the hook-library DMA backend needs writable packets the alt ROM cannot hold.

## Verification

| Check | Result |
|---|---|
| Split and colours, archive (host replay, `platoon.verify`), each look | 38,624 frames, 1,135,043 masked stores re-executed on the plane images and compared with a model decoded from the game's graphics and the map: every store, 6,904 copies, 3 section starts; 4,803,020 figure pixels with the last draw's state, planes compose to the buffer, zero wrong (19 kinds, as 1.0). Nine supplementary recordings: pass in both looks. |
| JNext pictures, sprites 55c94a6a / Enhanced 1bf368b9 | Per look 9 archive states (jungle 10000, 17540; tunnel 21000, 21900 water ambush; bunker 27500, 29000, 32000; 3D jungle 34500, 37000) and 2 section changes (jungle into tunnel at 19200 with Y and fire; a game after the 3D jungle at 38300): 1,371 pictures, 1,169,758 figure pixels, 4,007 draws, zero wrong sprite pixels, every plane state opaque exactly where PO is, every draw's pages its inputs'. Unit run from the target: 49 pictures, zero wrong. |
| Negative controls | Bodies drawn black again (1.0's look): 144,382 wrong pixels (host, 3,000 frames); one hole made opaque: 26; a nibble table reversed (JNext): 20,704 wrong sprite pixels. Guards: 70 changed bytes refused, none missed. |
| Recolour | As "Recolour" above; the guard refuses a map-less build. |
| Menu | 384 combinations: 128 cheats in each look rebuild that look's NEX plus exactly their POKEs; fix off gives the game file plus the POKEs. |
| Boot, ROM paths | Both boot models zero differences, automap off; every ROM byte the game runs as recorded (111). |
| Flicker (frames 1300-1599), each look | Zero out of step, vanished figures, transients or attribute flashes. |
| Soak (15 min, Enhanced) | No freeze; 1,687 / 1,698 distinct pictures of 1,801; 39.8 / 39.7 interrupts and 594 / 596 AY writes per second. |
| OverSpec (offscreen, from the nxc menu) | Menu with line 9 off and on, the loading picture, the first screen; village, water ambush and bunker in both looks (the archive state put into the game started from the menu over ZRCP: game pages and registers only). |
| Fault found by the opacity check | `newsec` left an IMG page at slot 6 in sections without slot-7 graphics: the clear wrote into it and the tiles read P4 from it (cut 10000 Enhanced, 158 pixels); slot 6 is P4 again before any write. |

## Timing

`python -m nexclash.pace`, 600 updates keyed to the jungle copy (probe 0x812A), immortal builds (directions only, hits/morale/immunity/lives POKEs).

| Build vs original .z80 | All | Quiet third | Busy third | Worst 20 updates | Interrupts / s |
|---|---:|---:|---:|---:|---:|
| Default 1.1 (ac511637) | -0.18% | -0.50% | -1.34% | +5.27% | 39.05 / 39.31 |
| Enhanced 1.1 (e80898f3) | +1.57% | -0.25% | +0.80% | +17.89% | 39.34 / 39.31 |
| Native NEX (no hooks) | +0.11% | +0.00% | -1.16% | +6.32% | 39.33 / 39.31 |

1.0: +0.28 / +0.26 / +0.53%. AY data writes 598 / 600 per second; longest interrupt gap 40.5 ms in all. The worst-window spread comes without hooks too: the jungle's random numbers add R at every interrupt (0x6882), so any timing change changes the game; the per-window rule needs lockstep and stays open.

Copy time (JNext, 3.5 MHz T from the copy's entry to the picture shown, median / max; window 92.2K T a whole copy): jungle 72.3K / 92.1K default, 79.8K / 92.1K Enhanced; bunker 74.5K / 124K and 86.5K / 125K (1.0 medians: part copy 74.4K, whole 79.6K); 3D jungle 73.2K / 90.9K and 78.8K / 125K; water ambush 54.0K / 134K and 54.1K / 202K. The water ambush is the largest picture (up to 29 / 51 sprites): its tile build runs past two frames (Enhanced 25 of 66 copies) and loses interrupts. Game handler runs in 384 frames of cut 21900: native 384, 1.0 364, default 356, Enhanced 337 (45 of 46 lost in the tile build), so that scene runs about 7% (default) and 12% (Enhanced) slow. Fix options: run the handler for each interrupt lost beyond the original's window at the copy's end, or fewer two-half tiles there.

## Trainers

All seven options are original-game checks from round 1, joined by effect across sections (bank-addressed for the stored overlays). `nexclash/platoon.py TRAINERS` checks every original byte against the target.

| Option | POKEs (pok bank, address) | Basis |
|---|---|---|
| Infinite ammo | 8:0x7923-24, 6:0xC8AE (tunnel 0x79AE), 3:0xC809 (final 0x7909) | Jungle 16 combinations; tunnel firing held ammo 144 against 66; final held 137. |
| Infinite grenades | 8:0x79A7 | Jungle combinations. |
| Infinite hits | 8:0x7A37, 6:0xC69A, 6:0xCAEE, 6:0xD3C3 | Jungle, tunnel (0 against 2-3), bunker. |
| Infinite morale | 8:0x818E, 6:0xC1C5, 6:0xC3FA, 6:0xD9E0 | Jungle, tunnel and bunker (held 29,850). |
| Infinite time | 3:0xC218 (0x7318) | Final timer held either start value. |
| Barnes falls in one hit | 3:0xC041 (0x7141, 5 to 1) | New. One hit, victory 325 frames earlier. |
| Five-minute airstrike | 3:0xC04B (0x714B, 2 to 5) | New. All eight final combinations reached victory. |

Dropped: the short 128K file's three entries, "Harmless Tunnel Enemies" (skips the encounter). Held: jungle lives and immunity (overstated names), bunker ammo, final hits, morale and immunity. All 128 combinations rebuild the base NEX plus exactly their POKEs from the NXC (`r2/combos.py`). In-play effects on the release build: not separately replayed.

## Hardware checklist

- Boot from the nxc menu with the TOSEC file beside the patch, line 9 off and on: loading picture while patching, key press, first screen, title, first scrolling jungle. DivMMC automap off.
- Colours in both looks as the paintings show them: faces, hands, packs, rifles, hats; nothing coloured past a black edge; holes see-through; legs follow the body; the same colours over any scenery; overlaps per pixel; bunker attackers as drawn.
- Jungle with enemies: figures behind trees (cell-clipped as in the original), shots, no stray or stuck pieces at the screen edge.
- After "YOU'RE HIT", a message or the bunker's flare: no figure from before the pause and no old flare.
- The water ambush: the largest picture, built without tearing; it runs slower than the original (see "Timing").
- Game over, the title (HISCORE), a second game after the 3D jungle: the jungle figures in their own shapes and colours.
- Get hit: the squad panel shows no sprites; after choosing a soldier the figures return.
- Tunnel rooms and crosshair, the map, light and dark bunker, 3D jungle and temple: no flicker or tearing.
- Music and effects at the original pace; cheats singly and together in both looks; death and the ending.

## Lessons

- [card patch.pixel-ownership §Use / do not use] A game whose figures reach a buffer it rebuilds every update only through masked draws needs no owner plane: rerun the game's own routine on scratch planes (on the card since 1.0).
- [local: per-pixel colours on rerun planes] 1.1 runs the routine once per state bit over graphic copies whose image bytes hold that bit (masks unchanged) and adds an opacity plane so the copy scans one plane. The card is at its 600-word budget: the method lives in "Design" here, which the card points to.
- [card patch.pixel-ownership §Failure lookup] Planes need checking against the game's buffer (1.0: wrong slot-7 graphics and ghosts passed a sprites-only check; row on the card).
- [local: check opaque states against the opacity plane] A section start that left an IMG page at slot 6 cleared into it and fed P4 from it, invisible to the sprite check; `platoon.jnext_pictures` counts `opacity!` and `unknown_states!` at every copy.
- [local: Platoon's random numbers add R at each interrupt] Two builds diverge at the first update; per-window pace comparisons then measure game divergence, so compare with the native NEX and report the spread.
- [local: the game fills its IM 2 table at start] Hook state in the table's unused bytes must be zeroed at the first hook, not at build time; the alt ROM is read-only (variables at 0x3D00 hung the first draw).
- [local: hlib_pace windows that span a frame] Tick the window inside long waits, or the line count wraps unseen.
- [local: saved inputs on the stack with interrupts on] An interrupt while SP is inside the hook's saved inputs overwrites them before the next run; keep a copy apart and copy it back before each run.
- [local: a pause with no copy] Draws before a hit or message pause are rebuilt, not shown; clear the planes at a draw 6 or more interrupts after an uncopied one.
- [local: scan as few planes as show every pixel] 1.0: states with a 0 in P0 or P1 (three planes made the copy late, +2.07%). 1.1: the opacity plane alone; P0-P3 read per touched tile.
- [local: palette halves by tiles, not pixels] Homes chosen by pixel share split the bunker's attackers over both halves (23.5 patterns a copy, picture at 121K T); weighting by the tiles each kind fills and shares (archive counts) keeps them one sprite a tile (86.5K T).
- [local: section start] Clearing the whole buffer area and copying every section's graphics into six planes cost 165K T a section start; clear only where PO has a figure byte, copy only when another section's graphics are there.
- [local: the water ambush loses interrupts] Its tile build runs past two frames (16 colours on the sheet, more than one half): 28 (default) and 47 (Enhanced) handler runs lost in 384 frames, 1.0 20. Next: run the handler at the copy's end for each interrupt lost past the original's window.
- [none: no new finding; the IFF fix followed the card]

## Technique use

- patch.pixel-ownership: helped: the rerun of the game's masked routine; 1.1 runs it once per state bit over graphic copies with an opacity plane ("Design").
- patch.pace-limiter: helped: the copy window and the plane runs' debt; it repays time, not lost interrupts (water ambush).
- verify.update-locked-pace: helped: whole run and thirds in the jungle; scene interrupt counts measured separately (cut 21900).
- verify.frame-layer-capture: helped: flicker in both looks and the `.jns` sprite decoding of the picture check.
- detect.pacing-structure: used: the wait at 0x69CB, the copy with interrupts off and its handler call at 0x8186.
- patch.iff-safe-read: helped: second LD A,I in drawrest after an off reading (hlib_iff.asm included; rom_end 0x3305 -> 0x330A).

## Lesson use
- [none: no shared lesson read for this fix; the card was enough]

## Friction

- reuse: [local: survey, rzx.trace, nextboot, nxc, coloursheet (changes, wide palette), recolour, JNext pace / flicker / soak and the hook library were used as they are.]
- retries: [local: JNext hangs and lost interrupts in the first 1.1 hooks (read-only alt ROM variables, a stack overwrite at the plane return, DI windows over the /INT pulse); each found from JNext logs at the hook symbols.]
- environment: [local: a private OverSpec copy needs `assets/` and `themes/` beside it; after patching the game waits for a key; tunnel and bunker were reached by putting archive states into the menu-started game over ZRCP.]
- hand-rolled: [local: cut and section checks in both looks, copy-time profile, interrupt counts, OverSpec ZRCP state injection (session scratch).]
- scratch: [local: probes stay in the session scratch; the 1.0 ones in the pilot run folders r2/ and r3/.]

## Stage log

2026-11-28, stage 0. One intake session. Coverage open at the village trap. No release stamp.
2026-11-29, stages 1-3. Engine, NXC, JNext picture, pace, flicker and soak checks, test copy. `selftest.py --game platoon --verify --stamp` passed and stamped (sprite NEX d31b5731).
2026-11-29, stage 4 (colours). One colour per kind on three colour planes; the plane-against-buffer check found five faults 1.0 shares (fixed); host replay, 23 JNext runs, a 24,000-frame route, pace, flicker, soak, cheats, OverSpec; verified and stamped (sprite NEX 56a5bda3). Whole-module reads: `nexclash/platoon.py` and `asm/platoon_hooks.asm` (both rewritten in part).
2026-11-30, stage 4 (colours round 2, 1.1). Per-pixel colours from two paintings on six planes, shaded default and Enhanced colours, recolour; host replay in both looks, 22 JNext runs, negative controls, pace, flicker, soak, 384 menu combinations, OverSpec from the menu; the opacity check found a section-start slot fault (fixed); verified and stamped (sprite NEX 55c94a6a). Whole-module reads: `nexclash/platoon.py` and `asm/platoon_hooks.asm` (rewritten).
- 2026-12-10: drawrest reads the interrupt state twice (card patch.iff-safe-read); five outputs have new MD5s, replay re-run; audit entry removed.
