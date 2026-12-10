# cybernoid_ii_the_revenge (128K, Hewson shoot-em-up: ship, aliens and bullets across scrolling-free rooms)

Techniques: `patch.pace-limiter`, `optimise.pattern-cache`, `patch.xor-overlay-keep-ula`

## Next session
Stage: 3 done (engine, replay verify, record). Owner design answer 2026-12-10 ("Defaults") applied.
Inputs: game.z80, rec.rzx (51325 frames); record docs/records/cybernoid_ii_the_revenge.json.
Start with: hardware play of cybernoid_ii_the_revenge_sprites.nex; then a recording that reaches the not-covered list below.

## Snapshot and start (0b)
128K, 7FFD 0x30 (ROM 1, bank 0 at C000, paging locked), PC 0x6E51 in RAM = game running (not a loader snapshot), IM 2 (vector 0xFEFF -> 0xFDFD -> 0x6E50), DI, SP 0xFFF6, border 0. Plain game.nex: no proven-safe tail location, converter default used; 128K boot not simulated (the owner tests it on the Next). Printer buffer 0x5B00-0x5BFF is read before written, so the tail cannot go there.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixel memory redrawn through 100% of 100 s, still stretch 0 s; preview.png shows ship, enemies, bullets and tiles over multicolour rooms with heavy clash. GATE: CHECK, 6 CALL sites unreached: 0x77CC and 0x791B (copier 0x7C6C), 0x7F63 (0x80A2), 0x8344 and 0x96C3 (0xA38A), 0x7920 (attribute writer 0xA35C). Which are figure plotters is unknown; the callers 0x77CC/0x791B/0x7F63 sit near code that ran. No desync WARNING. Exit met: yes for the survey gate as a stage-0 record (no desync, figure plotters mostly reached), but a recording reaching the unreached sites is requested.

## Observations (basis; scope: this recording)
- observed: several routines draw direct to the screen: 0xA070 (36% of pixel bytes, small plotter, 6707 calls, 17 callers), 0x7C6C (copier, 32986 calls, reads then writes screen at 0x7CA3-0x7CBC, self-modifies its own operands at 0x7C9E / 0x7CB1), 0xA45C (261760 bytes, 1 caller 0x6721, full-width y 32-191 = room tiles), 0x80A2 (136349 bytes of which 60610 by block copy, 3 callers), 0xA38A (64256 bytes, x 32-223 y 64-159), 0xA35C (attribute writer, 42421 attribute bytes). Attribute writers at 0x5800 also include 0x6485, 0x649B, 0x6535, 0x7EB6. IM 2 ISR at 0xFDFD enters 0x6E50, 5000 interrupts in 51325 frames, pace is frame-wait (survey fact). Interrupts on; ISR saves IX/IY and uses the alternate set.
- observed: survey Known code matches 0x7C6C, 0x80A2, 0xA070, 0xA35C, 0xA38A to routines in docs/kb/games/cybernoid.json at 1.00 = the same code as Cybernoid (I), already converted (games/cybernoid.md: hooks, pattern cache, ORIGINAL pace limiter, R preserved).
- inferred: Cybernoid II reuses the author's engine; the figure routines and their callers differ in addresses, so the Cybernoid I hooks do not transfer by address, only by pattern and approach.
- unknown: whether 0xA070 / 0x7C6C compose by XOR or OR (survey says xor yes by its play facts, not classified per routine); whether 0x80A2 block copies come from a back buffer; sprite working set; hook page slot.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pace-limiter (hook.faster_than_original to be measured in stage 2; Cybernoid I used it), optimise.pattern-cache (sprite.working_set_fits to probe: cost --at 0xA070 --group IX), patch.xor-overlay-keep-ula (render.composition.xor and design.figures_in_front to probe in stage 2).
- Rejected: patch.preserve-r (excluded: exec.game_reads_r is false); patch.scratch-redirect (render.target.back_buffer unknown and untested, 0x80A2 block copy source not scanned); patch.xor-shadow (untested: needs XOR classification and a free hook slot).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: frame-wait with interrupts on (observed). Measured: plotter T per call median 5148 and max 12331 for 0xA070, copier median 1136, 0x80A2 about 131925 per call (a whole-room copy, 95 calls). Stage 2 must probe first: classification of each writer (XOR / OR / overwrite), the room copier 0x80A2 source, the free slot and the six unreached callers. Difficulty 3: engine unknown to the detector but same code as a converted game (a precedent to read), many plotters (five) and 128K paging, pacing unmeasured here.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the ship, aliens, bullets, debris and pickups drawn by 0xA070 / 0x7C6C / 0xA38A; the HUD/room tiles stay out.
2. Scenery, HUD, score and text stay on the ULA: room tiles (0xA45C / 0x80A2), top status bar, lives, score and timer.
3. Depth: the game's own rule: none known yet.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): ask for any figure with no attribute (bullets, debris, sparkle effects).
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: unknown, none seen in this recording.
Always ask: bullets and explosion debris as sprites (many small pieces, slot limits), solid or see-through ship over tiles, the large frame-filling effects (0xA38A 192x96 region), anything the hooks cannot convert.
Also: recording gaps: 6 unreached callers, later levels, weapons and the death and restart path; a recording reaching them is requested. Keyboard controls not needed for stage 1.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [tool tools/mkrecord.py] mkrecord writes the notes file with CRLF; restore LF before committing.
- [doc docs/CHECKS.md §pace: the penalty meter (plan 10)] nexclash.pace starts both JNext runs at once on one SD image and the second refuses it ("in use by another jnext"): run the two runs one after the other.
- [local: a snapshot taken inside the patched handler] A snapshot whose PC is one byte into a patched JP starts inside the JP: patch from the snapshot's PC, not from the routine's first byte. Only a JNext run showed it; the model boot check passed.

## Friction
- reuse: [none: existing survey and the sibling game's notes reused]
- retries: [none: stage 3 lost no attempt to a toolkit mistake; pace run twice for the probe and the shared card]
- environment: [none: no environment lesson]
- hand-rolled: [none: disassembly with sna2skool only]
- scratch: [local: replay, unit and pace helper scripts kept outside the repo]

## Technique use
- patch.pace-limiter: helped: hooks at 28 MHz wait out the original's time; JNext pace -0.02% over 600 updates
- optimise.pattern-cache: helped: patterns resident in Next pages, uploads only on a miss
- patch.xor-overlay-keep-ula: helped: the ULA keeps every plot, sprites show the figures; attribute paints removed (undo replay proved nothing reads them)

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 9 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 10 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 11 tool calls.
- 2026-12-10 stage 2 (routine map, sites table, caller trace so far): about 2 h, about 90 tool calls.
- 2026-12-11 stage 3 (takeover: pace, JNext start fix (handler site after PUSH AF), record, notes, kb, verify 51325 frames PASS, affected rebuilds; two Sonnet agents worked on this game): about 3 h, about 190 tool calls, 2 retries (environment, wrong-hook-site).

## Design
Routines (leads proved by bytes): small plotter 0x7C6C, big plotter 0xA070 (18 frames), tile plotter 0xA38A, shot 0x74DB, attribute painters 0xA35C 0xA2B9 0xA2EE 0xA32A, clears 0x6479 and 0x648F, tick 0x6353, interrupt handler 0x6E50. 0x7490 is the HUD bar eraser and stays on the ULA. 35 named sites (docs/sites/cybernoid_ii_the_revenge.json).
The ULA keeps every plot; each plotter entry is hooked and a sprite is toggled with the same XOR; the painters' stores are removed (replay with them undone: RAM outside the attribute cells identical at 255 samples over 5100 frames). Hooks run at 28 MHz with interrupts held off and wait out the original's time. The snapshot sits one byte into the interrupt handler (after its PUSH AF), so the handler site is the three pushes at 0x6E51 and the build starts on the JP.
Colours (owner default, one per figure type): small figures yellow (0xFC), big figures white (0xFF), tiles magenta (0xE3), shot white. No colour sheets: no figure has a colour of its own to paint.
DDMA: not used. The work is XOR toggling and 8x16 pattern upload; transfers are short contiguous memory-to-port uploads kept off by the pattern cache, so no shared DMA ownership or core gate is added.
Pause and menus: none appears in the recording; sprites are not switched off for them (not covered).

## Verification
- Replay of the whole recording (51325 frames, 20804 ticks): 0 failures; every plot compared with the sprite layer.
- Unit cases for every image position; 10 broken builds all caught, and caught again against the real recording.
- Pace (JNext, 600 game updates, probe 0x6357, before the handler site moved to 0x6E51: -0.02% overall, worst window +0.12%). Measured from the start state with no figures drawn much (port FE writes 0); busy play not measured in JNext.
- Hardware: not run.

## Not covered
Callers the recording never reaches: 0x8201, 0x8241, 0x828A, 0x82CA, 0x8344 (figure plotters among them), scenery caller 0x96C3; later levels and bosses; the death and restart path; the 0x80A2 room copier's other uses; pause and menus; last-column wrap pixels; tail restore on a real 128K Next unproven.
