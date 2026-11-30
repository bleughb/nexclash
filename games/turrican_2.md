# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 2 (build), BRIEF-4 step 2 partly done: worlds 1 and 2 with the fix (NXC 0.9-test re-packaged)   State: levels 1.1 to 2.2 play with the fix, 3.1 to 5.2 as the original (the trainer byte only); owner test copy is the NXC; record without a rebuild recipe (no engines.py line, no stamp yet)
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX target, turrican_2_start.z80, 13 RZX)    Branch: add-turrican-2    Commit: 91c04a26 + uncommitted: nexclash/turrican_2.py, nexclash/turrican_2_verify.py, asm/turrican_2_hooks.asm, docs/profiles/turrican_2.json, docs/records/turrican_2.json, docs/NXC_PATCHES.md, this file, generated views
Checks: "Round 4" below
Pending user answers: none (the owner's test of the NXC 0.9-test on the Next is the next input)
Start with: world 3 (the ship plotter's stub and colours, the stored-form copier in 3.1 and 3.3, 3.3's message loop), then 4 and 5 (no HALT: patch.pace-limiter); 2.2's lost frame before the release; re-package (`package`) after each world
Read: this file's "Round 4" and "## Open"; asm/turrican_2_hooks.asm head comment; nexclash/turrican_2.py level_pokes, text_vars, package; nexclash/turrican_2_verify.py RefModel, rzx_check, route, unit2
Open: "## Open" below

Evidence and probes: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (tmp/r3, tmp/r4). Owner's folder: `/home/jon/nxc-test/Turrican II 1.0 test/`.

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The original release, the patch target, the recordings' tape. A 50-byte loader at 49152, then 12 headerless blocks: flag 1 the main block (15,414 bytes: title, ending, name entry), flags 2 to 12 the levels 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1, 4.2, 5.1, 5.2. The ending reloads flag 1. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape (`tur2di` loader, other data). Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats" below). |
| ...[128K][end].z80 | 962e1684be13136d308b2ecd95351144 | The end of the game, not a start. |
| ...[128K].slt | eb8d437210c865c7e6d9ba1e78ebff73 | Not used. |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | see the run folder | 13 recordings, 186,538 frames, all 128K, no desync. |
| turrican_2_start.z80 | 52d99942c924d1c88a61dd08037bee6e | The build's start: tap2sna's 128K `LOAD ""` of the TZX to the main block's unpacker (PC 0x5DC0; `make_start`). |

Neither tape holds a SCREEN$ block: the loader clears the screen and the title is drawn by the game. There is no loading picture for build_screen.

## Tape and packaging

The game loads every block with ROM LD-BYTES to 0x5DC0 (DE 0xBFFF) through a stub at 0x4001, the wanted flag at 0x4000. Each block copies its 129-byte unpacker to 0x4000, which moves and unpacks the block, copies the 30 saved state bytes from 0x4800 to 0x5DC0, sets the time to 600 and jumps to the block's start. The main block's decoder runs past 0xFFFF and stops on the ROM's first byte (0xF3): a host unpack needs the ROM mapped (`unpack`). The stub retries on NZ: after an over-long load LD-BYTES has stored the checksum byte as data and returns NC with Z set.

Every level block is a separate assembly of the engine: the same routines at other addresses (the locator below finds them), two forms of the copier. Constant in all 11: the back buffer (bank 0, pixels 0xC000-0xCFFF in screen layout, attributes 0xD000-0xD1FF), the state at 0x5DC0-0x5DDD, bank 0 at 0xC000 (no level writes 7FFD; the main block's 128K test does).

A continue asks for the level's block again (REWIND TO START OF LEVEL), a game over for flag 1 (REWIND TO START OF TAPE). Packaging: blocks served by flag from NEX pages filled from the TZX, hooks installed at each unpacker's handover, no game code in the patch.

## Recordings and coverage

Each level recording starts after its block arrived (1.1 inside the unpacker, the others at the level-start screen) and ends waiting in LD-BYTES for the next block. Intro: title to START TAPE; Ending: end text, name entry, title. Not recorded: a game over, CONTINUE YES NO, TIME OUT, a second game (the scripted route reaches them). Survey coverage gate passed in all 13.

## Engine (stage 1 observations, basis observed unless marked)

- Update loop (1.1 0x601F): about 40 calls, `EI; HALT; DI` at the limiter (0xF051 from 0x607C), a 360-loop delay, the copier (0xEFB1 from 0x60A6). One interrupt per update (ROM IM 1, IY = 0x5C3A); otherwise interrupts off.
- Scenery: a tile pass (1.1 0x6137) redraws all 3,584 visible play-area bytes each update before any figure; the attribute pass (0x9EEF) rebuilds the attribute buffer from the map.
- Figures, drawn into the buffer after the tile pass at byte (or 4-pixel, the `_n` kinds) x positions: masked plotters (`AND (HL); OR r; LD (HL),A`) for the player (24 x 32, a mirrored path rewriting its own `OR n`), 16 x 16 with edge variants, 24-line figures, shots and small round shots; opaque 16 x 16 objects (`LD A,(BC); LD (HL),A`). Object slots: eight 5-byte records walked by a dispatcher (1.1 0xADB5).
- Own colour: after a 16 x 16, 24 x 24 or large draw the plotter writes the figure's colour bytes (one per cell, stored after the graphic) into the attribute buffer as ink: `(attr AND 0x38) OR colour` or `(attr AND 0xF8) OR colour` (24 x 24). The player, ship and shot plotters write no attribute.
- Readers: the buffer only by the plotters' mask reads, the colour code's paper test and the copiers; screen memory only rows 16-23 (data under the HUD). No game logic reads figure pixels.
- Copiers: 28 bytes x 128 lines and 28 x 16 attributes with `LDI` after the HALT; a block copier (1.1 0xF5E7) draws the wipes. AY writes in the update.
- Messages (ROM font, 1.1 0xBD35, its tail JP to the copier): TIME OUT, GAME OVER, CONTINUE YES NO, START / STOP TAPE, REWIND TO START OF LEVEL / TAPE.
- Game options: control method only (keyboard, Sinclair 1, Kempston); no colour setting.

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
- Pacing (1.1, `tools/probes/pacing_census.py`): one interrupt per update, median 329,063 T an update; slack before the interrupt min 62 T, p10 6,810, median 38,290.
- Renderer: the buffer is rebuilt every update: no pixel ownership; one present per update at the copier.
- Memory: banks 1, 3, 4, 6, 7 unused by the game but compared; the hooks use page 21 and bank 42. DMA: zxnDMA for the attribute snapshot (CPU fallback); DDMA not needed.

Patch plan: patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula, patch.xor-shadow, patch.pixel-ownership, patch.ink-rectangle-sprites.

## Stage 2 groundwork (2026-11-29)
Round 1 proved the tape by flag in the simulator and found the two pacing regimes (worlds 1-3 halt once per update; worlds 4-5 never halt in play: 4.1, 836 of 837 updates, median 400,836 T).

## Stage 2 step 1: block service, installer, locator (2026-11-29, BRIEF-2)
Details: run folder `REPORT-round2.md`. Alt ROM = 128-1.rom whole with LD-BYTES (0x0556) sent to `ld_bytes`; the hook page (page 21) is RAM in slot 1 and keeps 0x3800-0x3FFF as the ROM's: IM 1 runs a keypad scan at 0x386E and the game reads ROM bytes there (1.2, 3.2). Every hook entry maps it first: the main block's 128K test writes 7FFD, which on the Next sets MMU0/1 back to ROM. `ld_bytes` serves any block by flag from NEX pages (banks 16-40) and points its handover JP at the `installer`, which applies the flag's poke list and jumps to the block's start. `level_layout` finds every site in each level's own assembly, bytes checked (`check_sites`): 96 plotters in 15 kinds, two copier forms, limiter, delay, passes, wipes, text printer, the digit counter (= the archive POKE, 11/11). Harness: hook code counts no T-states and no R steps, the displaced original instructions count. Checked: boot both ways, route 5,000 frames, 17,999 of 18,000 frames from the 12 recording ends; Recording chain: each recording's end through the NEX's own load and installer, against the next recording's first state: 8/12 equal; 54 unit cases.

## Stage 2 step 2: world 1 with the clash fix (2026-11-29, BRIEF-3)
Full text, tables and pace history: run folder `REPORT-round3.md`; the current checks are round 4's below. World 1 on
the tape is 1.1 and 1.2 (no 1.3 block). `build(start, tzx, nex, fix_on, options)`; FIX_ON = (2, 3); the other levels'
lists hold only the trainer byte.

**Hooks.** Plot stubs (one per plotter, written by the installer; the player's at its mirror test) note kind, row,
column, graphic, mirror and the o16 colour byte (48 entries), at 28 MHz, never writing below the game's SP. The
snapshot at the CALL after the attribute pass (update and message loops) copies the 512 attribute bytes by zxnDMA
(LDIR before core 3.0). The present (copier call, and the text printer's JP to the copier) converts the noted figures
into the hidden 4-bit pattern half, waits for the beam on lines 128-296, writes up to 64 sprites, runs the game's
copier at 28 MHz with its attribute source pointed at the scenery copy (operand, saved SP and HL' put back), then
waits out the original copier's 5,709/16 lines (JNext). Wipes: sprites off and the original screen attributes back.
The HALT hook compares the hooks' time with the lines since the interrupt (line 248) and, where the original caught
the interrupt the hooks ran past, a one-shot line interrupt lets the limiter's EI; HALT take it at once. Every hook
sets R as the original at its return.

**Colours.** Palette 0 from the ULA inks (1 black, 2-8 inks, 9-15 bright inks). Player bright white, laser and small
round shots bright yellow; m16 and n24 figures their colour bytes per cell (m16: 0 = not written, the figure's first
non-zero colour; n24: 0 = black, the byte's own bright), o16 boxes their byte; none at all: bright white.

**Verification** (`turrican_2_verify.py`): the NEX in a Next model against the original, same input, every frame
(registers with R, all 128K; documented exceptions only), and at each copier return the attribute rows and the
sprite layer against `RefModel`, the design read from the original's plot calls.

## Round 4: the NXC 0.9-test, worlds 1 and 2 (2026-11-29, BRIEF-4)
Report (no report file: blocked); evidence in the run folder's tmp/r4. Builds: fix 87adef921603f235c3b824f907aee72e,
trainer on 1d0abfbd6c732b010bc1e04152c607ae, plain c6d183248b2ef1b2af29d655e49d90cc; FIX_ON = (2, 3, 4, 5).

**Messages over the figures.** The text printer draws an opaque band over the last pass's figures, then jumps to the
copier. That present (told from the loop's by the return address, `lv_copret`) leaves out sprite pixels on the
band's lines (the printer's own row-table walk, `TEXT_FORMS`: 16 rows; 2.2 a 16-bit index; 2.1 every other row and
the line below; marked in `h_map`) and columns (`text_vars`), and reuses no pattern. The reference reads the band
from the printer's two buffer writes.

**Trainer.** The fix off writes the start's machine banks with the POKEs, so the trainer is one POKE of bank 5's
`TRAINER_BYTE` (0x4040, zero in the start, overwritten by the main block's prefix before any read), copied to the
hooks' options at boot. With the fix off it changes nothing (said in README and INF1).

**World 2.** m24 and m24_wide have n24's layout at byte columns (3 x 3 colours at +144 by screen column, m24_wide
mirrored): every call of both recordings against the original's own writes (tmp/r4/decode24.py): 6,810 calls'
pixels and 6,590 calls' colours equal; the columns the game skips all lie outside columns 2-29. `start_flag` makes
test builds whose new game starts at another level (JNext checks).

**NXC** (`package`): block banks 16-40 from the TZX, 556 bytes of the start carried, 16,390 bytes, version 0.9-test,
TRN1 "Infinite lives and time", no build_screen (the tape has no picture).

| Check | Result |
|---|---|
| 1.1, 1.2 recordings | 14,457 and 17,381 frames equal; 5,540 presents (70 text), 5,975,524 sprite pixels, 0 wrong; 396 under text |
| 2.1, 2.2 recordings | 16,937 and 14,103 equal; 5,021 presents (70 text), 5,528,043 pixels, 0 wrong; 188 under text |
| Scripted route | 9,800/9,800 equal, loads 2, 2, 1, 2, 1; 802 presents (386 text), 531,775 pixels, 0 wrong; 282 under text |
| Chains | 1.2 -> 2.1, 2.1 -> 2.2: 0 bytes; 2.2 -> 3.1: 33, as round 2 (those do not chain) |
| Unit, controls | as round 3; the trainer byte reaches options at boot; text under the sprites caught |
| NXC selections | fix on: 87adef92, 1d0abfbd (trainer); fix off: the start state (trainer: one byte the prefix overwrites) |
| OverSpec from the menu | 1.1 played; cheat on: TIME 600, 4 lives (off, same keys: 592, 2) |
| JNext pace, 1,500 updates | 1.1 +0.47%, 2.1 +0.69% (busy third +1.70%), 2.2 +1.04%; worst windows +7.54, +12.14, +14.99%; 2.2's interrupt gap 162.1 ms against 141.8 |
| JNext flicker, 300 frames | 0.98, 1.00, 0.96 picture changes an update (original 1.27, 1.35, 1.14); nothing out of step on screen |

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). In play from frame 5,000 of each level, 1,500 frames with P held: without the POKE the time fell in 11/11 levels and the lives in 4; with it the time and lives held in 11/11, extra lives still counted (4.1: 17 to 19) and the specials still reset at a death (3.2: 04 to 03). It does not cover the energy bar: the player still dies, but keeps the life. Keep it as one trainer, "Infinite lives, time and specials", applied to each level's code as it loads (a POKE for one level hits other code in the others). New cheats for stage 2: infinite energy, and time, lives and specials as separate switches.

## Hardware checklist (NXC 0.9-test, worlds 1 and 2)
Open "Turrican II.nxc" from the NextZXOS browser with the TZX beside it: the menu (cheat off, fix on), ENTER; with the
fix off the original asks for the tape. Title, control menu (3 Kempston),
the first load and every later one; walk 1.1 across the sky, the black trees, the red rock and the waterfall: the
player bright white with black detail, never another colour; laser and small round shots bright yellow; enemies and
pickups in their colours cell by cell, black lines, no outline; the top of the play area while it scrolls (no
tearing); TIME OUT, GAME OVER and CONTINUE YES NO sliding in with the sprites on and over them, STOP TAPE covering the
player's head as in the original, the block wipes with none left over;
1.2 after 1.1, 2.1 and 2.2 with the fix (the walkers and big enemies in their colours), 3.1 after 2.2 in the original
colours with no sprite left; AY sound and pace in a busy fight; the cheat across a level load.

## Round reports
- Round 1 (first brief): stages 0 and 1, stopped for Q1; the owner's answer (option 2); stage 2 groundwork.
- Round 2 (BRIEF-2, run folder REPORT-round2.md): step 1 ("Stage 2 step 1").
- Round 3 (BRIEF-3, REPORT-round3.md): step 2 ("Stage 2 step 2"), the owner's bare NEX test copy.
- Round 4 (BRIEF-4, this file): step 1 and worlds 1-2 of step 2 ("Round 4"); the NXC 0.9-test replaces the bare NEX files.

## Open
- 2.2 fails the pace gate's interrupt check by one lost frame (a 7-frame update took 8, gap +20.3 ms): the rare lost frames of tight scenes (worst windows +7.5 to +15%), to fix before the release.
- Worlds 3-5: the ship plotter has no stub; 3.1 and 3.3 use the stored-form copier and 3.3 another message loop; 4 and 5 never halt (pace limiter).
- The cheat with the fix off: the start holds only the main block, so a POKE cannot reach a level's code (Double Dragon 1.0's plain support would).
- The only text-over-figure crossings recorded are the band's blank rows over the player's head.
- R after the HALT differs on hardware by the hooks' time / 4; random choices after a wait can differ.
- New cheats (infinite energy; time, lives and specials apart).

## Lessons
- [local: Turrican II levels] Each tape level is a separate assembly: every site and archive POKE has 11 addresses; two copier forms; 18 plotter signatures in 15 kinds cover every masked write (observed).
- [local: Turrican II recordings] Level recordings start after the block loaded and end waiting for the next one; the brief's "include the tape loads" did not hold.
- [backlog C2 #42] The loader-snapshot warning fired on 10 of 13 starts whose PC was in the ROM IM 1 handler (0x003A).
- [kb lesson.figure-own-colour-census: masked writes plus same-call attribute writes] Own colour came from a census of the draw calls, not from the screen.
- [kb lesson.back-buffer-128k-multiload-nex: limit] A multiload whose levels are separate assemblies cannot share one set of sites.
- [local: Turrican II pacing] Worlds 1-3 halt once per update; worlds 4-5 never halt in play: hook time there is slowdown.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question] Design default 4 named the cell ink as the figure colour; the owner's 2026-11-29 rule replaces it.
- [local: Turrican II tape] Flag 1 is the main block, flags 2-12 the levels; the ending reloads flag 1. The main block's decoder stops on the ROM's 0xF3 past 0xFFFF (observed).
- [kb lesson.tape-block-loader-rewind-and-list: served by flag, checksum byte as data, tested against 12 recording continuations] The stub checks LD-BYTES's over-long-load result: IX past the checksum, NC with Z (demonstrated).
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the game's own 128K test, interrupts off] Every hook entry maps its slot 1 page first (demonstrated, simulator and JNext).
- [kb lesson.alt-rom-spare-area-read: 128-1.rom's keypad scan at 0x386E runs in IM 1; 1.2 and 3.2 read 0x3800-0x3DFF] The hook page keeps 0x3800-0x3FFF as the ROM's (observed).
- [kb lesson.nexload-printer-buffer: a 128K start keeps the ROM's state at 0x5B00] keep_printer_buffer; boot check passes with and without NEXLOAD (demonstrated).
- [kb lesson.lockstep-count-hook-instructions-out: tape service, installer and trampolines in all 11 levels] 23,000 lockstep frames with R compared (demonstrated).
- [local: Turrican II 1.2] 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): A, E, H, F are dead there until DE reloads (observed).
- [kb lesson.added-hook-time-costs-whole-frames: count the hook time; take the passed interrupt at once through a one-shot line interrupt] One HALT an update: about 1,300 T of hooks lost a frame each update where the original waited 484-1,764 T (JNext); the HALT hook cut the worst window from +12.87% to +7.54% (demonstrated).
- [local: Turrican II snapshot] A CALL wrapper round the attribute pass moved its PUSH BC on the stack; the snapshot hooks the next CALL and tail-jumps (demonstrated).
- [local: Turrican II stubs] A stub reads its displaced operand from its own copy: the site holds the JP (observed).
- [local: Turrican II copier] The copier run from the hook leaves its saved SP, source operand and HL' as this build's: put back, R from its M1 count (74).
- [local: Turrican II harness] RZX fetch frames: a JP for a JP counts its fetch; a frame ending inside hook code is finished first (observed).
- [doc docs/NXC_PATCHES.md §4. Cheats] A tape target's fix off takes trainer POKEs only in the start's machine banks: the trainer byte is bank 5's 0x4040 (overwritten before any read), copied to the hooks at boot (demonstrated: four selections).
- [local: Turrican II world 2] m24 and m24_wide are n24's layout at byte columns; their edge variants skip only columns outside 2-29 (observed: every call decoded).
- [local: Turrican II pacing] One interrupt an update: in a busy scene the original's longest interrupt gap is its update time, so one lost frame shows on the gap check as +20 ms (2.2, demonstrated).
- [local: Turrican II messages] The text printer prints an opaque band over the last pass's figures and tail-jumps to the copier: a snapshot in the message loop and a present at that JP keep the sprites on, without sprite pixels in the band (place from the printer's variables, checked against its own writes: 678 pixels; control caught).

## Technique use
- detect.pacing-structure: helped (tools/probes/pacing_census.py: one interrupt per update, slack distribution).
- detect.gameplay-screen-readers: helped (no game read of figure pixels; data rows 16-23 found).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: one ink per figure; here each cell has its own colour byte.
- patch.whole-altrom-image: helped (ROM 1 has code at 0x386E: the image is 128-1.rom whole).
- patch.preserve-r: used (every hook sets R as the original; a delta one off is caught).
- patch.pace-limiter: used (the copier window waits out the original copier's time).
- patch.display-atomic-switch: used (hidden pattern half, then attributes and the copy below the play area).
- patch.attribute-shadow: used in a form (the scenery's attributes kept at the snapshot for the copy).
- verify.frame-layer-capture: helped (nexclash.flicker: no out-of-step, vanished or one-frame frames).

## Friction
- reuse: [kb lesson.lockstep-count-hook-instructions-out: Next memory model, zero-cost hook code] The harness stays per engine; hlib_speed, hlib_pace and hlib_dma reused unchanged.
- retries: [kb lesson.ld-a-i-simulator-int-active: a simulator built without int_active 0 released HALT itself] Diverged at frame 26 until both used int_active 0. Step 2: six pace builds in JNext before the HALT hook.
- environment: [none: venv, tap2sna, JNext, OverSpec and the card image worked (NEXCLASH_JNEXT_CARD set by hand); CSimulator run(stop) did not stop]
- hand-rolled: [backlog C2 #48] Writer attribution and per-site run counts needed a hand-written replay (`tmp/probes/dyncheck.py`).
- scratch: [local: Turrican II run folder] Probes stay in the run folder (tmp/probes, tmp/r4: pack.py, os_play.sh, run_v.sh): they key on this game's sites.

## Stage log
- 2026-11-29: stages 0 and 1 (about 2 hours, 120 tool calls), stopped for Q1; the owner's answer, groundwork (1 hour).
- 2026-11-29: BRIEF-2 step 1 (block service, installer, locator, harness), about 4 hours, about 150 tool calls; stopped before step 2. Whole-module reads: Double Dragon's module and asm (the model for the tape service).
- 2026-11-29: BRIEF-3 step 2 (world 1 clash fix, harness, pacing, test copy), about 4.5 hours, about 330 tool calls; stopped before step 3. Whole-module reads: this engine's own modules only.
- 2026-11-29: BRIEF-4 step 1 (messages over the figures, trainer byte, NXC 0.9-test, OverSpec) and world 2, about 3.5 hours, about 190 tool calls. Whole-module reads: none.
