# h_e_r_o (48K, H.E.R.O. cave-rescue helicopter-man game, Activision)

Techniques: `patch.xor-overlay-keep-ula`, `patch.attribute-shadow`

## Next session
Stage: 1 done except the owner's answer (design question drafted, not sent).
Inputs: game.z80 (sha256 d6c830791961), rec.rzx (5001 frames, no autosaves); survey in top500s01/inputs/T096/out (not re-run).
Start with: send the stage-1 question (below) with preview.png + game.nex; stage 2 only after the answer.
Open: 0xD330 has 9 of 22 CALL sites unreached (figure plotter? unknown), 0xD160 one site unreached; R reads (none measured); free hook memory (7B44-A40F untouched in 5001 frames, not proven); whether logic reads figure pixels; pacing structure unmeasured; classification of the 0xD330 figure kinds.

## Snapshot and start (0b)
48K, PC 0xA9A9 in RAM (the game, interrupt handler entry), IM 2 with vector 0xA8FF, DI, SP 0x7514, border 0. Not a loader snapshot (BASIC is the original loader, USR 23296 unused now). Plain game.nex boots OK in the simulation, tail at 0x5B00 (printer buffer untouched).

## Suitability and coverage (stage 0)
Moving figures: yes. Survey basis: pixel memory redrawn through 89% of the 100 seconds; preview shows the hero, creatures and lasers moving over coloured cave walls on a black-paper play area. Human recording, 5001 frames, no desync WARNING. GATE: CHECK, 5 CALL sites never reached, all to 0xD330 (0xB05A, 0xB23C, 0xB274, 0xC74D, 0xCE35) plus one to 0xD160 (a number/text printer at y 168 in the status line, note only). 0xD330 draws small 3-byte pieces at 88-183 x 72-87 and may be a figure plotter (enemies, lasers or dynamite), so its unreached callers are a recording gap. Exit met: no (a possible figure plotter has unreached callers); ask for a recording that reaches more creature kinds before stage 2.

## Observations (basis; scope: this recording)
- observed: 0xCFCA is the hero-sized XOR plotter (XOR (HL) at 0xCFFA/0xD025, three bytes per row, 24 rows x 2 images, runtime shift by a SRL/RR loop); one caller at 0xD516, 3054 calls, 12475 T median. 0xD516 first paints attribute cells under the hero to value 5 where the cell is below 8 (0xD53A), then calls 0xCFCA.
- observed: 0xC52D / 0xC549 draw fixed bands at y 128-135 (scenery strip / status) from 0xC557 and 0xC598; 0xD849 is a 16K whole-area clear/fill (4 calls in play, 12 more from 0xC4D6); 0xD160 prints 8-row digit glyphs from a font at 0x3D80 (score, y 168).
- observed: interrupts 4966 of 5001 frames, handler at 0xA9A9 saves IX and uses the alternate set; stack up to 40 bytes below; slots 0, 4, 7 never touched by the handler.
- observed: attributes 0x5800-0x5AFF are read and written by many routines (writers 0xAA92, 0xD53A, 0xD868, 0xD27A ...); readers include 0xD535 (the hero's cell check).
- inferred: figures are XOR on the ULA and the scenery is attribute coloured; XOR plus attribute painting means the hero's cells take the game's colour, so clash appears where figures cross the wall colours.
- inferred: the cave is redrawn by block routines at 0xAA82 (30720 bytes) and 0xB2BD; gameplay probably reads the screen/attributes for collision (the attribute readers) but not measured.
- unknown: render.paints_figure_attributes, screen.gameplay_reads_figure_attributes, render.target.back_buffer, mem.hook_page_slot_free, 0xD330 figure kinds, pacing (HALT / frame flag).

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (survey: xor yes; render.composition.xor to confirm by disassembling the writers; figures in front is a design answer).
- Chosen: patch.attribute-shadow (probe in stage 2: the plotter caller 0xD516 paints attribute cells under the hero and 0xD535 reads them; eligible only if logic reads them and a page slot is free: to probe in stage 2).
- Rejected: patch.xor-shadow (conflicts with the overlay card; reads of figure pixels untested), patch.preserve-r (excluded: the game does not read R), patch.ink-rectangle-sprites (deferred: needs attribute and clash predicates).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing unmeasured (card detect.pacing-structure in stage 2). Measured: plot cost 12.5K T median for the hero and about 3.5K T for the small pieces; interrupts almost every frame. Stage 2 must probe first: who calls 0xD330 and what each caller draws, whether any routine reads figure pixels, attribute reads by gameplay, and the free page slot. Difficulty 3: unknown engine with several plotters (0xCFCA, 0xD330 callers) partly unlocated, XOR with attribute painting, pacing unmeasured; the cave scroll routines may need care.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the hero (0xCFCA, one caller), and the creatures, lasers and similar pieces drawn by 0xD330 from 13 caller sites (9 not seen in the recording).
2. Scenery, HUD, score and text stay on the ULA: cave walls and floor strip, power bar, level text, score digits (0xD160), lives and TNT icons.
3. Depth: the game's own rule: figures XOR on the cave, so in front of the walls; no exception seen.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): the hero and creatures are drawn in the cell colour set by the game (attribute 5 under the hero), so they have no colour of their own.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: pause with H and the title/controls screen exist; windows over the cave not seen.
Always ask: lasers and explosions, dynamite blasts, solid or see-through figures, outlines, the two-image hero (are both pieces one figure), and the lava / creature figures at the cave floor.
Also: recording gaps: later levels with more creature kinds, TNT and laser use, deaths, magma walls, the 5 unreached 0xD330 caller sites; keyboard or joystick controls (survey title shows joystick controls).
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: XOR hero with game-set attribute cells; seen in this game only] The hero is XOR-plotted after the game paints the cells under it; sprite colour must be chosen, since the figure has none of its own.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.xor-overlay-keep-ula: no help: chosen from the survey, not exercised before stage 2
- patch.attribute-shadow: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 3 tool calls.
