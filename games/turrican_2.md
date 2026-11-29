# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 2 (build), not started in code   State: design approved 2026-11-29 (Q1 option 2); groundwork below proven in the simulator; no engine module, hooks, record or .nxc yet
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX target, 13 RZX)    Branch: add-turrican-2    Commit: b39e2b3a + this file's uncommitted update
Checks: stage 0-1 as below; flash-tape route (title, level 1, continue, game over, title, second game); renderer model with the owner's colours on 19 consecutive updates; pacing in both regimes (1.1, 4.1)
Pending user answers: none
Start with: the level-layout locator for the 12 blocks (title + 11 levels), from "Stage 2 groundwork" below
Read: PLAYBOOK stage 2, docs/ENGINE_CONTRACT.md, cards patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter (K windows), patch.work-in-timed-gaps, detect.tracked-unit; the Double Dragon engine module on branch add-double-dragon (tape table, block loader, package)
Open: everything in "What is missing" below

Evidence and probe scripts: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (survey-full/, tmp/probes/, tmp/fl2/, tmp/preview/). Owner previews: `/home/jon/nxc-test/Turrican II 1.0 test/`.

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The original release and the patch target. BASIC `LOAD ""CODE: RANDOMIZE USR 49152`, a 50-byte loader at 49152, then 12 headerless blocks with flags 1 to 12: main (15,414 data bytes), levels 1 to 10 (flags 2 to 11) and the ending (flag 12). The recordings were made from this tape. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape: a 613-byte `tur2di` loader at 0xF010 (twice), standard headers, every level block 20 bytes longer, its data first differing from the TZX between byte 3,257 and 22,558 of the block. Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats" below). |
| ...[128K][end].z80 | 962e1684be13136d308b2ecd95351144 | The end of the game, not a start (brief). |
| ...[128K].slt | eb8d437210c865c7e6d9ba1e78ebff73 | A level-loader snapshot format; not used. |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | see the run folder | 13 recordings, 186,538 frames, all 128K, no desync. |

Neither tape holds a SCREEN$ block: the loader clears the screen and the title is drawn by the game. There is no loading picture for build_screen.

## Tape and packaging

The game loads every block with ROM LD-BYTES to 0x5DC0 (DE 0xBFFF) through a 64-byte stub it copies to 0x4001, with the wanted flag at 0x4000 (title code 0x9CC9, level end 0x6AC3 in level 1). Each block starts with the same 14 bytes: copy its 129-byte unpacker to 0x4000 and jump there. The unpacker moves the block to the top of RAM, unpacks it (literal runs, zero runs, byte runs and generated `LDI` pairs), copies the 30 saved state bytes from 0x4800 to 0x5DC0, sets the time to 600 and jumps to 0x5DF0. The level 1 block matches the 1.1 start RAM with its move half done.

Every level block is a separate assembly of the engine: the same routines at different addresses, and two forms of the screen copier (`EXX` in 1.1, 1.2, 2.1, 2.2, 3.2, 5.1; stored operands in 3.1, 3.3, 4.1, 4.2, 5.2). The HALT limiter, for example, is at 0xF055, 0xD2EA, 0x990C, 0xEB96, 0x6586, 0x9569, 0x7646, 0x7547, 0x7AC8, 0xF3A1 and 0xD305. Constant in all 11: the back buffer (bank 0, pixels 0xC000-0xCFFF in screen layout, attributes 0xD000-0xD1FF), the state at 0x5DC0-0x5DDD and bank 0 at 0xC000 (the game never writes 7FFD in play).

The game asks for the tape again after a game over (REWIND TO START OF TAPE: the level 1 block) and on a continue (REWIND TO START OF LEVEL). Packaging plan: the NXC loader serves each block by its flag from banks filled from the player's TZX (Double Dragon's model), and installs the level's hooks at the unpacker's last jump (`JP 0x5DF0` at 0x4074), after unpacking, so the patch carries no game code.

## Recordings and coverage

The brief says most recordings include their world's tape load. They do not: each level recording starts after its block arrived (1.1 inside the unpacker at 0x407A; the others at the level-start screen, PC 0x003A in the ROM IM 1 handler with game code on the stack) and ends with a black play area as the next load starts. Intro runs from the title to START TAPE; Ending from STOP TAPE through the end text, the high-score name entry and back to the title. Not recorded: the loads themselves, a game over, CONTINUE YES NO, TIME OUT, a second game.

The survey's coverage gate passed in all 13 (31 screen-writing routines; the three unreached CALL sites are attribute fills on the intro and ending screens and a 152-byte text printer). The survey's "loader snapshot" warning on 10 starts is wrong: PC is in the ROM's IM 1 handler (BRIEFING C2 #42).

## Engine (stage 1 observations, basis observed unless marked)

- Update loop (1.1 0x601F): about 40 calls, then `EI; HALT; DI` at the limiter (0xF051 from 0x607C), a 360-loop delay, then the copier (0xEFB1 from 0x60A6). One interrupt per update; the ROM IM 1 handler scans the keyboard (IY = 0x5C3A is set before the EI). Everything else runs with interrupts off.
- Scenery: a character tile pass (0x6137 from 0x602E in 1.1) redraws every visible play-area byte (28 x 128 lines = 3,584) each update before any figure: min 3,584 in 681, 647 and 572 updates of 1.1, 3.2 and 4.1 (first 4,000 frames each). The attribute pass (0x9EEF) rebuilds the 16 x 32 attribute buffer from the map each update.
- Figures are drawn into the buffer after the tile pass: masked (`AND (HL); OR r; LD (HL),A`) plotters for the player (24 x 32, a mirrored path that rewrites its own `OR n`), 16 x 16 (with left and right edge variants), 24 x 24, large figures (1.1's yellow machine is one), the player's shots and small round shots; opaque 16 x 16 objects (`LD A,(BC); LD (HL),A`, object type 77 in 1.1). Object slots: eight 5-byte records (y, x, graphic, size) walked by a dispatcher (0xADB5 in 1.1).
- Own colour: after a 16 x 16, 24 x 24 or large draw the plotter writes the figure's colour bytes (one per cell, stored after the graphic) into the attribute buffer as ink: `(attr AND 0x38) OR colour` (16 x 16: skipped for colour 0 or white paper) or `(attr AND 0xF8) OR colour` (24 x 24). The player, ship and shot plotters write no attribute.
- Readers: the buffer is read only by the plotters' mask reads, the colour code's paper test and the copiers (1.1 and 4.1 full recordings). Gameplay reads screen memory only in rows 16-23 (tables and graphics stored under the HUD, for example 0x5798 and 0x54CC) and once the whole screen (0x61AC, 6,912 bytes). No collision or game logic reads figure pixels.
- Copiers: the main copier copies 28 bytes x 128 lines and 28 x 16 attributes with `LDI` after the HALT. A second block copier (0xF5E7 in 1.1, 336 calls) copies 2 x 2-cell blocks from the buffer to the screen during the level-start and level-end wipes (0xF554, 0xF562, 0xF58E); every level has it (pattern `OR 0x58 ... OR 0xD0`).
- Sound: the game writes the AY (0x5EFD in 1.1, 14 registers) in the update; a beeper path (0x5F3F) serves 48K.
- Messages printed into the play area with the ROM font (0xBD35 in 1.1): TIME OUT, GAME OVER, CONTINUE YES NO, START / STOP TAPE, REWIND TO START OF LEVEL / TAPE.
- Game options: the control method only (keyboard, Sinclair 1, Kempston). No colour or attribute setting.

## Figure colours (the 2026-11-29 rule)

Census over the 11 level recordings (181,859 frames, 29,643 updates; probe `tmp/probes/figlayer.py`): masked or opaque writes into the buffer are figure bytes, attribute writes made by the same draw call are the figure's own colour.

| Figure kind | Draws | Cells | Own colour |
|---|---:|---:|---|
| Enemies, objects, bosses (16 x 16, 24 x 24, large, opaque) | 86,483 | 552,581 | 509,768 cells (92.3%) get the game's own colour; the rest are colour-0 or white-paper cells |
| Player (24 x 32, 8 levels), ship (world 3), player's shots, small round shots | 41,426 | 330,032 | none |

The player has no colour of its own: it takes the ink of the scenery cell under it. In 70 captures it showed 9 inks (cyan 37 captures, black 14, red 13, white 10, blue 6, magenta 6, bright white 5, green 2, yellow 2), often two or three at once (preview "Player colour in the original.png"). The rule stops the design here.

## Design (standing decisions applied; one question open)

1. Every figure a sprite, from every caller of every plotter: player and ship, shots, enemies of all sizes with their edge variants, large figures, opaque objects, explosions and pickups drawn by the same plotters.
2. Scenery tiles, HUD, score and the printed messages stay on the ULA.
3. Depth: the game's draw order (later in front); figures in front of scenery (the tile pass completes first). A few updates write scenery bytes after a figure byte (6, 1 and 3 updates; at most 96, 343 and 96 bytes): classify in stage 2.
4. Colours: the figure's own colour per cell where the game gives one. A cell the game leaves uncoloured (colour 0, or white paper) takes that figure's own colour from its other cells. Figures with no colour at all: Q1.
5. Black lines: pixels the mask clears inside a figure are opaque black; the rest transparent; no outline added.
6. Messages over the play area and the level wipes: sprites off while up.
7. Pace ORIGINAL; DivMMC automap off; the 128-sprite start.

**Q1 answered 2026-11-29: option 2.** The player and the world 3 ship bright white with their black detail; the player's shots and the small round shots bright yellow; enemies, bosses and objects keep their own colours. The question was:
1. One colour for all of them (previews: bright white).
2. A colour per type (previews: player and ship bright white, shots bright yellow; any colours can be named).
3. A painted sheet (stage 2 sends the figure sheet; recolour applies it).

Previews: `World 1.png` to `World 5.png` (original, option 1, option 2; scenery with the figures removed, sprites as designed above).

## Feasibility (stage 2 inputs)

- Pacing (1.1, 1,038 updates, `tools/probes/pacing_census.py --update 0x601F --limiter 0xF051`): one interrupt per update; T per update median 329,063 (290,528 to 478,029); slack before the interrupt min 62 T, p10 6,810, median 38,290. Added work of 0.5, 1, 2, 5 or 10 ms would slip 2.6, 4.6, 10.3, 20.9 or 42.0% of updates. Hooks run at 28 MHz and wait for the original's time (patch.pace-limiter).
- Renderer: no persistent save or restore and no XOR: the buffer is rebuilt each update, so pixel ownership is not needed. Plan: copy the scenery-only buffer and attributes (4,032 bytes) to a Next page at the end of the tile and attribute passes; hooks at each plotter record the draw (graphic, position, mirror, colour cells); the copier hook presents the scenery copy to the ULA and the sprites in one switch at the copier's raster time (patch.display-atomic-switch). The game's buffer and attribute buffer keep every original write (patch.attribute-shadow). Patterns from a per-level atlas built at the handover from the level's graphics (Hysteria lesson).
- Per level: 11 site sets found by pattern, every original byte checked, installed at the unpacker's handover.
- Memory: banks 1, 3, 4, 6 and 7 are never used by the game; the hooks must not use screen memory (rows 16-23 hold data; 0x4000 and 0x4800 serve the loader).
- DMA: zxnDMA for pattern uploads and the 4,032-byte scenery copy with a CPU fallback; the core 3.03.00 DDMA 2D copy is not needed for straight blocks. Measure both routes with the whole hooks in stage 2 (docs/DDMA.md).

Patch plan (docs/techniques/index.json): eligible patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, patch.iff-safe-read (hooks inside DI code), detect.tracked-unit, verify.update-locked-pace, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (no XOR drawing), patch.pixel-ownership (no persistent merge), patch.ink-rectangle-sprites as is (several colour cells per figure, not one ink).

## Stage 2 groundwork (2026-11-29)

**Tape by flag, proven in the simulator** (`tmp/probes/route.py`: a free run with Kempston keys in which ROM LD-BYTES at 0x0556 is served from the TZX by its flag byte). From the Intro start: title, Kempston, SPACE, load flag 2 (34,753 bytes) at frame 696, the game's own unpacker, level 1 in play. With the lives poked to 1 and the time to 3 seconds: TIME OUT, CONTINUE YES NO, YES, REWIND TO START OF LEVEL, flag 2 again, level 1 replayed; then GAME OVER, START TAPE, flag 1 (the main block, 15,414 bytes), STOP TAPE, the title, SPACE, flag 2, a second game in play. Loads asked for, in order: 2, 2, 1, 2. The loader must serve any flag at any time. The unpacked level matched the 1.1 recording's code except 2,400 bytes of state and self-modified operands. Sheet: `tmp/preview/Scripted route (original game, simulator).png`. These pokes shortened the route only; they are not part of any build.

**Two pacing regimes.** Worlds 1 to 3 (1.1 to 3.3) halt once per update (2,843 interrupts in 14,591 frames in 1.1). Worlds 4 and 5 never halt in play: in 4.1, 836 of 837 updates took no interrupt, median 400,836 T, no idle time (4.1 to 5.2: 299 to 864 interrupts per recording, all at level start). There every T of hook time slows the game: hooks must stay under about 2% of an update (8,000 T) or run game code at 28 MHz inside timed windows (patch.pace-limiter K windows). In 1.1 to 3.3 the 360-loop delay right after the HALT (9,360 T) is a timed gap for the present work (patch.work-in-timed-gaps); 4.1 to 5.2 have no such delay.

**Renderer model with the owner's colours** (`tmp/probes/cross_strip.py` over 19 consecutive updates of 1.1, frames 3569 to 3671). The original player turns black, white-lined and red as it crosses the sky, the waterfall and the rock. The model keeps it bright white with black detail in every update. It uses the scenery with the figure writes undone, ink from each figure's own pixels, opaque black where the mask clears and transparent elsewhere. This is a host render, not a Next build.

**What is missing (in build order).**
1. Level-layout locator for the 12 blocks (title + 11 levels): the copier and its call, the HALT or loop top, the tile and attribute pass ends, every plotter entry (player, ship, 16 x 16 and its edge variants, 24 x 24, large, opaque, shots, small shots), the wipe copier, the load stub, the counter routine. Each found by pattern with original-byte checks.
2. Hooks (asm, alt ROM + hook pages in banks 1/3/4/6/7): an LD-BYTES service that copies a block by flag from NEX banks and points its unpacker's last `JP 0x5DF0` at an installer; the installer patches the level's sites and the chosen trainer; plot hooks that note each draw; a present at the copier that shows the scenery-only buffer and attributes on the ULA and the figures as sprites in one switch; sprites off for messages and wipes.
3. Pacing in both regimes, preserve-R, and the timed-gap present in worlds 1 to 3.
4. Module, profile, record, engines.py line; the NXC from the TZX (tape table: start before the main block unpacks, block banks from the tape, trainer per level through the installer); verify against all 13 recordings plus the flash-tape route; stamp; pace, soak and flicker; OverSpec play from the nxc menu; the test copy.

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). In play from frame 5,000 of each level, 1,500 frames with P held: without the POKE the time fell in 11/11 levels and the lives in 4; with it the time and lives held in 11/11, extra lives still counted (4.1: 17 to 19) and the specials still reset at a death (3.2: 04 to 03). It does not cover the energy bar: the player still dies, but keeps the life. Keep it as one trainer, "Infinite lives, time and specials", applied to each level's code as it loads (a POKE for one level hits other code in the others). New cheats for stage 2: infinite energy, and time, lives and specials as separate switches.

## Hardware checklist (for the first build)
Cold boot from NextZXOS with the TZX; the first load and every level load, a continue and a game over with their rewind prompts; the player and ship in the chosen colour over every kind of scenery, with no colour change; enemy colours per cell; black lines, no outline; the level wipes and messages with no sprites left; AY sound and pace in a busy fight; tearing at the top of the play area; trainers off and on across a level load.

## Round report (2026-11-29, rounds 1 and 2; REPORT.md could not be written, so it is here)
Round 1 stopped at stage 1 for Q1. Round 2 recorded the owner's answer (option 2) and proved the stage 2 groundwork above: the tape-by-flag route through continue, game over and a second game; the renderer model with the chosen colours; the two pacing regimes. No engine code, record, stamp or .nxc exists: the build stopped at the start of stage 2 because the engine is far from the known ones (11 separate assemblies, packed blocks, a halting and a free-running regime). The test folder holds the previews, the crossing strip and the route sheet, no patch.

## Lessons
- [local: Turrican II levels] Each tape level is a separate assembly of the engine: every hook site and every archive POKE has 11 addresses, and the copier comes in two forms.
- [local: Turrican II recordings] The level recordings start after each block has loaded and end as the next load starts; the brief's statement that they include the tape loads did not hold.
- [backlog C2 #42] The loader-snapshot warning fired on 10 of 13 starts whose PC was in the ROM IM 1 handler (0x003A), with game code stacked.
- [kb lesson.figure-own-colour-census: masked writes plus same-call attribute writes] Whether figures carry their own colour came from a census of the draw calls, not from the screen.
- [kb lesson.back-buffer-128k-multiload-nex: limit] A multiload whose levels are separate assemblies cannot share one set of sites.
- [local: Turrican II pacing] Worlds 1 to 3 halt once per update; worlds 4 and 5 never halt in play, so hook time there is slowdown.
- [local: Turrican II tape] A free run that serves ROM LD-BYTES by flag from the TZX reached continue, game over and a second game with no recording; the game asks for flags 2, 2, 1, 2.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question] Design default 4 named the cell ink as the figure colour; the owner's 2026-11-29 rule replaces it.

## Technique use
- detect.pacing-structure: helped (tools/probes/pacing_census.py: one interrupt per update, slack distribution).
- detect.gameplay-screen-readers: helped (no game read of figure pixels; data rows 16-23 found).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: one ink per figure; here each cell has its own colour byte.

## Friction
- reuse: [local: Turrican II census scripts] The figure-layer and coverage scripts key on this game's buffer and copier; the method is in the kb lesson.
- retries: [local: Turrican II opaque objects] The first census counted the opaque 16 x 16 objects as scenery; the second pass classed `LD A,(BC); LD (HL),A` writes as figure bytes.
- environment: [none: the pinned venv, the C replay and the reference folder worked]
- hand-rolled: [backlog C2 #48] Writer attribution for a back buffer drawn by JP-entered plotters needed a hand-written shadow call stack (survey's covers the screen only).
- scratch: [local: Turrican II run folder] Probes stay in the run folder's tmp/probes: game-specific triggers (0x4002 write, bank 0 buffer).

## Stage log
- 2026-11-29: stages 0 and 1, about 2 hours, about 120 tool calls, no owner round yet; stopped for Q1.
- 2026-11-29: owner answered Q1 (option 2); stage 2 groundwork, about 1 hour, about 40 tool calls; stopped before engine code.
