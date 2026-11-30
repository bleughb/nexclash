# Space Harrier (Elite Systems, 1986)

## Enhanced colours, 1.2 test copy

Open the NXC and press **5**, then **Enter**, for Enhanced colours. **M** fires. The six player-shot graphics at `$E0D0` through `$E1F8` now take the arcade ring colours on black-ink stages as well. The retail layout already contains the two ink selections. Only the black-ink ring material is exempt from the outline lock. Its holes and silhouette remain protected. The three affected recorded stages are Moot, Vicel and Nark.

Rebuild with the named Elite Systems Z80 and its tape `loading.scr` in the same directory. The second command regenerates the paint profile from the versioned 1.2 sheet and the original retail layout and baseline.

```sh
python -m nexclash.space_harrier "Space Harrier (1986)(Elite Systems).z80" --enhanced -o "Space Harrier.nxc"
python -m nexclash.space_harrier_paint "Space Harrier (1986)(Elite Systems).z80" LAYOUT.json UNPAINTED.png Space_Harrier_PAINTING_SPRITES_1.2.png --report issues.json -o paint.json
```

The final 19:50 sheet removes 869 native winged-eye pixels and eight jellyfish pixels. The shared parts use the erasures in every view. The six shot sizes retain their arcade colours.

The NXC SHA-256 is `f4f5f8bc4c4530a6f0fc412e4a0959b17ef0b5fef24fe7c6486e6631295675db`. The bare Enhanced NEX MD5 is `d185d1c9a76a5e837f972d80792ffdf5`. The atlas occupies 3,579 of 3,712 pattern slots. See the pilot's `enhanced/REPORT-7.md` for the painting decisions, captures, menu checks and timing measurements. The separately supplied Layer 2 loading artwork uses a 49,152-byte indexed raster and a 512-byte palette. This package displays the original tape screen during patching.

## Version 1.1 painting history

The owner played the published 1.0 on a KS3 Next on 2026-11-29 and reported it good. Version 1.1 adds **Enhanced colours** as menu key 5, initially off. All eight default trainer combinations reproduce the corresponding 1.0 NEX byte for byte. Switching the main clash fix off still produces the same eight retail Z80 outputs.

At the published 1.1 revision, to rebuild the test package, place the original tape `loading.scr` beside the retail snapshot, then run:

```sh
python -m nexclash.space_harrier RETAIL.z80 --enhanced -o "Space Harrier.nxc"
```

Use the TOSEC snapshot filename from the game record for the distributed patch. With a NEX output, the same command builds the painted game directly. The third painting pass has NXC MD5 `aeb3332772432e09463eeb15de219233` and bare Enhanced NEX MD5 `ef767456d60b9fa78267de2c146fbe66`.

To reproduce the build profile, import the resolved owner sheet against the retail layout and unpainted baseline. All 575 graphics import with zero refusals.

```sh
python -m nexclash.space_harrier_paint RETAIL.z80 LAYOUT.json UNPAINTED.png Space_Harrier_PAINTING_SPRITES_owner_2026-11-29e.png --report issues.json -o paint.json
```

The owner saved the third-pass sheet at 18:52. Of 4,734 new marks, 4,716 erased figure pixels, 15 fell on locked black outlines and three fell outside the figures. Across all three passes, erased native pixels take transparent pen zero wherever the game draws them. In 21 assembled Moth positions this exposes the rear wing. The importer recognises those pixels from the standalone parts in draw order. The atlas uses 11 of 12 actor palette banks, 3,217 actor patterns and 381 additional glyph patterns, leaving 114 of 3,712 pattern slots free. Black uses a visible pen. The four upper palettes carry glyph colours.

The pilot directory `2026-11-02-nexclash/pilot/runs/space_harrier/enhanced` holds `REPORT-5.md`, `owner-pixels-5.txt`, `pass5/stage-captures.json` and `CHECKS-5.sha256`. Each of the 15 captures starts the OverSpec menu with Enhanced selected and restores a recorded stage at the first draw. All 54,252 visible sheet pixels matched.

All 45 timing runs and their thirds met the 2% limit. Of 900 aligned 20-update windows in the longer runs, 59 exceeded 2%. The largest slowdown was 4.67% in Olisis, updates 441 to 460 on seed 2. The owner played the second-pass build on a Next and reported it looked good. The strict short-window gate and hardware play of this third-pass build remain open.

## Version 1.0 timing history

The cached atlas brought stage 6's busy third within 2%. See the earlier pilot in `2026-11-02-nexclash/pilot/runs/space_harrier/to-test`, particularly `REPORT.md` and `round3-atomic-matrix.txt`.

Techniques: `detect.pacing-structure`, `detect.routine-removal`

## Intake and retail start

The 48K recording starts at $6AD0 with interrupts disabled in IM 1. At $8000 all 49,152 RAM bytes match the original TZX loaded to that same PC. The retail main Z80 starts later at $02AB in IM 2, inside the keyboard scan of a freeze routine. In $8000 through $BAFF, 30 bytes differ from the tape state at $8000. The retail target MD5 is `016f0165b184de742cd25977efa06bfe`. The recording start has MD5 `b4314905f2d391b4a9ffa965a543062d`.

The full survey covers 60,098 frames. The three calls to the screen painter at $9C6E include the R-key redefine screen. The separate 72-frame recording reaches CALL $9DE0 once at frame 46 (one-based), with DE=$9C67. The call is a menu paint. The original tape's loaded 6,912-byte picture matches the separate archive SCR byte for byte (MD5 `61b6ff375cc648d4b36236437597ba1d`). The raw TZX has no contiguous copy of that SCR. The toolkit tape recipe for the recording start would carry 41,743 residual bytes.

The packaging diagnostic takes the actual retail machine state after S releases its freeze. It reaches $950E with SP=$EAFD. Exactly three RAM bytes have changed. The startup code copies them from the identical instruction at $878F in the player's file. The NXC carries zero game-bank sites, one toolkit bank and the SCR. Bare boot agrees with the resumed registers and game RAM outside the 79-byte tail at $5FD8. The NextZXOS automap check passes. The NEXLOAD worst case changes 255 printer-buffer bytes. From this resume, a 1,800-frame input test with that buffer poisoned matched every CPU register, covered PC set and RAM byte outside the buffer at each frame. It reached the renderer in 823 frames. Full-game printer-buffer liveness remains open. The package test uses `build_screen=nex`.

## Dependency investigation

$BA76 calls $950E with interrupts disabled. The renderer uses SP as a screen pointer. Its repeated PUSH instructions paint the road directly. The survey attributed 75,873,210 pixel-byte writes to $950E, including 68,518,680 classified as block operations. The actor dispatcher $B85E and the inline two-row effect at $9ACF run between road bands. Removing the render call gave zero equal results in 87 comparisons. All 87 hit the skip probe's runaway/input limit. That experiment cannot distinguish the individual dependencies. The scene writes its own code and list pointers. It also uses bit 7 of R as road state, including the branch at $9714. A replay must preserve its native R writes.

In 27,239 scenes across recorded stages 1 through 15, the dispatcher ran 183,695 times and the inline path ran 124,823 times. The busiest scene had 14 dispatches and 14 inline effects. Type $24 prints text. Types $46 and $5A can return without drawing. The five native sprite plotting routines start at $83FA, $849D, $84DF, $8536 and $857A. The inline pattern starts at $9AF2. Outside the renderer there were 15 further $84DF calls. Keep the logical screen and native side effects intact.

A two-fill test recovered opaque ink, opaque paper and holes. In the first 62 scenes, 43,900 of 100,121 covered bits matched the previous destination. A changed-pixels-only mask loses these bits. A second sample selected busy scenes from all 15 stages and from every recorded dispatch type. In 29 distinct scenes, 704 native figure/effect plots translated from a centred pattern with zero mask or image differences. In a separate check, rerunning $950E on a private copy of the return state after resetting the list head from $E801 reproduced all 743 ordered plot and glyph descriptors in those 29 scenes.

The whole-replay host test compared all 6,144 native bitmap bytes immediately after each of 298,516 figure/effect plots and checked the surviving covered bits at all 27,239 returns. There were zero differences. Native glyph stores took ownership of 74,758 previously covered pixel samples. On the first such crossing, at frame index 476, text wrote $542E. In 32 selected scenes, ignoring the glyph stores left 263 stale figure samples, 145 with the wrong bitmap value. In the same scenes the shared owner plane and its decoded sprite tiles matched the independent mask and colour test at all 1,572,864 screen positions.

## Feasibility

An atlas indexed by drawing routine, source address, dimensions and shift goes stale. Even adding the stage gives 39,714 wrong lookups relative to the first shape at that key. At frame index 3510, four stores at $A754/$A759/$A75E/$A763 replace all 12 bytes at $C808 through $C813. The first stale hit is at 3567, still in stage 1. Invalidating after each native graphics job at $A991 and at stage setup $A268 produced 820 resets, 13,484 misses and 285,032 hits with zero stale shapes in 60,098 frames. This is host evidence. It does not measure the time to fill a miss on the Next.

The host atlas held 1,314 shapes and 2,643 distinct 4bpp tiles (338,304 bytes). The observed maxima were 65 sprite instances, 47 distinct patterns in one scene, 77 across two adjacent scenes and 35 newly needed in an update. Use the 128-slot setup. Build art from the player's game data. The requested design keeps the game's colours, opaque black lines and original depth, with no added outline. The host comparison gives actors the stage sky ink and paper at $FD14 and projected effects the ground pair at $FD15. All 124,823 inline effects touched ground-coloured cells or cells where the two pairs were equal. In 1,053 effects part of the plot also touched another attribute. This is a host colour choice. Final colour and scanout checks remain open.

## Pacing measurement

The full archive accepted 27,806 interrupts, of which 27,257 were IM 2 and 549 were IM 1. $B994 is the gameplay HALT. In the first 1,801 frames the census measured 652 render intervals, median 133,800 uncontended T-states. In 640 measured waits, slack ranged from 220 to 62,096 T, median 25,912. Adding 1, 5 or 10 ms before the wait exceeded 1.09%, 18.28% or 81.25% of those gaps. The beeper at $8D6A changed on 9,951 of 9,952 writes in this sample. The original executes EI at $BA7D before it calls the sound routine.

The shared pixel-ownership implementation from branch `pixel-ownership`, commit `2c75d4e6`, reproduced the label order in the host test. Its generic per-row CPU path exceeds this game's pre-EI budget. Across 32 scenes, even the ownership calls alone exceeded 5 ms of additional work in 27 when added at 28 MHz to an otherwise unchanged renderer. The following JNext 1.3.5 test allowed the entire native renderer to run at 28 MHz. Both clock runs started from archive frame index 48497, stage 14, and returned with identical R and all 6,912 screen bytes.

| Operation | 28 MHz master ticks |
|---|---:|
| Native renderer at 3.5 MHz | 956,504 |
| Same renderer at 28 MHz | 138,229 |
| Actual owner_byte calls over 782 recorded rows | 744,274 |
| Actual pack_pair calls over the 770 changed rows | 486,379 |
| Turbo renderer plus the two measured components | 1,368,882 |
| Excess over the native interval | 412,378 (14.73 ms) |

The finite NEX benchmark replays the real row inputs. All 6,256 output texels matched. The two call windows exclude input collection, page selection, pattern upload, slot programming and presentation. The total is a component budget for doing that work under DI. It is not a whole-game pace run. DMA or DDMA can transfer finished patterns, but these per-pixel operations alone already exceed the 5 ms extension limit. Adding the pace limiter cannot recover this overrun. Any faster replacement must still match native pace and sound.

## Trainers

All three are off on the diagnostic menu. Each of the eight selections ran 1,800 frames on the original dump. All eight also reconstructed the expected NEX banks and SCR. OverSpec showed the selected menu values for all eight, and every selection reached stage 1. The archive's two published addresses are listed in [Hackers Anonymous](https://www.worldofspectrum.net/hackersanon/ha3/s02.htm).

| Option | Location | Evidence |
|---|---|---|
| 255 lives | $A21B, $09 to $FF | A new game starts at 255. Without Infinite lives the first death takes it to 254. |
| Infinite lives | $B835, redirect CALL $B5CF to the HUD update at $B60E | Ten consecutive damage calls kept 9 lives in the held-fire-off run. With 255 lives on, all ten kept 255. The death animation still runs. |
| Hold fire to repeat | $B6E9, $35 to $00 | The jump displacement becomes zero. Holding M attempts to allocate a shot on each eligible update. One successful shot with it off, 634 with it on in 1,800 frames. Derived from the fire latch. Prior publication is unknown. |

Drop the archive's literal NOP at $B5D7. The stage boss XOR check expects $57 and gets $62 with that patch. At all five recorded checks, all four combinations containing that NOP jumped to $0001. The replacement kept all eight combinations on the normal $903A path at all five checks (40/40). Ordinary short play alone missed the fault.

## Live atlas

The compiler runs the original graphics generator offline for the stage and boss tables. It decodes the six native plotting paths into opaque ink, opaque paper and transparent pixels. The retail atlas has 1,583 poses including their origins and 3,133 tiles before adding the font. Source bytes at one player pose, $E4D0, differ between retail and the recording. Build the atlas for the exact source edition. The compiled directories matched all 2,052 measured archive entries and all 111 measured retail entries.

The game still renders into its original bank. The hook records plot descriptors on a private stack while the native road code uses SP. It resolves a pose once per graphics generation. Native job completion and stage setup clear the cache. An 8 by 2 text sprite covers the intersection when a later glyph crosses an earlier tile. Across 27,239 recorded scenes this needs at most 70 of 128 sprite slots and 47 distinct patterns in one update. The native interrupt or the post-sound return publishes the shadow ULA, palette and slots after HUD and sound work. The resident gates start at $E600. The boss art loader uses both halves of the printer buffer.

JNext matched all 49,152 final colours and all 6,912 ULA bytes in each of 31 archive scenes and one retail scene, using edition-matched atlases. An independently instrumented OverSpec core matched all 20,744 ordered screen read addresses and values through the native draw in the 32 starts. A cross-edition control with the retail atlas on archive RAM produced two wrong colours in stage 12. These samples cover all 15 stages. An expanded paired-core test started both renderers from every one of the 27,239 archive draw entries. It completed 1,338,851,328 physical pixel comparisons and 10,094,840 ordered ULA read comparisons with zero differences. All final ULA bytes matched in every draw. The 45,000-frame continuous retail check saw 21,013 presentations, with the last video write always in the border, no later than line 311. The archival differential measures each draw independently of the previous one.

The first live build used a CPU loop for sprite attributes. Stage 3 update 21 took an interrupt during sound. Waiting for the next safe border after sound delayed the following update. The longest scored gap was 59.9 ms compared with 39.9 ms stock. The revised build sends the attributes to port $57 by DMA and uses the measured border duration to widen the late handoff window.

At stage 14 frame 48497 the revised draw entry to EI took 940,021 master ticks versus 956,928 stock. The original 14.73 ms excess is gone at that frame. Retail pace was 0.02% fast over 600 updates. Seed 1 ran 240 updates from all 15 stage starts and 600 from stages 3, 11, 14 and 15. Seed 2 ran 600 from each of the 15 starts. In these 34 stage runs the longest interrupt gap exceeded the matched original by at most 0.002 ms. All four tracked state bytes matched at every update. Seed 2 stage 6 was 0.98% slow overall and 2.83% slow in the busy third. The per-third limit is 2%. Of the 241.15 ms excess in the stage 6 busy third, 219.64 ms fell in updates 441 through 480. Retail flicker in frames 180 through 479 found no out-of-step frames, vanishing figures, attribute flashes or one-frame transients. The 15-minute retail soak found no freeze, loop or crash, with 1,691 distinct pictures for the build and 1,688 for the original in 1,801 samples each.

## Open

At stage 6 updates 442 through 449 on seed 2, the build reached EI roughly 0.8 ms earlier. The original took an interrupt during sound seven times and the build four times. Correct the per-update timing against this measured sound boundary, then repeat the independent inputs. Full release verification, stamp and hardware play remain open. On hardware check the loading picture, moving horizon, passing text, shots, boss art changes, death, restart and beeper tempo.

## Cached atlas timing

The optional renderer compares the five bytes of every resolved slot with the previous update. They identify the position, tile and native colours, including the opaque glyph pairs that cover earlier figures. It reuses unchanged slots and keeps a tile ID for each of the 128 hardware pattern positions. Stage 6 updates 442 to 471 on seed 2 needed 20 figures and 32 overlapping glyph pairs apiece. The 30 updates saved 1,410 pattern transfers and 10,800 sprite attribute bytes. The native bitmap and HUD still reach the displayed ULA page.

The native draw runs at 14 MHz so an independent CTC channel 3 measures the nominal instruction time. The renderer prepares art at 28 MHz, accounts for the visible raster and gives back the incoming clock before sound. The late-border timer includes the poll and the DMA burst. After sound, one atomic increment lets the interrupt handler and the main loop agree which one must publish. Two separate reads and writes allowed an interrupt between them to lose a frame.

All 34 earlier pace tests pass. Across 600 updates at each of the 15 stage starts on both inputs, all 90 thirds meet the limit and the largest additional interrupt gap is 0.00125 ms. The stock stage 6 busy third took 8.5265 s and the build took 8.6083 s. Its worst window took 858.55 ms stock and 898.60 ms patched. The original reached the interrupt during sound or HUD work in 17 of those 20 updates. The build did so in 15. Stage 15 seed 1 also has an early window, 3.62% fast. Release requires both extremes within 2%.

The cached diagnostic matched all 27,239 recorded draws, including a replay that carried sprite state between draws. All 20,776 retail presents finished by raster line 310. The 300-frame flicker check found no transient, and the 15-minute retail soak completed with 1,721 distinct samples out of 1,801. All eight menu combinations showed the tape picture and entered play.

## Lessons

- [local: native graphics jobs change art during a stage] Invalidate graphic-address keys at job completion as well as stage setup.
- [local: projected text passes through the depth list] A glyph store can hide an opaque actor sample even when its bitmap value stays the same.
- [local: the boss verifies the lives routine] Check trainer bytes against late control flow as well as ordinary deaths.

- [local: the retail and tape player sprites differ] Build an edition-matched atlas before comparing colours.

## Technique use

- detect.pacing-structure: used to locate the HALT deadline, sound writes and measured gaps.
- detect.routine-removal: used to reject wholesale removal of the renderer and identify the limits of the skip test.

## Friction

- reuse: [local: common helpers were measured separately] Used the existing mask model and assembled ownership and packing routines from the sibling branch.
- retries: [local: the key freeze occupies the printer buffer] Capturing the retail state at its first return to $950E made all game banks come from the player's dump.
- environment: [local: cold NEX boot needs a populated SD image] The clock witness used the read-only v2.10 card and separate JNext homes in the pilot folder.
- hand-rolled: [local: native stage-list and source layout] Compared the six drawing paths against independent two-fill masks at their real destinations.
- scratch: [local: probes and media require the private recording] Retained reproduction scripts, captures and raw measurements in the pilot evidence folder.

## Stage log

2026-11-28. Resumed intake and reached the stage 1 feasibility gate. Two work periods, approximately 35 minutes combined. No additional owner round. The original-target trainer diagnostic reached play in OverSpec.

2026-11-28. Reached stage 2. Built the retail atlas diagnostic, operated all eight menus, compared decoded frames and native screen reads, reproduced the stage 3 interrupt gap and eliminated it in the revised build. The independent stage 6 input still failed busy-third pace.

2026-11-28. Retained the cached atlas as an optional stage 2 diagnostic. All original pace gates pass. The 20-update pace limits still block release.
