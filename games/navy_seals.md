# navy_seals (128K, Ocean 1991 run-and-gun with map, cut-scene and street scenes)

Techniques: `detect.tracked-unit`, `detect.pacing-structure`, `detect.gameplay-screen-readers`

## Next session
Stage: 2 stopped early (WIP): the engine converts and verifies exactly, but the hooks do not keep the game's pace (below).
Inputs: navy_seals.z80 (md5 e2dc6d0a), navy_seals.rzx (md5 90c16d54, 41,190 frames, one human recording, no autosaves).
Start with: "Pace" below; the next step is the cheaper hook design there, then the box-wipe hide hook, then the full verify.
Open: pace (the drawer 3.1x the original's time at 28 MHz); the closing box wipe (0xCD4A) leaves sprites on (16 frames in 3,000); 3-byte figures at the right edge wrap their columns and stay on the ULA.

## Stage 2 findings (this recording)
- Start path: the snapshot waits in the loader stub at 0xFC00 (bank 0) for a key, clears the stub and jumps to start.entry 0xDB74 (SP 0x8000, DI). The build runs the stub in the simulator to start.entry and starts there (entry_snapshot); start.tail 0x9000 is the bit-reverse table start.entry builds first.
- One drawer draws every figure (plotter.entry 0xB42A): the list at 0xB196 (23 x 6 bytes: flags, rows, graphic, screen address), depth-sorted by 0xB220 each update; dispatch by the flags (P/V: 3 bytes wide, NZ: 2, else 1; minus with carry: unmasked copy; carry alone: not drawn). Masked bytes are (screen AND mask) OR data; one-byte masked entries (bullets) add a two-line shadow 20 lines lower. Two lines a loop, the first INC H unchecked (the game's own glitch at a line 7). Interrupts are off in the whole drawer; R is read by the game (LD A,R at 8 places), so the hooks keep R exact.
- The main loop: CALL 0xB220, EI, HALT 0x954A, DI, then the whole update with interrupts off (restore 0xB8FB, HUD, drawer); an update is 3 frames (2 to 4). The player's figure is built in the buffer at 0xB000 (local.player.buffer).
- The door-frame mode (local.mode 0xB934 non-zero) draws pillars over the figures: sprites off, drawn as the original.
- 0x97C6 (bike energy bar) ORs into the screen where figure pixels may lie: with sprites the bar no longer picks up figure pixels (a visual difference only: those reads only feed screen writes).
- Off screens: still pictures (0x6C4D) and the map room (0xBD77) switch sprites off; the attribute box wipe 0xCD4A (called before a still) does not yet: 16 frames in 3,000 with sprites shown over it.

## Hooks (asm/navy_seals_hooks.asm)
Alt ROM stubs at 0x386E (48K ROM 0xFF bytes) map the hook page (26) at slot 0 and jump into it; a buffer page (27) at slot 3 while a hook works. Per drawn entry: the lines it will touch (the game's own walk), saved; filled 0x00, the game's code runs (ink); filled 0xFF, the game's code runs again (ink and transparent); the bytes put back and the game's code runs as it is (registers, self-modified bytes exact); the first two give 4-bit sprites in bands of up to 16 lines, attributes in list order. At the drawer's end every saved byte goes back (the screen keeps the scenery), hlib_commit shows the frame's sprites, and the CPU speed (28 MHz in the drawer) is restored. Every exit sets R to the original's value at that point. Colours (one per figure type, design answer 4): player bright yellow, one-byte figures (bullets, shadows) bright white, other figures bright red; mask holes black.
An entry that cannot be sprites (rows 0 or over 64, a line outside the pixels, columns past 31, too many sprites) is drawn as the original on the ULA.

## Verify (quick, frames 0-3,000)
Differential replay: at every drawer call the original and the patched machine from the same state to the caller: registers with R, all memory (the screen equal to the bytes before the drawer where entries became sprites), slots and speed given back, every sprite pixel against the game's own drawing of each entry over 0x00 and 0xFF composed in list order; the hide sites the same. 590 drawer calls, 3,004 entries as sprites, 78 in door-frame mode, 252 left on the ULA (3-byte figures at column 30), 588,036 sprite pixels, 590 R comparisons, 8 stills, 1 map room: identical (after the map-room compare was moved past the XOR A the displaced LD BC is followed by). The full replay, the unit cases and the negative controls have not been run (stopped on pace).

## Pace
The update is CPU bound with interrupts off (median slack before the HALT 45,914 T, 10% under 12,209 T; drawer median 24,286 T, highest 54,584 T; frames 0-14,000). The hooked drawer at 28 MHz takes 309% of the original's time (median; highest 404%): 60% of updates would slip a frame (the game about 25% slower; music in the interrupt slows with it). Cost per entry: about 8,000 T at 3.5 MHz equivalent against the original's 3,600; most of it is the 4-bit pattern conversion (4 output bytes per screen byte) and the save, fill, capture and restore loops.
Measured slips by drawer time factor: 3.1x: 2,565 of 4,252 updates; 2.0x: 1,077; 1.4x: 438; 1.2x: 206; 1.0x: 0.
Next design (not built): run the two passes into scratch pages mapped at slot 2 (0x00 and 0xFF pages) so no screen byte is saved, filled or restored and the real pass is not needed (only A of the list's last entry depends on the screen); a pattern cache keyed by graphic address, flags and rows (the figures are byte-aligned, so a frame's patterns do not depend on x), regenerating only the player's buffer; estimate about 1.4x without the cache, below 1.0x with a good hit rate.

## Not covered (the recording does not reach it)
Pause (0x96BD), later levels and their figure kinds, game over and the end sequence after frame 38,817 beyond the frames replayed, 128K ROM 0 paged at a hook (never seen).

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000, screen 5). PC 0x02AE is in ROM 1 (48K BASIC), IM 1, DI, SP 0x7FFE, border 0, RAMTOP 14961. Game code is already in RAM (the recording's interrupt handler is at 0x5D5D, IM 2, I 0x92), so this is a LOADER SNAPSHOT: loader_snapshot true. The survey lists no USR target; note: start path needed in stage 2 (do not try to run the loader). Plain game.nex: WARNING no proven-safe tail location, converter default used; boot not simulated (128K). Printer buffer 0x5B00-0x5BFF is read by the game, so the tail cannot go there.

## Suitability and coverage (stage 0)
Moving figures: yes. Survey basis: pixel memory redrawn through 87% of 100 seconds. preview.png shows map, cut-scene face, and street scenes with soldiers, a motorbike and a HUD. GATE line: OK (every CALL site to the top plot routines in code that ran was reached). No desync WARNING. Exit met: yes.
The recording is human (games.csv), 5001 frames covering map, briefing and several street frames; later levels not reached.

## Observations (basis; scope: this recording)
- observed: several routines draw straight to the screen (survey: 0x62B5 writes 2% of pixel bytes, 0% by block copy). Group 4 0x62B5 (1304 calls, x 104-151, y 156-171) and group 5 0x6599 (x 8-15, y 136-183) are HUD parts; 0xCE00 (x 40-79, y 8-31, mostly attribute bytes) is a HUD portrait/attribute block; 0x6C4D (x 0-255, 6144 bytes per call, 8 calls) is a whole-screen copier for stills (map, face, scene backdrop); 0xBD77 (called from 0x95CC, 2 calls, y 0-127) is a scene redraw, not a plotter (T max 10 M).
- observed: a masked sprite-list drawer at 0xB42A: list at 0xB196, 23 entries of 6 bytes, SP walks the list, data POPped from the stack, masked AND/OR into screen in place (reads the screen: 0xB44A, 0xB49A, 0xB5E9), self-modified LD DE,0 variants for unmasked copies (0xB51F-0xB57C), ends LD SP,0x7FFE RET at 0xB50D. Cost (frames 1-1500): 122 calls, T median 7355, max 10625, 0.8% of frame time. Most pixel writes by PC (0xB4CE.. x43241 each, 0xBA15-0xBA17 x41856) are in the same 0xB4xx/0xBAxx region, outside any CALL (top), so dispatch is by JP.
- observed: pacing is frame-wait (survey play fact); 2595 interrupts accepted in 5001 frames; the handler at 0x5D5D switches stack (LD SP,HL at 0x6018) and writes port 7FFD (OUTD at 0xC174, OUT (C),A at 0x6D27, 0x9543, 0xC170), so paging happens in the ISR.
- inferred: the street figures (soldiers, bike, bullets) are drawn by this masked drawer and by the 0xBAxx/0xB6xx variants (shifted/flipped); not confirmed which sprite list feeds which scene.
- unknown: exec.game_reads_r; render.paints_figure_attributes; render.composition.xor; render.target.back_buffer (all unknown, to probe in stage 2); which routine draws the player and enemies in the street; whether gameplay reads figure pixels (the drawer reads the screen to mask).

## Patch plan (STANDARD 4-5)
- Chosen: detect.tracked-unit (classify what one call of 0xB42A and the 0xBAxx variants draws, needs no predicate); detect.pacing-structure (frame-wait pace, 128K ISR paging; unknown engine); detect.gameplay-screen-readers (the masked drawer reads screen bytes holding figures; to probe in stage 2).
- Rejected: patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect, patch.xor-shadow (mem.hook_page_slot_free false, measured); patch.hybrid-display-replacement, patch.xor-overlay-keep-ula, patch.pixel-ownership, patch.ink-rectangle-sprites (deferred, predicates unknown: to probe in stage 2).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: frame-wait, 2595 interrupts in 5001 frames (about every 2nd frame, so the game runs at a slowdown); ISR pages 7FFD, with slot 1 and slot 7 never touched but hooks in slot 1 vanish on a 7FFD write on the Next. Measured: drawer cost 0.8% of frame time over frames 1-1500. Not measured: where the street figures are drawn, R reads, removal experiments. Stage 2 must first locate every figure plotter (masked drawer variants, stack-fed data, self-modified code at 0xB524, 0xB54A, 0xB57A), start from the loader snapshot, and decide the hook memory (altrom). Difficulty 4: several plotters, 128K paging, loader start, stack-pointer data walking, heavy unknowns.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the soldiers, the player, the motorbike and bullets in the street scenes (plotters still to locate); the map markers are optional.
2. Scenery, HUD, score and text stay on the ULA: the HUD panel with face, NAVY SEALS name, score, ammo, time (0x62B5, 0x6599, 0xCE00), map, briefing text and stills (0x6C4D).
3. Depth: the game's own rule: none known; the figures are masked in place over a redrawn backdrop.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): the soldiers, bike and bullets sit on cyan cell ink; ask which colour each type takes.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: the MAP ROOM window drawn over the street in the preview; others unknown.
Always ask: bullets, explosions and the energy bar under the bike; solid or see-through figures; outlines; the stills with sprites on them.
Also: later levels and weapons are not in the recording; keyboard controls unknown; the start path from the loader snapshot needs to be found.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: loader snapshot with game code resident] the PC sits in ROM 1 at 0x02AE with IM 1 while the game's IM 2 handler at 0x5D5D already runs in the recording, so the start path must be found, not run.
- [local: pace before sprites] measure the update's slack before writing a per-byte conversion: a CPU-bound game with interrupts off gives no room for a hook slower than the original.
- [local: stack-walking sprite list] the main drawer reads its sprite list and data by SP and rewrites its own LD DE operands, so a hook needs the SP-based list as input and the self-modified sites listed.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: verifier mistake, the map-room compare stopped before the XOR A after the displaced LD BC (A, F dead there); moved one instruction on]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: probes for the start path, the drawer's entries, HALT sites, screen readers and pace (slack per update), kept out of the repo]

## Technique use
- detect.tracked-unit: helped: one drawer, one list; every entry classified at the call
- detect.pacing-structure: helped: showed the update is CPU bound (HALT after the work, interrupts off), which decided the stop
- detect.gameplay-screen-readers: helped: only the drawer and the bike's energy bar read figure pixels

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-10 stage 2 (engine + quick verify; stopped early on pace): about 6 h, about 260 tool calls, 1 user round, 1 retry (verifier-mistake).
