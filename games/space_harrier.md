# Space Harrier (Elite Systems, 1986)

## Next session

Stage 1, feasibility. The retail packaging and trainers work. The measured row-by-row sprite design exceeds the interrupt budget. The test folder has no 1.0 build.

Resume on `add-space-harrier` at `dfa67b63` plus these changes. Inputs sit under `NEXCLASH_REFERENCE/space_harrier/`. The pilot evidence directory is `2026-11-02-nexclash/pilot/runs/space_harrier/to-test`. Its `REPORT.md` indexes the probes and screenshots. Run `probe_clock.py` then `probe_measured.py` there to reproduce the timing witness after `probe_busy.py`. Use the pinned pilot Python and this checkout on PYTHONPATH. No owner decision is pending.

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

## Open

The optimized alternative needs an on-device cache invalidated by the graphics jobs, plus clipping for just the atlas tiles that intersect subsequent glyphs. Capture or reconstruct the native dispatch order without extending DI. Test the baseline, first text overlap, first graphics reload and frame 48497 together. Decode actual hardware slots and compare every visible pixel. Measure upload and retirement at the beam, including a mirror-and-present path if an old sprite remains over a new ULA frame. The measured failure is the generic per-row path. The specialized alternative has no integrated build.

The release still needs a whole-run and per-third pace result within ±2%, no increase above 5 ms in interrupt holdoff, flicker and soak checks, full verification and a stamp. Physical checks on the finished build must cover menu defaults and loading picture, moving figures over the horizon, passing text, shots and effects, boss changes, death, restart and the original beeper tempo. No hardware check or 1.0 release is recorded.

## Lessons

- [local: native graphics jobs change art during a stage] Invalidate graphic-address keys at job completion as well as stage setup.
- [local: projected text passes through the depth list] A glyph store can hide an opaque actor sample even when its bitmap value stays the same.
- [local: the boss verifies the lives routine] Check trainer bytes against late control flow as well as ordinary deaths.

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
