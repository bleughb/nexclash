# Cyberun (Ultimate, 48K)

## Next session

Stage 2, round 4, base `490aa710`. The private sprite build takes 50.24 s for 600 matched-input updates against 41.61 s in stock. It restores the cavern colours, clears retired objects and presents the death loop. The original-renderer trainer diagnostic is the player copy.

Resume at [Integrated timing and display](#integrated-timing-and-display). Profile the source-colour queue and mask stores on updates 521 through 540. Preserve the original native reads, brightness, refresh count, caller clock and inactive-half publication while reducing the worst interval.

## Inputs and coverage

Target the TOSEC `Cyberun (1985)(Ultimate Play The Game)[a].z80`, 42,567 bytes, MD5 `7df9852d573a1430b305e52d186af87d`. The unlettered TOSEC snapshot stops on the loading screen. PC $A804, SP $5B7A, IM 1, DI. Player one uses Kempston. The menu's 0 key starts the game.

Each supplied recording replayed to its last frame. The embedded start RAM and PC matched its companion snapshot. Counts are executions of the original CALL instructions.

| Recording | Frames | $93EC | $951E | $9623 | $ACBA | Direct plot $A59F |
|---|---:|---:|---:|---:|---:|---:|
| jon1, original, menu through game over and restart | 13,517 | 0 | 20,557 | 0 | 5,987 | 6,180 |
| jon3, archive trainers, caverns | 15,818 | 7,772 | 19,868 | 0 | 4,737 | 9,476 |
| jon4, complete nine-slot ship | 2,530 | 1,352 | 3,204 | 0 | 950 | 1,446 |
| jon5, ship with slot 3 clear | 1,073 | 342 | 948 | 0 | 408 | 354 |
| m1, machine play | 6,068 | 0 | 6,694 | 0 | 2,245 | 1,688 |

Together these reached $AD1B 75,064 times. Every entry is accounted for by the other three CALL sites. Two directed RZXs add the fourth site. Starting from jon5, position the ship and camera at the first cargo object's actual coordinates. Re-enter the native room scanner ($DF08), run 50 frames, then reposition at the dock and run 350 frames. The game sets $F601 from $FF to 0, draws the cargo, clears $F601 on release and increments $F602 from 0 to 1. The second replay took $9623 98 times. Both replayed in sync. Travel between the two locations was scripted.

## Decisions

Every moving figure, including effects and pickups drawn as figures, goes on hardware sprites. Use the game's inks, black lines and depth. Keep the HUD and text on the ULA. No white outline. Original logic, screen reads and pace are requirements. Use the alternate ROM for code, a separately mapped Next page for mutable state, DivMMC automap off and the 128-sprite setup for the future renderer. Enhanced colours follow the first release. The existing access scans rule out reserving $7339-$7575 or $5EBD-$5FFF in game RAM.

## Feasibility

Techniques: `detect.buffer-layout-producer`, `detect.pacing-structure`, `detect.routine-removal`.

### Pixel ownership

The $AD1B call first checks old/new height. A visible update reaches $A303. The self-modified LDI loops near $A419 read a rectangle of the *live* Spectrum display into $F800. $A43E dispatches an old-image erase and a new-image draw through IY and IX. The $A733 family ORs source bits into that rectangle. $A498 can apply an additional mask. The LDI loops near $A524/$A557 copy it back with clipping. $AE98 paints its attribute rectangle via $C991. In jon3 frames 10,001-10,500, 41 instructions wrote the scratch page, touching 155 of its 256 bytes. IX at $AD1B can be an executable drawing address. Use the upstream object record for identity.

The ship and attachments use direct screen erase/OR loops ($A629/$A678), including reversed/shifted paths. $A59F has five CALL sites ($C48E, $C4E1, $C5CF, $C691, $C774) and two tail jumps ($C2DE, $C32E). $C341 compares real bitmap bytes with $55 before saving the checkpoint. At life start $DD94/$DD99 also test the bitmap. These reads constrain a replacement display.

Two tests ruled out extracting a sprite from the blended image and drawing it over the existing attributes.

| Original-renderer measurement | jon1, 200 frames from 1,800 | jon3, 500 from 10,000 | jon5, 200 from 630 |
|---|---:|---:|---:|
| Source ink bit events at the sampled object OR instructions | 66,035 | 64,078 | 79,763 |
| Ink missed if only changed bits become sprite pixels | 6,080 | 2,616 | 7,616 |
| Extra ink counted if the whole OR result becomes the figure | 24,038 | 27,782 | 43,443 |
| Direct OR ink missed by the changed-bit rule | 12,504 / 12,760 | 15,246 / 19,441 | 17,845 / 18,716 |
| Attribute writes changing the ink or brightness of lit pixels outside this object's new strokes | 64 | 242 | 986 |
| Lit bit events affected by those writes | 315 | 2,796 | 11,093 |

For example, at $A78F the source supplied $0B, the rectangle held $F8 and the result was $FB. A changed-bit mask yields $03. For the attribute test, record shifted source bits during the OR, apply the fade mask, then follow each outgoing LDI to its real screen address. At the rectangular colour store ($C9A1), count lit pixels outside that footprint whose ink or brightness changed. The directed dock replay produced another 115 such writes affecting 2,156 lit bit events. The measurements count writes, so a pixel can contribute more than once.

### State and pace

In the same jon3 window the original completed 195 updates between $F46C entries. Min/median/max were 98,342 / 164,416 / 290,400 T at the original clock. The probe found 0 accepted interrupts and 0 HALT or self-jump idle T in all 195 updates. The even-port sound sites in this window were $71D5/$71DA (375 executions each) and $71E2/$71E9 (720 each). The $AD1B call returned 1,163/1,163 times, taking 45 / 3,229 / 22,572 T minimum/median/maximum, up to 6 calls per frame. Its aggregate share was 18.2%. These are simulator timings for the original code.

On the first 100 recorded frames of the cut, skip $951E and feed outside input/R reads. Only 45/137 comparisons agreed outside the screen and dead stack. The other 92 differed, including object, player or scratch state. Skipping the direct $C4E1 CALL instead matched 15/17, with 7 differing byte observations on page $F8. Both probes had 0 runaways or input mismatches. A whole skipped update cannot supply the screen and state contract.

## Atlas publication and timing

The offline atlas uses the retail art, the $A2FA fades and the writable ship composite. $C0BB particles enter $A303 directly, use $C0E8 for identity and paint at $C0C4. Strip effects use $B336/$B356. Across seven recordings, 64/90 object specifications ran. Their 197 patterns matched 43,027 draws, 6,060,528 pre-fade and 5,489,205 transferred ink events, including 1,723 wrapped and 588 faded inputs. All 819,420 sampled ship bytes matched across 5,804 draws and 11 configurations.

The ownership model checked 7,201,946 bitmap stores and 5,148,700 screen reads over 39,406 frames. The two directed cuts begin with unknown prior owners. Keeping whole poses produced extra bits on 10,126 of 11,460 entries. With 2,768 shapes the cavern needed 247 screen-aligned or 156 figure-aligned slots. A 5,624-shape dictionary still overflowed on 29 updates. Truncating the 184-slot stock plan at frame 5858 lost 263 bits. The final retail-art dictionary matched 12,288 independently packed shapes and 1,572,864 pattern bytes. Four updates required a second search. The table gives the host-planned results at the $386E publisher.

| Recording | Frames | Update entries | Peak slots after repair | Figure samples at returns |
|---|---:|---:|---:|---:|
| jon1 | 13,517 | 3,980 | 128 | 3,441,627 |
| jon3 | 15,818 | 5,063 | 114 | 4,285,980 |
| jon4 | 2,530 | 754 | 127 | 968,053 |
| jon5 | 1,073 | 236 | 83 | 302,075 |
| m1 | 6,068 | 1,255 | 127 | 1,244,238 |
| Directed pickup | 50 | 36 | 52 | 36,568 |
| Directed delivery | 350 | 136 | 65 | 187,609 |

All 11,460 masks and 10,466,150 samples matched. Speed, paging, selected NextReg and slot counts were correct on return. Wrong-half and skipped-retirement controls failed. At m1 3880 the final search examined 812,785 candidates. A seven-cycle byte read alone would take 5,689,495 ticks against the full update's 3,017,184. At jon4 1845 the figures were 281,491 candidates and 1,749,584 available ticks. Round 3 replaced this search with cell composition.

The isolated $AD24 wrapper used a supplied native duration and packet. All 1,160 returns from 290 cases at four speeds matched 24 CPU fields, compared RAM, clocks, paging and 13,750 ordered native reads per speed. The 23 empty $AD1B cases kept their original 45 T. At baseline speed 105/290 cold calls exceeded +2%. Even with zero padding one 3,751-T call took 3,832.25 T after unrolling uploads. Of 66,273 uploads and 280,086 attribute writes, 589 uploads reused a displayed half. In jon1 2283 slot 65 showed (108,91) between two clear endpoints.

## Game-driven cell compositor

The private NEX `bdb0c97353d805a2a179c5c55a125703` collects the original rectangle and direct plot operations. It packs dirty 16×16 cells from the surviving bits. Each of 64 slots has two 128-byte halves. The publisher fills the inactive half before switching attributes and copying the scenery to bank 7 in the PAL border. Ordinary DMA handles linear screen copies. DDMA does not resolve the per-stroke arithmetic or time spent waiting for the border.

The assembled selector reproduced all 11,460 recorded masks (10,466,150 samples). Peak slots were 44/47/41/44/41 for jon1/jon3/jon4/jon5/m1 and 19/37 for pickup/delivery. Across 165,274 uploads, zero bytes went to a half on display. Attribute and shadow writes landed on lines 192–303. The old 128-slot pictures now use 21 and 28. The 65th cell failed before publication and the next valid picture replaced all 64 slots. Stock frame 2283 kept (108,91) clear throughout. This fixture supplies the input mask, test pens and scenery.

In captured updates the game ran its own collectors. At m1 frame 3880 it used 24 cells and uploaded 20 with zero piece searches. The table gives complete update times in 28 MHz ticks.

| Frame | Original | Probe | Change |
|---|---:|---:|---:|
| m1 3880 | 3,017,184 | 2,836,341 | −5.99% |
| jon1 2283 | 2,945,536 | 2,836,293 | −3.71% |
| jon3 10012 | 1,874,784 | 2,269,138 | +21.03% |
| jon3 10455 | 1,753,272 | 1,802,178 | +2.79% |

Round 3 matched 48,890 RAM bytes, 24 CPU fields and 2,723 native reads in the four captures. R differed in all four. Continuous state first differed at update 57. Comparable pace was +30.85% over 40 updates. At the two cavern witnesses 29/282 figure and 26/20,791 scenery samples differed. In 1,800 OverSpec fields $DB72 left five extra pixels and 101 uncovered scenery samples had the wrong colour. All 13,522,543 black scenery samples matched. The 300-field flicker check passed. Both emulators found five freezes in 15 minutes, with maxima of 25.5 and 26.5 s. At field 4950 the native menu differed from the displayed explosion in 4,380 bytes. Round 4 addresses these failures below.

## Integrated timing and display

The reproducible private NEX is 246,272 bytes, MD5 `fd381c34229c7adbaa740401286ab05a`. The native rectangle LDIs run intact, with a mirror at the row end. The four AND/OR handlers retain new strokes until the figure completes its own paint. Uniform cells use a lookup table. Mixed cells retain per-pixel pens. Publication restores the scenery attribute under each witnessed figure paint. A strip overwrite, two field clears, the self-modifying terrain plot and the four-byte pickup erase all retire the geometry they overwrite. The terrain plot borrows a private stack because the native SP points into art.

Round 3 spent 218,650 master ticks per update in the rectangle hook and 466,046 in publication over 40 updates. Round 4 spent 331,878 in the rectangle hook, now including source colour, and 421,997 in publication. The nonempty stroke bind took 75,597 ticks per update across callers. Timing the movement routines against their original bodies gave original/turbo ratios of 6.716 for actor collision, 4.561 for ship collision and 4.230 for terrain. The shared limiter charges publication time as debt. The 40-update measurement at the original input trigger fell from +30.85% to +19.37%. This comparison includes a controller sample mismatch in round 4.

JNext applies input changes on the following video field. At the old $F46C trigger, the physical port first differed on poll 13 despite identical R there. At $B182, immediately after the actual input read, all 601 controller samples, 690 random memory operands and 30 random refresh operands matched. All 603 $F46C refresh samples and all five state bytes at all 601 boundaries matched. Across 600 intervals, pace was +20.74%. The fast, middle and slow thirds by stock window time were +28.55%, +26.52% and +16.41%. Updates 521 through 540 were +44.52%. Both runs had interrupts disabled and accepted zero during play.

| Captured update | Stock ticks | Probe ticks | Border wait ticks | Ordered reads |
|---|---:|---:|---:|---:|
| m1 3880 | 3,017,184 | 2,792,849 | 241,822 | 1,021 |
| jon1 2283 | 2,945,536 | 2,719,613 | 144,532 | 1,011 |
| jon3 10012 | 1,874,784 | 1,701,515 | 171,557 | 302 |
| jon3 10455 | 1,753,272 | 1,622,111 | 291,877 | 389 |

Each matched 48,891 comparable RAM bytes, 24 CPU fields, the refresh count, the complete native screen and all ordered native screen reads. At the two cavern witnesses all 694 attributable figure pixels and 24,695 uncovered scenery samples matched, including the bright cyan figure and yellow rock. Seven route cuts, 571 complete updates, gave zero wrong pens in 194,049 source-attributed samples, zero wrong colours in 5,150,452 attributable nonflashing scenery samples, and zero geometry errors. These cuts start from recorded game state and carry the renderer's paint history between updates. None supplied a source-proven opaque black figure pixel. The fixture with test pens still passed all 11,460 masks, peaked at 47 slots and made 165,274 uploads without writing a displayed half.

In free play from NEX boot, 3,600 OverSpec fields covered 912 updates and 675,357 owned samples with zero excess or missing pixels. The uncovered scenery had zero colour errors, including 30,114,602 black samples. The game has a separate death loop at $F49E. It now presents there and returns the display to the native bank for the message and ending. The 300-field JNext flicker test saw zero visible splits, vanishes, attribute reversals or transients. The checked build and stock each completed 45,000 fields in JNext and OverSpec with zero 20-second stills. JNext had 1,560/1,801 distinct candidate pictures and 1,505 in stock. OverSpec had 1,467 and 1,471.

The private NXC is 31,329 bytes, MD5 `fef37724cfca2050342a28e66fe95862`. Each of 16 trainer selections rebuilt and booted to its expected 49,152 game bytes. OverSpec played 900 fields per selection, 2,628 updates in total, with zero capacity, geometry or uncovered scenery colour errors. The desktop menu showed the four toggles, the original tape picture during patching and gameplay on both the default and all-on paths. Release verification and a stamp await a passing engine.

## Trainers

The private diagnostic uses kind-appropriate trainer entries, all off initially, with no selection cap. The archive POKEs are in the reference folder. The checked POK adds the owner's ship trainer. Each patch site was compared with the TOSEC original.

| Trainer | Code and observed effect |
|---|---|
| Infinite lives | $F4CF changes DEC A to AND A. A captured death wrote 5 instead of 4 to $F5ED. The original jon1 reached this decrement 7 times. |
| Infinite shields | $8F83 reads Sinclair ROM $001E (0) instead of the hit counter. A third hit wrote 1 instead of 3 to $8FC3 and left $8F53 clear. Jon3 reached this read 55 times. |
| Infinite fuel | $CC4B is a 16-bit accumulator. $CC4C is the high byte, clamped to $42-$BE. The gauge at $CC62 normally follows it. The patched read at $CC7E takes $45 (69) from Sinclair ROM $0073. At a captured empty-tank state, the stock target was $BE (190). Stock triggered the empty-tank countdown when the gauge caught up, the trainer prevented it. Jon3 showed gauge 69 at 14,767 frame ends. |
| Fully built ship | The 15 bytes at $AFE9 populate slots 1,2,4,5,6,7,8,9 and clear slot 3 at each rebuild. Jon5 showed this exact configuration at 595 frame ends. In a life-start comparison against those parts installed normally, all game RAM outside the trainer bytes matched and all compared registers except R and the simulator clock matched. The trainer added 208 T and advanced R by 27 at this rebuild. |
| Dropped: Less enemies | $8D48 advances $8F53 only after the counter has started. A third hit at $8F9E or an empty tank at $CC73 starts it. Stock jon1 ran $8D48 553 times and triggered $8CB2 seven times. NOP freezes the death sequence below the explosion/respawn thresholds. Jon3's shield/fuel cheats held the counter at zero for all 15,818 frames. |

### What the parts change

All nine slots feed $B09C, which combines art into the writable ship picture. Removing one slot from an otherwise complete ship at the composition loop changed respectively 49, 51, 119, 108, 94, 38, 29, 21 and 79 picture bits. This isolated art test bypassed the original prefix that automatically derives slot 2 from slot 1.

| Part | Additional code evidence |
|---|---|
| 1 | Enables contact with type 30 at $AADE if its cargo ID matches $F602. A new unmodified ship failed to take the same cargo in 8/8 control runs. |
| 2 | Normally fitted together with part 1. $BABF bypasses a position test that can set $C6D0. |
| 3 | The lower cage identified by the owner. Omitting it changed 119 picture bits and reduced the complete ship's height field from 51 to 46. The carried-cargo ID has separate storage at $F601. |
| 4 / 5 | Set $5C3E/$5C3F to 4 instead of 2 and enable the respective drawing paths at $C5FF/$C6D2. Part 5 also changes the movement limit at $B11A. |
| 6 | $B157 halves the DE amount added to fuel consumption during thrust. |
| 7 | Enables the bit-5 input action at $B83F when its other movement tests pass. |
| 8 | Selects an alternate projectile configuration at $B7A0, changing movement and object fields. |
| 9 | Adds 11 to $C1A9 at $B08A, changes collision height at $C3B6, and enables contact with subtype 9 at $AAFE. |

## Diagnostic verification and delivery

Each of 16 trainer selections passed a captured death, hit, fuel and rebuild check and a staged cargo-contact/release check. Each also played 900 frames (14,400 total) from a recorded life start with alternating Kempston directions and fire. An additional directed test used an unmodified first cargo definition at world coordinates 04/08/38/58. The simulator positioned the ship and camera for pickup and delivery. All 8 ship-on selections carried the actual object, released it, advanced the dock counter and reached $9623. All 8 fresh ship-off controls left it alone. None of the five supplied recordings carried cargo at a sampled frame end.

The bare converter passed its ordinary boot check but the NEXLOAD printer overwrite lost 15 of the top 16 stack bytes. The diagnostic reuses the existing Green Beret plain startup with the tail at $5B00, a complete Sinclair alt ROM and the original 256-byte printer buffer restored. At $A804 with the supplied NextZXOS ROM, all 49,152 game RAM bytes and 17 register/CPU fields matched the target for the all-off build. DivMMC automap was off. All 16 combinations rebuilt byte-for-byte against independently edited expected NEX images. Each boot matched the expected 49,152 RAM bytes and both trainer ROM constants.

The tape's PIC loader at $6016 copies $1B00 bytes from $6047 to $4000. Extract the 6,912 bytes at TAP file offset 261. Running the tape code reproduced the screen exactly, with PIC block XOR 0. The snapshot-target patch carries this as SCR1 using `build_screen=nex`. MD5 of the screen is `db1abf9689189880fbc7b7bd01f85525`.

The private diagnostic NXC is 20,836 bytes, MD5 `1ed5a4e878e4a63ede81027baa82566d`. Its all-off bare NEX is `a96f34ce8f491dee4f27e9e12cf721f5`. OverSpec UI scripts captured the menu with all four off and all four on, the loading picture, the Kempston game menu and three moments of play. The player folder identifies the original renderer. Release verification, a profile, a registered sprite engine and a stamp await a working clash fix.

### Hardware checklist for the future sprite build

- Compare pace and sound during scrolling, in busy caverns and during death against the original.
- Look for coloured scenery beside a passing ship, missing black detail, outlines, flicker and stale sprites on menus or restart.
- Check the 128-sprite setup, clipping, old/new pattern swaps and DivMMC automap after a real NEXLOAD boot.
- Collect and deliver real cargo with the ship trainer, try all four trainers together, then play through a normal game over with everything off.

## Lessons

- [local: Cyberun random input] The mixer reads executable bytes as data. Compare its original memory and refresh operands, and log the physical Kempston value at $B182 before attributing a later state difference to R.
- [local: Cyberun colour] A cell paint can recolour an earlier figure or the scenery. A subsequent scenery bitmap write can also retire only part of a figure.

- [local: Cyberun atlas] Measured complete source-pose matches even when subsequent erases leave only small fragments. The fade table belongs in the ahead-of-play atlas.
- [local: Cyberun publication] Decoded a wrong intermediate bit during a live pattern-half replacement even though the completed pictures matched.

- [local: Cyberun renderer] Observed two consumers of the same rectangle: native gameplay sees the composed bitmap, while hardware sprites need the pre-OR stroke and the scenery colour underneath it.
- [local: Cyberun cargo] Demonstrated separate ship-art and cargo states. The game itself marked the cargo taken, carried it and advanced the dock counter with the third part absent.
- [local: Cyberun trainer] Observed the enemy-count archive label targets the death counter. The documented hit and fuel checks both start it.

## Friction

- retries: [local: Kempston timing] Keying the next hold immediately after the native read made the actual input stream reproducible across different video field cadences.

- reuse: [none: existing startup restoration worked with the Cyberun tail address]
- retries: [local: cargo positioning] The camera's inverse offsets at $CE41/$CE42 must track its world position when reproducing the dock event.
- environment: [none: the owner's supplied interpreter, ROM and compressor were usable]
- hand-rolled: [local: two plot families] Followed shifted source bits through the outgoing copy to individual attribute writes.
- scratch: [local: design evidence] The game-specific probes, per-combination logs and OverSpec scripts stay with the private design work. The two short cargo RZXs and checked trainers stay in the reference folder.

## Technique use

- patch.pixel-ownership: used to carry the ink owner through both ends of the dirty rectangle and compare surviving patterns.
- patch.pace-limiter: used in the assembled rectangle window with a host-supplied original duration and the caller's speed restored.

- detect.buffer-layout-producer: used to follow the ULA rectangle through the scratch page and back to screen.
- detect.pacing-structure: used to locate the main update and measure idle time and even-port writes.
- detect.routine-removal: used to compare original state with both draw calls skipped separately.
- tools/probes/pacing_census.py: used at $F46C on a 500-frame cavern cut.
- tools/probes/routine_skip.py: used separately at $951E and $C4E1 with recorded input and R values.

## Stage log

2026-11-28, intake and stage 1 feasibility, approximately 15 minutes, one owner brief, no new decision round. Source e759250f, no Git writes per owner. The per-pixel reference and a timed renderer are the next proof boundary.

2026-11-28, round 2. Reached stage 2 with assembled packet and timing probes. The host fits all seven routes within 128 slots. Live pattern selection and scanout block the release. The original-renderer trainer diagnostic remains the player copy.

2026-11-28, round 3. Replaced live piece searches with dirty cells and proved inactive-half publication. Integrated pace, ownership and colours block stage 3.

2026-11-28, round 4. Seven captured routes passed the sampled ownership checks. Matched-input pace still misses the ±2% gate. See the integrated timing and display evidence above.
