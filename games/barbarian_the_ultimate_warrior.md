# barbarian_the_ultimate_warrior (48K, two-fighter sword-fighting game with back-buffer scenery)

Techniques: `patch.scratch-redirect`, `patch.restore-speed`, `patch.tail-restore`, `detect.gameplay-screen-readers`

## Next session
Stage: 2 built (hooks, engine, record; full verify result in the PR and the record). Owner's design answer 2026-12-10 = defaults (below). Inputs: game.z80 (sha256 ab0a54f1be5f), rec.rzx (28,340 frames, whole recording surveyed, no autosaves).
Start with: write asm/barbarian_the_ultimate_warrior_hooks.asm + nexclash/barbarian_the_ultimate_warrior.py to the "Stage 2 design" below (plotter wrapper with two scratch planes in a Next page at slot 1, commit at the copier entry), registry row + detector at the end of the tables, then the quick verify, the record, the one full verify.
Open: everything of the build; not covered list is in "Not covered".

## Snapshot and start (0b)
48K snapshot, PC 0x84BB in RAM (game, not a loader). IM 2, DI, I 0xBF, vector 0xBFFF -> 0xF0F0 -> handler 0x95D9. SP 0xFFFA, border 0. Plain game.nex: FAILED, SP in the paged top 16K, no automatic place for the tail; needs --tail ADDR (or the tail-restore card). The printer buffer 0x5B00-0x5BFF is read by the game (253 bytes), so it is not free.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixels redrawn in 99% of the 100 s analysed, and the preview shows two large fighters (player and opponent) on multicoloured arena scenery; recording is human-played (not machine-made). GATE: CHECK, 4 unreached CALL sites: 0x8C69, 0x8C81, 0x8CBE call 0x8CA1 (a text/score character printer: note only) and 0x8A3D calls 0x98CF (draws 0 pixel bytes in the survey, not a figure plotter as far as seen; to verify in stage 2). No desync WARNING. Exit met: yes (only non-figure sites unreached, no desync).

## Observations (basis; scope: this recording)
- observed: back-buffer model. Copier 0x9581 (called from main loop 0x8A03 after EI/HALT) copies the buffer at about 0x5E82 to the screen with SP-table LDI blocks, 49% of pixel bytes, 1113 calls, about 39.7k T each.
- observed: pixels are composed into the buffer (0x5C00-0x7FFF writers: 0x9076/0x907C x58006 masked AND/OR byte writer; 0x9616-0x9624 and 0x9624-0x964C block writers; 0x903D, 0x90D9 and 0x915E) and the 0x8CA1 character printer (0x8CB3) writes the HUD directly to the screen top rows.
- observed: 0x979C copies 28-byte rows (attribute or row data) at x16-239; attribute area 0x5800-0x5AFF written by 0x96EC, 0x966F, 0x977D, 0x8A85 and others, so attributes are painted by game code per row.
- observed: pace: main loop does EI; HALT before the copier (frame-wait); ISR counts to 9 at 0xB9A8 (music/timer); 1261 interrupts in 5001 frames.
- inferred: the masked byte writer at 0x9074-0x907C is the edge-clipping tail of the figure plotter; figures and scenery share the buffer, so figure pixels are overwritten into scenery bytes.
- unknown: callers and entry of the figure plotters, whether gameplay reads figure pixels (collision), R reads, hook page slot free, whether figures paint their own attributes.

## Patch plan (STANDARD 4-5)
- Chosen: patch.scratch-redirect (render.target.back_buffer true; plot.call_target_redirectable, mem.hook_page_slot_free to probe in stage 2).
- Chosen: patch.pixel-ownership (the plotters share bytes with scenery; other_writers_change_figure_bits to probe in stage 2).
- Chosen: patch.ink-rectangle-sprites (attributes painted per cell: render.paints_figure_attributes to probe in stage 2).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the 0x9074 writer is mask AND/OR, not XOR; XOR predicate still unknown, untested further).
- Rejected: patch.attribute-shadow (deferred; attributes not tracked, tested only by survey, untested).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing is frame-locked (HALT in the main loop); the copier costs about 39.7k T per frame, so added work must fit around it. Measured: copier, ISR, writers. Not measured: figure plotter cost, caller structure, collision reads. Stage 2 must probe first: figure plotter entries and callers, hook slot, R reads. Difficulty 3: unknown engine with one composer/copier and several masked plotters, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the two fighters (player and opponent), plus any extra characters, weapons and the severed head or items the preview shows at frames 625-5000.
2. Scenery, HUD, score and text stay on the ULA: arena walls and floor, title banner, the score and energy panel at the top, health and lives icons.
3. Depth: the game's own rule: fighters in front of the arena, no exception known.
4. Colours: the figure's own; the figures have no colour of their own (they take the cell ink): ask one colour, one per fighter, or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: none known; unknown until a pause or messages are recorded.
Always ask: do you want death and blood effects or flying parts converted; solid or see-through figures; outlines; the stone-wall and background arena variants.
Also: recording gaps: only some arenas reached (preview shows several), no weapon variants, no sorcerer scene, no bonus screens; keyboard controls unknown.
Attach: preview.png, game.nex (plain, hardware test; the plain build failed, so a tailed build is needed first).

## Lessons
- [local: stage-1 design drafted from this game only] Fighter figures are masked-composited into the same back buffer as scenery, so the question hinges on pixel ownership.
- [local: one plotter, three callers, buffer restored from a clean scenery page each frame] two plot runs onto 0x00 and 0xFF planes give ink and opacity without any per-pixel owner tracking.
- [none: no finding beyond the survey tables for the 0x8CA1 text printer being reached from three unseen sites]

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.scratch-redirect: no help: chosen from the survey, not exercised before stage 2
- patch.pixel-ownership: no help: chosen from the survey, not exercised before stage 2
- patch.ink-rectangle-sprites: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-12 stage 2 (analysis from whole-recording survey, sites table, design; build not started (context budget)): usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (build, record, full verify stamped): about 3 h, about 150 tool calls, 4 retries (verifier-mistake).

## Stage 2 analysis (whole-recording survey, 28,340 frames, plus targeted disassembly)
- observed: frame loop 0x8A00: EI/HALT, copier 0x9581 (shows the PREVIOUS frame's buffer), logic, then at 0x89F1: restore 0x9608 (clean scenery -> buffer 0x5E02, 94 rows x 28 bytes, rows 32 apart), 0x9A36 (draws fighters through 0x91F5 for the records at 0xB559 and 0xB562, then the third actor at 0xB56B), 0x93E2 (object table at 0xB70F), 0x98CF and 0x9C6B (HUD and effects), back to the HALT.
- observed: ONE piece plotter, entry 0x8FB5 (DE = graphics bytes, HL = buffer address). Callers: CALL at 0x91E2 (every piece of an actor: 4 block rows x 3 pieces from 0x91D0), JP at 0x946B (object piece through 0x944C, also reached from 0x93EE/0x93F1 and 0x9512) and JP at 0x9480 (the floor/shadow piece at H=0x65 from 0x946E). The plotter has several RET exits (0x8FDB, 0x9012, 0x90E8, 0x910C, 0x9116, 0x9126, 0x9136); it uses the three scratch bytes 0xB995-0xB997 (written before read inside it).
- observed: pixel model: raw bytes with bit 7 clear replace the buffer byte (opaque paper); bytes 0xFF are transparent; bytes with leading 1-bits are edge-masked (AND mask / OR data); the 0x90AE variant reads the buffer's 3 bytes first. So a plot onto an all-0x00 plane gives the figure's ink, onto an all-0xFF plane gives ink plus the transparent bits: opaque = ink OR NOT transparent.
- observed: figures never write attributes: attribute writers are scenery rows (0x96E1/0x9701 clears, 0x9665/0x967D fade steps used at room changes, 0x8A7F one cell). So the clash is the figure's ink taking the scenery cell colours; removal = sprites for the ink, ULA shows scenery only.
- observed: no gameplay read of buffer pixels: buffer readers are the plotter (masked edges), the copier 0x9581 and 0x979E; hit tests (0x99A1) work on animation-frame tables, not pixels. Not proved for every code path: the verify checks buffer readers on the recording.
- observed: ROM: the game executes the ROM keyboard scan (0x028E-0x02B2) and reads 0x0000 and 0x0608; 0x2000-0x3FFF (slot 1) is never touched, so a Next page there is free for scratch planes. Free hook RAM below 0xC000 is only small spans (0x87A4-0x89BA, 0x856E-0x876F, 0x8D4F-0x8E7F): not enough for planes.
- observed: the ISR (0x95D9 via 0xF0F0, IM 2) never touches slots 0-3; the game DI around its work, the HALT is the frame wait.

## Stage 2 design (decided, not built)
- patch.scratch-redirect with two planes: the plotter hook at 0x8FB5 (JP, 4 bytes displaced: LD A,(DE) / INC E / BIT 7,A, replayed by the hook, then JP 0x8FB9) pops the caller's return address, maps scratch page P at slot 1 (0x2000-0x3FFF), runs the original plot twice on shifted addresses (H - 0x3C: plane 0 pre-filled 0x00, plane 1 pre-filled 0xFF; the two planes are 0xC00 apart so both fit 8K), restores H and returns through a trampoline to the caller. The live buffer therefore holds scenery only and the ULA shows scenery with no figure pixels (clash gone); figure paper (opaque non-ink pixels) is cleared on the ULA at commit by AND with plane 1 AND NOT plane 0.
- Commit at the copier entry 0x9581 (after the buffer is final, before the copy): tile plane 0 into 16 x 16 sprites (4-bit, one colour per figure type), clear the planes, hide unused sprites; the displaced first instruction of the copier is replayed. Interrupts stay as the game has them (DI in the loop); speed 28 MHz inside hooks, caller's speed restored.
- Colour per figure type (owner default 4; listed in the PR): to be chosen from the arena palette once the build runs; one sprite colour per actor record (player, opponent, third actor, objects).
- Menus/pause: sprites off while the game is in them; the recording shows none (not covered).
- Verify plan: at every plotter call compare registers (H mapped back) and memory (buffer excluded, 0xB995-0xB997 excluded as dead temp, scratch planes compared with a pure-Python model of the three plot modes); the sprite layer at each commit against the model of the original frame (original buffer minus ink = ULA; sprites = ink); negative controls: no map-back of H, no plane 1 clear, sprite colour wrong.

## Not covered (this recording)
Later arenas and bosses, the sorcerer, menus, pause and bonus screens, and any object type the recording does not draw: the plotter hook is generic, but only what the 28,340 frames show is verified.

## Stage 2 build (2026-12-12)
- built: asm/barbarian_the_ultimate_warrior_hooks.asm + nexclash/barbarian_the_ultimate_warrior.py, record docs/records/barbarian_the_ultimate_warrior.json. Design as decided, with one refinement: the scratch planes live in a permanent slot-1 page (as Jack the Nipper's), not a page mapped in the hook, so the hook CALLs the game's own plotter body twice (H - 0x3E for plane 0, H - 0x32 for plane 1) with the full register frame restored between runs, and no trampoline is needed. Start-up tail at the printer buffer, bytes put back from the page.
- built: owner map (84 tiles): the plot hook writes the figure type (from the return address 0x91E5 and the record IY: player, opponent, third actor, else objects) into the tiles the piece reaches; the copier hook gives each sprite the palette bank of its tile's owner. Colours (RGB332, one a figure type): player bright yellow 0xFC, opponent magenta 0xE3, third actor bright cyan 0x1F, objects white 0xFF. Chosen from the arena palette to stay apart from it; not yet checked on the real hardware.
- decision: R. The game reads R once (0x8BD9, AND 0x1F, a random source). The hooks do not preserve R: the plotter's M1 count depends on the data and the value is only a random number. The verify compares registers without R (hooklib.CMP) and replays with the recorded values; natural gameplay is the evidence, as for the other games with a random-only R.
- decision: registers at the plotter's return. A, F and one more register can differ from the original (they depend on the memory the plotter reads last). The verify runs the original on from the return point in lockstep with and without the differing registers and requires every register and memory to agree again with the same path (proved dead at the caller), on a sample of every call site.
- observed: copier row table words for buffer rows 84-92 are not real screen rows in the snapshot (the table holds other data there); the figures in the recording never reach below row 83, the unit cases keep to rows 4-83.
- measured (verify): hook time per frame about 103k T at 28 MHz (about 12.9k T at 3.5 MHz) a frame over the whole recording, worst frame about 469k T at 28 MHz (about 59k T at 3.5 MHz) against a 69,888 T frame; the frame is HALT-locked so the loss is the slack of the frame.
- known: effects and the HUD drawn after the figures (0x98CF, 0x9C6B) land on the ULA under the sprites (depth differs from the original where they overlap a figure); the sprite patterns are not double-buffered.

## Dependency investigation
No gameplay reads figure pixels: the buffer's readers are the plotter's edge/AND modes, the copier and one row copier. R is read once as a random number. Recording: 28,340 frames, one human-played fight sequence.

## Pacing measurement
Frame-locked (EI/HALT before the copier); the verify measures the hooks' extra time per frame (whole recording: about 103k T at 28 MHz mean a frame, worst frame about 469k T).

## Verify result
Full recording, 28,340 frames: 67,377 plots (14,335 checked in full), 6,568 copier calls, 5,998,399 sprite pixels compared, IDENTICAL; 24 copier and 96 plot unit cases; 15 of 15 negative controls caught; the ULA plus the ink equals the original buffer in all 16.4 M compared bytes.
