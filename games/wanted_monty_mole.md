# Wanted! Monty Mole (Gremlin, 1984, 48K)

## Next session

Test version 1.1 on a Spectrum Next or NextTang with the Gremlin tape beside the NXC. Try O/P, Q/A, Space and Kempston. Check the beeper, a jump from a moving floor near the crusher, room 19 beside the magenta enemy, a cliff fall, death, restart and completion. Try all five trainers with the fix on and off. Record the machine, core version and room.

## Version 1.1

Player fix recovered from the shipped jattree/nxc 1.1 patch (issue 48): caller 0x8B8F draws ink 0 in the yard, white in the mine; the layer check skips empty shown tiles. Sprite NEX `1a6a8825cf7827625656a70cbc68a521` = that patch's build. Verified 2026-12-21.

## Version 1.0 software results

The title sprite NEX is 180,736 bytes, MD5 `1de678300cc8c7868bcf469af434dba8`. Both sprite builds reproduce the pace-test binaries. The control uses the original game and beeper ROM. The plain NEX uses system ROM3.

The loader starts both CTC channels after paging. The renderer keeps the game-readable ULA, draws scenery separately and displays figures in their original inks.

| JNext check | Result |
|---|---|
| Title input keyed to updates | 2,000 updates. Original 86.24 s, build 86.18 s. Whole run -0.07%, quiet -0.07%, middle 0.00%, busy -0.13%. All 100 windows of 20 updates lie between -0.83% and +0.10%. |
| Interrupts and sound on the title route | Longest gap 259.6 ms original, 199.7 ms build. The meter counted 48 port FE writes per second and zero AY writes in both. |
| Independent indoor and title runs | At all 2,000 updates per run the complete 6,912-byte screen, 320 sampled state bytes and both cumulative interrupt counts matched. Final acknowledgements and mine handler entries were 4,003 each indoors and 4,306 each from the title. |
| Indoor Kempston jump and climb | 600 updates took 24.14 s on both machines. All 581 overlapping 20-update windows ranged from -0.121% to +0.0994%. All 601 screen, game state and interrupt samples matched. Crusher Y was 167 at update 38. Each machine ended with 1,210 interrupt acknowledgements and mine-handler entries. |
| Random soak | 15 emulated minutes, 45,000 frames per machine, seed 1. Build 1,278 and control 1,292 distinct pictures out of 1,801 each. Both reached play. No freeze, loop or crash. |
| Flicker | Frames 800 through 1,099, seed 1. Zero out-of-step frames, vanished figures, one-frame attribute reversals and picture transients. Build 169 picture changes over 62 updates, original 165 over 60. |
| Look sheet | 24 figures from 12 captures. Zero cut, vanish and rim flags. |

The [title profile](wanted_monty_mole.jnext.json) releases right at update 1, walks on updates 15 to 22 and jumps on 50 to 55. Soak and flicker use frame-driven input. Set `NEXCLASH_JNEXT_CARD` to a NextZXOS image. The verifier gates the title and Kempston pace runs. HALT arrival within an interrupt period is diagnostic.

The [Kempston profile](wanted_monty_mole_kempston.jnext.json) starts at the indoor HALT after wanted.rzx frame 2,600. The old and original joystick reads both took 163 base T-states. The old build reached HALT 72 T-states before an interrupt and advanced update 3 one interrupt early. At update 38 its crusher was at 169 instead of 167. The corrected first window is 0.121% fast, down from 2.45%.

The limiter samples foreground and interrupt time together, charges partial sprite uploads, and carries late interrupt credit forward. In light rooms, jumping uses word stores for the first 128 marker bytes. All 1,210 mine handlers ran at native speed.

The version 1.0 NXC is 23,159 bytes, MD5 `dbe960e416ead58583f1def3950a5649`. Its only target is `Wanted! Monty Mole (1984)(Gremlin Graphics Software).tap`, MD5 `b0e0ce98a04c2372e679698f25fd56e1`. Seven copies recover 49,073 start bytes from the tape and four sites supply the remaining 72 bytes. During patching the firmware displays the 6,912-byte original loading picture from offset 258. Only 72 bytes under the “Patching” label differ. All 32 fix-on and 32 fix-off outputs matched their expected bytes. All 160 trainer event checks passed.

## Sprite design

All 30 plotter CALLs target 0xEBE0. Both shift paths converge at 0xEBF5 and pass 0xEC15 before the first pixel write. This hook uses the game's shifted 48-byte image, row table and column. Each occupied 16×16 tile uses one hardware slot. Three-byte row writes replace the corresponding tile pixels, including erased bits. An ownership mask and a 16 KiB expansion table update the 4-bit patterns. Empty tiles release their slots. Playfield and title clears hide all occupied slots.

The hooks preserve both ULA stores and the intervening background read. The main row publishes each source byte as it is written. Interrupt-side scenery writers synchronize the completed portion of the plot. The six-byte eraser and eight-row coal writer publish their destinations in the same way. Interrupt handlers restore the game's incoming speed during a 28 MHz row burst. A private IM 2 vector defers a gameplay interrupt received during mapped work and delivers it to the game after the mapping is restored. Code and small mutable state occupy a writable copy of the upper half of the original ROM in MMU slot 1.

The occupied tiles use the two Spectrum brightness levels, the outside silhouettes and the enemy record ink. Palette entry 8 provides visible black. Transparent zero leaves the ULA visible. No outline is drawn. Startup hides all 128 hardware sprites and disables DivMMC automap. Enhanced colours are deferred.

## Round 3 display and timing

At frame 26,433 in wantedold.rzx, the enemy ends at X 133. Its painter at 0xFC13 changes the cell from 0x47 to 0x43. Pixel (134,51) belongs to the white scenery. The gameplay bitmap stays in place. The game reads its original magenta attribute and the Timex Hi-Colour plane displays white. Text, coal, key, column and crusher attribute writers maintain that plane. At gameplay setup the original contents of physical page 11 move to page 36 so game addresses 0x6000 through 0x7FFF retain their contents. Title and playfield transitions reset the display selection.

An independent original-only run observed every attribute store, excluded the enemy ink writers, and applied each crusher BRIGHT bit operation. For each of five recordings, SHA-256 of all 6,144 displayed attribute bytes at every game update matches that oracle. The figure comparison checks the overlaid sprite patterns separately.

Figure preparation at 0xEC6F and 0xECA2, the row at 0xEC1B and several recurring scenery writers run at 28 MHz. The hooks restore the game clock. The first two bytes at 0xEBE0 also serve as a scanline lookup at the edge of the screen in wantedold frame 25,676. They must remain readable as game data.

| Recording | Frames | Timed intervals | Minimum margin in base T-states | ULA checks | Sprite checks | Scenery planes |
|---|---:|---:|---:|---:|---:|---:|
| wanted.rzx | 32,965 | 14,011 | 2,458.5 | 528,866 | 119,700 | 14,012 |
| wantedold.rzx | 32,088 | 13,792 | 68.75 | 530,438 | 118,982 | 13,793 |
| scripted.rzx | 2,870 | 552 | 31,670.375 | 20,354 | 5,617 | 553 |
| options.rzx | 10,969 | 778 | 31,670.375 | 21,081 | 4,516 | 779 |
| fall.rzx | 352 | 128 | 22,098.625 | 6,653 | 1,096 | 129 |
| **Total** | 79,244 | 29,261 | 68.75 | 1,107,392 | 249,911 | 29,266 |

The smallest modelled margin is 68.75 base T-states. All five suites exercised 30 caller contexts, eight speed/IFF cases, 480 row interrupt boundaries, 30 secondary-writer interrupt boundaries and three deferred interrupts. Each detected a deliberately corrupted upload. The independent check found 1,169 equal logical screens and two equal state samples in 2,000 updates. The first screen difference covers 25 bytes. A second pair started from the title and ran 2,000 updates with movement and jump inputs. The installed patch and original first differed in crusher Y at update 4 (157 versus 155). No hardware test has been performed.

### Shared Monty graphics

Compare the whole foreground including holes, first at its original coordinates, then translated and horizontally reflected. Of 202 observed nonblank Wanted bitmaps, 14 Monty poses matched Monty on the Run. The other 188 had no match in the four comparison sets. No observed enemy, coal or crusher mask matched. The recordings reached 20 of 30 main plot callers.

| Reference | Distinct comparison bitmaps | Equal at the same origin | Matching translated pairs | Matching reflected pairs |
|---|---:|---:|---:|---:|
| Monty on the Run | 4,038 | 0 | 52 | 8 |
| Auf Wiedersehen Monty | 244 | 0 | 9 | 3 |
| Monty Is Innocent | 79 | 0 | 6 | 2 |
| Moley Christmas | 108 | 0 | 9 | 2 |

Pair counts include different shifts of the same pose and symmetric images that also match on reflection. Wanted reuses the matching bits from its own tape at their original coordinates. Monty's foreground uses Monty on the Run's bright white, including outdoors. Moley Christmas also uses bright white and adds opaque black to enclosed holes. Auf Wiedersehen Monty and Monty Is Innocent use normal white for their Monty. Wanted follows Run's bright foreground and transparent holes. The comparison covers the recorded buffers for Run and Innocent, the frame-address range used by the Auf decoder, and the Moley frame bank and four pickups. The ten callers seen only in synthetic tests still have no natural appearance evidence.

The development NXC is 23,053 bytes, MD5 `d3d48756d1a09fb52a17b5fdd6527ae5`. Its exact target is `Wanted! Monty Mole (1984)(Gremlin Graphics Software).tap`, MD5 `b0e0ce98a04c2372e679698f25fd56e1`. The rebuilt sprite NEX is 180,736 bytes, MD5 `89f7970dfca8f9a9d7b84dc44b2fdafd`. The five trainer settings and keys are described below.

## Inputs and coverage

The main snapshot starts on the title picture, inside the ROM beeper at 0x03E1, IM 1, DI, SP 0x5FE4. Its MD5 is 2435c5b4870ee326f7ebab0de5efa4c2.
The newer RZX starts 41 RAM bytes away. All 40,960 bytes from 0x6000 up match the main dump. The older RZX starts at the IM 1 vector with a return to the options screen at 0x806A. Both recordings reach the ending. The verified-archive copy of wanted.rzx is byte-identical.
The candidate player file is the 49,411-byte main TAP, MD5 b0e0ce98a04c2372e679698f25fd56e1. Its bytes 258 through 7169 match all 6,912 bytes of the archive SCR and snapshot screen. The patch uses build_screen offset 258. The tape plus the start-state recipe reproduces the default NEX byte for byte.

| Recording | Frames | Calls to 0xEBE0 | Observed outcome |
|---|---:|---:|---|
| wanted.rzx | 32,965 | 57,503 | Completion with three lives |
| wantedold.rzx | 32,088 | 56,644 | Fatal enemy contact, then completion |
| scripted.rzx | 2,870 | 2,929 | Keyboard play and one life deducted |
| options.rzx | 10,969 | 2,552 | Keyboard and Sinclair menu choices, three lives deducted, game over |
| fall.rzx | 352 | 510 | Held Kempston right from the newer recording's frame 2600. Landed with fall count 142 |
| Total | 79,244 | 120,138 | Five complete replays |

### Coverage

The detailed survey used `--stop 2000 --top 20`. It reports 2,001 frame callbacks and 16 nearby CALL sites missed across the ranked routines. Whole-recording instruction counts cover 20 of 30 static CALL sites to the main figure plotter at 0xEBE0. No new site appeared in the three scripted recordings after the older completion was included. Ten sites have synthetic call coverage and no natural RZX visits. Their original contexts are listed below.

- 0x86D8, 0x86F3, 0x874A. The first two handle an animated sequence. The third draws after an options/input routine at 0x872F. The actor records and input path here differ from the observed main loop.
- 0xC673, 0xC6B2, 0xC6C7, 0xC828, 0xC83F. These use fixed coordinates and animation counters. Their screen or mode is unknown.
- 0xFB9A, 0xFC95. These use an IX-based actor layout different from the active six-slot loop. Code at 0xFC6A selects a graphic in 32-byte increments.

All 30 CALL instructions execute the common hook in the synthetic test. The test varies X across six positions including both edges and checks blank graphics and overlaps. It proves the entry path and geometry. Natural reachability and actor-specific colours in the ten unobserved contexts remain open. The secondary row writer at 0x8452 has two unseen callers at 0x843D and 0x8445. The interrupt row shifter at 0x90A8 and menu painter at 0x80FF have coverage at all 10 and all 6 static callers respectively.

## Feasibility

Techniques: `detect.gameplay-screen-readers`, `detect.pacing-structure`, `detect.routine-removal`.

- The 17 surveyed RAM routines were compared with 5 Monty on the Run, 2 Monty is Innocent and 3 Auf Wiedersehen Monty draw/paint entries from their reference snapshots. The toolkit found zero matching masked six-instruction windows in 170 comparisons. The generic and dedicated game detectors also found no engine.
- At 0xEBE0 the game shifts a 16-row figure into three bytes per row. 0xEC2E writes each figure byte. 0xEC59 reads the saved bitmap at screen address + 0x9260 and ORs it into the visible byte. In 177,984 measured writes, XOR would give a different result 2,611 times. Calls include drawing, blank images, items and death animation. A room snapshot at 0xD254 copies all 6,144 visible bytes back into the saved bitmap.
- A new draw may erase another figure's pixels. In 2,400 frames from wanted frame 950, 70 cross-actor byte writes cleared 82 previously set figure bits. In 500 frames from wantedold frame 25,100, 35 writes cleared 50 bits. Both directions occurred. A sprite that simply stays visible until its actor moves can show pixels the game has cleared.
- The point test at 0x9228 compares a masked screen bit with the saved bitmap. In wantedold, replacing the visible bit with scenery changes 11 of 84,604 reads at 0x9254. One of the resulting contacts costs a life. The crusher uses a separate three-byte screen comparison at 0x9168 and writes both bitmaps at 0x8E6B/0x8E6C. The 2,000-frame survey also counted 4,922 and 4,497 attribute reads at 0x8D15/0x8D34 and 2,570 bitmap reads at 0x8C02. Suppressing the painter needs a separate check on the values these readers consume.
- The main update calls the six-actor routine at 0x943D. Skipping that call gave **0/459 equal gameplay RAM comparisons**, zero runaways or input mismatches. Keep movement and collision state intact.
- The main loop waits at HALT 0x943C. Of 459 intervals, 404 used two interrupts, 52 used three and 3 used eight. The minimum / median / maximum slack was 456 / 19,716 / 63,796 uncontended T-states. The beeper changed output in 65 intervals. The survey saw 1,771 interrupts accepted and up to 24 bytes of ISR stack. These are measurements of the original.
- In stage 2 a CPU path was needed to shift bits, combine graphics and translate them into sprite pixels. Standard DMA could upload completed patterns. Core 3.03.00 DDMA can copy or fill byte rectangles but cannot implement the OR or the bit ownership rules. The verifier subtracts the full OUTI upload time in a second timing estimate. The stage 2 full check counted 60 deficits at zero transfer cost. No DMA speed-up was assumed.

## Design decisions

The first release should use the game's colours and black lines, with no white outlines. Convert Monty, enemies, effects and pickups drawn as figures. Keep scenery and text on the ULA and preserve the game's overlap, screen reads, sound and pace. Use the standard 128-sprite setup and disable DivMMC automap at startup. All trainers start off. Enhanced colours follow later. These are requirements for the sprite build.

## Cheats

The clean Gremlin TAP has five valid block checksums and matches all 40,960 bytes of the build snapshot above 0x5FFF. Both life initializers at 0xCE87 and 0xF7EA set three lives. The sole decrement at 0x9474 is intact. In 10,969 original frames the counter went 3, 2, 1, 0 and the game reached game over. The player tape is the untagged Gremlin release, CRC32 A50A88CC. [Tape catalogue](https://www.planetemu.net/en/rom/sinclair-zx-spectrum-games-tap/wanted-monty-mole-1984-gremlin-graphics)

| Menu option | Decimal POKE | Observed effect |
|---|---|---|
| Infinite lives | 38004,0 | Cancels the original decrement. The death animation still plays. |
| Safe to fall | 35874,255 | Raises the lethal fall threshold from 32 to 255. The captured fall count of 142 survives. |
| Stop crushers | 36301,201 | Returns before the crusher updater. The captured crusher stayed at Y 169. |
| Enemy contact immunity | 37607,17 | The recorded fatal encounter takes the enemy-removal path. |
| Freeze moving floors | 36657,201 | Returns at 0x8F31. Over 150 frames the original cycled through 66 floor states and 65 visible strips. The trained game retained one of each. |

The first four are the distinct effects from the two archive POKE files. Three duplicate entries and the alternate three-NOP immunity encoding were omitted. Both encodings converged in four comparisons across two contact states. The moving-floor trainer was found in this game's code. All five default off.

All 64 original archive-event checks passed. Five 1,000-frame follow-ups covered the original fatal encounter, lives and immunity. All 160 captured-event checks using the packaged opcodes passed. Each of the 32 combinations also ran for 150 frames on the moving floor and 350 frames on the cliff. All 16 with each relevant trainer gave its expected effect and all 16 without it followed the original behaviour.

## Recorded verification

| Recording | Frames | ULA checks | Figure checks | Timed intervals | Scenery planes |
|---|---:|---:|---:|---:|---:|
| wanted.rzx | 32,965 | 830,385 | 119,700 | 14,011 | 14,012 |
| wantedold.rzx | 32,088 | 828,787 | 118,982 | 13,792 | 13,793 |
| scripted.rzx | 2,870 | 33,032 | 5,617 | 552 | 553 |
| options.rzx | 10,969 | 35,917 | 4,516 | 778 | 779 |
| fall.rzx | 352 | 9,765 | 1,096 | 128 | 129 |
| Total | 79,244 | 1,737,886 | 249,911 | 29,261 | 29,266 |

All five scenery digests matched. The smallest margin was 461.125 base T-states at wantedold frame 11,488. Each recording supplied the 30-caller fixture, 860 row and 30 secondary-writer interrupt boundaries, three deferred interrupts, eight speed/IFF cases, eight interruptions of the timing code and a deliberately corrupted upload that the verifier detected. The sprite overlay preserved the room 19 white scenery pixel.

The verifier executes the assembled instructions from each recording's original register and memory inputs. It checks the 6,912-byte logical screen and live RAM at measured hook exits, then compares figure patterns and displayed scenery against the original writes. The comparison excludes R, patched instruction bytes and bounded dead stack space. The simulator retains the private timing words and advances the CTC across recording frame boundaries. The original boot ROM reads and tail checks run separately. The colour sheets contain 32 player drawings, 257 other figure drawings and 180 pickup drawings across 22 recorded room IDs. Reading the three untouched painting sheets produced zero edits. The two boot tails occupy 0x5F85+79 bytes for the plain build and 0x5F9B+57 for sprites. Plain uses ROM3 and differs at six ROM addresses in the first four recordings and four in the fall recording.

Earlier stage 2 tests found one wrong scenery pixel in room 19 and 137 late updates. Round 3 corrected the scenery and met the recorded budgets. Its free-running crusher diverged at update 3. Round 6 qualified the title and indoor reference routes. Round 7 corrected the additional Kempston route.

## Lessons

- [local: mine interrupt clock] Log the game handler clock and interrupted PC. Interrupting a turbo CTC read can accelerate the mine handler.

- [local: qualification route] Record key-release edges across the transition from frame-based start keys to update-based play. A held right key took both games back to the menu after only 27 updates. Preserve the independent route and state addresses beside the engine.

- [local: first arrival at HALT] Capture the first execution of 0x943C and the interrupt that woke the preceding HALT. Counting interrupts at 0x943D cannot distinguish two arrivals inside the same interrupt period. Two original controls provide a positive test of the clock comparison.
- [local: recorded vs free interrupt phase] From the fall seed the original RZX advances two interrupts to the next update. Free-running JNext with the original ROM, the same state and the same Kempston byte advances three. Preserve both time measurements when changing a hook.

- [kb lesson.interrupts-taken-is-a-pace: compare hardware and game counts] At update 3 both machines had acknowledged every available frame. The accelerated foreground reached its next HALT earlier. Compare the interrupted PC and the frames elapsed since the previous game update before introducing pending interrupt credits.
- [local: title frame counter] The screen copy returning to 0xF7D6 runs while the ROM interrupt still increments FRAMES. Its duration changes the state carried into gameplay.

- [local: Monty's point collision] The collision routine reads the visible bitmap and the room copy. In the older completion, eleven tested bits depend on that difference.
- [local: Monty's overlap order] A later three-byte row can erase pixels from a different actor. The two short overlap samples provide a regression case.

- [local: room 19 scenery] Check pixels outside the bounding box as well as the figure mask when the game paints whole attribute cells.
- [local: patch-only fix] 1.1 lived only in the NXC; a rebuild undid it. Fix the engine in the same change.
- [local: asynchronous drawing] Original crusher interrupts can land inside an unfinished 16-row plot. Compare visible tiles at ISR exits as well as at the game update.

## Lesson use
- [none: fix copied from the patch]

## Friction

- reuse: [local: compared three later Monty renderers by masked instructions before selecting a hook]
- retries: [local: the completion uses Kempston. Replaying its room state with right on Kempston produced the fatal fall.]
- environment: [none: the supplied Python, ROM and desktop emulator were usable]
- hand-rolled: [local: measured the two bitmaps at the point reader and the source bit ownership at the main plotter]
- scratch: [local: game-specific probes and scripts are retained beside the run logs for the next session]

## Technique use

- verify.update-locked-pace: helped. The named route measured 2,000 updates in lockstep, including the busy third and the largest interrupt gap.
- verify.frame-layer-capture: helped. The 300-frame capture compared picture changes with the original and checked sprites between game updates.

- detect.gameplay-screen-readers: helped: eleven bit differences in the recorded collision test.
- detect.pacing-structure: helped: the shortest play-loop wait was 456 T.
- detect.routine-removal: helped: enemy movement and drawing share the same routine.

- patch.xor-overlay-keep-ula: helped: preserved collision inputs and covered all 30 call paths. The OR plot requires per-byte replacement and the attribute painter also colours scenery.
- patch.iff-safe-read: helped: the hook restores both incoming interrupt states in all eight clock and IFF cases.
- patch.restore-speed: helped: all four incoming clocks were restored under both interrupt states.

## Stage log

- 2026-11-28. Stage 0 established the original OR plot, screen-reader dependency, shared entry and HALT budget from two completions and three scripted recordings.
- 2026-11-28. Stage 1 selected the retained ULA and a figure overlay. Stage 2 produced the engine, verifier and owner menu package. The resumed build passed the 2,000-frame quick comparison. Full release verification failed on scenery and timing. No release stamp.

- 2026-11-28. Round 3 corrected room 19, identified shared Monty poses, met the recorded budgets and replaced the development copy. Independent gameplay timing still prevents the release stamp.

- 2026-11-28. Round 4 traced the interrupt phase at update 3 and strengthened the release check. A raster-paced prototype passed both 2,000-update independent tests, including the title, death and restart. Its recorded timing still blocks packaging.

- 2026-11-28. Round 5. The same CTC prototype met all 29,261 recorded budgets and passed both independent screen, state and interrupt-count comparisons. Direct HALT timing still prevents release. The new release check rejects the prototype at the first measurable indoor interval.

- 2026-11-28. Stage 3 complete. The production CTC renderer passed the documented release gate and full selftest, and the toolkit stamped version 1.0. The owner test copy replaces the development NXC. Hardware testing is open.

- 2026-11-28. Round 7 corrected the Kempston timing and re-stamped 1.0 after all three routes and all five recordings passed.
