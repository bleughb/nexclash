# Mikie (48K, school-hall chase game, hero chased by bullies)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

## Next session
Stage: B1 hooks and build done (engine mikie: docs/sites/mikie.json registered, asm/mikie_hooks.asm, nexclash/mikie.py); B2 is next. Inputs: Mikie (1985)(Imagine).z80, recording mikie.rzx (12309 frames). Start with: the full-recording verify, then the B2 open items in the run's RESUME.md (hook cost about 4,300 T a plot, unhooked screen clears, depth by slot).

## Snapshot and start (0b)
48K; PC 50252 (0xC44C); IM 2, EI, I = 0x39; up to 14 bytes below the interrupted SP; border 0. Plain: Mikie (1985)(Imagine).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes (preview: Mikie, teachers and bullies moving through class room, locker room, hallways, canteen, gym and school yard). GATE: OK (every CALL site to the top plot routines was reached). Open calls: none. Machine-played calls: 0.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: several routines draw to the screen directly (no back buffer, no XOR): 0x76D5 main loop attribution, 0x7358, 0xAD40 unrolled screen copier (96 bytes a call), attribute writers 0xA3AE and 0xA369; IM 2 (I = 0x39, handler in RAM), 12282 interrupts in 12309 frames, pace frame-wait; clash CLEAR: 27.7% of frames repaint a cell over pixels of another ink (243 distinct cells).
- inferred: the figures are drawn by the direct plotters among the writers above; clash is real, so the colour work matters; not read with dis yet.
- unknown: which routine plots which figure; the survey warning 'IM 2 handler in ROM (0x0000)' is read from the snapshot vector and not yet checked; no clean dump to compare with the snapshot.

## Patch plan (STANDARD 4-5)
- Routine 0xAA92: figure plotter. Evidence: 0xA813 LD (HL),A
  (IX = object record: +1/+2 position, +5 frame index, +6/+7 graphic; sets R bit 7 as a flag at 0xAAAC LD R,A; loads SP with the graphic data at 0xABC0 LD SP,(0xAE8A); runs the unrolled column code 0xA809-0xAA52 through JP (IX)/JP (IY); exit 0xABCD)
- Routine 0xA809: figure plotter. Evidence: 0xA80D AND (HL)
  (the masked column code inside 0xAA92: mask from (DE), CPL, AND with the screen, OR the graphic popped into BC, OR the scenery copy at H XOR 0xC0, 0x8000-0x97FF)
- Routine 0xABED: figure plotter. Evidence: 0xAC30 LD (HL),A
  (the second plotter: AND-NOT erase 0xAC5E, then a 16-row OR draw through SP; callers 0xB623, 0xB68E, 0xB6C0)
- Routine 0xAD40: screen copier. Evidence: 0xAD4A LD (HL),A
  (the figure erase: restores a 3-byte-wide column from the scenery copy, D = H XOR 0xC0; caller 0xB28F)
- Routine 0xA369: attribute writer. Evidence: 0xA3A9 LD (HL),A
  (ink flasher for the cells listed at (0xFF8B): an effect, kept as the original)
- Routine 0xA3AE: attribute writer. Evidence: 0xA3DD LD (HL),C
  (ink cycler for a 1x2 or 2x2 cell block: an effect, kept as the original)
- Settled at A1: exec.game_reads_r true (0xA9BA LD A,R then 0xA9BC JP M: the column code tests R bit 7, set or cleared per figure at 0xAAAC/0xAABE LD R,A); render.composition.xor false (0xA80D AND (HL) / 0xA80E OR C: masked, no XOR store); render.target.back_buffer false (the plotter writes the screen; 0x8000-0x97FF is a clean scenery copy that 0xA810 OR (HL) and 0xAD49 LD A,(DE) read). Left for B1: screen.gameplay_reads_figure_pixels and render.paints_figure_attributes (scan of 0x4000-0x5AFF readers per figure).
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xA9BA LD A,R, 0xA9BC JP M; every hook keeps R and never runs LD R,A). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (render.composition.xor false); patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect (mem.hook_page_slot_free false); patch.hybrid-display-replacement (the plotter reads the screen, 0xA80D AND (HL), and the scenery copy; routine.display_only_effects not settled); patch.figure-glide and patch.inbetween-views (original pace this round). Own design: the plotters run unchanged (screen bytes identical to the original); a sprite per object is set at the end of each plot (0xABCD, after LD SP,(0xAE88), IX the object) from the silhouette the original plotter makes on an empty canvas (lesson exact-silhouette-from-plotter-run), and hidden at its erase (0xAD40 entry) and at every screen clear (lesson incremental-draw-engines).
- Hook sites: 0xABCD (plotter 0xAA92 exit, SP restored), 0xAC59 (plotter 0xABED exit, LD SP,(0xAE88)), 0xAD40 (erase entry), the screen clears found at B1. No hook inside 0xA809-0xAA52 (SP holds graphic data there; 0xA9EB-0xAA0A operands are rewritten by 0xAA2A-0xAA36, so no patch site there).
- Memory plan: hook stubs in 0x5B00-0x5FC4 (1221 bytes untouched in the recording; the stack reaches down to 0x5FC5); hook bodies in a Next bank paged in by the stub and paged back before return (no free 8K slot: mem.hook_page_slot_free false); 0x8000-0x97FF is game data (scenery copy) and stays.
- Blitter evaluation: not used because each sprite pattern is built by the CPU from the 1-bit graphic and mask (the blitter moves bytes, it does not expand packed ZX bitmaps), a few hundred bytes per plot (lesson blitter-tiny-copies-cpu); no DMA job, so no core 3.03.00 DDMA gate this round; no-blitter path is the only path.
- Default 1: met: every figure drawn by 0xAA92 (callers 0xB209, 0xB260, 0xB267, 0xB274, 0xB27E, 0xB299, 0xB2D7, 0xB2E8, 0xB311, 0xB324, 0xBC1B, 0xC151) and 0xABED (callers 0xB623, 0xB68E, 0xB6C0) becomes a sprite.
- Default 2: met: scenery, desks, HUD, score and text stay on the ULA (screen bytes unchanged).
- Default 3: met: depth follows the game's draw order (later plot in front), sprite number by plot order in the frame.
- Default 4: met: colour is what the original shows on the figure's cells at the plot (standing answer, colour differs / colour none).
- Default 5: met: sprites hidden at every screen clear and room change; menus and the high-score table hide them (sites at B1).
- Effects: the flashing and ink-cycling items (0xA369, 0xA3AE) stay as the original.
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Design changes
- silhouette: A1 planned the original plotter run on an empty canvas; B1 reads the box back as screen AND NOT the clean scenery copy (0x8000-0x97FF), because both plotters OR the scenery copy in again at every store, so the screen holds no figure-only pixels to copy and a second plotter run per plot would cost more than the hook budget. Warning sign: the plotter's OR (HL) with H XOR 0xC0 seen at A1. Cost: figure pixels lying on scenery pixels are not in the sprite (the screen still shows them).
- box: the second plotter's box is 3 bytes x 32 rows (16 zig-zag steps of two rows), not the 2 x 16 the survey suggested; the first verify showed it.
- stubs: 330 bytes at 0x5B00-0x5C49 (printer buffer and the unused BASIC area after it), proven untouched over the whole recording (scan, 1221 of 1221 bytes).

## Lessons
- [kb lesson.sp-as-data-pointer: the survey credits an SP-data plotter's stores to top] failed: the survey's screen-writer table and preview did not name the figure plotter 0xAA92: it loads SP with its graphic (0xABC0 LD SP,(0xAE8A)), so its 2.8 million stores (0xA813-0xA862) were counted under 'top (outside any CALL)'; reading the code from the top writers' addresses and the LD SP sites found it
- [local: Mikie keeps a per-figure flag in R bit 7, set at 0xAAAC and tested at 0xA9BA] worked: reading the LD A,R / LD R,A sites with dis showed R bit 7 is a per-figure switch inside the plotter, not an interrupt flag, so patch.preserve-r applies to every hook

- [kb lesson.exact-silhouette-from-plotter-run: a plotter that ORs a scenery copy back in] failed: the empty-canvas run gives the figure, but this plotter rebuilds each byte as (old AND NOT mask) OR graphic OR scenery copy, so a cheaper exact read-back exists: screen AND NOT scenery copy in the plot box; it loses only figure pixels over scenery pixels
- [local: the plot box comes from the plotter's own self-modified operand] worked: the column code's LD HL,nn operand (0xAA3D) holds the box's top-left screen byte after every plot, so the exit hook needs no coordinate maths
- [local: an IM 2 vector inside the 48K ROM's free block rules out the alt-ROM hook area] process: I = 0x39 reads the vector at 0x39FF, so the hooks page the stub bank into slot 0 with interrupts off and give the ROM back before EI
- [local: a site the quick window never reaches] worked: the second plotter first runs near frame 7,900; the verify seeks its first 4 calls in the whole recording, checks them and gives them to the unit and negative cases

## Friction
- reuse: [none: no earlier game in the kb has a scenery-copy OR plotter with SP data and a paged hook bank]
- retries: [none: no attempt lost; three in-attempt fixes (R delta 117 -> 109 from the verifier, the second box size, zero-pixel plots hidden)]
- environment: [tool tools/asm2profile.py] -D names substitute inside longer names: HW_SCREEN broke HW_SCREEN_SIZE; a local constant was used.
- hand-rolled: [tool nexclash.survey] Four probe scripts found the plot box and the silhouette rule: no tool gives the box written per plot call.
- scratch: [local: probe1-4.py outside the repo, findings kept in Design changes and Lessons]

## Technique use
- patch.preserve-r: used (B1: HLIB_R_IN/OUT in every stub, delta 109 measured by the verifier, CMP_R compares R at every hook)

## Lesson use
- lesson.incremental-draw-engines: used (A1: the plan sets a sprite at each plot and hides it at the erase 0xAD40 and the clears)
- lesson.exact-silhouette-from-plotter-run: corrected: a plotter that ORs a scenery copy back in reads back exactly as screen AND NOT scenery (B1, Design changes)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: plotters 0xAA92 and 0xABED read with dis, preserve-r chosen, own overlay design).
- 2026-12-21 stage B1 (hooks and build: both .nex boot OK, verify 2000 frames IDENTICAL, 5 of 5 negatives caught).
