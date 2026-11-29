# Cabal (1988, Ocean, 128K)

## Next session

Stage 1, feasibility review. Branch `add-cabal` at `77983489`. The eight intake calls are covered. Two display models fail in the boss scenes. The stock game and four trainers work from the retail snapshot.
Inputs are in `reference-local/cabal/`. The work folder is `NextTang-evidence/2026-11-02-nexclash/pilot/runs/cabal/to-test/`. Run `python xor_trial.py boss2` there with this checkout on PYTHONPATH. Read `tmp/boss2-xor.log`, `tmp/ownership.log` and the feasibility section below. No user design decisions are pending.
For a sprite build, first reproduce the boss-2 result at the ULA copy and the boss-3 truck margins with an independently checked colour and owner for each visible pixel. Then measure an assembled update. The replay and the stock diagnostic are ready.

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

The shared assembly takes a caller-supplied mask, image, owner and underlying row. It does not identify Cabal's boss phases, interpret the changing AND/XOR opcode or decide how the vehicle's opaque margins affect scenery. The present design lacks that game-specific input and an independent display comparison. A release needs affected sprite pixels updated in step with the strip and direct writers, including XOR over another live figure and restoration when it moves. No shared branch was merged. Ordinary DMA may transfer the prepared patterns. Core-gated DDMA and a CPU fallback also need whole-update timings once the colour/owner model passes.

The owner's release choices are the original colours and black lines, every figure including effects and pickups, no white outline, cheats off, DivMMC automap off and 128-sprite setup. Enhanced colours come later. Scenery, text and the HUD retain the original depth. No exception was assumed to release a partial conversion.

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

Pending for the sprite build: conversion recipe, source-guarded hooks, profile, engine registry entry, release NXC, full verify/stamp, original pace within ±2% overall and in each third, interrupt-off extension at most 5 ms, soak and flicker checks. On hardware check shot/boss and shot/player crossings, truck margins against scenery, cursor colours after motion, pickups, level transitions, sound and trainer persistence. The owner's release test folder has no Cabal build.

## Lessons

- [local: Cabal boss overlays] Match both the live CALL and its target. A single address in bank 2 executes several unrelated boss instructions.
- [local: boss source] Change all five bank-7 lives donors. A POKE at the live destination is overwritten when the level loads.
- [local: boss compositing] Track where an XOR result is exposed through an earlier opaque sprite. A matching logical screen can still hide that bit when displayed.

## Technique use

- detect.pacing-structure: used for the street wait and interrupt sample.
- patch.xor-overlay-keep-ula: helped identify the boss and player crossings that also need sprite-side compensation.
- patch.attribute-shadow: helped identify the four saved cursor attributes and their original readers.

## Friction

- reuse: [local: Cabal inputs] Native frame maps located the third boss before instruction-level tracing.
- retries: [local: live code] The startup image contained RET across the suspect boss block. Bookmarks supplied the installed code.
- environment: [local: archive] The main TOSEC archive is in the OverSpec testing tree. The similarly named Super Collection snapshot has a different checksum.
- hand-rolled: [local: boss probes] Source-mask and XOR trials used the actual opcodes at the active store.
- scratch: [local: reproduction] Keep the Cabal-specific scripts, logs, bookmarks and stock menu in the work folder.

## Stage log

2026-11-28. Stages 0 and 1, intake complete and display feasibility open. About 20 minutes, roughly 60 tool batches, zero user rounds.
