# zombie_calavera_prologue (48K, Mojon Twins platformer, cell-composited sprites)

Techniques: `patch.scratch-redirect`, `patch.ink-rectangle-sprites`, `detect.pacing-structure`

## Next session
Stage: 2 stopped at the clash measurement (no real colour clash: no conversion built).
Inputs: game.szx, rec.rzx (5001 frames, human recording).   Branch: add-zombie_calavera_prologue
Pending owner answers: whether a conversion is still wanted for added figure colour alone (not clash removal).
Start with: only if the owner wants colour added: stage 2 from the Patch plan; the compositor facts are in Clash measurement.
Open: sprite layer routine past 0xE260; free hook memory; interrupts-off pacing unmeasured.

## Snapshot and start (0b)
48K, PC 0xE90A in RAM (game or title running, not a loader snapshot; loader_snapshot false), IM 1, DI, I 0x3F, SP 0xF1A2, border 0. BASIC is the Churrera loader only (no USR target). Plain game.nex: FAILED, 48K block too short (19223 bytes); the user tests it on the Next with the question.

## Suitability and coverage (stage 0)
Moving figures: likely (pixels redrawn in 67% of the 100 s analysed). The preview shows a title menu, then a platformer: player, enemies and pickups over coloured scenery. GATE: OK, all 8 CALL sites of 0xE05B reached. No desync WARNING. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: one cell compositor 0xE05B draws one 8x8 cell per call (8 pixel bytes plus one attribute byte); 8 call sites at 0xDFF0-0xE01A inside the dirty-cell sweep at 0xDFBC (called from 0xDFAF); about 49,500 calls over 5001 frames, median 1203 T.
- observed: it builds the cell in an 8-byte scratch at 0xDFB3, then stores it to screen at 0xE1D1-0xE1ED and the attribute at 0xE1F8 (attribute kept in 0xDFBB); a sprite layer path with mask tables (0xE247, 0xE1FC) ORs or ANDs sprite data into that scratch.
- observed: no interrupt accepted in 5001 frames: game runs with interrupts off, no frame sync.
- inferred: an SP1-style layered cell engine (tiles and sprite layers composed per cell from a linked cell table at 0xD900/0xCD79, dirty flags at 0xCD19); figures are composed into the cell, not into a separate buffer.
- unknown: figure/cell predicates (render.paints_figure_attributes, xor, mem.hook_page_slot_free, readers of figure pixels); sprite layer callers; sprite graphics layout.

## Patch plan (STANDARD 4-5)
- Superseded by Clash measurement (stopped there; nothing built). Chosen at stage 1: patch.scratch-redirect (render.target.back_buffer true; redirect to the cell scratch 0xDFB3; plot.call_target_redirectable and mem.hook_page_slot_free to probe in stage 2).
- Chosen: patch.ink-rectangle-sprites (attributes are written per cell by the compositor; no_figure_clash and figure-attribute use to probe in stage 2).
- Chosen: detect.pacing-structure (interrupts off, no frame sync; hook time changes game speed).
- Rejected: patch.preserve-r (game does not read R, measured). Others deferred on unknown predicates: to probe in stage 2.
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Clash measurement (stage 2, first step; scope: this recording, 5001 frames)
- observed: the compositor (0xE05B) takes the cell attribute only from the first (base) layer of a cell (store at 0xE064, kept in 0xDFBB); every later layer is a figure layer (type 0x41) and its attribute byte is 0x80 = keep (the branch that would store a layer's own attribute, 0xE1BE, ran 0 times in 49,483 cell calls). The final attribute store (0xE1F8) always equals the base layer's.
- observed: of 49,483 calls, 8,357 + 150 + 48 + 42 + 11 + 9 are base only; about 40,900 add one to four figure layers. Attribute of every figure cell: 0x48 (bright, paper blue) 40,100, 0x10 (paper red) 800, 0x68 68; all ink 0 (black). Only 24 calls (0x0F, 0x4D: HUD cells) have a different ink. Scenery ink in the same cells is also black.
- observed: so figures never set or change an attribute: no cell ever holds two different colours, nothing is clipped by a cell edge, and the whole play area is black ink on a per-column paper colour. 36 play cells changed attribute in the run, all by the scenery's own tile changes.
- decision: no colour clash to remove (precedent: lesson.cell-map-renderer-model, lesson.clash-by-layer-and-no-clash, Atom Ant monochrome). Stopped before the patch plan; the three chosen cards stay unexercised. A conversion would only add colour to black figures, which is not what this tool removes; owner to say if wanted.
- limit: other rooms, later levels and the end screen are not reached by the recording; a layer with its own attribute could exist there (the 0xE1BE branch is in the code, never taken here).

## Feasibility (3d, summary)
Pacing: no frame sync; the cell loop itself is the main cost, so any added work slows the game; not measured. First probes in stage 2: which sprite layer entries compose figures into a cell (the 0xE247 path and its callers), whether tiles and sprites can be separated per cell, and where figure colour comes from. Difficulty 3: unknown engine, one composer, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: player, enemies, pickups and the top counters' icons if composed as sprites (all through compositor 0xE05B, 8 sites).
2. Scenery, HUD, score and text stay on the ULA: the bottom status bar (lives, keys, items) and title text.
3. Depth: the game's own rule: none known yet; sprite layers sit over tiles in the cell.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): which figures take cell attributes is unknown.
5. Menus, pause and message windows over the play area: the title menu (keyboard/joystick choice) is full screen; others unknown.
Always ask: effects, pickups, solid or see-through figures, outlines, anything the hooks cannot convert.
Also: recording covers one early stretch; ask for a recording that reaches other rooms, enemy types and the end screen.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: engine seen in this game only] Cell compositor with eight call sites inside a dirty-cell sweep; figures share the cell with tiles, so the separation point is the layer step, not the final copy.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [local: one 25-line pc-hook census of layer attributes, not kept; cell_writers.py probe reused]

## Technique use
- patch.scratch-redirect: no help: chosen from the survey, not exercised before stage 2
- patch.ink-rectangle-sprites: no help: chosen from the survey, not exercised before stage 2
- detect.pacing-structure: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 4 tool calls.
- 2026-12-10 stage 2 (clash measured: figures never set attributes; stopped, no conversion): about 0.3 h, about 20 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
