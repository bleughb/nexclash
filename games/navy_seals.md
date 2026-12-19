# navy_seals (128K, Ocean 1991 run-and-gun with map, cut-scene and street scenes)

Techniques: `detect.tracked-unit`, `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.scratch-redirect`, `optimise.pattern-cache`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: 3 (WIP, draft): the rebuilt engine (scratch-page passes, pattern cache with the player keyed by its frame, pace limiter) verifies exactly; pace is still short at the start of play: the cache starts cold, so the JNext run leaves lockstep at update 2 (below).
Inputs: navy_seals.z80 (md5 e2dc6d0a), navy_seals.rzx (md5 90c16d54, 41,190 frames, one human recording, no autosaves).
Start with: "Pace" below: the first gameplay updates (cold cache, the player walking: a new key every update) need a cheaper miss; e.g. the player's 16-pixel frame as 3 sprites placed at x & 7 (not 6 per shift), or the conversion cut; then the JNext run in lockstep.
Open: pace (lockstep breaks at update 2: the build's first gameplay update takes 3 frames, the original's 2, so the key pressed after update 1 is read one update early); the closing box wipe (0xCD4A) leaves sprites on (16 frames in 3,000; a JP at 0xCD4A in the snapshot's bank 0 fails, see Lessons: hook its callers or test the paged bank at run time); 3-byte figures at the right edge wrap their columns and stay on the ULA.

## Stage 2 findings (this recording)
- Start path: the snapshot waits in the loader stub at 0xFC00 (bank 0) for a key, clears the stub and jumps to start.entry 0xDB74 (SP 0x8000, DI). The build runs the stub in the simulator to start.entry and starts there (entry_snapshot); start.tail 0x9000 is the bit-reverse table start.entry builds first.
- One drawer draws every figure (plotter.entry 0xB42A): the list at 0xB196 (23 x 6 bytes: flags, rows, graphic, screen address), depth-sorted by 0xB220 each update; dispatch by the flags (P/V: 3 bytes wide, NZ: 2, else 1; minus with carry: unmasked copy; carry alone: not drawn). Masked bytes are (screen AND mask) OR data; one-byte masked entries (bullets) add a two-line shadow 20 lines lower. Two lines a loop, the first INC H unchecked (the game's own glitch at a line 7). Interrupts are off in the whole drawer; R is read by the game (LD A,R at 8 places), so the hooks keep R exact.
- The main loop: CALL 0xB220, EI, HALT 0x954A, DI, then the whole update with interrupts off (restore 0xB8FB, HUD, drawer); an update is 3 frames (2 to 4). The player's figure is built in the buffer at 0xB000 (local.player.buffer) by 0xB310 (local.player.build, called from the sort at 0xB22E): the buffer filled, 160 bytes copied from the frame pointer at 0x930A (written at 0xA6D6 from the table at 0xC000 in the paged bank), the pointer set to 0xB000 (0xB383), then shifted by x & 7 (0x9302) right or left by the direction (0x9304 zero or not). Frames 0-12,000: 3,368 player draws, 48 keys, no key with two contents; 114 builds copy from the buffer itself.
- The door-frame mode (local.mode 0xB934 non-zero) draws pillars over the figures: sprites off, drawn as the original.
- 0x97C6 (bike energy bar) ORs into the screen where figure pixels may lie: with sprites the bar no longer picks up figure pixels (a visual difference only: those reads only feed screen writes).
- Off screens: still pictures (0x6C4D) and the map room (0xBD77) switch sprites off; the attribute box wipe 0xCD4A (called before a still) does not yet: 16 frames in 3,000 with sprites shown over it.

## Hooks (asm/navy_seals_hooks.asm)
Alt ROM stubs at 0x386E (48K ROM 0xFF bytes) map the hook page (26) at slot 0 and jump into it. Per drawn entry the plan gives its lines (arithmetic 16-line bands from an even first line inside the pixels; else the game's own walk, line by line). On a cache miss the game's own code draws the entry once with slot 2 mapped to the scratch page 28 (every byte 0x00; card patch.scratch-redirect; the 0xFF pass went with the see-through holes, 2026-12-19), and that gives its 4-bit patterns (ink only, 4 spread tables) in bands of up to 16 lines while the scratch bytes are put back; on a hit (card optimise.pattern-cache: 128 pattern slots keyed by graphic address, flags, rows, bank and sprite in the entry; slots shown this frame or the last never reused) only the attributes are written. The player's buffer is keyed by the frame it is built from: a hook at the builder (local.player.build) keeps the frame's graphic pointer (state +9/+10, before the builder sets it to the buffer), the page at 0xC000, the direction (state +3) and x & 7 (state +1), in the key's last byte and its hash; a frame copied from the buffer itself (pointer under 0xC000) has no key. The build hook's time (577 T at 3.5 MHz) comes off the next drawer call's target. The real screen is never written (a junk page, 27, at slot 2 takes the last pass). Entries with carry alone (not drawn) take a fast path that only keeps R. At the drawer's end hlib_commit shows the frame's sprites, the pace limiter (card patch.pace-limiter) waits for the original's time for the list (per-variant linear model: fixed + per-row T, fitted from the original's per-entry times), and the CPU speed is restored. Every exit sets R to the original's value at that point. Colours (design answer 4, owner 2026-12-19 "Original colours"): the original's on-screen inks, sampled over the whole recording: player and figures cyan (0x16), bullets bright cyan (0x1F), the bullets' two-line shadow its own palette (cyan); mask holes see-through, so one pass over 0x00 gives the patterns (no 0xFF pass).
An entry that cannot be sprites (rows 0 or over 64, a line outside the pixels, columns past 31, too many sprites) is drawn as the original on the ULA.

## Verify
Differential replay: at every drawer call the original and the patched machine from the same state to the caller: registers with R, all memory, slots and speed given back, scratch pages back to 0x00/0xFF, every sprite pixel against the game's own drawing of each entry over 0x00 and 0xFF composed in list order, shown patterns never overwritten, and the call's time against the list's target (2 lines' tolerance); the hide sites the same. D' and E' differ after a mirrored last entry (the drawer leaves scratch bytes there): proven dead by the replay when the next EXX executed is the drawer's own (0xB437/0xB511). Frames 0-1,800 after the rework: 212 drawer calls, 565 entries as sprites, 9 on the ULA, 78 in door-frame mode, 86,621 sprite pixels, 10 D'/E' cases proven dead: identical. Full replay (build f8b7cd95, the player keyed): 41,190 frames, 11,688 drawer calls, 103,039 entries as sprites, 238 in door-frame mode, 3,836 left on the ULA, 29 stills, 15 map rooms, 11,688 R comparisons, 23,715,729 sprite pixels: IDENTICAL; the build hook replayed at every player build (registers with R, memory); modelled drawer time 97% of the original's (median), 176% at most. Unit cases (each CPU speed, door-frame mode, 65 rows, a wide entry at column 31, both hide sites, the build hook) passed; 18 of 18 broken builds caught. Two verifier fixes on the way: the ULA byte set of a wide entry wraps in its line (INC L), and the pace target scales with the game's CPU speed.

## Pace
The update is CPU bound with interrupts off (median slack before the HALT 45,914 T, 10% under 12,209 T; drawer median 24,286 T; frames 0-14,000), and the first gameplay updates have far less (1,000-3,000 T at frames 967-1,007).
Stage 3 build with the player keyed (frames 0-7,000, 1,937 calls; modelled): work 71% of the original's call time (median; it was 146% before the key), 174% at most; with the wait 99.54% of the original over all calls, the list's target 96.09%. Frames 0-3,000: 8 of 590 updates would slip a frame, 5 of them the first gameplay updates (frames 975-1,007: the original reaches its HALT within 89-2,100 T of the frame edge; the build is about 2,650 T over: the player walks, so every update is a new key and a miss, and the build hook adds 577 T).
JNext (verify.update-locked-pace; plain .nex control, probe 0x954C after the HALT, state 0x9302/0x9303, 600 updates; measured): the original against itself 0.00% in lockstep over 600 updates; the build (3f12f0d4) leaves lockstep at update 2: update 1 to 2 takes 3 frames (the original 2) with 122,825 cycles of hook time at 28 MHz (cold cache), so the key pressed after update 1 is read in update 2 (x 118; the original 120). Without state addresses (play diverges, so not a valid figure): -3.20% all, quiet third -0.23%, busy third -3.31%, worst window (u21-40) +12.50%, hook time 6.55% (worst second 18.41%), the longest interrupt gap the same as the original's (101.3 ms).
Next: the cache cannot help a cold start; the first updates need the miss itself cheaper (see "Next session").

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
4. Colours: owner's answer 2026-12-19: "Original colours". Every sprite takes the original's on-screen colour (the most common ink under its pixels in the plain build's screens): player, figures and the bullets' shadows cyan, bullets bright cyan; see-through (mask holes transparent), no outlines.
   History: the earlier fixed colours (player bright yellow, bullets and shadows bright white, other figures bright red, mask holes black) are replaced by this answer.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: the MAP ROOM window drawn over the street in the preview; others unknown.
Always ask: bullets, explosions and the energy bar under the bike; solid or see-through figures; outlines; the stills with sprites on them.
Also: later levels and weapons are not in the recording; keyboard controls unknown; the start path from the loader snapshot needs to be found.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: loader snapshot with game code resident] the PC sits in ROM 1 at 0x02AE with IM 1 while the game's IM 2 handler at 0x5D5D already runs in the recording, so the start path must be found, not run.
- [local: pace before sprites] measure the update's slack before writing a per-byte conversion: a CPU-bound game with interrupts off gives no room for a hook slower than the original.
- [local: pace lockstep at the start of play] the original's first gameplay updates end within 100-3,000 T of a frame edge, so any hook excess there slips a frame and the JNext run leaves lockstep at once: model per-update slack from the recording before trusting a median; a cache does not help there (it starts cold).
- [local: wide entries wrap by INC L] a 3-byte entry at column 30-31 writes the start of its own line, not the next row: the verifier's byte sets must wrap the low byte, as the drawer does.
- [local: mirrored entries leave D'/E' from the screen] with the passes on scratch pages, D' and E' after a mirrored last entry differ from the original; the replay proves them dead at the drawer's next EXX.
- [local: a site in a paged bank is not a hook place by itself] 2026-12-19: a JP s_box written at 0xCD4A in the snapshot's bank 0 (the only bank holding the box wipe's bytes) never fired in 3,000 frames (0 box wipes counted) and changed other things: sprite pixels differ at frames 1638-1672 and the screen byte 0x491F reads C3 (the JP) at frames 2151-2154, so those bank-0 bytes are also read as data (a still or a figure graphic) or the routine runs from another copy; the unit case also failed (A and F after the hook). Reverted; next: trace PC=0xCD4A with the paged bank in the replay before patching, or hook the four callers (0x9D47, 0x9E97, 0xCC53, 0xCC7A).
- [local: stack-walking sprite list] the main drawer reads its sprite list and data by SP and rewrites its own LD DE operands, so a hook needs the SP-based list as input and the self-modified sites listed.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: verifier mistake, the map-room compare stopped before the XOR A after the displaced LD BC (A, F dead there); moved one instruction on] [local: the first JNext pace runs probed the drawer and kept state addresses before the start of play was understood: lockstep never held; probe moved to 0x954C] [local: three full verifies lost to verifier mistakes: the ULA byte set of a wide entry did not wrap by INC L, the pace target ignored the game's CPU speed, and the unit cases expected a one-byte entry at column 31 (or a door-frame state) to go to the ULA] [tool: the MD5 auto prints is taken before the launcher finishes the file; the record wants the file's MD5 (as mkrecord writes it)]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: probes for the start path, the drawer's entries, HALT sites, screen readers and pace (slack per update), kept out of the repo]

## Technique use
- detect.tracked-unit: helped: one drawer, one list; every entry classified at the call
- detect.pacing-structure: helped: showed the update is CPU bound (HALT after the work, interrupts off), which decided the stop
- detect.gameplay-screen-readers: helped: only the drawer and the bike's energy bar read figure pixels
- patch.scratch-redirect: helped: the game's own drawer draws on scratch pages at slot 2, so no screen byte is saved or put back
- optimise.pattern-cache: helped: 128 slots; the player keyed by the frame it is built from (a hook at the builder) cut the median work from 146% to 71% of the original; a cold start still converts everything
- patch.pace-limiter: used: one window per drawer call with a per-variant target
- patch.preserve-r: used: every exit sets R
- patch.restore-speed: used: every exit

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-10 stage 2 (engine + quick verify; stopped early on pace): about 6 h, about 260 tool calls, 1 user round, 1 retry (verifier-mistake).
- 2026-12-12 stage 3 (pace redesign: scratch-page passes, pattern cache, pace limiter; record, full verify): about 6 h, about 240 tool calls, 3 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 3 (player keyed by the frame it is built from; JNext pace still leaves lockstep at update 2): about 2 h, about 110 tool calls, no retries.
- 2026-12-19 stage 3 (main merged in, rebuild byte-identical and stamped; box-wipe hook tried and reverted; specnext #135 adds the snapshot, the recording stays local): about 1 h, about 45 tool calls, 1 retry (wrong-hook-site), survey skipped: existing survey; no new analysis.
- 2026-12-19 stage 3 (original colours (owner 2026-12-19): ink only, see-through holes, one pass; undrawn-entry runs stepped in the hook): about 2 h, about 60 tool calls, survey skipped: stage 3 rework, survey unchanged.
