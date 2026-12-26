# Double Dragon

## Next session

The owner chose cyan and black for moving figures on 2026-11-28. The Stage 3 software build was verified and stamped on 2026-11-28. It is Double Dragon 1.0, sprite NEX MD5 `db4bc831a4bf171efbf59ba1801775f7`. The next round is Stage 4 on a physical Spectrum Next. Start with the original Mastertronic Plus tape and `Double Dragon.nxc` in the owner's test folder. The hardware checks are below. The Stage 1 observations are retained as the original-game baseline.

Double Dragon 1.1 (2026-12-01, built, not on hardware): the fix off runs without a tape. See "Tape start". The fix-on and plain MD5s are unchanged.

## New features
- New feature: No tape loading between the missions

## Target and start

The specified TOSEC TAP is 172,027 bytes, MD5 `11bdbca5dedd65688699b1a646ccd36c`. Its 20 blocks include a 6,912-byte display at file offset 4,128, MD5 `260999cf3f031e93c6fe722f435f7143`. Block 5 has extra trailing bytes. The game asks for exactly 6,912. Use `build_screen=4128`.

The RZX is `21993330c5b800a068d06c6cda185ef3`. The start has PC $EF40, SP $5B4E, 7FFD $10 and IM 2 with I=$E2. The original TAP loader and the first graphics block match the recorded RAM in all 4,000 and 13,552 bytes. Of 20,726 main block bytes, 20,725 match. The loader writes the difference itself at $EACD ($D718 goes from $E6 to $66). The seven main blocks each match their recording at 20,725 of 20,726 bytes. In missions 2 through 7 the one differing byte is the immediate operand of the HUD mode switch ($01 on tape, $00 in RAM). Each overlay has six stores to that operand. Each archive life site holds the tape's original DEC A.

The first recorded start needs 66,264 literal bytes in the stock tape table, above the 8,192-byte limit. Four unused 16K banks account for 65,536. A fresh simulated 128K tape load reaches $EA9C after the three data loads. Its unmodified stock table needs 499 literal bytes. The diagnostic uses that machine's v2 register header and seven named copies into zeroed RAM. These supply the screen, both game blocks, the loader and the two-byte IM 2 handler at $5B5B. The handler comes from block 4 at the loader's own source address $EADA. Total 45,192 bytes from tape, zero literal bytes, 133-byte TAP1. The normalized start is `double_dragon_start.z80`, MD5 `4d0e210215d820b31a5d9f4d2809585f`.

At the same v2 frame phase, the normalized start and the full tape-loaded state agreed at 300 consecutive presentations on the entire ULA, all simulator registers and $9056-$E14B. An initial comparison using the v3 frame phase on one side diverged. The v2 format carries no v3 frame phase. The 79-byte startup tail at $AE80-$AECE was write-first in 79/79 bytes in the first 1,501 recorded frames.

## Feasibility

Keep all seven snapshots. Each starts a different mission. Each input segment completes independently. Stripping the later snapshots loses the tape-load transitions at the first boundary. The survey's 15,001 frames reached all counted CALL sites to its top screen writers. Those sites include HUD rendering. The figure producer is upstream of the large screen copy.

| Mission | Frames | Updates | Figure draws | Draws with visible ink in multiple hues | Peak visible figures | Peak 16x16 tiles per update, separate owners |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 15,309 | 2,246 | 7,114 | 3,288 | 6 | 42 |
| 2 | 9,141 | 1,274 | 5,149 | 2,467 | 7 | 43 |
| 3 | 9,419 | 1,373 | 5,512 | 1,672 | 6 | 33 |
| 4 | 11,455 | 1,691 | 5,161 | 2,654 | 6 | 35 |
| 5 | 7,888 | 1,183 | 3,580 | 2,183 | 5 | 38 |
| 6 | 4,764 | 671 | 1,501 | 302 | 4 | 33 |
| 7 | 11,127 | 1,379 | 5,185 | 1,399 | 5 | 40 |
| Total or peak | 69,103 | 9,817 | 33,202 | 13,965 | 7 | 43 |

Mission 1 sorts figure records at $BB19, saves rectangles at $BBD2 and applies masked bytes at $BD09 or $BD19. The figure draw has two image parts, optional mirroring, half-byte shifts and an inverse mode. The 256 by 160 linear bitmap starts at $EC00, with its 32 by 20 attributes at $E980. At $E612 the game waits, then copies to ULA rows 16 through 175. The reverse-order restore at $BD1F removes the figures from the work buffer.

Across all seven segments, 4,146,128 masked byte operations included 2,804,525 opaque pixel writes over a previous figure. Every one of the 1,570,720 copied rows matched its source. All 9,817 restores recovered the complete pre-figure bitmap. Zero figure passes changed the attribute buffer. In the sampled masks, paper was always black. The opacity mask distinguishes opaque black from transparency.

The game supplies the figure shape and black detail. Its lit pixels inherit the scenery ink. Of 1,169 mission-specific seven-byte image descriptors, 925 occurred over multiple attribute values. In mission 1 update 436, 1,424 final opaque pixels occur in the figures. Their lit pixels use green, cyan and yellow. The private comparison shows the original and two fixed fills from that scene. The tape supplies no choice between those fills. Enhanced artwork and any added outline are outside this round.

**Pace.** The survey saw 2,262 interrupts in 15,001 frames. In the 2,401-frame mission-one census, all 335 complete updates executed EI / HALT / DI at $E612 and accepted one interrupt. The remaining work spans multiple video frames. The median update was 336,022 uncontended T-states, range 202,491 to 1,442,582. HALT slack was 156 T minimum, 8,332 T at the tenth percentile and 41,620 T median. Adding 1, 5 or 10 ms would miss the measured deadline on 7.16%, 23.88% or 44.18% of updates. The beeper at $E38C made 6,320 writes and changed output on 19 updates. Preserve its timing.

**Renderer design.** Keep all the game's writes and reads. Derive the visible sprite bits from the actual mask and image in sorted draw order, including inverse draws. Keep opaque black and retire slots on menu and load paths. A plain sprite per draw that ignores later writes has no proof of overlap correctness. The shared pixel-ownership method can track ownership within the pass. Its persistent save/restore planes solve a different lifetime here, since every traced restore returns the bitmap to the original scenery before the next update. No branch merge was needed to establish this. Compare 3.03.00-gated DDMA and CPU or existing DMA with complete hooks, including pattern transfer and slot publication. Slot occupancy is a host count. The Stage 1 design left pace, raster safety and freshness to the integrated build.

## Trainers and mission loads

The archive lists seven Infinite Lives addresses for seven overlays. At the matching address each replaces DEC A with NOP before the write through IX. None of the other 42 address/mission pairs contains that instruction. Put the enabled change into each matching overlay as it loads. Applying seven POKEs to the opening RAM would damage other instructions. Retain all seven as a single player-facing Infinite Lives choice.

| Archive part | Lives | Infinite Credits | Freeze Timer |
|---|---|---|---|
| 1 | $933D | $9356 | $B923 |
| 2 | $93B7 | $93D0 | $B9F2 |
| 3a | $93B5 | $93CE | $B999 |
| 3b | $93A2 | $93BB | $B87D |
| 4 | $93C0 | $93D9 | $B9F1 |
| 5a | $93BA | $93D3 | $BB82 |
| 5b | $945B | $9474 | $B67D |

Infinite Credits skips DEC (HL) on the shared pool at $5B08. Freeze Timer skips DEC A on the displayed seconds at $5B15 and lets the fractional counter run. Both are additional to the supplied POK file. The published archive entry lists the seven lives POKEs. Publication elsewhere is unknown. [Hackers Anonymous](https://worldofspectrum.org/hackersanon/ha3/d02.htm)

The untouched recordings reached 192 timer decrements and zero lives or credit decrements. Forking each mission at recorded frame 1,500 and letting a stationary player take damage or time out reached all three events. In those states all eight switch combinations were checked through the next display call in every mission, 168 comparisons. Life stayed at 1 or fell to 0. Credits stayed at 5 or fell to 4. Time held or fell by 1. These are event-branch checks in the original game. Round 2 repeated these events using the packaged choices across the native mission loader.

The first six unmodified RZX segments end inside the ROM tape reader. The stage stub loads to $EA60 and the next 20,726-byte overlay to $9056. Mission 7 also requests 1,360 bytes at $EE48. From the six genuine ROM entry states, the stock ROM fast-load model consumed all 13 expected TAP blocks. All six original stubs reached $9056 with the next mission number. Install hooks after the original stub has loaded the overlay, at its handover to $9056. Supply each block from banks populated from the player's tape. The last stub must run its original nine relocations.

## Boot diagnostic and hardware checklist

The private mission-one diagnostic uses the toolkit stub with DivMMC automap off. Its bare NEX is `339615d9326a6690169d5b8d6d1db631`. All eight host NXC trainer combinations rebuilt the expected bytes. Fix off reconstructed the start snapshot exactly. OverSpec opened the NXC menu with all three cheats off, showed the original tape picture and reached playable mission one. Two captures differed at 1,336 of 40,960 playfield pixels after movement. The diagnostic uses the original ULA display.

For the eventual release, check cold boot on a real Next, tape picture, every mission and the ending, two-player overlap, weapons and pickups, pause and game-over cleanup, opaque black details, no outline, scrolling, audio pitch and original pace. Check the IM 2 RETI at $5B5B and the graphics at $5B5E after NextZXOS loads bank 5. The plain OverSpec diagnostic does not exercise a physical NEXLOAD printer-buffer overwrite. Back up that region from the player’s tape in a separate page before restoring it. Verify slots and freshness during the busiest fight. Round 2 supplies the sprite engine, record and profile. The physical hardware round remains open.

## Round 2 verification

The 1.0 renderer runs after the original EI / HALT / DI. For gameplay calls it replays the sorted figure masks with the game's clipping, mirrors and half-byte shifts. It reads the final ink bits from the game's composed bitmap, including overlaps. Each occupied screen tile becomes a native four-bit sprite pattern. Entry 0 is transparent, entry 1 opaque black and entry 2 cyan (Next RGB9 0,5,5). Two sets of 64 slots alternate. The game's bitmap, attributes and saved rectangles retain their own values. Other callers clear the overlay during transitions. The last eight rows return to the original copier at its original speed and raster phase. This also lets the game run its beeper at its original speed. The build restores the 128K font and the ROM data sampled for beeper noise.

| Integrated check | Coverage | Result |
|---|---:|---|
| Independent masked-plot oracle against native pixels, game RAM and registers | 9,817 gameplay presentations across seven missions | Zero differences from the expected cyan/black composition and original game state |
| Natural classic 128K and Next gameplay intervals | 9,810 consecutive pairs within missions | Same number of video frames in every pair, one accepted interrupt per pair |
| Raster through publication and retirement | 19,634 fields, 804,208,640 playfield pixels | Zero unexpected pixels |
| Two-player input forks from busy scenes | 84 starts, 23,520 video frames, 2,837 updates | Identical gameplay update frames and compared state, peak 41 slots |
| Native overlay loads and restarts | Six handovers and six restarts per trainer combination | 48/48 loads, 48/48 restarts match |
| Trainer behavior | Three actual event branches × eight combinations × seven missions | 168/168 matched |
| Assembled firmware menu | Eight combinations each with the fix on and off | 16/16 outputs byte-identical to the expected files |

The stamped run checked 9,873 post-HALT calls including 56 transition calls, all 9,866 intervening intervals and seven missing-sprite negatives. It passed the required ROM path check for both outputs. Including transitions, 59 recorded marker differences occurred.

The recording's fetch-count indices disagree with the natural classic 128K interval in 58 gameplay pairs. The native Next and original classic agree in all 58. Each mission uses its own recorded start. The per-update comparisons restore original recorded states. The two-player forks run forward with fresh inputs. A separate continuous 12,000-field mission-one fork matched all 1,886 update frames and compared state. Both players were active for 1,884 updates. One crowded fight initially took 25 fields for its third update instead of the original 24. Computing opacity before mirroring and shifting restored that deadline. Peak recorded occupancy was 35 of 64 slots per displayed set.

The loader reconstructs its start and extra banks from the player's tape. It restores the IM 2 handler and printer-buffer graphics at boot, runs each game's own relocation stub, and preserves the options through game over and the ending. The final part loads its extra 1,360 bytes. Round 3 added trainer persistence to the original tape path. See the checks below.

For the verifier set `NEXCLASH_OVERSPEC_CORE` to OverSpec's `classic/` directory. A C compiler and zlib are required. This run used the local working copy based on OverSpec commit `00f286f`. The exact compiled core source set is identified in the pilot report. Run `python selftest.py --game double_dragon --verify --stamp` with the reference folder, Next ROM and ZX0 environment from the project playbook. To make the menu file from a verified sprite NEX, run `python -m nexclash.double_dragon START.z80 GAME.tap SPRITES.nex "Double Dragon.nxc"`. The Stage 1 screen comparison and Round 2 OverSpec menu, loading, movement and same-frame captures are in the pilot evidence folder.

**Hardware round.** Cold boot from NextZXOS with the default options. Check the tape picture, both players joining, dense overlaps on a scroll, weapons and pickups crossing coloured scenery, and disappearance of sprites on game over. Listen to the beeper and compare pace through a busy fight. Check the top and bottom of the field for tearing. Finish the six handovers, final ending and restart with trainers selected. Record the core version and mission with any failure.

## Round 3 trainer persistence

Superseded on 2026-12-01 (owner's three layers, "Tape start"): the fix off no longer reads the tape. The trainer design below is unchanged. With Cyan fighters off, the 128K snapshot still read the player's original tape. The menu puts the trainer routine in unmapped RAM bank 1. All eight selections retain the original startup register header. With no trainer selected the entire visible 48K is byte-identical to the original start. With a trainer selected, the first IM 2 interrupt restores its original handler and the adjoining graphics from the player's tape. The native NEX already repairs this part of the printer buffer on boot.

The original code checks the next stub's mission number. Only the successful branch and the rewind handoffs enter the trainer. It arms the actual relocation stub's final jump and applies the three chosen instruction values after the overlay arrives. The final stub gets to load and relocate its ending data first. Two jumps use seven bytes above the game's stack and the eight-byte gap between the graphics and the overlay. Bank 1 keeps a copy of the original IM 2 vectors during paging. The temporary worker saves and restores its bank-2 workspace. Each callback restores the original Z80 refresh seed used for enemies and sound. Gameplay, screen copying and input polling use their original instructions.

The release unit test boots each colour-off menu selection and executes all six cassette handovers. The pilot also checks the three actual event branches on every installed mission in both colour modes. Event checkpoints fork the game at a death, credit spend or timer tick with the installed trainer opcodes retained. The original tape and both standalone NEX hashes are unchanged. On hardware, try Infinite lives alone with Cyan fighters off, pass two tape loads, and rewind after a later mission. Verify that credits and seconds still decrease.

## Tape start

The owner reversed the earlier decision on 2026-12-01. Round 3 let the fix off read the player's tape. Now it does not (docs/NXC_PATCHES.md, three layers). Start and delivery are TAP1, applied with the fix on and off. The enhancement is SIT1/BNK1, fix on only. No game code is in a patch. Fix off is one plain .nex that never runs the ROM's LD-BYTES or the loader's $F02A reader.

- The start. `tape_start()` builds `NAME_tape_start.z80` from `double_dragon_start.z80` plus our own code in RAM the game does not use:
  - Bank 1 holds the trainer worker (as in round 3) and a feeder at $E310 with its tables. Block 3's 16 header bytes are copied by TAP1 into bank 1.
  - The existing portal (904E, 8 bytes) is in bank 2. Mission 1's stub call at $91BD points at the gate (5B54, 7 bytes).
  - The start's PC is `tape_init` ($E700, bank 1 paged at C000, 52 bytes). It copies the gate to 5B54 and leaves through the ROM tail 1E7D, 0CF6 and 0554 to the original PC $EA9C with the original registers, R less its 39 fetches, and 7FFD back to $10.
  - Why the gate is written at run time: the plain .nex (jattree/nxc#22 `--original`) needs 5B00-5B57 zero for its start-up tail, because SP is 5B54. A gate in the start would leave no place for the tail.
  - `package` checks the fix off (`original_with_pokes`, the plain .nex read back as a .z80 for a start with banks above 7) = this start.
- Telling a load from a trainer callback. Every tape call jumps to the same gate. The feeder compares the gate CALL's return address with `f_armed`:
  - 4 entries for the overlay;
  - 4 entries for the stub or the opening loader.
- Serving a block. The feeder serves the next block on the "virtual tape" with the length asked for (DE). It searches from `f_pos` and wraps, as a tape would.
  - The data comes from banks 16-30 (TAP1, `extra_banks`) in 8K chunks through MMU1.
  - The block's own tape calls are patched to the gate and their returns armed: stub and main calls to $0556, and the opening loader's three calls to $F02A after a rewind.
  - It returns as the ROM does: A=0, carry set, IX past the block, DE=0. It leaves through the ROM tails 1E7D, 0CF6 and 0554.
  - The 7FFD write in the tail puts bank 0 back at C000.
  - A length no block has returns carry clear, as a failed load.
- Block lengths. The game asks for 2 bytes fewer than each tape block holds (bytes after the checksum), so a block's length is its extent in the tape banks.
- Writes below $4000. The feeder runs at 0000 in bank 1's upper page but writes nothing there. It uses the game's stack, as LD-BYTES does, and writes its state through the same page mapped at E000 after the copy. SkoolKit's CPU drops every write below $4000, so only this version can be checked in the model.
- Prompts. "HIT P1 FIRE TO BEGIN OR CAPS TO LOAD MISSION" and the brief "REWIND TO START" are the game's own screens. They stay, as with the fix on. Nothing waits for a tape.
- `delivery_tests` (selftest `delivery_check`):
  - Positive. The tape start on the Next model with Sinclair's ROM and the tape banks. It makes six stub requests, each to the stub's jump to $9056, and mission 7's rewind to the opening loader after its three loads ($EA9C).
  - At each event the 48K equal the original start on the real tape (SkoolKit's LoadTracer), except the gate, the portal, the armed call operands and dead stack.
  - Negatives: the start with mission 1's call back on the ROM waits for the tape; the feeder with mission 2's first page one off differs.
  - The start's registers (R included) at $EA9C equal the original start's, after `tape_init`.
  - Artwork and text (owner, 2026-12-01: only tape prompts may go). Blocks after the start: 3 rewind header, 4 loader, 5 tape picture (to the screen), 6-7 main and graphics, 8-19 stubs and overlays, 20 mission 7's ending data. Block 5, the only picture, is reloaded to the screen at the rewind: fed equals real tape there; a third negative (picture a page off) changes 5,806 screen bytes. Fix on: `restart` copies it from bank 28. Mission and ending text is game code. Verdict: kept, fix on and off.
  - Result: 9 checks pass (the registers, 7 events equal), and all three negatives are caught.
- JNext (#22 plain .nex `efcd90bc`, no tape): `tape_init` ran at frame 500 and the title screen followed. 50 frames later the script set PC to the mission request ($91B3); mission 2 was handed over at $9056 7 frames on (5B13 = 2). The screen showed "MISSION 2" and "HIT P1 FIRE TO BEGIN". $F02A and ROM LD-BYTES ($0556-$05E2) never ran. Mission 1 was not played through.
- `unit_tests`. The fix-off base is the tape start. All 8 menu choices are run through the same model with `fed_trainers`: the first IRQ, six handovers and the rewind, with each mission's choices and paging. That makes 56 handovers.
- Fix on. Byte-identical: sprites `db4bc831a4bf171efbf59ba1801775f7`, plain `34cba67385395864db8818e020f18d97`. `PATCH_VERSION` is 1.1.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

- [local: Double Dragon mission boundaries] The seven start snapshots contain seven overlays. Keeping each snapshot recovers all the recorded play and identifies all seven trainer sites.
- [local: Double Dragon figure colours] A complete cycle of sort, save, draw, display and reverse restore exposes both overlap and inherited scenery ink. A final screen alone cannot identify a fixed figure colour.
- [local: Double Dragon trainers] Test the firmware's colour-off snapshot across real tape handovers. Opening snapshot POKEs alone disappear when the tape replaces an overlay.
- [local: Double Dragon loader] The short IM 2 handler has an exact source on the tape. An explicit two-byte copy preserves that origin below the automatic matcher's minimum run length.

- [local: Double Dragon tape start] SkoolKit's simulators keep the 48K ROM read-only by address: every write below $4000 is dropped, whatever the Next MMU maps there. A feeder must not keep its stack or state there, or the Next model cannot check it.
- [local: Double Dragon tape start] The original start sits before the title screen, which waits for a key. Compare fed and real-tape runs from the same synthetic point: the mission counter set and PC on the stub request.
- [local: Double Dragon timing] Exercise two-player input from the busiest original draws. Recording-only interval equality missed a one-field stall after player two joined.

## Technique use

- detect.pacing-structure: helped. The HALT at the screen copy supplies one accepted interrupt per measured update.
- detect.buffer-layout-producer: helped. The complete copy and restore were checked for every recorded update.
- verify.update-locked-pace: used. Matched each native interval and its input reads, including the crowded two-player fork.
- patch.attribute-shadow: helped. The original attribute bytes survive every presentation and remain available for every read.
- patch.xor-overlay-keep-ula: helped. The hardware layer covers the same area while the ULA retains the game's complete masked image.
- tools/probes/pacing_census.py: used. The slack distribution distinguishes accepted interrupts from elapsed video frames.

## Lesson use
- [none: 1.1 read no shared lesson; it follows docs/NXC_PATCHES.md and docs/ENGINE_CONTRACT.md]

## Friction

- reuse: [local: Double Dragon tape] The shared tape table and ROM fast loader suffice for a host diagnostic.
- retries: [local: Double Dragon boot comparison] Use the same snapshot frame phase on both sides of a timing comparison.
- environment: [none: the pinned simulator, converter and OverSpec ran locally]
- hand-rolled: [local: Double Dragon colour evidence] Trace the two byte plotters before composition to count overwritten and visible samples.
- scratch: [local: private game inputs] Probes, JSON, UI scripts and captures remain in the private pilot run.

## Stage log

2026-11-28. Stages 0 and 1, about 20 minutes, one outstanding figure-fill decision. Original-tape boot, all seven mission recordings, overlap and trainer checks completed. The owner's test folder is reserved for the verified clash fix.

2026-11-28. Stages 2 and 3, about 70 minutes. The owner selected cyan at the start of the round. The full seven-mission verification stamped the uncommitted build on base `8c0f1b87`. The local main reference was `e759250f`. The brief reserves Git writes for the maintainer. The owner's test copy contains the original tape, menu patch, instructions and seven captures. Next is the physical hardware round.

2026-11-28. Round 3, Stage 3. Added original-tape trainer persistence and repeated the seven-mission checks. The maintainer owns the commit.

2026-12-01. Tape start (1.1), the feeder in TAP1: delivery_tests 9/9 and three negatives, unit 16 selections and 56 handovers, fix-on MD5s unchanged, JNext mission 2 with no tape.
