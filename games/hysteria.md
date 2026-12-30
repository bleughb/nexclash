# Hysteria (Software Projects, 1987)

Techniques: `patch.pixel-ownership`, `detect.pacing-structure`

## Next session

Stage 4, Hysteria 1.1: the 1.0 figure colours stay the default, byte for byte, and the owner's own painting (2026-11-30) is the "Enhanced colours" menu line, off by default. The painting is `docs/profiles/hysteria_colours.json`; recolour reads a repainted sheet into a new Enhanced build without a rebuild (below). The next test is on a physical 2 MB Next with Enhanced on: the hero's cream skin and black hair and legs over the yellow ground, the grey wall and the green domes; the horses, skeletons, flyers and the Primeval Entity; edges where the owner removed the bright ring (the scenery's own colour now shows there); a skeleton touching the hero; game over and two restarts. Then the same with Enhanced off (1.0).

## Target and startup

The player file is the original `Hysteria (1987)(Software Projects).z80`, MD5 `744a9304515fb959cc2cc2abdef7eb80`: 48K, IM 1, interrupts on, SP $FFCC, at CHOOSE (keyboard read at $818C in the title sound routine). The recording's one segment starts on a 128K machine (PC $FFFF, IM 2, interrupts off, 7FFD $10). Its extracted start, MD5 `d498c9919a8350d1f47d7034c0b829fc`, matches 45,644 of 49,152 RAM bytes; the main loop $8EBF, masked plotter $A0C5, damage $AE28 and contact $95E9 match in TAP, Z80 and RZX. Build from the original Z80; the recording is evidence.

The start-up tail is at $8708, whose bytes are written before they are read on both starts (first by $A6C1). The printer buffer the stub loses is the original's row table (byte i = 4*i AND $E0 below 192, else 0); the retail build regenerates it at start-up. The loading screen is the TAP's block 3 at offset 174 (`hysteria-loading.scr`, MD5 `4bb503bcb4a1c1f5ee5b2492524fd7e8`), used with `build_screen=nex`.

## Feasibility

The recording has 18,952 input frames; the survey traced it to the end without desync. The plotters at $A103 and $A13D write (screen AND mask) OR graphic. Each update draws figures at $8EDE and $8EE1; then $8EE4 repaints the foreground from row data, hiding earlier figure bits (20,625 over 8,545 passes), and draws a later actor at $A3E6 in the same 152-167 line band, so a fixed front overlay fails. The effect at $A181 (and five matching sites) also reads the screen at $A19F: 11,914 of its bits come only from the sampled screen, so art and mask alone cannot rebuild it. The main loop waits at $AA5A (interrupts on, R bit 7 cleared, the ISR sets it) with beeper writes inside the wait, and disables interrupts at $8EC2 for drawing. The median update costs 137,534 T.

## Design and hardware checklist

Keep the original draw order, black linework, screen reads and pace. Every moving figure is a hardware sprite, including pickups and effects, with the 128-sprite setup and DivMMC automap off. Both trainers default off. Since 2026-11-29 each figure kind has one owner-approved colour instead of its screen cell's ink and paper (section "Figure colours"). 1.1 adds the owner's own painting as Enhanced colours, off by default.

On a board, check a figure behind the foreground, the later actor in the same band, the screen-sampled effect, pickups, HUD, stage changes and returns to the title. Compare the original colours, black lines, update cadence and beeper. Check loader progress, DivMMC startup and the two trainer switches. The emulator checks below cover the recorded route. Board testing and scenes outside the recording remain open.

## Ownership and border publication

The native game draws to its own bank 5 and reads it back. Fifteen guarded hooks (plotters, projectile, foreground, glyphs, erases, presentation) record which bits belong to figures. A masked plot's graphic bits claim pixels even where the mask keeps the screen; scenery clears them. Sprite index 0 is transparent and both ULA blacks are index 1. Two banks of 64 pattern numbers let the next picture be prepared while the last is shown (at most 57 used); transfers run between raster lines 257 and 281. The independent verifier uses the shared OwnerPlane, sprite_tiles and sprite_changes with the native row events. Across the recording both cores matched game PC, SP, IFF, R and screen CRC at every boundary, and made the same 3,230,684 screen reads and 35,942,121 writes.

## Timing

The original waits at $AA5A with interrupts enabled and can write the beeper inside that wait. It disables interrupts at $8EC2 for drawing. Rounds 3 to 7 (2026-11-28) moved the renderer's work into native time. The scroll samples the raster once inside the native scroll, whose three branches keep their durations of 254,208, 259,616 and 266,296 ticks. Native drawing runs at 28 MHz. The build projects the original duration from live game data, using 48K and 128K contention tables and the hit effect's 288 contended accesses. It then waits for an absolute CTC target. Picture preparation spends the saved time and settles before the native wait. On-chip bank 7 holds the clock code and its stack. The level opening runs 896 of the 1,152 XOR iterations at turbo and returns the last 256 to the original loop. Round 7 matched both 1,200-field retail routes (443 pictures, 746 IRQs, every beeper event) and the full recording. Game over stayed late until round 8. The per-round measurements are in the private run reports (rounds 3 to 7).

## Round 8 release

Game over leaves the update through $9D55 and $8F58, before the normal publication at $8F1D. The renderer tests the game's death flag and countdown, restores the twelve deferred native instructions while the last picture is staged, then hands the ULA back to the game for its own printing and music. The next opening retires old slots, clears the 6,144-byte live mask, invalidates cached tiles and rebuilds the first picture (round 7 left a stale slot on 128K update 2,016). Three free-running OverSpec routes of 24,000 fields (retail P, retail O, 128K) each reached game over three times with every update, IRQ and beeper event on its tick and every picture matching. The 128K JNext soak returned to title later, with 245 distinct pictures against the original's 172; that difference remains open.

The release verifier uses the OverSpec classic core, a C compiler, SkoolKit and the recording's own start. Set `NEXCLASH_OVERSPEC_CORE` to the classic source, run `python -m nexclash.hysteria_verify /tmp/hysteria-probe` and set `NEXCLASH_HYSTERIA_PROBE=/tmp/hysteria-probe` for the selftest. For a normal rebuild, stage `hysteria-loading.scr` beside the player's snapshot.

## Figure colours (2026-11-29)

The owner approved one colour per figure kind (`Hysteria_PAINTING_SPRITES.png`, 27 kinds). `docs/profiles/hysteria_kinds.json` keys all 145 atlas figures to a kind and colour; the build refuses an atlas figure without one. The hit shimmer is the warrior's front stencil drawn by the sampled effect at $A184. An owned pixel is black where the native bitmap has ink and the kind's colour elsewhere; the bolt shows its colour on the ink (bright red, owner 2026-11-30). Black-on-black cells stay black. The twelve colours use palette offsets 1 to 12; offset 13 is black on black, written when tracking starts so the setup's interrupt phase is unchanged.

Each draw adds its strip window and colour group to a per-tile list in MMU page 45 (mapped at $C000 while figures are selected and patterns prepared). A cell the newest figure explains exactly uses that figure's coloured piece; other owned bits take the newest listed figure covering them; a two-figure cell is expanded in the majority colour and the other switched with XOR. Mixed tiles reuse their pattern only while a 24-bit hash of the list is unchanged. The ownership strip clear writes with PUSH when interrupts are off. Level ends hand the screen to the native ULA with all slots hidden, as game over does (1.0 hid the TIME FLIES screen: 743 of 1,341 level-end fields differed; all match now). Under the game's COLOUR-ZX81 option ($8AE0 set at CHOOSE) every kind is bright white with its black detail (owner, 2026-11-30); `activate_tracking` latches it each game.

| Check | Result |
|---|---|
| Recording, OverSpec | 18,952 frames, 8,545 pictures, 10,363 IRQs, 79,858 beeper edges, 3 level ends. Event streams match, with a displayed-picture CRC on every level-end field; every owned pixel in its kind colour. |
| Retail, three games | 17,500 fields, 4,513 pictures, 12,921 IRQs, 84,063 beeper edges, 3 game overs. |
| ZX81 option | 14,000 fields, 4,394 pictures, 9,532 IRQs, 53,644 beeper edges, 3 game overs, each pixel white or black. |
| Stock JNext | Pace +0.00% on P, O, recording start and ZX81 P, lockstep to update 442. Flicker 0 out of step, 0 vanished. Soaks: P 117/118, O 182/182 distinct pictures; the recording-start soak differs (238 against 172), as in 1.0 (245). Smallest P wait before a deadline 8,694 master cycles at frame 2,244, where a skeleton touches the warrior (1.0: 55,064); `tools/probes/hysteria/jnext_prep.py` measures it. |

## Enhanced colours (2026-11-30)

The owner painted the Enhanced sheet himself (`Hysteria_Enhanced_PAINTING_SPRITES_painted.png`, 450 x 621, with its layout). The hero has cream skin with black hair and legs; the Primeval Entity, horses, skeletons and the rest carry his colours. He turned the one-pixel ring outside each figure's black edge into the sheet's background grey: those 2,216 pixels, and 5 black edge pixels, are transparent. 48 magenta pixels on two hero frames are his choice and stay. The sheet's checker rejects the grey on a figure pixel; recolour reads it as transparent for this engine (`RECOLOUR['bg_clear']`, an opt-in `bg_clear` in `coloursheet.read` and `changes`). Read back: 2,221 transparent and 1,153 recoloured pixels over the sheet the painting started from, 6,114 map entries.

Build. `nexclash/hysteria_paint.py` keys every atlas pixel as the sheet does (kind/mode/source byte, bit 0 left) and paints the strips. Each figure has one sprite palette: index 1 black, then six base colours at the same indices in every palette, then its own. The hero's eight regular frames use only base colours, so any palette shows them (group bit 0). Twelve palettes hold the 33 colours. A tile whose owners need two palettes gets one sprite for each. The piece table of each strip gives the painted 8 by 8 piece (bit 0: all transparent). The hit shimmer has its own record and strip page: where the sampled screen sets a bit its own ink leaves clear, the pixel is black, as in 1.0. The Enhanced code (`asm/hysteria_enhanced.asm`) replaces the per-kind cell paths in page 45, adds a cell-code page mapped at $2000 while a tile is composed (MMU page 199, otherwise unused colour pieces), and redirects five instructions: the tile maker, the activation (which loads the palettes; under the game's ZX81 option every colour is bright white), the shimmer's record, the list push (a running hash of each tile's figure list), and the bolt's BIT 2,(IY+14). The recording start keeps that byte at $7D76, which the hook read from its own page 30: 1.0 always chose the solid bolt there, harmless while colour came from the screen. The default build contains none of this.

Owned pixels take the colour of the newest figure that covers them. Transparent pixels show the native screen, which has cleared them to the cell's paper: the scenery colour, no ring. Black-on-black cells stay black.

| Check | Result |
|---|---|
| Default build | Sprites `95bfbe00`, loading `c5a8e65c`, plain `b436dd5c`: 1.0 byte for byte. Its verification is unchanged and passes. |
| Recording, Enhanced | 18,952 frames, 8,545 pictures, 10,363 IRQs, 79,858 beeper edges, 3 level ends. 39,636,105 painted pixels match the painting, 1,056,365 transparent, 11,815 black under the shimmer. Every event matches in order, field, PC and value. Until field 17,729 every time matches too; in the final boss scene four updates finish late and the 2,758 later events lag by up to 33,456 master ticks (1.2 ms). |
| Retail, Enhanced | 17,500 fields, 3 games: every event on the original tick, 16,070,126 painted pixels, 660,623 transparent. Smallest wait before a deadline 66,636 master ticks (1.0: 105,107). |
| ZX81 option, Enhanced | 14,000 fields, 3 games: exact, 15,771,188 pixels white or black as painted. |
| Negative controls | The edge pixels made visible again, and the time warrior's holes filled: both refused at the first picture. |
| Stock JNext | Pace +0.00% (P, O), -0.00% (ZX81, recording start) over 600 updates in lockstep, as 1.0. Flicker on P, O and the recording start: 0 out of step, 0 vanished. 15-minute soaks with play and restarts: P no freeze (583/585 distinct pictures); the recording start sits still at CHOOSE a few times in both builds (1.0: 2, Enhanced: 4; the original never), the open 1.0 difference on the 128K start. JNext runs the preparation about 1.6 times slower than OverSpec: on P 11 of 1,178 updates miss their deadline in 4,000 frames (1.0: none). |
| Recolour | The owner's unchanged sheet reads back as the same build byte for byte; the selftest's empty-map build and back again give the build (`recolour = full build both ways`); a 1.0 build is refused. |
| Stamp | `selftest.py --game hysteria --verify --stamp` with the installed probe and NextZXOS ROM3 modelled (`e50ee485`): all five outputs rebuilt and verified, every byte the game runs as recorded. Recording-start builds: default `df01c0f2`, Enhanced `4fe92c90`. |

How it reads at game size (pictures 848, 4,037 and 7,950, 1x and 2x): the hero reads clearly as a person on the yellow ground, the grey wall and the grey dome floor; the horses and flyers read as animals over cyan sky; the Primeval Entity stands out in reds over the green domes. Without the ring a figure's black edge now meets the scenery directly; where a figure passes in front of another, its former ring shows the cell's scenery colour across the figure behind, as the original screen does. The shots and star bursts in pale cyan and cream are small and busy over yellow. Against 1.0 at the same moments the cream warrior is softer than bright magenta over the yellow ground and the grey wall, and a red and gold walker in front of the yellow City gate is harder to pick out (OverSpec, from the loader menu).

## Patch menu

The 1.1 Hysteria.nxc is 291,146 bytes, MD5 `e416e0e83692124e0fe0005373cb5eac`, for the original 48K snapshot, with the tape screen while patching. Menu: two trainers (off), the colour clash fix (on), Enhanced colours (off; colours_by Jon Attree, credit "Enhanced colours: Jon Attree"). All eight selections rebuild exactly: default `c5a8e65c`, `9e008b9c` (energy), `0c592161` (move after contact), `10a7a3df` (both), as 1.0; Enhanced `d0adb0b5`, `5b27244e`, `9400b313`, `e9e9e3ea`. The fix off gives the original snapshot. With the Enhanced set the build cannot carry its menu inside the .nex (more banks than a Next has), so OverSpec opening the bare .nxc plays the default; the menu is the NextZXOS loader's. OverSpec booted NextZXOS from the 26.11a card with the published loader, opened the .nxc in the Browser, switched Enhanced and Infinite energy on and played the three levels (level number set at the start for 2 and 3); patching took about 80 s from ENTER. The 1.0 retail contact check (updates 93 and 94) covers both trainers.

## Cheats

The archive's only entry, Infinite Energy, writes 201 to 44588 ($AE2C): RET Z becomes RET, before the energy display is depleted and tested. Move after contact, found in the original code, writes 0 to 38412 ($960C), the operand of LD A,3: directional input resumes at once after contact; damage stays. At recorded update 225 (ten pending damage ticks) all four combinations ran from the original code: energy on keeps 10 ticks and clears no energy pixels (off: 9 and 4); move on sets the movement timer to 0 and the next check takes input (off: 3, no). The retail contact at updates 93 and 94 gave the same through the NXC outputs. The separately published 44527,201 is omitted: it returns at $ADEF before both the damage path and the branch at $AE09. [1994 cheat listing](https://zxpress.ru/en/books/chapter/2190)

## Lessons

- [none: the 2026-12-29 interrupt repair applies a card, no new finding]
- [local: Hysteria Enhanced palettes] Most hero frames use four colours. Putting those (and the hit shimmer's) at the same indices in every palette lets the hero share any figure's sprite; packing by kind alone kept the hero apart from most figures it meets.
- [local: Hysteria Enhanced cost] Per-pixel paint costs little in the painting itself; the cost was in per-cell bookkeeping (owner lists, list walks, a per-layer re-scan). The newest covering figure that explains a cell exactly is copied whole; a one-palette tile takes and paints in one pass.
- [local: Hysteria bolt IY] A hook that reads (IY+d) while its own page is mapped at $6000 reads the wrong byte when IY points into $6000-$7FFF (the recording start). 1.0 hid it because the colour came from the screen; per-strip paint showed it on the first hollow bolt.
- [local: Hysteria Enhanced timing] The recording's final boss scene needs up to 1.2 ms more than the original's drawing leaves; every other route keeps every tick. The Enhanced comparison is lockstep (order, field, PC, value) with the lag measured; the default keeps the exact comparison.

- [local: Hysteria kind colours] One colour per kind needs the last owner of every pixel, and the overlap cells cost most. Per-tile figure lists, a two-figure XOR path and lazy list hashes kept the crowded JNext picture inside its deadline.
- [doc docs/CHECKS.md §soak] OverSpec ran the preparation about 1.6 times faster than stock JNext. A build that matches every OverSpec tick can still miss a JNext deadline. The JNext P soak exposed it, and `tools/probes/hysteria/jnext_prep.py` measures the wait left per update.
- [local: Hysteria list hash] A cache hash built from slot numbers rather than strip windows collided and reused stale colours. Hash the content.
- [local: Hysteria level end] The level-end message was never shown in 1.0. Only a displayed-picture comparison for level-end fields exposed it.
- [local: Hysteria setup phase] One more palette-loop iteration in setup moved the first title interrupt by 19 ticks. Write new palette entries outside the timed setup.

- [local: Hysteria game over] The terminal branch skips the normal frame exit. Retire the staged slot list and rearm opening capture at the native game boundary. A zero live mask alone leaves a previously uploaded slot visible.

- [local: Hysteria foreground order] The two calls to $A38A bracket different actor sets. The second hides earlier figure pixels and plots a later actor in the same band.
- [local: Hysteria effect at $A181] Sampling screen bits changes the effect even when its graphic and mask are held fixed.

- [local: Hysteria scroll time] The three scroll branches can fund a phase sample with equal final R and elapsed time. The earlier ground pass changes the picture before this point.

## Lesson use

- [none: card patch.iff-safe-read only, 2026-12-29]

## Technique use

- patch.iff-safe-read: used 2026-12-29 as a second read in the two PUSH clears (`e_clear`, `clear_strip`): a false "off" cleared through SP with interrupts on.
- patch.runtime-colour-map: used: the painting is the Enhanced build's map, and `nexclash.py recolour` reads a repainted sheet into a new build without a rebuild.
- verify.paint-follows-drawing: no help: the owner painted the whole sheet himself; no painter run.

- patch.pixel-ownership: used the shared reference with the assembled sprite slots at every completed gameplay picture.

- detect.pacing-structure: used the wait entry and beeper calls to measure the original pace.
- tools/probes/pacing_census.py: used with update $8EBF and limiter $AA5A for the first 1,800 frames.
- patch.xor-overlay-keep-ula: helped reject a fixed front overlay for masked actors with a later foreground.
- patch.attribute-shadow: helped distinguish the attribute scroll from evidence of a gameplay decision.

## Friction

- hand-rolled: [local: Hysteria sheet grey] The owner painted transparent edges in the sheet's background grey, which `nearest()` read as a blue swatch. An engine now opts in with RECOLOUR `bg_clear`.
- scratch: [local: Hysteria Enhanced profiler] The per-routine OverSpec profiler and the deadline-wait log stay in the private run, as for 1.0.

- reuse: [local: Hysteria-specific draw phases] The foreground comparison uses the order of three calls in this loop.
- retries: [local: two recording states] The movement check happens in the next update. The comparison now checks the hit and the next input branch separately.
- environment: [none: the pinned tools and local inputs were available]
- hand-rolled: [local: Hysteria effect] Counted the contribution of its second screen source at the six stores.
- scratch: [local: Hysteria regression inputs] The private run keeps the phase comparison and trainer probe for the shared renderer. No shared probe was added.
- scratch: [local: Hysteria JNext slack] The JNext preparation timer is kept beside the verifier probe as tools/probes/hysteria/jnext_prep.py. The OverSpec per-routine profiler and diagnostic builds stay in the private run.

## Stage log

2026-11-28. Stages 0 and 1. About 10 minutes, roughly 50 tool calls, zero design questions. Stage 2 is gated on the shared renderer.

2026-11-28. Stage 2. Built and tested the ownership, border and deferred-publication variants. The border variant reaches the diagnostic test folder. The checked stamp covers the plain conversion. Timing, original colours and board verification are open.

2026-11-28. Stage 2, round 3. Verified native colours on all recorded pictures, tested the interrupt and scroll timing probes, and replaced the owner's diagnostic. The full sprite timing gate and board test remain open.

2026-11-28. Stage 2, round 4. Delivered the atlas and wait-exit DMA diagnostic. The integrated scroll time passed. The sprite release awaits whole-loop timing and matching gameplay on both retail routes.

2026-11-28. Stage 2, round 5. Full recording timing passed. Free-running retail timing remains the release blocker. Delivered the checked diagnostic and both optional trainers.

2026-11-28. Stage 2, round 6. Retail contention passes both 1,200-field OverSpec routes. Release is blocked by the stock toolkit pace and interrupt results.

2026-11-28. Stage 2, round 7. Both retail routes and the recording pass their exact comparisons. The staged 2 MB diagnostic boots from its NXC menu. Game-over timing and second-game sprite ownership block release.

2026-11-28. Stage 3, round 8. Restored native game-over printing, verified three games per free-running route, and promoted the 2 MB sprite build. Physical Next testing is open.

2026-11-29. Stage 4, figure colours. Twelve owner colours by kind, per-tile figure lists, native level-end screens, full verify and stamp, NXC and test copy. Physical Next testing is open.
2026-11-30. Stage 4, owner answers: bolt bright red, figures bright white under the ZX81 colour option. Re-verified and stamped, NXC and test copy replaced.
2026-11-30. Stage 4, Enhanced colours 1.1: the owner's painting as a menu line, RECOLOUR, verified in both modes, NXC and test copy. Physical Next testing is open.
