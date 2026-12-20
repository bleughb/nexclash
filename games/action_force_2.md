# Action Force II (48K, shooting gallery over a tile-composed scene)

## Next session
Stage: A0 done (survey and suitability); A1 design is next. Inputs: game.z80 (sha256 a3d3994db1c7), rec.rzx (sha256 42899ab30d18, 741,314 frames, human). Start with: `python tools/runner.py -d FOLDER next` (A1).

## Snapshot and start (0b)
48K, PC 0xFDFD (the IM 2 jump), IM 2 with I = 0xFE (vector 0xFEFF -> 0xFDFD -> JP 0xB7F8), DI, SP 0xFFF8, border 0. Plain .nex: FAILED, SP 0xFFF8 is in the top 16K, so the start-up tail has no automatic place (`--tail` or the alt-ROM tail restore, card patch.tail-restore); not booted.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 87 % of the 300 seconds analysed, longest still stretch 9 s); the preview shows soldiers, gunmen and the aiming cursor moving over a tile scene.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached (first look: the first 15,000 of 741,314 frames).
- Decision: suitable

## Observations (basis; scope: the survey's first 15,000 frames of rec.rzx)
- observed: rendering is a back buffer with a block copy: 0xCE57 writes 69 % of the pixel bytes, all by block copy, from 0xF040-0xF6BF (5,984 calls, 2 callers, median 12,763 T); its only caller in play is 0xCE1F inside 0xCDE6.
- observed: writers of that buffer: 0xD03B (2,935,167 bytes), 0xCF34 (2,732,520 bytes), 0xCEB3 (96,716 bytes).
- observed: other screen writers: HUD copy 0xD25F (403,390 bytes, block copy, x 8-47 y 154-182), tile plotter 0xC668 (217,024 pixel and 27,128 attribute bytes, called from the full redraw 0xC5DB and text/menu callers 0xD2A4, 0xD2FE, 0xD304, 0xD6A1, 0xD706), full-screen attribute fill 0xB6A7 (4 calls, over 20 frames each: a cut scene), 0xDF22 and 0xC4E4 (copy from the map area 0x5B00-0x5D7F and 0xFF00-0xFF7F).
- observed: interrupts: 14,497 accepted in 15,001 frames, all entering at 0xFDFD; the handler uses the alternate set and switches stack (LD SP,22550); slots 0, 1, 3, 4 never touched by it.
- observed: clash CLEAR per the survey heuristic (5.5 % of frames show a cell repainted over pixels of another ink); the preview shows figure ink taking the scenery cell colour.
- inferred: the play area is the top 18 character rows (the copier writes y 0-143), the HUD is below.
- unknown: the whole-recording behaviour beyond 15,000 frames; free memory for hooks (A1: see the Patch plan).
- observed (A1, disassembly): the update 0xCDE6 walks five figure records at 0x6100 (stride 32; +0 x as a byte column, 0xFF = inactive; +1 y pixel row; +2/+3 map offset; +6..+9 the previous position). Per record 0xCEB3 composes two windows of 4 bytes x 40 rows in the buffer (record r at 0xF03F + 320 r): the new position (tile compose 0xD03B, then the figure overlay 0xCF34) and the old position (+160, tiles only, 0xCF12). After `HALT` 0xCE0A and the HUD copy, 0xCE57 copies the five old windows (erase), 0xDC4D draws animated tiles, 0xCE57 copies the five new windows; 0xCE27 then saves each record's position as the old one.
- observed (A1): figures are byte-aligned 32x32 images (4 bytes x 32 rows, the mask 128 bytes on: 0xCFC0 `SET 7,C`); the overlay 0xCF34 draws, into each window, every record whose box overlaps it: `AND (HL)` 0xCFC7 (mask), store 0xCFC8, `OR (HL)` 0xCFCA (data), store 0xCFCB. Records are drawn in the order 4, 3, 2, 1, then the foreground pass 0xD0A8 (0xD005), then record 0: records 1-4 stand behind foreground cells, record 0 in front of them.
- observed (A1): the foreground pass 0xD0A8 redraws, opaque and whole, every cell of the window whose flag byte (0x5E00 + map offset) has bit 6 and whose tile id is below 247 (0xD0CF `BIT 6,(HL)`, 0xD0D6 `CP 247`), from tile graphics 0x6C00 up (0xD0CB). So the original's depth rule is per 8x8 cell.
- observed (A1, probe on the first 40,000 frames, 8,277 updates at 0xCE27): records active per update 0: 6, 1: 878, 2: 3,033, 3: 2,457, 4: 1,318, 5: 585; a record's box covers a foreground cell in 3,015 updates for record 0 and 2,014 / 670 / 10 / 113 for records 1-4; 1 to 17 cells at a time (4 cells most often, 3,087).

## Patch plan (STANDARD 4-5)
- Routine 0xCF34: figure plotter. Evidence: 0xCFC8 LD (HL),A
- Routine 0xD03B: back buffer writer. Evidence: 0xD072 LD (HL),A
- Routine 0xD0A8: back buffer writer. Evidence: 0xD0E1 LD (HL),A
- Routine 0xCE57: screen copier. Evidence: 0xCE71 LDI
- Roles: 0xCDE6 is the update loop (composes all windows, waits, copies them); 0xCEB3 composes one record's new and old windows; 0xCF34 is the masked overlay of every overlapping record; 0xD03B the scenery tile compose; 0xD0A8 the foreground pass (flagged cells over records 1-4); 0xCE57 the window-to-screen copy (4 LDI a row).
- Design: the two overlay stores 0xCFC8 and 0xCFCB become `CP (HL)` (same length and 7 T, the access kept, lesson nop-stores-keep-timing), so every window and the screen hold scenery only; nothing else of the game changes (0xCF34 keeps running: it holds the foreground pass, the self-modifying stores 0xCFD8/0xCFDE and the scratch word 0xEFD1). A commit hook at 0xCE27 (after the second copy, the displayed frame: lesson back-buffer-displayed-frame) shows each active record as up to four 16x16 sprites (slot = record x 4 + quadrant, x = 8 x column, y = row; record 0xFF hides its four), sprite order so that record 0 is on top and record 4 at the bottom as the overlay order.
- Depth (design choice by measurement): records 1-4 are cut by the original's own cell rule: the commit builds their patterns with every foreground cell (flag bit 6, tile < 247) under the box made transparent, so the ULA's foreground tile shows there exactly as the original; record 0 is never cut. Rejected Layer 2 foreground above the sprites: record 0 is drawn over foreground cells in 3,015 of 8,277 updates (36 %), and one sprite layer cannot be both behind and in front of Layer 2.
- Patterns: built at the commit from the live image bytes (pages change by level) with the cut applied, through the pattern cache (the earlier analysis counted 288 distinct quadrants over the whole recording, more than 128: re-measured at B1); 4-bit patterns, outline (data 1) opaque, mask 0 / data 0 transparent (see-through, standing answer), the colour from the palette offset.
- Colours: the figures have no colour of their own (no figure routine writes an attribute: the survey's attribute writers are scenery, HUD and fills); per the standing answer, each record's colour is what the original shows on screen at that moment: the ink (with bright) of the screen cells under its box, the most common one when several.
- Hook memory: no free RAM is known in the game's 48K (earlier analysis: no run of 48 unused bytes). Plan: hooks in the alt ROM (the game never executes the ROM; that no ROM byte reaches game state is being proved over the whole recording by a complemented-ROM differential replay), the start-up tail by `patch.tail-restore`. If the proof fails, B1 stops with that evidence.
- Pace: the original is CPU bound (an update every 3 to 4 frames); the hooks run at 28 MHz (HLIB_SPEED_IN_SP/_OUT_SP) and the pace limiter keeps the original pace (threshold 0.95, standing answer).
- Chosen: optimise.pattern-cache (the working set does not fit a fixed table: 288 distinct quadrants > 128, patterns built at run time). Rejected: patch.pixel-ownership (the depth rule is per 8x8 cell from the game's own flag map; no per-pixel owner planes needed), patch.scenery-edge-masks (Layer 2 in front of all sprites; record 0 must stay in front), patch.xor-overlay-keep-ula (the plotter is masked AND/OR, not XOR).
- Also used: patch.tail-restore (SP 0xFFF8 in the top 16K: the plain conversion refuses), patch.pace-limiter (hooks at 28 MHz must not speed the game up).
- Blitter evaluation: not used because the copies are 4-byte LDI runs per screen row (0xCE57, up to 10 windows x 32 rows an update), below the DMA set-up crossover, and the pattern uploads are cache misses only; B2 measures the numbers (docs/DDMA.md).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: explosions and the score images (250 PTS, 1 TON) are figure records drawn by the same overlay; the shot is the cursor (record 0). The standing answer keeps effects as the original: they keep the original's pixels, depth and timing (as sprites, since the overlay stores are the only figure writes). Outlines: none added (the image's own data pixels only). Unconvertible: anything the hooks cannot convert stays as the original and is listed under "Not covered".
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
## Lessons
- [none: A0 ran the runner's own survey with no failed approach this stage] failed: none.
- [none: nothing new beyond the survey's printed findings at A0] worked: none.

## Friction
- reuse: [none: the runner's survey only]
- retries: [none: one wait re-run (exit 124, not counted)]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts at A0]

## Technique use
- [none: no card or probe used at A0; the survey only]

## Lesson use
- [none: no shared lesson read at A0]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
