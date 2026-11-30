# Hysteria (Software Projects, 1987)

Techniques: `patch.pixel-ownership`, `detect.pacing-structure`

## Next session

Stage 4, Hysteria 1.0 in the owner-approved figure colours (2026-11-29): one colour per kind, from `docs/profiles/hysteria_kinds.json`. The release targets the original retail snapshot, with the tape loading picture and two optional cheats. The next test is on a physical 2 MB Next. With both cheats off, play the first level until a skeleton touches the warrior, then play through game over and start two more games. Check each kind's colour over different scenery, the shared cells when figures overlap, the TIME FLIES screen between levels, the title music, and scrolling behind the foreground. Also choose COLOUR-ZX81 (5 at CHOOSE): every figure is bright white with black detail. The bolt is bright red (owner, 2026-11-30). A repaint is a new kinds table, then rebuild, verify and stamp.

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

Keep the original draw order, black linework, screen reads and pace. Every moving figure is a hardware sprite, including pickups and effects, with the 128-sprite setup and DivMMC automap off. Both trainers default off. Since 2026-11-29 each figure kind has one owner-approved colour instead of its screen cell's ink and paper (section "Figure colours").

On a board, check a figure behind the foreground, the later actor in the same band, the screen-sampled effect, pickups, HUD, stage changes and returns to the title. Compare the original colours, black lines, update cadence and beeper. Check loader progress, DivMMC startup and the two trainer switches. The emulator checks below cover the recorded route. Board testing and scenes outside the recording remain open.

## Ownership and border publication

The round 3 build used fifteen guarded hooks to cover the plotters, projectile, foreground, glyphs, erases and presentation. The native game draws to its own bank 5 and reads back those bytes. The companion records which bits belong to figures. For a masked plot, graphic bits claim pixels even when the preserve mask is set. Scenery clears the affected ownership bits. Expansion reads ink and paper from the final native bitmap, including the sampled-screen contribution. The 1.0 renderer applied the original 8x8 cell's ink, paper and brightness to each owned bit (now one colour per kind: "Figure colours"). Index zero is transparent and both ULA blacks map to opaque sprite index one. Four extra banks contain colour lookups generated from the Spectrum palette. Graphics and masks still come from the player's file. The independent verifier uses the shared OwnerPlane, sprite_tiles and sprite_changes with the native row events.

In round 3 all 128 slots were hidden at startup. Two banks of 64 pattern numbers let the game prepare the next picture while the preceding patterns are visible. Maximum use was 57. In OverSpec, all 8,545 transfers began at raster line 257 and had completed by line 281. Bank 7 matched the 6,912 native bitmap and attribute bytes every time. Comparison of all hardware patterns and positions at those boundaries found zero wrong pixels, zero stale visible slots and zero ownership mask errors across 40,699,616 covered pixels. The independent reference consumed 5,355,841 native row events, with 106,874 coloured tile pattern changes and 12,179 removals. This checks completed pictures in the recording. The decoded sprite palette also matched the native RGB333 colour at all owned pixels. The route contained ten visible colours, zero white ink samples and zero flashing figure cells. Physical scanout and other routes remain open.

Across 18,952 input frames, the two cores matched their game PC, SP, IFF, R and screen CRC at all recording boundaries. The native and diagnostic game made the same 3,230,684 bitmap and attribute reads in the same order, including each address, caller and value. Both made 35,942,121 writes. All 16,224 sampled-effect reads and 11,914 sample-only bits matched. All four boots from the retail and recording starts passed, both with and without the NEXLOAD printer write. The retail diagnostic regenerates the original row table at startup.

## Timing

The original waits at $AA5A with interrupts enabled and can write the beeper inside that wait. It disables interrupts at $8EC2 for drawing. Rounds 3 to 7 (2026-11-28) moved the renderer's work into native time. The scroll samples the raster once inside the native scroll, whose three branches keep their durations of 254,208, 259,616 and 266,296 ticks. Native drawing runs at 28 MHz. The build projects the original duration from live game data, using 48K and 128K contention tables and the hit effect's 288 contended accesses. It then waits for an absolute CTC target. Picture preparation spends the saved time and settles before the native wait. On-chip bank 7 holds the clock code and its stack. The level opening runs 896 of the 1,152 XOR iterations at turbo and returns the last 256 to the original loop. Round 7 matched both 1,200-field retail routes (443 pictures, 746 IRQs, every beeper event) and the full recording. Game over stayed late until round 8. The per-round measurements are in the private run reports (rounds 3 to 7).

## Round 8 release

Game over leaves the update through $9D55 and $8F58, before the normal $8F1D publication path. Round 7 left the opening capture bypassed and the prior slot attributes enabled. On 128K update 2,016, slot 9 still displayed pattern 102 at (240,96). The new picture needed only nine slots, numbered 0 through 8. Its live mask at $489E was already zero. The hooked printer also spent 652,768 extra master ticks printing game over.

The renderer tests the same death flag and countdown as the game. It restores the twelve deferred native instructions while the last picture is staged. After the original last ground pass it hands the ULA back to the game for native printing and music. The next opening captures its own figure descriptors. Within its existing draw allowance it retires old slots, clears the 6,144-byte live mask, invalidates cached tiles and patterns, then rebuilds the first picture. Normal level changes keep their existing path. A short final wait in on-chip RAM handles late counter samples to one master tick.

Three independent free-running OverSpec comparisons ran for 24,000 video fields each. Each reached game over three times. All update, IRQ and beeper event timestamps, fields, PCs and values matched. All completed pictures matched the reference bitmap, ownership, native RGB and hardware slots. The displayed game-over and title fields matched both the framebuffer CRC and live ULA CRC.

| Input | Pictures | IRQs | Beeper edges | Game-over and title fields |
|---|---:|---:|---:|---:|
| Retail P | 4,513 | 19,421 | 167,348 | 14,661 |
| Retail O | 5,202 | 18,733 | 144,087 | 13,283 |
| Free-running 128K | 7,388 | 16,545 | 110,839 | 8,707 |

The full RZX has 18,952 input frames, 8,545 checked pictures, 10,363 accepted interrupts and 79,858 beeper edges. All 3,230,684 ordered screen reads matched. All three starts passed the stock JNext pace and flicker gates. Their 15-minute soaks found no freezes. The 128K JNext soak returned to title later with sprites and counted 245 distinct pictures against the original’s 172. The timing difference in that soak remains open. The final release needs a 2 MB Next. Physical display, sound and input remain to be checked.

The release verifier uses the OverSpec classic core, a C compiler, SkoolKit and the recording's own embedded start. Set `NEXCLASH_OVERSPEC_CORE` to the classic source directory. Run `python -m nexclash.hysteria_verify /tmp/hysteria-probe` and set `NEXCLASH_HYSTERIA_PROBE=/tmp/hysteria-probe` for the maintainer selftest. The probe checks its identity against the current source and exported hook addresses. The stamp compares the original and sprite builds over the recording, then the actual 48K release over three retail games. For a normal rebuild, stage `hysteria-loading.scr` beside the player's snapshot.

## Figure colours (2026-11-29)

The owner approved one colour per figure kind on the review sheet (`Hysteria_PAINTING_SPRITES.png`, 27 kinds). `docs/profiles/hysteria_kinds.json` keys all 145 atlas figures to their kind and colour. The hit shimmer is the warrior's front stencil drawn by the sampled effect at $A184, so its draw routine marks it. A figure listed under two kinds must share one colour (small pellet and shield orbit). The build refuses an atlas figure without a kind. An owned pixel shows black where the native bitmap has ink and the kind's colour elsewhere. The bolt shows its colour on the ink. Black-on-black cells stay black, as before. The twelve colours use palette offsets 1 to 12 and the same coloured pieces as the old twelve attribute groups. Offset 13 is black on black and is written when tracking starts, which leaves the setup's interrupt phase unchanged.

Each draw adds its strip window and colour group to a per-tile list in MMU page 45 (mapped at $C000 only while figures are selected and patterns prepared). A cell the newest figure explains exactly uses that figure's coloured piece. Other owned bits take the newest listed figure that covers them. A cell with two figures is expanded once in the colour that owns more rows. The other colour's paper bits are then switched with XOR. Cells with a bolt use slots and painting. Mixed tiles reuse their pattern only when a 24-bit hash of the figure list is unchanged. Lists are cleared only for the tiles the picture touched. The ownership strip clear now writes with PUSH when interrupts are off, which every recorded caller has. That pays for the colour work.

Level ends now hand the screen to the native ULA with all slots hidden, as game over does. In the 1.0 release the TIME FLIES screen stayed hidden behind the last gameplay picture. On the recording, 743 of 1,341 level-end fields differed from the original. All 1,341 now match.

| Check | Result |
|---|---|
| Full recording, OverSpec | 18,952 frames, 8,545 pictures, 10,363 IRQs, 79,858 beeper edges, 3 level ends (two TIME FLIES and the completion text). The event streams match, including a displayed-picture CRC for every level-end field. Every owned pixel matches its kind colour. |
| Retail, three games | 17,500 fields, 4,513 pictures, 12,921 IRQs, 84,063 beeper edges, 3 game overs. Game-over and title fields match. |
| Game's own COLOUR option | Owner, 2026-11-30: with COLOUR-ZX81 ($8AE0 set at CHOOSE) every kind is bright white with its black detail. `activate_tracking` latches the option each game, and the draw maps each kind to the bright white group (a bolt to offset 14, bright white ink on black, with no coloured pieces). The stamped verification adds a third route that presses 5 at CHOOSE: 14,000 fields, 4,394 pictures, 9,532 IRQs, 53,644 beeper edges and 3 game overs match, each pixel white or black as expected. JNext on a ZX81 P route: pace +0.00%, lockstep to update 442, no flicker, and the soak in step (103/104 distinct pictures, 48.8 IRQ/s). The default is colour. |
| Bolt | Owner, 2026-11-30: bright red instead of bright yellow. It shows on the yellow ground (picture 2,170) and in the sky (2,299). The City wall proposal screen now differs only in the bolt's 34 pixels and the magenta shade. |
| Kinds over scenery | 25 kinds drawn. 17 cross two or more paper colours in one picture. Five sit on one paper per picture but on two or three across pictures. The pointed, curled and crossed targets were seen on one paper only. Small pellet shapes are counted as shield orbit. Mixed table windows are never drawn. No owned pixel in a non-black cell lacks a listed figure. |
| Proposal screens | Pictures 848, 4,037 and 7,950 match the proposal pixel for pixel, apart from the Next's bright magenta shade (255,36,255), which the original picture has too. |
| Stock JNext | Pace on P, O and recording start: +0.00%, lockstep to update 442, interrupt gaps 39.9/39.9/40.5 ms. Flicker: 0 out of step, 0 vanished on all three. Soak: P 117/118 distinct pictures, 48.6 IRQ/s and 534 FE/s, as the original. O: 182/182. The recording-start soak still differs (238 against 172), as in 1.0 (245). |
| JNext preparation slack | On the P route over 4,000 frames the smallest wait before the deadline is 8,694 master cycles, at frame 2,244, where a skeleton touches the warrior. 1.0 kept 55,064 there. An earlier colour build missed that deadline and the P soak drifted. `tools/probes/hysteria/jnext_prep.py` measures this. |

## Patch menu

The stamped Hysteria.nxc (figure colours, red bolt, ZX81 option) is 230,479 bytes, MD5 `804b7cc1026bcdaaa518efe16a000763`. It targets the original 48K snapshot. Its two trainers default off; the four selections give NEX MD5s `c5a8e65c`, `0c592161` (move after contact), `9e008b9c` (energy) and `10a7a3df` (both). The assembled dot command rebuilt the exact expected 1,678,592-byte NEX for all four selections. The original tape screen remained visible outside the patch progress text. Turning the sprite option off returned the exact original snapshot. OverSpec opened the NXC menu, displayed the patching picture and reached play. The retail gameplay check exercised the NXC outputs through contact at update 93 and the movement decision at update 94. With energy off, damage cleared three energy bits in eight writes. With it on, no energy bits changed. With the movement switch off the timer was three and the next input check was skipped. With it on the timer was zero and the next input check ran.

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

- [local: Hysteria kind colours] One colour per kind needs the last owner of every pixel, and the overlap cells cost most. Per-tile figure lists, a two-figure XOR path and lazy list hashes kept the crowded JNext picture inside its deadline.
- [doc docs/CHECKS.md §soak] OverSpec ran the preparation about 1.6 times faster than stock JNext. A build that matches every OverSpec tick can still miss a JNext deadline. The JNext P soak exposed it, and `tools/probes/hysteria/jnext_prep.py` measures the wait left per update.
- [local: Hysteria list hash] A cache hash built from slot numbers rather than strip windows collided and reused stale colours. Hash the content.
- [local: Hysteria level end] The level-end message was never shown in 1.0. Only a displayed-picture comparison for level-end fields exposed it.
- [local: Hysteria setup phase] One more palette-loop iteration in setup moved the first title interrupt by 19 ticks. Write new palette entries outside the timed setup.

- [local: Hysteria game over] The terminal branch skips the normal frame exit. Retire the staged slot list and rearm opening capture at the native game boundary. A zero live mask alone leaves a previously uploaded slot visible.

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
