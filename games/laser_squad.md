# laser_squad (128K, turn-based squad strategy, isometric-style tile map)
## Next session
Stage: A1 redone 2026-12-21 for the smoothness route (owner 2026-12-20); next B1. Inputs: laser_squad.z80 md5 23b44bbc, laser_squad.rzx md5 a55ba851 (15330 frames analysed, first 15000 plus machine aim.rzx), tape md5 b7816966. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
128K, PC 0x028E (ROM), IM 1 DI, SP 0x5E33, border 0, 7FFD 0x10 (ROM 1, bank 0). Plain-.nex boot: laser_squad.nex converter default tail (no proven-safe tail location); 128K boot not simulated, owner tests it at stage 1.

## Suitability and coverage (stage 0)
Moving figures: yes (soldiers and shots move square by square on a scrolling tile map; turn-based, so figures are still between moves), but they are tiles of one cell-map renderer, not separate sprites: unclear whether a figure layer can be separated. GATE: CHECK (6 unreached CALL sites, report not a stop). Clash CLEAR 22.9%; no interrupts accepted (interrupts off).
- Open call 32144 -> 24620 (0x7D90 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 15 bytes away at 32159 (0x7D9F). Disposition: not yet (stage B1)
- Open call 33628 -> 24690 (0x835C -> 0x6072): none. the survey guesses plotter (read the code), 299432 pixel / 37429 attribute bytes; nearest code run: 1 bytes away at 33627 (0x835B). Disposition: not yet (stage B1)
- Open call 35156 -> 33868 (0x8954 -> 0x844C): none. the survey guesses plotter (read the code), 64262 pixel / 0 attribute bytes; nearest code run: 11 bytes away at 35167 (0x895F). Disposition: not yet (stage B1)
- Open call 42201 -> 24620 (0xA4D9 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 1 bytes away at 42200 (0xA4D8). Disposition: not yet (stage B1)
- Open call 45229 -> 24620 (0xB0AD -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 27 bytes away at 45256 (0xB0C8). Disposition: not yet (stage B1)
- Open call 45598 -> 24620 (0xB21E -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 196 bytes away at 45402 (0xB15A). Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: cell copier 0x6107 (writes 77% of pixel bytes, reads cell data 0xED00-0xEDBF, 0xE8C0-0xE93F, 0xEC40-0xEC7F) called by 0x60AF (attribute/cell loop, 12 callers); 0x64F7 draws 407136 pixel bytes plus attributes; 0x6072 and 0x602C copy larger blocks; 0x844C draws 64262 bytes. Interrupts off the whole run; pixel memory redrawn 93% of 306 s. Preview shows deploy screen, map views and unit menus in a 3-D-ish tile style.
- inferred: figures are composed into the cell buffer with terrain (XOR yes) then copied; separating soldiers from scenery will need the compositor, not the copier.
- unknown: whether figure cells carry a distinct tile/id range; figure colours (cells are multicoloured); the 7 open call sites; speed headroom with interrupts off.

## Patch plan (STANDARD 4-5)
- Routine 0x60AF: figure plotter. Evidence: 0x60FB LD (HL),A
- Routine 0x6107: other. Evidence: 0x610B LD (HL),A
- Routine 0x616E: other. Evidence: 0x6178 LD (0x5D00),A
- Routine 0x6181: other. Evidence: 0x618F LD (0x5CFF),A
- Routine 0x612A: other. Evidence: 0x612B LD (0xB715),A
- Routine 0x844C: pixel plotter. Evidence: 0x8493 LD (HL),A
- Routine 0x64F7: character printer. Evidence: 0x652E LD (DE),A
- Routine 0x6072: character printer. Evidence: 0x6098 LD (DE),A
- Routine 0x602C: rectangle filler. Evidence: 0x6036 LD (HL),A
- What the routines do: 0x60AF the 16x16 tile drawer: tile index A -> graphic 0xE8DF+32A, four 0x6107 cell copies at view cell (0x5CFE), then one attribute (0x5D00) on all four cells; every map cell, every unit, the cursor (0x6446, tile 175 attr 0x47) and the panel icons are drawn by it (12 callers). 0x6107 copies 8 bytes from DE to one screen cell. 0x616E the element lookup: map byte A -> (attribute, tile) pair from the table at (0xB716) (0xE65F at deploy, 0xE79F in the battle view; 0x8770 swaps it), then 0x60AF. 0x6181 the 11x11 view redraw in column order (map row stride 80 at 0xD6BF, address by 0x6112) and 0x612A its row-order twin; 0x646C / 0x64B0 redraw view edges (jump table 0x6421-0x6433). 0x844C the line-of-fire pixel plotter (set / reset / XOR, no attribute), an effect. 0x64F7 / 0x6072 the 8x16 and 8x8 text printers (font 0xB139). 0x602C the full-screen clear (LDDR). 0x80B1 the random number routine (0x80B7 LD A,R, then a table at (0x5D9D)); 0x8F5C and 0x94E0 LD A,R feed beeper noise (AND 16, OUT (254),A).
- Measured (machine recording, 15000 frames, reads at 0x617C): map elements 1-75 and 110-127 keep a fixed tile each (terrain, walls, doors, furniture); elements 140-155 have their table entry rewritten at run time (tiles 100-108, 128-139, 160-164, 180 at deploy; 169 in the battle view when not seen): these are the units, one element id per unit, the graphic changing with facing and state.
- Settled from the code: exec.game_reads_r true (0x80B7 LD A,R in the random routine 0x80B1, 10 callers; no LD R,A anywhere); render.composition.xor false for figures (0x610B LD (HL),A plain store; the only XOR writer is the line-of-fire plotter 0x8493, an effect); render.target.back_buffer false (0x6107 writes the screen rows directly); interrupts off (no interrupt accepted in 15330 frames), so the game's own code time sets its pace; design.no_figure_clash true (one attribute per 16x16 tile, 0x60FB-0x6105).
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x80B7 LD A,R; every hook and padded window sets R back to the original count before it returns, so random outcomes stay the original's); patch.pace-limiter (hook.faster_than_original true by design: the view redraws 0x6181 / 0x612A and the edge redraws run at 28 MHz, then the window is padded on the video line count to the original's time; interrupts are off, so FRAMES gives no frame count). Rejected: patch.attribute-shadow and patch.ink-rectangle-sprites (design.no_figure_clash true: one attribute per tile), patch.xor-overlay-keep-ula and patch.xor-shadow (render.composition.xor false for figures; the XOR line trace is an effect kept as the original), patch.scratch-redirect (render.target.back_buffer false), patch.figure-glide (a later round: units step one cell at a time; the sprites made now are what a glide needs).
- Design, default build (original pace, original 16 colours; owner 2026-12-20 smoothness route): the game runs unchanged; every unit tile becomes a hardware sprite on top of its own unchanged ULA tile. Hook 0x616E notes the element id (a unit when its id is in the unit range found above, settled at B1 from the unit count (0xB639) and the roster at (0xB72A)); hook 0x60AF shows sprite k (k = view cell 11 row + column, 121 slots) with the tile's 16x16 graphic in the tile's own ink when the element was a unit, and hides sprite k for any other tile drawn at that cell (terrain, the cursor, fire-mode tiles). Patterns: built from the game's tile graphics at 0xE8DF when a unit's table entry changes (the graphics themselves have no writer). The view redraws 0x6181 / 0x612A and the edge redraws run at 28 MHz with the beeper sound kept at 3.5 MHz, padded to the original's time and R set to the original's count: the same pace, the new view appears at once instead of a visible wipe.
- Design, NXC option `Faster computer turns` (off by default; owner 2026-12-20: "incorporate those types of speedups into an option in the NXC"): during the computer side's turn only, its moves and redraws run at 28 MHz with R advanced as the original (game results identical, only quicker); B1 finds the computer-turn flag and entry by reading the turn loop. The human turn and every menu keep the original timing.
- Figure outline: none needed: the unit tile is opaque in the original (ink on its paper over the whole 16x16 cell), so the sprite carries the whole tile; it looks the same as the original with the shared `No figure outlines` option.
- Sprite look: solid inside the figure, front hides back; units never overlap (one per map cell).
- Default 1: met: every unit (element ids of the unit range through 0x616E, every caller of 0x60AF that draws them) becomes a sprite at its view cell.
- Default 2: met: the map, the panel, the text and the menus stay the game's own ULA output; the build changes no screen byte.
- Default 3: met: units sit one per cell and do not overlap; a later tile at a cell replaces the sprite there (draw order kept).
- Default 4: met: each unit's colour is its tile's own attribute ink from the table (0x6177 LD A,(HL)), the colour the original shows.
- Default 5: met: the unit, object and message screens are drawn by the text printers and the screen clear 0x602C: the clear hides every sprite, and a print into a view cell hides that cell's sprite.
- Owed (listed): unit glide between cells (patch.figure-glide) and in-between views are a later round; the line-of-fire trace 0x844C stays on the ULA as the original (an effect, item a); the computer turn's time split is not measured yet (B1).
- Verify (machine recording, interrupts off): a replay with the memory compare at every hook, plus unit tests from captured states: 0x6181 / 0x612A at several view origins: screen and memory identical, R identical, time within the pace window; 0x60AF for a unit id, a floor id, the cursor: the sprite slot shown or hidden with the right pattern, position and colour; option off: the build is byte-identical in time to the original.
- Blitter evaluation: not used because every per-call write is small (8 bytes a cell copy, 5 bytes a sprite attribute) and below the crossover (lesson.blitter-tiny-copies-cpu); unit patterns (16x16, 4-bit) are uploaded only when a unit's graphic changes; no DMA job, so no core 3.03.00 DDMA gate; the CPU path is the only path.
- Design asks: effects, outlines, see-through, colour differs, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: survey ran as printed, nothing failed this stage] failed: none
- [none: nothing new beyond the printed steps] worked: none
- [none: the A1 redesign rests on byte-checked facts (R read 0x80B7, element table rewrite for units)] failed: none (A1).
- [none: Rebelstar's design (same author) gave the shape: units as sprites over unchanged tiles, padded 28 MHz redraws, R kept; techniques only, no shared code] worked: reading a sibling game's notes first cut the A1 reading to one routine family.

## Friction
- reuse: [none: no earlier game with a similar cell copier in the kb]
- retries: [none: no attempts lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: units as sprites over unchanged tiles, padded 28 MHz view redraws with R kept, NXC option Faster computer turns off by default; bulk, standing answers).
