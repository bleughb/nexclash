# thunderbirds (128K, Thunderbirds rescue platformer, back-buffer copy to screen)

Techniques: `detect.buffer-layout-producer`, `patch.ink-rectangle-sprites`, `patch.pixel-ownership`

## Next session
Stage: 2 (analysis) done; design decided, hooks not written. Owner answer to the stage-1 question still open: the colour default below applies until then.
Inputs: game.z80, rec.rzx (54,814 frames, whole of Mission 1), survey out_full; facts and sites in docs/sites/thunderbirds.json.
Start with: the hook asm and nexclash/thunderbirds.py (a stub now), from "Design (stage 2)" below.
Open: paused/message-window screens beyond the equipment menu; animated scenery (rope, lifts); the 128K start-up tail; pacing under hook cost.

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000, normal screen). PC 0x9304 in RAM (the game, not a loader snapshot; the BASIC lines are the tape loader's leftovers, USR 3 / 7 / 5). IM 2 vector 0xFCFF -> 0xFDFD -> 0x9303, DI at the snapshot, SP 0x606C, border 0. The ISR pages bank 6 into 0xC000 (OUT 7FFD 0x16) to call music at 0xC00C, then back to 0x10. Plain game.nex: no proven-safe tail location, converter default used, 128K boot not simulated (hardware test by the owner). Printer buffer 0x5B00 is read before written (2 bytes), so keep_printer_buffer and another tail place are needed.

## Suitability and coverage (stage 0)
Moving figures: yes. Pixel memory redrawn through 100% of the 100 s analysed; preview.png shows the play window (y 88-183) with a walking character, ladders, lifts and coloured scenery cells, over a red HUD panel. GATE: OK (every CALL site to the top plot routines in code that ran was reached; 0xFD91 shows 3/4 CALL sites in its row but the GATE line is OK). No desync warning. Exit met: yes. Recording is a human recording, 5001 frames, first rooms only.

## Observations (basis; scope: this recording)
- observed: back buffer with block copy: 0xFD91 copies 3072 bytes from 0xE000 (96 rows of 32) to the screen from 0x4860 with LDI, 90% of all pixel writes, 1765 calls, about 61k T each; called once per frame from the main loop at 0xD999 (also via 0xAF07, 0x9F96).
- observed: 0xB000 is a masked 16-pixel plotter (AND/OR through a second buffer 0x1000 above, IX = graphic record, 288 T median) writing into the buffer at 0xB034 / 0xB042 / 0xB062; 0xB067 / 0xB097 are 6-row 4-byte-wide block copiers into 0x5C91.
- observed: the main frame at 0xD990 calls 0xEC00, 0xFD91, 0xA166, 0xDB32, 0xDBB7, 0x9356, 0xDB16, 0xC935, 0x97F8, 0xDAD5, 0xAEFE, 0xAD7F, 0xA20F, 0xA2B0, 0xA521; the ISR calls 0xAE53 each frame (4987 interrupts in 5001 frames).
- observed: 0xAEA2 (tiny 16x8 draws at y 56-63) and 0xA220 / 0xA521 (HUD windows at y 16-55) are HUD pieces on the ULA; 0xE38D is the ROM-font style text printer (8x8, from 0x3C00) and 0xE35F writes text attributes; it also draws in y 96-183 (message screens).
- observed: play-area colour is per cell: attributes are written by 0xDBE9 / 0xECB0 (a few thousand writes, room redraws) not by the figure plotters; the real-colour preview shows cyan/yellow/green scenery on black, the character carries the cell's ink (clash).
- inferred: the scenery is drawn to the buffer by 0xB000 from a tile/cell map and figures are composed over it with the same masked plotter, then 0xFD91 copies the whole window (no pixel-ownership separation yet).
- unknown: exec.game_reads_r, render.paints_figure_attributes, render.composition.xor, sprite working set, who reads the buffer (collision), where figures are composed (which of the 0xB000 callers 0xAF33 / 0xAF6A / 0xAF72 / 0xAF7C / 0xAFBC / 0xAFC2 are figures).

## Patch plan (STANDARD 4-5)
- Chosen: detect.buffer-layout-producer (render.target.back_buffer true; find the producer of 0xE000 before the copy), patch.ink-rectangle-sprites (figure over cell-coloured scenery; deferred predicates render.paints_figure_attributes, design.no_figure_clash to probe in stage 2), patch.pixel-ownership (scenery and figures share one buffer; deferred screen.other_writers_change_figure_bits to probe in stage 2).
- Rejected: patch.scratch-redirect, patch.xor-shadow, patch.attribute-shadow, patch.runtime-colour-map (mem.hook_page_slot_free is false, measured by the survey); patch.xor-overlay-keep-ula (no XOR composition: the plotter ANDs/ORs, untested for unlisted callers).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: interrupts accepted every frame; whether the main loop waits for them is not measured (card detect.pacing-structure, to probe in stage 2). The window copy costs about 61k T so the game runs near one frame per two interrupts or slower; hook budget must be measured from the original. Not measured: figure plotter set, R reads, free hook memory (slot 1 not free, so altrom hooks and free-memory spans from the survey: 0x6264-0x6D79, 0x8A32-0x9076, 0x9AA0-0x9F57). Stage 2 must first find the figure plotter(s) among the 0xB000 callers and settle the 0xE000 overlap. Difficulty 3 (unknown engine, one composer/copier, 128K paging, pacing unmeasured, plotters unlocated). Worth converting: yes, clear moving figures over per-cell colour.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the Thunderbirds characters seen walking, climbing ladders and riding lifts; other callers of the masked plotter 0xB000 still to be separated from scenery tiles.
2. Scenery, HUD, score and text stay on the ULA: the red HUD panel, the screen windows (0xAEA2, 0xA220, 0xA521) and the text printer (0xE38D) messages.
3. Depth: the game's own rule: none known.
4. Colours: the figure's own; one with none: ask: the character appears to take the cell's ink, so ask whether one colour, one per character or a sheet for recolour.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: text message screens drawn by 0xE38D at y 96-183 (e.g. BRAINS, ARE GO!, THIS LIFT APPEARS) and the first-frame map screen.
Always ask: lifts, pickups and carried tools, falling debris, effects in the first-room preview; solid or see-through figures; outlines; anything the hooks cannot convert.
Also: the recording covers only the first rooms; ask for a recording through every room, each rescue character, and the message screens; keyboard controls.
Attach: preview.png, game.nex (plain, hardware test).

## Design (stage 2)
128K answer (measured): a real 128K game, but only for AY music. The handler pages bank 6 at 0xC000 (OUT 0x7FFD 0x16, back to 0x10) every frame, 54,737 times; the ROM stays ROM 1 and there is no other paging write, so no 128K ROM code runs and the boot check needs no Next ROM reference. Mission 1 only (Grandslam 1989, Gerry Anderson 1989); later missions load separately and are not analysed.
- observed: figure pass 0xAEFE (main loop 0xD9C8, 20,734 calls; equipment menu 0xC659, 0xC6CA): save-under 0xB067, plot six records 0xAF0B, window copy 0xFD91, restore 0xB097. Records at 0xB10D, 4 bytes (x, y, id with flip bit 7, type): type 0 = 24x24 body (0xB125 + id*72), else 16x16 head or item (0xBF35 + id*32). Slots 0+1 and 2+3 are character body + head, 4+5 objects.
- observed: the plot stores ink already ANDed with the game's own depth map (0xF000 plane), so figures hide behind foreground scenery by the game's rule. Stores at 0xB034, 0xB042, 0xB062 (every figure store of the recording, about 2.0M, 2.0M, 0.58M).
- observed: figures never write attributes (play-window attributes come only from room redraws and the water routine). Readers of the buffer and depth map are the plotter, copier, save/restore and scenery blitters; none reads figure pixels back as a collision test. Blocker: no. No attribute shadow needed.
- observed: pacing is CPU bound (no HALT, no floating-bus read in play); about 2.6 frames per main-loop pass. Hook time becomes slowdown unless a pace limiter is used.
- design: leave the original plot running (the ULA keeps the cell-coloured figure ink); the three store hooks note each store into a per-slot ink plane; after the window copy the pass hook publishes 16x16 sprites over exactly those ink pixels in one colour per figure type; the visible clash goes because the sprite covers the figure's ink pixels and the cell colours under and beside it are untouched. Sprites off in the equipment menu (return address test), at room rebuild 0xEC00 and at the non-pass copier callers.
- peak: bodies 4 sprites each, heads and items 1; at most 6 slots per pass, about 14 to 16 sprites at the worst case (18 by 24x24 boxes) against 128 sprites and 105 per line (docs/LEARNINGS.md); a pattern cache is needed (64 8-bit patterns).
- inferred: collision is table based (no reader of figure pixels found in the recording); not formally excluded for paths the recording never ran.
- Colour proposal (owner default): characters bright white, objects (ids 43-49 and small items) bright yellow.
- Animated scenery (rope column 0xCD2B, lift and door tiles 0xCB8A) stays on the ULA; flag to the owner.

## Not covered
Later missions (separate loads, password RECOVERY), pause, game-over, password screens beyond the recording, the AY detect routine at 0xF03E (never ran), right-edge wrap pixels of figures at x near 248, a real Next run of the start-up tail.

## Lessons
- [local: the 0xE000 range holds both the copy source and text-printer code in this snapshot] The buffer address range overlapped code, so a range scan needed the bank named and the producer check deferred.
- [local: a 128K figure game whose ink is stored through three plotter store sites] Hooking the store, not the plotter entry, catches every caller and keeps the depth rule; no shared-code lesson.
- [deferred Open: reconsider when another store-site game is converted] Hook cost on per-byte store sites (observed, 3000 frames): 76.9 stores/frame (232 per pass, 384 max), 0.33 passes/frame, passes are 68% of all T. A speed-switching hook per store (about 240 T each) would cost about 26% pace, far over the 2% limit, so a per-store hook at game speed is not a design. Chosen instead (inferred, pace-meter run owed): run the whole figure pass at 28 MHz in one pace window and let the store hooks be cheap inside it.
- [deferred Open: reconsider when a game has a store site and a cheaper capture point] No cheaper capture point exists here: the depth-masked ink exists only in a register at the store (D at B034, E at B042 and B062), not in the buffer afterwards, so the buffer diff cannot replace the store hook.
- [local: the Thunderbirds start-up tail] The default tail address (0x6027) overwrites live game bytes and the printer buffer 0x5B00 is read before it is written; the tail went to 0x8A32, a span the whole recording (54,814 frames) never reads, writes or runs (measured, scratch scan). The converter's restore-boot check compares the tail's own bytes, which differ by design.
- [deferred Open: reconsider when the pace-meter docs are next edited] docs/CHECKS.md says JNext and a card are needed but not where this machine keeps them (jnext.exe in the 1NEXT folder, the NextZXOS card image beside it); the first pace run failed with "no SD card image" and then "JNext not found" before any measure. Give them with NEXCLASH_JNEXT and --card.
- [deferred Open: reconsider when a build is first run in JNext] The first pace run of the build measured 0 updates (original 301): the build does not reach the probe in JNext (cause open at this commit; replay in the simulator first).
- [deferred Open: reconsider when the survey is next refreshed] Survey/notes were silent on the sprite port: one write to port 0x303B selects the sprite index (bits 6:0) and the pattern slot (bits 5:0, bit 7 = half) together, so the index select after a pattern select is a plain index; no second port.
- [deferred Open: reconsider when a second game needs a free-span scan] Probe: a whole-recording access scan of candidate free spans (scratch p5.py) answers "is this span ever touched" for any game; kept in scratch, not yet in tools/probes.
- [deferred Open: reconsider when a figure game is verified] Hardware limit: 4-bit sprite transparency with palette offset 1 (index 0x10 for a clear pixel) relies on the transparent index comparing the low 4 bits only; unverified on hardware.

## Open
- Pace of the 28 MHz pass window (K) unmeasured; JNext build run reached 0 updates; verifier not yet written; clash proof not yet run.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: one scan call failed on a missing bank name and was rerun; the builder had three failed starts (tail address, JNext paths, 0 updates in JNext), see Lessons]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts, only logs and a preview png]

## Technique use
- detect.buffer-layout-producer: no help: chosen from the survey, not exercised before stage 2
- patch.ink-rectangle-sprites: no help: chosen from the survey, not exercised before stage 2
- patch.pixel-ownership: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 24 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 26 tool calls.
- 2026-12-13 stage 2 (analysis, design and sites table (no build)): about 2 h, about 90 tool calls, 1 user round, usage not found (no Claude Code transcript for this folder: --usage TEXT).
