# Darkman (Ocean, 1991, 128K)

## Next session

Recovered 2026-12-21: the shipped nxc 1.1 and 1.2 fixes, which reached the published patch but not this engine, are rebuilt here from the shipped patch. 1.1 (fix off): the tape start carries the memory reader (`plain_call`, `plain_exits` in darkman_hooks.asm; `plain_start`, `plain_tape` in darkman.py), so both tape sides load from memory with the clash fix off. 1.2: the street overlay sends its attributes after Ocean's own frame interrupt (`publish` in darkman_street_wait.inc) and follows each scroll step. `darkman_sprites.nex` is now `0d4551ac45a87e34fcda0a17f8c02ebd`, byte-identical to the shipped 1.2 build; the packaged tape table and site table equal the shipped ones, and the fix-off and fix-on builds with no cheats and all seven match the shipped patch. 1.2 awaits a Next playtest.

Stage 3 delivered: Darkman 1.0 (`darkman_sprites.nex`, MD5 `cce7b152dd3aeaabef9ec0ebc326ad5e`) verified and stamped; test copy in the owner's folder. Next: the owner's test and hardware checklist, then the 13 warehouse frames (close the sprite clip from the warehouse page-change hooks until the next line but one) and a recorded game over in chapters 4 and 6.

## New features
- New feature: No tape loading, both tape sides play from memory

## Round 12 report

(The run folder's REPORT.md could not be written; this is the round report.)

Stage 3 reached: Darkman 1.0 is built from the original Ocean tape, verified and stamped, and installed as the owner's test copy (/home/jon/nxc-test/Darkman 1.0 test/: Darkman.nxc, the tape, README.txt, "Captures 1.0"; both earlier diagnostics kept, MD5s unchanged). Chapters 4 to 6 match every reference frame, accepted interrupt and random read on both OverSpec cores and both keyboard routes. The 13 warehouse frames still differ (one scan line each). Emulated cores only.

### Chapter 6 from tape

- At its start Ocean exchanges BK6 bytes $2180-$3A07 (bank 3) into bank 0 at $1950 ($B484); the pose tables at $85D8 and $832A are chapter 4's. A composed bank 0 matched chapter 6's in all 16,384 bytes.
- During the BK6 checksum `prepare6` (asm/darkman_tape_later.asm) composes it in pages 196-197 and darkman_tape_later6.asm decodes it into pages 184-195. The pad returns at Ocean's tick and R on both cores (frame 10,699, R $47).
- The render picks the pages (`atlas_delta`), Ocean's cyan and the clip by the level byte $5BA0. The entry palette code took 7 T and one fetch more in chapter 6 (chapter 6 started 7 ticks late); both chapters now take the yellow path's cost.
- Display fixes: chapter 5's last Copper program closed the sprite clip (the render's program opens it); chapter 6 figures reach line 0, so the list goes in at line 300, not line 0; after a missed interrupt the program waits for line 128 first. The ending and game over render the page their first wait shows ($6785, $5D6F) and wipe with their own pad and R (`arm6`).
- Late updates: Ocean can reach its wait 2,211 ticks before the interrupt; the render needs 22,000 to 88,000. It reads the raster line: under 8 lines left, a fixed-cost exit closes the clip (a whole number of HALT fetches, R repaid; every chapter 4 update forced through it matched); in the figure loop it stops when the lines left cannot hold the list and hides the sprites from line 300.

| Chapter 6, both cores | Frames equal | Interrupts | Reads | Sites | Figure frames as sprites |
|---|---:|---:|---:|---:|---:|
| Main route | 2,507 / 2,507 | 822 | 16 | 3,459 | 2,157 of 2,427 |
| Other movement | 2,507 / 2,507 | 829 | 15 | 3,491 | 2,205 of 2,427 |

The other figure frames are late updates (5 and 8 fixed-cost exits, the rest stopped by the deadline). They show Ocean's bitmap, the same picture: chapters 4 and 6 draw the play area in one attribute in the figure colour, and every chapter 6 figure pixel in both routes lies on $45 (patch.xor-overlay-keep-ula). Chapter 4 keeps sprites on all 3,095 figure frames. Chapters 4 and 5 on this build: 7,101 frames, 3,110 interrupts, 1,647 / 1,646 reads, every site equal. With all seven cheats, frames 12,171 to 23,589 (9,608), 3,932 interrupts and 1,661 reads equal the all-cheats control on both cores. Evidence: pilot run folder tmp/r12 (audit-final.log, audit-allcheats.log, sprite-share.log; trace t12.c, r12_audit.py).

### The 13 warehouse frames

Ocean's damage and HUD screen selections through $8307 in mid-frame. Per core 120 pixels on 14 scan lines (3 to 23 each), figure ink shown black or the reverse, one frame each (13 of 5,089). In 5 cases the selection lands late in the line before (T 91 to 207) and the next line shows the old figure; in 9 it lands on the same line (T 4 to 91) and the differences start 11 to 133 pixels after it (tmp/r12/warehouse-13.log). The current rule (the new group from the line after) stays. Closing the clip from the page-change hook until the next line but one would clear the 5 next-line cases (41 pixels) and same-line pixels more than about 70 pixels after Ocean's OUT, where the hook first writes; the damage and HUD hooks have no spare time, so that needs them re-timed. Not attempted.

### Gate, stamp and delivery

- Pace 0.00% for chapters 4 to 6 (every update and interrupt at Ocean's tick). Side one runs byte-identical code to round 11 (only ROM $3300-$3326, the BK6 CRC entry and banks 86, 87 and 99 changed), so its earlier results hold. Flicker: every video frame of chapters 4 to 6 compared, none differs.
- Soak not completed: JNext could not warm-start these NEX files (build and control: "NextREG 0x03 config mode is still set").
- Cheats: all seven kept, off by default; all 128 selections installed exactly at 11 sites on both sides.
- `selftest.py --game darkman --verify --stamp` PASSED (14 profiles, both outputs rebuilt and verified). `check_sprites` (darkman_verify.py): 30 handoffs against Ocean's pulse loader, CPU fields equal, RAM equal outside `SPRITE_SITES`. Record: `sprites` output added, no longer excluded. Views with CRLF current; doccheck PASS. No shared code changed (no canary).
- Darkman.nxc 54,103 bytes, MD5 `a3859d36c64593a12421ef4f589bbc1e`, rebuilds `darkman_sprites.nex` (MD5 `cce7b152dd3aeaabef9ec0ebc326ad5e`) from the TZX: zero sites, zero residual, loading picture while patching, both tape halves from memory.
- OverSpec from the NXC menu, both cores: 977 steps over 24,772 frames to the ending, level checks passed; an all-cheats run reached the title.
- Open: the warehouse frames; game over in chapters 4 and 6 unrecorded (same code path and wipe as the matched ending); the soak; a board run.

## Round 11 chapter 5 in the engine

`nexclash/darkman_tape_rope.py`, `asm/darkman_tape_rope.asm` and `docs/profiles/darkman_tape_rope.json` install chapter 5 after the side-two BK3 checksum. It is the round 10 trial code minus dead bytes. On both cores and both keyboard routes all 7,101 frames from 12,171 to 19,271 match the native reference, with all 3,110 interrupts, 1,625 random reads, 3,685 update sites, the $5C68 exit and 48 ending painter calls. Pace changed 0.00%.

Ocean's helicopter painter can fall behind the beam in the cable rows (helicopter rows 30 to 39, X 16 to 23) and catch up below them. On frame 18,514 a sprite showed 50 cable pixels one frame early. Those cells are bright cyan on black, the sprite's own colours. Where that holds and no other sprite lies under the rows, the sprite leaves them transparent and Ocean's screen write shows them on the native frame (patch.xor-overlay-keep-ula). It applied on 2,633 frames per run (98,120 pixels, one 8 by 10 box each). Without the covering-sprite guard 586 frames failed. `cable_unit_tests()`: 13 guard cases and a negative control.

Chapter 6 still runs the chapter 4 hooks with the chapter 4 atlas. Its figures do not appear as sprites. Interrupts are accepted one tick off from frame 21,083, and by frame 21,300 the actor table at $AF3F differs from native. Chapter 6 runs from frame 21,082 to 23,504.

## Round 9 walking and rope scenes

With `later_sprites=True`, the BK0 checksum funds atlas preparation. Four painter hooks stage the walking sprites before the flip. Each core matched 3,135 frames, 1,033 updates and 1,069 interrupts per route, plus 22 and 21 random reads. The first main-route read returned $2B on frame 12,386.

The chapter 5 trial matched 1,821 draws and 1,625 reads per core through $5C68. On frame 18,514 the helicopter appeared early at x=130..134, y=57..65. The ending draws a 48 by 42 masked figure at $C873 and writes over actors at $C90B. The trial and scanout captures are in pilot evidence.

## Round 8 road and second tape side

With `road_sprites=True`, the road publishes the car, projectiles and explosions during Ocean's 416-byte scroll. On both cores the two routes matched all 2,945 and 2,950 frames, 705 and 842 updates, 23 and 33 reads, and 1,469 and 1,207 interrupts. Pace changed 0.00% in every third and the longest interrupt gap grew by 0.00 ms.

The chapter 3 NXC menu run reached the ending on frame 23,574. It matched all 2,593 and 2,609 refresh reads on 3.02.05 and 3.03.03 against the same package and input with native load continuation. Package size can change the entry phase.

The first chapter 4 pilot matched 3,580,048 opaque samples on its own timeline. On 3.03.03 its first switch returned to $942C at tick 3,992 against Ocean's 1,349. Round 9 repaid that work before the flip.

## Round 7 warehouse scanout

With `warehouse_rows=True`, hidden sprites are ready before damage and refills. The two damage routes matched all 1,668 and 1,616 reads to game over, and 3,988,976 opaque pixel checks. The movement route differs on 13 of 5,089 frames: on frame 6,294 six pixels of one line, where Ocean switches the bitmap mid-line and the line still carries sprites prepared during the previous line.

## Rounds 4 to 6 timing, photo rounds and menu runs

From the NXC menu, energy, level 1 skip and Ocean's title code reached all six chapters, the three photo scenes and the ending at frame 23,574 on both cores, both tape halves from memory. Against a control with the same menu and banks, all 2,599 refresh reads on 3.02.05 and 2,609 on 3.03.03 matched in frame, tick, address and value. Four uncontended CRCs fund 112 frames of sprite preparation; both builds returned to $BF67 with R=$58 at frame 416.

Per photo background, 18 reads, 228 wakeups and 440 waits matched, with zero wrong pixels on 1,145 face draws and 440 cursor holds and erases. The second background needs a flash palette for two blue cells. The street matched 222 reads and 679 updates to the trained exit, and 253 reads and 1,536 updates to game over at frame 6,181. Removing one HALT fetch changed a read from $0D to $0E at the same tick.

The level 4 and 6 checkpoints matched 360 updates each (22.001739 s and 21.88018 s), with every interrupt and AY write, and 858,399 and 871,950 opaque observations. Level 6 keeps pattern pairs while either screen uses them and batches actors at $8965.

## Round 3 sprite checkpoints

The separate `nexclash.darkman_sprites` checkpoint renderers (five profiles) leave Ocean's bitmap writes in place, switch to 28 MHz and restore the caller's speed. The rope atlas is 116 tiles in 14,848 bytes (58 DMA jobs or the CPU fallback); walking scenes and the road keep separate attributes and patterns per ULA screen; the road masks sprites under the dashboard and clears them with each screen clear. Per level the sampled checkpoints had zero differing figure pixels (537 to 659 display changes each); pace then was within 0.21% except level 6 (+5.52%), which rounds 4 to 6 fixed. Round reports in the pilot evidence hold the tables.

## Round 2 memory loader and display experiment

The player's input is the original Ocean 128K TZX, MD5 `df83ed0c07669720b9a98ec73e0ca2fd`. BOOT relocates a turbo loader to $BA00; the build starts at $BF2F with 1,488 bytes from BOOT, keeps the loader, puts the 53-byte tail at $BD00 and redirects the read at $BA82 into alternate ROM, which serves each requested file from Next banks 25 to 41. Ocean still compares names, checks both CRCs, unpacks and pages. After each side's checks a hook installs the selected cheat bytes in the loaded banks.

Since round 12, `python -m nexclash.darkman "Darkman (1991)(Ocean)[128K].tzx" Darkman.nxc` builds the 1.0 release from the tape; `darkman.package(tape, dest, diagnostic=True)` still builds the memory-loader diagnostic. `python -m nexclash.darkman_verify TZX [--package NXC]` compares the diagnostic with Ocean reading the TZX pulses (28 header or payload returns, two handoffs, all CPU fields but elapsed time, 7FFD, MMU and all eight banks, a one-bit TITLE error reaching Ocean's rejection); `--sprites` does the same for the sprite build with RAM equal outside `SPRITE_SITES`. The record uses the reproducible `darkman_tape_start.z80` plus the tape.

Round 2 also checked: the side-two entry through Ocean's settings copy at $6496, all 128 cheat selections against the loaded banks, the later cheats in paired original-release runs, level 2 page retention (a host model) and the level 5 type-10 figure (67 of 200 frames).

## Stage 1 evidence

The early snapshot target `Darkman (1991)(Ocean)[128K].z80` (MD5 `1d778f5a9691fcf4dbec960078a76d91`, PC $D4D7) and both recordings replay natively (30,274 and 46,404 frames; start MD5s `506154677af3a61237ce3cfc10bdefe5`, `abf8eae5139664a3efd1a2217a904131`). The tape's TITLE block holds the loading screen at file offset $1F52 (MD5 `41362d2840e91c42a1440549fea3ce4e`). The recordings run different code from the tape (for example level 2 energy at $A17B against the tape's $A189), so the patch targets the tape and no hook or POKE address is copied from a recording.

## Feasibility

Level 1 draws masked figures through IX ($9268, $92B1, $9543); foreground ownership includes opaque paper. A host model of both physical screens matched every street switch, and the warehouse after keeping the last mask per page. Figure CALL coverage was complete on street, warehouse and levels 4 and 6. The game paces itself with HALTs at $86E2 and $9026 (two interrupts per update) and runs with interrupts off between them, so a hook's time only matters until Ocean's next HALT.

## Trainers

Seven independent choices are off by default in the local diagnostic. Each location below is guarded in the original input bank. A trainer applied before a bank exchange has to patch the stored level image. The test compares actual update stores on both sides of recorded or directed play.

| Menu choice | Original location in snapshot (bank + offset) | Play result |
|---|---|---|
| Energy level 1 | 2 + $31EA | At $B1EA original energy fell from 31 to 30. OR A held 31. |
| Photo time after level 1 | 4 + $0528 | Four timer stores in 42 frames. The original units digit borrowed then counted 8, 7, 6. NOP held 0 at all four stores and prevented the borrow. |
| Mask time level 2 | 5 + $2316 | Four stores in 100 frames. The original mask counter fell from 9 to 5. NOP held 9. This routine matches the release byte window. |
| Energy level 2 | 6 + $1B89 | On the TOSEC game, right and jump produced a real hit in a 121-frame recording. The release $A189 stored 30 off and 31 on. The lab used the level 1 skip to reach level 2. |
| Energy level 3 | 3 + $260D | Five hits in the 254-frame level 3 continuation. The original energy fell from 31 to 26. The trainer held 31. The site matches the TOSEC image. |
| Time level 3 | 3 + $24B2 | Seven timer stores in 65 frames at $AAB2. The first store changed from 255 (borrow) to 0 and the units digit held 0. |
| Skip level 1 | 2 + $078E | New local choice outside the supplied archive. Change the offset of the paused debug-key branch from 9 to 0. Hold 1 and press Enter. In paired 600-frame runs from original play, only the enabled run reached $B2A7 at frame 7 and the next stage selector at frame 63. The global invulnerability flag stayed zero in both runs. External publication history is unknown. |

Six of eleven archive labels are in the diagnostic. Five later labels are withheld. The bonus timer after levels 3/5 repeats $C528. RZX2 reached that decrement and the altered first store held the digit, then its recorded inputs diverged. The later energy and mask checks held 31 and 9 in sampled RZX2 play. The level 4 bomb address points at an instruction operand in RZX2 and a decrement on the tape. At the corresponding recording site, four real updates dropped the digit code from 38 to 34 off and held 38 on. During level 6 three mask stores held 9 and a damage store held 31. The modified photo clocks diverged from recorded input at local frames 15 and 7 after levels 3 and 5, respectively. Level 5 lives fell from 2 to 1 off and held 2 on in the recorded rope section. The original-release second-load installation and combined effects of these five options are unverified. Never write their live addresses into the initial level's bank 2.

## Test copy and proof limits

The owner's folder keeps the two diagnostics (memory loader MD5 `1817758f50f2a5aa45e0278f93db4da7`, snapshot trainer MD5 `8f28896284b22a2692eb4b40a8538a4b`) beside Darkman 1.0. All results are from emulated Next cores; no board run yet.

## Release design and hardware checklist

Use all 128 sprite slots as needed. Start with DivMMC automap off. Convert moving actors, drawn effects and pickups. Keep the game palette, black lines, depth, pace, logic and screen reads. Add no white outline. Enhanced colours are deferred. For an integrated build, compare both display banks through a scroll and a damage flip, and exercise the rope foreground, road, photo round, messages, second load, restart and stage exits. Check actor display age, audio and accepted interrupts beside update timing.

Hardware checklist for 1.0 (untested on a board): the loading picture while patching; both tape sides load from memory; street, warehouse, road, chapters 4 to 6 with figures as sprites; the helicopter cable; the photo rounds; game over and restart in chapters 4 and 6 (the figures must vanish with Ocean's wipe); the ending; each cheat on its own; no flicker on page changes; both 3.02.05-era and 3.03 cores.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

- [local: Darkman] The 1.1 fix (clash fix off) left `darkman_sprites.nex` unchanged, so its MD5 could not show the fix was missing from the engine: compare the packaged tape table, site table and fix-off build with the shipped patch too.
- [card patch.xor-overlay-keep-ula §Use / do not use] When the play area is one attribute in the figure colour, an update the CTC-timed render cannot finish before the interrupt can hide every sprite instead: Ocean's bitmap shows the same picture. Decide by the raster line; at the edge use a fixed-cost exit that is a whole number of HALT fetches and repays R.
- [local: Darkman] A shared entry path must cost the same in every chapter: a palette branch 7 T longer in chapter 6 shifted its first interrupt by one tick and its random reads.
- [local: Darkman] Copper programs armed near the frame wrap: a WAIT for line 0 is missed when the Copper starts after line 0; wait for a middle line first.
- [local: Darkman] Check the sprite clip at a chapter entry: the previous chapter's Copper program can rewrite it after the entry set it.
- [local: Darkman] Running the render at 28 MHz broke the 14 MHz CTC phase reads by one tick; keep the timed part at the speed its phase table assumes.

- [card patch.xor-overlay-keep-ula §Use / do not use] A sprite cannot copy a painter that races the beam: its rows change a line ahead and as a whole. Where the cells already show the sprite's colours, leave the racing rows transparent so the game's own write shows them. Check that no other sprite lies under them.
- [local: Darkman] Build the chapter from the repository and byte-compare it with the proven trial NEX before re-running the audit. Here only dead bytes differed.
- [local: Darkman] Compare the rope helicopter row by row. The beam can pass its wide section and the narrow section can catch up in the same frame. A correct final pose and an exact update clock miss that intermediate picture.

- [local: Darkman] Check the finished frame too. Using three zero dashboard bytes at $AD37 for a fade gateway changed eight background pixels while every figure check passed.

- [local: Darkman] A 120-update timing cut concealed a sustained miss in level 6. Start at the first figure and retain the per-update video frame counts at least through update 360.
- [local: Darkman] The road dashboard at $AA25 replaces the figure pixels under its 40 by 24 rectangle. The restart clears two physical bitmaps separately at $5D30 and $5D51. The sprite lists have to follow those clears.
- [local: Darkman] A screen-page change without a draw can redisplay an entire earlier pose. Attribute equality distinguishes hidden residue from visible loss.
- [local: Darkman] The archive POKEs can be correct on the tape even when the recordings execute different operands. Follow each stored level image through its bank exchange.

## Technique use

- patch.preserve-r: helped separate a difference in the street refresh-register input from differences in the enemy update. Pairing all 48 reads reproduced the sampled state.
- patch.restore-speed: helped retain the caller clock on all four speed settings. The DMA and CPU fallback produced the same level 5 atlas.

- patch.xor-overlay-keep-ula: helped three times (round 12: chapter 6 updates too late for a sprite list show Ocean's bitmap, the same picture): identified when an ink-only overlay is ineligible, and in round 11 fixed the helicopter's beam race exactly by leaving its cable rows to Ocean's write. The observed figures use masks. Keeping the native ULA is useful when the overlay also respects publication and later foreground masks.
- detect.pacing-structure: helped locate two HALT waits and count accepted interrupts per update.
- detect.routine-removal: helped frame the comparison between omitting figure writes, retaining page history and preserving later visible writers.

## Lesson use
- [none: recovery of the shipped 1.1 and 1.2 patch bytes; no lesson card was read for it]

## Friction

- reuse: [local: used the toolkit replay cuts, masked-render traces, boot model and NXC packer]
- retries: [local: testing the actual selected screen bank exposed visible loss hidden by bank-5-only previews]
- environment: [local: OverSpec used an isolated data directory and the software SDL driver]
- hand-rolled: [local: page ownership and later masked overwrites required per-game probes]
- scratch: [local: stage-specific scripts, logs and images retained in the pilot evidence folder]

## Stage log

2026-11-28. One session, about 25 minutes, zero owner rounds. Reviewed intake, compared release code, tested rendering feasibility and delivered the original-graphics trainer diagnostic. Stage 1 remains open.

2026-11-28, round 2. Delivered the verified tape loader and seven grouped trainer switches. A level 5 masked sprite component passed its pixel comparison. The busy update timing blocked a release build.

2026-11-28, round 3. Built and tested sprite checkpoints in all six chapters. The road finish and warehouse page retention passed. Extended level 6 timing blocked release verification.

2026-11-28, round 7. Prepared hidden warehouse sprites before damage and health refills and recovered both damage reads. The per-frame display comparison exposed stale sprite pixels on mid-line screen changes.

2026-11-28, round 8. Integrated and verified the road from tape on two keyboard routes. The chapter 4 tape experiment passed its figure-mask check but changed the first screen-flip timing and subsequent random reads.

2026-11-28, round 9. Chapter 4 passed the two tape routes. The chapter 5 trial matched native game timing. Its mid-draw helicopter and its ending painter still block the display check.

2026-11-29, round 11. Moved the chapter 5 trial into the engine and fixed the helicopter cable with Ocean's own write. Chapters 4 and 5 match every frame on two routes and two cores. Chapter 6 remains on the chapter 4 hooks.

2026-11-29, round 12. Chapter 6 from tape with its own poses and the original timing; deadlines for late updates; ending and game over hooks. Chapters 4 to 6 match every frame on two routes and two cores. Verified and stamped Darkman 1.0 and installed the owner's test copy.
