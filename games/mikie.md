# Mikie (48K, school-hall chase game, hero chased by bullies)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.preserve-r`, `patch.restore-speed`, `patch.pace-limiter`

## Next session
Stage: B3 (optional; the owner's look) after B2 passed 2026-12-21, mark beta (engine mikie: docs/sites/mikie.json, asm/mikie_hooks.asm, nexclash/mikie.py). Inputs: Mikie (1985)(Imagine).z80, recording mikie.rzx (12308 frames). Pace 0.90 is held by a one-frame shift at the 100-frame HALT pause after a room change in the free run only (game flow: a random routine stirred in the wait loop); the divergence check's strict-window pace is 1.000.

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
- Blitter evaluation: CPU: about 1,200 pattern bytes a frame (2.4 plots a frame over the recording, 512 bytes a plot in blocks of 128 to the pattern port), each byte expanded by the CPU from packed 1-bit screen bytes; the blitter copies and fills bytes but does not expand bits, so it is below the crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 DDMA gate; the CPU path is the only path.
- Default 1: met: every figure drawn by 0xAA92 (callers 0xB209, 0xB260, 0xB267, 0xB274, 0xB27E, 0xB299, 0xB2D7, 0xB2E8, 0xB311, 0xB324, 0xBC1B, 0xC151) and 0xABED (callers 0xB623, 0xB68E, 0xB6C0) becomes a sprite.
- Default 2: met: scenery, desks, HUD, score and text stay on the ULA (screen bytes unchanged).
- Default 3: met: depth follows the plot order, as on the original screen: each shown figure takes the next sprite group above every other, so the later plot is in front (B2b; B1 used the record slot, which put 325 of 1,557 overlapping same-frame pairs in the wrong order). Occlusion by desks and scenery is kept: box cells the column code leaves undrawn (the depth table under the box, the same test) are sent see-through, and the slot key holds the 15 depth bytes so a changed depth table re-sends the patterns.
- Default 4: met: each sprite is solid inside the figure's outline (owner rule 2026-12-21, "default shouldn't be see through"): the build fills every graphic from outside, so pattern value 1 = ink on the graphic's pixels, 2 = paper inside the outline, 0 = see-through only outside it; the slot's palette gives the ink and the paper most of the figure's cells show at the plot (standing answer, colour differs / colour none).
- Figure outline: none (owner 2026-12-21: black figures on coloured paper already contrast). Owner's words: "why does the character need an outline here? they are black characters against a coloured background.........there is contrast". The 1-pixel paper outline (nexclash/figoutline.outline from the shape; Mikie draws no mask of its own) is the NXC option `Figure outlines`, off by default (mikie_outline.nex); patterns sit 2 pixels right of the graphic in both builds
- Default 5: met: sprites hidden at the room reveal 0x7642 and at the screen wipe 0x74F5 when it clears the pixel area (title, high-score and game-over screens, room changes: 3 pixel wipes and 25 attribute or scenery-copy wipes in the recording); a figure that leaves without its erase is hidden by the plot-time sweep (27 times); the whole-recording verify shows no sprite over a cleared screen and no slot shown 18 frames after its figure left.
- Effects: the flashing and ink-cycling items (0xA369, 0xA3AE) stay as the original.
- Visible colour: method: at every plot, each cell of the box holding a figure pixel: the top sprite pixel there or the ULA ink. Cells checked 82,011; cells still holding a figure colour 0; the original plot wrote 0 attribute bytes (both plotters write pixel bytes only).
- Pace start: 20-700:1
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0xAA92
- Pace: hooks at 28 MHz; B2b made the plot hook faster (b_plot 3,273 -> 2,927 T a pass at 28 MHz: a fast path for the visible test, the upload skipped when nothing changed, the colour vote skipped when all 15 cells share one attribute). B2c added the repay (card patch.pace-limiter, the game's own work repays the debt): the reveal and wipe hooks keep their time (video lines, plus 15 wipe bytes for the 3.5 MHz part) and the next wipe of 256 bytes or more runs that many bytes at 28 MHz; the game now reaches its 100-frame HALT pause after a room change in the same frame as the original (67,242 T into frame 771 against 69,500; before the repay 911 T into frame 772). Simulator pace still 0.90 (1095 against 987 passes of 0xAA92 in 1500 frames): Mikie's random generator (0x7621) is called from the frame-wait loop (0xA12B, about 17 calls a frame), so any hook time changes the random sequence from the first plot (frame 916) and the fixed key schedule meets a different game; the converted run loses a life at frame 1,446. Hook speed cannot remove this short of no hook time; the ratio is one game outcome, not a slowdown (pass rate equal until the lost life).
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Look moment 1: same classroom as the original; Mikie in the right-hand doorway and every seated pupil solid black on the yellow desks, desk fronts and chairs in front of the bodies, no outline (owner 2026-12-21), nothing left behind
- Look moment 2: same classroom; the build is out of step in game flow (Mikie entering at the left door, the original shows him beside the teacher's desk); every figure solid, pupils behind their desk fronts, nothing left behind where the original shows none
- Look moment 3: same classroom, the build's moment out of step (build frame 1841, the build has lost a life: 4 against 5); Mikie solid in the right doorway, pupils solid with desks in front, nothing left behind (the measured e judged on the build's own screen)
- Look moment 4: same classroom, out of step (build frame 2133, lives 4 against 5); Mikie solid beside the teacher's desk, the pupils solid, the front one in front, colours clear, nothing left behind
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## Design changes
- silhouette: A1 planned the original plotter run on an empty canvas; B1 reads the box back as screen AND NOT the clean scenery copy (0x8000-0x97FF), because both plotters OR the scenery copy in again at every store, so the screen holds no figure-only pixels to copy and a second plotter run per plot would cost more than the hook budget. Warning sign: the plotter's OR (HL) with H XOR 0xC0 seen at A1. Cost: figure pixels lying on scenery pixels are not in the sprite (the screen still shows them).
- box: the second plotter's box is 3 bytes x 32 rows (16 zig-zag steps of two rows), not the 2 x 16 the survey suggested; the first verify showed it.
- stubs: 330 bytes at 0x5B00-0x5C49 at B1, 413 bytes at 0x5B00-0x5C9C at B2 (printer buffer and the unused BASIC area after it; scratch.area 448 bytes), proven untouched over the whole recording (scan, 1221 of 1221 bytes).
- clears: B1 hooked only the room reveal; the B2 whole-recording verify found sprites lingering at the title, high-score and game-over screens and at room changes (the wipe 0x74E2 clears the pixels with LDIR at 0x74F5) and figures that vanish without the erase (records 0xAECB and 0xAED6, overwritten by screen text 0x7395/0x73AF). Warning sign: 3,753 slot-frames of sprites over pixels no longer the figure's. Now: a hook at 0x74F5 hides every sprite when HL is in the pixel area, and a sweep at each plot hides a slot not plotted for 16 ticks of 0xFFA1 (gaps measured: 9-12 ticks 976 times, 20 or more 91 times, those are figures gone).
- silhouette (B1 cost, kept): figure pixels lying on scenery pixels are not in the sprite; the screen still shows them in the cell's ink as the original does. Uncertain how much of a figure this drops on busy scenery; exact recovery needs the graphic decoded per frame or a second plotter run (over the hook budget). Accepted under the single-colour rule: the sprite stands out, the missing pixels show as the original.
- masks (B2b, brief and owner rule 2026-12-21, "default shouldn't be see through"): the B1 silhouette (screen AND NOT scenery, so figure pixels over scenery were lost and the sprite was see-through inside) is replaced by patterns made by the build from every graphic the plotters can use: ink on the graphic's pixels, paper inside its outline (the graphic filled from outside), see-through only outside. The paper pixels use the figure's paper colour.
- depth (B2b): by plot order, not by slot: each show takes the next sprite group above the others; groups packed down when the top is reached.
- overlay swap (B2b): the dump is in the title state; routine 0x6034 swaps 0x8D2 bytes between 0xC39B (title code in the dump) and 0x604B, and the graphics live there in the game. The build undoes the swap before making patterns; the hook compares each live graphic with the build's copy (pages 39+) once and shows no sprite for one that differs (the original's pixels still show). Warning sign: 669 figure differences in the first B2b verify.
- second mode (B2b): entry 0xAA55 rewrites the shift-table operand (0xAAD6), the IY chain and SRL at 0xAB42/0xAB52, so the same exit draws another window of the graphic (record 0xAECB); the hook reads the operand and shows no sprite in that mode (1,694 plots in the recording). Warning sign: 432 'a drawn cell lacks the figure' all on one record.
- repay (B2c, coordinator's design call): the room-change hooks (reveal, wipes) ran about 2,200 T with interrupts off before the game's 100-frame HALT pause and pushed it one frame late; their time is now repaid by running the first bytes of the next long wipe at 28 MHz (b_clear, V_DEBT); LD (HL),L moved from the stub tail into b_clear and the wipe's R delta is 110 + 2 per repaid byte. Warning sign: the converted game one frame behind from frame 873 (frame tick and RAM diff).
- slot key (B2b): the key also holds the 15 depth bytes under the box (stride 24), so a changed depth table re-sends the patterns. Warning sign: 25 'figure pixels differ' on record 0xAE9F.
- no sprite at the earlier look (B2b, brief step 5): the B1/B2 sprite was read back from the screen in the box taken from the column code's operand (0xAA3D) and coloured with the cells' ink, which was black in the look frames, so the sprites drew black on black and nothing showed; the verifier agreed because its model was built from the same read-back. Now patterns and model come from the graphic and its outline, ink and paper are the cells' majority, and the visible-colour check counts figure pixels.

## Lessons
- [kb lesson.sp-as-data-pointer: the survey credits an SP-data plotter's stores to top] failed: the survey's screen-writer table and preview did not name the figure plotter 0xAA92: it loads SP with its graphic (0xABC0 LD SP,(0xAE8A)), so its 2.8 million stores (0xA813-0xA862) were counted under 'top (outside any CALL)'; reading the code from the top writers' addresses and the LD SP sites found it
- [local: Mikie keeps a per-figure flag in R bit 7, set at 0xAAAC and tested at 0xA9BA] worked: reading the LD A,R / LD R,A sites with dis showed R bit 7 is a per-figure switch inside the plotter, not an interrupt flag, so patch.preserve-r applies to every hook

- [kb lesson.exact-silhouette-from-plotter-run: a plotter that ORs a scenery copy back in] failed: the empty-canvas run gives the figure, but this plotter rebuilds each byte as (old AND NOT mask) OR graphic OR scenery copy, so a cheaper exact read-back exists: screen AND NOT scenery copy in the plot box; it loses only figure pixels over scenery pixels
- [local: the plot box comes from the plotter's own self-modified operand] worked: the column code's LD HL,nn operand (0xAA3D) holds the box's top-left screen byte after every plot, so the exit hook needs no coordinate maths
- [local: an IM 2 vector inside the 48K ROM's free block rules out the alt-ROM hook area] process: I = 0x39 reads the vector at 0x39FF, so the hooks page the stub bank into slot 0 with interrupts off and give the ROM back before EI
- [local: a site the quick window never reaches] worked: the second plotter first runs near frame 7,900; the verify seeks its first 4 calls in the whole recording, checks them and gives them to the unit and negative cases

- [kb lesson.incremental-draw-engines: figures that leave without their erase] worked: a wipe hook plus a stale-slot sweep on the game's frame tick removed every lingering sprite in the whole-recording verify (3,753 slot-frames before, none past the sweep's 18 frames after)
- [local: Mikie's attract cycle ends only the screen on show at a key press] process: a key ends only the screen on show; the menu (row 0xF7, key 1 = keyboard) comes several screens later, so the pace start holds 1 for 680 frames (20-700) to pass every screen and the menu

- [kb lesson.overlay-swap-before-making-sprites: a title-state dump holds a swapped-out overlay] failed: patterns made from the dump as it is gave 669 figure differences in game; undoing the game's own swap (0x6034) in the build and comparing each live graphic once with the build's copy fixed every one
- [kb lesson.check-patch-sites-for-self-modification: a second plotter mode through rewritten operands] failed: one record's plots all lacked the figure because entry 0xAA55 rewrites the shift-table operand and two shift opcodes; reading the operand at the exit and showing no sprite in that mode fixed all 432
- [kb lesson.rng-stirred-in-wait-loop-breaks-fixed-key-pace: the frame-wait loop calls the random generator] failed: after the repay put the HALT pause back in the original's frame, pace stayed 0.90; per-frame counts of calls to 0x7621 showed the wait loop calls it about 17 times a frame, so hook time changes the random numbers from the first plot
- [kb lesson.interrupts-taken-is-a-pace: hook time before a HALT-count pause] failed: faster plot hooks left pace at 0.90; per-frame pass counts showed an equal plot rate until a lost life at frame 1,445, caused by about 2,200 T of wipe and reveal hook time pushing a 100-frame HALT pause past an interrupt (388 T margin); the fix owed is a repay at the pause, not more hook speed

## Friction
- reuse: [none: no earlier game in the kb has a scenery-copy OR plotter with SP data and a paged hook bank]
- retries: [none: no attempt lost; three in-attempt fixes at B1 (R delta 117 -> 109 from the verifier, the second box size, zero-pixel plots hidden); at B2 the stub outgrew scratch.area (widened to 448 bytes, still in the proven-untouched area)]
- environment: [tool tools/asm2profile.py] -D names substitute inside longer names: HW_SCREEN broke HW_SCREEN_SIZE; a local constant was used.
- hand-rolled: [tool nexclash.survey] Four probe scripts found the plot box and the silhouette rule: no tool gives the box written per plot call.
- scratch: [local: probe1-4.py outside the repo, findings kept in Design changes and Lessons]
- hand-rolled: [tool tools/runner.py] 15 tries before a pass: the dry run says only that the pass address never ran, not which screen the game sat on; a free-run trace of the title, menu and reveal addresses showed the menu needs key 1 several screens later.
- hand-rolled: [tool nexclash.pacerun] the pace report gives one ratio; six probe scripts (per-frame pass counts, PC at each frame end, RAM diff, T to the HALT pause) were needed to see that the deficit was a game-flow divergence, not a slower plot.
- environment: [tool tools/runner.py] the standing answers file changed under a running batch, so check stopped until `mode bulk` was recorded again.

## Technique use
- patch.preserve-r: used (B1: HLIB_R_IN/OUT in every stub, delta 109 measured by the verifier, CMP_R compares R at every hook)
- patch.pace-limiter: used (B2c: the reveal and wipe hooks' time repaid by running the next long wipe's first bytes at 28 MHz)

## Lesson use
- lesson.incremental-draw-engines: used (A1: the plan sets a sprite at each plot and hides it at the erase 0xAD40 and the clears)
- lesson.incremental-draw-engines: helped: B2 added a wipe hook and a stale-slot sweep for figures that leave without their erase (Design changes, clears)
- lesson.exact-silhouette-from-plotter-run: corrected: a plotter that ORs a scenery copy back in reads back exactly as screen AND NOT scenery (B1, Design changes)
- lesson.check-patch-sites-for-self-modification: helped: the second plotter mode found from one record's failures (B2b, Design changes, second mode)
- lesson.interrupts-taken-is-a-pace: corrected: every interrupt taken, pace still lost by a one-frame shift at a HALT-count pause (B2b, Pace)
- lesson.interrupts-taken-is-a-pace: helped: the frame shift at the HALT pause was repaid in the next wipe (B2c, Design changes, repay)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: plotters 0xAA92 and 0xABED read with dis, preserve-r chosen, own overlay design).
- 2026-12-21 stage B1 (hooks and build: both .nex boot OK, verify 2000 frames IDENTICAL, 5 of 5 negatives caught).
- 2026-12-21 stage B2 (wipe hook and sweep added; verify, 7 of 7 negatives, defaults met; pace 0.90; bulk look PARKED: no sprite seen at any moment, room sequence differs, pace below 0.95).
- 2026-12-21 stage B2b (unparked on "Unpark, speed it up"; solid masks from the graphics, depth by plot order, overlay swap, second mode, depth bytes in the key; whole-recording verify clean, negatives caught; pace 0.90 held: one-frame shift at the 100-frame pause, repay owed).
- 2026-12-21 stage B2c (merged origin/main; repay of the reveal/wipe hook time in the next wipe: the 100-frame pause back in the original's frame; pace 0.90 held by the random generator stirred in the wait loop; Speed revisit line; beta release).
