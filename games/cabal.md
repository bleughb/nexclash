# Cabal (1988, Ocean, 128K)

## Next session

Round 3 reached an early stage 2 diagnostic. The retail NEX publishes the masked player using hardware sprites. The boss 3 truck keeps its original look on the ULA under the owner's per-figure decision. Cabal 1.0 is unreleased. The latest street capture still has 11 extra sprite samples at one frame boundary, and the interrupt gap exceeds the limit. Raw artwork in bosses 4 and 5 needs an independently checked separation of figure and scenery. See “Round 3” below.

Resume from the retail file and the four checked trainers. The diagnostic build entry is `nexclash.cabal.build(source, output, screen)`. In the Cabal pilot work folder, `round3_build.py` performs the boot checks, `player_atlas_trace.py` traces the full recording, and `player_readback.py` decodes JNext frame snapshots. Use `raw_boss_trial.py`, `raw_backing_trial.py`, `raw_boss_ownership.py` and `alternate_boss_masks.py` for the other raw figures. The round 2 submarine test is `boss2_depth_trial.py tmp/boss2-encounter.rzx`.

## Inputs and packaging

| Original input | Bytes | MD5 |
|---|---:|---|
| Cabal (1988)(Ocean)[128K].z80 | 95,614 | 567b14cb6be3b9cd0c30bdacbb2be0c0 |
| Cabal (1988)(Ocean)[128K].tap | 108,019 | 76c5e8a03ff562d2c89908b0586e6247 |
| Cabal (1988)(Ocean)[128K].tzx | 107,883 | a7b463bd597e602fca98ade51a9e3f3b |
| cabal.z80, byte-identical to the embedded start | 94,561 | c6a59faf1619e08b2ae621b04c6b8642 |
| cabal.rzx | 232,177 | 5811924f8836d9cb5d4f8ac758a10b4d |

The target comes from the main TOSEC 2012 Games/Z80 entry. Retail starts at $DEA4 with SP $64FE. Replay starts at $9A11 with SP $64FC. Both use IM 2, bank 0 at $C000 and ROM 1. The fixed $8000 code bank matches throughout. The eight 16K banks differ by 1,965, 1,024, 0, 1,024, 3,072, 393, 5,632 and 3 bytes respectively. Stage the retail snapshot as the player target and build from that same snapshot. The replay supplies the observation states.

All 11 TAP blocks have valid XOR checksums. The 6,912 bytes at file offset 730 match the independent loading-screen dump exactly (MD5 5c1221b6c4d63bf9fa87f0695d159010). The snapshot-target menu uses this screen with build_screen=nex. Reconstructing the replay start from TAP leaves 11,337 residual bytes against the default limit of 8,192. The retail start leaves 1,868. The stock snapshot-target control needed zero patch sites and added only the boot bank.

## Recording and pacing

Full native replay finished all 84,718 frames with 6,495 distinct instruction addresses. SkoolKit warns about the IF1 hardware flag. It reported no port desync. The supplied survey counted 13,177 interrupts in the first 40,001 boundaries. The full replay saw the $9A12 handler in 27,334 frame maps. The handler sets R. The regular update calls $A145 from $821B and can reach EI/HALT at $A16F/$A170. The screen strip copy runs under DI.

The zero-based 2,640-frame cut starting at 44,640 checked the live CALL opcode and target on every hit. At $B22E and $B2B5 the game presented the central strip 527 and 128 times. Each copy moved 1,920 bytes from bank 0 at $E501 across eight bands of 30 by 8 bytes, at x 8 to 247 and y 56 to 119. The other six calls restore 32 by 40 pixel rectangles from backing RAM. Calls at $B20E, $B215 and $B21C each ran 527 times, with 55, 60 and 55 nonempty restores. Each of $B305, $B30C and $B313 ran once and restored 160 bytes. All eight originally flagged paths are accounted for.

The 200-frame street cut at 4,900 yielded 45 complete regular updates. Median cost was 286,345 uncontended T-states (range 243,487 to 391,507). There were 43 intervals with one accepted interrupt and two with zero. The shared pacing probe measured 37 waits, with 24,352 T minimum and 51,292 T median slack. At +1, +5 and +10 ms the predicted slip rates on those 37 were 0%, 0% and 2.7%. Eight intervals yielded no wait measurement. This supplies no whole-game interrupt or speed guarantee for hooks.

## Feasibility

1. A mirror of the central strip misses direct actors. The street cut contained 7,360 masked player stores. Of 25,765 covered samples, 9,580 already had the drawn value. A mask derived from changed pixels loses these samples. The game also saved and restored the four cursor attributes through $8F25. Preserve the game's original attribute and bitmap reads. A display mirror needs separate scenery attributes.
2. A front sprite for the boss plus original XOR writes underneath fails even where the strip is fully mirrored. In 100 frames starting at 27,860 the installed boss loop wrote 6,336 AND bytes and 600 XOR bytes using the same two store instructions. XOR changed 1,024 previously claimed boss pixels. All 1,024 reached the ULA copy in 406 stores. The first recorded copy at $98F9 transferred $80 from $EAB1 to $4D91, where the proposed front sprite hid bit 7. In the street cut, 26 XOR bit flips also intersected known player pixels. A single fixed output bit per XOR graphic bit predicts at least 17,588 wrong bit observations over 17,984 direct street stores. This measures the original bitmap result before palette assignment.
3. The third boss copies opaque 24 by 34 pixel truck parts. Six source records were observed. A rectangle assigns the truck all 31,808 samples in the connected light surround in the 100-frame cut at 44,750. Treating this surround as transparent instead leaves 2,186 wrong bitmap samples. Of those errors, 1,859 reached the ULA in 894 stores. The first was bit 7 at $4A46, copied from $E846 by $98E3. The source stamp at $B448 had changed $7F to $D5. The game removes the background there even when the surround should carry the scenery colour. The fourth boss also used raw source copies (9,936 in its 100-frame sample).

The host experiment used OwnerPlane from branch `pixel-ownership` at `2c75d4e6`. It reproduced all 3,520 masked player stores in the third-boss sample. Applying scenery replacement to the surround before drawing the truck reproduced 14,076/14,076 stored bytes. Bitmap agreement alone cannot decide whether a light pixel takes its palette from the truck or its surroundings. The source has no separate mask at the raw copy instruction. The hypothesis about the connected surround still needs a colour and depth reference.

The shared assembly consumes a caller-supplied mask, image, owner and underlying row. A mirror and DMA handoff, as used in North Star, can publish those results once the game-specific ownership is known. Both the blitter and fallback routes still need whole-update timings.

### Round 2. Boss 2 firing ports and explosions

The submarine body is an AND stamp. The phase table at $B382 selects two matching firing-port drawings. The game sets $B417/$B427 to XOR, draws the same 3-byte-wide graphic at x+8 and x+48, then restores AND. The two details use 30-byte frames from $F510 and a shifted set 120 bytes later. The $A720 routine draws separate explosion frames directly on the screen. Shot XORs and cursor replacements also reach the submarine.

The host model keeps the hull as sprite pixels. It tracks XOR parity per covered pixel in the strip and at the actual screen destination. At odd parity a transparent sprite pixel exposes the original XOR result on the ULA. Another XOR restores coverage. Strip copies and rectangle restores transfer ownership byte by byte. A new hull stamp supersedes older XORs on the bits it owns. Replaying reads the original RAM throughout.

In the original 100-frame cut, the solid-hull control again hid 1,024 pixels in 406 presented bytes. The corrected model matched all 46,080 presented bytes. Across 2,490 frames from 27,825 it matched all 1,269,060 strip writes and 1,761,352 screen bitmap writes. The paired port graphics inverted 24,608 hull pixels, direct explosions 17,561 and shots 134. The solid-hull control hid 24,608 pixels in 9,572 strip-copy stores. At entry and all 2,490 frame ends the rendered pixel indices matched the original over 256 by 192 pixels. The host pattern map peaked at 9 hull tiles and retired 397 tiles. Other figures kept their stock pixels for this comparison. This checks host compositing at the original cell colours. Physical sprite publication, clash correction and timing remain open.

### Round 2. Boss 3 truck source

The retail snapshot contains the 768-byte art block at bank 7 $E600. The original TAP and TZX contain that same block at file offsets 101,618 and 101,482. At level load, $B155 copies all 768 bytes to $4000 and $B170 copies them to bank 0 $F300. In the 13-frame install cut from 30,310, both transfers matched the donor at all 1,536 stores. The live block first matches at frame 30,318 and is replaced at 47,417. Six 120-byte records each hold 102 image bytes and 18 zero bytes. The remaining 48 bytes are also zero. Across 17,105 frames from 30,317 the only donor reads were the 768 by $B155. The only reads of the live block were 146,472 each by $B447 and $B456. They covered all 612 image bytes and read zero padding bytes.

In the 2,750-frame encounter cut from 44,580, all 292,944 truck stores matched the corresponding retail image byte. $B447/$B456 load (HL), then $B448/$B457 store A directly to (DE). Seven object slots use the six records. Executing the actual $B434 plotter on both $00 and $FF backing produced identical outputs on all 816 bits inside each footprint and preserved the backing everywhere outside it. The resulting coverage mask is all ones inside every 24 by 34 rectangle. At $B476 onward, the hit test uses X and Y extents of 24 and 32.

The masked player plot did run. Its 90,080 stores touched rows 128 to 167. The truck touched rows 72 to 110. The 12 player images yielded zero matching truck crops in 18,144 comparisons on pale and dark backing. Three masked strip plotters also ran in the lead-in. Their last calls were at frames 44,622, 44,623 and 44,581. Truck draws ran from 44,657 through 47,266.

Across all 84,718 recording frames, the four mask/image plot paths ran 147,403 times. The probe collected 71 distinct combinations of bytes, geometry and draw operation. It rendered each on both solid backgrounds, tried both horizontal orientations and every fitting horizontal offset. None matched even four consecutive complete 24-pixel rows of any truck image. This tests reuse of the masked artwork exercised by this recording.

For example, bit 7 of donor byte $E612 becomes bit 7 of live image byte $F312. It overwrites the background at $E846 on its way to $4A46. Labelling that bit scenery or truck gives identical stored bytes on both test backgrounds. The game supplies the overwrite value. Assigning the pale surround to scenery while retaining pale truck details needs another source for the boundary. Connected-colour inference would make that artistic decision.

At the end of round 2 the owner had approved the original colours and black lines, all figures including effects and pickups, no white outline, cheats off, DivMMC automap off and 128-sprite setup. In round 3 the owner explicitly assigned the boss 3 truck to the ULA. Enhanced colours come later.

### Round 3. Integrated player and truck routing

The diagnostic builds from the original Ocean snapshot. Four guarded sites in bank 2 preserve the native draw, restore and XOR loops. The assembler installs the hooks in the alternate ROM. The setup hides 128 sprite slots and loads the packed atlas once. The renderer uses the retail player's preserve and image bytes, including covered pixels whose value already matches the background. The palette uses normal Spectrum white and opaque black, the colours of attribute $07, the most frequent player cell attribute (289,026 of 382,140 cell samples). Transparent pixels have their own index. This diagnostic picks one observed palette for the player.

Across 84,718 original replay frames, all 19,107 masked player draws used bank 0. All 15 poses matched the retail source. Each pose uses six 16 by 16 patterns for a 32 by 40 figure, or 90 preloaded patterns in all. When a shot or explosion crosses the player, the hook compares only the intersecting rows with the actual game bitmap. Local pattern changes expose odd XOR parity and restore the texels when it cancels. The diagnostic still runs the original plots on their native RAM.

The profile selects the ULA for `boss3_truck`. The build installs no truck hook and allocates no truck patterns. The host raw-row adapter can accept a supplied silhouette for a sprite route. A future native truck sprite publisher is still required to enable that mode on the machine. In 2,750 frames the original truck made 292,944 raw stores, and 295,114 tagged bytes reached the ULA (a byte can be presented more than once).

### Round 3. Two more raw boss plotters

The fourth boss draws three gun emplacements with four 48 by 24 images. The fifth draws a large gun and five smaller parts with seven images (72 by 8, 12, 20 or 24 and 24 by 8, 16 or 24). The artwork matches the retail bank 7 donor and both retail tape formats. Calls entered the actual native routines at $B3BF and $B3DD. Across 1,890 and 1,450 original frames respectively, all 98,784 and 152,256 stores matched their source byte. Calling each pose on $00 and $FF backing reproduced all 11 rectangles. Both native loops overwrite every bit inside their rectangles.

A candidate that let scenery show through edge-connected pale pixels lost 40,538 original bit samples in 12,830 presented bytes in boss 4 and 3,932 in 2,119 bytes in boss 5. The checks track every intervening write to the strip. Retaining the original overwrite underneath the sprite fixes this bitmap error for either ownership decision. It still leaves a choice of colour at 16,509 and 35,098 presented margin samples where the native cell ink differed from normal white. For example, boss 4 byte $F38C became $FF at ULA $4F79 in a yellow cell ($46). Boss 5 byte $F542 became $FF at $489C in a green cell ($04).

The pristine backing at $F600 is also insufficient to identify every owner. Comparing the same source bit at every draw left 954 bits of the four proposed boss 4 interiors and 1,599 bits of the seven boss 5 interiors always equal to their backing. The four regular interleaved-mask producers ran 147,403 times over the full recording and yielded 71 distinct graphics or modes. Searching both horizontal orientations and both solid backgrounds found zero whole-pose or embedded-figure matches against the eleven images. The two first-boss 64 by 24 masked poses also yielded zero matches. These searches cover the tested producers. The surviving question is which pale and scenery-texture pixels should take the figure palette when clash is removed, especially in the upper rows of the fifth boss's 72-pixel art. Finishing this part needs a source-backed boundary or owner-approved silhouettes. Boss 3 is the sole approved ULA exception.

### Round 3. Diagnostic checks

Retail NEX MD5 `6e4cefc1c9de176fb7978d95f8c1277f`. Normal and NEXLOAD boots matched the expected state. The retail startup tail is 54 bytes from $6500 and resumes at $DEA4. Both boot checks also passed for the street and fourth-boss bookmarks. DivMMC automap was off on all three. The NXC packed four sites and rebuilt all 16 trainer selections exactly, including the 6,912-byte retail loading picture. OverSpec reached the four-trainer menu, loading picture and live street play from the diagnostic NXC.

JNext 1.1.104 ran the street bookmark using Sinclair joystick 2 input. The solid-atlas control hid 24 changed samples in three of 100 frame ends. Repairing whole intersecting tiles left four missing samples in one of 300 frame ends. Updating just the intersecting bytes left 11 extra samples, zero missing and zero wrong binary colours on the common coverage, across 300 frames and 167,957 displayed player samples. At frame 135 the original player was still drawing ($8F07, SP in the image). Hardware slots already showed rows it had yet to write. The native player samples black and white here. The readback compares actual hardware coverage against the retail mask and the logical bitmap at that frame boundary. This check does not establish other figures' palette or coverage.

On the latest diagnostic, the pace tool ran 600 update intervals and first detected a state difference at update 71. The common prefix contained sixty updates in complete 20-update windows. Penalties were +0.33% overall, −0.02% in the quiet third, −0.25% in the busy third and +1.29% in the worst window. The longest interrupt gap across the run rose from 182.3 to 263.4 ms (+81.1 ms against a +5 ms limit). The earlier whole-tile repair had a +2.55% worst window. Flicker over 300 frames found zero visible out-of-step frames, zero vanished figures and one four-cell attribute transient versus zero in the control.

All 16 trainer selections also ran on the player diagnostic in both the street and boss 3. All 32 play trials passed the life, inventory, throw and bullet-hit assertions. For the saved boss 3 start, the lives trial applied the bank-7 edit to its already-installed copy as well. The stock full-recording donor test covers that installation path.

The 15-minute paired street soak reached frame 45,000 with zero emulator errors or build freeze, loop or crash findings. The build produced 430 distinct pictures from 451 captures and the original produced 424. The sheet shows play, the continue prompt, menus and restarted play. It also shows the gray player sprite over the high-score table at frames 6,000 and 36,000 and beside the title menu at 9,000. Those screens need an explicit sprite retirement path. In the pilot work folder, see `tmp/soak-continue/sheet.png` and `tmp/soak-continue/RESULT.txt`.

## Trainers and stock diagnostic

| Choice | Evidence |
|---|---|
| Infinite lives | The archive addresses the street and the first boss. At startup the boss address contains RET. Every boss installs a different decrement. The repaired trainer uses OR A at $7CFC and five bank-7 source addresses, preserving the zero test on remaining lives. Full replay with the six edits reached 84,718 frames. Bank-7 $F0F1, $F41E, $F6D0, $F9EC and $FCD1 appeared live at $B2C0, $B2ED, $B29F, $B2BB and $B2A0 respectively. The uncorrected archive cheat fell from 9 to 4 lives in boss 3. |
| Bullet immunity | $8806 changes the conditional branch to JR, bypassing the bullet-hit path. In the controlled street and boss-3 runs it suppressed the hit at $881F. Scope is this damage path. |
| Infinite grenades | $9DD5 replaces DEC (HL) with NOP in the two-digit grenade decrement. Throws still allocated a live grenade. |
| Hold to throw grenades | Derived from the original Space-key edge latch. At $A88D jump to $A898, retaining the key check, available slots and inventory check. In boss 3 a single hold launched 1 normally, 10 with repeat, or 18 with repeat and unlimited grenades. Publication history is unknown. |

All ten byte guards match both starting snapshots. The stock build passed all 16 byte-for-byte menu reconstructions. All 16 combinations were played in the street and boss 3 for 165 held-Space frames plus 725 released frames each. Counters, actual grenade allocations and bullet hits were asserted. Stock/lives-only pairs also ran in each of the other four bosses, for 40 runs total. Lives held in 5/5 bosses. The two unmodified street/boss-3 controls ended with 2/8 lives and 7/9 grenades.

Dropped nine 48K entries, including the five boss entries, because they address another executable. Three entries from the second 128K list also failed to establish the named benefit. Its lives address $7DCB changes the opcode inside the instruction at $7DCA that stores coordinates. Its ammo address $9E47 changes the immediate in CP $E0 in the demo aiming routine. The unnamed bank-0 $C1FD change has no established player benefit. In six separate stock-play comparisons these three ended with exactly the control life and grenade counts. The corrected trainers are in `reference-local/cabal/cabal_checked.pok`.

The stock NEX resumed at $DEA4 in both boot models. The tail occupied $6500 to $654F. Both comparisons and the automap check returned zero errors. Stock NEX MD5 6212835796da3900bab3d6c4b74f4ff5. OverSpec showed four default-off trainers in the NXC menu, the tape screen during patching, then play. The four lossless PNGs in `stock-captures/` in the work folder preserve the menu, loading and two playable frames. The temporary package is labelled “Stock game diagnostic”.

## Release and hardware checklist

The owner's test folder contains the player sprite diagnostic, its matching retail snapshot, five OverSpec captures, the original trainer diagnostic and a README. The release needs the remaining street figures, pickups, shots and explosions on the sprite layer, the submarine XOR rule on the machine, and the other boss publishers. Check screen and strip reads, colours, retirement and publication over all 84,718 frames. A staged display update coordinated with the native renderer is needed to address the partially drawn player. Recheck pace, interrupt gaps, soak and flicker on the complete build before registering it, generating a release record and stamping it. On hardware check shots crossing figures, the original truck, cursor colours, level transitions, sound and trainers.

## Lessons

- [local: Cabal boss overlays] Match both the live CALL and its target. A single address in bank 2 executes several unrelated boss instructions.
- [local: boss source] Change all five bank-7 lives donors. A POKE at the live destination is overwritten when the level loads.
- [local: boss compositing] Carry the firing ports and direct explosions through hull coverage with XOR parity. Transfer the parity along with the strip on each copy and restore.
- [local: truck art] Trace the donor as well as the final store and run the plot on opposite backgrounds. All six raw truck images erase their full rectangle. Their internal colour ownership remains unspecified.

- [local: Cabal player publication] Check the CPU PC and SP in a failing frame. A fully correct atlas can cover rows before the original SP-driven loop has drawn them.
- [local: Cabal raw boss parts] Check the pristine backing as well as two solid fills. Matching the stored bit on every draw can still leave its figure palette undetermined.

## Technique use

- detect.pacing-structure: used for the street wait and interrupt sample.
- patch.xor-overlay-keep-ula: used for firing ports and explosion bits exposed through the host hull pattern.
- patch.attribute-shadow: helped identify the four saved cursor attributes and their original readers.

## Friction

- reuse: [local: Cabal inputs] Native frame maps located the third boss before instruction-level tracing.
- retries: [local: live code] The startup image contained RET across the suspect boss block. Bookmarks supplied the installed code.
- environment: [local: archive] The main TOSEC archive is in the OverSpec testing tree. The similarly named Super Collection snapshot has a different checksum.
- hand-rolled: [local: boss probes] Source-mask and XOR trials used the actual opcodes at the active store.
- scratch: [local: reproduction] Keep the Cabal-specific scripts, logs, bookmarks and stock menu in the work folder.

## Stage log

2026-11-28. Stages 0 and 1, intake complete and display feasibility open. About 20 minutes, roughly 60 tool batches, zero user rounds.

2026-11-28. Round 2, stage 1. Replayed the submarine encounter, traced the truck donor and tested all six native plots on opposite backgrounds. Release blocked on the truck/scenery boundary.

2026-11-28. Round 3, early stage 2. Built and measured the player diagnostic, retained the original third-boss truck and traced the two later raw producers. The player diagnostic failed the release gate.
