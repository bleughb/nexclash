# switchblade (48K, scrolling platform shooter, Gremlin Graphics 1991)

Techniques: `patch.pixel-ownership`, `patch.xor-overlay-keep-ula`, `detect.gameplay-screen-readers`

## Next session
Stage: 2 (built and verified on the recording). Two agents: a Sonnet agent did the stage-2 analysis, an Opus agent took over for the build (2026-12-10). As built: "As built" below.
Inputs: staged in the reference folder as switchblade/switchblade.z80 (sha256 aa8a414a1d12...) and switchblade.rzx (5001 frames, none autosaves). Branch: add-switchblade.
Start with: "Owed" under "As built" (pace on a real machine, hardware look).

## Snapshot and start (0b)
48K, PC 0x6A95 in RAM (in game or title, not a loader snapshot; BASIC program at 42814 is leftover with no USR target). IM 2, DI, I 0xFE, vector 0xFEFF to 0xFDFD to 0x8456. SP 0x5BFE, inside the printer buffer; border 0. Plain game.nex boots in simulation but has no proven-safe tail location and the game reads 0x5BFE before writing: needs keep_printer_buffer and a tail elsewhere.

## Suitability and coverage (stage 0)
Moving figures: yes, pixel memory redrawn in 79% of 100 s, and the preview shows the hero, enemies and a scrolling landscape. GATE: CHECK, one CALL site to 0x8339 at 0xA6FD unreached, in code that ran nearby. 0x8339 is the whole-screen block copy (6144 bytes), a screen clear or load of title and picture screens, not a figure plotter. No desync WARNING. Exit met: yes (only a non-figure site unreached).

## Observations (basis; scope: this recording)
- observed: 0x8C68 is a masked sprite composer: it picks one of two inner loops (0x8CAD, 0x8CD9; 0x8CAD does LD A,(DE) / AND mask / OR (HL) / LD (DE),A, with the mask byte and routine address self-modified), reads shifted source from the 128 byte buffer 0x6F00-0x6F7F, and writes straight to the ULA screen with INC D per row. 0x8CAD writes 65% of the pixel bytes (163528 bytes, 8014 calls, median 1007 T).
- observed: 0x6F00-0x6F7F is filled by the routines at 0x8D2F-0x8DF3 (several writers) and by 0x5D1E: a working buffer for the sprite pre-shift; it is not a whole-screen back buffer.
- observed: 0x8867 (tile redraw, 1759 calls, reads the map at 0x66C0-0x6CBF) and 0x888D (12320 bytes, rows) draw the scrolling background; 0x83F9 draws 8-byte cells (hud/text); 0xFF7C copies the energy and bonus bar at y 185-190; 0x8339 whole-screen copies (title, picture screens).
- observed: IM 2 handler at 0x8456 with 4843 interrupts accepted in 5001 frames; a 128K-style OUT 0x7FFD is not used (48K).
- inferred: figures (hero, enemies, bullets) are the masked draws from 0x8C68 and 0x8CE5; scenery tiles are drawn by overwrite, so figures and scenery share pixels in place (the stage-2 hook needs per-pixel ownership).
- inferred: pacing is frame-locked through the interrupt (4843 of 5001 frames), measured only as a count.
- unknown: where the 0x8C68 callers are besides 0x8852/0x8867 and 0x8CE5 (survey lists 36069 and 36395 too); whether sprites are erased by tile redraw (likely) or an undo buffer; mem.hook_page_slot_free, render.paints_figure_attributes, xor and back buffer predicates (survey left unknown; to probe in stage 2). The Findings header 0x8CAD "copier" reading is a lead only.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pixel-ownership (screen.other_writers_change_figure_bits likely: tile redraw overwrites figure bits; design.no_figure_clash is the owner's answer; both to probe in stage 2).
- Chosen: patch.pace-limiter (hook.faster_than_original to probe by the pace tool; frame-locked game).
- Rejected: patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect, patch.xor-shadow (excluded: mem.hook_page_slot_free is false), patch.preserve-r (excluded: exec.game_reads_r is false).
- Rejected: patch.xor-overlay-keep-ula (untested; the composer is AND/OR masked, not XOR), patch.layer2-half-pixel-scroll (untested: scroll method not established).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing is by the interrupt (count only); the composer costs median about 1000 T per call and about 1.6 calls per frame, so added hook time has to be measured before the first build. Stage 2 must first locate every caller of 0x8C68 and 0x8CE5, classify the 0x8867 tile draw as overwrite, and probe free hook memory (printer buffer is in use, so the tail needs another proven-untouched span, for example 0xAA8F-0xBFFF region from the scan). The preview shows a hero and enemies against a dense stippled scenery, which is where the clash will be seen. Difficulty 3: unknown engine, one composer with a shift buffer, several background drawers, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the hero, the enemies and the bullets drawn by 0x8C68 / 0x8CE5 (callers 0x8C77 and others), in every level.
2. Scenery, HUD, score and text stay on the ULA: background tiles (0x8867, 0x888D), score and bonus text (0x83F9), the energy bar (0xFF7C), the title screens (0x8339).
3. Depth: the game's own rule (figures in front of the landscape; behind the foreground tiles where the original draws them over): none known yet.
4. Colours: the figure's own; the hero and enemies have no colour of their own in the cell attributes beyond the cell ink: ask (one colour, one per type, or a sheet).
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: story text window in the intro is known; pause and game-over unknown.
Always ask: pickups, explosions and bullets, whether figures are solid or see-through against the stippled scenery, outlines, the large boss figures if any.
Also: the recording reaches the intro and the first level and a lift section only; ask for a recording through further levels and a boss; the keyboard controls.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: this game's pre-shift buffer is a sprite working area, not a screen copy] The automatic "copier" reading of the 0x6F00 range was wrong twice over: it is a pre-shift buffer, and 0x8C68 is not a figure plotter but the blit of a composed work area; found by disassembly and a call trace.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: stage 2 analysis: 2 lost (a patched replay desynced, verifier-mistake; `cost` on three routines did not finish, toolkit-gap). Build: 3 verifier mistakes (event stop at the wrong stack depth, unit cases ran captured hook code not the control's, a clear case with sprites the cell map did not know)]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: probe scripts (replay with a side simulator at the entity draw, call trace, work-area writer census) kept outside the repo; the side-simulator probe is the candidate for tools/probes/ once the engine exists]

## Technique use
- patch.pixel-ownership: helped: owner plane beside the work area, two-fill truth runs of the game's own column routines
- patch.xor-overlay-keep-ula: helped: every game store kept, sprites laid over the figure ink only
- detect.gameplay-screen-readers: helped: no game code reads the work area or the screen back for logic (probe above)
- patch.pace-limiter: no help: not built, no real-machine pace numbers to set a limit from (owed)

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-10 stage 2 (WIP: architecture read, figure-redirect probed, no engine): about 1.5 h, about 60 tool calls, 2 retries (toolkit-gap, verifier-mistake).
- 2026-12-10 stage 2 (build design: blit mapping, ownership, overlay method (includes the Sonnet agent's last 12 uncounted analysis calls)): about 2 h, about 62 tool calls, 1 retry (verifier-mistake).
- 2026-12-11 stage 2 (build: hooks, engine module, verify passes on the recording (Opus build agent)): about 6 h, about 175 tool calls, 3 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).

## Stage 2 findings (2026-12-10; basis in brackets: observed = trace of the recording, read = disassembly)
Architecture, corrected from the stage-1 reading (0x8C68 is a blit, not a figure plotter):
- [read + observed] Work area: pages 0x5D-0x6C, one page per 8-pixel column, byte index = pixel row, rows from 0x4A (the same pages hold the ten entity records at 0x5D02 + 0x100 * n in their low bytes). Scenery cells are composed into it (tile loops 0x8907 / 0x898C / 0x8943 via 0x89CE / 0x89D2 and the expanders 0x8BC8, 0x8EA3; clear 0x888D), then the ENTITIES are drawn into the same work area (loop 0x8A73 / 0x8A79 over the records, per entity 0x8A90), then 0x8C68 copies the composed area to the screen.
- [read] Entity draw 0x8A90: clipping and sizes from the record (fields 0x00 type, 0x15 / 0x16 size, 0x17-0x19 graphic pointer, 0x1B bit 7 mirror, 0x20 flags, 0x2A / 0x2B position against the scroll bytes 0x732A / 0x732B), then per column the row routines 0x8C0A (normal) or 0x8C51 (mirrored): expand the graphic to a scratch at 0x5B50 (0x8BC8), then a masked store into the work area (stores at 0x8C29 / 0x8C3B / 0x8C49 with the mask table at 0x6F00 and the stack pointed at 0x5B50: interrupts are DI/EI-bracketed round each POP). The same routine also runs game logic (0x9A27, 0x8E95, 0xA59B, record bits 0x20 bit 1): it cannot be skipped, only its stores can.
- [observed 1500-1800] Writers into the work area (rows >= 0x4A): 0x8C3B 17189, 0x8BD0-0x8C03 expander 8 x 2043, 0x8C49 889, 0x8C29 882, 0x8FB7 / 0x8FD8 182, 0x9E4F 85, 0x9675 9. So entity stores (0x8C29 / 0x8C3B / 0x8C49) dominate; 0x8FB7 / 0x8FD8 / 0x9E4F / 0x9675 are other writers to classify.
- [read + observed] The blit 0x8C68: shift phase = 0x732A & 7, a per-phase pre-shift routine chosen from the table at 0xFD98 (three bytes a phase: routine address and the first-byte mask), 0x8CE5 builds up to 2 bytes a row into 0x6F08 (rows from (0x8D27)), then 0x8CAD (two-byte rows, masks patched into 0x8CB3 / 0x8CD0) or 0x8CD9 (one byte) writes the screen, INC D a row. It draws the composed area, scenery and figures together: figures cannot be separated at the screen, only at the work area.
- [read, static search of the snapshot] Callers: 0x8C68 is called from 0x8E71 (after an entity's redraw: tiles 0x8907, entities 0x8A76, 0x8A73, then the blit) and 0xA7BC (the room redraw: clear the area rows, tiles 0x8A79, blit); 0x8CE5 only from 0x8C77 inside 0x8C68; 0x88D8 jumps into 0x8C72 (a single dirty cell blit after 0x8867). Not a CALL in the snapshot: other entries are JPs or computed; to prove with a trace of the whole recording.
- [observed] Per frame the game does about 70 hook-level events at 1500-1503 and the interrupt fires every frame; 8,014 blit row pieces in 5,001 frames. The scrolling is redrawn in 8 pre-shift phases, so a sprite must follow (0x732A, 0x732B) the same way as the scenery.

## Build design (2026-12-10, Opus build agent; basis in brackets)
Settled facts the build depends on:
- [read] A work-area byte holds 3 pixels (bits 0-2, bit 2 leftmost); a page is a 3-pixel column; the low byte is the row from 0x4A. The row routine 0x8C0A (0x8C51 mirrored, via 0x7A00 bit-reverse) stores rows E .. E + (0x8C13) + 1 of page D: out = work AND T[prev] AND T[cur] AND T[next] OR cur, T = the mask table 0x6F00-0x6F07, codes popped from the expanded buffer at 0x5B50 (the stack as pointer, DI/EI round each POP).
- [observed, side copies, 8 blit states, exact] Blit mapping: screen x = 8 + 3 * ((0x732A) + page - 0x5D) + (2 - bit), y = 8 * (0x732C) + row - 0x4A; region width (0x8C76) pages, height (0x8D27) rows. The "bit rotation" in the writers section came from probing bits 3-7, which the blit never shows.
- [observed, 5,001 frames] Region at most 16 pages x 56 rows, play window x 8-247, y 8-183. The game executes no ROM; it reads ROM bytes from 0x00FD up (PC 0xA0AE, frame 1477), never 0x2000-0x3FFF. No LD A,R anywhere in RAM: the game never reads R.
- [observed, 5,001 frames] Foreground tiles cover figures: after entity stores and before the blit, tile stores overwrite entity-written bytes 0x8C29 1,373 / 0x8C3B 19,041 / 0x8C49 1,338 times, the overwrite expander about 450 each (first at frame 1522, the hero behind a foreground tile). Figures are drawn behind and in front; ownership must follow every tile store.
- [observed] 0xAA8F-0xBFFF holds data in the snapshot (5,392 non-zero bytes): untouched in this recording, NOT free memory. Hook state goes to Next pages instead.
- [observed] Entity types (record byte 0x1C) drawn in play: 0x24 the hero (page 0x5D), 0x2B, 0x47, 0x01, 0x02, 0x1E, 0x81, 0x82; types 0x0B-0x17 only in frames 1059-1338 (the title logo assembling).

Method (overlay, game untouched):
- Every game store stays: the work area, the screen and the game's memory are the original's. Sprites are laid over the visible figure ink only (patch.xor-overlay-keep-ula: picture = original ULA + sprites on figure ink).
- Owner plane (patch.pixel-ownership, cheap form): one byte per work-area byte in a Next page, bits 0-2 = pixels a figure owns, bits 3-6 = the figure's colour. At each entity column (CALLs 0x8B43 / 0x8B5B) the hook first runs the game's own row routine on two scratch columns (filled 0 and 7: the midres "truth" method), giving ink z and keep k; owned |= z OR NOT k. At each tile column (0x89EC) whose owner rows are not all zero, the same two runs of the tile handler give the tile's own pixels; owned &= k AND NOT z (overwrite: owned = 0). Then the original runs last, at the caller's speed.
- Publish at every blit (0x8E71, 0xA7BC CALL 0x8C68; 0x88D8 JP 0x8C72): after the original blit, the region's pixels (owned AND work-area ink) go into a 4-bit figure layer of the screen (16 x 16 cells, sprite pattern format, Next pages), and each changed cell gets a fresh pattern (never an upload into a shown one) and a sprite; an emptied cell frees both.
- Colour per entity type (owner default 4), taken from the record above the entity draw on the stack: hero 0x24 bright cyan, 0x2B bright magenta, 0x47 bright white, the others bright green; the title logo types stay on the ULA (owner default 5: title, not play).
- Off: the whole-screen copies 0x8339 (title, story and picture screens) hide every sprite and clear the layer.
- Hooks: code in the alt ROM image over 0x2000-0x3CFF (patch.whole-altrom-image: the game never reads there), state pages mapped at slot 0 only inside hooks (the ISR touches neither slot 0 nor 1), interrupts left on, caller speed kept (HLIB_SPEED_*_SP).
- Verify: replay the recording; at every hook site run original and patched from the same state; registers but R, and memory outside the hook pages, identical; an independent Python owner model from the row routine's operands at each store; after each blit the decoded sprite layer equals the model's figure ink.

## Probe: figure stores redirected (Sonnet agent, 2026-12-10, 5,000 frames, observed)
At every entity draw 0x8A90 a side simulator ran a copy with the CALLs 0x8B43 / 0x8B5B sent to a scratch: 9,802 draws in 1,934 frames from frame 1059 returned with the game's memory identical outside the work area, scratch and stack: the game logic never reads figure pixels back. A patched replay itself desyncs (frame 1104: the RZX counts fetches), so hooks are tested on side copies. The entity draw costs median 150 T, p90 17,986 T, max 71,816 T, 12 % of the time. `cost` on three routines at once did not finish in 15 minutes. Writers 0x8FB7 / 0x8FD8 / 0x9E4F / 0x9675 store variables, not pixels.

Not covered by the supplied recording (for the PR): everything after the first level section and the lift, bosses, other rooms, pause, game over, high-score entry.

## As built (2026-12-11, Opus build agent)
- Hooks (asm/switchblade_hooks.asm, sites in docs/sites/switchblade.json): the entity column CALLs 0x8B43 / 0x8B5B, the tile column 0x89EC, the blits (0x8E71, 0xA7BC, the JP at 0x88D8), the whole-screen copy 0x8339 and the fog routine. Each runs the game's own routine inside the hook at 28 MHz and restores the caller's speed.
- Entity column: the row routine runs on two scratch columns (filled 0 and 7), owned |= ink OR NOT keep with the type's colour, then the real store. The row routine saves the caller's SP in its own LD SP,nn operand (value local.row.saved_sp): the hook runs it 4 bytes deeper, so it adds 4 after.
- Tile column: skipped when no figure pixel is owned in that page (count per page); else the copy handler clears ownership, other handlers run twice on scratch and owned &= NOT opaque. The tile handler runs from the veneer at the original stack depth.
- Blit: after the game's blit, cells touched by the region are cleared in the figure layer, owned ink is plotted in its colour, changed cells get a fresh pattern from the free pool (never an upload into a shown one) and a sprite; emptied cells free both. At most 128 sprites, 16 x 16 cells.
- Fog: after the game's AND, figure-layer pixels whose screen bits went clear are dropped.
- Whole-screen copy (title, story, picture screens): every sprite hidden and the layer cleared.

## Colours (one per figure type, palette set at start)
Type 0x24 (the hero) bright cyan; 0x2B bright magenta; 0x47 bright white; 0x01, 0x02, 0x1E, 0x81, 0x82 bright green. Title logo types 0x0B-0x17 stay on the ULA (title, not play).

## Results (switchblade.rzx, the whole recording: 142,988 frames)
Every hook event run original against patched from the same state: registers but R and memory outside the hook pages identical, owner plane equal to an independent model after every column, sprite layer equal to the model after every blit, fog and clear: 118,655 blits, 402,773 entity columns, 1,378,972 tile columns, 44,180 fogs, 9 clears, 162,844 layer checks, 8,545,172 sprite pixels compared, most sprites at once 15. 32 unit cases; negative controls 6 of 6 caught.

## Pacing measurement
The game has no HALT in play (only on the title, 0x8327): it is CPU-bound, so hook time slows play. Model (real T added by the hooks, 28 MHz counted as 6.5 x 3.5 MHz) over the whole recording: whole recording -3.6 % (faster), worst 500-frame window +10.3 %, best -19.2 % (title and blits faster at 28 MHz). No limiter added; owed: measure on a real machine, then decide.

## Dependency investigation
Figure stores sent to a scratch left the game's memory identical (probe above): no logic reads figure pixels. The game executes no ROM, reads ROM bytes only from 0x00FD up and never 0x2000-0x3FFF, never reads R. The hook code page sits at slot 1 and the state pages at slot 0 only inside hooks; the interrupt handler (0x8456, IM 2) touches neither.

## Not covered
The verify runs the whole recording, but which rooms, bosses and screens it reaches past the surveyed first 5,001 frames (intro, title, first level section, a lift) is not catalogued: anything the recording does not show (pause, game over, high-score entry not seen in the survey) is not covered. The 8-byte cell printer 0x83F9 prints during play without a hook: a figure over printed text is not handled specially. Message windows over play (owner default 5) are not seen in the recording.

## Owed
Hardware run (look and pace), canary replays, a pace limiter if the real machine shows the slowdown.
