# Cabal (1988, Ocean, 128K)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `patch.xor-overlay-keep-ula`, `patch.attribute-shadow`, `patch.runtime-colour-map`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/cabal.json)

## Next session

1.0 is published (jattree/nxc Cabal 1.0, f274c7c). Version 1.1 adds the owner's approved painting as Enhanced colours, a menu line that starts off ("Version 1.1" below); its test copy is `nxc-test/Cabal 1.1 test` (the .nxc, the TOSEC .z80, the .nfo, README.txt, OverSpec pictures from the menu). Next: the owner plays 1.1 with Enhanced on (checklist below), then publish 1.1 (the .nxc and .nfo of the test copy). A repaint: `python nexclash.py recolour` on the Enhanced build, then copy its `_colours.json` to `docs/profiles/cabal_enhanced_colours.json`, rebuild, `selftest.py --game cabal --verify --stamp`, views.

Work folders: round 6 `pilot/runs/cabal/to-test/r6` (bookmarks, routine times, game-over recording, menu checks); 1.1 the session scratchpad (`make_nxc.py`: the NXC and its 64 selections, `final_jnext.sh`: pace, flicker, soak; `ui/run.sh`: OverSpec pictures).

## Inputs and packaging

| Original input | Bytes | MD5 |
|---|---:|---|
| Cabal (1988)(Ocean)[128K].z80 | 95,614 | 567b14cb6be3b9cd0c30bdacbb2be0c0 |
| Cabal (1988)(Ocean)[128K].tap | 108,019 | 76c5e8a03ff562d2c89908b0586e6247 |
| Cabal (1988)(Ocean)[128K].tzx | 107,883 | a7b463bd597e602fca98ade51a9e3f3b |
| cabal.z80, byte-identical to the embedded start | 94,561 | c6a59faf1619e08b2ae621b04c6b8642 |
| cabal.rzx | 232,177 | 5811924f8836d9cb5d4f8ac758a10b4d |

Target: the main TOSEC 2012 Games/Z80 entry, retail start $DEA4 (SP $64FE); the recording starts at $9A11 (SP $64FC). Both use IM 2, bank 0 at $C000, ROM 1 and the same $8000 code bank. Build from the retail snapshot; the recording supplies the observed states. All 11 TAP blocks check; the tape's loading screen (offset 730, MD5 5c1221b6c4d63bf9fa87f0695d159010) is the picture while patching (build_screen=nex).

## Recording and pacing

Native replay: 84,718 frames, no port desync. The interrupt routine ($9A12) sets R to $FF. Each update waits at $A145 (called from $821B; EI/HALT at $A16F/$A170); the strip copy runs under DI. The boss levels present the strip from $B22E and $B2B5 (1,920 bytes from $E501, x 8-247, y 56-119) and restore 32 x 40 rectangles from backing RAM. Street: median update 286,345 T.

## Feasibility

1. A mirror of the strip misses the direct figures (9,580 of 25,765 covered samples already held the drawn value), and the game reads the cursor's attributes back ($8F25): keep the original bitmap and attribute reads.
2. A front sprite with the original XOR writes under it hides their results (boss 2: 1,024 pixels in 406 stores): carry the XOR parity (round 2).
3. Bosses 3-5 copy opaque images with no mask (the truck: all 292,944 stores matched the retail image): the owner's silhouettes decide the shape (round 5).

### Round 2. Boss 2 and the raw bosses

The submarine is an AND stamp ($B40A); its firing ports are XOR draws of 3-byte frames at x+8 and x+48; explosions ($A720) XOR on the screen (a host model with XOR parity matched every strip and screen write over 2,490 frames). Bosses 3-5 take 768-byte art blocks from bank 7 $E000 + 768 x (level - 1); the truck plotter $B434 erases its whole 24 x 34 rectangle. Round 3's player diagnostic failed its gate; round 5 replaced it.

### Round 5. Boss silhouettes and the player

Owner decision 2026-11-29: the 17 raw boss images become sprites cut to `boss-silhouettes.json` (refused when its art differs from the bank-7 donors): opaque black on clear art bits, transparent on set bits (the cell's ink), the ULA's overwrite outside. Page 30: raw draws since the strip restore are published after the strip copy; a tile hides when a later rectangle, the cursor, a shot or explosion XOR or a 32 x 40 restore touches it, and at a rebuild or screen clear. The player sprite is shown after the native draw and hidden at the screen clears ($9C9B, $9CBB), the $82E9 rebuild and every restore of its rectangle. The alt ROM holds entries only ($386E-$3D00); the bodies live in pages 28, 30, 32 and 33.

### Round 6. Every other moving figure

Inventory: the street draws into the strip buffer ($E500-$ECFF, rows 56-119) with three masked SP plotters: far soldiers $90AB (3 x 16), near soldiers $913F (4 x 24), vehicles $9429 (5 x 24: the tank, the level's vehicle). $7F10 composes each picture: restore ($9899), plots, foreground copies ($8B15, opaque from the clean background $F600). Boss 2's submarine is an AND stamp at $B40A. Drawn on the ULA after the strip copy: the cursor ($8FDD, attributes at $8F73), the pickup ($83FC, AND 24 x 16), twelve projectiles ($87AA, XOR), three explosions ($A735, XOR), the top-band helicopter ($9282, XOR) and boss 1's helicopter ($B393, level 1 overlay); erased by buffer copies ($8DFF, $8E0F, $8E20, $8E5F, $8DB1, $B3C6) or a second XOR.

Strip figures (page 32): a cover plane mirrors the strip; each masked plot claims its covered bits with its kind, a foreground copy releases its rectangle, the boss 2 stamp claims the hull and port bits. At the strip copy each 16 x 16 tile with cover becomes a sprite: covered set bits in the kind's colour, covered clear bits black, the rest transparent over the identical ULA bitmap; the cover is cleared as it is read.

Direct figures: a draw shows its graphic's patterns at its position, a matching XOR cancels it, a restore, strip copy or screen clear hides what it meets. Patterns made at build time (39-89, bank 17); the helicopters' on first use (90-105). Order: player, boss and strip tiles, boss 1, top-band helicopter, cursor, pickup, explosions, shots. Clip window columns 1-30 (0 and 31 are ink on ink paper). The cursor: $8F73 saves the attributes but does not paint them; the sprite takes the colour, and $8BCF (which met the cursor's own cyan in 35 of 130 reads) reads it through `cur_read`. The message boxes ($7C34 level start, $7E4E CONTINUE, $812D) hide every sprite. The player streams its pose into patterns 0-5.

Time: the strip copy, strip restore, foreground copies and masked plots run at 28 MHz in pace windows (`hlib_pace`, LEAN) of their original time and repay the other hooks' debt. Boss 1 has no strip copy, so its own long routines got windows of their JNext-measured time (`r6/routine_times.py`). Hooks keep interrupts off while a private page is mapped (the first soak crashed on that).

### Round 6. Colours

1.0 (approved): one colour per kind (`COLOURS` in nexclash/cabal.py); the cursor keeps the game's cycle; bosses 3-5 their silhouettes in the cell's ink.

### Round 6. Checks

The verifier (`nexclash/cabal_verify.py`): at every hooked site the original code and the hooks run from the replay's state to the same continuation (registers but R, game memory, the original's writes); a model of the game's draws gives every sprite slot's position, palette and patterns at every wait; every 16th wait each visible texel is compared with the ULA bit under it. Since 1.1 also the setup's palettes, the player's pose patterns and (Enhanced) the boss tiles.

Results (`selftest.py --game cabal --verify`, build d4740a39): `cabal.rzx` 84,718 frames, 21,427 waits, 19,088 strip copies, 268,003 grid and 94,708 direct slots compared, 63,439 cursor colour writes kept in the shadow: no failure. Texels against the ULA bit under them: player 734,343, strip 1,343,874, cursor 282,990, pickups 50,010, helicopters 38,102, boss tiles 104,251; 432 disagreed, at 12 of the 1,339 sampled waits: a buffer restore ($8E5F, $8E20) writes the next picture into a block after the strip copy while the tile keeps the current one until the next copy; at boss 1 the wait falls between the game's erase and redraw. One grid tile stayed on the ULA once (the 33-tile pool full). `cabal-gameover.rzx` 12,480 frames, 1,403 waits: no failure, every texel agreed. Negative control (blank lookups): 3,793 failures in 1,600 frames. Unit: 34 changed sites refused. ROM paths: four ROM 1 reads by the top-band helicopter's XOR loop off the top of the screen are recorded as known (`rom_paths_known`: its writes are discarded on both machines).

JNext pace (penalty all / quiet / busy / worst window, lockstep): street +0.07 / +0.50 / +0.19 / +0.50% over 60 updates, +0.01% over 140 and +0.03% over 80 with input seeds 2 and 3 (each to the first update R changes); boss 1 +1.23 / +2.66 / +0.57 / +13.14% over 300 (before its windows +18.8%); bosses 2-5 +0.00, +0.41, +0.01, +0.24% over 300. Longest interrupt gap 182.3 ms as the original, except boss 1: 182.3 against 162.1 ms, once (update 57); the original reaches 182.3 in the other scenes. Flicker, 300 frames: street nothing but one figure missing for one frame; boss 1 no out-of-step frame, 49 one-frame vanishings: the helicopter's bombs, which the original also shows on one frame in three (XOR draw and erase either side of the update's HALTs; `r6/flicker-boss1k`). Soak from the retail start, 15 minutes with continues: no freeze, loop or crash, 1,611 against 1,564 distinct pictures, no sprite on the title or the table.

Recordings: the archive covers the title, every level, all five bosses, the ending and the high-score entry, never the last life. `cabal-gameover.rzx` (12,480 frames, machine-played) adds the last life, CONTINUE, the high-score entry and a second game; frames 600-3599 are OverSpec's attract reel (`previews/780.*`, ZXDB 780).

Open items: boss 1's worst window (u101-120, +13.14%) has bombs on every update. R: the interrupt routine ($9A15) sets R to $FF; $95B0 reads R bit 0 for a new soldier's side, the parity of the M1s since the interrupt, which the pace windows move by design (card patch.preserve-r, its exception): the build meets the same soldiers from other sides after a while; the verifier checks the hooks under the recorded R.

## Trainers and stock diagnostic

| Choice | Evidence |
|---|---|
| Infinite lives | OR A at $7CFC and at five bank-7 donors ($F0F1, $F41E, $F6D0, $F9EC, $FCD1; each boss copies its own decrement at level start); lives held in 5/5 bosses (the archive's cheat fell from 9 to 4 in boss 3). |
| Bullet immunity | $8806 JR past the bullet-hit path ($881F). |
| Infinite grenades | $9DD5 DEC (HL) -> NOP in the grenade count. |
| Hold to throw grenades | $A88D jumps to $A898 past the Space key's edge latch (key, slot and stock checks kept). |
| Picked-up weapons last (new) | $A08B DEC A -> NOP: a pickup's 200 shots no longer count down; the weapon lasts until a life is lost ($7CF6). Played in the street and boss 3 (`r6/weapon_cheat.py`). |

Byte guards match both starting snapshots. All 16 combinations of the first four played in the street and boss 3 (counters, grenade allocations and bullet hits asserted); lives held in 5/5 bosses. The final NXC rebuilds all 32 selections byte for byte.

Dropped: nine 48K entries (another executable) and three 128K entries with no effect ($7DCB, $9E47, $C1FD). Corrected list: `reference-local/cabal/cabal_checked.pok`.

Stock NEX 62128357: resumes at $DEA4 in both boot models (tail $6500-$654F).

## Version 1.1. Enhanced colours

The owner approved the painting on 2026-11-30 ("Cabal is fine"): `Cabal_PAINTING_SPRITES.png` and its layout (reference files), read back unchanged into `docs/profiles/cabal_enhanced_colours.json` (5,627 graphics bytes). Enhanced colours is a colour set, a menu line that starts off; the default stays 1.0 byte for byte. Only banks 10 (the setup) and 12-17 differ: the same hooks assembled with ENHANCED (`asm/cabal_enhanced.asm`, `docs/profiles/cabal_enhanced.json`; the same entry points) and the painted pages from `nexclash/cabal_paint.py`.

- Strip figures: a colour plane (page 25 at slot 2, 4 bytes per strip byte) holds each covered pixel's pen, resolved at the draw: a frame's pen table (pages 35, 29: four new-pen bytes a source pair, zero where it covers nothing; `E_KEEP` keeps the rest) for the 32 painted frames; the hull's AND its table; a firing port's XOR its pen where the XOR sets a bit, black where it clears; another frame, and the vehicle flash, the kind's page-33 lookup. Every cover clear clears the plane, so the grid copies 8 plane bytes a row (no kind plane). Sixteen street colours in 15 pens: palettes 1 and 12 share one pen (master 63, a water soldier's shade, and 176, the lorry's ochre); a tile the lorry drew in shows palette 12.
- Direct figures: painted patterns in page 34; the helicopters' (pages 34, 27) go in on first use when the live graphic's byte sum is the build's. The player: painted poses in bank 13, palette 0. Palettes 0-12 from the setup.
- Bosses 3-5: painted tiles (19, 24, 36 patterns; pages 27, 31), palettes 9-11. Boss 5's last four sit in patterns 35-38; the grid stops at 29 tiles while they are loaded. A shot or explosion XOR no longer hides a painted tile (its sprite covers what the XOR changes).
- The aiming cross is painted in every pixel (gold, orange, blue, black): it no longer cycles. The cycle still drives pen 2 of palette 2, which no painted pixel uses.
- Recolour: `python nexclash.py recolour BUILD.nex PAINTED.png` on the Enhanced build (`--replace` on the 1.0 build); `python -m nexclash.cabal_paint sheet RETAIL.z80 -o DIR [--colours MAP]` writes the sheet. It reproduces the delivered PNG to the pixel (painted and unpainted) and its layout except the painter's three note fields; the unchanged painting reads back as the Enhanced build byte for byte, and recolour turns 1.0 and Enhanced into each other.

Results (`selftest.py --game cabal --verify`, both sets on each recording, 2026-11-30): no failure. Enhanced (build dcf1e37a): `cabal.rzx` 84,718 frames, 21,427 waits, 268,003 grid, 94,708 direct and 27,197 boss tile slots, 20,819 player poses, the setup's palettes and 1,339 sampled waits' palettes compared; 11,159 grid tiles in palette 12, no texel showing the shared pen's other colour; texels against the ULA bit: 432 of 2,593,326 disagree, the same as 1.0 (restores after the copy); `cabal-gameover.rzx` 12,480 frames, 1,403 waits. 1.0 (d4740a39) as before, with the new pose and palette checks. Negative controls, 1,600 frames: blank colour lookups (1.0) 3,793 failures; Enhanced: blank pen tables 3,791, the 1.0 direct-figure patterns 530, the 1.0 player poses 231, no palettes 124. Unit: the map refused with an unknown key, other graphics bytes, transparent paint, an index off the palette, paint on a hole or on the vehicle flash, 18 street colours; 31,488 table pixels hold a pen exactly where the draw covers; recolour refuses a damaged hook site. ROM paths: $39C5, another byte the top-band helicopter's XOR loop reads off the top of the screen, holds Enhanced hook code (known).

JNext, Enhanced against the plain build, lockstep: street -0.03% over 200 updates (seeds 2, 3: -0.03% over 140, +0.45% over 360, worst 20 updates +5.33%), boss 1 +1.23% (worst +13.14%, as 1.0), bosses 2-5 +0.08, -0.00, +0.01, -0.08% over 300; interrupt gaps as 1.0; the default re-measured at its published figures. Flicker, 300 frames, one-frame vanishings Enhanced / 1.0: street 1 / 1, bosses 1-5 46 / 49 (the bombs), 22 / 64, 10 / 14, 8 / 4, 10 / 20; boss 2 one out-of-step frame (a bullet a frame before the ULA). Soak, retail start, 15 minutes: no freeze, loop or crash.

## Release and hardware checklist

1.0: published, checked by the owner in OverSpec. 1.1 test copy (`nxc-test/Cabal 1.1 test`): the toolkit's NXC with Enhanced colours a menu line that starts off, five trainers off by default, the tape's loading picture while patching; all 64 selections (two colour sets x 32 trainer selections) rebuilt byte for byte. On hardware, with Enhanced on: every figure in the painting's colours (no colour outside a figure, black lines kept); the lorry passing the water soldiers in level 2; shots and explosions over each boss (no blink); boss 5 with many soldiers on screen (its last four tiles share patterns with the grid); the aiming cross (painted, no colour cycle); the CONTINUE box, the high-score table and level changes (no figure left); each trainer; then Enhanced off, as 1.0.

## Lessons

- [none: the 2026-12-29 repair: docs/kb/lessons/same-length-call-keeps-rom-hooks.json]
- [local: Cabal Enhanced] Resolve each covered pixel's pen when its figure is drawn, in a colour plane that is zero wherever the cover is: the grid then copies pens out, no kind plane, and the hull's AND and the ports' XOR fit the same pens; following the ULA bit at the grid would have needed 20 codes for 15 pens.
- [local: Cabal Enhanced] Sixteen street colours in 15 pens: a second palette that differs in one pen, chosen per tile by a flag the lorry's plot sets, gives the lorry's ochre the pen of a water soldier's rare shade; the verifier counts the texels that show the other colour.
- [local: Cabal boss tiles] Painted tiles blinked to the Spectrum colours for a frame whenever a shot crossed them (hide on any write): a shot or explosion sprite covers what its XOR changes, so the XOR no longer hides them (boss 5: 10 one-frame vanishings in 300 frames, 1.0 20, the first Enhanced build 60).
- [local: Cabal hooks] A routine reached through fig_call must keep every register: plane_stamp chained after stamp33 changed the game's registers at $B40A, and heli_paint lost IX (the object), which wrote a stray sprite; the boss cuts' sandbox found both.
- [local: Cabal verifier] Run the build's setup in the sandbox, with palette writes modelled: the palettes and the first pattern uploads are then checked, and negative controls can break them.
- [local: Cabal recolour] An Enhanced set with its own hook code can still recolour: rebuild the private banks (and the setup in bank 10) from the build's own game banks, whose graphics the sites never touch; 1.0 and Enhanced then turn into each other byte for byte.
- [local: Cabal boss overlays] Match both the live CALL and its target. A single address in bank 2 executes several unrelated boss instructions.
- [local: boss source] Change all five bank-7 lives donors. A POKE at the live destination is overwritten when the level loads.
- [local: boss compositing] Carry the firing ports and explosions through hull coverage with XOR parity, the parity moving with the strip on each copy and restore.
- [local: truck art] Trace the donor as well as the final store and run the plot on opposite backgrounds: all six raw truck images erase their full rectangle.
- [local: Cabal player publication] Check the CPU PC and SP in a failing frame: a correct atlas can cover rows before the SP-driven loop has drawn them.
- [local: Cabal raw boss parts] Check the pristine backing as well as two solid fills: matching the stored bit on every draw can still leave the palette undetermined.
- [local: Cabal boss tiles] When the approved colours are the cell's own ink, carry only the black texels and let set bits show the ULA: one pattern per tile, nothing rebuilt per position or attribute.
- [card patch.pixel-ownership §Use / do not use] A tile that equals the ULA picture can be hidden whenever anything writes into it after publication: 79% of the boss tiles stayed visible over 84,718 frames, no wrong or stale texel.
- [local: Cabal verifier] SkoolKit's simulator drops writes below $4000: a sandbox mapping RAM into slot 0 needs a copy without that guard.
- [local: Cabal pace] Interrupts are accepted only in the $A145 wait, so the longest gap moves with the phase (263.4 ms in round 3, 182.3 ms now, as the original).
- [local: Cabal strip figures] A cover plane beside a strip the game restores every update (claim at each plot, release at the foreground copies, tiles at the copy, cleared as read) gave exact strip sprites, at most 33 tiles.
- [local: Cabal time] The game's own bulk copies and plots at 28 MHz inside pace windows of their original time left room for every new hook (street -0.05%; without windows about 9 ms an update).
- [local: Cabal interrupts] A hook that maps a private page into slot 0 or 1 must keep interrupts off until the ROM is back: the first soak crashed on an interrupt inside a screen clear with page 32 in slot 0 (the sandbox cannot see it).
- [local: Cabal cursor] The cursor's attribute colour is game state ($8BCF compares a cell with $05): keep it readable through a shadow when it is no longer painted.
- [local: Cabal message boxes] The game saves rows 8-15's attributes into the strip buffer before each message box: the hook point for hiding every sprite.
- [local: Cabal verifier] A write to port $303B moves the sprite NR $35-$39 address: write NR $34 after the pattern upload.
- [kb lesson.pace-repay-places: a scene with no window repays nothing] Boss 1 has no strip copy, so the debt had nowhere to go (+18.8%); windows on its own long routines brought it to +1.23%.
- [local: Cabal pace] Measure each window's target on the original in JNext (`r6/routine_times.py`): counts from the listing were up to 15% off.
- [local: Cabal XOR] A repair copy for a ULA overlap is dead weight once both figures are sprites in order: dropping it took boss 1 from +3.70% to +2.36%.
- [card patch.preserve-r §Use / do not use] Check the interrupt routine for LD R,A: Cabal's sets R to $FF every interrupt, so R at $95B0 counts M1s since the interrupt and no per-hook constant can restore it once hooks change time.
- [kb lesson.flicker-vanish-check-original] The flicker check's vanished figures are read from the build's sprites only: boss 1's 49 were bombs the original also shows on one frame in three.
- [local: Cabal verifier] A window that traps a game RET by patching it must have the verifier skip the bytes it puts back ($8E60).
- [local: Cabal verifier] A negative control blanking all of page 33 crashed once code moved there: blank only what it stands for.

## Lesson use

- [none: card patch.iff-safe-read only, 2026-12-29]

## Technique use

- patch.iff-safe-read: used 2026-12-29: both hooks that hold interrupts off CALL one double read after the hooks (`iff_di`). The CALL is as long as the LD A,I / DI it replaced, so no hook moved. The unchanged 1.1 build also fails rom_paths since the stricter check of 2026-12-23: `rom_paths_known` named 5 of the ROM bytes the helicopter's loop reads, and now names the hooks' whole place, with the proof.
- patch.runtime-colour-map: used: 1.1's pen tables per frame and the colour plane (each pen resolved at the draw), painted patterns for the helicopters at first use.
- patch.pixel-ownership: used: round 6's strip cover plane (owner and kind per byte, cleared by the foreground copies).
- patch.pace-limiter: used: round 6 runs the game's copies and plots, and boss 1's long routines, at 28 MHz in windows of their JNext-measured time.
- patch.preserve-r: corrected: an interrupt routine that reloads R rules out exact R once hooks change time; Cabal takes the exception.
- patch.attribute-shadow: helped: the cursor's colour kept readable for $8BCF without painting the scenery.

- detect.pacing-structure: used for the street wait and interrupt sample.
- patch.xor-overlay-keep-ula: used for the firing ports, shots and explosions: the XOR results stay on the ULA under their sprites.
- patch.pixel-ownership: used for the boss tiles in its hide-on-write form (round 5).

## Friction

- retries: [local: Cabal 1.1] Page 32 had 164 bytes free: the Enhanced variant moved its variables into the kind plane's space and put the lookup and firing-port walks in page 33.
- environment: [local: OverSpec copy] The binary alone stops with "Could not initialize skins": a private copy needs assets/ and themes/ beside it.
- reuse: [local: Cabal inputs] Native frame maps located the third boss before instruction-level tracing.
- retries: [local: live code] The startup image held RET across the boss block: bookmarks supplied the installed code.
- environment: [local: archive] The TOSEC archive is in the OverSpec testing tree; the Super Collection snapshot differs.
- hand-rolled: [local: Cabal verifier] The sandbox runner follows Green Beret's HookRunner (verification harnesses stay per engine).
- environment: [local: OverSpec captures] UI script timings need slack on a loaded machine, a reused data folder skips the nxc menu, and SDL_VIDEODRIVER=offscreen keeps windows off the owner's screen.
- scratch: [local: round 6] Work scripts in the pilot folder r6/.

## Stage log

2026-11-28. Stages 0 and 1: intake, display feasibility open.

2026-11-28. Round 2, stage 1: submarine replay, truck donor; blocked on the truck/scenery boundary.

2026-11-28. Round 3, stage 2: the player diagnostic (failed its gate).

2026-11-29. Round 5, stage 2. Built the approved boss silhouettes as native tiles, fixed the player's retirement and order, moved the hook bodies into private pages, and proved the tiles on the host over the whole recording and natively on the boss encounters and in JNext. The other figures and the release gate remain.

2026-11-30. Round 6, stages 2-3. Every other moving figure as sprites (strip cover plane, direct figures, the cursor colour shadow), the game's bulk copies in pace windows, a game-over recording and attract reel, a new trainer, the verifier and record, the test copy; published as 1.0.

2026-11-30. Version 1.1, stages 2-3. Enhanced colours from the owner's approved painting: colour plane and pen tables, painted patterns, tiles and palettes, recolour and the sheet exporter; both sets verified and stamped; pace, flicker and soak in JNext; the 1.1 test copy.
