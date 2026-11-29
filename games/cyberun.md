# Cyberun (Ultimate, 48K)

## Next session

Stage 2, round 6 (uncommitted on `add-cyberun` over `9f59cb98`, NEX `522b9c20cdf774a8c869f00f19db8647`). The pace gate passes: four seeds of 600 matched updates, every 20-update window within ±2% both ways (worst 1.48%). Figures that share no cell with scenery ink or another colour stay on the ULA with the game's own attribute; the rest are sprites. All existing display, state, flicker, soak and trainer checks pass. The owner's test copy (`Cyberun.nxc`, clash fix plus four cheats) is in the test folder, unstamped.

Missing for the release: a registered `cyberun` engine (`auto`, `verify`, `unit_tests`, negative control, colour sheets and recolour per docs/ENGINE_CONTRACT.md), a verify recipe in the record, `selftest.py --game cyberun --verify --stamp`, and the hardware checklist on a real Next.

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

Round 2 (superseded by round 3). An offline atlas from the retail art, the $A2FA fades and the ship composite matched 43,027 draws across seven recordings. The ownership model checked 7,201,946 bitmap stores and 5,148,700 screen reads over 39,406 frames. Host-planned publication fitted all 11,460 update entries (10,466,150 samples) but peaked at 128 slots, and live piece search at m1 frame 3880 needed 812,785 candidates (5,689,495 ticks against the update's 3,017,184). In jon1 frame 2283 slot 65 lit (108,91) while a displayed half was rewritten.

## Game-driven cell compositor

Round 3. The game's own rectangle and direct plots collect dirty 16×16 cells; each of 64 slots has two 128-byte pattern halves and the inactive half is filled before the attribute switch. The selector reproduced all 11,460 recorded masks (10,466,150 samples) with peaks of 47 slots and zero writes to a displayed half across 165,274 uploads; the 65th cell is refused before publication. The compositor alone beat the original at m1 3880 (2,836,341 against 3,017,184 ticks), but the integrated game ran +30.85% over 40 updates, state differed from update 57 and both emulators froze five times in 15 minutes.

## Integrated timing and display

Round 4. Native rectangle LDIs stay and each finished row is mirrored; strokes are bound after the game's paint. JNext input is keyed right after the native Kempston poll at $B182, which made 601 controller values, mixed-memory samples and the five state bytes match on 600 intervals. Freezes went to zero in 45,000-field soaks on JNext and OverSpec, and seven cuts matched 194,049 figure and 5,150,452 scenery samples. Pace stayed 20.74% slow (worst window 44.52%), mostly the border wait.

## Round 5 timing and scanout

Round 5 (NEX `64b66655`). No border wait: a changed slot is committed when the beam is outside its old and new rows (two-line guard), deferred slots retry during shadow-bitmap band copies. Pens are bound once per 8×8 cell, a scenery cache follows the game's attribute writes, and the native fade's forced paper bits keep the native paper pen (2,589 opaque black samples matched). CTC channel 3 prices the accelerated motion routines. All 1,471 raster start phases on five timing shapes committed 64 slots safely.

Both 600-update averages passed (+0.27%, +0.11%), but seed 2 windows reached +9.87% (updates 521 to 540) and -14.19% (561 to 580): publication cost 223,034 ticks per update there, carried as limiter debt and repaid later. Pattern expansion was 91,342 of it; only 8 of 242 uploads matched the tile's previous pattern.

## Round 6 sprite-free cells

A dirty tile is checked per 8×8 cell at publication (`tile_check`, `cell_check`). A cell with figure bits needs no sprite when its bound pen is uniform and equals the native ink, native and clean paper (with FLASH off) render alike, and its lit bits are exactly the figure's (or the scenery ink renders like the native ink, with no owned bit unlit). A tile whose figure cells all pass gets no slot (a bound one is retired), its dirty byte becomes $80, and its figure cells take the native attribute in a composed attribute copy (page 40 $1800, `patch_native`) before one DMA to the shadow screen. A $80 tile is checked again at every publication (`tile_recheck`) because bitmap and attributes can change without marking it. Page 40 carries the pen keys ($0800 ink, $0900 paper plus FLASH).

Measured before building, on round 5's seed 2 window: 196 of 242 emitted tiles and 440 of 518 figure cells needed no sprite; the rest had two pens in a cell (68) or a pen differing from the native ink (10). Candidate 2 (skip a tile equal to its last upload) would have saved 8 of 242 uploads and was not built. Candidate 3 already existed for uniform tiles; round 6 applies it per band, so a tile with one mixed band expands only that band slowly. Other cuts: an unrolled dirty scan with a sentinel, a pending-slot sentinel, out-of-line scenery fixups.

| Seed 2, updates 521 to 540 | Round 5 | Round 6 |
|---|---:|---:|
| Publication, ticks per update | 223,034 | 138,169 |
| Pattern emission | 91,342 | 21,389 |
| Dirty scan and cell checks | 24,744 | 41,674 |
| Scenery reconcile | 36,090 | 30,047 |
| Commits and deferred band copies | 35,416 | 4,354 |
| Tiles emitted / sprite-free per update | 12.1 / 0 | 2.3 / 10.9 |

| 600 matched updates | Whole run | Thirds (by stock time) | 20-update windows |
|---|---:|---|---|
| Seed 1 | +0.03% | +0.03 / +0.27 / -0.05% | -0.69 to +1.19% |
| Seed 2 | -0.10% | -0.17 / -0.09 / -0.09% | -1.48 to +1.00% |
| Seed 3 | -0.27% | -0.63 / -0.21 / -0.20% | -1.00 to +1.43% |
| Seed 4 | -0.25% | -0.10 / -0.13 / -0.36% | -0.92 to +0.52% |

All 30 windows of each seed are within ±2% both ways; game state matched at every update. Interrupts stay off in both builds (no interrupt rule difference). Seeds 1 and 2 matched all 601 controller values, 690/689 mixer samples, 30/20 refresh operands, 603/602 entry R values, and at 11 seed 2 boundaries all 48,888 comparable RAM bytes and the register fields.

Display. The non-live fixture is unchanged (11,460 pictures, 165,274 uploads, zero shown-half or visible-line writes; 1,471 raster phases). The checkers now compare the composed picture: no sprite pixel outside the owned bits, and an owned bit without a sprite must sit in a cell showing the native attribute (ink lit, forced paper unlit). Seven cuts: 571 updates, 196,638 figure and 5,149,783 scenery samples, 0 errors, 2,589 opaque black; 509,920 owned pixels shown by the ULA. Four captured updates at four caller clocks and with R bit 7 flipped: 2,723 ordered native reads, 48,888 RAM bytes, 24 CPU fields, zero display errors. OverSpec 3,600 fields: 783,085 owned samples (638,531 by the ULA), no extra or missing bits, 26,636,656 black scenery samples and 4,103 forced paper samples right, peak 14 sprites. Negative controls: passing every figure cell gave 287 wrong scenery samples and 6,116/6,116 wrong forced paper; skipping the native patch left 599,030 owned samples missing.

JNext flicker over fields 650-949, 950-1249 and 1250-1549: no layer splits, vanishes or picture transients; the third window had one field with five attribute bytes reversed and no picture change (the original: 58 fields, 230 cells). Soaks: 45,000 fields each in JNext and OverSpec, no freeze, loop or crash.

`Cyberun.nxc` (31,055 bytes, MD5 `8310c1f3fa75c59eb529386bacfc782e`, version 1.0) carries the clash fix and the four trainers, all off. All 16 selections rebuilt byte for byte and booted to the expected 49,152 RAM bytes; each played 900 OverSpec fields (3,204 updates, 4,001,352 owned samples, 108,812,680 black scenery samples, zero errors, peak 9 sprites). The OverSpec menu showed the loading picture while patching and reached flight with all off and all on.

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

- Compare pace and sound with the original (press 5 at the patch menu) while scrolling, in busy caverns and during death.
- Watch figures crossing the purple ground and cavern walls: no clash, black lines kept, no outline, no flicker or tearing when a figure moves between ULA and sprite.
- Check menus, restart and game over for stale sprites; DivMMC automap after a real NEXLOAD boot.
- Collect and deliver real cargo with the ship trainer, try all four trainers together, then play through a game over with everything off.

## Lessons

- [local: Cyberun random input] The mixer reads executable bytes as data. Compare its original memory and refresh operands, and log the physical Kempston value at $B182 before attributing a later state difference to R.
- [local: Cyberun colour] A cell paint can recolour an earlier figure or the scenery. A subsequent scenery bitmap write can also retire only part of a figure.

- [local: Cyberun atlas] Measured complete source-pose matches even when subsequent erases leave only small fragments. The fade table belongs in the ahead-of-play atlas.
- [local: Cyberun publication] Decoded a wrong intermediate bit during a live pattern-half replacement even though the completed pictures matched.

- [local: Cyberun renderer] Observed two consumers of the same rectangle: native gameplay sees the composed bitmap, while hardware sprites need the pre-OR stroke and the scenery colour underneath it.
- [local: Cyberun cargo] Demonstrated separate ship-art and cargo states. The game itself marked the cargo taken, carried it and advanced the dock counter with the third part absent.
- [local: Cyberun trainer] Observed the enemy-count archive label targets the death counter. The documented hit and fuel checks both start it.

- [local: Cyberun pace windows] A 20-update window gains the limiter debt it accumulates: publication above the slack of the same updates shows as a slow window, then as a fast one while the debt is repaid. Compare per-update publication with the stock update length before changing the limiter.
- [local: Cyberun sprite-free cells] In the busiest window 81% of emitted tiles already rendered right on the ULA with the game's own attribute. Testing each cell's pen, paper, scenery ink and unlit owned bits before publication removed most pattern work.
- [local: Cyberun display checks] With figures split between sprites and the ULA, compare the composed picture; a sprite-layer comparison reports the ULA-drawn figures as missing.

## Friction

- retries: [local: Kempston timing] Keying the next hold immediately after the native read made the actual input stream reproducible across different video field cadences.

- reuse: [none: existing startup restoration worked with the Cyberun tail address]
- retries: [local: cargo positioning] The camera's inverse offsets at $CE41/$CE42 must track its world position when reproducing the dock event.
- environment: [none: the owner's supplied interpreter, ROM and compressor were usable]
- hand-rolled: [local: two plot families] Followed shifted source bits through the outgoing copy to individual attribute writes.
- scratch: [local: design evidence] The game-specific probes, per-combination logs and OverSpec scripts stay with the private design work. The two short cargo RZXs and checked trainers stay in the reference folder.
- retries: [local: flags after a pointer step] The first round 6 build read the empty-cell test's flags after INC H, classified every tile as needing a sprite and overflowed the 64 slots. Per-publication counters in one JNext run showed it.
- hand-rolled: [local: composed-picture checks] Round 6 copies of the colour, captured-update and continuous checks live in the design folder.

## Technique use

- patch.pixel-ownership: used to carry the ink owner through both ends of the dirty rectangle and compare surviving patterns.
- patch.pace-limiter: used in the assembled rectangle window with a host-supplied original duration and the caller's speed restored.

- detect.buffer-layout-producer: used to follow the ULA rectangle through the scratch page and back to screen.
- detect.pacing-structure: used to locate the main update and measure idle time and even-port writes.
- detect.routine-removal: used to compare original state with both draw calls skipped separately.
- tools/probes/pacing_census.py: used at $F46C on a 500-frame cavern cut.
- tools/probes/routine_skip.py: used separately at $951E and $C4E1 with recorded input and R values.
- verify.update-locked-pace: used for four seeds of 600 updates with every 20-update window checked both ways.
- verify.frame-layer-capture: used for three 300-field JNext windows on the build that moves figures between ULA and sprites.

## Stage log

2026-11-28, intake and stage 1 feasibility, approximately 15 minutes, one owner brief, no new decision round. Source e759250f, no Git writes per owner. The per-pixel reference and a timed renderer are the next proof boundary.

2026-11-28, round 2. Reached stage 2 with assembled packet and timing probes. The host fits all seven routes within 128 slots. Live pattern selection and scanout block the release. The original-renderer trainer diagnostic remains the player copy.

2026-11-28, round 3. Replaced live piece searches with dirty cells and proved inactive-half publication. Integrated pace, ownership and colours block stage 3.

2026-11-28, round 4. Seven captured routes passed the sampled ownership checks. Matched-input pace still misses the ±2% gate. See the integrated timing and display evidence above.

2026-11-28, round 5. Confirmed the native opaque black fade and removed the border wait. Individual 20-update pace windows still block release. See the round 5 timing and scanout evidence above.

2026-11-29, round 6. Sprite-free cells cut seed 2's busiest publication from 223,034 to 138,169 ticks per update; every 20-update window of four seeds is within ±2%. Display, state, flicker, soak and trainer checks pass; the unstamped test copy is with the owner. Engine registration, verifier and stamp remain.
