# Firelord (1986, Hewson Consultants)

## Next session

Stage 2, owner test copy of the actor build (round 3). The knight and the six actor entries are hardware sprites from an atlas of the tape's masks; the hook entry moved into two existing instruction sites, so the game's workspace writes no longer reach it. Still drawn as the original: the OR component, tile-based effects and pickups (8D03), the shop cursor (8444 from A42E) and scenery attributes. Next: those, then the release record and stamp. Owner patch: `nexclash.nxc make` on the actor build with the tape start, then evidence/probes/round2_package.py with evidence/checked-trainers.pok (pilot folder; tmp/round3/package.sh).

## Inputs and packaging

The patch targets Firelord (1986)(Hewson Consultants).tap from the Games/[TAP] main entry in the local TOSEC 2012 archive. Size 48,559 bytes, MD5 b4a945e13e2f86e29bc523428820fc66. The original TOSEC Z80 is 2c034bd9fe180798fb26fcfca3da0c18. A second collection uses the same snapshot filename for a different file. The archive start is f0286cf8a9ff67e1cf6dbfbfea5a35ac. It matches FIRST's embedded snapshot. Its PC is E43D, versus E43B in the TOSEC Z80. Both have SP 5E17. Decompressed RAM differs at 7,410 addresses. There are 17 differences in 8130 through 85EC. Both flagged CALL sequences and all nine archive POKE sites match.

The tape has six valid XOR checksums. Block four supplies the 6,912-byte screen at file offset 111, MD5 1250ad77d50b6ba1f601d4d431b438aa. Load the tape to its BASIC USR entry 5E4F and save that state. The tape supplies all 41,510 machine-code block bytes in place. The toolkit reconstructs all 49,152 RAM bytes. Its eight copy runs source 48,557 bytes, which can reuse tape data. Six literal runs total 212 bytes in the system and BASIC workspace, outside both the tokenized program and the game CODE. The archive start would require 1,496 literal bytes. The diagnostic uses the clean tape start and build_screen 111.

The clean tape recording reaches 8130 at frame index 253 and visits it 545 times in 800 frames. The 80-byte plain boot tail starts at 5B00. Normal simulated boot returned zero differences outside the tail. NEXLOAD dirties 175 more printer-buffer bytes. All 256 buffer bytes were written before their first read on this start. DivMMC automap is disabled.

## Coverage and writers

FIRST ran 36,200 frames. ENDING1 ran 3,054 and ENDING2 ran 3,387. All three completed in sync. Neither ending takes 9BA5 or A19A. Each takes the jumps at 63E9 and A189 once. FIRST takes A189 seven times.

Three constructed 200-frame starts use original code and controlled state from ENDING1. The trial starts at the theft check from frame 80. It reaches 9BA5 once. The magic-place start selects an existing room record at the room lookup from frame 71. It reaches A19A and all five following tile calls once each. The charm hint starts at the trading service dispatch from frame 382 and reaches A06E and A0D9 once each. A 450-frame trial continuation with fire pressed reaches two guilty verdicts. Counting the five surveyed routines gives 23 of 23 CALL sites and two of two JP sites. These controlled cases establish executable paths. Ordinary player input to all three scenes is a separate test.

All 160 main-recording screen stores are accounted for. The two endings and three special scenes introduce no other store PC. The clean title adds three attribute stores at 643E, 6442 and 6445. Complete instruction counts for each recording are in build/evidence/*.writers.json.

| Game code | Operation | Store PCs in FIRST | Bitmap bytes | Attribute bytes |
|---|---|---:|---:|---:|
| 8216, 821C | OR figure component, save live screen at 5BB3 | 2 | 63,184 | 0 |
| 8285 through 8296 | Replay eight saved scanline bytes per address | 8 | 436,872 | 0 |
| 8326 erase routine | Zero old figure rectangles | 60 | 2,672,088 | 0 |
| 8444 plot routine | XOR source strips into screen, also used by trading cursor | 42 | 3,470,016 | 0 |
| 859A | Paint figure attributes conditionally on existing PAPER | 3 | 0 | 435,394 |
| 8D03 | Opaque 16 by 16 tiles used for objects, effects and panels | 12 | 841,600 | 105,200 |
| 8E24 and 8E4C | Clear playfield and set attributes | 2 | 1,217,280 | 304,320 |
| 8EA9, 8EC1, 8EC8 | Glyphs and text attributes | 3 | 28,656 | 7,164 |
| 8FD3 through 8FEE | Status meters | 9 | 4,800 | 0 |
| 902C through 9053 | Inventory colour | 10 | 0 | 6,314 |
| 91B7, 91B9 | Blink a pair of HUD cells | 2 | 0 | 64 |
| A36F through A379 | Trade display attributes | 4 | 0 | 932 |
| C09C, C0E0 | Scenery and panel tile pixels and attributes | 2 | 603,976 | 144,655 |
| C198 | Reflected tile pixels | 1 | 553,264 | 0 |

## Feasibility

Techniques: `detect.pacing-structure`, `detect.routine-removal`.

The owner wants every moving figure in sprites, including effects and pickups drawn as figures. Keep original inks and black details. Add no outline. Keep the logical bitmap, attribute reads, input, pace and beeper timing. Start with DivMMC automap off and 128 sprite slots. Enhanced colours are deferred.

The game erases old rectangles, restores the saved OR component, plots tiles and the OR component, XORs six actor entries, paints cells, and finally restores foreground from the table at 5B00. The moving shop cursor also enters 8444 at A42E. Attribute reads in 8DA9 through 8E17 contribute to movement tests. A hardware build needs to preserve the logical attributes when it suppresses a visible paint. A single hook at 8E24 would catch a screen clear.

1. **Fixed source figures.** In 20,361 completed draws of the actor list, 63,995 individual plots changed the bitmap. Combining their source inks as opaque figures disagreed with XOR parity at 101,931 pixel observations across 3,673 updates. The final restore changed 37,881 pixels inside the actor footprints on 1,624 updates. At frame 312 it changed 27 such pixels. The negative control that skips the last actor call had 215 identical cases in 216 update comparisons. One lost input or ran away at frame 286. Removing that call lacks a gameplay proof.
2. **Ownership with a source-pattern lookup.** Used the shared OwnerPlane.copy and sprite_tiles from pixel-ownership commit 2c75d4e6. The probe transferred pre-actor scenery labels for addresses in the final restore table. Decoded output agreed with an independent byte mask at every clipped tile. Of 659 distinct unclipped source tiles observed in FIRST, the atlas could not supply 1,290 distinct partial tiles needed after clipping, across 3,046 lookups. The two endings added independent examples, with 46 and 42 missing shapes respectively. The helper expresses the clipped pixels. Its generic tile output builds a new pattern for those pixels during the update. Firelord needs a way to publish them from prebuilt graphics. No shared runtime code was changed.
3. **Fixed 8 by 8 pieces and paper corrections.** Split visible source strips on the character grid. Cull restored bytes and allocate an extra sprite for each byte-row needing paper pixels. In the six-actor test, peak total slots were 89 in FIRST and 70 and 59 in the endings. No sampled update exceeded 128. A wider census including the shop cursor found 7,671 different 8 by 8 masks in 73,275 draws. In ready-to-upload 4-bit patterns, with 255 prebuilt row masks, they occupy 1,014,528 bytes. Adding just the 48K original gives 1,063,680 bytes, 15,104 over 1 MiB. Packed source masks alone occupy 61,368 bytes. Flips and rotations reduce the observed source set to 5,215 masks. All 7,671 orientations round-tripped. This brings the expanded estimate to 700,160 bytes including the corrections, before indices, effects or engine state. This is a storage experiment, not a runtime or timing measurement.

The game also rewrites its source art. A5C3 through A5D2 assigns three fixed scratch pointers, DEC0, DF08 and DF50. E221 swaps source graphics. E254 and E2BE select and transform art using actor state, orientation and alignment. FIRST supplied 77, 79 and 76 distinct six-byte prefixes at DEC0, DF08 and DF50 respectively. The same tile address B1C4 supplied five distinct complete tiles in each recording. The first six bytes are only a lower bound on actor variants. A lookup keyed solely by the plot pointer would give stale artwork. The needed lookup must resolve the actual producer state or match a complete live mask against a prebuilt atlas.

The two whole-figure publication attempts failed the same requirement for exact foreground coverage. The shared helper is a host oracle here. Firelord still needs a compact atlas reader and a timed on-machine publisher for the OR component, tile effects and pickups, the shop cursor and overlapping XOR actors. Evaluate cached patterns and DMA from compact rows, with an ordinary DMA path and a core-gated DDMA path. Compare their full costs and live palette, ownership and enabled-slot results. Use a private stack or publish at a safe boundary. Partial screen restores must leave the correct samples visible. No production engine or registry signature has been added.

## Actor diagnostic

The builder reads whole poses from the player's start. It reduces 73 fixed poses to 179 shared 4bpp patterns using flips and rotations. The runtime compares the eight live source bytes of each candidate cell. It reuses matching atlas art and refreshes changed scratch pieces. The shared host ownership model transfers the saved scenery back over the actor. The assembly uses the native foreground list and XOR result to repair only affected 8 by 8 cells. A black pen and a separate transparent pen preserve black detail.

The game still draws its logical bitmap and attributes. A private-stack gate at 5D38 through 5D81 enters the publisher at the final restore and retires slots on screen clear. Two overlapping bus scans cover this range across eight recordings including retail startup. Hook the shared clear call at 8E29 because the alternate entry at 8E21 jumps inside the preceding sequence. The assembly borrows 8K pages, restores them, and leaves the original ROM and DivMMC startup behaviour intact.

| Recording | Video frames | Complete actor lists | Owned pixels checked | Peak enabled slots | Native drawing reads |
|---|---:|---:|---:|---:|---:|
| FIRST | 36,200 | 20,361 | 5,059,480 | 36 | 3,600,052 |
| ENDING1 | 3,054 | 1,160 | 202,086 | 33 | 140,259 |
| ENDING2 | 3,387 | 1,220 | 216,240 | 34 | 154,557 |

The original recordings ran from their embedded starts. Each hardware comparison entered from the captured native state and retained renderer caches and slots between lists. The core compared the full sprite layer against independent native XOR and restore stores. All three had zero wrong, missing or stray pixels and zero scanline overflows. In separate isolated 8133 through 829D comparisons the native screen reads matched in instruction, address, value and order. Logical screen bytes, final registers and RAM outside installed code agreed. Continuous converted-game equivalence, including collision reads outside this interval, remains open.

The host traced 20,969 world tile draws and checked 735,824 byte rows against native RAM. FIRST includes 118,701 OR claims on bits already set and 9,280 shop cursor draws. The cursor can run for 1,986 video frames between actor-list commits. The OR component, tile-based effects and pickups and trading cursor need their own hardware updates and retirement. Scenery attribute separation is also pending.

## Timing

The ROM IM 1 handler accepted 32,005 interrupts in FIRST. The trace saw 32,004 entries at 0038. At 8130 the game calls its frame wait. It either HALTs at 91FA or pulses the beeper through 925E while polling the ROM FRAMES counter. In FIRST, 20,103 of 20,361 update intervals took one interrupt. The others include room changes, trading and death. The median interval was 69,295 uncontended T-states.

| Recording | HALT waits | HALT min / p1 / p10 / median T | Sound-filled waits | Sound min / p1 / p10 / median T |
|---|---:|---|---:|---|
| FIRST | 14,950 | 1,017 / 20,001 / 26,137 / 47,329 | 5,411 | 298 / 13,013 / 22,233 / 33,668 |
| ENDING1 | 1,000 | 8,537 / 23,045 / 43,369 / 49,237 | 159 | 7,202 / 8,857 / 41,952 / 47,813 |
| ENDING2 | 1,030 | 8,365 / 21,497 / 27,077 / 50,585 | 189 | 21,705 / 21,777 / 39,610 / 47,127 |

The main HALT waits fell below 1, 5 and 10 ms on 28, 100 and 3,677 occasions. Sound-filled waits fell below those thresholds 14, 127 and 2,893 times. Their 111,993 beeper port writes are audible work. The census sees one more wait than complete intervals in some recordings because they start or stop mid-update. Measured times exclude ULA contention.

All 320,461 observed entries to the five stack-borrowing sequences in FIRST had interrupts enabled. The longest window measured 2,701 T. No recorded accepted interrupt found one of these windows still open. Register preservation at function return alone cannot protect a hook that uses a CALL while SP points to graphics or to address 5.

The paired JNext run starting at FIRST frame 541 places six active descriptors in the same room. At 823D the complete 540 comparable updates took 44.45% longer. The quiet, middle and busy thirds took 63.90%, 79.99% and 11.11% longer. Updates 481 through 500 took 0.80 seconds against 0.40. The longest interrupt gaps differed by 0.0011 ms. The first sampled knight position difference was update 560. Four retail seeds kept their positions for 600 updates each, but two exceeded 3.4% in one 20-update window. A full-speed experiment budgeted the native draw and hook together at 28 MHz. It still missed the original draw time on 4,341 captured lists. A target-time wait can help only after the variable cost fits.

The 300-field flicker check found no out-of-step frames, disappearing figures or one-frame picture or attribute transients. In the soak both runs reached gameplay. At field 10,000 the original was still in Firelord while the diagnostic displayed the NextZXOS welcome screen. During this run native stores at 8424 and 8426 wrote 95 hex over the hook at 5D3D and 5D3C. These are the two opcode bytes of the private-stack save. The build reached PC 0000 another 132 frames later. The long soak exercises workspace writes missed by the eight original recording scans.

## Round 3 actor build

Builds from the tape start and the six-actor start: MD5 `fc4aa8eb021599b364ca09636c8ec321` and `6b1d9f880b16c3a1e28dee31fe9788cc`.

| Check | Result |
|---|---|
| Pixels | FIRST, ENDING1, ENDING2: 20,361 / 1,160 / 1,220 presents; zero ULA mismatches, wrong colours, missing or stale pixels, extra or missing slots; peak 83 slots. |
| Native intervals | 20,361 draw intervals in FIRST: zero differences in 3,600,052 ordered screen reads, registers, logical screen and RAM. |
| Pace | Six-actor start, 600 updates: +0.01% (thirds +0.01 / +0.02%, worst window +0.09%). Four retail seeds: -0.00 to -0.01%, worst windows +0.08 to +0.12%, game state equal at every update. |
| Flicker | 300 fields: no transients, no out-of-step frames. |
| Soak | 15 emulated minutes: no freeze, loop or crash (the round 2 hook overwrite is gone); 1,652 distinct pictures of 1,801 (original 1,647). |
| Owner patch | Firelord.nxc on the TOSEC tape: all 128 trainer subsets rebuild their bare NEX; OverSpec showed the loading picture while patching and reached play with all trainers off and all on. |

## Trainers and diagnostic

All seven choices start off. Use the original TOSEC tape beside Firelord trainer diagnostic.nxc, MD5 e285cd0ca4a1e96fee069fc33af507ca. The diagnostic keeps the original display. NXC rebuilt the expected bare output for all 128 subsets. Nine live-state checks per subset gave 1,152 passing comparisons. All 128 tape starts reached play with their selected bytes intact and moved the knight over 500 fields each. That startup route did not fire. The shot-cost event was tested from an actual firing state at FIRST frame 541. OverSpec captures cover the menu, the loading picture, movement, and play with all trainers selected.

| Menu choice | Checked behaviour |
|---|---|
| Unlimited lives | The archive changes DEC at 86CD but misses guilty verdicts. The replacement sets a safe fall-through at 86CD and keeps the life at 9C26, including the verdict's energy reset. |
| Survive empty energy | The archive POKE at 88A8 bypasses the ordinary empty-meter death call. The meter can still drop to zero. |
| Immune to fire | The archive POKE at 9903 bypasses the death jump. |
| Keep weapon shots | Independently found at 96D8. The shot path spends zero weapon power after the player has power to fire. |
| Keep barter power | Independently found at 9B88. A trading tick takes zero power instead of four. |
| Skip enemy updates | The archive returns at A794 and A7A4. In a 400-field encounter, three positions produced 104 different tuples normally and one with the option enabled. |
| Trade at empty power | The archive's Infinite Barte enables input at 9A80 and bypasses expiry at 9B61. Its claimed original byte of 9 at 9A80 is wrong. The tape and both starts contain C4 there. |

Dropped archive Immunity. Its 9901 branch skips the same death reached at 9903. Its B806 write also changes a graphics byte from 00 to C9. Running the original tile 5E printer changed four displayed pixels. The two independently found cheats are absent from the supplied POK and the six published examples in [The Hackers Anonymous Firelord list](https://worldofspectrum.org/hackersanon/ha3/f01.htm). Earlier publication elsewhere is unknown.

The actor diagnostic has the same seven choices and retail loading screen. It rebuilt all 128 distinct expected NEX images. Each combination ran for 500 fields in OverSpec and moved the knight from X=80 to X=184. The original trainer diagnostic remains available for comparison.

## Hardware checklist

For the diagnostic, check the original loading picture, select 4 then 0, move with O/P/Q/A and fire with M after collecting weapon power. Try ordinary death, a guilty verdict, trading at zero power and enemy movement. Test on-board startup with all trainers off and on.

For the actor diagnostic and future release, check black details over scenery, crossing figures, effects, pickups, a trial, a charm hint, both endings, room changes and a clean menu after death. Verify the full-run and each-third pace gate of ±2%, the 5 ms interrupt limit, flicker and soak before release. Both the six-actor pace check and the retail soak currently fail. Physical Next play is pending.

## Lessons

- [local: Firelord restores whole foreground cells] A saved foreground byte can change the visible result of a fully identified source tile. Count the clipped shapes and their actual storage before adopting an atlas.
- [local: version-specific trainer address] The archive's immunity write lands inside tile 5E in the Hewson tape. A plausible name and a matching original byte are insufficient trainer guards.

## Technique use

- detect.pacing-structure: helped. Separated the HALT and sound-filled wait.
- detect.routine-removal: helped. Found a skip that failed despite 215 matching comparisons.
- patch.pixel-ownership: helped. The host oracle transfers original foreground owners while the runtime repairs only affected actor cells.

## Friction

- reuse: [tool rzx.trace] Measured caller coverage in the supplied game.
- retries: [local: duplicate retail filenames] Compared files inside the TOSEC archive to identify the original snapshot.
- environment: [local: dedicated test directory] Kept the emulator data and source tape together.
- hand-rolled: [local: actor list and foreground save layout] Grouped each draw and restore and checked the trainer effects.
- scratch: [local: Firelord recording starts] Retained the probes with the private evidence.

## Stage log

2026-11-28. Intake completed. Stage 1 renderer feasibility, three archive recordings, controlled coverage and a trainer-only diagnostic. Original design choices remain settled. No hardware round or release stamp.

2026-11-28. Stage 2 actor diagnostic integrated. Six-actor pace and the retail soak failed. Saved the menu build, three archive comparisons and paired timing evidence.
