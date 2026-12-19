# laser_squad (128K, turn-based squad strategy, isometric-style tile map)
## Next session
Stage: A0 done (survey, suitability); B1 open. Inputs: laser_squad.z80 md5 23b44bbc, laser_squad.rzx md5 a55ba851 (15330 frames analysed, first 15000 plus machine aim.rzx), tape md5 b7816966. Start with: stage A1 (not started here).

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
- Routine 0x60AF: other. Evidence: 0x60FB LD (HL),A
  Map tile drawer: tile index A -> graphic at 0xE8DF+A*32 (16x16, four 0x6107 calls), then one attribute from 0x5D00 on all
  four cells (0x60FB-0x6105). Soldiers and terrain are both whole tiles of this routine (0x616E: map byte -> table at
  (0xB716) -> attribute + tile index; 0xA00D unit roster; 0x6446 cursor tile 175 attr 0x47).
- Routine 0x6107: other. Evidence: 0x610B LD (HL),A
  Cell copier: 8 bytes from DE to one screen cell. Writer scan of bank0:0xE8C0-0xFFFF over the recording (49652 frames):
  0 writers, readers 0x610A/0x6177/0x617C only. The tile graphics are never composed or XORed: no figure layer exists.
- Routine 0x844C: pixel plotter. Evidence: 0x8493 LD (HL),A
  One pixel per call, modes set (0x8489), reset (0x848F), XOR (0x8492/0x8493); no attribute write. This is the line-of-fire
  trace effect and the survey's only XOR writer (screen writer scan: 0x8493 x268099); not a figure.
- Routine 0x64F7: character printer. Evidence: 0x652E LD (DE),A
  8x8 font at 0xB139, rows doubled (8x16 text), attribute 0x6549.
- Routine 0x6072: character printer. Evidence: 0x6098 LD (DE),A
  8x8 font at 0xB139, single height.
- Routine 0x602C: rectangle filler. Evidence: 0x6036 LD (HL),A
  Clears the whole screen (LDDR fill of attributes then pixels).
- Chosen: none: the soldiers are opaque 16x16 map tiles drawn by the same tile drawer as terrain, each with its own single attribute over its four cells, so a figure never shares a cell with another ink (no figure clash to remove); the tile graphics are static (0 writers), the floor is baked into each soldier tile, and the game keeps no terrain under a soldier to draw a sprite over. Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (the only XOR writer is the line-of-fire pixel plotter 0x844C, an effect); patch.ink-rectangle-sprites and patch.attribute-shadow (figures paint whole-tile attributes but have no clash: one attribute per tile); patch.scratch-redirect (no back buffer: 0x6107 copies static graphics straight to the screen).
- Blitter evaluation: not used because no figure layer is built: the tile copier writes 8 bytes per cell straight from static graphics; a DMA copy of a 16x16 tile would only speed up the original look, and with interrupts off any speed change alters game pace. No-blitter fallback: the plain conversion.
- Design asks: effects
- Question: Laser Squad has no figure clash to fix: soldiers are whole 16x16 map tiles with their own colour, drawn by the same routine as the terrain, and the only XOR drawing is the line-of-fire trace (an effect kept as the original). Convert it anyway (only the plain .nex, no sprite layer), or drop it from the batch?

## Lessons
- [none: survey ran as printed, nothing failed this stage] failed: none
- [none: nothing new beyond the printed steps] worked: none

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
