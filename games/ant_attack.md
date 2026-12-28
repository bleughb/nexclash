# ant_attack (48K, isometric 3D rescue game, back-buffered)

Techniques: none (no card applied as a recipe; the game's own engine, R kept as patch.preserve-r says, pace repaid in the copier)

## Next session
Stage: B2 (bulk, standing answers): pace debt repaid by the game's copier, R kept, sprites off at BASIC returns; 2026-12-27 fixed figure colours, 4-neighbour outline, paint data. Inputs: ant_attack.z80 (md5 051e5104), ant_attack.rzx (md5 f7b4e383, 46487 frames, whole recording censused at A1). Start with: B3 (the owner's look owed).

- Controls: the game's own keys, read from the code (no person confirmed them): C and V act on the figure (0x8063), SYMBOL SHIFT and M turn (0x807B), S D F G throw a grenade (0x8D0E), 0 P ENTER SPACE choose one of 4 views (0x8400), 1 gives up (0x8009); no Kempston port read was found.
- Joystick: none: the game reads more keys of its own than a joystick has (turns, throws, views) and no joystick port; a `keys:` mapping waits for a test on a real Next.

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler, a BASIC loader is running; game starts at USR 0x8090/0x8000), IM 1 DI I=0x3F, SP 0x7FF3, border 5. Plain-.nex boot line: ant_attack.nex tail at 0x5B00, simulated boot OK. WARNING: loader snapshot; the recording reaches the live game.

## Suitability and coverage (stage 0)
moving figures yes (likely: pixel memory redrawn through 83% of frames). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls (open_calls.json: no sites); no Machine-played calls line printed.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x8100 block-copies back buffer 0xA180-0xAFFF to the screen (97% of pixel bytes, one CALL site 0x84A0); buffer composed by 0x8300, 0x8500, 0x80A0; 0x8B00 and 0x87D0 write attributes; 1633 interrupts accepted in 15001 frames; clash 1.8% of frames; plain conversion boots OK.
- observed (A1, whole recording, 46488 frames): 4236 compose passes (0x8500 then the copy 0x8100, one pass about every 11 frames); 14564 calls of 0x80A0, all from 0x8532 (frames 482 to 44497), at most 8 a pass and 8 a frame; 48 graphics (64 bytes each: 16 rows of mask, data, mask, data). The back buffer is written in the pass only by 0x80A0 (0x80C1, 0x80C8) and the cube drawers 0x8203 / 0x8703; outside the pass only by the clear 0x8300. The screen is written by the copier 0x8115, the ROM printer (0x0BBC, 0x0E5C: score and messages), the attribute fills 0x8B05.. and 0x87DB.., and ROM attribute writes 0x0C08 / 0x0E82.
- observed (A1): walls hide figures. 5621 of 14564 figures (39%) have pixels inside their mask changed later in the same pass by the cube drawers (0x82xx, 0x87xx) or by a later figure; 1 figure wholly hidden; hidden pixels per figure: 0 for 8943, 1-15 for 1479, 16-63 for 2533, 64 or more for 1609.
- inferred: isometric 3D scene composed in a back buffer then copied whole; draw order is the map scan order (0x8517 CPIR over 0xB500-0xB6FF, height layer by layer, A = 1, 2, 4 .. 64), each figure drawn at its place in that scan (BC count from its record at 0xB450 via 0x8550), so every cube later in the scan is in front of it.
- unknown: hook page slot; the exact first frame of each graphic type (ants, boy, girl, grenade); whether any graphic is an effect (grenade burst).

## Patch plan (STANDARD 4-5)
- Routine 0x80A0: figure plotter. Evidence: 0x80C1 LD (DE),A
- Routine 0x8100: screen copier. Evidence: 0x8115 LDIR
- Routine 0x8300: rectangle filler. Evidence: 0x8315 LD (HL),C
- Routine 0x8203: back buffer writer. Evidence: 0x8209 LD (HL),A
- Routine 0x8703: back buffer writer. Evidence: 0x8709 LD (HL),A
- Routine 0x8B00: attribute writer. Evidence: 0x8B05 LD (HL),A
- Roles (census of every 0x80A0 call over the whole recording, 46488 frames, 4236 passes; lesson.every-path-to-the-plotter): one CALL site 0x8532 inside the scan loop 0x8500, 14564 calls, up to 8 figures a pass; the graphic is (IX+0) of the figure record (0x80A3, address formed at 0x80A8-0x80B4), the buffer place from the map cell in HL through 0x8130. 0x8203 / 0x8703 draw one isometric cube (fixed AND/OR constants, unrolled) at the cell in HL; the scan calls them through JP (IY) at 0x8528 (IY = 0x8203 or 0x8703 by the view bit 0xB422, 0x8570). 0x8300 clears a quarter of the buffer (called 4 times at 0x84A6-0x84AF). 0x8B00 fills the play-area attributes with one value (caller 0x8E6F), so every play-area cell has the same ink and paper at a moment; 0x87D0 paints the scanner box in the panel.
- Chosen: none: no card fits as written. patch.xor-overlay-keep-ula and patch.xor-shadow need XOR (render.composition.xor false: 0x80BD AND (HL) / 0x80BF OR (HL), a masked draw); patch.scratch-redirect and patch.hybrid-display-replacement would take the figures out of the buffer, but the buffer is what shows walls in front of figures; patch.pixel-ownership, patch.attribute-shadow and patch.ink-rectangle-sprites wait on predicates nobody settled (mem.hook_page_slot_free, design.no_figure_clash). B1 builds the overlay form: the game's own stores keep running, so the buffer and the screen stay the original's byte for byte, and a solid sprite sits over each figure's visible pixels. patch.preserve-r: first rejected (exec.game_reads_r false); applied at B2 because the divergence check compares R at every hook return.
- Blitter at B1: not used (sprites are placed after the game's own copy 0x8100); see Blitter evaluation.
- Defaults for this game: 1 every figure a sprite: every graphic drawn by 0x80A0 (the one caller 0x8532: ants, boy, girl), up to 8 a pass, solid inside the figure's mask (mask 0 bits: data plus the enclosed holes), with the paper-colour surround from the shape (figoutline); 2 scenery (the cubes 0x8203 / 0x8703), the buffer clear, the score and messages (ROM printer), the panel (0x87D0) stay on the ULA; 3 depth: the original's scan order, a later figure in front of an earlier one, and each figure clipped behind the walls: a sprite pixel shows only where no later cube or figure in the same pass covers it, from a per-figure clip mask (the figure's mask at its buffer place, less the silhouettes of the cubes the scan draws after it, from 0x8203 / 0x8703's own constants at their cells, cross-checked at the copy against the buffer bytes the figure wrote); a wholly hidden figure shows nothing; 4 colour: black as the game draws the figures (black on white play area), white details and a white outline, fixed; 5 sprites off in menus, pause and message screens: a sprite lives only for a figure of the last copied pass and is placed when that pass is copied (lesson.back-buffer-displayed-frame), all hidden when a screen other than play is drawn.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: any graphic of 0x80A0 that is an effect (a grenade burst, if B1 finds one among the 48 graphics) stays as the original on the ULA, no sprite (standing answer item a); the ROM-printed messages stay as the original.
- Figure outline: shape: the mask holds no surround, so the 1-pixel outline is made from the shape (up, down, left, right only) in the play area's white, clipped behind walls like the figure and only beside a pixel of it that shows; it is invisible on open ground and separates the black figure from the black-dotted walls; on by default, the shared `No figure outlines` NXC option clears the four kinds' outline bytes.
- Player colour: game ink 0, bright 0: the play area is black on white (attribute 0x38 at every frame sampled; the verify fails on any other under a figure); the boy and the girl (whichever is played) are black with white details, as drawn.
- Painting: the patterns are made at run time from the game's graphics; body 1, inside 2, outline 3; each kind (boy, girl, ant, other) has its own palette with entries 4-15 (12) free, and its own outline byte: a paint file's "figures" section changes them as data.
- See-through: no: the AND/OR mask makes each figure solid in the original; front hides back (standing answer item b), and walls drawn later hide the figure (owner 2026-12-20, "Yes, all four", answering the proposal that Ant Attack figures are clipped behind walls).
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Speed: interrupts on (IM 1), one compose pass about every 8-11 frames; the record hooks run at the caller's speed, the sprite work at 28 MHz; the added time is a pace debt repaid by running the game's own copier 0x8100 faster (B2). A smoother view (the addendum's renderer route) is a later option, never a default speed change.
- Risk (A1): the clip mask: a cube that writes a pixel to the same value the figure left cannot be seen in the buffer bytes, so B1 takes the cube silhouettes from the drawer constants and uses the buffer compare only as a cross-check; sprite and pattern budget (8 figures, 48 graphics, clipped patterns change per pass: B1 measures, optimise.pattern-cache).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9780 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1479, (8, -1): look there); h not judged: the gaps of 2 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 732 (build frame 726) at (113, 64)); 4 moments, pace 0.98 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 0.98 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Sites: docs/sites/ant_attack.json (13 sites, `"register": true`). Hooks (alt ROM image 1 at 0x386E, 3 bytes each): local.cube.jump 0x8528 (JP (IY) / NOP -> JP e_cube), local.plotter.call 0x8532 (CALL 0x80A0 -> CALL e_fig), local.copier.call 0x84C4 (CALL 0x8100 -> CALL e_copy). State: Next page 25 at slot 6 while a hook runs, pattern cache the cache pages 26-29 at slot 7 during the copy's work; the copy's work at 28 MHz, the caller's speed back (hlib latch); interrupts stay on (the ROM IM 1 handler touches neither slot nor the NextREG ports).
- Open calls: none (A0: no open calls), so no Disposition lines.
- Figures: up to 8 a pass in draw order, sprites 4i .. 4i+3 (2 x 2 of 16 x 16, 4-bit): forced pixels (mask 0 or data 1) solid, data 1 body (index 1), data 0 inside (index 2); 1-pixel outline up/down/left/right (index 3, byte v_outl a kind, `No figure outlines`); clipped by the silhouette of every cube recorded after the figure (16 rows x 2 bytes, both drawers force the same bits); an outline pixel stays only beside a figure pixel that shows (`trim`; a wholly hidden figure shows nothing); the verify cross-checks the clip against the buffer bytes. Palette offset = the figure's kind. Each graphic's unclipped patterns are built once into a cache (pages 26-29 at slot 7, 64 entries); a slot uploads its 512 bytes only when its graphic or clip changed (clipped: a copy with the hidden pixels taken out; OUTI), a figure that only moved sends attributes.
- Cube near the buffer's top: a cube whose cell is in the map's first rows (seen at map cell 0xB51F, buffer 0xA09F) changes bytes outside the 32-byte silhouette, in buffer rows 0-4; the copier never copies rows 0-11, so the clip is unaffected; the cross-check counts only pixels inside the copied window (x 8-247, y 12-127). Found by the B1 check's whole window (frame 3849).
- Effects: none of the 48 graphics is drawn by any other routine; no burst graphic seen in the B1 windows (open for the look at B2: any graphic judged an effect would go back to the ULA by its graphic number).
- Outline vs the contrast rule (A220/#706): the outline is built ON as the owner's default; the contrast rule may call it unnecessary away from walls (the figures share the walls' ink); kept ON and noted for B2.
- Done at B2: sprites off in menus and message screens (e_bas); pace of the copy (Verify (B2)).
- B1 speed (before B2): B1 windows of 1500 frames: cube hook 145 T a call (4.5 a frame), figure hook 242 T, copy's work about 27000 T (3.5 MHz time) a copy with 2 figures, mean pace 0.975, worst frame 0.64 (the copy's frame). With passes every ~11 frames over the whole recording (3.4 figures a pass) the copy cost could take the pass rate below 0.95: B2 measures with dryrun and speeds up the pattern build (table-driven pixel pairs), the clip loop and the uploads.

## Verify (B2)
- Pace start: 46-51:B; 428-431:SPACE
- Pace keys: V
- Pace pass: 0x8500
- Dry run (1500 frames after the start keys, pass 0x8500): original 185 passes, build 182 (first pass frame 478 in both).
- Pace (simulator, 1500 frames, same start and keys): original 131, converted 132 passes, ratio 1.01; divergence check, strict windows: 1.006. Later the two runs part by timing alone (one class, see below).
- Look moment 1: the figure at the wall: black as in the original, its edge in the ground's light grey now parts it from the dark wall; mid-step where the original stands; walls, panel, TIME 990 the same
- Look moment 2: same step and place, TIME 977 in both: the body reads whole against the wall, where the original's runs into it
- Look moment 3: legs apart in both, TIME 964: same place and pose, edge only in the ground's colour
- Look moment 4: three ants at the same places, black and whole; no speck beside the figure behind the wall; TIME 952 in both
- Pace design: the added time is a debt in video lines (224 T at 3.5 MHz): each cube hook 15/16 line (measured 168 T), each figure 3/2 (288 T), the copy's own entry and exit 2, and the sprite work by the beam (NextREG 0x1E / 0x1F at its start and end, a frame of 312 or 262 lines added at a wrap; NextREG 5 bit 2). It is repaid by the game's own copier 0x8100 (80871 T at 3.5 MHz = 361 lines, a 2-pass LDIR of 116 rows): e_copy makes the copier's return word e_ret and jumps to it at the fastest speed whose saving fits the debt (28 MHz saves 316 lines, 14 MHz 271, 7 MHz 180), e_ret puts the caller's speed back. The debt is capped at 624 lines (two frames) and cleared at every BASIC return (lesson.pace-debt-reset-at-menus); a caller already above 3.5 MHz keeps its own speed and no debt.
- Pace 2026-12-28 (emulator, random keys, 600 updates): 0.941 -> 0.978 whole, busy third 0.927 -> 0.964, quiet 0.983 -> 1.011. Copy work (28 MHz T, no waits) by figures shown: 1: 140k -> 62k, 6: 529k -> 315k. Still under 1.00 when busy: the copier's 316 lines are less than cubes plus sprite work; next: the buffer clear 0x8300 at 28 MHz too.
- R: every hook puts R back (the divergence check compares it): e_cube, e_fig and e_ret relatively (R read at the end, the fixed M1 count of the path taken off, bit 7 kept: `sub K / xor c / and 0x7F / xor c`), e_bas relatively on its usual path and from before hide_all_sprites on the rare hide path, e_copy from its entry read (its work varies). The verify compares R (hooklib.CMP_R) at every hook; A and F are kept too (B1's e_cube lost them).
- Divergence (1500 frames, pass 0x8500): 131 passes, 1 divergence, timing (R at pass 1, frame 477: the interrupts fall at other points in BASIC because the BASIC return hook costs time; a same-content replay with the build's interrupt points ends in the build's state); PASS (B1: FAULT, 130 hook side effects, R/A/F at the cube hook's return).
- Default 1: met: every figure 0x80A0 draws (the one caller 0x8532, e_fig) becomes up to 4 sprites at the copy; the verify compares the sprite layer with the figure model at every copy (2000 frames: 102 copies, 19341 sprite pixels, identical).
- Default 2: met: only the cube jump 0x8528, the plotter call 0x8532, the copier call 0x84C4 and ROM STACK-BC are patched; the cube drawers, the buffer clear 0x8300, the copier 0x8100, the ROM printer and the panel 0x87D0 run unchanged (the verify compares RAM after every hook).
- Default 3: met: figures in the scan order (a later figure's sprites have higher numbers), each clipped by the silhouette of every cube recorded after it; the clip is cross-checked at every copy against the buffer bytes the figure left (0 changed figure pixels neither clipped nor under a later figure).
- Default 4: met: one fixed look for every figure, what the original shows: black body, its white details, a white outline; four palettes by graphic number (boy 220-239, girl below 128, ant 248 on, other 240-247), a table in the state page, fixed colours. The verify fails when a cell under a figure is not black on white (attribute 0x38); visible colour cells: at every copy, no cell with a figure pixel is left uncovered.
- Default 5: met: hide_all_sprites (e_bas, a JP over the first instruction of ROM STACK-BC 0x2D2B, where BASIC takes back control from USR 0x8000 at every game end, title and message screen) hides every sprite once and empties the pass's lists and the slot keys; the game's own code never calls STACK-BC (no CALL / JP 0x2D28 / 0x2D2B in the snapshot), in the recording's first 1700 frames BASIC statements run at frames 0-55, 257, 430, 474-495, 1376, 1615 and 1659-1681 (title, game start and the screens between plays). The verify checks the sprite layer is empty after every BASIC return (515 in 20000 frames); negative "sprites kept at a BASIC return" caught. At game start BASIC runs 3 frames (493-495) between two USR calls: the sprites go off there and come back at the next copy.
- Verify (20000 frames, R compared): 208513 cube hooks, 5273 figure hooks, 1804 copies, 515 BASIC returns, 625088 sprite pixels identical to the model; visible colour 19222 cells checked, 0 not covered, 19222 lit in the original; no-outline build identical over 3001 frames; PASSED. Its `Pace` lines count each hook's added time only (copy mean 47388 T) and not the copier run faster, so they read 0.914; the pace report and the divergence check above measure the passes.
- ROM paths: the build runs other bytes than the recording at 0x2D2B-0x2D2D of ROM image 1 (the JP to e_bas over STACK-BC's LD IY): the record lists them in `rom_paths_known` with why; every other ROM byte the game runs or reads is as recorded.
- Negatives: 13 of 13 caught (clip ignored, outline missing, outline left beside hidden pixels, pass not emptied, speed left at the copier's, wrong ink source, ink pixel lost, wrong graphic byte, slot key ignoring the graphic, clipped patterns not masked, cube into the wrong list, R one M1 off, sprites kept at a BASIC return).
- Gaps inside a figure (B2, 2026-12-22): opaque means the figure's body only; graphic 226's 1-pixel arm-body gap, clear in the game's mask, stays see-through as in the original; the shut-in fill tried at attempt 3 was taken out; look item c counts holes inside the original's figure only (#737).
- Hookdiff (advisory, `--start auto`, 1264 frames): its ghosts at the cube jump are the solid figure and its outline (by design).
- Blitter evaluation: e_copy 1 a pass, e_cube 10.1 a frame (168 T), e_fig 0.18 (288 T). Pattern upload 512 bytes a changed figure by OUTI (tiny: CPU, lesson.blitter-tiny-copies-cpu). Block move: the copier 0x8100 (3480 bytes, 80871 T), run at 7-28 MHz as the pace repayment; a DDMA copy was not built (116 row jobs of 30 lose, lesson.blitter-hardware-benchmark).

## Lessons
- [none: stage 0 surveyed only] failed: none
- [kb lesson.back-buffer-wall-occlusion-census] worked (A1): the whole-recording census of every 0x80A0 call (14564 calls, one site) and of every later buffer write over a figure's bytes measured how often walls hide figures (39% of figures) before the depth design

- [kb lesson.back-buffer-wall-occlusion-census] worked (B1): the clip from the cube drawers' silhouette (run each drawer over an empty and a full buffer: the bits equal in both are forced) with a buffer cross-check at the copy matched the model
- [kb lesson.pace-debt-repaid-by-copier-speed] worked (B2): the hooks' time kept as a debt in video lines and repaid by running the game's own copier at the fastest speed whose saving fits the debt (its return word swapped for a hook exit that puts the speed back) took the pace from 0.93 to 1.01 with the copier still the game's code
- [kb lesson.pace-debt-repaid-by-copier-speed] failed (B1): padding the hooks to the original's time could not repay the copy's sprite work, which runs after the copy with nothing left in the pass to absorb it (dryrun 170 passes against 185)
- [kb lesson.basic-return-hides-sprites] worked (B2): a game that returns to BASIC between plays has one screen change hook in the ROM: a JP over the first instruction of STACK-BC 0x2D2B, where every USR return passes, hides the sprites at every title, game end and message screen
- [kb lesson.r-delta-per-path-of-the-original] worked (B2): the R constant of each hook exit counted per path (the record path and the full path of the cube hook differ by 3 M1s; NEXTREG counts 2 M1s), checked by a negative one M1 off
- [kb lesson.sprite-fill-enclosed-black] failed (B2): filling every pixel a figure shuts in with the paper closed graphic 226's arm-body gap, but that gap is background in the original (the game's mask leaves it clear), so the owner's rule keeps it see-through; fill only holes inside the game's own mask
- [local: the cube hook lost A and F] failed (B1): e_cube compared registers without R and A/F; the divergence check (R and flags compared) found 130 side effects at its return

- [local: the sprite colours were read from the screen's cells] worked (B2): the play area is one attribute (black on white), so a fixed palette a kind gives the same picture, drops the per-cell paper pass from the copy hook and gives paint files a palette to edit; the verify fails on any other attribute under a figure
- [local: the copy's work was measured by one beam read before and after] failed (2026-12-28): work longer than a frame lost a whole frame of debt in busy scenes (emulator 0.94, busy 0.93); sample the beam after each figure
- [local: patterns rebuilt and compared whenever a figure moved] failed (2026-12-28): the patterns depend on the graphic and the clip only, the place is in the attributes: cache each graphic's patterns, upload on a changed graphic or clip (a planted fault found the key compare always returning NZ)
- [local: an outline clipped pixel by pixel] failed (2026-12-28): a figure wholly behind a wall left outline bits on the floor beside it; keep an outline pixel only beside a figure pixel that shows

## Friction
- reuse: [none: new engine]
- retries: [local: the run's stops were this game's own build, start-key and notes faults at A0 to B2, each put right then]
- environment: [none: the checkout was a release zip, moved to a clone of main before A1]
- hand-rolled: [local: no shared command counts which later writes cover a figure] a run-folder simrun probe for the whole-recording plotter census with the later-write occlusion count
- hand-rolled: [local: the verify's pace lines do not credit a hook that runs a game routine faster] a run-folder probe for the hooks' time per pass under pacerun (the pace report and the divergence check judge the passes)
- scratch: [none: one probe script]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.back-buffer-wall-occlusion-census: used: written at A1 from this game's census, later-write count over each figure's bytes in the pass
- lesson.every-path-to-the-plotter: used: census of every 0x80A0 call over the whole recording before the design
- lesson.back-buffer-displayed-frame: used: sprites placed when the pass is copied by 0x8100
- lesson.figure-colour-cells-read-back-as-map: used: the overlay keeps the game's own buffer and screen stores, so nothing the game reads back changes
- lesson.pace-repay-places: used: the game's own long routine (the copier) at a faster speed
- lesson.pace-debt-reset-at-menus: used: the debt is capped at two frames and cleared at every BASIC return
- lesson.r-fixup-keeps-interrupt-counts: used: relative R fix-ups on every fixed path

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers): checkout moved to current main, whole-recording plotter census with wall occlusion, design to the solid-figure defaults with figures clipped behind walls.
- 2026-12-21 B1 (bulk): sites table, three 3-byte hooks (cube, figure, copy), engine with model, cross-check, units and negatives; plain, sprite and no-outline builds.
- 2026-12-21 B2 (bulk): pace debt repaid by the copier run faster (0.93 to 1.01), R put back at every hook exit, sprites hidden at every BASIC return (Default 5), 10 negatives.
- 2026-12-27 B2 (brought forward to current main): figure colours fixed (black, white details, white outline), no screen cells read, outline up/down/left/right only, a palette and outline byte a kind for paint files.
- 2026-12-28 pace and speck repair: the copy's work cut (pattern cache, shorter clip scan, hiding only slots shown); outline trimmed to visible pixels (the look's frame 1632 speck was outline bits of figures wholly behind walls, 35 of them in 6000 recording frames).
- 2026-12-27 looks, sprite build 03359f9af544d1361b15956605643f7b: JNext beside the plain build (keys b at frame 550, space at 900): the black boy with his white outline stands clear of the dotted wall where the original's black figure merges into it; a throwaway paint file changed body, inside and outline colours. OverSpec: plays.
