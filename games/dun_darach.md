# dun_darach (48K, Dun Darach, Gargoyle Games isometric-style arcade adventure)

## Next session
Stage: B1 hooks and a booting build (bulk), B2 next. Inputs: dun_darach.z80 md5 970d6a54, dun_darach.rzx md5 ac0bb878. Start with: stage B2: the full-recording verify and the look; first the B1 risks below (no sprite hide for menus/other screens, interrupts off inside hooks).

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler), IM 1, DI, SP 0x5E1D, border 0; BASIC loader state (CLEAR 26887, USR 26888); plain .nex boot simulated OK, but no proven-safe tail location (converter default used).

## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 97% of frames). GATE: OK - every CALL site to the top plot routines in code that ran was reached (15001 frames, person's recording).
- Machine-played calls: 0 (person-played recording; no open calls, survey/open_calls.json has no sites)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x5E40-0x693F composed by 0x7CD4, 0x9FE6, 0x8121 and block-copied to screen by 0x7908 (99% of pixel bytes); attribute copier 0xA64B; 0x9BCE draws status panel parts; interrupts 14570 accepted in 15001 frames; clash CLEAR (2.5% of frames).
- inferred: figures are composed into the back buffer, so sprite conversion must hook the composer, not the screen copier.
- unknown: figure types and counts, colour source, pacing structure, behaviour in unvisited areas beyond frame 15000; IF1 hardware warning meaning.

## Patch plan (STANDARD 4-5)
- Routine 0x9F16: figure plotter. Evidence: 0x9FCD LD (HL),A
- Routine 0xA992: figure plotter. Evidence: 0xAB03 LD (HL),A
- Routine 0x9FE6: back buffer writer. Evidence: 0x9FFD LDI
- Routine 0xAC2D: back buffer writer. Evidence: 0xAC1F LDIR
- Routine 0x7CD4: back buffer writer. Evidence: 0x7D40 LDIR
- Routine 0x969A: back buffer writer. Evidence: 0x96A6 LD (HL),A
- Routine 0x7908: screen copier. Evidence: 0x790D LDI
- Routine 0x795E: screen copier. Evidence: 0x7989 LDIR
- Routine 0x9BCE: other. Evidence: 0x9C04 LD (DE),A
- Roles: the play window is a back buffer at 0x5E40-0x6907 with a 34-byte line stride (an attribute row at 0x5E24-0x5E45 above it); the main loop 0x79D7-0x7A46 waits until 5 frames have passed (0x7A2A FRAMES, 0x7A31 CP 5: about 10 game cycles a second), then 0x795E copies the buffer to the screen (0x7908: 32 LDI per line into 0x4800 and rows 0x40C0/0x40E0, y 48-127; 0x7989 LDIR copies the attribute row to 0x58E0), then 0x9FE6 erases the hero (0x9FFD LDI: 4 bytes x 56 lines from the save area 0x5B00 back to 0x60DB) and 0xAC2D erases the other figures (walks the save-under list 0x7A48, 0xAC1F LDIR per line), then 0x8121 runs the game. Scenery: 0x7CD4 scrolls the whole buffer 4 pixels per step with RLD/RRD (0x7D14, 0x7D79; 1770 calls in 15000 frames) and 0x969A and its family (0x96A6, 0x9210 XOR, 0x94A2, 0x9831/0x9865 XOR) draw the new edge column; scenery stays in the buffer between cycles. Figures: 0x9F16 is the hero (Cuchulainn): fixed window position 0x60DB, saves the 4x56 bytes under it to 0x5B00 (0x9F3B LDI), then draws mask-then-graphic (0x9FC8 LD A,(DE); 0x9FC9 AND (HL); 0x9FCA OR (IX+0); 0x9FCD LD (HL),A), frame from (0xB131) through 0xACDD, mask frame from the table at 0x9EFD, mirrored by 0x9955 when facing the other way; one call per game cycle (2844 in 15000 frames). 0xA992 is the shared plotter for the other figures, IX = a figure record (x 0xIX+5..8, row IX+9, frames IX+11/IX+12), 4-pixel (nibble) positions, clipped at the window edges: with A=0 (caller 0xA7E4 inside the figure list walk 0xA64B over 0xB135) it records the bytes under the figure in the list at 0x7A48 (0xAAB3 LDIR) and draws mask-then-graphic (0xAB03, or nibble-shifted 0xAB61/0xAB81): these are the people in the streets (193 calls in 15000 frames, 3 records 0xB9C0, 0xBA8D, 0xBAB6, at most 4 calls a frame); with A=1 (callers 0x8D9C, 0x8E11, 0x8EE7, records 0xBEE4-0xBF2F, 3072 calls, median 2184 T) it copies an unmasked graphic with no save-under (0xABAB LDIR, 0xABE2/0xABFD nibble stores) into the scenery, and 0x8DE5 paints the attribute row cell under it (AND 248, OR 2): these are street furniture that scrolls with the buffer (B1 confirms which objects they are). Depth: 0x9F23 draws the street figures (0xA64B) before the hero, or after the hero when bit 1 of (0xB160) is set (0x9FE3 JP 0xA64B): later on top. 0x9BCE draws the status panel parts (icons, inventory) through its own buffer 0xBB80 (stay ULA). The survey's "0x8121 writes 538496 bytes" are the JP chains from 0x8121 into these routines, not a plotter of its own.
- Chosen: none: knowledge.py lists 0 eligible cards (15 deferred, 5 excluded by mem.hook_page_slot_free false and exec.game_reads_r false); the design is a one-sprite-set-per-figure conversion of the two masked plotters (0x9F16 hero, 0xA992 mode 0 street figures) on a scrolling back buffer whose figures are erased by save-under every cycle (0x9FE6, 0xAC2D), which needs no card. Rejected: patch.xor-overlay-keep-ula (composition is AND mask then OR graphic: 0x9FC9 AND (HL), 0x9FCA OR (IX+0); not XOR); patch.pixel-ownership (figures are erased by save-under restore every cycle (0x9FFD LDI, 0xAC1F LDIR), nothing keeps figure pixels across cycles); patch.ink-rectangle-sprites (the masked figures write no attributes: 0x9F16 and 0xA992 mode 0 store only into the pixel buffer); patch.figure-glide, patch.display-atomic-switch, patch.pace-limiter (deferred on predicates nobody has settled; B1 may revisit with pace numbers).
- Blitter evaluation: not used because the default build keeps the game's own scroll (0x7D14 RLD: a 4-bit shift the DMA cannot do) and window copy (0x790D LDI rows, 34-byte source stride into the interleaved screen) and moves the figures to hardware sprites; the window copy is a per-row DDMA candidate on core 3.03.00 (plain zxnDMA per line otherwise) only if B2's pace falls below 0.90. The no-blitter path is the default build.
- Defaults for this game: 1 every figure a sprite, from every caller of the masked figure plotters: the hero (0x9F16, from 0x8114 and the JPs at 0x8351, 0x8585, 0x8681, 0x8692) and the street people (0xA992 with A=0 from 0xA7E4); the unmasked A=1 copies (0x8D9C, 0x8E11, 0x8EE7) are street furniture drawn into the scrolling scenery with no save-under, so they count as scenery under default 2; 2 the street scenery (0x7CD4 scroll, 0x969A columns), the A=1 street furniture, the status panel (0x9BCE), the score and text and the attribute row stay on the ULA; 3 depth follows the game's own rule: draw order within the cycle (street people before the hero, after him when (0xB160) bit 1 is set), later on top; 4 colour: the figures carry no colour of their own (they take the window's attributes), so the standing answer for no colour applies: what the original shows on screen; 5 sprites off while the title, menus, pause and message windows are up.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: no shots or explosions were seen in the first 15000 frames; any flash or teleport effect stays as the original (standing answer). The masks are separate frames (table 0x9EFD for the hero) and may be wider than the graphic, which would give a black edge; the standing answer is no outlines and see-through figures, so B1 draws only the graphic's set pixels.
- Risk: sprite and pattern budget: the hero is 32x56 pixels (2x4 sprites of 16x16) and the street people are of similar size, with many animation frames: patterns must be built at runtime per frame (sprite.patterns_built_at_runtime), B1 counts the worst scene. Gameplay may read the buffer back (readers 0x9900, 0x9D7F, 0x9DC1, 0x9E6A, 0x9EB5, 0xA347, 0xA3E8 in the scan): B1 checks lesson.figure-colour-cells-read-back-as-map before removing the figure stores. Place sprites by the displayed frame (copy at 0x795E happens before the erase, lesson.back-buffer-displayed-frame). The recording's snapshot header says 48K + Interface 1 (v2 header hardware byte 1, IF1 ROM not paged): the toolkit's "Unsupported hardware (IF1)" warning comes from that header, not from the game.
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
## B1 build (hooks, sites, verify)
- Sites: docs/sites/dun_darach.json (17, `"register": true`). Patched: hero store 0x9FCD and the plotter stores 0xAB03, 0xAB61, 0xAB81 -> NOP (flags: every one is set again before it is read); 0x9FDD LD A,(0xB160) -> JP e_hero; 0xA7E4 CALL 0xA992 -> CALL e_fig; 0x7A3D CALL 0x795E -> CALL e_commit.
- Figures: e_hero copies the hero graphic ((0xBB88), lines (0xBB8A), bytes (0xBB8B)) into a clean scratch buffer at 0x60DB (+1 when 2 bytes wide); e_fig runs the plotter (stores off), then the plotter's own bytes copied into the hook page (plotter_copy: its 6 jumps relocated, buffer base 0x5E69 and save list 0x7A48 moved to scratch) against the clean scratch buffer: exact pixels with nibble shifts and clipping, no decoder. Scratch rectangles -> 4-bit 16x16 patterns into one half of the pattern RAM; e_commit (after the window copy) shows them and flips the half.
- Colour: black (attr 0x28, black on cyan, in 99% of window cells over frames 500-4000): both classes 0x00.
- Buffer read-back (lesson.figure-colour-cells-read-back-as-map): replay with the four stores NOP and no hooks: game memory outside the buffer, screen and save areas identical to the original at every 250th frame to 4000 (probe, not kept): no gameplay reads the figure pixels.
- Verify (2000 frames): 63 street figures, 325 heroes, 324 commits, 170526 figure pixels, max 17 sprites, 0 dropped, IDENTICAL; units at 4 clocks incl. the record moved one nibble (shifted path); negatives 6 of 6. Tail 53 bytes at 0x5DD8 (converter).
- Not covered / risks: hooks run with interrupts off (a frame interrupt inside a hook is lost: FRAMES pacing at 0x7A2A; hooks run at 28 MHz); no hook hides sprites when the title, menus or other screens replace the window (not in the first 2000 frames); the no-hero path (0x9F2A JP Z) not reached; R not kept (CMP without R: the game reads no R); visiblecheck report not written yet (B2).

## Lessons
- [local: alternate registers equal by construction here] failed: negative control 'alternate AF not kept' was never caught (2 runs): the copy's last EX AF,AF' leaves the graphic's RLD value, not buffer data, so AF' matches the plotter's anyway; replaced by 'scratch not cleared'. Warning sign: trace what each EX AF,AF' leaves before choosing a control.
- [local: shared plotter with shifts and clipping] worked: the game's own plotter copied into the hook page and run against a clean scratch buffer gives the figure's exact pixels; the sites table pins the whole routine's bytes.
- [local: first 2000 frames take no shifted figure] process: unit cases from captured figure states with the record's x moved one nibble reach the plotter's shifted path (EXX, EX AF,AF', RRD/RLD) the recording's start never takes.
- [none: survey ran clean on first check] failed: none this stage.
- [none: nothing new beyond the template flow] worked: none this stage.
- [local: survey writer ranking named the scroller first] process: the largest back buffer writer 0x7CD4 is the 4-pixel RLD/RRD scroll of the whole buffer, not a figure composer; the figures are 0x9F16 (hero, fixed position) and 0xA992 (street people), each with a save-under erase (0x9FE6, 0xAC2D). Read the writers' code before naming a plotter.

## Friction
- reuse (B1): [backlog] the patched-machine helpers (_Ov, _OvP, _alt, _nm, _bind, _run) were copied from el_misterio_del_nilo; a shared hooklib helper for an alt-ROM + state-page verifier would save the copy.
- reuse: [none: nothing reused at stage 0]
- retries: [toolkit: RLD not seen as a memory write] check refused `Evidence: 0x7D14 RLD` (the scroll's real store, RLD writes (HL)) as "touches no memory"; cited 0x7D40 LDIR of the same routine instead (notes test, no attempt spent).
- environment: [local: release zip has no .git] the 1.2.0 zip checkout was replaced by a v1.3.0 clone with the A0 files copied across before A1 (bulk driver step).
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.count-moving-figures-not-plotter-records: 0xA992 also copies unmasked street furniture (A=1, 3072 calls) beside the street people (A=0, 193 calls); only the masked callers become sprites.
- lesson.back-buffer-displayed-frame: the copy 0x795E runs before the erase and redraw; sprites follow the displayed frame (B1).
- lesson.figure-colour-cells-read-back-as-map: noted as a B1 check (buffer readers listed in Risk).

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1: design from the code (hero 0x9F16, street figures 0xA992, scroll 0x7CD4, copier 0x7908), bulk mode; checkout upgraded from the 1.2.0 zip to a v1.3.0 clone.
- 2026-12-20 B1: sites, hooks, engine; both .nex boot; auto PASSED at 2000 frames (bulk).
