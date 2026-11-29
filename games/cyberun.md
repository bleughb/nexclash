# Cyberun (Ultimate, 48K)

## Next session

Stage 1, rendering feasibility, 2026-11-28. Source freeze `add-cyberun` at `e759250f`. Owner decisions complete. Maintainer commits.
Start with the two directed cargo recordings under `reference/cyberun`, the producer addresses below and PLAYBOOK 3d. Build an independent per-pixel reference for one scrolling encounter. Compare it with both direct ship writes and object writes before implementing a release engine.
The owner's test folder contains a trainer diagnostic with the original ULA renderer. The colour fix still needs an implementation and proof.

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

**Next experiment.** Capture the actual image pointer, old/new positions, mask, ink and object identity before compositing for both plot families. Keep the native screen as the game reads it. Repaint the visible background attributes from scenery writes on a separate display surface. Check overlaps, fades, screen scroll, dock, death and menus. Require zero unexplained owner/colour differences, all original screen reads equal, and no moving figure left on the ULA. Then time one integrated update from $F46C through its next entry, on both quiet and busy paths.

Use accelerated original plot work to fund any new work and pad to original pace. No measured idle interval is available. Cached sprite patterns and batched attribute writes are candidates. Classic DMA can upload pre-expanded bytes. Core-gated 3.03.00 DDMA can copy rectangles, but neither DMA path performs these per-bit shifts, erase/OR operations or ownership decisions. Measure mapping, setup, stalls, cache misses and the CPU fallback against whole updates. Timing and slot occupancy for a replacement are open.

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

- [local: Cyberun renderer] Observed two consumers of the same rectangle: native gameplay sees the composed bitmap, while hardware sprites need the pre-OR stroke and the scenery colour underneath it.
- [local: Cyberun cargo] Demonstrated separate ship-art and cargo states. The game itself marked the cargo taken, carried it and advanced the dock counter with the third part absent.
- [local: Cyberun trainer] Observed the enemy-count archive label targets the death counter. The documented hit and fuel checks both start it.

## Friction

- reuse: [none: existing startup restoration worked with the Cyberun tail address]
- retries: [local: cargo positioning] The camera's inverse offsets at $CE41/$CE42 must track its world position when reproducing the dock event.
- environment: [none: the owner's supplied interpreter, ROM and compressor were usable]
- hand-rolled: [local: two plot families] Followed shifted source bits through the outgoing copy to individual attribute writes.
- scratch: [local: design evidence] The game-specific probes, per-combination logs and OverSpec scripts stay with the private design work. The two short cargo RZXs and checked trainers stay in the reference folder.

## Technique use

- detect.buffer-layout-producer: used to follow the ULA rectangle through the scratch page and back to screen.
- detect.pacing-structure: used to locate the main update and measure idle time and even-port writes.
- detect.routine-removal: used to compare original state with both draw calls skipped separately.
- tools/probes/pacing_census.py: used at $F46C on a 500-frame cavern cut.
- tools/probes/routine_skip.py: used separately at $951E and $C4E1 with recorded input and R values.

## Stage log

2026-11-28, intake and stage 1 feasibility, approximately 15 minutes, one owner brief, no new decision round. Source e759250f, no Git writes per owner. The per-pixel reference and a timed renderer are the next proof boundary.
