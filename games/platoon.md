# Platoon (Ocean, 1988, 128K)

## Next session

Stage 3, release candidate 1.0 on branch `add-platoon` (source `e0be202b` plus this round's engine files). Test the owner's copy in `/home/jon/nxc-test/Platoon 1.0 test/` on a physical Spectrum Next and follow the hardware checklist below. Open items: the pace gate's per-window rule (every 20-update window within 2%) cannot be shown while Platoon's random numbers follow the exact timing (see "Timing"); the village booby-trap path (0x7A93) has no recording. The release NXC is `Platoon.nxc`, MD5 `2231023551c9dc65fce329f8cad4c2b0` (sprite NEX `d31b573178b5bc2587e62fc81525aace`).

## Intake and reachability

The archive played all 38,624 frames without desync and reaches the honourable discharge. The 128K program exchanges three overlays byte for byte at 0x7100-0xE67F with banks 3/4 and 6/7: section 0 (jungle), 1 (tunnel, rooms, light and dark bunker), 2 (3D jungle). The game's table at 0x704B / 0x704C says which overlay is loaded and which is in banks 3/4. In the original target overlay 0 is in place, overlay 1 is stored from bank 6 and overlay 2 from bank 3. Nine supplementary recordings (723 frames) cover the squad panel and eight figure calls the archive missed. The village booby-trap CALL at 0x7A93 (overlay 0, object type 0x0F) has no recording; owner decision 2026-11-29: ship without it.

## Target, loading and boot

The TOSEC Ocean [128K] snapshot (MD5 `d797e389ac1885bda1fda3998fbacf6e`) equals the RZX start in all eight RAM banks; it waits for a key at 0xFE00 with interrupts off and the game sets up its IM 2 table (0xFE00-0xFF00 filled with 0xFD, PC 0x6813) when a key is pressed. The [48-128K] TZX supplies the loading picture (MD5 `fbd7815d275e476af3afa86d275f8060`, staged as `loading.scr`). The start-up tail is 53 bytes at 0x8C00 (write-first over the whole archive); the printer buffer is restored after NEXLOAD. Both boot models pass with zero differences, DivMMC automap off.

## Design (release 1.0)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/platoon.json)

Owner's standing decisions: every masked figure a hardware sprite, the game's colours and black lines, no outline, timing and screen reads unchanged, 128-sprite set-up, automap off, trainers off. Platoon's figures have no colour of their own: the original shows each figure pixel in its 8x8 cell's ink (image bits) or paper (mask bits clear). The sprites keep exactly those colours, so 1.0 looks like the original; the Enhanced round recolours the sprites.

**Frame structure.** Each update restores scenery cells into a threaded back buffer (rows of screen address, 32 bytes, return address; 0xE5CE-0xFCEB), draws the figures into it with masks, waits for an interrupt (0x69CB) and copies the buffer to the screen with interrupts off (about 92,170 T, missing one interrupt; a fake handler call at its end replaces it). Writer census over seven 240-frame cuts: every update is "restore, then masked draws"; the bunker's gauge (0x87F0-0x8821) and marks (0x870D) are drawn after the figures but never over figure bytes in the cuts.

**Draw hooks** (`asm/platoon_hooks.asm`, code in alt ROM image 1 at 0x2000-0x2B52; the game reads only ROM 0x0000-0x057B). The game's own routine runs three times: on the real buffer at the caller's speed (the original draw and time; the screen stays the original's), then at 28 MHz with MMU slot 7 mapped to plane Z (buffer area 0x00) and plane F (0xFF). Z ends as the image bits, F as mask OR image, later draws over earlier ones; overlay 1's self-modified OR mode (0x8C1F = OR C) gives ink without black, as in the original. Sites: 0x82F9 (jungle figures, both directions), 0x7BF9 (jungle shots: the original end-of-shot cell test stays, the draw loop 0x7C0B is hooked), 0x8BA6 (overlay 1), 0x84ED / 0x8659 / 0x7A6A (overlay 2 normal, mirrored and small figures). One opaque scenery writer draws after the figures and over them: the bunker's nine-row column (0x8523 LDI loop, hook at 0x851F) runs as the original and then clears its bytes from both planes, so the figure stays behind it. An interrupt during a plane run arrives through the plane's own vector (0xFDFD) at `isr_w`, which runs the game's handler on the game page and stack and maps the plane back. Overlays 1 and 2 are patched in the banks they are stored in; the exchange carries the hooks.

**Copy hook** (0x812A, 0x8A7C, 0x88E4). With interrupts off as in the original: scan both planes (a row test pops 32 bytes with SP), build one 4-bit pattern per touched 16x16 square from per-attribute nibble tables (16 Next pages, 40-55), upload into the hidden pattern half, publish the sprites and copy the buffer at 28 MHz in the bottom border (or at once from the beam's row when late), then wait until the original copy would have ended (pace window, target rows x 40 sixteenths of a line: 92,170 T for 162 rows in JNext, less the debt of the plane runs: run 1's lines x 5 sixteenths plus 14 per draw). The first copy of a section empties both planes (figures drawn just before a section change are never shown, as in the original). Sprites go off at the squad panel (0x856C) and after 8 frames without a copy (0x6876 handler hook). Hook state lives in IM 2 table bytes 0xFE40-0xFE7F (only 0xFEFF/0xFF00 are read, bus 0xFF), zeroed once after the game fills the table.

DMA / DDMA (docs/DDMA.md): not used. The plane runs and the nibble expansion are bitwise per pixel; the 5,184-byte copy is 162 separate 32-byte rows. The hook-library DMA backend needs writable packets, which the alt ROM image cannot hold. CPU at 28 MHz fits the window: scan median 26K T, tiles ready at 40K T, picture shown by 55K T of the 92.2K T window in JNext.

## Verification

| Check | Result |
|---|---|
| Split, archive (host replay, `platoon.verify`) | 38,624 frames, 1,135,043 masked stores, 6,904 copies, 3 section starts: every store follows its routine's formula and the planes composed over the replaced bytes give the game's buffer at every copy, 4,806,675 figure pixels, zero wrong. 1,928 figure bytes stay in cells the game never restores; they remain on the ULA as in the original. |
| Split, nine supplementary recordings | All pass (723 frames, 136 copies, zero wrong). They start mid-game from their own snapshots, so they stay out of the record's verify list (the boot tail at 0x8C00 is live data there). |
| JNext pictures, final build d31b5731 | Seven starts built from archive states: tunnel 21000, bunker 27500 (with the opaque column), light bunker 29000, dark bunker 32000, 3D jungle 34500 and 37000, jungle 10000; plus jungle play from the TOSEC target in the unit tests. 455 published pictures, 414,146 figure pixels in the seven: zero missing, wrong or extra sprite pixels. The ULA playfield equals the game's buffer except one picture, where the squad panel is drawn after the copy. Sprite palette equals the ULA palette for all 14 colours. |
| Guards | Every site and copy exit refuses a changed byte (unit tests). |
| Negative control | Exchanged ink and paper tables must show wrong sprite pixels (unit tests, JNext). |
| Boot | Plain and sprite builds: zero differences in both boot models, automap off. |
| Flicker (JNext, frames 1300-1599, 54 updates) | Zero out of step on screen (3 at the frame edge only), zero vanished figures, zero one-frame transients or attribute flashes. 1.20 picture changes per update against the original's 1.45 (it draws down the screen). |
| Soak (15 min, immortal builds, direction input) | No freeze, loop or crash; 1,656 and 1,698 distinct pictures of 1,801; 39.6 and 39.7 interrupts and 596 AY writes per second in both. |

## Timing

`python -m nexclash.pace`, 600 updates keyed to the jungle copy (probe 0x812A), profile with directions only and the checked hits/morale plus archive immunity and lives POKEs in both builds so play continues (the squad panel stops update-keyed input).

| Build vs control | All | Quiet third | Busy third | Worst 20 updates | Interrupts / s | Longest gap |
|---|---:|---:|---:|---:|---:|---:|
| Sprites vs original .z80 | -0.18% | +0.63% | -1.07% | +6.27% | 39.29 / 39.31 | 40.5 / 40.5 ms |
| Native NEX vs original .z80 (no hooks) | -0.43% | +0.00% | -1.51% | +6.45% | 39.25 / 39.31 | 40.5 / 40.5 ms |
| Sprites vs native NEX | +0.25% | +0.63% | -0.72% | +8.33% | 39.29 / 39.25 | 40.5 / 40.5 ms |

AY data writes 600 / 600 per second. The worst-window spread is the same without any hooks: the jungle's random numbers add R at every interrupt (0x6882; R is zeroed at 0x811B and counts the 0x69CB poll), so any change of timing changes the game. A lockstep check on the seed (0x6D61) fails at the first update even between two Next builds. The whole run and each third are within 2%; the per-window rule needs lockstep and stays open.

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

- Boot from the nxc menu with the TOSEC file beside the patch: loading picture while patching, key press, title, first scrolling jungle. DivMMC automap off.
- Jungle with enemies: figures behind trees (cell-clipped as in the original), black lines kept, shots, no stray or stuck pieces when figures leave the screen edge.
- Get hit: the squad panel shows no sprites; after choosing a soldier the figures return.
- Tunnel rooms and crosshair, the map, light and dark bunker, 3D jungle and temple: same look, no flicker or tearing.
- Music and effects at the original pace; cheats singly and together; death and the ending.

## Lessons

- [card patch.pixel-ownership §Use / do not use] A game whose figures reach a buffer it rebuilds every update only through masked draws needs no owner plane: run the game's own routine on two scratch planes (0x00 and 0xFF) and read image and opacity from them. Added to the card.
- [local: Platoon's random numbers add R at each interrupt] Two builds diverge at the first update; per-window pace comparisons then measure game divergence, so compare with the native NEX and report the spread.
- [local: the game fills its IM 2 table at start] Hook state in the table's unused bytes must be zeroed at the first hook, not at build time.
- [local: hlib_pace windows that span a frame] Tick the window inside long waits, or the line count wraps unseen.

## Technique use

- patch.pixel-ownership: corrected: two scratch planes instead of the owner plane (the game rebuilds its buffer every update).
- patch.pace-limiter: helped: the copy window and the plane runs' debt (lean hlib_pace).
- verify.update-locked-pace: helped: whole run and thirds; the per-window rule needs lockstep this game cannot give.
- verify.frame-layer-capture: helped: the flicker run and the `.jns` sprite decoding of the picture check.
- detect.pacing-structure: used: the wait at 0x69CB and the copy with interrupts off.

## Friction

- reuse: [local: survey, scan, rzx.trace, nextboot, nxc, JNext pace / flicker / soak and the hook library were used as they are.]
- retries: [local: the first copy window waited a whole frame for the border and held interrupts 81 ms; late pictures are now shown at once from the beam's row.]
- environment: [local: the pace profile must avoid inputs that open the squad panel; update-keyed input never closes it.]
- hand-rolled: [local: writer census, per-update composition and the JNext picture check; the composition check is now `platoon.verify`, the picture check `platoon.jnext_pictures`.]
- scratch: [local: probes and logs stay in the pilot run folder r2/.]

## Stage log

2026-11-28, stage 0. One intake session. Coverage open at the village trap. No release stamp.
2026-11-29, stages 1-3. Engine, NXC, JNext picture, pace, flicker and soak checks, test copy. `selftest.py --game platoon --verify --stamp` passed and stamped (sprite NEX d31b5731).
