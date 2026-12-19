# rex (128K, underwater scrolling-room shooter, Rex/Zenith, Martech 1988)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms. -->

## Next session
Stage: B1 done (engine nexclash/rex.py, hooks asm/rex_hooks.asm, sites docs/sites/rex.json "register": true). Inputs: rex.z80 sha 1d4b9deafe5d, rex.rzx sha a4c6a1521282. B1 auto --quick 2000: plain + sprites boot OK, verify IDENTICAL (1947 plots, 348 commits, 81940 sprite pixels), unit 24 cases PASS, 3 negatives caught. Start with: stage B2 (record, picture checks, pace).

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at C000, screen 5), PC 0xDB1A (RAM), IM 1, DI, SP 0x618E, border 0. Plain-.nex boot line: rex.nex tail at 0x5B00 (printer buffer unused); simulated boot not run (nextboot.check is 48K only).

## Suitability and coverage (stage 0)
Moving figures: yes (likely by survey; the preview shows a ship, enemies, bullets over scrolling rooms). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: routine 0xA556 (42326) block-copies a full screen (12288 pixel, 3072 attr bytes; 2 calls), the back buffer to screen copier. 0x996A (39274) attribute writer, 3599 calls. 0xB9F9 (47609) attribute writer, 3183 calls, called from 0xB9E6 and 0x95B9. 0xC932 (51506) attribute-only, 15 calls. 0xA939 (43321) attribute block copy, 14 calls. Top-level (outside any CALL) code block-copies 18.2M pixel bytes.
- observed: no interrupt accepted in 15706 frames (game runs with interrupts off); clash CLEAR (10.9% of frames repaint cells over other inks); back buffer true.
- inferred: figures are drawn into a back buffer then copied; pacing is not frame-synced so hook time changes speed.
- unknown: engine unknown (no detector); game_reads_r, hook_page_slot_free, paints_figure_attributes, composition.xor not measured; figure colours not yet read.

## Feasibility (A1, PLAYBOOK 3d; engine unknown)
- Frame structure (read, 0x9551-0x95D4): one main loop, interrupts off. Per pass: scenery/scroll build into the back buffer (0xB384 strip copier, 0xB243 PUSH clear), figures OR-drawn into it (0x9683 player, 0xBC48 enemy list at IX=0x5E66, 0x9F9B shot list at IY=0xA0AD), then 0xA432 copies the buffer to the screen, then attributes (0xB9E6 -> 0xB9F9, 0x996A).
- Back buffer: bank 0, 0xE8FF + 32*y (rows read by the copier from 0xEB00 via a screen-address table at SP=0xACCA, 0x13B0 bytes). scan bank0:0xEB00-0xFFFF --writers (rex.rzx, 41776 frames): writers 0xB396.. (strip copier), 0xB24F.. (clear), 0xB2F5 (figure OR plotter), 0x9F5F / 0x9B3F / 0xA6A0 / 0xA80F / 0xB371 / 0xB8F2.. (other draws), 0xC8F3.
- Readers of the buffer: the copier 0xA442.. and only the read half of read-modify-write plots (0x9F5B AND (HL), 0xA69F OR (HL), 0xB2F4 OR (HL), 0xB370, 0xA80E, 0x9EA2): no collision test on buffer pixels seen in this recording (screen.gameplay_reads_figure_pixels: false, measured, this recording only).
- Pacing: no frame sync (0 interrupts in 15706 frames): hook time is slowdown; B2's pace threshold 0.90 is the budget. Untested: cost of the hook per plot (B1 measures).
- Next experiment (B1): hook 0xB296 at entry, take x (0xA248), y (0xA249), graphic (DE) per call, place sprites by the displayed frame (after 0xA432), success = all callers' figures shown and pace >= 0.90.

## Patch plan (STANDARD 4-5)
- Roles: 0xB296 draws the player (CALL 0x96CD, 0x972D, 0x9BF0) and enemies (CALL 0xBD0E) by OR into the back buffer; 0xB384 builds the scenery strips; 0x9F9B draws the shot list (20 entries at 0xA0AD), kept as the original by the standing answer on effects.
- Routine 0xB296: figure plotter. Evidence: 0xB2F5 LD (HL),A
- Routine 0xA432: screen copier. Evidence: 0xA442 LDI
- Routine 0xB384: back buffer writer. Evidence: 0xB396 LD (HL),A
- Routine 0x9F9B: back buffer writer. Evidence: 0x9F5F LD (HL),A
- Chosen: patch.scratch-redirect (call target redirectable true: 0xB296 is one entry, reached only by CALL from 0x96CD, 0x972D, 0x9BF0, 0xBD0E; hook page slot free true: isr shows 0 interrupts, slots 0-7 never touched; gameplay reads figure pixels false: every buffer reader is the read half of a plot, as 0xB2F4 OR (HL)). Rejected: patch.xor-shadow (composition is OR into a back buffer, not XOR to the screen: 0xB2F4 OR (HL)); patch.attribute-shadow (figure attribute painting not measured; 0xB296 draws no attributes).
- Blitter evaluation: not used in the first build because the copier 0xA432 runs unchanged and the figure plot ORs pixels (DDMA moves bytes, does no OR compositing; docs/DDMA.md 2); candidate for later: the 0xA432 row copy as a 2D DDMA copy with a core 3.03.00 gate and the CPU copier as fallback, measured in B1.
- Default 1: every figure a sprite from every caller of 0xB296 (4 CALL sites).
- Default 2: scenery, HUD, score and text stay on the ULA.
- Default 3: depth follows the draw order of the main loop (player before enemies).
- Default 4: colour as the original shows on screen (figures draw no attributes of their own).
- Default 5: sprites off while menus, pause or message windows are up.
- Design asks: effects, see-through, outlines, unconvertible, colour none
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"

## B1 build (hooks and a booting build)
- Hooks: e_plot (JP at plotter.entry 0xB296) records x, y, width, height, mirror flag and graphic pointer (shift table entry, or the override word when 0xA1CC bit 7) in the state page, then runs the displaced PUSH DE / OR A / JP NZ; the plotter's two stores (0xB2F5, 0xB371) are NOP, so the back buffer keeps the scenery. e_commit (JP at copier.exit 0xA482, after the 168-row copy) turns each record into 16 x 16 4-bit sprites (window from x/8 - 1, mirror bytes through the game's table 0xAE52), hides the last commit's unused sprites, clips to the copier window (columns 1-30, lines 24-191).
- Placement: buffer row y is screen line y + 8 (the copier's row table at 0xACCA, read: line 24 + i, column 0 for all 168 rows).
- Machine facts (read, B1): no OUT to 0x7FFD in executed code (only 0xFE and the AY at 0xD4F4/0xD4F8), no ROM code executed, LD A,R at 0xB9A7, 0xBC30, 0xC3EE, 0xC409 (+1): R is handed back (HLIB_R_IN/OUT, DELTA 119 / 118 measured equal over 2000 frames).
- Hooks: alt ROM image 1 at 0x2800 (816 bytes), state page 21 mapped at slot 0 inside a hook (NextReg 0x50), tail in the printer buffer 0x5B00 (ROM paths: never read before written).
- Differential check (step 6), 2000 frames: registers incl. R, memory (the patched plot leaves the buffer unwritten), sprite pixels against the figures plotted since the last commit: no mismatch. Hook time at commits about 19,300 T (3.5 MHz equivalent) per commit, 348 commits in 2000 frames: about 5% of the run; pace not measured yet (B2).
- Colour: the ink (and bright) of the screen cell under each tile's middle at commit time (standing answer item 4: what the screen shows); not yet compared with the original picture (B2 picture checks).
- Not covered: sprites stay as last committed while a screen is drawn without the copier 0xA432 (0xA556 full-screen copy, menus: Default 5 not yet met); shots (0x9F9B) and effects stay on the ULA by the standing answer.

## Lessons
- [local: first build matched; no approach failed in this stage] failed: none
- [card patch.scratch-redirect] worked: NOP the plotter's buffer store (same flags and registers) plus a record hook at entry and a commit hook at the copier tail; the verifier compares sprite pixels with figures rebuilt in Python from the plot arguments, which caught all three planted faults.
- [tool] process: the replay's 128K memory (skoolkit pagingtracer.Memory) cannot be sliced; join its 4 slot arrays (memory.memory[0..3]) for a 64K copy per event.

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempts lost to a toolkit mistake]
- environment: the batch checkout was the 1.2.0 release zip (no .git, no bulk mode); A1 re-cloned v1.3.0 and restored the A0 files by hand. scan --range on C000-FFFF of a 128K snapshot needs bankN: and fails with a traceback, not a usage line; the A1 page does not mention it.
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]
- B1: negative controls over the first 300 frames never reach this game's plotter (first plot after about 1000 frames): run them over the quick frames.

## Technique use
- card patch.scratch-redirect: applied in B1 (stores NOP, record + commit hooks); verify IDENTICAL over 2000 frames.

## Lesson use
- lesson.back-buffer-displayed-frame: read (survey list); applied in the B1 plan (sprites placed after 0xA432).

## Stage log
- stage 0 (A0): survey of 15706 frames, GATE OK, 1 machine-played call.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1 (bulk, Claude Code Opus): back buffer writers scanned, plotter 0xB296 read, card patch.scratch-redirect.
- 2026-12-20 B1 (bulk, Claude Code Opus): sites table, hooks, engine; auto --quick 2000 PASSED (boot OK both, verify IDENTICAL, unit PASS, 3 negatives caught).
