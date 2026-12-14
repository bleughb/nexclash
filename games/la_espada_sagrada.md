# la_espada_sagrada (48K, side-view jungle action game, back buffer with dirty-cell copier)

Techniques: `patch.ink-rectangle-sprites`, `optimise.pattern-cache`, `patch.tail-restore`

## Next session
Stage 2 analysis done (gate verdict HARD, not blocked; no attribute-shadow readback found). Builder starts at: hook site 0xD2D2 (CALL 0xD495 in the entity-list loop), tail in untouched 0x7B89-0x7CFF (375 B, never touched in 68,676 frames) via the tail-restore card (SP 0xFFFE), colours per record address, hide-points, then engine + record.
Facts proven on our own snapshot and recording (68,676 frames, 22.9 min, enters play, one level segment, ends on the "FASE 1 / QUIERES PASAR A LA SIGUIENTE FASE S-N" prompt):
- Identity: Topo Soft, Spanish ("PULSA DISPARO PARA COMENZAR", "RECUERDA LA CLAVE DE ACCESO PARA LA FASE 2 ES ATAHUALPA"), BASIC SAVE name "ESPADA S"; matches the listed title. Machine: 48K (z80 hardware mode 0, no 7FFD use seen in the handler).
- Multiload class level-overlay: the snapshot holds a tape prompt text ("PARA LA CINTA / ENCIENDE EL CASSETTE" at 0xFC89) for the next phase; nothing loaded after the snapshot in the recording (bytes 0xB000-0xFFFF differ from the snapshot by only about 100 bytes of variables throughout). Phase 2+ is not covered.
- Figures: ONE plotter, entry 0xD495 (54421), ONE caller 0xD2D2 (CALL 0xD495, return 0xD2D5, 43,755 calls) inside the entity-list loop 0xD2A5-0xD2FF. Lists at 0xAD68 (monsters, 6 records seen 0xAD69..0xADD7) and 0xAFD1.. (hero, record 0xAFD2 drawn 11,631 times), 22-byte records; second list 0xAE19..0xAEC9 (9 records: 9169/6312/4248/... calls) are the scenery-attached figures and shots. 0xD540 and 0xD640 are mid-routine (left/right facing masked loops inside 0xD495's body), not entries.
- Peak: 10 plots in one frame (histogram 1..10; 16,962 of 68,676 frames plot any); 16 distinct record addresses: far under 128 sprites. Slot follows the record address, not the call index.
- Attribute: the plotter paints the figure's attribute (record byte C: values 7, 70, 6, 3, 71, 67) into the attribute buffer 0x7310 by 0xD6C3 (39,284 calls); the copier 0xD3A2 copies it to 0x5800. No instruction outside the copier and the plotters reads 0x6190-0x76FF or 0x7310-0x78FF, and the only screen reader is the window save 0xD897 (message window): so this is NOT the attribute-shadow readback class.
- Play area attributes: many (bright white, green, yellow, red, cyan on black/blue paper), real colour clash; HUD attrs 67/69/66/114/5.
Open for the builder: figure image source pointer and the left/right/mirror flag in the record (0xD495..0xD540/0xD640 body reads them); one colour per record type (proposals: hero 0xAFD2 yellow, monsters 0xAD69..0xADD7 per record, 0xAE19.. group per record); hide points (HUD/message window 0xD8D0 shows the message screen with play area replaced: sprites off while 0xD8D0 runs); pace: copier 0xD3A2 median 138k T per call so it spans frames, hook cost must be measured; SP in the loop is set to the record (LD SP,HL at 0xD2BF) so the hook must switch to its own stack under DI and keep 10 record bytes; stack save var at 0xD2AF operand.

## Snapshot and start (0b)
48K, PC 0xD371 in RAM (game running, not a loader snapshot; the BASIC program 10-50 is only the leftover loader, USR targets 0x7B82, 0x7BD2, 0x7E2D, 0xE113, 0xE290). The snapshot reports IM 1 with DI, SP 0xFFFE, border 0; the game's own interrupt handler runs in IM 2 (I 0xFE, vector 0xFEFF, entry 0xFDFD). Plain game.nex FAILED: SP in the paged top 16K leaves no place for the start-up tail; needs --tail ADDR or the tail-restore card in an engine build.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixels redrawn through 99% of the 100 seconds, preview shows a player, animals, spears and plants over a scrolling jungle. GATE: OK (1/1 CALL sites reached for each of 0xD3A2, 0xD7B2, 0xD786). No desync WARNING. Exit met: yes. Recording is human-made.

## Observations (basis; scope: this recording)
- observed: back buffer of pixels at 0x6190 (28 bytes wide, 20 rows of cells) with an attribute buffer at 0x7310; the copier 0xD3A2 (called from the interrupt handler at 0xD231) copies dirty cells (flag map 0xD481, 20x28 flags, rebuilt from 0x5B00) to the screen with LDI runs and the attributes to 0x5800; it writes 97% of the pixel bytes.
- observed: writers of the buffer 0x6190-0x76FF: 0xD584 / 0xD594 (AND then OR with a mask, x26944 each, inside 0xD540), 0xD664 / 0xD674 (same pattern inside 0xD640, the mirrored variant), 0xD1B7-0xD1D3 (tile composer: tile numbers via table 0x7D00, tile graphics at 0x7E00, 8 rows per tile), 0xD4B7 / 0xD4BC and 0xD4DA.. (shift/expand into 0x7640 scratch, a pre-shifted figure image), 0xD5C3.., 0xD754.
- observed: HUD at the bottom is plotted by 0xD786 (9 calls) and 0xD7B2 (859 calls, 1440 bytes in total, x 144-231, y 160-183) straight to the screen; the play window is x 16-239, y 0-159.
- observed: pacing is a frame wait; 3481 interrupts accepted in 5001 frames; the copier costs a median 135888 T per call (max 213808), so it spans several frames.
- inferred: 0xD540 and 0xD640 draw figures (masked AND/OR into the buffer, left and right facing); 0xD1xx composes the scenery tiles; the figure-versus-scenery split follows from the AND/OR masking and is not yet checked by a plot preview.
- unknown: render.paints_figure_attributes, render.composition.xor, exec.game_reads_r, mem.hook_page_slot_free (survey left them unknown); who reads the buffer for collisions; callers of 0xD540 / 0xD640.

## Patch plan (STANDARD 4-5)
- Chosen: patch.scratch-redirect (render.target.back_buffer true; plot.call_target_redirectable and hook-page slot to probe in stage 2: both figure plotters share the 0x6190 address helper at 0xD683).
- Chosen: patch.attribute-shadow (attribute buffer 0x7310 is copied to 0x5800 per cell; whether figures paint attributes and who reads them are to probe in stage 2).
- Chosen: patch.pixel-ownership (scenery tiles and figures share the buffer bytes with AND/OR masks; other writers to figure bits to be classified in stage 2).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the plotters AND then OR with a mask, not XOR; render.composition.xor untested but the code shows AND/OR).
- Rejected: patch.display-atomic-switch, patch.work-in-timed-gaps, patch.pace-limiter (hook cost not yet known; revisit at stage 2).
- Blitter evaluation: not evaluated in this conversion (the notes record no blitter costing; hook cost is a CPU-side model) (docs/DDMA.md).

## Feasibility (3d, summary)
Pacing is a frame wait with the copier in the interrupt handler, so hook work added to the figure plotters competes with the copier's long time per call; no budget is measured yet. Stage 2 must first list callers of 0xD540 and 0xD640 and the figure source records, probe whether attributes are painted by figures, and read the interrupt-handler slots (only slots 0, 1, 4 untouched). Expected difficulty 3: unknown engine, one composer plus a dirty-cell copier, pacing unmeasured, but a single shared buffer helper.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the player, animals and enemies, spears and other moving objects drawn by 0xD540 / 0xD640 (the preview shows a hero, a lizard-like creature, birds or monkeys, arrows).
2. Scenery, HUD, score and text stay on the ULA: the tile scenery, the bottom panel (0xD786, 0xD7B2: life, items, water gauge).
3. Depth: the game's own rule: figures are masked into the buffer after the scenery, so they appear in front of the tiles; ask if anything should pass behind foliage.
4. Colours: the figure's own; figures take the colour of the attribute cell they stand in; ask whether the player and each creature type should have one fixed colour or a sheet.
5. Menus, pause and message windows over the play area: unknown, none seen in the recording.
Always ask: arrows and spears, items picked up, solid or see-through figures, outlines, big scenery pieces that overlap the player (trees, foliage), anything the hooks cannot convert.
Also: the recording is one human playthrough of the first screens; later levels, bosses and weapons are not reached; keyboard controls unknown.
Attach: preview.png, game.nex (plain build FAILED in the survey, needs the tail-restore route before it can be sent).

## Lessons
- [local: only this game's copier and buffer layout] process: The copier 0xD3A2 reads a dirty-cell map built from 0x5B00 and copies 28-byte rows from 0x6190, so one copy can span several frames.
- [kb lesson.count-moving-figures-not-plotter-records] failed: the stage-0 notes named 0xD540 and 0xD640 as the figure plotters and listed them without callers; both are addresses inside the body of one plotter (0xD495), found only by tracing the CALL return address at the plotter entry (all 43,755 calls return to 0xD2D5). Warning sign: the survey's writer addresses were quoted as routine entries. Cost: one wrong lead, about 6 tool calls.
- [kb lesson.count-moving-figures-not-plotter-records] worked: a rzx.trace hook on the entity-loop top (record address in HL) and on the call site gave per-record draw counts, plots per frame (peak 10) and attribute values in one 4-minute replay; it applies to any game whose figures come from a record list.
- [kb lesson.figure-colour-cells-read-back-as-map] worked: scan --writers over the pixel buffer, the attribute buffer and the dirty map listed every reader; all were the copier and the plotters, so the figure attribute paint can go (counter-case to the lesson; evidence added in the notes only).
- [kb lesson.survey-frames-are-where-it-stopped]  failed: the stage-0 notes said 5,001 frames; the recording is 68,676 frames, so earlier coverage statements ("later levels not reached") were drawn from the survey stop, not the recording. Disposition: batch note already in the brief (RZX_LENGTHS).
- [local: wrapper redirect mistake, tool usage line to add to the tool help]  failed: `tools/run_logged.py --log L -- CMD > out` left out empty because the redirect applied to the wrapper, not CMD; use the tool's log file or a plain background run. Cost: one lost 3-minute scan.
- [local: hook space and tail are specific to this snapshot] worked: 0x7B89-0x7CFF (375 B) and 0x7700-0x77FF are untouched in the whole recording and are the tail / hook candidates.
- [local: this game's call-site stack layout] failed: the stage-0 design said SP points into the entity record at the plot call; at 0xD2CE the game restores its own stack before the call, so the record address is not in SP. Found by reading the loop code 0xD2A5-0xD2FF before writing the hook. Cost: one wrong design line, caught before any code.
- [local: this game's text routines] failed: the stage-0 notes named 0xD8D0 as the message-window hide point; it is a character printer. The window and clear-screen work is done by 0xD8E5 (string) and 0xD885 (clear), called from 18 sites; their entries hold loop labels, so a 3-byte JP at the entry is impossible and each CALL site needs patching.
- [kb lesson.sprite-vs-pattern-limit] failed: the plan of one static 16x16 pattern per figure tile does not fit: 354 non-empty tiles over 150 images, 287 unique, against 128 hardware patterns (mirror dedupe does not help). Warning sign: the census was not run before choosing a static table. Disposition: the builder's tag lesson.static-pattern-table-limit does not exist; the real lesson is cited, and the fix is the shared pair cache (optimise.pattern-cache).
- [kb lesson.sprite-vs-pattern-limit] worked: measuring the working set before writing any cache: per commit at most 11 plots, 23 sprite tiles, 17 distinct tiles, 12 pairs; a 64-pair LRU that never evicts the current or previous commit's slots misses 387 times in 68,676 frames (at most 4 per commit, 0 failures). So the shared hlib_pcache fits with no new design.
- [local: the truth harness is only as good as its own comparison] failed: the first verify run reported 800 missing silhouette pixels on a plain image; the fault was my own truth code (bit test inverted for the 0xFF-buffer run), not the hooks. Found by running the plotter on the snapshot and on the live state and comparing the two sets; one lost full-pipeline run of about 3 minutes.
- [local: three images change while the game runs] failed: the static tile tables assumed image bytes fixed since the snapshot; hashing the image bytes at every plot call found 3 of 150 images (0xACA3, 0xB571, 0xBA3E; 382 of 43,755 plots) whose bytes change (generated or unpacked). They are left to the game's own plotter and listed as not covered. Warning sign: no check of image bytes over the recording before building tables.
- [local: hash image bytes at the plot call over the recording] worked: a 30-line before(pc) hook hashing C*B*2+C*8 bytes at the image pointer per plot found the dynamic images in one 5-minute replay; reusable for any game that builds tile tables from the snapshot.
- [local: the plotter's dirty map is plotter output] process: the plotter also writes a dirty-cell map (0x5B00-0x6190) and self-modified operands in its own code (0xD4E0-0xD670); the event comparison excludes them for a noted plot because the figure never reaches the buffer; the writer/reader scan of the buffer was run to confirm no other code reads them.
- [local: a negative control the recording cannot reach] failed: the first full run missed the control "cache may evict a pair shown this commit" because the recording never fills all 64 pair slots; units alone did not exercise it. Fixed with a unit case that marks every slot as used and shows sprites, then checks no upload lands in a shown slot (the correct hook passes, the broken one is caught). Cost: one 25-minute full run.
- [local: this game's pipeline output differs from its engine build in 19 bytes] worked: the pipeline's .nex MD5s differ from the engine's own build output in exactly 19 bytes: the pipeline post-processes each .nex so it starts with DivMMC automap off (header entry byte 15 0xC0 -> 0xDE, and 19 bytes of DI / NextReg 0x0A bit 4 off / JP at file offset 57344, 0xDE00 of the entry bank); the engine build does not. Found by building both ways and diffing. The record MD5s are the pipeline's (game.nex 26f7e839..., game_sprites.nex dd52fbef...); repeated builds of either path are byte-identical (two plain builds, runs 2 and 3, different output names), no path or timestamp in the files.
- [local: replay time over two minutes] process: every full replay of 68,676 frames is minutes long; probes and the verify run in the background with a log and an until-loop wait.
- [local: truth-by-simulation method for sprite images] worked: running the original plotter in the simulator on an all-zero and an all-0xFF buffer gives each key's exact ink and silhouette pixels; all 322 keys equal the canonical flag-0 shift-0 image translated by 4*x and mirrored about its cell box, so sprite X-mirror and a pixel offset replace per-key patterns.

## Design changes
- Plotter-SP design line corrected: the stage-0 design said SP points into the entity record at the plot call; at 0xD2CE the game restores its own stack before the call, so the hook runs on the game's own stack and needs no stack switch.
- The hide sites are the 13 CALL sites of 0xD885 and 0xD8E5 in 0xCExx-0xCFxx; the 5 sites of the same routines at 0xFCB4-0xFCD6 belong to the tape prompt (0xFC89) and are left unpatched, as the brief says; sprites are already hidden by the earlier window and no update runs before the prompt.
- The sprite colour is the record's attribute ink (bright when attr bit 6); attr 0 or black ink (the monsters group) becomes bright cyan so it shows on black paper. This is a colour choice for the PR.
- The static pattern table was replaced by the shared pair cache (see the lessons); three self-changing images were dropped from the tables.
- ROM area 0x0000-0x3FFF: the scan over the whole recording found it never read or written, so the hook page maps over slot 1 and slot 0 is mapped to data pages only during uploads.

## Not covered
- Visible colour cells: the hooks skip the plotter, including its attribute paint at 0xD6C3, for every noted figure (43,373 events in the verify; the sprite colour is compared with the game's attribute ink), and the scan of 0x6190-0x7B88 over 68,677 frames lists the writers of the attribute buffer. NOT checked: a comparison of the final screen attribute cells between the original and the build, and which non-figure writers (tile composer) set colours under figures.
- Phase 2 onwards (level-overlay multiload): not attempted. The tape prompt (0xFC89) and the between-level screens are left alone.
- Images not seen in the recording (later levels, bosses) run the game's own plotter on the ULA; so do three images whose bytes change (0xACA3, 0xB571, 0xBA3E) and any figure beyond 16 per frame or 28 tiles.
- Pace is modelled from the simulator's T counts of the hooks versus the plots they replace, not measured on hardware.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [local: two attempts lost, cause verifier-mistake (my truth bit test inverted; a negative control the recording cannot reach) and one full-run record md5 lag] each fixed within the stage
- environment: [none: no environment lesson]
- hand-rolled: [local: tile derivation by the game's own plotter is engine code and specific to this plotter] the image-byte hash probe and the cache simulation stay in private scratch
- scratch: [local: probes stay private, covered by existing tools] census and trace probes kept only in the private scratch folder; both are small rzx.trace / rzx.scan loops already covered by tools/probes/attr_census.py and rzx_census.py

## Technique use
- patch.ink-rectangle-sprites: used: every plotter-called figure as sprite tiles of its image, the game's attribute ink the palette offset, plot and attribute paint skipped
- patch.tail-restore: used: card read; explicit tail at 0x7B89 (SP 0xFFFE) boots in the build check
- optimise.pattern-cache: used: card read first (docs/techniques/optimise.pattern-cache.md); the shared asm/lib/hlib_pcache.asm used as in jack_the_nipper_2: 64 pair slots, key = 1 | pair<<8, never evict the current or previous commit's slots

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-13 stage 2 (analysis, gate HARD): about 0.6 h, about 40 tool calls.
- 2026-12-13 stage 2 (analysis gate HARD): about 0.6 h, about 40 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (analysis gate HARD): about 0.6 h, about 40 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (analysis gate HARD): about 0.6 h, about 40 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (finisher: engine, hooks, pair cache, record, full verify 68677 frames identical): about 5 h, about 150 tool calls, 2 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (finisher: engine, hooks, pair cache, record, full verify 68677 frames identical): about 5 h, about 150 tool calls, 2 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
