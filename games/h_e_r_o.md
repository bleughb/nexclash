# h_e_r_o (48K, H.E.R.O. cave-rescue helicopter-man game, Activision)

Techniques: `patch.xor-overlay-keep-ula`, `detect.gameplay-screen-readers`

## Next session
Stage: 3 done: sprite build verified on the whole recording (84,798 frames), stamped. Draft PR open.
Start with: owner play of h_e_r_o_sprites.nex; recordings that reach the unreached sites (below); decide the colours.
Open: see Not covered.

## Snapshot and start (0b)
48K, PC 0xA9A9 in RAM (the game, interrupt handler entry), IM 2 with vector 0xA8FF, DI, SP 0x7514, border 0. Not a loader snapshot (BASIC is the original loader, USR 23296 unused now). Plain game.nex boots OK in the simulation, tail at 0x5B00 (printer buffer untouched).

## Suitability and coverage (stage 0)
Moving figures: yes. Survey basis: pixel memory redrawn through 89% of the 100 seconds; preview shows the hero, creatures and lasers moving over coloured cave walls on a black-paper play area. Human recording, 5001 frames, no desync WARNING. GATE: CHECK, 5 CALL sites never reached, all to 0xD330 (0xB05A, 0xB23C, 0xB274, 0xC74D, 0xCE35) plus one to 0xD160 (a number/text printer at y 168 in the status line, note only). 0xD330 draws small 3-byte pieces at 88-183 x 72-87 and may be a figure plotter (enemies, lasers or dynamite), so its unreached callers are a recording gap. Exit met: no (a possible figure plotter has unreached callers); ask for a recording that reaches more creature kinds before stage 2.

## Observations (basis; scope: this recording)
- Figure plotters: 0xD330-0xD36F, 0xCFCA-0xD059, 0xB298-0xB317: the XOR plotters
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
- [local: windowcheck] worked, but NOT REACHED: no window stands over the hero for 10 frames in 4,000 frames of the recording.
- [local: XOR hero with game-set attribute cells; seen in this game only] The hero is XOR-plotted after the game paints the cells under it; sprite colour must be chosen, since the figure has none of its own.

## Conversion (stage 2-3)
- Engine: nexclash/h_e_r_o.py, hooks asm/h_e_r_o_hooks.asm (alt ROM image 1, 28 MHz), sites docs/sites/h_e_r_o.json. The 22 CALLs of the XOR plotter 0xD330 and the hero plot CALL (0xD545) go to hooks that show or hide a 2-sprite slot, then jump to the original plotter: ULA writes all kept, sprites cover the XOR figures. Both bitmap clears hide every sprite. Painter stores for figure cells removed (the game's readers only test class: below 8 / bit 7).
- Slots: 0 hero (cyan), 1-4 creatures (colour from the record's colour byte +9), 5 chaser (white), 6 miner (yellow), 7 blast (bright white). Colours are a design choice, to be confirmed by the owner.
- Gated hero (0xB298, walk in/out): the hero stays the game's own ULA figure and the sprite is hidden while the ghost flag 0xBF88 is set (found by the full verify: frames 43232-43326).
- Verify: patched against original at every patched call, per-slot XOR layer against sprite pixels at every frame; laser strips overwriting figure bytes are counted, not failures (the sprite covers them).
- Attribute readers (20): class tests (CP 8, CP 7, BIT 7) plus ink-only readers C55F, D2EC, D817, D841: they differ from the original only in the low 3 bits of a cell under a figure.

## Not covered
Sites never reached: 0xC74D, 0xD4E0, 0xB1E6, 0xB23C, 0xCE09/0xCE35/0xCEA3 partly (unit tests only). Laser strips and the chaser's extra OR rows (0xCD7F) stay on the ULA. Pause and message windows not seen. Guessed: the creature colour mapping from the colour byte. No hardware run.

## Friction
- reuse: [local: switchblade.py and finders_keepers.py as the template, hooklib, asm2profile, mkrecord, run_logged]
- retries: [local: one, the blast painter window began mid-instruction, found by reading the bytes]
- environment: [none: no environment lesson]
- hand-rolled: [local: disassembler and census scripts in scratch, not committed]
- scratch: [none: scratch kept outside the repo]

## Technique use
- patch.xor-overlay-keep-ula: helped: the hooks run the original plotter after the sprite update, all ULA writes kept
- detect.gameplay-screen-readers: helped: the verify's reader census and painter class check

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 3 tool calls.
- 2026-12-12 stage 2 (sites table + detector + registry row): about 0.8 h, about 40 tool calls.
- 2026-12-12 stage 2 (hooks first build (asm, profile, engine draft builds)): about 0.5 h, about 25 tool calls.
- 2026-12-12 stage 3 (first verified run (quick 4000 and 10000 frames PASSED)): about 0.7 h, about 35 tool calls.
- 2026-12-12 stage 3 (full verify 84,798 frames PASSED + stamp; ghost-flag fix after one full FAIL): about 1.5 h, about 40 tool calls, 2 retries (design-change, wrong-hook-site).
