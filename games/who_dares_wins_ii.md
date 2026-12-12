# who_dares_wins_ii (48K, isometric-looking shoot-em-up, tiled scenery redrawn every frame, OR-blitted figures)

Techniques: `patch.ink-rectangle-sprites`, `patch.preserve-r`

## Next session
Stage: 1 done except the owner's answer (design question drafted, not sent).
Inputs: game.z80 (sha256 c7e1bd6756d2), rec.rzx (5001 frames, none autosaves); survey in top500s01/inputs/T057/out (not re-run).
Start with: send the stage-1 question (below) with preview.png + game.nex; stage 2 only after the answer.
Open: figure plotter callers not listed (entity drawer 0xC959 and its per-type branches); whether gameplay reads figure pixels or attributes; R reads (one seen, 0xCDA8); hook memory slot (slot 2 and 6 touched, 3/4/5 never by the ISR); frame-wait site not located.

## Snapshot and start (0b)
- 48K. PC 0x03D6 is in ROM (the beeper routine, game sound), not a loader: IM 2 with vector 0xDDFF to a RAM handler at 0xC1C1, HUD and play screen already running. The BASIC program (USR 0xDE12 = 56850) is still in memory but the game code is live, so loader_snapshot is false.
- DI at the snapshot, SP 0x5EE4, border 0, RAMTOP 0x5EFF. Plain game.nex: simulated boot OK, tail at 0x5B00 (checked safe by the survey).

## Suitability and coverage (stage 0)
- Moving figures: yes. Basis: the survey saw pixels redrawn through 95% of the 100 s analysed; preview.png shows a yellow player man, blue walkers and a red vehicle moving over scrolling terrain with a SCORE / MEN / HI line at the bottom.
- GATE: CHECK. Two unreached CALL sites to the tile plotter 0xC5F7: 0xD213 (HUD strip area, y 184-191) and 0xD8C6 (next to the message printer at 0xD8D1). Both are text / HUD printers, not figure plotters: noted only. No desync WARNING. Exit met: yes.
- Recording: human recording (games.csv), 5001 frames, a single run of play: later levels and weapons are probably not reached.

## Observations (basis; scope: this recording)
- observed: tile plotter 0xC5F7 copies an 8x8 cell from the font page at 0xF800+ to the screen and its attribute byte via HL' (0xC60C); the scenery is rebuilt each frame (71217 calls from 0xD526 inside the cell-row loop 0xD4F0, whole play area x 0-255 y 0-183). Direct to the screen, 0% block copy: no back buffer seen.
- observed: figure plotter 0xD54B: pixel bytes shifted and ORed onto the screen (0xD5A9-0xD5B3 read, OR, write; 3 or 5 byte rows), then a cell rectangle of attributes recoloured by AND 0xF8 OR C (routines 0xD5DA / 0xD5F6, ink only, paper kept). So figures are OR-blitted 1-bit images that take colour by ink over cells. Three variants by type byte (IY+3): 0xD598, 0xD61C and 0xD69C branches.
- observed: 0xD54B costs median 5582 T per call (max 11415), up to 6 calls a frame, 13.6 % of frame time (cost --at 0xD54B, 1500 frames). The objects come from the table 0xC0CD-0xC0DE (18 slots) walked by 0xC5C8 and the drawer 0xC959, and also from IX near 0xC15C-0xC162 (second table).
- observed: other screen writers 0xCD91 (182k pixel bytes, 7142 calls; this is an enemy update that also does LD A,R at 0xCDA8), 0xC39C (117k bytes, called once per frame from 0xC2AB), 0xCF1C and 0xD0E8 (per-frame scenery / HUD pieces). Their roles are inferred from the survey rows only.
- observed: the interrupt handler only increments FRAMES at 23672 (IM 2, 7 instructions), so music and beeper are in the main loop; the survey fact says pace frame-wait.
- inferred: scenery cells are redrawn from a map each frame, so the OR figures never need undoing (no erase routine seen): the shape suits sprites on top of a clean ULA.
- inferred: the ink OR over a cell rectangle causes the clash the owner would see (figure colour spills into the cell's scenery).
- unknown: render.paints_figure_attributes (likely yes), screen.gameplay_reads_figure_pixels / attributes (collisions may read the screen), exec.game_reads_r (one site seen, others not searched), mem.hook_page_slot_free (ISR touches slots 2 and 6 only), sprite working set.

## Patch plan (STANDARD 4-5)
- Chosen: patch.ink-rectangle-sprites (observed OR blit plus ink OR over the cell rectangle; render.paints_figure_attributes inferred from 0xD5DA, to probe in stage 2; design.no_figure_clash is the owner's answer; sprite.working_set_fits and screen.gameplay_reads_figure_attributes to probe in stage 2).
- Chosen: patch.preserve-r (observed LD A,R at 0xCDA8; default for a new engine; search for further ED 5F sites in stage 2).
- Rejected: patch.scratch-redirect (no back buffer observed: 0% block copy into the screen, direct tile writes).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the plotter ORs, it does not XOR: the survey xor yes fact is not borne out by the 0xD5A9 code).
- Rejected: patch.attribute-shadow (needs gameplay to read attributes and a free slot; both unknown, and the ink-rectangle card is the simpler fit).
- Deferred to stage 2 probes: patch.pixel-ownership (scenery redraw is the only other writer so far, which would not change figure bits).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
- Pacing: frame-wait; the ISR is trivial, and the busiest frame has 6 figure draws at about 5.6k T each, so a faster hook must wait for its time (not measured yet). What stage 2 must probe first: the removal experiment on the figure plotter 0xD54B (do collisions read the screen?), every caller of 0xD54B and 0xC959, R reads, free slot for hook state.
- Expected difficulty 3: unknown engine with a single clean tile redraw and one OR figure plotter family (three variants), objects in a table; plotters and callers not all located, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the yellow player man, the blue walkers, red vehicles and the other objects drawn by 0xD54B (all 18 table slots).
2. Scenery, HUD, score and text stay on the ULA: the terrain tiles (0xC5F7), the SCORE / MEN / HI line and the message text.
3. Depth: the game's own rule: figures are ORed over the tiles after the scenery is built, so figures in front of everything, but a tall scenery piece may be redrawn over them later in the frame: to check on the preview.
4. Colours: the figure's own; the figures have no colour of their own (the game recolours the cell ink): ask the owner (one colour, one per type, or a sheet for recolour).
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: the end-of-life / next-level message printed by 0xD8D1 is the known one; others unknown.
Always ask: shots or explosions if present (not seen in the preview), solid or see-through figures, outlines, anything the hooks cannot convert (shadows?).
Also: recording gaps: later levels and weapons are not reached by one 5001-frame human recording; ask for one that reaches them; keyboard or joystick control unknown.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: figures take colour from a cell ink OR over a rectangle] Who Dares Wins II recolours cell ink under each OR-blitted figure, so the figure has no colour of its own and the owner must choose one.
- [none: no finding beyond the engine facts above] The survey's xor yes fact did not match the OR read-modify-write at 0xD5A9; disassembly settled it.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts, only a cost log]

## Technique use
- patch.ink-rectangle-sprites: no help: chosen from the OR plus ink rectangle code, not exercised before stage 2
- patch.preserve-r: no help: chosen from the LD A,R site, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 14 tool calls.
