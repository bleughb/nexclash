# Hysteria (Software Projects, 1987)

## Next session

Stage 2, round 7. The 2 MB diagnostic passes the stock JNext pace comparisons and the exact OverSpec routes and recording. A second game started from the title fails the sprite pixel check on its first picture. The checked target is the plain conversion. The owner's NXC is the round 5 diagnostic.

Resume on `add-hysteria`. Compare the native and sprite game-over paths at $8F61 and $8F3B. Test a second keyboard game after the title returns. Check the first opening records, the ownership mask, the visible slots and the refresh register. The paired run and input schedules are in `pilot/runs/hysteria/to-test/tmp/round7`.

## Target and startup

The player file is the original `Hysteria (1987)(Software Projects).z80`, MD5 `744a9304515fb959cc2cc2abdef7eb80`. OverSpec starts at CHOOSE and reaches play. PC $818C is the keyboard read in the title sound routine. The snapshot is 48K, IM 1, interrupts enabled, SP $FFCC. Its game routines are already resident.

The one RZX segment starts on a 128K machine, PC $FFFF, IM 2, interrupts disabled, SP $FFCC, 7FFD $10. The extracted start has MD5 `d498c9919a8350d1f47d7034c0b829fc`. Of the 49,152 visible RAM bytes, 45,644 match the original. Four ranges match in all three inputs (original TAP, Z80 and RZX): main loop $8EBF, 97/97 bytes, masked plotter $A0C5, 166/166, damage $AE28, 36/36, contact $95E9, 47/47. The recording exercises the original edition's game code in a different machine state. Use it for evidence and build from the original Z80. The full original snapshot and the extracted recording start are distinct inputs.

Plain builds use a tail at $8708. All 80 original-start bytes were written first by $A6C1 in a 700-frame keyed run that reached $8EBF. All 79 replay-start bytes were written first there in the first 900 recorded frames. The whole survey also marks $8708-$87FF write-first. Both diagnostics passed the boot comparison with NEXLOAD printer-buffer overwrite simulated and DivMMC automap off. The ordinary stub otherwise loses 255 original-start or 256 replay-start printer-buffer bytes. The diagnostic explicitly restores them. For the original these 256 bytes are a row-address table: byte i is (4*i AND $E0) for i below 192 and zero thereafter. An eventual release can generate it at boot. The original plain NEX already takes all 49,152 game-bank bytes unchanged from the player file. Its only extra bank is the toolkit stub in bank 10.

The original TAP's block 3 begins at file offset 171. The loader reads $1B04 bytes to $4000. The first 6,912 payload bytes at offset 174 are the CHOOSE screen. The next four bytes are outside screen RAM. The extracted `hysteria-loading.scr` has MD5 `4bb503bcb4a1c1f5ee5b2492524fd7e8`. Use this SCR with `build_screen=nex` for the snapshot target. Offset 174 is relative to the TAP.

## Feasibility

The RZX header has 18,952 input frames. The survey counts 18,953 calls to advance the frame, including the terminal call. All six top routines passed the survey's CALL-site check (3/3, 2/2, 3/3, 2/2, 5/5, 2/2). Two JP entries to the masked plotter were outside that CALL check. The trace reached the end without desync.

The ordinary plot loops at $A103 and $A13D write (screen AND mask) OR graphic. In each gameplay update, the calls at $8EDE and $8EE1 draw figures. The call at $8EE4 repaints the foreground from row data and draws another figure at $A3E6. We compared each changed figure bit immediately before and after the foreground paint, before that later figure. The negative control keeps those earlier bits visible.

| Whole-recording check | Result |
|---|---:|
| Completed foreground passes | 8,545 |
| Passes reversing at least one figure bit | 1,159 |
| Byte observations containing a reversal | 11,046 |
| Figure bit changes reversed by the foreground | 20,625 |
| Later actor byte writes changing the same 152-167 line band | 62,450 |

At update 2, the byte at $5078 (x 192-199, y 152) went from $39 to $FF during the actor pass, then back to $39. Four changed pixels would show through the ground if the sprite stayed in front. Clipping every figure in that band also removes pixels the later actor draws. The private `foreground.png` shows the original, the failed overlay and the differing pixels for update 4,037.

A second path at $A181 uses the existing destination, mask, art and a separate screen read at $A19F (and five matching sites). Across 169 calls, 6,776 of 16,224 destination writes included 11,914 set bits contributed only by the sampled screen. For example, at update 1,666 the sample at $40B2 changes the result at $49F0 from $5C to $7F. A sprite generated only from the art and mask loses those bits. The screen-to-screen scroll instructions at $A93B and $A995 also read attributes. Whether any gameplay decision reads a changed figure attribute requires a separate check.

The main loop calls $AA5A. It enables interrupts, clears bit 7 of R and waits for the ISR to set it. Sound loops also test this bit between writes to port $FE. The loop disables interrupts at $8EC2 during drawing. The full survey counted 10,363 accepted interrupts. In the first 1,800 recorded frames, all 639 complete updates accepted one interrupt each. Median update cost was 137,534 T. Entry to the next accepted interrupt was 8,858 / 26,538 / 60,248 T minimum / median / maximum. The pacing probe put 7.51% below 5 ms and 81.38% below 10 ms. Those intervals can include beeper work.

## Design and hardware checklist

Keep the original draw order, colours, black linework, screen reads and pace. The first release calls for hardware sprites for every moving figure, including pickups and effects, with the 128-sprite setup and DivMMC automap off. Both trainers default off. Enhanced colours are a later round.

On a board, check a figure behind the foreground, the later actor in the same band, the screen-sampled effect, pickups, HUD, stage changes and returns to the title. Compare the original colours, black lines, update cadence and beeper. Check loader progress, DivMMC startup and the two trainer switches. The emulator checks below cover the recorded route. Board testing and scenes outside the recording remain open.

## Ownership and border publication

The round 3 build used fifteen guarded hooks to cover the plotters, projectile, foreground, glyphs, erases and presentation. The native game draws to its own bank 5 and reads back those bytes. The companion records which bits belong to figures. For a masked plot, graphic bits claim pixels even when the preserve mask is set. Scenery clears the affected ownership bits. Expansion reads ink and paper from the final native bitmap, including the sampled-screen contribution. The renderer applies the original 8x8 cell's ink, paper and brightness to each owned bit. Index zero is transparent and both ULA blacks map to opaque sprite index one. Four extra banks contain colour lookups generated from the Spectrum palette. Graphics and masks still come from the player's file. The independent verifier uses the shared OwnerPlane, sprite_tiles and sprite_changes with the native row events.

In round 3 all 128 slots were hidden at startup. Two banks of 64 pattern numbers let the game prepare the next picture while the preceding patterns are visible. Maximum use was 57. In OverSpec, all 8,545 transfers began at raster line 257 and had completed by line 281. Bank 7 matched the 6,912 native bitmap and attribute bytes every time. Comparison of all hardware patterns and positions at those boundaries found zero wrong pixels, zero stale visible slots and zero ownership mask errors across 40,699,616 covered pixels. The independent reference consumed 5,355,841 native row events, with 106,874 coloured tile pattern changes and 12,179 removals. This checks completed pictures in the recording. The decoded sprite palette also matched the native RGB333 colour at all owned pixels. The route contained ten visible colours, zero white ink samples and zero flashing figure cells. Physical scanout and other routes remain open.

Across 18,952 input frames, the two cores matched their game PC, SP, IFF, R and screen CRC at all recording boundaries. The native and diagnostic game made the same 3,230,684 bitmap and attribute reads in the same order, including each address, caller and value. Both made 35,942,121 writes. All 16,224 sampled-effect reads and 11,914 sample-only bits matched. All four boots from the retail and recording starts passed, both with and without the NEXLOAD printer write. The retail diagnostic regenerates the original row table at startup.

## Timing

The original waits at $AA5A with interrupts enabled and can make beeper writes inside that wait. The diagnostic restores the original clock before sound, but preparing and publishing a picture inside the previous DI window changes when the code reaches EI. The recording-driven comparison fixes interrupt acceptance at the archived fetch boundaries to compare game behaviour. Its 10,363 accepted interrupts therefore cannot establish the physical interrupt pace. With that schedule, the round 3 check found that 4,880 of 79,857 measured beeper intervals differ by more than one 128K scanline (1,824 ticks at 28 MHz).

Under real interrupt delivery in the OverSpec core, the same keys over 1,200 fields on the retail input produced 443 updates, 746 interrupts and 5,343 beeper transitions on the original. The border diagnostic produced 386, 684 and 6,843. All 442 original update intervals lasted two fields. Of 385 diagnostic intervals, 272 lasted two fields and 113 lasted three. An earlier version without the raster rendezvous ran 486 updates, including 87 one-field intervals. A separate attempt to publish after the native beeper left 395,565 wrong sprite pixels across the first 639 completed pictures checked. Neither schedule passed.

### Round 3 measurements

In gameplay the original beeper runs at $AA84/$AA8D or $AA9D/$AAA7 in the EI wait. IM 2 enters $ADC2, sets R and returns. Each of 443 retail gameplay handler bodies took 440 ticks at 28 MHz. Inserting a 512-byte DMA read of raster register $1F raised that to 3,417 ticks. Over 1,200 fields this still gave 443 updates and 746 interrupts, but changed the beeper from 5,343 to 5,624 transitions.

The isolated scroll probe moves the DMA read into the stationary delay or the first row of the native rotate. With P and O held in separate 1,200-field runs, each matched all 442 update intervals, all 745 IRQ intervals, the EI/DI timestamps and all 443 completed scroll exit R values. All 5,342 P-route and 6,602 O-route beeper gaps matched to the tick. The test used the retail clock at 3.5 MHz and included all three scroll branches. This probe has no sprite renderer.

On the recorded route, the first ground pass and intervening game work changed 6,443 of the 8,545 native screens between $8EC2 and $A2B0. Sixty had changed ownership masks. Even with the mask ready, producing the sprite patterns and staging their attributes took 79,963 to 506,315 ticks, median 355,447. In 8,209 pictures that exceeded 266,160 ticks, the larger of the two complete scroll times in the P-key retail test. This excludes waiting for the border and the final transfer.

The delivered colour diagnostic ran 411 updates and accepted 708 interrupts over the same 1,200 fields. Its first elapsed update interval was 1,049,271 ticks against the original's 1,247,040. Its first three-field interval was update 239 to 240. The original stayed at two fields. The recorded comparison found 4,880 beeper gaps outside one 128K scanline. Only the plain rebuild has a check stamp.

### Round 4 measurements

The builder reads the game's source tables for regular masked graphics, giants, the screen-sampled effect, raw strips and bolts. It prepares 145 distinct specifications with the game's shifts and both raw polarities. A replay of all 67,496 draw calls exercised 123 specifications. Interleaved coverage and image bytes allow the hook to check an atlas strip against the finished tile. Packed full tiles can use a palette group. Mixed tiles can use precoloured 8 by 8 pieces. Remaining cells expand from their actual covered bitmap and native attributes. Unchanged patterns keep their hardware ID. Maximum occupancy on the recording was 57 slots.

In the original, the bitmap and ownership mask stayed identical between the wait entry and exit on all 8,545 recorded updates and on 443 updates on each retail route. The hook stages attributes before EI, then copies the 6,912-byte bitmap and attributes to bank 7 at 28 MHz after DI at $8EC2. It publishes the hardware attributes and retains the 6,144-byte mask before the first ground call. All 8,545 wait-exit publications matched their independent native reference across 40,693,337 owned pixels. The ordered game screen reads also matched byte for byte. Preparation took 39,073 to 366,438 ticks, median 209,759. It exceeded the round 3 benchmark of 266,160 ticks in 958 pictures.

The 512-byte raster read now runs inside the real scroll hook. Across all 8,545 calls, $8ECC to $8ECF lasted 254,208 ticks stationary, 259,616 on branch 1 and 266,296 on branch 2. Both free-running retail tests had the same three respective durations wherever those branches occurred. Whole-loop timing still differed. The recording matched 0 of 8,544 update intervals and 1,805 of 10,362 interrupt intervals. Of 79,857 beeper gaps, 4,784 exceeded 1,824 ticks of error.

On P and O, each original and diagnostic ran 443 updates and accepted 746 interrupts over 1,200 fields. Only two update intervals on each route matched exactly. The diagnostic produced 6,304 and 6,012 beeper transitions against the original's 5,343 and 6,603. Local sprite colours and coverage matched all 443 pictures on each run. With the same keys, the finished screen or mask differed from the original at the corresponding update 349 times on P and 381 times on O. These figures preclude a release stamp.

### Round 5 measurements

The original CALL at $8EBF enters $AA5A in 136 master ticks. The first ground pass funds the wait-exit beam sample, bitmap DMA and sprite attribute publication at 28 MHz. During the original scroll, the diagnostic retains the ownership mask and prepares the ground and three background bands. Each of the three branch durations still matches. The level-open hook records the initial figure arguments, runs 896 native XOR iterations at turbo and rejoins the original loop for the last 256. The game gets its original clock and refresh register back. Native text rendering resumes between levels.

The Next CTC times the native drawing between ownership hooks at 28 MHz. The renderer uses that measured duration and the original 3.5 MHz clock ratio to return the saved time after preparing the next picture. It carries the same credit across a level transition. The recording reproduces all 8,544 update, 10,362 interrupt and 79,857 beeper intervals exactly, including both level restarts. All 8,545 completed pictures and 3,230,684 screen reads match the original. Maximum occupancy was 57 hardware sprites. The recording fixes interrupt delivery at the archived instruction boundaries.

With free-running interrupts on the 48K retail snapshot, both 1,200-field routes reproduce the first $8EBF at tick 175,661,669 and IRQ 304 at $AAB8 on tick 176,117,789. Both count 443 updates and 746 accepted interrupts, with two fields per update throughout. The first complete interval is 1,215,624 master ticks against the original's 1,247,040. IRQ 305 lands at $AAA3, 48 ticks before the original at $AAAC. P and O match 7/442 update intervals each and 343/745 and 339/745 interrupt intervals respectively. P has 5,635 beeper edges against 5,343, O has 6,186 against 6,603. The corresponding native screens or masks differ on 349 and 381 pictures respectively.

The original's 48K ULA stalls screen accesses at phases the accelerated instruction timer does not see. A separate control paced the same renderer at native wait times supplied by the test monitor. Both routes then matched every picture, update interval, IRQ interval and beeper gap. The diagnostic calculates its own timing from the game and carries no recorded deadlines. Physical Next play and scenes outside these runs are unverified.


### Round 6 measurements

The retail build projected scroll contention from raster phase, but credited a fixed cost per timer read. Both retail routes and the recording matched the OverSpec figures below. In stock JNext, state first differed at updates 119, 113 and 117 (P, O, recording). The longest IRQ gaps grew from 39.9 to 59.9 ms on retail and from 40.5 to 60.8 ms on the recording start. The O-route soak exposed a text hook that hid the interrupt vectors. Moving mask access to the top window fixed that path. All three 300-field flicker checks passed.

### Round 7 measurements

Both snapshot builds now project the native drawing work from the live game data and wait for an absolute counter target. The scroll reads the raster once per update and locates the line edge. The object loop has no counter reads. On-chip bank 7 holds the timer code and its temporary stack. The recording build preserves the rest of bank 7 and checks that the clock area is free. Its 128K PAL tables use 228 T states per line. The hook reads the hardware contention setting when it chooses the tables.

Both 1,200-field retail routes match 443 pictures and 746 IRQs. All 5,343 P and 6,603 O beeper events match on their original ticks. The full replay matches all 8,545 pictures, 10,363 IRQs and 79,858 beeper events. All 3,230,684 game screen reads match. On crowded recorded frames a coarse timer sample can arrive inside the final delay. The 128K hook has a short delay path for that case.

Stock JNext reaches all 443 update samples with matching game state on each route. The longest IRQ gaps for original and sprites both measure 39.9 ms on retail and 40.5 ms on the recording start. The existing RZX driver freezes the startup contention setting and supplies recorded interrupt boundaries. Free-running tests let the hardware apply the requested video timing and contention.

The sampled hit effect at $A184 reads two screen bytes and writes one per group. Its 16 rows have 288 contended bus accesses. The tables account for those accesses at their native phases. For example, the projected and original draw at 128K update 1,667 now both take 67,702 T states at the original entry phase. Moving the foreground tables out of the last RAM banks leaves room for a two-bank NXC menu.

The game-over transition still changes timing. The native and sprite builds enter $8F61 together, but the sprite build reaches $8F3B 652,768 master ticks late after the game-over text. Restoring the native printer calls in a test control recovers all 20,931 beeper edges and 3,458 IRQs in the 5,500-field run. A trial that also switches the display back to the native screen fails to initialize the next game safely.

A fresh start after game over exposes incorrect sprite pixels in the checkout. With the 128K recording keys, the first is at update 2,016, byte $489E, pixel (240,96). The game owns no pixel there. Through 8,500 fields the checkout accumulates 133,329 wrong pixel observations, 12,857 wrong colours and 3,602 mask bit errors. Both builds reach a second game. The stamp still covers the plain conversion. Retail NEX MD5 is `6424cf9e3862f91951f71c7e1d9f106c`. Recording NEX MD5 is `2aee3031814e7bf72db1fd3b5c49133f`.

## Patch menu

The private diagnostic targets the original 48K snapshot. Its two trainers default off. The assembled dot command rebuilt the exact expected 1,678,592-byte NEX for all four selections. The original tape screen remained visible outside the patch progress text. Turning the sprite option off returned the exact original snapshot. OverSpec opened the NXC menu, displayed the patching picture and reached play. The retail gameplay check exercised the NXC outputs through contact at update 93 and the movement decision at update 94. With energy off, damage cleared three energy bits in eight writes. With it on, no energy bits changed. With the movement switch off the timer was three and the next input check was skipped. With it on the timer was zero and the next input check ran.

## Cheats

The archive's only entry, Infinite Energy, writes 201 to 44588 ($AE2C), changing RET Z to RET. It returns before the code that depletes the energy display and tests it for exhaustion. Keep it. A separate candidate, Move after contact, writes 0 to 38412 ($960C), the immediate operand of LD A,3. It removes the three-update wait before directional input resumes after the traced contact. It leaves the damage code active. It was found in the original code. Publication priority is unknown.

At update 225 the contact routine sets ten pending damage ticks. Four branches ran the original game instructions from this contact to $8F17. The unmodified branch matched the recording on all 49,152 visible RAM bytes and all 26 compared register fields. Update 226's recorded movement check was then run in isolation with each resulting timer.

| Energy | Move after contact | Damage ticks left | Energy pixels cleared | Movement timer | Next movement check takes input |
|---|---|---:|---:|---:|---|
| Off | Off | 9 | 4 | 3 | No |
| On | Off | 10 | 0 | 3 | No |
| Off | On | 9 | 4 | 0 | Yes |
| On | On | 10 | 0 | 0 | Yes |

All four passed this hit and the separate retail contact above. Behaviour beyond the two tested encounters remains unverified. No archive entry was dropped. Omit the separately published 44527,201 alternative. It returns from $ADEF before both the damage path and the distinct branch at $AE09. [1994 cheat listing](https://zxpress.ru/en/books/chapter/2190)

## Lessons

- [local: Hysteria foreground order] The two calls to $A38A bracket different actor sets. The second hides earlier figure pixels and plots a later actor in the same band.
- [local: Hysteria effect at $A181] Sampling screen bits changes the effect even when its graphic and mask are held fixed.

- [local: Hysteria scroll time] The three scroll branches can fund a phase sample with equal final R and elapsed time. The earlier ground pass changes the picture before this point.

## Technique use

- patch.pixel-ownership: used the shared reference with the assembled sprite slots at every completed gameplay picture.

- detect.pacing-structure: used the wait entry and beeper calls to measure the original pace.
- tools/probes/pacing_census.py: used with update $8EBF and limiter $AA5A for the first 1,800 frames.
- patch.xor-overlay-keep-ula: helped reject a fixed front overlay for masked actors with a later foreground.
- patch.attribute-shadow: helped distinguish the attribute scroll from evidence of a gameplay decision.

## Friction

- reuse: [local: Hysteria-specific draw phases] The foreground comparison uses the order of three calls in this loop.
- retries: [local: two recording states] The movement check happens in the next update. The comparison now checks the hit and the next input branch separately.
- environment: [none: the pinned tools and local inputs were available]
- hand-rolled: [local: Hysteria effect] Counted the contribution of its second screen source at the six stores.
- scratch: [local: Hysteria regression inputs] The private run keeps the phase comparison and trainer probe for the shared renderer. No shared probe was added.

## Stage log

2026-11-28. Stages 0 and 1. About 10 minutes, roughly 50 tool calls, zero design questions. Stage 2 is gated on the shared renderer.

2026-11-28. Stage 2. Built and tested the ownership, border and deferred-publication variants. The border variant reaches the diagnostic test folder. The checked stamp covers the plain conversion. Timing, original colours and board verification are open.


2026-11-28. Stage 2, round 3. Verified native colours on all recorded pictures, tested the interrupt and scroll timing probes, and replaced the owner's diagnostic. The full sprite timing gate and board test remain open.

2026-11-28. Stage 2, round 4. Delivered the atlas and wait-exit DMA diagnostic. The integrated scroll time passed. The sprite release awaits whole-loop timing and matching gameplay on both retail routes.

2026-11-28. Stage 2, round 5. Full recording timing passed. Free-running retail timing remains the release blocker. Delivered the checked diagnostic and both optional trainers.

2026-11-28. Stage 2, round 6. Retail contention passes both 1,200-field OverSpec routes. Release is blocked by the stock toolkit pace and interrupt results.

2026-11-28. Stage 2, round 7. Both retail routes and the recording pass their exact comparisons. The staged 2 MB diagnostic boots from its NXC menu. Game-over timing and second-game sprite ownership block release.
