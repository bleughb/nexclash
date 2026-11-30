# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 2 (build), step 2 of BRIEF-2 done (world 1 with the clash fix, BRIEF-3)   State: world 1 (the tape's levels 1.1 and 1.2; the tape has no 1.3) plays with the fix; levels 2.1 to 5.2 get only the trainer byte and play as the original; owner test copy made (bare NEX); record written without a rebuild recipe (no engines.py line, no selftest stamp yet)
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX target, turrican_2_start.z80, 13 RZX)    Branch: add-turrican-2    Commit: 986d4949 + uncommitted: nexclash/turrican_2.py, nexclash/turrican_2_verify.py, asm/turrican_2_hooks.asm, docs/profiles/turrican_2.json, docs/records/turrican_2.json, docs/kb/lessons/added-hook-time-costs-whole-frames.json, this file, generated views
Checks: "Stage 2 step 2" below (both world 1 recordings and the scripted route in lockstep with every present's picture checked; unit 9 cases + 3 negative controls; JNext pace +0.51% and flicker clean)
Pending user answers: none (the owner's test of world 1 on the Next is the next input)
Start with: BRIEF-2 step 3: worlds 2 and 3 (m24 kinds, the world 3 ship plotter, the stored-form copier in 3.1 and 3.3, 3.3's message loop), then 4 and 5 (no HALT: the copier window repays the hooks' time, patch.pace-limiter)
Read: this file's "Stage 2 step 2" and "## Open"; asm/turrican_2_hooks.asm head comment; nexclash/turrican_2.py level_pokes; nexclash/turrican_2_verify.py RefModel, rzx_check, route, unit2
Open: "## Open" below

Evidence and probes: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (survey-full/, tmp/probes/, tmp/r3/). Owner's folder: `/home/jon/nxc-test/Turrican II 1.0 test/`.

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The original release, the patch target, the recordings' tape. A 50-byte loader at 49152, then 12 headerless blocks: flag 1 the main block (15,414 bytes: title, ending, name entry), flags 2 to 12 the levels 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1, 4.2, 5.1, 5.2. The ending reloads flag 1. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape (`tur2di` loader, other data). Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats" below). |
| ...[128K][end].z80 | 962e1684be13136d308b2ecd95351144 | The end of the game, not a start. |
| ...[128K].slt | eb8d437210c865c7e6d9ba1e78ebff73 | Not used. |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | see the run folder | 13 recordings, 186,538 frames, all 128K, no desync. |
| turrican_2_start.z80 | 52d99942c924d1c88a61dd08037bee6e | The build's start: tap2sna's 128K `LOAD ""` of the TZX to the main block's unpacker (PC 0x5DC0; `make_start`): the tape's BASIC, loader and main block and the ROMs' own state. |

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
- Own colour: after a 16 x 16, 24 x 24 or large draw the plotter writes the figure's colour bytes (one per cell, stored after the graphic) into the attribute buffer as ink: `(attr AND 0x38) OR colour` (16 x 16: skipped for colour 0 or white paper) or `(attr AND 0xF8) OR colour` (24 x 24). The player, ship and shot plotters write no attribute.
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
- Pacing (1.1, `tools/probes/pacing_census.py`): one interrupt per update, median 329,063 T an update; slack before the interrupt min 62 T, p10 6,810, median 38,290 (step 2's own count over the whole recording: p1 1,807, p5 4,496).
- Renderer: the buffer is rebuilt every update (no save, restore or XOR): no pixel ownership; the game keeps every write; one present per update at the copier.
- Memory: banks 1, 3, 4, 6, 7 unused by the game but compared; the hooks use page 21 and bank 42.
- DMA: zxnDMA for the attribute snapshot (CPU fallback); patterns by OUT from the conversion tables; DDMA not needed.

Patch plan (docs/techniques/index.json): patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula, patch.xor-shadow, patch.pixel-ownership, patch.ink-rectangle-sprites.

## Stage 2 groundwork (2026-11-29)
Round 1 proved the tape by flag in the simulator (loads 2, 2, 1, 2 through continue and game over), found the two pacing regimes (worlds 1-3 halt once per update; worlds 4-5 never halt in play: 4.1, 836 of 837 updates, median 400,836 T) and drew the owner's colours on a host model (`tmp/probes/cross_strip.py`). Build order: step 1 (tape service, installer, locator), step 2 (world 1), step 3 (worlds 2-5), step 4 (full verify, NXC, release).

## Stage 2 step 1: block service, installer, locator (2026-11-29, BRIEF-2)
Details and tables: run folder `REPORT-round2.md`. The alt ROM image is 128-1.rom whole (the recordings' ROM) with LD-BYTES (0x0556) sent to `ld_bytes`; the hook page (page 21) is RAM in slot 1 and keeps 0x3800-0x3FFF as the ROM's: IM 1 runs a keypad scan at 0x386E and the game reads ROM bytes there (1.2, 3.2). Every hook entry maps it first: the main block's 128K test writes 7FFD, which on the Next sets MMU0/1 back to ROM. `ld_bytes` serves any block by flag from NEX pages (banks 16-40) at 28 MHz and returns as LD-BYTES after an over-long load; it points the block's handover JP at the `installer`, which applies the flag's poke list (sites, stubs, parameters; trainer entries under the options mask) and jumps to the block's start. `level_layout` finds every site in each level's own assembly by pattern with its bytes checked (`check_sites`): 96 plotters in 15 kinds, the copier (two forms), limiter, delay, passes, wipes, text printer, the digit counter (= the archive POKE in 11/11). Step 1 harness: hook code counts no T-states and no R steps, the displaced original instructions count; boot equal with and without NEXLOAD; route 5,000/5,000 frames; 12 x 1,500 frames from the recording ends, 17,999 equal; Recording chain: each recording's end through the NEX's own load and installer, against the next recording's first state: 8/12 equal; 54 unit cases; JNext boot to play.

## Stage 2 step 2: world 1 with the clash fix (2026-11-29, BRIEF-3)
Full text, tables and pace history: run folder `REPORT-round3.md`. World 1 on the tape is 1.1 and 1.2 (no 1.3 block).
Builds (deterministic, `build(start, tzx, nex, fix_on, options)`): fix 80205437025de83fa6cd9d6f5ebb672c, trainer on
9c6215c159f2e3676e37ac2d0766fec1, plain control (fix_on=()) be126f1d6cc5c94b98dcbbd19cce6979. FIX_ON = (2, 3); the other
levels' lists hold only the trainer byte.

**Hooks.** Plot stubs (one per plotter, written by the installer; the player's at its mirror test, where DE holds the
graphic and SP the row) note kind, row, column, graphic, mirror and the o16 colour byte (48 entries), at 28 MHz,
never writing below the game's SP. The snapshot at the CALL after the attribute pass (update loop and message loop)
copies the 512 attribute bytes to the hook page by zxnDMA (LDIR before core 3.0) and tail-jumps to the CALL's target.
The present (copier call, and the text printer's JP to the copier) converts the noted figures into the hidden 4-bit
pattern half, waits for the beam on lines 128-296, writes up to 64 sprites, runs the game's copier at 28 MHz with its
attribute source pointed at the scenery copy (operand, saved SP and HL' put back after), then waits out the original
copier's 5,709/16 lines (JNext). Wipes: sprites off and the original screen attributes back. The HALT hook (update
loop's limiter call) compares the hooks' measured time with the lines since the interrupt (line 248): where the
original caught the interrupt the hooks ran past, a one-shot line interrupt lets the limiter's own EI; HALT take it
at once. Every hook sets R as the original at its return.

**Colours.** Palette 0 from the ULA inks (1 black, 2-8 inks, 9-15 bright inks). Player bright white, laser and small
round shots bright yellow; m16 and n24 figures their colour bytes per cell (m16: 0 = not written, the figure's first
non-zero colour; n24: 0 = black, the byte's own bright, not the scenery's), o16 boxes their byte; none at all: bright
white. The red arrow shot is an m16 figure with its own red.

**Verification** (`turrican_2_verify.py`; run folder tmp/r3/final2, final, pace). NEX (Next model with sprites and DMA)
against the original, same input, every frame: registers with R, PC, all 128K RAM; documented exceptions only (site
bytes; screen attributes while a present shows the scenery's; inside the present's copier its saved SP, source
operand and moved source pointer, R, SP, LDI's flag bits 3 and 5; 1.2's dead table registers). At each copier return
the attribute rows and the sprite layer against `RefModel` (the design read from the original's plot calls), and no
sprites wherever the reference has none.

| Check | Result |
|---|---|
| 1.1 recording (RZX fetch frames, from inside the unpacker) | 14,457/14,457 frames equal; 2,571 presents, 2,433,798 sprite pixels, 0 wrong |
| 1.2 recording | 17,381/17,381 frames equal; 2,969 presents, 3,542,122 pixels, 0 wrong |
| Scripted route from boot: 1.1, TIME OUT, GAME OVER, CONTINUE YES, no continues, title, TODAY'S BEST, second game, CONTINUE NO | 9,800/9,800 equal, loads 2, 2, 1, 2, 1 on the same frames; 802 presents, 532,057 pixels, 0 wrong; 5,341 sprite-off frames clean |
| Chains through the NEX's loads | Intro -> 1.1: the redirected JP only; 1.1 -> 1.2: 3 bytes (that copy's time digits); 1.2 -> 2.1 (no fix): 0 |
| Unit | boot both ways; 24 served, 6 refused, 24 installs; full and open draw lists; 64-sprite cap; HALT hook both ways (interrupt path equal to the original's but R); snapshot without DMA |
| Negative controls | wrong list, R delta one off, player colour, attribute source not switched: each caught |
| JNext pace, trainer builds, 1,500 updates | +0.51% (quiet +1.10%, busy +0.28%), interrupt gap 162.1 ms both, no warning |
| JNext flicker, 300 frames | 0.98 picture changes an update (original 1.27); 0 out of step, vanished, blinks, transients |

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). In play from frame 5,000 of each level, 1,500 frames with P held: without the POKE the time fell in 11/11 levels and the lives in 4; with it the time and lives held in 11/11, extra lives still counted (4.1: 17 to 19) and the specials still reset at a death (3.2: 04 to 03). It does not cover the energy bar: the player still dies, but keeps the life. Keep it as one trainer, "Infinite lives, time and specials", applied to each level's code as it loads (a POKE for one level hits other code in the others). New cheats for stage 2: infinite energy, and time, lives and specials as separate switches.

## Hardware checklist (world 1 test build)
Open "Turrican II clash fix world 1.nex" from the NextZXOS browser (no tape needed). Title, control menu (3 Kempston),
the first load and every later one; walk 1.1 across the sky, the black trees, the red rock and the waterfall: the
player bright white with black detail, never another colour; laser and small round shots bright yellow; enemies and
pickups in their colours cell by cell, black lines, no outline; the top of the play area while it scrolls (no
tearing); TIME OUT, GAME OVER and CONTINUE YES NO sliding in with the sprites on, the block wipes with none left over;
1.2 after 1.1, 2.1 after 1.2 in the original colours with no sprite left; AY sound and pace in a busy fight; the cheat
build across a level load (lives and time held).

## Round reports
- Round 1 (2026-11-29, first brief; REPORT.md could not be written): stage 1 stopped for Q1; then the owner's answer (option 2) and the stage 2 groundwork above (tape-by-flag route, renderer model, the two pacing regimes). No engine code.
- Round 2 (2026-11-29, BRIEF-2; report also in the run folder's REPORT-round2.md): step 1 done and proven ("Stage 2 step 1"); stopped cleanly before step 2 (the world 1 renderer: plot capture, present, sprites off, pacing), which was not started in code. No test copy: nothing yet changes what the player sees.
- Round 3 (2026-11-29, BRIEF-3; run folder REPORT-round3.md): step 2 done ("Stage 2 step 2"): world 1 with the fix, verified, the owner's test copy (bare NEX, cheat off and on, captures); step 3 not started.

## Open
- The NXC: the .nxc from the TZX with the trainer on its menu and a fix-off mode that still serves the tape (Double Dragon's plain support) is step 4; the owner's copy is a bare NEX.
- Message text passes behind a figure it crosses while a message slides in (the original draws it over the figure): sprites clipped where the text is would fix it.
- R after the HALT differs on hardware by the hooks' time / 4 (the HALT's own NOPs); random choices after a wait can differ from the original's.
- In scenes where the original waits under a line before its interrupt, the build still loses a frame now and then (worst window +7.54%).
- Worlds 2-5 (step 3): the m24 and m24_wide colour layout is a placeholder in the kinds table; the ship plotter has no stub; 3.1 and 3.3 use the stored-form copier and 3.3 another message loop.
- New cheats (infinite energy; time, lives and specials apart) are step 4.

## Lessons
- [local: Turrican II levels] Each tape level is a separate assembly: every site and archive POKE has 11 addresses; the copier has two forms; 18 plotter signatures in 15 kinds cover every masked write; 9 of 96 plotters never ran in a recording (observed).
- [local: Turrican II recordings] Level recordings start after the block loaded and end waiting for the next one; the brief's "include the tape loads" did not hold.
- [backlog C2 #42] The loader-snapshot warning fired on 10 of 13 starts whose PC was in the ROM IM 1 handler (0x003A).
- [kb lesson.figure-own-colour-census: masked writes plus same-call attribute writes] Own colour came from a census of the draw calls, not from the screen.
- [kb lesson.back-buffer-128k-multiload-nex: limit] A multiload whose levels are separate assemblies cannot share one set of sites.
- [local: Turrican II pacing] Worlds 1-3 halt once per update; worlds 4-5 never halt in play: hook time there is slowdown.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question] Design default 4 named the cell ink as the figure colour; the owner's 2026-11-29 rule replaces it.
- [local: Turrican II tape] Flag 1 is the main block and flags 2-12 the levels; the ending reloads flag 1 (round 1's "ending at flag 12" was wrong). Each block jumps to its own start; the main block's decoder stops on the ROM's 0xF3 past 0xFFFF (observed).
- [kb lesson.tape-block-loader-rewind-and-list: served by flag, checksum byte as data, tested against 12 recording continuations] The stub checks LD-BYTES's over-long-load result: IX past the checksum, NC with Z (demonstrated).
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the game's own 128K test, interrupts off] Every hook entry maps its slot 1 page first (demonstrated, simulator and JNext).
- [kb lesson.alt-rom-spare-area-read: 128-1.rom's keypad scan at 0x386E runs in IM 1; 1.2 and 3.2 read 0x3800-0x3DFF] The hook page keeps 0x3800-0x3FFF as the ROM's (observed).
- [kb lesson.nexload-printer-buffer: a 128K start keeps the ROM's state at 0x5B00] keep_printer_buffer; boot check passes with and without NEXLOAD (demonstrated).
- [kb lesson.lockstep-count-hook-instructions-out: tape service, installer and trampolines in all 11 levels] 23,000 lockstep frames with R compared (demonstrated).
- [local: Turrican II 1.2] 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): its reads of 0x2000-0x3FFF are dead; a frame ending there shows 4 dead registers (observed: 1 frame in 18,000). E stays dead until 0x949A or 0x950B reloads DE (step 2: 9 frames in 3,000).
- [kb lesson.added-hook-time-costs-whole-frames: count the hook time; take the passed interrupt at once through a one-shot line interrupt] One HALT an update: about 1,300 T of hooks lost a frame each update where the original waited 484-1,764 T (JNext); the HALT hook cut the worst window from +12.87% to +7.54% (demonstrated).
- [local: Turrican II message loop] The text printer tail-jumps to the copier: a snapshot in the message loop and a present at that JP keep the sprites on while messages slide in (observed).
- [local: Turrican II snapshot] A CALL wrapper round the attribute pass moved its PUSH BC on the stack; the snapshot hooks the next CALL and tail-jumps (demonstrated).
- [local: Turrican II stubs] A stub reads its displaced operand from its own copy: the site holds the JP (observed).
- [local: Turrican II copier] The copier run from the hook leaves its saved SP, source operand and HL' as this build's: put back, R from its M1 count (74).
- [local: Turrican II harness] RZX fetch frames: a JP for a JP counts its fetch; a frame ending inside hook code is finished first (observed).

## Technique use
- detect.pacing-structure: helped (tools/probes/pacing_census.py: one interrupt per update, slack distribution).
- detect.gameplay-screen-readers: helped (no game read of figure pixels; data rows 16-23 found).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: one ink per figure; here each cell has its own colour byte.
- patch.whole-altrom-image: helped (the 128K game's ROM 1 has code at 0x386E: the build's image is 128-1.rom whole, so IM 1 stays self-consistent).
- patch.preserve-r: used (every step 2 hook sets R as the original at its return; the harness counts R in hook code and a delta one off is caught).
- patch.pace-limiter: used (the copier window: hlib_pace_open, tick, wait with the original copier's time).
- patch.display-atomic-switch: used (patterns into the hidden half, then attributes and the 28 MHz copy while the beam is below the play area: 0.98 picture changes an update against the original's 1.27).
- patch.attribute-shadow: used in a form (the scenery's attributes kept at the snapshot; the copier reads them for its copy, the game's buffer keeps every write).
- verify.frame-layer-capture: helped (nexclash.flicker: no out-of-step, vanished or one-frame frames).

## Friction
- reuse: [kb lesson.lockstep-count-hook-instructions-out: Next memory model, zero-cost hook code] nexclash/turrican_2_verify.py stays per engine; the method is in the kb lesson. Step 2 reused hlib_speed, hlib_pace, hlib_dma (row program) unchanged and added a sprite and DMA model to the per-engine harness.
- retries: [kb lesson.ld-a-i-simulator-int-active: a simulator built without int_active 0 released HALT itself] The machines diverged at frame 26 until both used int_active 0; counting all of 0x2000-0x3FFF as hook time drifted R. Step 2: six pace builds in JNext before the HALT hook (lessons above).
- environment: [none: the pinned venv, tap2sna, JNext and the SD card image worked (NEXCLASH_JNEXT_CARD set to the System Next 26.11 card by hand); the CSimulator run(stop) did not stop, the Python simulator was used]
- hand-rolled: [backlog C2 #48] Writer attribution and the per-site run counts again needed a hand-written replay (`tmp/probes/dyncheck.py`).
- scratch: [local: Turrican II run folder] Probes stay in the run folder's tmp/probes (dyncheck, order, kinds, maskscan, jnext_route; step 2: plotlog, decode, slack, calltime, route3, jn_play, jn_route, jn_upd, jn_copier): they key on this game's sites.

## Stage log
- 2026-11-29: stages 0 and 1, about 2 hours, about 120 tool calls, no owner round yet; stopped for Q1.
- 2026-11-29: owner answered Q1 (option 2); stage 2 groundwork, about 1 hour, about 40 tool calls; stopped before engine code.
- 2026-11-29: BRIEF-2 step 1 (block service, installer, locator, harness), about 4 hours, about 150 tool calls; stopped before step 2. Whole-module reads: Double Dragon's module and asm (the model for the tape service).
- 2026-11-29: BRIEF-3 step 2 (world 1 clash fix, harness, pacing, test copy), about 4.5 hours, about 330 tool calls; stopped before step 3. Whole-module reads: this engine's own modules only.
