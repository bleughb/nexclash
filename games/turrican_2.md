# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 2 (build), step 1 of BRIEF-2 done   State: block service, installer and locator proven (below "Stage 2 step 1"); the installed hooks are transparent trampolines; no renderer, pacing, record, engines.py line or .nxc yet
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX target, turrican_2_start.z80, 13 RZX)    Branch: add-turrican-2    Commit: 151a966c + uncommitted: nexclash/turrican_2.py, nexclash/turrican_2_verify.py, asm/turrican_2_hooks.asm, docs/profiles/turrican_2.json, this file
Checks: step 1 as below (locator 11/11 levels; boot; 5,000-frame route; 12 recording-chain loads; 12 x 1,500-frame level runs; unit 54 + negative control; JNext boot to play)
Pending user answers: none
Start with: BRIEF-2 step 2 (world 1: levels 1.1 and 1.2): plot hooks replacing the trampolines, the present at the copier call, sprites off at the wipe entries and the text printer, pacing at the halt site; plan in "Step 2 plan" below
Read: PLAYBOOK stage 2, docs/ENGINE_CONTRACT.md, cards patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter (K windows), patch.work-in-timed-gaps, patch.preserve-r; nexclash/turrican_2.py (level_layout, level_pokes), nexclash/turrican_2_verify.py (route, transition)
Open: "What is missing" items 2 (plot hooks, present) to 4 below

Evidence and probe scripts: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (survey-full/, tmp/probes/, tmp/fl2/, tmp/preview/). Owner previews: `/home/jon/nxc-test/Turrican II 1.0 test/`.

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The original release and the patch target. BASIC `LOAD ""CODE: RANDOMIZE USR 49152`, a 50-byte loader at 49152, then 12 headerless blocks with flags 1 to 12: the main block (flag 1, 15,414 data bytes: title, ending, name entry) and the 11 levels (flags 2 to 12: 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1, 4.2, 5.1, 5.2; matched to the recordings' start RAM, 88-94% equal). The ending reloads flag 1. (Round 1 wrote "levels 1 to 10 and the ending at flag 12": wrong.) The recordings were made from this tape. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape (`tur2di` loader, level blocks 20 bytes longer, data differing from the TZX). Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats" below). |
| ...[128K][end].z80 | 962e1684be13136d308b2ecd95351144 | The end of the game, not a start (brief). |
| ...[128K].slt | eb8d437210c865c7e6d9ba1e78ebff73 | A level-loader snapshot format; not used. |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | see the run folder | 13 recordings, 186,538 frames, all 128K, no desync. |
| turrican_2_start.z80 | 52d99942c924d1c88a61dd08037bee6e | The build's start: SkoolKit 10.1 tap2sna's simulated 128K `LOAD ""` of the TZX, stopped at the main block's unpacker (PC 0x5DC0; `turrican_2.make_start` reproduces it). Zeroed RAM, the tape's BASIC, loader and main block, and 663 bytes of the ROMs' own state (system variables, 0x5B00-0x5BFF, bank 7). |

Neither tape holds a SCREEN$ block: the loader clears the screen and the title is drawn by the game. There is no loading picture for build_screen.

## Tape and packaging

The game loads every block with ROM LD-BYTES to 0x5DC0 (DE 0xBFFF) through a 64-byte stub it copies to 0x4001, with the wanted flag at 0x4000 (title code 0x9CC9, level end 0x6AC3 in level 1). Each block starts with the same 14 bytes: copy its 129-byte unpacker to 0x4000 and jump there. The unpacker moves the block to the top of RAM, unpacks it (literal runs, zero runs, byte runs and generated `LDI` pairs), copies the 30 saved state bytes from 0x4800 to 0x5DC0, sets the time to 600 and jumps to the block's start (main 0x9A7C, 1.1 0x5DF0, 1.2 0x9138, 2.1 0x91FE, 2.2 0x92B3, 3.1 0x5FDF, 3.2 0x8E2A, 3.3 0x6EAB, 4.1 0x67DA, 4.2 0x6E0A, 5.1 and 5.2 0x739A). The level 1 block matches the 1.1 start RAM with its move half done. The main block unpacks from 0x8000: its decoder runs past 0xFFFF and stops on the ROM's first byte (0xF3), so a host unpack needs the ROM mapped (`turrican_2.unpack`). The stub ignores the carry and retries on NZ: after an over-long load LD-BYTES has stored the checksum byte as data and returns NC with Z set (IX = 0xE582 at the 1.1 start: data plus checksum).

Every level block is a separate assembly of the engine: the same routines at other addresses (the locator below finds them), two forms of the copier. Constant in all 11: the back buffer (bank 0, pixels 0xC000-0xCFFF in screen layout, attributes 0xD000-0xD1FF), the state at 0x5DC0-0x5DDD, bank 0 at 0xC000 (no level writes 7FFD; the main block's 128K test does).

The game asks for the tape again on a continue (REWIND TO START OF LEVEL: the level's block) and after a game over (REWIND TO START OF TAPE: flag 1). Packaging: blocks served by flag from NEX pages filled from the player's TZX, hooks installed at the unpacker's handover, no game code in the patch (step 1).

## Recordings and coverage

Each level recording starts after its block arrived (1.1 inside the unpacker at 0x407A, the others at the level-start screen, PC 0x003A in IM 1) and ends waiting in LD-BYTES for the next block; the brief's "includes the tape load" did not hold. Intro: title to START TAPE; Ending: STOP TAPE, end text, name entry, title. Not recorded: the loads, a game over, CONTINUE YES NO, TIME OUT, a second game (step 1's scripted route reaches them). Survey coverage gate passed in all 13 (31 screen-writing routines; three unreached CALL sites: intro and ending attribute fills and a 152-byte text printer). The "loader snapshot" warning on 10 starts is wrong (BRIEFING C2 #42).

## Engine (stage 1 observations, basis observed unless marked)

- Update loop (1.1 0x601F): about 40 calls, `EI; HALT; DI` at the limiter (0xF051 from 0x607C), a 360-loop delay, the copier (0xEFB1 from 0x60A6). One interrupt per update (ROM IM 1, IY = 0x5C3A); otherwise interrupts off.
- Scenery: a tile pass (1.1 0x6137) redraws all 3,584 visible play-area bytes each update before any figure (min 3,584 in 681, 647, 572 updates of 1.1, 3.2, 4.1); the attribute pass (0x9EEF) rebuilds the attribute buffer from the map.
- Figures, drawn into the buffer after the tile pass at byte (or 4-pixel, the `_n` kinds) x positions: masked plotters (`AND (HL); OR r; LD (HL),A`) for the player (24 x 32, a mirrored path rewriting its own `OR n`), 16 x 16 with edge variants, 24-line figures, shots and small round shots; opaque 16 x 16 objects (`LD A,(BC); LD (HL),A`). Object slots: eight 5-byte records walked by a dispatcher (1.1 0xADB5).
- Own colour: after a 16 x 16, 24 x 24 or large draw the plotter writes the figure's colour bytes (one per cell, stored after the graphic) into the attribute buffer as ink: `(attr AND 0x38) OR colour` (16 x 16: skipped for colour 0 or white paper) or `(attr AND 0xF8) OR colour` (24 x 24). The player, ship and shot plotters write no attribute.
- Readers: the buffer is read only by the plotters' mask reads, the colour code's paper test and the copiers; screen memory only in rows 16-23 (game data under the HUD) and once the whole screen (0x61AC). No game logic reads figure pixels.
- Copiers: 28 bytes x 128 lines and 28 x 16 attributes with `LDI` after the HALT; a block copier (1.1 0xF5E7) draws the level wipes (entries 0xF554, 0xF562).
- Sound: AY writes in the update (1.1 0x5EFD); a beeper path (0x5F3F) for 48K.
- Messages into the play area with the ROM font (1.1 0xBD35): TIME OUT, GAME OVER, CONTINUE YES NO, START / STOP TAPE, REWIND TO START OF LEVEL / TAPE.
- Game options: the control method only (keyboard, Sinclair 1, Kempston). No colour or attribute setting.

## Figure colours (the 2026-11-29 rule)

Census over the 11 level recordings (181,859 frames, 29,643 updates; `tmp/probes/figlayer.py`): masked or opaque buffer writes are figure bytes; attribute writes by the same draw call are its own colour.

| Figure kind | Draws | Cells | Own colour |
|---|---:|---:|---|
| Enemies, objects, bosses (16 x 16, 24 x 24, large, opaque) | 86,483 | 552,581 | 509,768 cells (92.3%) get the game's own colour; the rest are colour-0 or white-paper cells |
| Player (24 x 32, 8 levels), ship (world 3), player's shots, small round shots | 41,426 | 330,032 | none |

The player has no colour of its own: it takes the ink of the scenery cell under it. 9 inks in 70 captures, often two or three at once (preview "Player colour in the original.png"). Hence Q1.

## Design (standing decisions applied; Q1 answered)

1. Every figure a sprite, from every caller of every plotter: player and ship, shots, enemies of all sizes with their edge variants, large figures, opaque objects, explosions and pickups drawn by the same plotters.
2. Scenery tiles, HUD, score and the printed messages stay on the ULA.
3. Depth: the game's draw order (later in front); figures in front of scenery (the tile pass completes first). A few updates write scenery bytes after a figure byte (6, 1 and 3 updates; at most 96, 343 and 96 bytes): classify in stage 2.
4. Colours: the figure's own colour per cell where the game gives one. A cell the game leaves uncoloured (colour 0, or white paper) takes that figure's own colour from its other cells. Figures with no colour at all: Q1.
5. Black lines: pixels the mask clears inside a figure are opaque black; the rest transparent; no outline added.
6. Messages over the play area and the level wipes: sprites off while up.
7. Pace ORIGINAL; DivMMC automap off; the 128-sprite start.

**Q1 answered 2026-11-29: option 2** (of: one colour, a colour per type, a painted sheet). The player and the world 3 ship bright white with their black detail; the player's shots and the small round shots bright yellow; enemies, bosses and objects keep their own colours. Previews: `World 1.png` to `World 5.png` in the owner's folder.

## Feasibility (stage 2 inputs)

- Pacing (1.1, 1,038 updates, `tools/probes/pacing_census.py --update 0x601F --limiter 0xF051`): one interrupt per update; T per update median 329,063 (290,528 to 478,029); slack before the interrupt min 62 T, p10 6,810, median 38,290. Added work of 0.5, 1, 2, 5 or 10 ms would slip 2.6, 4.6, 10.3, 20.9 or 42.0% of updates. Hooks run at 28 MHz and wait for the original's time (patch.pace-limiter).
- Renderer: the buffer is rebuilt each update (no save or restore, no XOR), so pixel ownership is not needed; the game's buffer and attribute buffer keep every original write (patch.attribute-shadow); present in one switch at the copier (patch.display-atomic-switch); patterns from a per-level atlas built at the handover (Hysteria lesson). Plan: "Step 2 plan" below.
- Memory: banks 1, 3, 4, 6, 7 are never used by the game; no hook data in screen memory (rows 16-23 hold game data; 0x4000 and 0x4800 serve the loader).
- DMA: zxnDMA for pattern uploads and the scenery copy, CPU fallback; DDMA's 2D copy not needed for straight blocks. Measure both with the whole hooks (docs/DDMA.md).

Patch plan (docs/techniques/index.json): eligible patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, patch.iff-safe-read (hooks inside DI code), detect.tracked-unit, verify.update-locked-pace, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (no XOR drawing), patch.pixel-ownership (no persistent merge), patch.ink-rectangle-sprites as is (several colour cells per figure, not one ink).

## Stage 2 groundwork (2026-11-29)

**Tape by flag, proven in the simulator** (`tmp/probes/route.py`, round 1): from the Intro start, a free run with ROM LD-BYTES served by flag reached level 1, continue, game over and a second game; loads asked for 2, 2, 1, 2. Step 1 repeats it with the NEX's own service (below).

**Two pacing regimes.** Worlds 1-3 halt once per update (1.1: 2,843 interrupts in 14,591 frames); worlds 4-5 never halt in play (4.1: 836 of 837 updates without an interrupt, median 400,836 T). There hooks must stay under about 2% of an update (8,000 T) or run inside timed windows (patch.pace-limiter K windows); in 1.1-3.3 the 360-loop delay after the HALT (9,360 T) is a timed gap for the present (patch.work-in-timed-gaps).

**Renderer model with the owner's colours** (`tmp/probes/cross_strip.py`, 19 updates of 1.1): the player stays bright white with black detail across sky, waterfall and rock (scenery with the figure writes undone, ink from the figure's own pixels, opaque black where the mask clears). Host render only.

**What is missing (in build order).**
1. Done in step 1 (below): the locator, the LD-BYTES service, the installer.
2. Hooks: plot hooks that note each draw (replacing the step 1 trampolines at the plotter heads); a present at the copier call that shows the scenery-only buffer and attributes on the ULA and the figures as sprites in one switch; sprites off at the wipe entries and the text printer.
3. Pacing in both regimes (the halt site is found and checked, not patched yet), preserve-R in every hook, and the timed-gap present in worlds 1 to 3.
4. Record, engines.py line, `auto`/`verify`/`unit_tests` names; the NXC from the TZX (tape table: the start, the block pages, the poke page and hook page as sites; trainer bit through the installer); verify against all 13 recordings plus the flash-tape route; stamp; pace, soak and flicker; OverSpec play from the nxc menu; the test copy.

## Stage 2 step 1: block service, installer, locator (2026-11-29, BRIEF-2)
Full tables and the cross-check details: run folder `REPORT-round2.md`.

**Build.** `turrican_2.build(start, tzx, nex)`, NEX MD5 51c35d4e82bbdca0700ec0699ad45b89 (deterministic). Alt ROM image 1 is 128-1.rom whole (the recordings' ROM): the low half (page 18) with LD-BYTES (0x0556) sent to `ld_bytes`, the upper half the hook page (page 21, RAM in slot 1 in play). The hook page starts as the ROM's 0x2000-0x3FFF; hooks only in 0x2000-0x37FF (code, trampolines 0x2800-0x33FF, stack, register block); 0x3800-0x3FFF stay the ROM's: IM 1 runs 128-1.rom's keypad scan at 0x386E-0x3A70 and the game reads ROM bytes there (1.2, 3.2). Poke lists in page 19; the 12 blocks, each from its own 8K page, in banks 16-40. `keep_printer_buffer` (128K ROM state at 0x5B00).

**Service `ld_bytes`.** Maps the hook page into slot 1 first (the main block's 128K test writes 7FFD, which on the Next sets MMU0/1 back to ROM), copies the flag's block (data, then its checksum byte) through slot 0 at 28 MHz, keeps the block's handover target and points the block's handover JP (0x5E43, copied to 0x4074) at the installer, returns as LD-BYTES after an over-long load (IX and DE past the checksum byte, A = 0, Z, NC, border from BORDCR, EI). No block for the flag: NZ, the stub asks again.

**Installer.** From the unpacker's 0x4074: maps its page, restores 0x4075, applies the flag's list (`n, addr, bytes`; `0x80+n, mask, ...` when `options AND mask`: the trainer), jumps to the block's start, registers as the unpacker left them. Main's list restores its JP target at 0x5E43.

**Locator `level_layout`** (bytes checked by `check_sites`; 16-bit operands wild): load stub; copier (two forms) and its call; HALT limiter, halt site, loop halt call and 360-loop delay (1.1-3.3 only: the two regimes); tile, scroll and attribute routines from the wipe's tail and the loop's attribute pass call; wipe in, wipe out, wipe block copier; text printer (three forms); digit counter (= the archive POKE in 11/11); plotters by 18 signatures in 15 kinds (player x3, ship x3, shot, small, small_n, m16, m16_left, m16_right, m24, m24_wide, n24, n24_wide, o16, o16_n), none claimed twice, every masked write inside a found plotter. 96 plotters (8 or 9 per level): the census's 87 plus 9 no recording called. 13 replays: no game write to a site byte; every site ran except those 9 plotters and 3.2's wipe in. LD A,R runs in 8 levels (R matters). 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): its reads of 0x2000-0x3FFF are dead.

**Installed in step 1.** Trampolines at every site step 2 will hook (copier call, attribute pass call, plotter heads, wipes, text printer, delay: 14 or 15 per level) and the trainer byte (mask 1). The halt site is found and checked, not patched.

**Results** (harness: hook code counts no T-states and no R steps, the displaced original instructions count; every frame's registers, R included, and all 128K RAM compared, the installed site bytes aside):

| Check | Result |
|---|---|
| Boot via the stub, with and without NEXLOAD | registers and RAM equal to the start (redirect and tail aside) |
| Route from the boot: title, 1.1, time out, continue (load 2), game over (load 1), title, second game (load 2) | 5,000/5,000 frames equal; loads at the original's frames |
| From each recording's end through load, unpacker, installer and the next level, no input | 12 x 1,500 frames: 17,999 equal; 1 frame (1.2 frame 230) ends inside the junk table: 4 dead registers, all RAM equal |
| Recording chain: each recording's end through the NEX's own load and installer, against the next recording's first state | 8/12 equal in all RAM; Intro -> 1.1 equal at the handover (registers too); 1.1 -> 1.2, 2.2 -> 3.1, 3.1 -> 3.2 do not chain (other lives, score): with the next recording's state bytes put in 0x4800, 3, 3, 0 bytes (that copy's time digits) |
| Unit | flags 1-12 served (slot 1 RAM and ROM) 24, flags 0/13/255 refused 6, installer x trainer off/on 24; negative control fails as it must |
| JNext 1.1.104, NextZXOS, NEXLOAD | boot, title, Kempston, load 2 at F1598, installed, 1.1 plays |

Not covered: real hardware; input after a recording's end; step 2.

**Step 2 plan (world 1).** Order probe (3,000 frames of 1.1, 3.1, 4.1): every plotter call in play comes after the loop's attribute pass call, except rare draws the tile pass then covers (1.1: 18, 3.1: 9, 4.1: 18): reset the draw list there. At the attribute pass call copy 0xC000-0xD1FF to a page; plot hooks record kind, graphic, x, y, colour cells; at the copier call map that page at 0xC000 for the copier (it reads only the buffer) and show the figures as sprites from a per-level atlas built by the installer; hide sprites at wipe in, wipe out and the text printer; pace at the halt site and the delay. Each hook keeps R and replaces a trampoline in `level_pokes`, so the step 1 harness keeps checking the game state.

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). In play from frame 5,000 of each level, 1,500 frames with P held: without the POKE the time fell in 11/11 levels and the lives in 4; with it the time and lives held in 11/11, extra lives still counted (4.1: 17 to 19) and the specials still reset at a death (3.2: 04 to 03). It does not cover the energy bar: the player still dies, but keeps the life. Keep it as one trainer, "Infinite lives, time and specials", applied to each level's code as it loads (a POKE for one level hits other code in the others). New cheats for stage 2: infinite energy, and time, lives and specials as separate switches.

## Hardware checklist (for the first build)
Cold boot from NextZXOS with the TZX; the first load and every level load, a continue and a game over with their rewind prompts; the player and ship in the chosen colour over every kind of scenery, with no colour change; enemy colours per cell; black lines, no outline; the level wipes and messages with no sprites left; AY sound and pace in a busy fight; tearing at the top of the play area; trainers off and on across a level load.

## Round reports
- Round 1 (2026-11-29, first brief; REPORT.md could not be written): stage 1 stopped for Q1; then the owner's answer (option 2) and the stage 2 groundwork above (tape-by-flag route, renderer model, the two pacing regimes). No engine code.
- Round 2 (2026-11-29, BRIEF-2; report also in the run folder's REPORT-round2.md): step 1 done and proven ("Stage 2 step 1"); stopped cleanly before step 2 (the world 1 renderer: plot capture, present, sprites off, pacing), which was not started in code. No test copy: nothing yet changes what the player sees.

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
- [local: Turrican II 1.2] 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): its reads of 0x2000-0x3FFF are dead; a frame ending there shows 4 dead registers (observed: 1 frame in 18,000).

## Technique use
- detect.pacing-structure: helped (tools/probes/pacing_census.py: one interrupt per update, slack distribution).
- detect.gameplay-screen-readers: helped (no game read of figure pixels; data rows 16-23 found).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: one ink per figure; here each cell has its own colour byte.
- patch.whole-altrom-image: helped (the 128K game's ROM 1 has code at 0x386E: the build's image is 128-1.rom whole, so IM 1 stays self-consistent).
- patch.preserve-r: used (R compared in every harness frame; LD A,R runs in 8 levels; the step 2 hooks need it).

## Friction
- reuse: [kb lesson.lockstep-count-hook-instructions-out: Next memory model, zero-cost hook code] nexclash/turrican_2_verify.py stays per engine; the method is in the kb lesson.
- retries: [kb lesson.ld-a-i-simulator-int-active: a simulator built without int_active 0 released HALT itself] The machines diverged at frame 26 until both used int_active 0; counting all of 0x2000-0x3FFF as hook time drifted R.
- environment: [none: the pinned venv, tap2sna, JNext and the SD card image worked; the CSimulator run(stop) did not stop, the Python simulator was used]
- hand-rolled: [backlog C2 #48] Writer attribution and the per-site run counts again needed a hand-written replay (`tmp/probes/dyncheck.py`).
- scratch: [local: Turrican II run folder] Probes stay in the run folder's tmp/probes (dyncheck, order, kinds, maskscan, jnext_route): they key on this game's sites.

## Stage log
- 2026-11-29: stages 0 and 1, about 2 hours, about 120 tool calls, no owner round yet; stopped for Q1.
- 2026-11-29: owner answered Q1 (option 2); stage 2 groundwork, about 1 hour, about 40 tool calls; stopped before engine code.
- 2026-11-29: BRIEF-2 step 1 (block service, installer, locator, harness), about 4 hours, about 150 tool calls; stopped before step 2. Whole-module reads: Double Dragon's module and asm (the model for the tape service).
