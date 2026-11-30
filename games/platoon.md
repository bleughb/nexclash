# Platoon (Ocean, 1988, 128K)

## Next session

Stage 4 (colours round, 2026-11-29), release candidate 1.0 with the owner's per-kind colours on branch `add-platoon` (uncommitted engine changes on top of `6329752b`: `asm/platoon_hooks.asm`, `nexclash/platoon.py`, the profile, this file, the record, the pixel-ownership card). Test the owner's copy in `/home/jon/nxc-test/Platoon 1.0 test/` on a physical Spectrum Next and follow the hardware checklist below. Open items: the pace gate's per-window rule (every 20-update window within 2%) cannot be shown while Platoon's random numbers follow the exact timing (see "Timing"); the bunker's part copies take longer than the original's copy, as in 1.0 (see "Timing"); the village booby-trap path (0x7A93) has no recording; the horizontal effect, the flat ground object and the arms-raised figures never appeared in a recording or run. The release NXC is `Platoon.nxc`, MD5 `4e8e0af4bc05cee196207492b9d5fd5b` (sprite NEX `56a5bda3edc748353b902a9f65b2ef7c`, with the loading picture `12e1be58b8e6cee053261ff5e1116bd5`).

## Intake and reachability

The archive played all 38,624 frames without desync and reaches the honourable discharge. The 128K program exchanges three overlays byte for byte at 0x7100-0xE67F with banks 3/4 and 6/7: section 0 (jungle), 1 (tunnel, rooms, light and dark bunker), 2 (3D jungle). The game's table at 0x704B / 0x704C says which overlay is loaded and which is in banks 3/4. In the original target overlay 0 is in place, overlay 1 is stored from bank 6 and overlay 2 from bank 3. Nine supplementary recordings (723 frames) cover the squad panel and eight figure calls the archive missed. The village booby-trap CALL at 0x7A93 (overlay 0, object type 0x0F) has no recording; owner decision 2026-11-29: ship without it.

## Target, loading and boot

The TOSEC Ocean [128K] snapshot (MD5 `d797e389ac1885bda1fda3998fbacf6e`) equals the RZX start in all eight RAM banks; it waits for a key at 0xFE00 with interrupts off and the game sets up its IM 2 table (0xFE00-0xFF00 filled with 0xFD, PC 0x6813) when a key is pressed. The [48-128K] TZX supplies the loading picture (MD5 `fbd7815d275e476af3afa86d275f8060`, staged as `loading.scr`). The start-up tail is 53 bytes at 0x8C00 (write-first over the whole archive); the printer buffer is restored after NEXLOAD. Both boot models pass with zero differences, DivMMC automap off.

## Design (release 1.0)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/platoon.json)

Owner's standing decisions: every masked figure a hardware sprite, black lines, no outline, timing and screen reads unchanged, 128-sprite set-up, automap off, trainers off. Platoon's figures have no colour of their own (the original shows each figure pixel in its 8x8 cell's ink or paper). Owner decision 2026-11-29: one colour per kind of figure, as the proposal sheet "Figure colours - Hysteria and Platoon" paints them, each figure's black detail and mask holes black (`nexclash/platoon.py` COLOURS, KINDS0/1/2, POSE, SHOT, SMALL; the sheet's pixels give one colour per kind, checked against its layout):

| Kind | Colour | Kind | Colour |
|---|---|---|---|
| Squad soldier (jungle and 3D jungle) | bright green | Tunnel rifleman | bright red |
| Jungle patrol | bright red | Close attacker | bright magenta |
| Villager | bright cyan | Water ambush | bright red |
| Concealed sniper | bright red | Tunnel projectile | bright yellow |
| Tripwire | bright yellow | Tunnel impact | bright white |
| TNT box | bright cyan | Bunker attacker (ink only, as drawn) | bright red |
| Flat ground object | bright cyan | Bunker flare | bright yellow |
| Horizontal effect | bright white | Arms-raised figure | bright green |
| Blast (village trap too) | bright yellow | Jungle runner | bright red |
| Jungle round | bright white | Barnes | bright magenta |
| Sight | bright white | Final blast, thrown grenade | bright yellow |
| | | Final round | bright white |

Kind of a draw: overlay 1 and 2 draws by graphic id (overlay 1 ids 04-09 are the rifleman and, in the bunker's OR mode, the attacker: both red); overlay 2 small figures by graphic pointer (0x8D97 round, else grenade); jungle draws in a pose list by the list's caller (0x724D squad; 0x82D3 the opponent: villager when 0x5F9C is set, else patrol or sniper), so the legs the three share follow the body and a falling villager stays cyan; direct jungle draws (tripwire 0F, TNT 33, blasts 34-37, sniper hatch 3B) by id. Every id of the three graphic tables (63, 38 and 57) and the four small pointers is on the sheet; nothing else is drawn as a figure.

**Frame structure.** Each update restores scenery cells into a threaded back buffer (rows of screen address, 32 bytes, return address; 0xE5CE-0xFCEB), draws the figures into it with masks, waits for an interrupt (0x69CB) and copies the buffer to the screen with interrupts off (about 92,170 T, missing one interrupt; a fake handler call at its end replaces it). Writer census over seven 240-frame cuts: every update is "restore, then masked draws"; the bunker's gauge (0x87F0-0x8821) and marks (0x870D) are drawn after the figures but never over figure bytes in the cuts.

**Draw hooks** (`asm/platoon_hooks.asm`, code in alt ROM image 1 at 0x2000-0x32C3; the game reads only ROM 0x0000-0x057B). The game's own routine runs four times: on the real buffer at the caller's speed with the entry registers (the original draw and time; the screen stays the original's, and the hook returns run 1's registers), then at 28 MHz with MMU slot 7 mapped to each of three colour planes P0-P2 (buffer area 0xFF). A pixel's plane bits are its state: 7 transparent, 0 black, and the section's colours take 1, 2, 4, 5, 6 (white 1, red 2; jungle green 4, cyan 5, yellow 6; tunnel and bunker magenta 4, yellow 5; 3D jungle green 4, magenta 5, yellow 6), each with a 0 in P0 or P1. A plane whose bit is set in the draw's colour gets the routine as it is, the others the routine with its image OR switched off (old AND mask; switched bytes `SWITCHED`, checked at build): the image is never on a set mask bit (all 1,135,043 archive stores), so the last image over a pixel sets its colour and mask holes go black, later draws over earlier ones per pixel. Overlay 1's self-modified OR mode (0x8C1F = OR C) gives ink without black, as in the original; its switched form is old, OR (HL), XOR (HL) = old AND NOT image. The inputs are kept apart (0xFE88) and copied back before each run: with interrupts on, an interrupt while SP is inside the saved inputs on the stack overwrites them (1.0 kept them on the stack only). Each section start copies the section's graphics from 0xE000 up to its buffer (0xE624, 0xE634, 0xE5CE) into all three planes: the routines read graphics through slot 7 (overlay 1's water ambush 0xDC7A-0xE633, the jungle's opponents and sniper to 0xE563, overlay 2's figures); 1.0 copied 0xE000-0xE5CD for overlay 2 only. A draw 6 or more interrupts after an uncopied one clears the planes first (`newcyc`): the game left those draws unshown (a hit, a message) and rebuilds its buffer; 1.0 showed them as ghosts for one picture. The bunker's copies alternate between the whole buffer (0xE634, rows 0-143) and its lower part (0xEC88, rows 40-143): a part copy clears the planes of the rows it leaves out (`stale`), as the game restores the flare drawn there before the next whole copy (archive: 208 such figure bytes, none still on show at the next whole copy); 1.0 showed the old flare as a ghost at the next whole copy. A new game (the game refills its IM 2 table and the hook state is zeroed) counts as a section start: after the 3D jungle 1.0 kept overlay 2's graphics in the planes for the next game's jungle. Sites: 0x82F9 (jungle figures, both directions), 0x7BF9 (jungle shots: the original end-of-shot cell test stays, the draw loop 0x7C0B is hooked), 0x8BA6 (overlay 1), 0x84ED / 0x8659 / 0x7A6A (overlay 2 normal, mirrored and small figures). One opaque scenery writer draws after the figures and over them: the bunker's nine-row column (0x8523 LDI loop, hook at 0x851F) runs as the original and then clears its bytes from both planes, so the figure stays behind it. An interrupt during a plane run arrives through the plane's own vector (0xFDFD) at `isr_w`, which runs the game's handler on the game page and stack and maps the plane back. Overlays 1 and 2 are patched in the banks they are stored in; the exchange carries the hooks.

**Copy hook** (0x812A, 0x8A7C, 0x88E4). With interrupts off as in the original: scan P0 and P1 (a row test pops 32 bytes with SP), build one 4-bit pattern per touched 16x16 square through the section's state table (pages 40-42: three plane nibbles to four pixels), upload into the hidden pattern half, publish the sprites and copy the buffer at 28 MHz in the bottom border (or at once from the beam's row when late), then wait until the original copy would have ended (pace window, target rows x 40 sixteenths of a line: 92,170 T for 162 rows in JNext, less the debt of the plane runs: run 1's lines x 5 sixteenths plus 14 per draw). The first copy of a section empties the planes (figures drawn just before a section change are never shown, as in the original). Sprites go off at the squad panel (0x856C) and after 8 frames without a copy (0x6876 handler hook). Hook state lives in IM 2 table bytes 0xFE40-0xFE7F (only 0xFEFF/0xFF00 are read, bus 0xFF), zeroed once after the game fills the table.

DMA / DDMA (docs/DDMA.md): not used. The plane runs and the state expansion are bitwise per pixel; the 5,184-byte copy is 162 separate 32-byte rows. The hook-library DMA backend needs writable packets, which the alt ROM image cannot hold. CPU at 28 MHz fits the window (JNext, 476 jungle copies): tiles ready at median 41.1K T (max 64.3K), picture shown by median 55.8K T (max 79.1K) of the 92.2K T window. A three-plane scan made it 49.7K / 92.2K T and missed interrupts (pace +2.07%, a 60.8 ms gap): the states now leave P2 out of the scan.

## Verification

| Check | Result |
|---|---|
| Split and colours, archive (host replay, `platoon.verify`) | 38,624 frames, 1,135,043 masked stores (none with image on a set mask bit), 6,904 copies, 3 section starts, 1 new draw cycle (the sniper before the tunnel): every store follows its routine's formula; each draw's kind from its inputs (19 kinds drawn: 7,518 squad, 2,006 patrol, 414 villager, 22 sniper, 346 tripwire, 14 TNT, 4 blast, 1,196 rounds, 2,746 sight, 510 rifleman, 164 close attacker, 110 water ambush, 2,727 bunker attacker, 34 flare, 641 runner, 95 Barnes, 59 final blast, 60 grenade, 640 final round; none off the sheet); at every copy each of 2,838,794 image and 1,967,881 black pixels has the last draw's state and the planes composed over the replaced bytes give the game's buffer, zero wrong; no cleared figure byte still on show. 1,928 figure bytes stay in cells the game never restores; they remain on the ULA as in the original. |
| Split, nine supplementary recordings | All pass (723 frames, zero wrong). They start mid-game from their own snapshots, so they stay out of the record's verify list (the boot tail at 0x8C00 is live data there). |
| Sheet against the engine (r3/sheetcheck.py) | All 24 kinds' painted colours equal COLOURS; all 162 table entries and every sheet part agree; the 19 parts the sheet shares between kinds are told apart by the pose's caller and 0x5F9C (jungle) or share a colour (overlay 1 ids 04-09). |
| JNext pictures, colours build 56a5bda3 | 23 runs: 21 archive states (jungle 700, 4250, 10000, 15040, 16400, 17540, 18120, 19040; tunnel 19540, 21000, 21900 water ambush, tunnel recording frame 170; bunker 27500, 27797 and 28826 with flares, 29000, 32000; 3D jungle 34000, 34500, 36890, 37000), the jungle's end into the tunnel (frame 19200, Y and fire) and a game after the 3D jungle's game over (frame 38300): 1,243 pictures, 909,970 figure pixels, 3,506 draws: zero wrong sprite pixels, zero plane pixels against the game's buffer, every draw's colour its kind's; most sprites 29. Plus jungle play from the TOSEC target in the unit tests (54 pictures, 155 draws) and a 24,000-frame route from the title through two game overs, the title and second and third games: plane against buffer at all 4,854 copies (2,917,723 figure pixels, 4 new draw cycles), zero disagreeing. Sprite palette equals the ULA palette for black and the 6 colours. |
| Each kind over other scenery (r3/kindshots.py) | 17 kinds whose colour was unique in a picture: up to 8 cell colour pairs under them (squad 6, patrol 5, villager 4, blast 4, round 4, sight 8, close attacker 3, bunker attacker 5, runner 5, grenade 3), zero sprite pixels in a cell's colour inside their boxes. The sniper hatch, the tripwire and the flare stay on one scenery colour; the tunnel impact shared white with the sight in its pictures; the horizontal effect, flat ground object and arms-raised figures never appeared. |
| Faults 1.0 shares, found by the plane check and fixed | Slot-7 graphics (water ambush 0xDC7A-0xE633, the sniper's last rows, a jungle after the 3D jungle) read from stale or filled plane bytes; ghosts of draws left unshown by a pause (before the fix: 202 and 98 pixels in two 3D jungle runs) and of the bunker's flare at the next whole copy (40 pixels a flare); saved inputs on the stack open to an interrupt between runs; a new game kept the last section's graphics (600 pixels in the game after the 3D jungle). 1.0 itself on the water ambush cut: planes disagreed with the buffer in 2 of 64 copies (218 pixels). |
| Guards | Every site, copy exit, switched byte and the overlay 1 mode byte refuses a changed byte (33, unit tests). |
| Negative control | Squad and patrol colours exchanged and the state table rotated: 54 wrong draw colours and 5,254 wrong sprite pixels (unit tests, JNext). |
| Boot | Plain and sprite builds: zero differences in both boot models, automap off. |
| Flicker (JNext, frames 1300-1599, 53 updates) | Zero out of step on screen (2 at the frame edge only), zero vanished figures, zero one-frame transients or attribute flashes. 1.11 picture changes per update against the original's 1.45 (it draws down the screen). |
| Soak (15 min, immortal builds, direction input) | No freeze, loop or crash; 1,684 and 1,698 distinct pictures of 1,801; 39.8 and 39.7 interrupts and 596 AY writes per second in both. |
| Cheats | The NXC's 128 combinations rebuild the base build plus exactly their POKEs (r2/combos.py). |
| OverSpec | From the nxc menu: menu (7 cheats, option 8 on), the loading picture while patching, title, jungle play in the colours, the squad panel without sprites. |

## Timing

`python -m nexclash.pace`, 600 updates keyed to the jungle copy (probe 0x812A), profile with directions only and the checked hits/morale plus archive immunity and lives POKEs in both builds so play continues (the squad panel stops update-keyed input).

| Build vs control (colours build, immortal d3d8da64) | All | Quiet third | Busy third | Worst 20 updates | Interrupts / s | Longest gap |
|---|---:|---:|---:|---:|---:|---:|
| Sprites vs original .z80 | +0.28% | +0.26% | +0.53% | +13.83% | 39.33 / 39.31 | 40.5 / 40.5 ms |
| Native NEX vs original .z80 (no hooks) | -0.43% | +0.00% | -1.51% | +6.45% | 39.25 / 39.31 | 40.5 / 40.5 ms |
| Sprites vs native NEX | +0.72% | +0.38% | +1.26% | +16.67% | 39.33 / 39.25 | 40.5 / 40.5 ms |

1.0 (d31b5731): -0.18 / +0.63 / -1.07%, worst window +6.27%. AY data writes 600 / 600 per second. The worst-window spread comes without any hooks too: the jungle's random numbers add R at every interrupt (0x6882; R is zeroed at 0x811B and counts the 0x69CB poll), so any change of timing changes the game, and which window is worst moves with it. A lockstep check on the seed (0x6D61) fails at the first update even between two Next builds. The whole run and each third are within 2%; the per-window rule needs lockstep and stays open.

Bunker (JNext, archive cut 29000, 3.5 MHz T from the copy's entry): the part copy (0xEC88, 117 rows, the original copy about 66.7K T) shows its picture at median 74.4K T (1.0: 74.5K T); the whole copy (0xE634, 162 rows, 92.2K T) at 79.6K T (1.0: 86.4K T). The part copies were already over the original's time in 1.0. A bunker pace run from that cut is not a measure: the native NEX alone diverges by +3.18% (quiet third +13.2%), and the sprite build's run restarted the bunker ("YOU ARE IN A DUGOUT AT NIGHT") with the game's own 7 frames of interrupts off (the archive has the same gap at frame 27,589), which the original's run did not.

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
- Colours: every kind in its colour (table in "Design") in every section, the same over any scenery; legs follow the body (green squad, red patrol, cyan villager, a falling villager cyan); overlaps per pixel (the sight over the swimmer, soldiers face to face); bunker attackers red silhouettes.
- After "YOU'RE HIT", a message or the bunker's flare: no figure from before the pause and no old flare at the top of the bunker.
- Game over, the title (HISCORE), a second game after the 3D jungle: the jungle figures in their own shapes and colours.
- Get hit: the squad panel shows no sprites; after choosing a soldier the figures return.
- Tunnel rooms and crosshair, the map, light and dark bunker, 3D jungle and temple: same look, no flicker or tearing.
- Music and effects at the original pace; cheats singly and together; death and the ending.

## Lessons

- [card patch.pixel-ownership §Use / do not use] A game whose figures reach a buffer it rebuilds every update only through masked draws needs no owner plane: run the game's own routine on two scratch planes (0x00 and 0xFF) and read image and opacity from them. Added to the card.
- [local: Platoon's random numbers add R at each interrupt] Two builds diverge at the first update; per-window pace comparisons then measure game divergence, so compare with the native NEX and report the spread.
- [local: the game fills its IM 2 table at start] Hook state in the table's unused bytes must be zeroed at the first hook, not at build time.
- [local: hlib_pace windows that span a frame] Tick the window inside long waits, or the line count wraps unseen.
- [card patch.pixel-ownership §Use / do not use] One colour per kind from the game's own masked routine: three planes hold a per-pixel state; planes whose bit is clear get the routine with its image OR switched off. Needs the image never on a set mask bit (checked per store). Added to the card.
- [card patch.pixel-ownership §Failure lookup] A rerun renderer needs its planes checked against the game's buffer in the emulator: 1.0's check (sprites against planes) passed with wrong graphics in slot 7 (water ambush, sniper tail) and with ghosts of draws the game never showed. Row added, and the validation gap names it; `platoon.jnext_pictures` now checks planes against the buffer at every copy.
- [local: saved inputs on the stack with interrupts on] An interrupt while SP is inside the hook's saved inputs overwrites them before the next run; keep a copy apart and copy it back before each run.
- [local: a pause with no copy] Draws before a hit or message pause are rebuilt, not shown; clear the planes at a draw 6 or more interrupts after an uncopied one (recordings: draws of one cycle are at most 2 interrupts apart).
- [local: choose states for the scan] The copy scan reads only the planes that show every touched pixel: states with a 0 in P0 or P1 (five colours a section here). Three planes made the copy late (pace +2.07%, a 60.8 ms interrupt gap).

## Technique use

- patch.pixel-ownership: corrected: two scratch planes instead of the owner plane (the game rebuilds its buffer every update); colours round: three colour planes with switched image OR, amended with three failure rows.
- patch.pace-limiter: helped: the copy window and the plane runs' debt (lean hlib_pace).
- verify.update-locked-pace: helped: whole run and thirds; the per-window rule needs lockstep this game cannot give.
- verify.frame-layer-capture: helped: the flicker run and the `.jns` sprite decoding of the picture check.
- detect.pacing-structure: used: the wait at 0x69CB and the copy with interrupts off.

## Friction

- reuse: [local: survey, scan, rzx.trace, nextboot, nxc, JNext pace / flicker / soak and the hook library were used as they are.]
- retries: [local: the first copy window waited a whole frame for the border and held interrupts 81 ms; late pictures are now shown at once from the beam's row.]
- environment: [local: the pace profile must avoid inputs that open the squad panel; update-keyed input never closes it.]
- hand-rolled: [local: writer census, per-update composition and the JNext picture check; the composition check is now `platoon.verify`, the picture check `platoon.jnext_pictures`.] Colours round: kind census, sheet check, cut-state runs, long route plane check, kind captures (pilot run folder r3/).
- scratch: [local: probes and logs stay in the pilot run folders r2/ and r3/.]

## Stage log

2026-11-28, stage 0. One intake session. Coverage open at the village trap. No release stamp.
2026-11-29, stages 1-3. Engine, NXC, JNext picture, pace, flicker and soak checks, test copy. `selftest.py --game platoon --verify --stamp` passed and stamped (sprite NEX d31b5731).
2026-11-29, stage 4 (colours). One colour per kind on three colour planes; the plane-against-buffer check found five faults 1.0 shares (fixed); host replay, 23 JNext runs, a 24,000-frame route, pace, flicker, soak, cheats, OverSpec; verified and stamped (sprite NEX 56a5bda3). Whole-module reads: `nexclash/platoon.py` and `asm/platoon_hooks.asm` (both rewritten in part).
