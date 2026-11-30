# Cabal (1988, Ocean, 128K)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `patch.xor-overlay-keep-ula`, `patch.attribute-shadow`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/cabal.json)

## Next session

Round 6 built Cabal 1.0 to a test copy: every moving figure is a hardware sprite. The test copy is in the owner's folder (`nxc-test/Cabal 1.0 test`). The figure colours are a proposal (`nxc-test/Cabal colours`, "Round 6. Colours" below) and wait for the owner's answer. A changed colour is one entry in `COLOURS` in nexclash/cabal.py: rebuild, re-verify (`selftest.py --game cabal --verify --stamp`), views, new test copy. Then the owner plays the test copy; the hardware checklist is below. Bosses 3, 4 and 5 keep the approved rule (set bits in the cell's ink); ask whether the owner wants own colours there too.

Work folder scripts (round 6): `r6/round6_build.py` (retail and seven bookmarks, both boot checks), `r6/verify_run.py RZX` (the repository verifier on one recording), `r6/native_check6.py` (the same with picture dumps for the colour sheet), `r6/sheet.py` (the colour proposal), `r6/menu6.py` (the NXC and all 32 trainer selections), `r6/boot_shots.py` (JNext pictures from the retail start), `r6/weapon_cheat.py` (the new trainer in play), `r6/record_gameover.py` (the game-over recording), `r6/routine_times.py` (a routine's original time in JNext, for window targets), `r6/nxc_check.py` (an NXC's 32 selections), `r6/overspec_ui.sh` (OverSpec pictures from the nxc menu).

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

Native replay: 84,718 frames, 6,495 distinct instruction addresses, no port desync. The interrupt routine ($9A12) sets R to $FF. Each update waits at $A145 (called from $821B; EI/HALT at $A16F/$A170); the strip copy runs under DI. The boss levels present the strip from $B22E and $B2B5 (1,920 bytes from $E501, x 8-247, y 56-119) and restore 32 x 40 rectangles from backing RAM. Street: median update 286,345 T (243,487 to 391,507), median slack at the wait 51,292 T.

## Feasibility

1. A mirror of the strip misses the direct figures (9,580 of 25,765 covered samples already held the drawn value), and the game reads the cursor's attributes back ($8F25): keep the original bitmap and attribute reads.
2. A front sprite with the original XOR writes under it hides their results (boss 2: 1,024 pixels in 406 stores): carry the XOR parity (round 2).
3. Bosses 3-5 copy opaque images with no mask (the truck: all 292,944 stores matched the retail image): the owner's silhouettes decide the shape (round 5).

### Round 2. Boss 2 and the raw bosses

The submarine is an AND stamp ($B40A); its two firing ports are XOR draws of 3-byte frames at x+8 and x+48 ($B417/$B427 switch the mode); explosions ($A720) XOR on the screen. A host model with XOR parity per covered pixel matched all 1,269,060 strip writes and 1,761,352 screen writes over 2,490 frames. Bosses 3-5 take 768-byte art blocks from bank 7 $E000 + 768 x (level - 1) ($B155, $B170); the truck plotter $B434 erases its whole 24 x 34 rectangle. Round 3's player diagnostic failed its gate (interrupt gap, sprite left on the title); round 5 replaced it.

### Round 5. Boss silhouettes and the player

Owner decision 2026-11-29: the 17 raw boss images (boss 3 truck poses, boss 4 guns, boss 5 parts) become sprites cut to `reference-local/cabal/boss-silhouettes.json` (refused when its art differs from the bank-7 donors). Inside the silhouette a tile is opaque black on clear art bits and transparent on set bits, so set bits show the cell's own ink; outside it the ULA keeps the original overwrite. 19, 24 and 31 distinct tiles per level, uploaded on the first publish. Rules (page 30): raw draws since the strip restore form the pending list, published after the strip copy; a tile hides when a later rectangle, the cursor, a shot or explosion XOR or a 32 x 40 restore touches it, and at a rebuild or screen clear; a hidden tile shows the original picture. Host model over 84,718 frames: at most 40 tiles, 79% of tile-waits visible, no visible black texel over a set ULA bit, no stale tile.

The player sprite is shown after the native draw and hidden at both screen clears ($9C9B, $9CBB), the $82E9 rebuild and every restore of the player's rectangle. The alt ROM holds entries only ($386E up to $3D00: the game prints with the ROM font); the bodies live in pages 28, 30, 32 and 33. Round 5's sandbox became `nexclash/cabal_verify.py`. Round 5 build: street +0.07%, boss 3 +0.82%, boss 5 +0.33% pace; superseded by round 6.

### Round 6. Every other moving figure

Inventory (84,718 frames): the street draws into the strip buffer ($E500-$ECFF, rows 56-119) with three masked SP plotters: far soldiers $90AB (3 x 16, 79,449 draws), near soldiers $913F (4 x 24, 44,653), vehicles $9429 (5 x 24, 4,194: the tank, the level's vehicle). $7F10 composes each picture: restore ($9899), plots, foreground copies ($8B15, opaque from the clean background $F600). Boss 2's submarine is an AND stamp at $B40A. Drawn on the ULA after the strip copy: the cursor ($8FDD, attributes at $8F73), the pickup ($83FC, AND 24 x 16), twelve projectiles ($87AA, XOR), three explosions ($A735, XOR), the top-band helicopter ($9282, XOR) and boss 1's helicopter ($B393, level 1 overlay); erased by buffer copies ($8DFF, $8E0F, $8E20, $8E5F, $8DB1, $B3C6) or a second XOR. Peak per update: 20 soldiers, 2 vehicles, 30 projectile XORs, 3 explosions, 33 strip tiles.

Strip figures (page 32): a cover plane mirrors the strip; each masked plot claims its covered bits with its kind, a foreground copy releases its rectangle, the boss 2 stamp claims the hull and port bits. At the strip copy each 16 x 16 tile with cover becomes a sprite: covered set bits in the kind's colour, covered clear bits black, the rest transparent over the identical ULA bitmap; the cover is cleared as it is read.

Direct figures: a draw shows its graphic's patterns at its position, a matching XOR cancels it, a restore, strip copy or screen clear hides what it meets. Patterns made at build time (39-89, bank 17); the helicopters' on first use (90-105). Order: player, boss and strip tiles, boss 1, top-band helicopter, cursor, pickup, explosions, shots. Clip window columns 1-30 (0 and 31 are ink on ink paper). The cursor: $8F73 saves the attributes but does not paint them; the sprite takes the colour, and $8BCF (which met the cursor's own cyan in 35 of 130 reads) reads it through `cur_read`. The message boxes ($7C34 level start, $7E4E CONTINUE, $812D) hide every sprite. The player streams its pose into patterns 0-5.

Time: the strip copy, strip restore, foreground copies and masked plots run at 28 MHz in pace windows (`hlib_pace`, LEAN) of their original time and repay the other hooks' debt. Boss 1 has no strip copy, so its own long routines got windows: helicopter draw ($B377, 12,840 T) and restore ($B3C6, 5,150 T), the player's draw (6,970 T), the 32 x 40 restore ($8E20, 5,600-6,300 T), plain shot and explosion XORs (1,260-4,720 T), each measured in JNext (`r6/routine_times.py`). A plain XOR skips round 5's player repair (the shot sprite covers what its XOR changed). Hooks keep interrupts off while a private page is mapped (the first soak crashed on that). Page 32: 4,064 bytes of code; decode, pattern maker, tile writer, object hiding and the boss 2 stamp run from page 33 ($1200).

### Round 6. Colours (proposal, waiting for the owner)

The figures take each cell's ink and paper in the original. Proposal (`nxc-test/Cabal colours`: original and proposed pictures, every kind on the game's grounds, README): soldiers bright red, tank bright green, level vehicle bright cyan, submarine hull black and guns bright yellow, pickups bright cyan, bullets bright white, thrown grenades bright yellow, explosions orange (7,3,0), helicopters bright magenta; the cursor keeps the game's cycle; bosses 3-5 keep the approved silhouettes. `COLOURS` in nexclash/cabal.py.

### Round 6. Checks

The repository verifier (`nexclash/cabal_verify.py`): at every hooked site the original code and the hooks run from the replay's state to the same continuation (registers but R, game memory, the original's writes); a model of the game's draws gives every sprite slot's position, palette and patterns at every wait; every 16th wait each visible texel of a masked kind is compared with the ULA bit under it. Negative control: blank colour lookups.

Results (`selftest.py --game cabal --verify`, build d4740a39): `cabal.rzx` 84,718 frames, 21,427 waits, 19,088 strip copies, 268,003 grid and 94,708 direct slots compared, 63,439 cursor colour writes kept in the shadow: no failure. Texels against the ULA bit under them: player 734,343, strip 1,343,874, cursor 282,990, pickups 50,010, helicopters 38,102, boss tiles 104,251; 432 disagreed, at 12 of the 1,339 sampled waits (`r6/ula_texels.py`, `r6/ula_dump.py`): in the street a buffer restore (the cursor's erase $8E5F, the 32 x 40 restore $8E20) writes the next picture's bytes into a 16 x 16 block after the strip copy while the strip tile keeps the current picture until the next copy (20 updates at frame 56,560, where the game holds the picture); at boss 1 the wait falls between the game's erase and redraw of the player or the helicopter. One grid tile stayed on the ULA once (the 33-tile pool full). `cabal-gameover.rzx` 12,480 frames, 1,403 waits: no failure, every texel agreed. Negative control (blank lookups): 3,793 failures in 1,600 frames. Unit: 34 changed sites refused. ROM paths: four ROM 1 reads by the top-band helicopter's XOR loop off the top of the screen are recorded as known (`rom_paths_known`: its writes are discarded on both machines).

JNext pace (penalty all / quiet / busy / worst window, lockstep): street +0.07 / +0.50 / +0.19 / +0.50% over 60 updates, +0.01% over 140 and +0.03% over 80 with input seeds 2 and 3 (each to the first update R changes); boss 1 +1.23 / +2.66 / +0.57 / +13.14% over 300 (before its windows +18.8%); bosses 2-5 +0.00, +0.41, +0.01, +0.24% over 300. Longest interrupt gap 182.3 ms as the original, except boss 1: 182.3 against 162.1 ms, once (update 57); the original reaches 182.3 in the other scenes. Flicker, 300 frames: street nothing but one figure missing for one frame; boss 1 no out-of-step frame, 49 one-frame vanishings: the helicopter's bombs, which the original also shows on one frame in three (XOR draw and erase either side of the update's HALTs; `r6/flicker-boss1k`). Soak from the retail start, 15 minutes with continues: no freeze, loop or crash, 1,611 against 1,564 distinct pictures, no sprite on the title or the table.

Recordings: the archive covers the title, every level, all five bosses, the ending and the high-score entry, never the last life. `cabal-gameover.rzx` (12,480 frames, machine-played) adds the last life, CONTINUE, the high-score entry and a second game; frames 600-3599 are OverSpec's attract reel (`previews/780.*`, ZXDB 780).

Open items from round 5:
- Boss pace in the first 20 updates: boss 3's u1-20 (+5.88%) is the first upload of its tiles, once per boss. Boss 1's worst window (u101-120, +13.14%) has bombs on every update: 10 of 300 updates take 4 frames against 3, two 11 against 10, none the other way.
- The object over the player ($83D9) is the pickup, now a sprite above the player.
- R: explained (card patch.preserve-r, its exception). The interrupt routine ($9A15) sets R to $FF. Readers in the recordings: $95B0 bit 0 (a new soldier's side; 2,183 and 129 reads), the seeds at $7771-$7781 (once at the start), the beeper loops $A1E6-$A256 (`LD A,R; RET M`: end at the next interrupt). Hooks never write R, so bit 7 is as the original; bit 0 is the parity of the M1s since the interrupt, which the pace windows move by design, so no per-hook constant restores it. The build meets the same soldiers from other sides after a while (lockstep 69-150 street updates, all 300 at every boss). The verifier checks the hooks under the recorded R; the soaks check natural play.

## Trainers and stock diagnostic

| Choice | Evidence |
|---|---|
| Infinite lives | The archive addresses the street and the first boss. At startup the boss address contains RET. Every boss installs a different decrement. The repaired trainer uses OR A at $7CFC and five bank-7 source addresses, preserving the zero test on remaining lives. Full replay with the six edits reached 84,718 frames. Bank-7 $F0F1, $F41E, $F6D0, $F9EC and $FCD1 appeared live at $B2C0, $B2ED, $B29F, $B2BB and $B2A0 respectively. The uncorrected archive cheat fell from 9 to 4 lives in boss 3. |
| Bullet immunity | $8806 changes the conditional branch to JR, bypassing the bullet-hit path. In the controlled street and boss-3 runs it suppressed the hit at $881F. Scope is this damage path. |
| Infinite grenades | $9DD5 replaces DEC (HL) with NOP in the two-digit grenade decrement. Throws still allocated a live grenade. |
| Hold to throw grenades | Derived from the original Space-key edge latch. At $A88D jump to $A898, retaining the key check, available slots and inventory check. In boss 3 a single hold launched 1 normally, 10 with repeat, or 18 with repeat and unlimited grenades. Publication history is unknown. |
| Picked-up weapons last (new, 2026-11-30) | A pickup sets the weapon ($A079) and 200 shots kept as the operand of LD A,n at $A089; $A08B DEC A counts them down and the weapon returns to the standard gun. $A08B DEC A becomes NOP: the weapon lasts until a life is lost ($7CF6 resets it). Not in either archive POK. In play (`r6/weapon_cheat.py`, fire held for about 105 updates with 3 shots left): boss 3 kept weapon 1 for 94 shots and weapon 2 for 28 (off: back to the standard gun after 3); in the street the counter stayed at 3 until the player lost a life (off: it ran out). |

Byte guards match both starting snapshots. All 16 combinations of the first four played in the street and boss 3 (counters, grenade allocations and bullet hits asserted); lives held in 5/5 bosses. The final NXC rebuilds all 32 selections byte for byte.

Dropped: nine 48K entries (another executable) and three 128K entries with no effect ($7DCB is inside an instruction, $9E47 is the demo's aiming, $C1FD unexplained; six stock-play comparisons ended at the control's counts). Corrected list: `reference-local/cabal/cabal_checked.pok`.

Stock NEX 6212835796da3900bab3d6c4b74f4ff5: resumes at $DEA4 in both boot models (tail $6500-$654F), automap off.

## Release and hardware checklist

Cabal 1.0 test copy: the toolkit's NXC (every moving figure a sprite, five trainers off by default, the tape's loading picture while patching), all 32 trainer selections rebuilt byte for byte. On hardware check: the soldiers behind walls and barrels (no colour outside them), the tank and the level's vehicle, a pickup falling onto the player, the cursor over scenery (no coloured square around it), shots and explosions over soldiers and the player, the helicopter across the top band, boss 1 to boss 5 (boss 4's blue cells), the CONTINUE box and the high-score table (no figure left on them), level changes, the title's options (1-PLAYER, SINCLAIR, REDEFINE, HI TABLE, DEMO), sound, and each trainer.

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
- [local: Cabal strip figures] A cover plane beside a strip the game restores every update (claim at each masked plot, release at the foreground copies, tiles at the copy, cleared as read) gave exact strip sprites with at most 33 tiles over 84,718 frames; the kind per byte is the last writer's.
- [local: Cabal time] The game's own bulk copies (strip copy, 2 KB restore, foreground copies, masked plots) run at 28 MHz inside pace windows of their original time left room for every new hook: street pace -0.05% where the same hooks without windows cost about 9 ms an update in the sandbox.
- [local: Cabal interrupts] A hook that maps a private page into slot 0 or 1 must keep interrupts off until it maps the ROM back: the first retail soak crashed when the game's interrupt arrived inside a screen clear (interrupts on there) with page 32 in slot 0; the recordings' sandbox cannot see it (no interrupts inside a hook).
- [local: Cabal cursor] The cursor's attribute colour is game state: $8BCF compares a cell with $05 and met the cursor's cyan 35 times. Keep the value readable (a shadow read) when the colour is no longer painted.
- [local: Cabal message boxes] The game saves the attributes of rows 8-15 into the strip buffer before each message box over the play area (level start, CONTINUE): the hook point for hiding every sprite, since the strip buffer no longer holds the picture.
- [local: Cabal verifier] hooklib.NextModel lets a write to port $303B move the sprite that NR $35-$39 address; write NR $34 after the pattern upload (the player's repair did it before and showed in slot 60 of the model).
- [local: Cabal colours] Use real recorded moments for the colour proposal: the checker dumps the ULA and the sprite state at chosen waits and the sheet composes both.
- [kb lesson.pace-repay-places: a scene with no window repays nothing] Debt needs a window in every scene: boss 1 has no strip copy, so the other hooks' debt had nowhere to go (+18.8%). Windows on the boss's own long routines (helicopter draw and restore, player draw, the 32 x 40 restore, plain XORs) brought it to +1.23%.
- [local: Cabal pace] Measure each window's target on the original in JNext (`r6/routine_times.py`: cycles from a routine's entry to its RET): counts from the listing were up to 15% off (player 561 sixteenths of a line counted, 489 measured).
- [local: Cabal XOR] A repair copy added for a ULA overlap (round 5: the player under an XOR) is dead weight once both figures are sprites in the right order; dropping it for plain XORs took boss 1 from +3.70% to +2.36%.
- [card patch.preserve-r §Use / do not use] Check the interrupt routine for LD R,A: Cabal's sets R to $FF every interrupt, so R at $95B0 counts M1s since the interrupt and no per-hook constant can restore it once hooks change time.
- [kb lesson.flicker-vanish-check-original] The flicker check's vanished figures are read from the build's sprites only: boss 1's 49 were bombs the original also shows on one frame in three.
- [local: Cabal verifier] A window that traps a game RET by patching it must have the verifier skip the site bytes it puts back (the memory comparison otherwise flags the hook's own byte at $8E60).
- [local: Cabal verifier] The negative control blanked all of page 33 and crashed the first stamp run once code moved there: blank only what it stands for (the lookups below $0E00; 3,793 failures in 1,600 frames).

## Technique use

- patch.pixel-ownership: used: round 6's strip cover plane (owner and kind per byte, cleared by the foreground copies).
- patch.pace-limiter: used: round 6 runs the game's copies and plots, and boss 1's long routines, at 28 MHz in windows of their JNext-measured time.
- patch.preserve-r: corrected: an interrupt routine that reloads R rules out exact R once hooks change time; Cabal takes the exception.
- patch.attribute-shadow: helped: the cursor's colour kept readable for $8BCF without painting the scenery.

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
- environment: [local: OverSpec captures] UI script timings need slack when other jobs load the machine, and a reused data folder skips the nxc menu. Captures showed windows over the owner's screen: use SDL_VIDEODRIVER=offscreen.
- reuse: [local: round 6] The round 5 sandbox (native_check.py) became the repository verifier with an independent draw model; the boss tiles' tile model was not needed again.
- retries: [local: round 6] The page-32 code outgrew its 3.5 KB three times; tables moved to page 33 and the variables packed above the code.
- scratch: [local: round 6] Work scripts in the pilot folder r6/ (moments, inventory, sheet, menu6, boot_shots, record_gameover, weapon_cheat, routine_times, segments, r_readers, overspec_ui.sh).

## Stage log

2026-11-28. Stages 0 and 1: intake, display feasibility open.

2026-11-28. Round 2, stage 1: submarine replay, truck donor; blocked on the truck/scenery boundary.

2026-11-28. Round 3, stage 2: the player diagnostic (failed its gate).

2026-11-29. Round 5, stage 2. Built the approved boss silhouettes as native tiles, fixed the player's retirement and order, moved the hook bodies into private pages, and proved the tiles on the host over the whole recording and natively on the boss encounters and in JNext. The other figures and the release gate remain.

2026-11-30. Round 6, stages 2-3. Every other moving figure as sprites (strip cover plane, direct figures, the cursor colour shadow), the game's bulk copies in pace windows, a game-over recording and attract reel, a new trainer, the colour proposal, the repository verifier and record, the test copy. The colours wait for the owner.
