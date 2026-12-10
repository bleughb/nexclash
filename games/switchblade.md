# switchblade (48K, scrolling platform shooter, Gremlin Graphics 1991)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`

## Next session
Stage: 2 (build) STARTED, stopped as WIP: design settled by the owner's "Defaults" answer (2026-12-10); architecture read and the figure-redirect probed in the recording; no engine file, record or hooks exist yet.
Inputs: staged in the reference folder as switchblade/switchblade.z80 (sha256 aa8a414a1d12...) and switchblade.rzx (5001 frames, none autosaves). Branch: add-switchblade.
Start with: write the game's sites table first (named sites, SITES_PLAYBOOK 1), then the hook plan under "Stage 2 findings".
Open: see "Stage 2 findings: open".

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
- retries: [local: 2 attempts lost: a patched-memory replay desynced (verifier-mistake), and `cost` on three routines at once did not finish in 15 minutes (toolkit-gap); both replaced by a side-simulator probe]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: probe scripts (replay with a side simulator at the entity draw, call trace, work-area writer census) kept outside the repo; the side-simulator probe is the candidate for tools/probes/ once the engine exists]

## Technique use
- patch.pixel-ownership: no help: chosen from the survey, not exercised before stage 2
- patch.pace-limiter: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-10 stage 2 (WIP: architecture read, figure-redirect probed, no engine): about 1.5 h, about 60 tool calls, 2 retries (toolkit-gap, verifier-mistake).
- 2026-12-10 stage 2 (WIP: architecture read, figure-redirect probed, no engine): about 1.5 h, about 60 tool calls, 2 retries (toolkit-gap, verifier-mistake).

## Stage 2 findings (2026-12-10; basis in brackets: observed = trace of the recording, read = disassembly)
Architecture, corrected from the stage-1 reading (0x8C68 is a blit, not a figure plotter):
- [read + observed] Work area: pages 0x5D-0x6C, one page per 8-pixel column, byte index = pixel row, rows from 0x4A (the same pages hold the ten entity records at 0x5D02 + 0x100 * n in their low bytes). Scenery cells are composed into it (tile loops 0x8907 / 0x898C / 0x8943 via 0x89CE / 0x89D2 and the expanders 0x8BC8, 0x8EA3; clear 0x888D), then the ENTITIES are drawn into the same work area (loop 0x8A73 / 0x8A79 over the records, per entity 0x8A90), then 0x8C68 copies the composed area to the screen.
- [read] Entity draw 0x8A90: clipping and sizes from the record (fields 0x00 type, 0x15 / 0x16 size, 0x17-0x19 graphic pointer, 0x1B bit 7 mirror, 0x20 flags, 0x2A / 0x2B position against the scroll bytes 0x732A / 0x732B), then per column the row routines 0x8C0A (normal) or 0x8C51 (mirrored): expand the graphic to a scratch at 0x5B50 (0x8BC8), then a masked store into the work area (stores at 0x8C29 / 0x8C3B / 0x8C49 with the mask table at 0x6F00 and the stack pointed at 0x5B50: interrupts are DI/EI-bracketed round each POP). The same routine also runs game logic (0x9A27, 0x8E95, 0xA59B, record bits 0x20 bit 1): it cannot be skipped, only its stores can.
- [observed 1500-1800] Writers into the work area (rows >= 0x4A): 0x8C3B 17189, 0x8BD0-0x8C03 expander 8 x 2043, 0x8C49 889, 0x8C29 882, 0x8FB7 / 0x8FD8 182, 0x9E4F 85, 0x9675 9. So entity stores (0x8C29 / 0x8C3B / 0x8C49) dominate; 0x8FB7 / 0x8FD8 / 0x9E4F / 0x9675 are other writers to classify.
- [read + observed] The blit 0x8C68: shift phase = 0x732A & 7, a per-phase pre-shift routine chosen from the table at 0xFD98 (three bytes a phase: routine address and the first-byte mask), 0x8CE5 builds up to 2 bytes a row into 0x6F08 (rows from (0x8D27)), then 0x8CAD (two-byte rows, masks patched into 0x8CB3 / 0x8CD0) or 0x8CD9 (one byte) writes the screen, INC D a row. It draws the composed area, scenery and figures together: figures cannot be separated at the screen, only at the work area.
- [read, static search of the snapshot] Callers: 0x8C68 is called from 0x8E71 (after an entity's redraw: tiles 0x8907, entities 0x8A76, 0x8A73, then the blit) and 0xA7BC (the room redraw: clear the area rows, tiles 0x8A79, blit); 0x8CE5 only from 0x8C77 inside 0x8C68; 0x88D8 jumps into 0x8C72 (a single dirty cell blit after 0x8867). Not a CALL in the snapshot: other entries are JPs or computed; to prove with a trace of the whole recording.
- [observed] Per frame the game does about 70 hook-level events at 1500-1503 and the interrupt fires every frame; 8,014 blit row pieces in 5,001 frames. The scrolling is redrawn in 8 pre-shift phases, so a sprite must follow (0x732A, 0x732B) the same way as the scenery.

## Plan for the build (not started)
- Sites: 0x8A90 (entity draw entry, sprite note), the store pairs 0x8C29 / 0x8C3B / 0x8C49 (made harmless so the work area keeps scenery only, same length and timing: lesson.nop-stores-keep-timing), 0x8C68 callers 0x8E71 and 0xA7BC (the point where sprites are published and the sprite layer is turned off for the room draws), pace through patch.pace-limiter.
- Cards: patch.pixel-ownership (the cheap form "rerun the masked routine on scratch planes", games/platoon.md: the entity stores go to a scratch copy, the work area stays scenery) and patch.pace-limiter. Hook memory: only 0xAA8F-0xBFFF was untouched in the recording (not proven for other levels); NEXLOAD wipes 0x5B00-0x5BFF, which the game uses as scratch and stack, so keep_printer_buffer and a tail elsewhere (patch.tail-restore).
- Colour (owner's default 4): the figures have no colour of their own in the cell attributes; one colour per figure type is chosen at build time and listed in the PR.

## Stage 2 findings: open
- Which entity types exist in the recording and how many graphics (the graphic pointer at record field 0x17-0x19, table at 0xD104 + 9 bytes a graphic via 0x8EA3).
- Classify the other work-area writers (0x8FB7, 0x8FD8, 0x9E4F, 0x9675): scenery or figures (bullets? explosions?).
- Does the scenery redraw (tile loops) erase figures from the work area before the entities are drawn again every time, or can a figure's pixels persist between updates (then the scratch redirect must also cover the persistence)?
- Pace: the blit and the entity draw costs (measured below), and whether added hook time fits the interrupt-per-frame structure.
- The whole path is not covered by one recording: later levels, bosses, other rooms are NOT COVERED by the supplied recording (intro and the first level only).


## Probe: figure stores redirected to a scratch (2026-12-10, recording, 5,000 frames; basis observed)
Method: replay the ORIGINAL recording; at every entry of the entity draw 0x8A90 run a side simulator on a copy of the state with the two CALLs 0x8B43 (row routine 0x8C0A) and 0x8B5B (mirrored 0x8C51) pointed at a 7-byte stub (`LD A,D / ADD A,0x4E / LD D,A / JP row`), so the entity's columns land in pages 0xAB-0xBA (zeroed first) instead of the work area pages 0x5D-0x6C; stop at the return. (A patched replay itself desyncs at frame 1104: the RZX counts fetches, so every added instruction must be tested on side copies, as the other engines do.)
- 9,802 entity draws in 1,934 of the 5,000 frames, from frame 1059. Every one returns with the game's memory identical to the original outside the work area, the scratch and the stack/ISR variables (0x8473, 0x8454, 0x8557 and the stack below 0x5BFF come from the interrupt that the original takes inside the draw): the game's logic does not read the entity pixels back in this recording.
- 2,474 draws put pixels in the scratch (the hero at record page 0x5D, graphic 0x7C30 / 0xC418 / 0x6054, 32 x 24 bits about 4 columns; others), 7,328 put none (an entity off screen, or drawn through another path: to classify). Entities are 15 records, pages 0x5D-0x6B (record fields as under "Stage 2 findings"). The scratch holds the data bits (base 0): the keep mask (silhouette) needs a second pass with base 0xFF or a read of the mask bits the row routine uses.
- Time: the original 0x8A90 costs median 150 T (nothing drawn), 90th percentile 17,986 T, max 71,816 T; 42.9 M T in 5,000 frames (349 M T) = 12 % of the time.
- The `cost` command on 0x8C68 / 0x8A90 / 0x8E71 over the whole recording did not finish in 15 minutes (3 at once): use the side-simulator probe above instead.

## Why this is not finished (WIP; nothing built)
Remaining design problems, in the order to solve them:
1. Erase: the original erases a figure by recomposing scenery over its cells (the tile expander 0x8BC8 and clear 0x888D write the work area, and the other writers 0x8FB7, 0x8FD8, 0x9E4F, 0x9675). With the figure stores sent to a scratch, a sprite shown for an entity must disappear when the original would have overdrawn its cells; a persistent per-entity sprite table plus the tile writes' footprint (or a second plane the scenery writers also clear) is needed. Not yet decided or probed.
2. Pattern building: the graphic is the packed 3-byte-per-row-pair format expanded by 0x8BC8 into 0x5B50, shifted by the row routine's phase; sprite x, y from the entity record and the scroll bytes 0x732A / 0x732B. A model of "scenery screen + sprite layer == the original's screen at every blit (0x8C68 return)" is the verifier's core; it does not exist yet.
3. Hook memory and tail: only 0xAA8F-0xBFFF was untouched in the recording, and the scratch pages 0xAB00-0xBAFF are the natural place, leaving 0xBB00-0xBFFF for the hooks and the tail; to be proven against the free-memory scan, and NEXLOAD wipes the printer buffer the game uses as scratch and stack (keep_printer_buffer).
4. Pace: entity draw 12 % of the time; the hook's added time must be waited out (patch.pace-limiter) and measured with `python -m nexclash.pace`.
5. The sites table (first commit of the engine), detector, hooks asm, verify module, unit cases, negative controls, the record, rebuild stamps, the 8 repo checks: none started.
6. Menus: sprites and Layer 2 off while the story window / pause / game over are up (owner default 5): the story text window (0x83F9 / 0x8339 full-screen copies in the intro) and the pause screen need a site each.
Not covered by the supplied recording (to be listed in the PR when it comes): everything after the first level section and lift, bosses, other rooms, pause, game over, high-score entry.

### Stage 2 findings: writers and blit geometry (2026-12-10)
- The four writers flagged as unclassified are not pixel writers. 0x8FB7 and 0x8FD8 store the variables at 0x69DD and 0x69DE (inside the routine at 0x8F75 that derives clip parameters), 0x9E4F stores the variable at 0x69E2, and 0x9675 is a three-byte LDDR table shuffle near 0x6586. None of them touches the pixel bytes the blit reads, so they need no erase handling.
- Pixel writers into the work area remain: the expander (0x8BD0 to 0x8C03), the clear at 0x888D, the overlay at 0x8A2F and the row routines 0x8C0A and 0x8C51 (shared by tiles and entities).
- Blit geometry, measured by feeding single set bits into the work area on side copies at all eight scroll phases: the blit output is a bit-rotated, phase-dependent mapping, not a plain page-to-column copy. At one phase page 0x5D bit 0 lands at x=92 and bit 7 at x=91, while the next page lands in the same eight-pixel group rotated by a different amount. Pages beyond the visible width produce nothing (about 3 to 10 pages are live per call). Positions of sprites therefore have to be derived from the entity record and scroll bytes, not from the work-area page index.
- Decision (provisional): erase method is the scratch-plane form (second plane for figures only, cleared with the scenery clear), because the tile and entity routines are shared and the entity draw has no erase of its own. Evidence so far: the scratch redirect reproduced the original game state over all 9,802 entity draws.
- Still to do: pattern extraction, sprite position formula from the geometry above, sites table, detector, hooks, verify module, record, stamps, checks, PR.
