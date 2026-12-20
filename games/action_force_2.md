# Action Force II (48K, shooting gallery over a tile-composed scene)

Techniques: `optimise.pattern-cache`, `patch.tail-restore`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed (bulk picture checks, look owed); B3 (full verify --stamp over 741,314 frames, finish proof, hand-in) next, after the owner's look. Inputs: game.z80 (sha256 a3d3994db1c7), rec.rzx (sha256 42899ab30d18, 741,314 frames, human). Start with: `python tools/runner.py -d FOLDER next`.

- For the owner's look: the original's mask clears each figure's body to the cell paper (black on the cyan-ink walls) and draws the outline in the cell ink; the standing answer (see-through, no solid black body) leaves the body transparent, so on busy cyan scenery a figure shows as a cyan outline over the wall and is faint (moment 3 picture). A solid body in the paper colour is a change in the pattern build only (mask bits as a second colour).
- Owed (listed): none of the figures stays on the ULA; a figure the game stops updating (level end, the weapon menu) stays as a sprite where the original's screen still shows it, until the next commit or clear (4 such stretches in 20,000 frames, each checked on the original's screen).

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
- Blitter evaluation: CPU: the commit (0.201 a frame mean, at most 1 a frame; 11,005 T per call in 3.5 MHz time, run at 28 MHz) uploads 689 pattern bytes per call on average (2,560 at worst, all 20 sprites built in one frame, 25,754 T), one 4-bit pattern byte from 4 table lookups per 2 image pixels, so every byte is computed (an image byte ANDed with its cell's cut byte, then expanded), which the blitter cannot do: it moves bytes, it does not expand packed bitmaps; the 5-byte attribute writes are 20 per commit. The window copies 0xCE57 stay the game's own (4-byte LDI runs per row). No DMA job: none to gate by core (lesson.blitter-tiny-copies-cpu).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: explosions and the score images (250 PTS, 1 TON) are figure records drawn by the same overlay; the shot is the cursor (record 0). The standing answer keeps effects as the original: they keep the original's pixels, depth and timing (as sprites, since the overlay stores are the only figure writes). Outlines: none added (the image's own data pixels only). Unconvertible: anything the hooks cannot convert stays as the original and is listed under "Not covered".
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Settled at B1: the hook memory: the alt ROM 0x386E-0x3922 (veneers, register block, the start-up tail's backup) is read by no game code over the whole recording (a replay with those ROM bytes complemented stays identical to the plain replay at every 100th frame, 741,314 frames); the wider flip 0x1000-0x3FFF differs from frame 18,400 (the map lookup 0xEBEF reads ROM with a bad offset), so only this range is claimed. The store patch (0xCFC8 and 0xCFCB `CP (HL)`) changes no game state outside the screen pixels, the window buffer 0xF03F-0xF67E and the dead stack below SP (the same replay, both ways, digest of all other memory every 100th frame).
- Settled at B2: patch.pace-limiter is not used: the game's own code keeps 3.5 MHz and only the hooks run at 28 MHz, so nothing runs faster than the original (simulator pace below); sprite order: record r uses slots 4 x (4 - r) to + 3, so record 0 is drawn last, on top, as the overlay order; the pattern cache is keyed by content (the game rewrites figure images in place: an image address is no key, quick 20000 failed at frame 5,944 with the address key).
- Default 1: met: every figure record 0-4 drawn by the overlay 0xCF34 (its stores 0xCFC8 / 0xCFCB are the only figure writes) is a sprite at every commit 0xCE27; the stores no longer write figure pixels (verify: the patched windows hold scenery only, 0 figure pixels left in the ULA).
- Default 2: met: scenery, the HUD copy 0xD25F, the score and all text stay the game's own ULA output; the verify compares every byte of memory outside the window buffer at every hook, and every screen pixel in each box with no sprite over it equals the original's scenery.
- Default 3: met: the original draws records 4, 3, 2, 1, the foreground cells (flag bit 6, tile below 247), then record 0; the build gives record 0 the top slots and cuts records 1-4 by the same cell rule, so a foreground cell shows in front of records 1-4 and behind record 0 (layer check at every commit, 1,540,704 sprite pixels in 20,000 frames).
- Default 4: met: each record takes the most common ink (with bright) of the screen cells it covers outside its cut cells, the colour the original shows it in (the figures have no colour of their own); visible-colour check below.
- Default 5: met: the screen clear 0xD663, the full attribute fill 0xB6A7 and the full map redraw 0xC5C9 hide all sprites (17, 5 and 77 calls in 20,000 frames); the weapon menu shows a figure only where the game itself draws one there (record 0, the animated bazooka), as the original.
- Look owed: 2026-12-20, B2 passed on the bulk picture checks (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
## Verify (B2)
- Replay (selftest --quick 20000, the first 20,000 of 741,314 frames): overlays 10,918 (original against the store-patched overlay: registers, time, all memory outside the window buffer), commits 4,018, clears 17, fills 5, redraws 77 (original against the patched hook to its resume point: registers with R, memory, ports, clock speed, MMU); 4,018 layer checks, 1,540,704 sprite pixels against the records' image bytes and the original's screen; IDENTICAL. See-through pixels: 78,611 a lower record through a hole, 665,571 the scenery through a hole. Unit cases 64 PASS; negative controls 7 of 7 caught (commit site removed, stores left, sprite x, colour, foreground test, speed restore, clear).
- Visible colour: method: the original's screen and the store-patched windows in every record box at every commit; a cell holds a figure colour when a figure pixel shows in it on the ULA. Cells checked 184,252; cells still holding a figure colour 0; the original had 83,572.
- Hook cost (replay, 20,000 frames, 3.5 MHz time with the hooks at 28 MHz): commit 11,005 T per call, 0.201 a frame, at most 1; clear / fill / redraw 648-651 T; worst frame 25,754 T (frame 3,093, 2,560 pattern bytes); the hooks add 3.16 % of the recording's time, 4.77 % in the worst 500-frame window.
- Stale sprites: in 4 stretches (frames 3,065, 4,454, 10,006, 11,330) records stay shown with no commit for 50 frames or more; the original's screen still shows the figure there each time (a level end with the window left as drawn; the weapon menu's bazooka, record 0).
- Whole-recording proofs (741,314 frames, digest every 100th frame): ROM 0x386E-0x3922 complemented: identical; stores patched: identical outside the screen pixels, the window buffer and the dead stack 0xFF80-0xFFF7.
- Emulator pace: owed (no emulator run this stage); the simulator ratio stands.
- Pace start: 170-180:C; 255-270:3; 360-375:K:FIRE
- Pace pass: 0xCE27

## Lessons
- [none: no approach was tried at A0] failed: none
- [none: nothing new worked at A0] worked: none
- [kb lesson.rom-claim-whole-recording] failed: A1 a ROM scan over the first 13,200 frames found no ROM reads near the hook area, but a replay over the whole recording with ROM 0x1000-0x3FFF complemented differs from frame 18,400 (the map lookup 0xEBEF reads ROM through a bad offset); cost two whole-recording replays; warning sign: a ROM claim proved on part of a recording. Worked: complement only the range the build changes (0x386E-0x3922) and replay the whole recording: identical at every 100th frame of 741,314.
- [kb lesson.sjasmplus-define-prefix] failed: B1 the site defines reach the hooks through sjasmplus -D, and a define whose name is the start of another (HW_ATTR and HW_ATTR_END, SITE_LOCAL_FILL and SITE_LOCAL_FILL_VAR) is substituted inside the longer name (0x5800_END), so the assembly fails or reads another value; cost two assemblies; renamed the site (local.var.fill) and wrote HW_ATTR+0x2FE; warning sign: a sjasmplus error naming a number glued to a name.
- [kb lesson.asm2profile-key-prefix] failed: B1 action_force_2_page.bin gave the key force_2_page; renamed af2_page.bin / af2_ven.bin / af2_setup.bin and removed the stale profile blocks; cost one asm2profile run.
- [kb lesson.cache-correctness] failed: B2 the first pattern cache was keyed by the record's image address; the game rewrites images in place (frame 5,944: same address, new bytes), so quick 20000 failed with 39 layer differences and 6,800 pixel failures while quick 2000 passed; fixed by keeping a 128-byte copy per record and comparing it on every hit; cost one 20000-frame selftest; warning sign: a cache that passes short runs and fails later at one figure.
- [local: action_force_2 store-patch differential and the dead stack] failed: B2 the whole-recording differential (stores patched against the original, all memory but the screen pixels and the window buffer) differed at frame 20,500 at one byte, 0xFFE5, below SP: a dead stack slot holding a window byte the game pushed; the digest now leaves out 0xFF80-0xFFF7 (below the start SP); cost one 741,314-frame replay pair; warning sign: a single differing byte just below SP.
- [local: action_force_2 figures as sprites over a scenery-only screen] worked: making the overlay's two stores `CP (HL)` (same length and T) leaves every window and the screen with scenery only while the overlay, its self-modifying stores and the foreground pass run unchanged; one commit hook after the second copy shows the five figure slots; the verify compares the original's overlay with the store-patched one at every call (10,918 in 20,000 frames) and the sprite layer pixel by pixel against the original's screen at every commit.
- [local: action_force_2 depth from the game's cell flags] worked: figures 1-4 are cut per 8x8 cell by the game's own foreground rule (flag bit 6, tile below 247) while figure 0 is never cut, so one sprite layer gives both depths; the layer check sees the foreground cell in front exactly where the original redraws it.

## Friction
- reuse: [none: no earlier game's engine fitted (figure records over a composed back buffer); Deathchase's tail placement reused]
- retries: [local: quick 20000 failed once on the address-keyed cache (fixed by the content compare); the A1 check took 5 tries on the plan's routine wording and card names]
- environment: [local: the B1 own-files check refuses lesson files on the branch, so the kb edits were added after the B2 check passed; mkrecord's reference copy kept read-only bits and needed making writable before the second record; the runner's `dis LO --to HI` form wrote two files named by addresses in the checkout (the range form `dis LO-HI` is the one)]
- hand-rolled: [local: whole-recording differential replays (ROM range complemented; stores patched) with digests every 100th frame; per-frame screen pictures for the stale-sprite frames; no toolkit command does a whole-recording two-way differential]
- scratch: [local: ROM and store differential scripts, a first-play key finder, a port reader, a foreground probe, a memory dump at one frame, picture dumps; kept outside the repo]

## Technique use
- optimise.pattern-cache: used: per record, a copy of the image it was built from, compared on every hit; a cut record always builds
- patch.tail-restore: used: tailplace with keep_printer_buffer for the start-up tail (SP 0xFFF8 in the top 16K)
- patch.preserve-r: used: every hook sets R back by the fixed delta (116) the original instructions give
- patch.restore-speed: used: HLIB_SPEED_IN_SP / OUT_SP around the commit and the clears

## Lesson use
- lesson.nop-stores-keep-timing: helped: the stores became `CP (HL)` (same length and T, the read kept)
- lesson.back-buffer-displayed-frame: helped: the commit sits after the second window copy, the frame the screen shows
- lesson.blitter-tiny-copies-cpu: used: the window copies and the pattern uploads stay CPU
- lesson.alt-rom-spare-area-read: helped: led to checking the ROM reads before placing the hooks, then the whole-recording range proof

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (Claude, Claude Opus 5.5): design, approved by standing answers.
- 2026-12-20 stage B1 (Claude, Claude Opus 5.5): sites, hooks, engine; auto --quick 2000 PASSED.
- 2026-12-20 stage B2 (Claude, Claude Opus 5.5): merge of origin/main, record, content-keyed pattern cache, selftest --quick 2000 and 20000.
