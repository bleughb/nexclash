# the_sacred_armour_of_antiriad (48K, Palace platform adventure: hero, sprites and scanner panel)

Techniques: `patch.pixel-ownership`, `patch.attribute-shadow`, `detect.tracked-unit`

## Next session
HELD (2026-12-13): analysed to stage 2, no engine, sites table, hooks or record exists; this file lands alone so the analysis is kept.
BLOCKER: gameplay reads back the attribute cells the figure painter writes, as an object collision and identity map. The painter 0xBCC0 fills the cells under a figure with the figure colour D, only where the cell equals the background attribute (0x6598, value 6); 0xBCDF puts the background back. Readers measured over the whole recording (28,453 frames, reads that hit a painted cell of all reads): 0xC31A 2,260 of 6,856; 0xC3A9 798 of 959; 0xC3B3 911 of 959; 0xC61A 4,172 of 4,578; 0xC624 5,452 of 15,131; 0xD06D 25 of 511; CPIR at 0xD7FF (the background-colour changer 0xD78B) 174 of 8,704; values seen 2-7 and 0x42/0x46/0x47. Why it blocks: removing the paint changes gameplay, so the sprite overlay cannot simply stop the painter, and the XOR and back-buffer cards do not fit (masked AND/OR draw with an undo delta, no back buffer composer).
Candidate design (not built): patch.attribute-shadow in its cheap form: suppress the two paint stores (same-length CP (HL) at 0xBCCC and 0xBCEB, timing kept) so the ULA keeps scenery colours; keep a small painted-cell list in hook state (per object rectangle from the IX record bytes 37-40 and its flag buffer, colour D); hook every attribute reader above to return D for a painted cell and the ULA value otherwise; hide all sprites at room redraw. Sprites from the draw sites 0xB53E (masked), 0xB543 (OR) and 0xB5E3 (XOR), hidden at the erases 0xBD85 and 0xBDCF.
Decision needed from the owner: fund this build (about 8 reader sites, the paint redirect, 13 object records; hook memory in slots 2-4, the game uses the printer buffer 0x5B00; each patched read verified against a model of the original attribute file) or leave the game as a plain .nex. Colour per figure type (hero, OR enemies, XOR effects) is the owner's default 4, still to choose.
Stage: 2 (build) NOT STARTED, stopped after the attribute probe on 2026-12-12; the design was too big for one session.
Inputs: game snapshot (sha256 3d5a1179cd02) and one human recording of 28,453 frames (the older 5001 is only where the first survey stopped); whole-recording survey. Owner's "Defaults" answer (2026-12-10) applies.
Start with: the sites table docs/sites/the_sacred_armour_of_antiriad.json, then the detector, engine module and hooks, then the record.
Open: reader hooks for the 8 attribute read sites, painter redirect, sprite hooks for 13 object records, room-redraw hide-all, colours per figure type.

## Snapshot and start (0b)
48K, PC 0xAC2E in RAM (game running, not a loader snapshot), IM 2 (vector 0xFEFF -> 0xFDFD -> 0xD2C1), DI, SP 0xFFE2, border 0, no inspect warning. Plain game.nex: no proven-safe tail location (converter default used), simulated boot OK. Recording is human-played.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixel memory redrawn through 96% of 100 s; preview shows the hero, flying and ground enemies, and a moving scanner panel. GATE: CHECK, 1 unreached CALL site: 0xD77E to 0xD436, which block-copies the 24x? scanner window of the HUD panel (x 112-151, y 144-167): a panel/HUD routine, not a figure plotter (basis: survey group 7 and disassembly). No desync WARNING. Exit met: yes (only a non-figure site unreached).

## Observations (basis; scope: this recording)
- observed: per-object update at 0xB4D6: erase 0xBD85 (calls XOR routine 0xBE1A with the saved delta), draw with 0xBCFD (masked AND/OR with 0x6300 mask table, saves ULA-old XOR new into the +256 undo buffer via DE) or 0xBD2C (OR with undo), then 0xBDF3 restores attributes (0xBCDF) and 0xBCC0 paints attribute cells for the figure (writes 0 pixel bytes, 55k attribute bytes). 0xBE1A is XOR erase/plot (449615 bytes written, 3 callers: 0xB4D6, 0xBD85, 0xC957).
- observed: 0xBD85 erases only if the object was drawn (IX+0x1E flag), HALT at 0xB4E6 in one mode (0xE473 = 8): frame-waiting pace (survey: pace frame-wait). 4816 interrupts in 5001 frames; handler uses AF' and the 7FFD/OUT 254 area; slots 1-4 never touched by the ISR.
- observed: the scanner panel 0xD436 copies a buffer (block copy 77400 bytes, 645 calls) into the HUD; the 0xD400 routine calls the HUD pieces.
- inferred: attribute colour is cell-level (figure cells get the figure colour D, background colour kept at 0x6598), so figures clash with scenery colour; the preview shows teal/coloured blocks under figures.
- inferred: erase uses an XOR delta, so a sprite overlay must keep the ULA exact; XOR + masked mixed model.
- unknown: exec.game_reads_r, mem.hook_page_slot_free (ISR leaves slots 1-4 free: likely true), render.paints_figure_attributes (likely yes), gameplay attribute readers, any non-plotter reader of figure pixels (collision), pixel readers at 0xC29B/0xC624 and others.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pixel-ownership (masked + undo buffer with other screen writers such as 0xC7FB, 0xCAE6, 0xDB5D; to probe in stage 2: other writers change figure bits), patch.attribute-shadow (figure attribute painting 0xBCC0/0xBCDF; to probe in stage 2: attribute readers, free slot), detect.tracked-unit (classify what one call of 0xBE1A/0xBCFD/0xBD2C draws; three callers of 0xBE1A).
- Rejected: patch.xor-shadow (the figure draw is masked AND/OR, not pure XOR; untested for the erase path), patch.xor-overlay-keep-ula (only the 0xBE1A erase is XOR), patch.ink-rectangle-sprites (attribute readers unknown; deferred), patch.scratch-redirect (no back-buffer composer seen; the block copy goes to the HUD scanner, untested).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: HALT and frame wait, measured by the survey only as frame-wait; T per call median 4821 (0xBE1A), 19202 (0xBCFD), 6809 (0xBD2C): hook budget unmeasured. Not measured: removal experiment, attribute readers, collision reads of figure pixels. Stage 2 probes first: scan 0x5800-0x5AFF readers, writers of the undo buffer (DE+256), callers of 0xBD2C/0xBCFD. Difficulty 3: unknown engine with an erase-by-delta undo and cell attribute colouring, several plotters, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the hero (armour/man), flying enemies, ground enemies and creatures, projectiles and effects from 0xBE1A/0xBCFD/0xBD2C.
2. Scenery, HUD, score and text stay on the ULA: the bottom panel (scanner, score 01675, energy bars, indicator) stays; only the scanner screen at 0xD436 is HUD.
3. Depth: the game's own rule: the figure is in front of scenery; behind foliage? unknown (ask once the sheet shows foliage overlap).
4. Colours: the figure's own; the figure has none beyond the cell colour (cells filled with colour D): ask the owner (one colour, one per type, or a sheet).
5. Menus, pause and message windows over the play area: unknown; the recording shows none.
Always ask: laser bolts, explosions and effects; solid or see-through; scenery clash cells (teal blocks around figures); the large rock and tree art.
Also: recording gaps: one area, no armour-pickup scenes, no pause or death, no second level; unreached 0xD77E is the HUD. Keyboard controls not read.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [kb lesson.figure-colour-cells-read-back-as-map: Antiriad gameplay reads the cells the figure painter writes] failed: the stage-0/1 plan chose patch.attribute-shadow but treated the readers as unknown ("likely yes" for painted figure attributes); until the stage-2 scan of 0x5800-0x5AFF readers was run the design could not be costed. Measured: 6 reader routines hit painted cells thousands of times (0xC624 5,452, 0xC61A 4,172, 0xC31A 2,260), so the paint cannot be dropped. Cost: the build was stopped after the probe, no engine. Warning sign: the survey's unknown list already named render.paints_figure_attributes and the gameplay attribute readers as open.
- [kb lesson.figure-colour-cells-read-back-as-map: a cheap shadow must replace every reader] worked: probing the readers on painted cells by a simulated replay of the whole recording (count of reads that hit a painted cell per reader) separated readers that matter (0xC3B3 911 of 959) from near-miss ones (0xD06D 25 of 511) and gave the list of sites to hook; applies when the recording exercises the readers, and it does not cover levels, rooms or pickups not in the recording.
- [local: mixed XOR erase, masked draw and cell colours] worked: the probe showed that this game erases by an XOR delta kept in an undo buffer and recolours whole attribute cells, so a sprite is exactly the graphic bits g (new = (old AND mask) OR g, delta new^old at DE+256) and the overlay keeps every ULA write; neither pure XOR nor back-buffer cards fit as they are.
- [local: unreached call belongs to the HUD copier] worked: the one unreached CALL site 0xD77E is the scanner panel copy, a non-figure site, so the stage 0 exit holds.
- [local: design needs a larger session than one] failed: the design covers 13 objects and 8 attribute reader sites; the work was stopped after the probe because it was too big for one session. Sign: the stage 0 GATE only counts plotter call sites and says nothing of readers.
- [doc docs/LEARNING_CAPTURE.md §5. Blocked or held games] process: the analysis stopped early was kept only on a branch; the blocker and measured numbers now live in this file and the shared lesson.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.pixel-ownership: used: chosen from the survey; the stage 2 probe read the draw and erase paths, nothing built
- patch.attribute-shadow: used: its precondition (readers of painted cells) probed in stage 2 and found; cheap form designed, not built
- detect.tracked-unit: used: the 13 object records walked from the update at 0xB4D6; nothing built

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 3 tool calls.

## Stage 2 findings (2026-12-12, whole recording 28,453 frames; scratch probes, not committed)
- observed: 13 object records walked by the update at 0xB4D6 (IX records, 26,481 updates): 0xF8D2 (hero: masked 0xBCFD, 4 bytes x 35-42 rows), 0xF99A (OR 4x42), 0xF9FE / 0xFA30 (OR 0xBD2C, 4-5 bytes x 13-21 rows), XOR-drawn (type 3, via 0xBE1A at 0xB5E3) 0xF904, 0xF936, 0xF968, 0xF9CC, 0xFA62 and 0x5E5A, 0x5EBE, 0x5FAA, 0x60AA (effects up to 8 bytes x 5 rows, 4x21). Draw calls per recording: masked 8,606, OR 7,863, XOR 10,012; erase 0xBD85 24,072 + XOR erase 0xBDCF 7,142.
- observed: draw = new = (old AND mask[0x6300+g]) OR g, undo delta new^old at DE+256; erase XORs the delta back (0xBE1A). Figure graphics are contiguous byte rows (DE low byte counts up), so a sprite is exactly the graphic bits g: overlay keeps every ULA write.
- observed (decisive): 0xBCC0 paints the cells under a figure with the figure colour D only where the cell equals the background attribute (0x6598, value 6), 0xBCDF puts the background back. GAMEPLAY READS THE PAINTED CELLS: readers 0xC31A (2,260 of 6,856 reads on a painted cell), 0xC3A9 (798/959), 0xC3B3 (911/959), 0xC61A (4,172/4,578), 0xC624 (5,452/15,131), 0xD06D (25/511), CPIR 0xD7FF (174/8,704, the background-colour changer 0xD78B), values 2-7 and 0x42/0x46/0x47. The attribute file is the objects' collision/identity map, so simply removing the painting would change gameplay.
- observed: attribute writers 0xBCCC, 0xBCEB (figure paint/restore), 0xCAE6 (tile), 0xD5D2, 0xD6FD, 0xBC09, 0xDB5D/0xDB71/0xDB81, 0xD8EE, 0xD60F, 0xD803, 0xDFC5, 0xD06C, 0xD08E, 0xD0A7, block read 0xD452-0xD45A and 0xE001 (HUD / screen copies). Painted cells are overwritten by 0xCAE6 (291 times) and 0xD803 (51).
- decision (not yet built): patch.attribute-shadow in its cheap form. Suppress the two paint stores (same-length CP (HL) at 0xBCCC and 0xBCEB, timing kept) so the ULA keeps scenery colours; keep a small painted-cell list (per object rect from the IX record 37-40 and its flag buffer, colour D) in hook state; hook every game attribute READER (list above) to return D for a painted cell and the ULA value otherwise; hide-all at room redraw. Needs hook memory: ISR leaves slots 2-4 free (survey), printer buffer 0x5B00 is used by the game. Verify per reader call: patched read equals the original's read (needs a model of the original file).
- Sprites: hero 4x42 = 2x3 tiles of 16x16; max effect 8x5 bytes; about 0.6 masked/OR draws per frame, light hook load.
- Colour choice (default 4) still to make: hero, OR enemies, XOR effects (one colour per type).
- Not covered by the recording (list for the PR): later levels, bosses, other rooms, pause/menus, armour pickup, death.
