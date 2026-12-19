# Uridium Plus (48K, Uridium variant: scrolling dreadnought shooter, Manta plus waves) - engine `uridium_plus`

Techniques: `detect.tracked-unit`, `detect.routine-removal`, `patch.whole-altrom-image`, `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: 3 done: whole-recording verify PASSED and stamped; the PR is open. Inputs: uridium_plus.z80 (sha256 79b9034dbe8f), uridium_plus.rzx (70,168 frames, human), staged in the reference folder under uridium_plus/. Start with: owner play of the build and colours.
Open: see "Not covered".

## Snapshot and start (0b)
48K, PC 0x936B in RAM (game running, not a loader snapshot). IM 2, DI, I 0xFE, vector 0xFEFF -> 0xFDFD (EI / RETI), SP 0x5B7E in the printer buffer (the buffer's live bytes are the game's own stack and figure descriptors; the build keeps it and puts the tail at the dead stack below, zero in the snapshot and written before read in the recording). Plain game.nex: simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures: yes (the Manta, enemy waves, mines, explosions and the Manta's shots over scrolling dreadnought scenery). GATE: CHECK, note only: the three CALL sites to the screen clear (0x7AE5, 0x8AEE, 0x8FC9 in the survey) and four of the seven sites of the text printer were not reached; both are non-figure (the figures go through the two composers). The recording is human, no desync.

## Relation to `uridium` (by bytes)
The plain game's engine is NOT an edition target (docs/EDITIONS.md needs the same routines at the same addresses). Compared against the plain dump (scratch diff of 64K memory): from 0x9399 to the end of the code the same code sits 33 bytes lower; from 0x8E00 to 0x9375 it sits one byte higher; 0x7000-0x8DFF (the game logic) differs; the data (printer buffer, display list, descriptors, bit-reversal table, object slots) is at the same addresses. Every absolute operand that points into the moved code is 33 lower and nothing else in the render path differs (the four runs of non-shift differences in 0x9300-0xA400 are self-modified operands of the snapshots' own states). So: its own engine, sites table (`docs/sites/uridium_plus.json`) and hooks (`asm/uridium_plus_hooks.asm`) written for this dump; `nexclash/uridium.py` and `games/uridium.md` were the reference read, no file of the plain game was edited or imported.

## Observations (basis; scope: this recording)
- observed: the playfield is redrawn whole each update by the run-time copier (the row step at 0x96F8) from a display list at 0xD700; composers write the dynamic tiles from 0xD390: masked AND/XOR 0x9D69-0x9D9A, mirror twin 0x9E11-0x9E60; callers: the object call 0xA01D, the Manta set-up 0x9DC5 (slot 0xFF50), as in the plain game 33 bytes lower.
- observed: pacing frame-wait; the update runs with interrupts off in the 0xFDFD handler's arm (0x97D8 here); about 3 frames an update (141 updates in 600 frames).
- observed: the shot entry (0x96EE, three stores) and the row-end slot chains are as in the plain game; 1,326 shots in the first 2000 frames.
- observed: census over the recording (composer calls): Manta 20,569, wave fighters 13,839, small objects 2,542, explosions 1,670, X fighters 936; no figure of an unknown kind (the "other" colour is not reached).
- unknown: shot and wave code differences in 0x7000-0x8DFF (game logic) that the recording does not show.

## Feasibility (3d, summary)
Pacing: as the plain game (update 3 frames, copier at a fixed time after the interrupt, spare about 47K T); this dump's measured slack is not re-measured here (JNext pace not run). Removal (detect.routine-removal): the figure AND/XOR of the composers and the shot stores replaced by same-length NOP / CP (HL); the verifier's model (the original with the data sites only) matched the original's memory outside the dynamic tiles at every event. Consumers of the dynamic tiles: the copier and the composers only (same code, shifted).

## Patch plan (STANDARD 4-5)
- Chosen: detect.tracked-unit (two composer entries, Manta slot, shot nodes), detect.routine-removal (NOP the figure part), patch.whole-altrom-image (hooks at 0x386E in the alt ROM, state page 21 at slot 3 inside the hooks), patch.pace-limiter (windows per composer call), patch.display-atomic-switch (two pattern sets, attributes in one OTIR run at the copier's step into row 8), patch.restore-speed (caller's CPU speed kept).
- Rejected: patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect, patch.xor-shadow (hook page slot not free), patch.ink-rectangle-sprites, patch.pixel-ownership, patch.xor-overlay-keep-ula (not an XOR or direct-plot game), patch.layer2-half-pixel-scroll, patch.scenery-edge-masks, patch.hybrid-display-replacement (scenery fixes not asked).
- DDMA: evaluated per docs/DDMA.md; not used: the uploads run inside windows padded to the original's time, so a blitter would only add headroom.

## Decisions (owner, 2026-12-10: "defaults")
1. Every moving figure a sprite, from every caller of each plotter: the Manta, wave fighters, X fighters, small objects, explosions, the Manta's shots.
2. Scenery, stars, flashing mine ports, HUD, score and text stay on the ULA (also the Manta's black shadow, AND-only).
3. Depth: the game's own rule (later composed figures over earlier ones, shots over everything).
4. Colours (one per figure type, chosen here, RRRGGGBB): Manta white 0xFF, wave fighters magenta 0xE3, X fighters red 0xE4, small objects orange 0xF4, explosions yellow 0xFC, shots white 0xFF (not cyan: the hull is cyan), unknown kinds white; the black edge of each figure stays black. A colour change is one table (nexclash/uridium_plus.py COLOURS) and a rebuild.
5. Sprites off while text screens (the screen clear) are up: the clear hook.

## Build
Sites (all in the update with interrupts off; the clear's after its DI): object call 0xA01D -> CALL e_obj; Manta set-up 0x9DC5 -> JP e_man; copier row step 0x96F8 -> JP e_row (the commit at the step into row 8); screen clear 0x8FAB -> JP e_cls; data sites: 8 object-composer lines (AND B / XOR C -> NOP NOP), 8 mirror-composer lines (AND (HL) / XOR (HL) -> CP (HL)), 3 shot stores (-> CP (HL)). The hook text and the verifier hold no game address: docs/sites/uridium_plus.json names every place (16 sites).

## Not covered (the recording does not reach them)
Later dreadnoughts and levels; the death and Manta explosion path as played; the landing and the end-of-level text screens (the clear hook is unit-tested, a clear is seen twice in the first 2000 frames); high-score entry and the two-player screens; kinds of wave the first dreadnoughts do not show (they would take the "other" colour); any cheat. Hardware: not run. JNext pace: not run in this batch. Canary replays: owed.

## Results
`selftest.py --game uridium_plus --verify --stamp` PASSED on the whole recording (uridium_plus.rzx, 70,168 frames, human-played): 20,580 updates, 39,556 figures (7,851,498 pixels), 31,212 shots, 20,580 commits all inside the beam window, 47 clears, max 34 sprites, 0 left out; IDENTICAL. Unit cases pass (four CPU speeds, no pattern room, queue full, two-row object, spliced shot, clear with every sprite shown); 8 of 8 broken builds caught; ROM paths and boot checks pass. `--affected --stamp --jobs 3`: 100 rebuilds, all existing builds byte-identical. Owed: canary replays, JNext pace, hardware.

## Lessons
- [local: variant of a built game, code moved by a constant] The plain engine's site table does not fit a dump whose code moved, but a 64K byte diff with a constant shift shows everything else (data addresses, composers, shot nodes) is the same; every code address is then 33 lower and the old build's design carries over unchanged, with its checks, so the port was one table + asm + module.
- [local: the intake notes] The intake notes list the text printer and screen clear; the real figure plotters are the composers.
- [local: the unit case for a spliced shot] It carried the plain game's shot routine word as literal bytes; a literal check does not see bytes in a bytes() list, only the case failing did.

## Friction
- reuse: [local: nexclash/uridium.py, asm/uridium_hooks.asm and games/uridium.md read as the reference] the sites, hooks and verifier of the plain engine carried over with names instead of addresses.
- retries: [none: no attempts lost]
- environment: [local: the machine is shared with other heavy jobs] a quick 2000-frame run took several minutes.
- hand-rolled: [local: 64K diff and mapping helper] a scratch diff of the two dumps with a constant offset, plus a site-window generator for the table; both dropped.
- scratch: [none: scratch scripts dropped]

## Technique use
- detect.tracked-unit: helped: the composer entries and the Manta slot were found by the plain game's notes and checked by bytes
- detect.routine-removal: helped: the same NOP / CP (HL) replacement kept the original timing and the model matched
- patch.whole-altrom-image: used: hooks at 0x386E, state page at slot 3
- patch.pace-limiter: used: the windows of the plain engine, same targets
- patch.display-atomic-switch: used: two pattern sets, one OTIR commit at the step into row 8
- patch.restore-speed: used: the caller's speed kept and restored

## Lesson use
- lesson.nop-stores-keep-timing: used: NOP / CP (HL) stores
- lesson.added-hook-time-costs-whole-frames: used: pace windows; the plain engine's pair loops and one OTIR run

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 24 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 26 tool calls.
- 2026-12-12 stage 2 (engine, sites table, hooks, profile, detector, quick auto PASSED, record): about 2.5 h, about 90 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 2 (engine, sites table, hooks, profile, detector, quick auto PASSED, record): about 2.5 h, about 90 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 3 (whole-recording verify PASSED and stamped, affected rebuilds, checks): about 3 h, about 70 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
