# who_dares_wins_ii (48K, isometric-looking shoot-em-up, tiled scenery redrawn every frame, OR-blitted figures)

Techniques: `patch.ink-rectangle-sprites`

## Next session
Stage: 3 (prove): engine built, quick runs pass; record + full verify + PR in progress (see the Stage log).
Inputs: game.z80, rec.rzx (32,418 frames, a human recording, no autosaves); survey of the WHOLE recording in top500s01/inputs/T057/out_full.
Branch: add-who_dares_wins_ii. Start with: `python selftest.py --game who_dares_wins_ii --verify --stamp` (background + log).
Open: everything under "Not covered" below.

## Snapshot and start (0b)
- 48K. PC 0x03D6 is in ROM (the beeper routine, game sound), not a loader: IM 2 with vector 0xDDFF to a RAM handler at 0xC1C1, HUD and play screen already running. The BASIC program (USR 0xDE12 = 56850) is still in memory but the game code is live, so loader_snapshot is false.
- DI at the snapshot, SP 0x5EE4, border 0, RAMTOP 0x5EFF. Plain game.nex: simulated boot OK, tail at 0x5B00 (checked safe by the survey).

## Suitability and coverage (stage 0)
- Moving figures: yes. Basis: the survey saw pixels redrawn through 95% of the 100 s analysed; preview.png shows a yellow player man, blue walkers and a red vehicle moving over scrolling terrain with a SCORE / MEN / HI line at the bottom.
- GATE: CHECK. Two unreached CALL sites to the tile plotter 0xC5F7: 0xD213 (HUD strip area, y 184-191) and 0xD8C6 (next to the message printer at 0xD8D1). Both are text / HUD printers, not figure plotters: noted only. No desync WARNING. Exit met: yes.
- Recording: human recording (games.csv), 32,418 frames, a single run of play: later levels and weapons are probably not reached.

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
- 2026-12-13 stage 3 (engine, record, full 32,418-frame verify PASSED and stamped): about 6 h, 3 retries (verifier-mistake).

## Design as built (stage 2, owner defaults 2026-12-10)
- Recording: 32,418 frames (the whole recording; the stage-0 survey stopped at 5,001).
- Clash: removed. The game never reads the screen for its own logic (survey readers: only the plotters' own read-modify-write; collisions use the map byte plus a flag table at 0xF7xx and the object table), so the two figure routines are REPLACED, not shadowed: plotter 0xD54B (OR pixels, then ink AND 0xF8 OR C over the cells) and the XOR dot 0xCA60 never run; the ULA keeps the scenery with its own colours. The tile-redraw erase (0xD4D6) stays the game's.
- Figures: 18 object slots (IX 0xC0CD-0xC0DE, state byte +0, fields stride 20: +20 old x, +40 old y, +60 old figure, +80 x, +100 y, +120 figure) and the player's draw (IX = direction table 0xC15C+, C=1). Figure records at 0xF100 (4 bytes: image, rows, width in bytes 1/2/4), numbers 0-82; x = 2 D pixels, y = E. Each figure is cut into up to four 16 x 16 chunks, 4 sprites a group (group n = sprites 4n-4n+3, player 72-75); the pattern is made from the game's own image at every draw (no cache, no RAM; at 28 MHz).
- Shots: the 2 x 2 XOR dot is drawn by the slot dispatcher (return 0xC5F1) and erased from two callers: the return address decides show or hide.
- Hide: erase-only (0xCC58), dead object (0xCC3D), map scroll (0xC626), slot reload (0xC636), screen clear (0xC204), message window (0xD8D1: area captured, game over).
- Colours (owner default 4: the figures have no colour of their own; the game paints black, blue or red ink classes C=0/1/2 and no ink for bit 7): class 0 and no-ink bright white, class 1 bright cyan, class 2 bright red; shots bright white. Black ink would vanish on the dark scenery.
- Depth: figures in front of everything (the game ORs them over the tiles it has just drawn; nothing is drawn over a figure afterwards).
- Pace: frame-wait on FRAMES (0xC28D); the hooks replace slower code. 39 of about 5,590 main iterations (first 6,000 frames) took two frames in the original and now fit the frame: the game runs at its frame rate there (not limited; noted, owner to judge on hardware).
- R: the game reads R once (0xCDA8, a random value); the hooks do not preserve R: the recording's behaviour is proven by the differential events, natural play differs only in that random value (patch.preserve-r exception; the original's R cost is not reproduced).
- Tail: the plain tail at 0x5B00 (printer buffer untouched in all 32,418 frames).

## Dependencies
- Load and save blocks: the makers' own tape saver at 0xDE22-0xDE3B was left in memory; no call, jump or address word leads to it, so nothing can be saved or loaded in play.
- [none: the line above answers a new check (docs/BULK.md), it teaches nothing new] process: nothing tried here; the code was read
- Readers of the screen and attributes in the whole recording: the plotters' own read-modify-write only (0xD5A9-0xD5B1, 0xD5DF-0xD5ED, 0xD5FB..., 0xD663.., 0xD69C.., 0xD6BF.., 0xCA6F/CA73 for the dot). So skipping their stores changes no game state except the screen, the attributes and the plotter's scratch operand at 0xD665.
- Open (proved only on this recording): later outposts, bosses and weapons may call the plotters with other figure numbers (table numbers 0-82 are all handled by the hook).

## Not covered (the recording does not reach / not verified)
- Anything the recording does not show: later outposts, bosses, other weapons, title and end screens, a pause (none seen). The hide hooks at 0xCC3D (dead object), 0xC204, 0xC626 and 0xD8D1 are only unit-tested if the recording does not reach them (the verify line lists the sites the recording did not reach).
- Hardware: not played. Pace limiter for the 0.7 % two-frame iterations: not built.
- Figures that spill over the right edge (the original wraps the third byte onto the next row's first cell: x above 240): not reproduced and not seen.
- Sprite order against the HUD strip (y 184-191): no clip window; no figure was seen there.
