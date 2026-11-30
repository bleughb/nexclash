# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 2 (build), BRIEF-5 steps 1-3 done: the late update fixed, all 11 levels with the fix (NXC 0.95test)   State: every level plays with the fix; owner test copy is the NXC 0.95test; record without a rebuild recipe (no engines.py line, no stamp yet)
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX target, turrican_2_start.z80, 13 RZX)    Branch: add-turrican-2    Commit: b8dbcb1c + uncommitted: nexclash/turrican_2.py, nexclash/turrican_2_verify.py, asm/turrican_2_hooks.asm, docs/profiles/turrican_2.json, docs/records/turrican_2.json, patch.pace-limiter.md, five docs/kb/lessons, this file, views
Checks: "Round 5" below
Pending user answers: none (the owner's test of the NXC 0.95test on the Next is the next input)
Start with: BRIEF-5 step 4: the cheat with the fix off (the start holds only the main block), the record's rebuild and verify recipes, the engines.py line, `selftest.py --game turrican_2 --verify --stamp`, soak, OverSpec, the release NXC 1.0
Read: this file's "Round 5" and "## Open"; asm/turrican_2_hooks.asm head comment, halt_hook, copier_hook, pattern, cop_time; nexclash/turrican_2.py level_pokes, package; nexclash/turrican_2_verify.py compare2, rzx_check, unit2
Open: "## Open" below

Evidence and probes: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (tmp/r3 to tmp/r5). Owner's folder: `/home/jon/nxc-test/Turrican II 1.0 test/`.

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The original release, the patch target, the recordings' tape. A 50-byte loader at 49152, then 12 headerless blocks: flag 1 the main block (15,414 bytes: title, ending, name entry), flags 2 to 12 the levels 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1, 4.2, 5.1, 5.2. The ending reloads flag 1. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape (`tur2di` loader). Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats" below). |
| ...[128K][end].z80 | 962e1684be13136d308b2ecd95351144 | The end of the game, not a start. |
| ...[128K].slt | eb8d437210c865c7e6d9ba1e78ebff73 | Not used. |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | the record | 13 recordings, 186,538 frames, 128K, no desync. |
| turrican_2_start.z80 | 52d99942c924d1c88a61dd08037bee6e | The build's start: tap2sna's 128K `LOAD ""` of the TZX to the main block's unpacker (PC 0x5DC0; `make_start`). |

Neither tape holds a SCREEN$ block: the loader clears the screen and the title is drawn by the game. There is no loading picture for build_screen.

## Tape and packaging

Every block loads with ROM LD-BYTES to 0x5DC0 (DE 0xBFFF) through a stub at 0x4001 (the wanted flag at 0x4000), copies its 129-byte unpacker to 0x4000, which unpacks it, restores the 30 state bytes, sets the time to 600 and jumps to its start. The main block's decoder stops on the ROM's first byte (0xF3) past 0xFFFF (`unpack` maps the ROM). The stub retries on NZ (after an over-long load: the checksum byte stored as data, NC with Z).

Every level block is a separate assembly (the locator finds its routines), two copier forms. Constant in all 11: the back buffer (bank 0: pixels 0xC000-0xCFFF in screen layout, attributes 0xD000-0xD1FF), the state at 0x5DC0-0x5DDD; no level writes 7FFD.

A continue asks for the level's block again (REWIND TO START OF LEVEL), a game over for flag 1 (REWIND TO START OF TAPE). Packaging: blocks served by flag from NEX pages filled from the TZX, hooks installed at each unpacker's handover, no game code in the patch.

## Recordings and coverage

Each level recording starts after its block arrived (1.1 inside the unpacker, the others at the level-start screen) and ends waiting in LD-BYTES for the next block. Intro: title to START TAPE; Ending: end text, name entry, title. Not recorded: a game over, CONTINUE YES NO, TIME OUT, a second game (the scripted route reaches them). Survey coverage gate passed in all 13.

## Engine (stage 1 observations, basis observed unless marked)

- Update loop (1.1 0x601F): about 40 calls, `EI; HALT; DI` at the limiter (0xF051 from 0x607C), a 360-loop delay, the copier (0xEFB1 from 0x60A6). One interrupt per update (ROM IM 1, IY = 0x5C3A); otherwise interrupts off.
- Scenery: a tile pass (1.1 0x6137) redraws all 3,584 visible play-area bytes each update before any figure; the attribute pass (0x9EEF) rebuilds the attribute buffer from the map.
- Figures, drawn into the buffer after the tile pass at byte (or 4-pixel, `_n`) x positions: masked plotters (`AND (HL); OR r; LD (HL),A`) for the player (24 x 32, mirrored path), the world 3 ship (32 x 16), 16 x 16 with edge variants, 24-line figures, shots and small round shots; opaque 16 x 16 objects.
- Own colour: after a 16 x 16, 24 x 24 or large draw the plotter writes the figure's colour bytes (one per cell, stored after the graphic) into the attribute buffer as ink: `(attr AND 0x38) OR colour` or `(attr AND 0xF8) OR colour` (24 x 24). The player, ship and shot plotters write no attribute.
- Readers: the buffer only by the plotters' mask reads, the colour code's paper test and the copiers; screen memory rows 16-23 only. No game logic reads figure pixels.
- Copiers: 28 bytes x 128 lines and 28 x 16 attributes with `LDI` after the HALT; a block copier (1.1 0xF5E7) draws the wipes. AY writes in the update.
- Messages (ROM font, 1.1 0xBD35, its tail JP to the copier): TIME OUT, GAME OVER, CONTINUE YES NO, START / STOP TAPE, REWIND TO START OF LEVEL / TAPE.
- Game options: control method only; no colour setting.

## Figure colours (the 2026-11-29 rule)

Census over the 11 level recordings (181,859 frames, 29,643 updates; `tmp/probes/figlayer.py`): masked or opaque buffer writes are figure bytes; attribute writes by the same draw call are its own colour.

| Figure kind | Draws | Cells | Own colour |
|---|---:|---:|---|
| Enemies, objects, bosses (16 x 16, 24 x 24, large, opaque) | 86,483 | 552,581 | 509,768 cells (92.3%) get the game's own colour; the rest are colour-0 or white-paper cells |
| Player (24 x 32, 8 levels), ship (world 3), player's shots, small round shots | 41,426 | 330,032 | none |

The player has no colour of its own: it takes the ink of the scenery cell under it. 9 inks in 70 captures, often two or three at once (preview "Player colour in the original.png"). Hence Q1.

## Design (standing decisions applied; Q1 answered)
Every figure a sprite from every plotter's callers; scenery, HUD, score and messages on the ULA; the game's draw order; mask-cleared pixels opaque black, no outline; the figure's own colour per cell; sprites off for wipes; pace ORIGINAL, DivMMC automap off, the 128-sprite start. **Q1 answered 2026-11-29: option 2** (of one colour, a colour per type, a painted sheet): the player and the world 3 ship bright white with black detail, the player's shots and the small round shots bright yellow, enemies, bosses and objects their own colours. Previews `World 1.png` to `World 5.png` in the owner's folder.

## Feasibility (stage 2 inputs)
- Pacing (1.1, `tools/probes/pacing_census.py`): one interrupt an update, median 329,063 T; slack before it median 38,290 T, p10 6,810.
- Renderer: the buffer is rebuilt every update: no pixel ownership; one present per update at the copier.
- Memory: banks 1, 3, 4, 6, 7 unused by the game but compared; the hooks use page 21 and bank 42. DMA: zxnDMA for the attribute snapshot (CPU fallback); DDMA not needed.

Patch plan: patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula, patch.xor-shadow, patch.pixel-ownership, patch.ink-rectangle-sprites.

## Stage 2 steps 1 and 2 (2026-11-29, BRIEF-2, BRIEF-3)
Run folder `REPORT-round2.md`, `REPORT-round3.md`. Round 1 found the two pacing regimes (worlds 1-3 halt once per
update; worlds 4-5 never halt in play: 4.1 median 400,836 T an update). Alt ROM = 128-1.rom whole with LD-BYTES
(0x0556) sent to `ld_bytes`; the hook page (page 21, slot 1) keeps 0x3800-0x3FFF as the ROM's (IM 1's keypad scan at
0x386E; 1.2 and 3.2 read ROM bytes there); every hook entry maps it first (the main block's 7FFD write maps ROM over
slot 1). `ld_bytes` serves any block by flag from NEX pages (banks 16-40) and points its handover JP at the
`installer`, which applies the flag's poke list. `level_layout` finds every site in each level's own assembly, bytes
checked. Harness: hook code counts no T-states and no R steps, the displaced original instructions count.

**Hooks.** Plot stubs note kind, row, column, graphic, mirror and the o16 colour byte (48 entries); the snapshot at
the CALL after the attribute pass (update and message loops) copies the 512 attribute bytes by zxnDMA; the present
(copier call, and the text printer's JP to the copier) converts the noted figures into the hidden 4-bit pattern half,
waits for the beam on lines 128-296, writes up to 64 sprites, runs the game's copier at 28 MHz with its attribute
source on the scenery copy, puts its state back, then waits out the original copier's time. Wipes: sprites off, the
original screen attributes back. The HALT hook takes an interrupt the hooks ran past at once through a one-shot line
interrupt. Every hook sets R as the original at its return.

**Colours.** Palette 0 from the ULA inks (1 black, 2-8 inks, 9-15 bright). Player and ship bright white, laser and
small round shots bright yellow; m16/n24/m24 figures their colour bytes per cell (m16: 0 = not written, the figure's
first colour; n24: 0 = black), o16 boxes their byte.

**Verification** (`turrican_2_verify.py`): the NEX in a Next model against the original, same input, every frame
(registers with R, all 128K; documented exceptions only), and at each copier return the attribute rows and the sprite
layer against `RefModel`, the design read from the original's plot calls.

## Round 4: the NXC 0.9-test, worlds 1 and 2 (2026-11-29, BRIEF-4)
**Messages over the figures.** The text printer draws an opaque band over the last pass's figures, then jumps to the
copier: that present (told by its return address, `lv_copret`) leaves out sprite pixels on the band's lines (the
printer's row-table walk, `TEXT_FORMS`, marked in `h_map`) and columns (`text_vars`). **Trainer.** One POKE of bank
5's `TRAINER_BYTE` (0x4040, overwritten by the main block's prefix before any read), copied to the hooks' options at
boot; with the fix off it changes nothing. **World 2.** m24 and m24_wide have n24's layout at byte columns (every
call of both recordings decoded, tmp/r4/decode24.py). `start_flag` makes test builds whose new game starts at another
level. **NXC** (`package`): block banks from the TZX, 556 bytes of the start carried, TRN1 "Infinite lives and
time", no build_screen (the tape has no picture). Round 4's numbers are superseded by round 5's.

## Round 5: the late update, worlds 3 to 5 (2026-11-29, BRIEF-5)
Evidence: run folder tmp/r5. Builds: fix 7787fccd22cdcfc36bdd7c6a50568672, trainer on 595d5e6279e67ce209edfcb346e87163,
plain 525cc3de875b9ad7fc2aeb50bc1e0031; FIX_ON = all 11 levels.

**The late update (step 1).** Per update in JNext (tmp/r5/updiff.py on the pace runs' input): 103 of 2.2's 1,500
updates took a frame more than the original's, one inside its longest (the 162.1 ms gap). Cause: a busy update's 64 patterns took up to 0.99 frames and the present's window had no tick in the build,
so it read 55 lines where 366 had passed and waited a frame more (tmp/r5/cop22). Then the residue: the HALT
hook's estimate was low by 1,540 T median (a fixed 1.1 copier time, stub and snapshot constants, line readings
per stub), and a line interrupt armed two lines on was lost when the reading came late in its line. Fixes: a tick per
figure; the window repays the HALT's lateness; constant stub costs (`kcost`, `SNAP_COST16`, JNext: 413 and 746 T);
`HALT_PRE16`/`HALT_POST16` (the next interrupt before this build's EI is a slip); the line interrupt three lines on;
the copier's time from the line it starts on (`cop_time`: two fitted models, 31 to 33 T rms, the stored form in
contended bank 5: 85,840-92,180 T); `pattern` rewritten (per row two conversions, the columns' sources in DE and DE',
about 2x faster: m16 37,440 to 18,626 cycles). S moved to WORK_PAGE (lessons).

**World 3 (step 2).** The ship plotter: `ship` and `ship_t` (3.3's form with a flag test), row L, column (H >> 3) + 1,
graphic the LD DE operand at +0x17 / +0x1D, 32 x 16 bright white. The stored copier (3.1, 3.3, 4.x, 5.2) keeps its
source in a variable and HL (`copier_source`, `lv_cvar`): both put back. 3.3's message loop has no attribute pass:
its snapshot is the CALL after the tile pass. **Worlds 4 and 5 (step 3).** No HALT (`lv_nohalt`): the window repays
the hooks' time before it too. Interrupts: none taken in play.

| Check | Result |
|---|---|
| 11 level recordings | 180,710/180,710 frames equal (1.1 14,457 ... 4.1 28,382, 5.2 9,591); 29,800 presents (457 text), 34,886,213 sprite pixels, 0 wrong, 0 attribute rows wrong; 27,025 pixels left out under text |
| Exceptions | 3.3's map copier copies two bytes of the snapshot site's CALL operand as data (120 bytes in 60 frames, `site_pairs`); a frame inside the copier after a plain present: its screen attributes |
| Scripted route | 9,800/9,800 equal, loads 2, 2, 1, 2, 1; 802 presents, 531,775 pixels, 0 wrong |
| Unit, controls | unit 24/24 served, installs, trainer; unit2 13 cases: window across its start line 404/404 lines (without the build's tick caught), HALT slip / halt / next interrupt, R delta, colour, attribute source, text: caught |
| JNext pace, 1,500 updates a level | 1.1 +0.00, 1.2 +0.03, 2.1 +0.03, 2.2 +0.01, 3.1 -0.12, 3.2 +0.01, 3.3 +0.01, 4.1 -0.01, 4.2 +0.00, 5.1 -0.00, 5.2 +0.00%; thirds within +0.70%; longest interrupt gap the original's in all 11 (worlds 4-5: none) |
| Updates a frame off (worlds 1-3) | later / earlier: 7/6, 40/33 (1.2), 4/2, 3/3, 0/12, 2/2, 2/1; were 103/0 in 2.2 |
| JNext flicker, 300 frames | no flicker found in all 11 |
| NXC 0.95test | 17,789 bytes; fix on 7787fccd, 595d5e62 (trainer); fix off: the start state |

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). In play from frame 5,000 of each level, 1,500 frames with P held: without the POKE the time fell in 11/11 levels and the lives in 4; with it the time and lives held in 11/11, extra lives still counted (4.1: 17 to 19) and the specials still reset at a death (3.2: 04 to 03). It does not cover the energy bar: the player still dies, but keeps the life. Keep it as one trainer, "Infinite lives, time and specials", applied to each level's code as it loads (a POKE for one level hits other code in the others). New cheats for stage 2: infinite energy, and time, lives and specials as separate switches.

## Hardware checklist (NXC 0.95test, all five worlds)
Open "Turrican II.nxc" from the NextZXOS browser with the TZX beside it: the menu (cheat off, fix on), ENTER; with the
fix off the original asks for the tape. Title, control menu (3 Kempston), every load; in every level the player
(worlds 1, 2, 4, 5) and the ship (world 3) bright white with black detail across differently coloured scenery,
laser and small round shots bright yellow, enemies, pickups and bosses in their colours cell by cell, black lines, no
outline; the top of the play area while it scrolls (no tearing); TIME OUT, GAME OVER, CONTINUE YES NO, START / STOP
TAPE over the figures as in the original; the block wipes with none left over; AY sound and pace in a busy fight
(2.2, 3.2, 5.2's boss); the cheat across level loads.

## Round reports
- Rounds 1-3 (first brief, BRIEF-2, BRIEF-3; REPORT-round2.md, REPORT-round3.md): stages 0 and 1, Q1, steps 1 and 2.
- Round 4 (BRIEF-4): the NXC 0.9-test, worlds 1 and 2. Round 5 (BRIEF-5): steps 1-3 ("Round 5"), the NXC 0.95test.

## Open
- BRIEF-5 step 4: the cheat with the fix off (the start holds only the main block, so a POKE cannot reach a level's code; Double Dragon 1.0 runs trainer code from an unused bank), the record's recipes and stamp, soak, the release NXC 1.0.
- About 1% of worlds 1-3's updates (1.2: 5%) end a frame early or late where the original's HALT comes within a line or two of an interrupt (the line clock's resolution); the longest gap stays the original's.
- R after the HALT differs on hardware by the hooks' time / 4; random choices after a wait can differ.
- The only text-over-figure crossings recorded are the band's blank rows over the player or ship.
- New cheats (infinite energy; time, lives and specials apart).

## Lessons
- [local: Turrican II levels] Each tape level is a separate assembly: 11 addresses for every site and the archive POKE; 19 plotter signatures cover every masked write (observed).
- [local: Turrican II recordings] Level recordings start after the block loaded and end waiting for the next one.
- [backlog C2 #42] The loader-snapshot warning fired on 10 of 13 starts with PC in the ROM IM 1 handler.
- [kb lesson.figure-own-colour-census: masked writes plus same-call attribute writes] Own colour came from a census of the draw calls, not from the screen.
- [kb lesson.back-buffer-128k-multiload-nex: limit] A multiload whose levels are separate assemblies cannot share one set of sites.
- [local: Turrican II pacing] Worlds 1-3 halt once per update; worlds 4-5 never halt in play: hook time there is slowdown.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question] Design default 4 named the cell ink as the figure colour; the owner's 2026-11-29 rule replaces it.
- [local: Turrican II tape] Flag 1 is the main block, flags 2-12 the levels; the ending reloads flag 1. The main block's decoder stops on the ROM's 0xF3 past 0xFFFF (observed).
- [kb lesson.tape-block-loader-rewind-and-list: served by flag, checksum byte as data] The stub checks LD-BYTES's over-long-load result: IX past the checksum, NC with Z (demonstrated).
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the game's own 128K test] Every hook entry maps its slot 1 page first (demonstrated).
- [kb lesson.alt-rom-spare-area-read: IM 1's keypad scan at 0x386E; 1.2 and 3.2 read 0x3800-0x3DFF] The hook page keeps 0x3800-0x3FFF as the ROM's (observed).
- [kb lesson.nexload-printer-buffer: a 128K start keeps the ROM's state at 0x5B00] keep_printer_buffer; boot check passes with and without NEXLOAD (demonstrated).
- [kb lesson.lockstep-count-hook-instructions-out: tape service, installer, trampolines] Lockstep with R in all 11 levels (demonstrated).
- [local: Turrican II 1.2] 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): A, E, H, F are dead there until DE reloads (observed).
- [kb lesson.added-hook-time-costs-whole-frames: count the hook time; take the passed interrupt at once through a one-shot line interrupt] One HALT an update: about 1,300 T of hooks lost a frame where the original waited 484-1,764 T; the HALT hook, then round 5's calibration, brought 2.2 from 103 late updates to 3 (JNext, demonstrated).
- [local: Turrican II snapshot] A CALL wrapper round the attribute pass moved its PUSH BC; the snapshot hooks the next CALL and tail-jumps.
- [local: Turrican II stubs] A stub reads its displaced operand from its own copy (the site holds the JP).
- [local: Turrican II copier] The copier run from the hook leaves its saved SP, source operand and HL' (stored form: its variable and HL) as this build's: put back; R from its M1 count.
- [local: Turrican II harness] RZX fetch frames: a JP for a JP counts its fetch; a frame ending in hook code is finished first.
- [doc docs/NXC_PATCHES.md §4. Cheats] A tape target's fix off takes trainer POKEs only in the start's banks: the trainer byte is bank 5's 0x4040 (overwritten before any read), copied to the hooks at boot (demonstrated).
- [local: Turrican II world 2] m24 and m24_wide are n24's layout at byte columns (observed: every call decoded).
- [local: Turrican II pacing] One interrupt an update: the original's longest interrupt gap is its longest update, so one late frame there shows on the gap check as +20 ms (2.2, demonstrated).
- [local: Turrican II messages] The text printer prints an opaque band over the figures and tail-jumps to the copier: a snapshot in the message loop and a present at that JP keep the sprites on, none in the band (control caught).

- [card patch.pace-limiter §Failure lookup] A present's pattern build (up to 0.99 frames) passed the window's start line with no tick: the window read 55 lines for 366 and waited a frame more; a tick per figure (unit2 control: without it, a frame short). The card's row now names window lines.
- [card patch.pace-limiter §Use / do not use] The original copier's time depends on its start line (contended screen writes; the stored form's code in bank 5: 85,840-92,180 T): a two-model fit of the line (31-33 T rms) replaced a fixed time; the card's assumption now says so.
- [local: Turrican II HALT hook] A line reading per stub adds up to a line of noise each; constant stub costs measured in JNext (413 T) are closer. A line interrupt armed two lines on was lost when the reading came late in its line (the hook needs 1.15 lines to its EI): three lines on (demonstrated: 1.1 33 late updates to 7).
- [local: Turrican II hook page] Code may grow to 0x3200: S lives in WORK_PAGE, read in slot 0 by the copy (interrupts off) and written through slot 3 (the ROM's IM 1 routine maps neither).
- [local: Turrican II 3.3] Its map copier runs past the map into the code and copies the snapshot site's CALL operand as data (60 frames; a documented exception, `site_pairs`).

## Technique use
- detect.pacing-structure: helped (tools/probes/pacing_census.py: one interrupt an update, the slack).
- detect.gameplay-screen-readers: helped (no game read of figure pixels; data rows 16-23).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: one ink per figure; here each cell has its own colour byte.
- patch.whole-altrom-image: helped (ROM 1 has code at 0x386E: the image is 128-1.rom whole).
- patch.preserve-r: used (every hook sets R as the original; a delta one off is caught).
- patch.pace-limiter: used (the copier window waits out the original copier's time for its start line, less the HALT's lateness; worlds 4-5 the hooks' time too).
- patch.display-atomic-switch: used (hidden pattern half, then attributes and the copy below the play area).
- patch.attribute-shadow: used in a form (the scenery's attributes kept at the snapshot for the copy).
- verify.frame-layer-capture: helped (nexclash.flicker: no out-of-step, vanished or one-frame frames).

## Friction
- reuse: [kb lesson.lockstep-count-hook-instructions-out: Next memory model, zero-cost hook code] The harness stays per engine; hlib_speed, hlib_pace and hlib_dma reused unchanged.
- retries: [kb lesson.ld-a-i-simulator-int-active: a simulator built without int_active 0 released HALT itself] Diverged at frame 26 until both used int_active 0. Step 2: six pace builds in JNext before the HALT hook.
- environment: [none: venv, tap2sna, JNext, OverSpec and the card image worked (NEXCLASH_JNEXT_CARD set by hand); CSimulator run(stop) did not stop]
- hand-rolled: [backlog C2 #48] Writer attribution and per-site run counts needed a hand-written replay (`tmp/probes/dyncheck.py`).
- scratch: [local: Turrican II run folder] Probes stay in the run folder (tmp/probes, tmp/r4, tmp/r5: updiff.py, upd_an.py, calib.py, jn_*.py, copfit.py, pack.py, run_v.sh): they key on this game's sites.
- hand-rolled: [backlog C2 #48] The pace meter has the per-update times but no per-update comparison: late and early updates needed tmp/r5/updiff.py.

## Stage log
- 2026-11-29: stages 0 and 1 (about 2 hours, 120 tool calls), stopped for Q1; the owner's answer, groundwork (1 hour).
- 2026-11-29: BRIEF-2 step 1 (block service, installer, locator, harness), about 4 hours, about 150 tool calls; stopped before step 2. Whole-module reads: Double Dragon's module and asm (the model for the tape service).
- 2026-11-29: BRIEF-3 step 2 (world 1 clash fix, harness, pacing, test copy), about 4.5 hours, about 330 tool calls; stopped before step 3. Whole-module reads: this engine's own modules only.
- 2026-11-29: BRIEF-4 step 1 (messages over the figures, trainer byte, NXC 0.9-test, OverSpec) and world 2, about 3.5 hours, about 190 tool calls. Whole-module reads: none.
- 2026-11-29: BRIEF-5 steps 1-3 (the late update, worlds 3-5, NXC 0.95test), about 6 hours, about 260 tool calls; stopped before step 4. Whole-module reads: none.
