# rex (128K, underwater scrolling-room shooter, Rex/Zenith, Martech 1988)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms. -->

## Next session
Stage: A0 done, engine unknown (stage 1 would be a new engine). Inputs: rex.z80 sha 1d4b9deafe5d, rex.rzx sha a4c6a1521282, 15706 frames analysed (person recording). A1 (bulk): design written, plotter 0xB296, card patch.scratch-redirect. Start with: stage B1.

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

## Lessons
- [none: stage 0 survey only, no approach failed] failed: none
- [none: survey ran as documented, nothing new] worked: none

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempts lost to a toolkit mistake]
- environment: the batch checkout was the 1.2.0 release zip (no .git, no bulk mode); A1 re-cloned v1.3.0 and restored the A0 files by hand. scan --range on C000-FFFF of a 128K snapshot needs bankN: and fails with a traceback, not a usage line; the A1 page does not mention it.
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.back-buffer-displayed-frame: read (survey list); applied in the B1 plan (sprites placed after 0xA432).

## Stage log
- stage 0 (A0): survey of 15706 frames, GATE OK, 1 machine-played call.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1 (bulk, Claude Code Opus): back buffer writers scanned, plotter 0xB296 read, card patch.scratch-redirect.
