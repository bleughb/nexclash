# Cabal (1988, Ocean, 128K)

## Next session

Round 5 reached stage 2 for the player and the 17 raw boss images. Both run as hardware sprites in the retail NEX and the boss sprite diagnostic NXC. The bosses use the owner-approved silhouettes (2026-11-29). Cabal 1.0 is unreleased: the street soldiers (masked strip plotters $90AF, $9143, $942D behind the foreground copies at $8B15), bosses 1 and 2, pickups, the cursor, shots and explosions are still drawn only on the ULA. See "Round 5" below.

Resume from the retail file, the four checked trainers and `reference-local/cabal/boss-silhouettes.json` (read through NEXCLASH_REFERENCE; never in the repository). The build entry is `nexclash.cabal.build(source, output, screen, silhouettes=None)`. In the Cabal pilot work folder, `r5/round5_build.py` builds the retail target and four bookmarks with both boot checks, `r5/boss_tiles.py cabal.rzx` is the host tile model, `r5/native_check.py cabal.rzx RETAIL.z80` runs the built hooks against the whole recording, `r5/readback.py` decodes JNext frames and `r5/menu.py` builds and checks the NXC. Next: the street figures as tiles published at the same strip copy, with the foreground copies hiding the tiles they cover, then the cursor as a sprite, then the gate and the release record.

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

The 768-byte art block for each raw boss level sits in retail bank 7 at $E000 + 768 * (level - 1) and in both tape formats once. At level load $B155 copies it to $4000 and $B170 to bank 0 $F300. In the 2,750-frame encounter from 44,580 all 292,944 truck stores matched the retail image byte ($B447/$B456 load, $B448/$B457 store). Running the $B434 plotter on $00 and $FF backing erased every bit of each 24x34 rectangle. None of the 71 masked graphics the four interleaved-mask plotters drew over the recording matched four consecutive truck rows, so the game holds no mask for the truck.

### Round 3. Player renderer and raw bosses (superseded by round 5)

The player renderer preloads 15 retail poses as 90 4-bit patterns (six 16x16 per 32x40 pose), palette normal white and opaque black (attribute $07, 289,026 of 382,140 cell samples). All 19,107 masked player draws over the recording used bank 0 and the retail poses. A shot or explosion crossing the player makes private copies of the touched tiles with odd XOR parity transparent. Bosses 4 and 5 copy 11 opaque images ($B3BF, $B3DD; 98,784 and 152,256 stores matched the source) exactly like the truck. Treating edge-connected pale pixels as scenery lost 40,538 and 3,932 original samples; retaining the original overwrite under the sprite fixes that for any ownership. The round 3 diagnostic failed the gate: 11 extra player samples at one frame boundary, the interrupt gap 263.4 ms against 182.3, the player sprite left on the high-score table and title menu. All 16 trainer selections played in the street and boss 3 (32 trials passed).

### Round 5. The approved boss silhouettes as sprites

Owner decision 2026-11-29: the 17 raw boss images (six boss 3 truck poses, four boss 4 guns, seven boss 5 parts) become sprites cut to the silhouettes in `reference-local/cabal/boss-silhouettes.json`. The build reads that file through NEXCLASH_REFERENCE and refuses it when its art differs from the retail bank-7 donors. Inside the silhouette the tiles carry opaque black on clear art bits and stay transparent on set bits, so a set bit shows the ULA's own ink: the display is exactly "set bits = the cell's ink, clear bits = opaque black" without a pattern per position or per attribute. Outside the silhouette the ULA keeps the original overwrite. Each level's tiles are uploaded on its first publish: 19, 24 and 31 distinct 16x16 tiles (from 33, 24 and 38) into patterns 90-119 and 126-127; 120-125 stay the player's repair copies.

A naive overlay control (every silhouette always on top) disagreed with the ULA at the waits in 76,366 of 1,791,294 samples in the boss 3 cut, 53,204 of 746,246 in boss 4 and 32,671 of 731,606 in boss 5. The game draws over the bosses after the strip copy: the cursor caused 34,080, 35,183 and 4,975 of them, explosions 19,003, 18,021 and 22,716, shots 912 and 1,250, and later overlapping boss rectangles 22,371 and 3,730.

Rules (host model `r5/boss_tiles.py`, native code in page 30): raw draws since the strip restore ($9899) form the pending list; a redraw at the same address and size replaces its entry. The tiles are published after the game's strip copy ($98A5). A tile is hidden when a later pending rectangle overlaps it, when it crosses column 0 or 31 (not presented), and, until the next copy, when the cursor draw ($8FDD) or restore ($8E5F), a shot ($87AA) or explosion ($A735) XOR, or a 32x40 restore ($8E20) touches it. A hidden tile shows the original ULA picture, which equals the tile on black paper. The $82E9 rebuild and the two screen clears hide all 128 slots.

Host model over all 84,718 frames: 19,088 presents, 2,872, 686 and 1,740 raw draws in bosses 3, 4 and 5, at most 40 tiles. At every wait 23,892 tiles were visible and 6,428 hidden (79% visible). None of 1,689,088 visible black texels lay over a set ULA bit, and all 747,237 set silhouette texels of the visible tiles were set in the ULA, so no tile was stale or displaced. 4,103 black texels fell in cells whose paper is not black (boss 4's blue cells): the black lines the defaults keep. Hiding events: later rectangle 978, cursor draw 200, cursor restore 1,709, explosion 2,402, shot 1,095, rectangle restore 4, rebuild 28.

### Round 5. Player fixes and hook layout

The player sprite is published after the native draw (the round 4 order, now verified). It is hidden at both screen clears ($9C9B, $9CBB), at the $82E9 rebuild, and whenever the game restores the player's own rectangle (the restore entry compares DE with ($FF05); callers $7CC2, $7D87 and $7FFB as well as the main erase). The alt ROM holds only entries (697 bytes, $386E-$3B27 plus the register block); the strip renderer runs from page 30 (bank 15, 1,132 bytes plus tables at $0F00) and the player's XOR repair from page 28 at $0020 (458 bytes). Strip hooks leave through one ROM exit that maps the ROM back. The XOR entry checks the live tile count before calling into page 30.

The native sandbox (`r5/native_check.py`) copies the replay state at every hooked site into the original code and the built hooks (alt ROM, pages 28 and 30, sprite and pattern model) and runs both to the same continuation. On the street cut (200 frames) and the full boss 3, 4 and 5 encounters (2,750, 1,890 and 1,450 frames) there were zero register differences (R excepted), zero game-memory differences and zero missing writes. At every wait the native boss texels equalled the host model's (941,709, 371,484 and 373,599 black texels), none lay over a set ULA bit, and none of 25,247, 395,555, 317,161 and 159,316 player texels contradicted the ULA. Over the whole recording (84,718 frames, 21,427 waits) the code and boss results held (1,686,792 boss black texels). 15,720 of 11,754,863 player texels at 366 waits contradicted the ULA: $83D9 (called at $8264 after the player draw) AND-plots a 24x16 object, probably the grenade, over the player, and the player sprite hides it.

Hook cost: the first boss build cost 9.05 ms an update in boss 3 (pace +9.08%), mostly the XOR entries scanning 40 tiles. Now the XOR entry rejects by character row in the ROM, the bodies reject by the visible box, a publish whose pending list is unchanged only re-shows the tiles hidden since, and an entry-level test skips the per-tile overlap search. Sandbox cost an update: 6,127 T street, 15,064 T boss 3, 15,486 T boss 5 (3.5 MHz time).

$95B0 reads R bit 0 for an enemy choice. Any hook changes the instruction count between the wait's LD R and that read, so lockstep differences are expected until the hooks restore R.

### Round 5. Builds and checks

Retail NEX b0bf0cef5febde14756a4dfc777716a4: both boot models resume at $DEA4 from a 54-byte tail at $6500, automap off; the street and boss 3, 4 and 5 bookmarks pass too. The diagnostic NXC 03c69cbde26cb77ec5e861a356e94ed5 (44,951 bytes) packs 15 sites (three in bank 7) and whole banks 10, 12-15, 46 and 47; all 16 trainer selections rebuild the NEX exactly, with the loading picture. OverSpec showed the menu (four trainers off, option 5 on), the loading picture while patching, the title menu and street play.

JNext pace (penalty all / quiet / busy / worst window): street +0.07 / +0.01 / +0.20 / +1.13% over 360 lockstep updates; boss 3 +0.82 / +1.00 / +1.42 / +7.06% (u1-20) and boss 5 +0.33 / 0.00 / +0.47 / +2.50% (u1-20) over 300 lockstep updates. The longest interrupt gap is 182.3 ms in all three, as in the original. Flicker (300 frames): street one out-of-step frame (ULA first) and the four-cell cursor attribute transient once; boss 3 nothing; boss 5 one 13-cell attribute transient (4F and 55 to 45). Readback: no player texel contradicted the ULA (168,991, 171,549 and 136,281); boss texels (517,512 and 411,993) contradicted it only in frames ending inside the strip copy or its publish (32 and 5). The 15-minute soak with continues: no freeze, loop or crash, 435 against 424 distinct pictures; its six title and high-score captures show no sprite.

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

The owner's test folder holds the boss sprite diagnostic (NXC, retail snapshot, OverSpec and JNext pictures), the player sprite diagnostic, the trainer diagnostic, the approved silhouette sheet and a README. The release still needs: the street soldiers as tiles at the same strip copy, with the foreground copies ($8B15 rectangles 0-4, the near soldiers drawn between them) hiding what they cover; the $83D9 object over the player; bosses 1 and 2 (the submarine's XOR rule on the machine); the cursor, pickups, shots and explosions; the boss pace (measured below when available); R restored by the hooks for lockstep; then the full gate on the complete build, the verifier in the repository, the release record, stamp and release NXC. On hardware check the boss tiles under the cursor and explosions, boss 4's blue cells, level transitions, the high-score table, sound and trainers.

## Lessons

- [local: Cabal boss overlays] Match both the live CALL and its target. A single address in bank 2 executes several unrelated boss instructions.
- [local: boss source] Change all five bank-7 lives donors. A POKE at the live destination is overwritten when the level loads.
- [local: boss compositing] Carry the firing ports and direct explosions through hull coverage with XOR parity. Transfer the parity along with the strip on each copy and restore.
- [local: truck art] Trace the donor as well as the final store and run the plot on opposite backgrounds. All six raw truck images erase their full rectangle. Their internal colour ownership remains unspecified.

- [local: Cabal player publication] Check the CPU PC and SP in a failing frame. A fully correct atlas can cover rows before the original SP-driven loop has drawn them.
- [local: Cabal raw boss parts] Check the pristine backing as well as two solid fills. Matching the stored bit on every draw can still leave its figure palette undetermined.
- [local: Cabal boss tiles] When the approved colours are the cell's own ink, carry only the black texels in the sprite and let set bits show the ULA. One pattern per tile then gives exact colours with nothing rebuilt per position or attribute change.
- [card patch.pixel-ownership §Use / do not use] A tile that equals the ULA picture can be hidden whenever anything writes into it after publication. The host model kept 79% of the boss tiles visible over 84,718 frames with zero wrong or stale texels.
- [local: Cabal verifier] SkoolKit's Python simulator drops writes below $4000 inside its opcode code. A sandbox that maps RAM pages into slot 0 needs a copy without that guard.
- [local: Cabal pace] Interrupts are accepted only in the $A145 wait, and a beeper effect there can end before the next interrupt. The longest gap moves with the phase: 263.4 ms in round 3, 182.3 ms now, the same as the original.
- [local: Cabal lockstep] $95B0 reads R bit 0 for an enemy choice. Hooks that do not restore R change it.

## Technique use

- detect.pacing-structure: used for the street wait and interrupt sample.
- patch.xor-overlay-keep-ula: used for firing ports and explosion bits exposed through the host hull pattern.
- patch.attribute-shadow: helped identify the four saved cursor attributes and their original readers.
- patch.pixel-ownership: used for the boss tiles in its cheap hide-on-write form (round 5).
- patch.xor-overlay-keep-ula: used for shots and explosions over the bosses: their XOR results stay on the ULA and the tiles under them hide.

## Friction

- reuse: [local: Cabal inputs] Native frame maps located the third boss before instruction-level tracing.
- retries: [local: live code] The startup image contained RET across the suspect boss block. Bookmarks supplied the installed code.
- environment: [local: archive] The main TOSEC archive is in the OverSpec testing tree. The similarly named Super Collection snapshot has a different checksum.
- hand-rolled: [local: boss probes] Source-mask and XOR trials used the actual opcodes at the active store.
- scratch: [local: reproduction] Keep the Cabal-specific scripts, logs, bookmarks and stock menu in the work folder.
- hand-rolled: [local: Cabal verifier] The sandbox runner follows Green Beret's HookRunner (verification harnesses stay per engine).
- environment: [local: OverSpec captures] UI script timings need slack when other jobs load the machine, and a reused data folder skips the nxc menu.

## Stage log

2026-11-28. Stages 0 and 1, intake complete and display feasibility open. About 20 minutes, roughly 60 tool batches, zero user rounds.

2026-11-28. Round 2, stage 1. Replayed the submarine encounter, traced the truck donor and tested all six native plots on opposite backgrounds. Release blocked on the truck/scenery boundary.

2026-11-28. Round 3, early stage 2. Built and measured the player diagnostic, retained the original third-boss truck and traced the two later raw producers. The player diagnostic failed the release gate.

2026-11-29. Round 5, stage 2. Built the approved boss silhouettes as native tiles, fixed the player's retirement and order, moved the hook bodies into private pages, and proved the tiles on the host over the whole recording and natively on the boss encounters and in JNext. The other figures and the release gate remain.
