# rex (128K, underwater scrolling-room shooter, Rex/Zenith, Martech 1988)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms. -->

Techniques: `patch.scratch-redirect`

## Next session
Stage: B2 (bulk): sprites off at the window drawer 0xA2E6 and the screen clear 0xA556; figure colour by standing answer 4 (the one ink of the figure's cells, white when more than one); visible-colour report, pace and blitter numbers; record docs/records/rex.json. Inputs: rex.z80 md5 5645f738, rex.rzx md5 b07485ee (41776 frames). Start with: B3 (full replay).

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
- Frame structure (read, 0x9551-0x95D4): one main loop, interrupts off. Per pass: scenery/scroll build into the back buffer (0xB384 strip copier, 0xB243 PUSH clear), figures OR-drawn into it (0x9683 player, 0xBC48 enemy list at IX=0x5E66, 0x9F9B effect list at IY=0xA0AD), then 0xA432 copies the buffer to the screen, then attributes (0xB9E6 -> 0xB9F9, 0x996A).
- Back buffer: bank 0, 0xE8FF + 32*y (rows read by the copier from 0xEB00 via a screen-address table at SP=0xACCA, 0x13B0 bytes). scan bank0:0xEB00-0xFFFF --writers (rex.rzx, 41776 frames): writers 0xB396.. (strip copier), 0xB24F.. (clear), 0xB2F5 (figure OR plotter), 0x9F5F / 0x9B3F / 0xA6A0 / 0xA80F / 0xB371 / 0xB8F2.. (other draws), 0xC8F3.
- Readers of the buffer: the copier 0xA442.. and only the read half of read-modify-write plots (0x9F5B AND (HL), 0xA69F OR (HL), 0xB2F4 OR (HL), 0xB370, 0xA80E, 0x9EA2): no collision test on buffer pixels seen in this recording (screen.gameplay_reads_figure_pixels: false, measured, this recording only).
- Pacing: no frame sync (0 interrupts in 15706 frames): hook time is slowdown; B2's pace threshold 0.90 is the budget. Untested: cost of the hook per plot (B1 measures).
- Next experiment (B1): hook 0xB296 at entry, take x (0xA248), y (0xA249), graphic (DE) per call, place sprites by the displayed frame (after 0xA432), success = all callers' figures shown and pace >= 0.90.

## Patch plan (STANDARD 4-5)
- Roles: 0xB296 draws the player (CALL 0x96CD, 0x972D, 0x9BF0) and enemies (CALL 0xBD0E) by OR into the back buffer; 0xB384 builds the scenery strips; 0x9F9B flushes a 20-entry effect list (3-byte entries at 0xA0AD) only while flag 0xA1F8 is set (a one-shot effect, probably the teleport; not proven as shots), kept as the original by the standing answer on effects. Also: 0xA51D random (seed 0xA23A, 20+ callers), 0xD448 AY driver (writes via 0xD4F1), 0x95DE keyboard reads.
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
- Look owed: 2026-12-19, B2 passed on the bulk picture checks (4 moments, pace 0.96 (emulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look: 2026-12-20, "go ahead with rex"

## B1 build (hooks and a booting build)
- Hooks: e_plot (JP at plotter.entry 0xB296) records x, y, width, height, mirror flag and graphic pointer (shift table entry, or the override word when 0xA1CC bit 7) in the state page, then runs the displaced PUSH DE / OR A / JP NZ; the plotter's two stores (0xB2F5, 0xB371) are NOP, so the back buffer keeps the scenery. e_commit (JP at copier.exit 0xA482, after the 168-row copy) turns each record into 16 x 16 4-bit sprites (window from x/8 - 1, mirror bytes through the game's table 0xAE52), hides the last commit's unused sprites, clips to the copier window (columns 1-30, lines 24-191).
- Placement: buffer row y is screen line y + 8 (the copier's row table at 0xACCA, read: line 24 + i, column 0 for all 168 rows).
- Machine facts (read, B1): no OUT to 0x7FFD in executed code (only 0xFE and the AY at 0xD4F4/0xD4F8), no ROM code executed, LD A,R at 0xB9A7, 0xBC30, 0xC3EE, 0xC409 (+1): R is handed back (HLIB_R_IN/OUT, DELTA 119 / 118 measured equal over 2000 frames).
- Hooks: alt ROM image 1 at 0x2800 (816 bytes), state page 21 mapped at slot 0 inside a hook (NextReg 0x50), tail in the printer buffer 0x5B00 (ROM paths: never read before written).
- Differential check (step 6), 2000 frames: registers incl. R, memory (the patched plot leaves the buffer unwritten), sprite pixels against the figures plotted since the last commit: no mismatch. Hook time at commits about 19,300 T (3.5 MHz equivalent) per commit, 348 commits in 2000 frames: about 5% of the run; pace not measured yet (B2).
- Colour: the ink (and bright) of the screen cell under each tile's middle at commit time (standing answer item 4: what the screen shows); not yet compared with the original picture (B2 picture checks).
- Not covered: the 0x9F9B effect list and other effects stay on the ULA by the standing answer (B1's open item, sprites left over windows and the screen clear, is closed in B2).

## B2 (verify, colours, pace)
- Hide hooks (Default 5): JP at window.entry 0xA2E6 (the message / text box drawer, 13 callers: phase start, game over, the end message 0x9AD5, menus) and clear.entry 0xA556 (the whole-screen clear at 0x9551, the start of a phase) to e_hidew / e_hidec: sprites 0-63 off, then the displaced PUSH IX / PUSH BC or LD HL,screen; R handed back (DELTA_H 118, verify IDENTICAL). Recording: the windows at frames 262, 330, 507, 40871 and the clear at 326; only the end message (40871) comes with figures on show (the last commit 40869), so unit cases show sprites 0-63 first (hooklib.hide_cases, 12 cases).
- Colours (standing answer 4, measured over all 41776 frames, scratch probe of every committed figure pixel against the screen ink at that moment): figures paint no attribute and take the ink of the room cell, and 40% of figures (21914 of 54112) span cells of more than one ink at one moment (mostly white / bright white). Rule: the one ink (+ bright) of every cell in the figure's box at the commit, else the figure's most common on-screen colour: white for both figure types (player 72.0% white, 12.0% bright white, 7.2% green; enemies 73.6% white, 18.5% bright white). Pixels whose sprite colour equals the original's ink: 78.9% (the B1 tile-middle rule: 78.3%). Sprite palette: ink + 8 * bright, offset per sprite.
- Colour uncertainty (owner 2026-12-20: record it; a user alters it after testing): the figures (white, palette offset 7) use the Next's RGB333 dark white 0xB6 (182 a channel) where the Spectrum picture shows 205, so the look pictures show them slightly greyer; the exact on-board shade is unconfirmed until tested on a Next. To change it: asm/rex_hooks.asm, table `colours:` in `setup` (one RRRGGGBB byte per palette offset, ink + 8 * bright: offset 7 = white, 15 = bright white), then `python tools/asm2profile.py rex`; the multi-ink figure colour is `MULTI_INK` (asm) and `MULTI_INK` in nexclash/rex.py.
- Default 1: met: every plot of 0xB296 becomes sprites (hook at its entry); callers run in the recording 0x96CD, 0x972D, 0xBD0E; 0x9BF0 never runs in it (covered by the entry hook, unproven by the recording).
- Default 2: met: scenery, HUD, score, text and shots stay on the ULA (the copier and every other writer run unchanged).
- Default 3: met: sprites are numbered in plot order (player, then enemies), so later plots are in front as the original's later OR.
- Default 4: met: Colours line above (on-screen ink at that moment, white when the figure spans more than one ink).
- Default 5: met: hide_sprites (asm) from the hide hooks above; the next commit shows the figures again.
- Visible colour cells (visiblecheck.report in auto): method: attribute bytes each plot and commit event writes, original and hook build; cells checked 7441 (2000 frames); still a figure colour 0; original 0, because the plotter 0xB296 ORs pixels into the back buffer only: a figure takes the room cell's ink, no cell ever holds a figure colour.

## Results
- auto --quick 2000: plain + sprites boot OK; verify IDENTICAL (1947 plots, 348 commits, 81940 sprite pixels, 410 colour sets); unit 24 + 12 hide cases PASS; negatives 5 caught (sprites never shown, figures left in the buffer, R not handed back, sprites left on over windows, stale pattern cache).
- Pace fix full verify (2026-12-20, `selftest.py --game rex --verify`, 41776 frames): IDENTICAL (54300 plots, 9671 commits, 2753172 sprite pixels), unit PASS, 5 of 5 negatives caught; build rex_sprites.nex 36830e0a. Look: old (b74a1872) and new hooks from the same states, sprite pixels and palette offsets equal after all 63976 hooks and at every frame end (run folder pacefix/rex_pace_compare.py; a stale-cache build differs there).
- Hardware risks: not run on a Next (JNext only): hooks switch to 28 MHz and back (NextReg 7), map the state page at MMU slot 0 (NextReg 0x50) with the game running DI, use the sprite clip window (NextReg 0x19) and write patterns through port 0x5B into slots the last commit does not show; the colours are the RGB333 palette set at start-up.

## Pace
- Pace start: 4 then Y then 0
- Pace pass: 0xA432
- Pace keys (none: the default K:LEFT,K:FIRE): Sinclair mode does not read the Kempston port, so the held keys leave the figure still; tried 2026-12-20 in the look capture: held `6,0` (Sinclair 1) and the Kempston start `2 then Y then K:FIRE` both gave 0 passes of 0xA432 by frame 1200 (held fire keeps the game from starting), so no `- Pace keys:` line.
- Start keys (read, B2): the title menu reads 0xF7FE bits 3-0 (keys 4 Sinclair, 3 cursor, 2 Kempston, 1 define, 0xDAFC-0xDB24); 4 sets the Sinclair 1 row 0xEFFE (0xDF20), whose fire is key 0 ("press fire to begin"); between them the game asks "CONFIRM SINCLAIR Y/N" (seen in the 2026-12-20 look pictures), so Y comes before 0: with `4 then 0` the original never ran 0xA432 (0 passes at frames 300-1200) and the look parked on "no sprite at any moment"; with Y, 38/115/192 passes and sprites at 600-1200. Pace pass: the copier 0xA432 runs once a pass.
- Before the pace fix (B1 design, replay 2000 frames, 3.5 MHz-equivalent T, hooks at 28 MHz): e_commit expanded every tile from the 1-bit graphic each pass, 19,471 T a call; e_plot 434 T over the original a call; emulator (JNext 1.4.26, `bulkmode emupace`, 600 updates, probe 0xA432) ratio 0.887 (all +12.7%, worst 20-update window +17.8%, hook time 9.9% of the build's time). B2 parked on it.
- Pace fix (2026-12-20, owner: "fix the toolkit faults first, then unpark the four"): pattern cache (card optimise.pattern-cache). A tile's image is fixed by its key (graphic address, mirror, tile column, tile row, height, width): the graphics 0x8198-0x9240 never changed over all 41776 frames (probe), 341 distinct tiles in 109,977. All 128 4-bit slots: 8 sets of 16 (set from the address and tile), a hit only places the sprite, a miss expands into the set's longest-unused slot of age 2 or more (never one the last commit or this one shows; V_FORCE counts any other, 0 over the recording). Misses 3.8% (replay simulation). e_commit 19,471 -> about 4,700 T a call (e_plot unchanged).
- Pace (emulator, same meter, 2026-12-20, two runs, the same): ratio 0.961: all +3.81%, quiet +2.64%, busy +4.04%, worst window +5.36%; 12.61 against 13.07 updates a second; hook time 2.35% (worst second 3.46%).
- Speed revisit (owner 2026-12-20: 0.95 is the minimum and a build below 1.00 is flagged to be revisited): measured 0.961. Left: e_plot's fixed cost (about 40% of hook time, 5-7 calls a pass) and about 1.1 ms an update the meter counts as penalty but not as hook time (penalty 2.97 ms, hook 1.88 ms an update); candidates: fewer hook entries (one commit-side pass over the game's object lists instead of a hook a plot), the commit's hit path (lookup and attribute writes), the copier as a DDMA copy.
- Blitter evaluation: CPU (before the cache): 255 pattern bytes a frame (worst 2,304) in blocks of 128 (one 4-bit 16x16 pattern), each byte expanded from the game's 1-bit graphic through a nibble table, which DMA cannot do (it moves bytes, no bitmap expansion: docs/DDMA.md 12-25), below the crossover; candidate: the game's own copier 0xA432 (5,040 bytes a pass in 168 rows of 30, LDI at 16 T: about 80,000 T a pass) as one 2D DDMA copy, estimated saving most of that; not built here (owed, core 3.03.00 gate and the CPU copier as fallback).

## Lessons
- [local: first build matched; no approach failed in this stage] failed: none
- [card patch.scratch-redirect §Contract] worked: NOP the plotter's buffer store (same flags and registers) plus a record hook at entry and a commit hook at the copier tail; the verifier compares sprite pixels with figures rebuilt in Python from the plot arguments, which caught all three planted faults.
- [tool nexclash/rzx.py] process: the replay's 128K memory (skoolkit pagingtracer.Memory) cannot be sliced; join its 4 slot arrays (memory.memory[0..3]) for a 64K copy per event.

- [tool nexclash/hooklib.py] worked: hide hooks at the window drawer and the screen clear proven by hooklib.hide_cases with sprites 0-63 shown first: the recording opens 4 of its 5 windows / clears with no figure on show, so a verify-only negative could not catch a missing hide.
- [local: colour rule measured over the whole recording] failed: B1's ink under each tile's middle matched 78.3% of figure pixels; 40% of figures span more than one ink at a moment (white / bright white rooms); the box rule (one ink, else white) matches 78.9% and follows standing answer 4; cost one probe run; earlier sign: rooms mixing bright and plain cells.
- [tool tools/mkrecord.py] process: mkrecord's rebuild runs the engine's auto without a recording: an auto that fails with no recording blocks the record ("the rebuild failed"); stale generated views fail it too until `python -m nexclash.records views` runs.
- [card optimise.pattern-cache §Contract] failed: B1's commit expanded every tile from the 1-bit graphic each pass (19,471 T a commit, emulator pace 0.887); earlier sign: the replay's 7% estimate (the emulator showed 12.7%). worked: a set-associative cache over all 128 4-bit slots keyed by graphic address and tile (3.8% misses, no slot on show overwritten), commit 4,700 T, pace 0.961; proven by old and new hooks from the same states over all 41776 frames (sprite pixels and palette offsets equal) and a stale-cache negative (a key without the tile).
- [tool nexclash/finproof.py] failed: B3's first finish proof (5 windows of 400-500 frames) failed the engine's auto: the window-hide control needs a hide state, which only window 1 holds, and auto required one per recording; the colour check counted a sprite of a figure wholly outside the copier window (no pixel shown, MULTI_INK); the first stale-cache control (hit test on the address only) bit in 18 of 9671 commits, since the set hash already holds the tile. worked: hide cases and controls counted over all recordings, the colour check on sprites with a shown pixel, and a stale control whose key leaves out the tile (set and hit test from the address), caught in every window; cost one B3 attempt.
- [local: start keys from the title menu code] failed: reading the menu code gave `4 then 0` and missed the Y/N confirm prompt; the look pictures (the title with "CONFIRM SINCLAIR Y/N" at every moment) showed it; earlier sign: identical before/after pictures at all four moments.
- [local: 0x9F9B is gated by flag 0xA1F8, a one-shot flush] failed: the old note called it a per-shot list; name routines from their gate, not their data shape.

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [none: no attempts lost to a toolkit mistake]
- environment: [local: release zip checkout and scan usage] the batch checkout was the 1.2.0 release zip (no .git, no bulk mode); A1 re-cloned v1.3.0 and restored the A0 files by hand. scan --range on C000-FFFF of a 128K snapshot needs bankN: and fails with a traceback, not a usage line; the A1 page does not mention it.
- hand-rolled: [none: no missing command]
- scratch: [local: colour and gap probes kept out of the repo] B2 measured colours and hide points with two scratch replay probes (every committed figure pixel against the screen ink; commit gaps and window calls)
- retries: [doc docs/BULK.md §The bulk look (B2)] B2: the check parked on "start keys needed" (no `- Pace start:` line); only docs/BULK.md names it, not the B2 page or the template, and an unpark needs the owner's words.
- retries: [tool tools/mkrecord.py] B2: mkrecord stopped on "STATUS.md is out of date" (generated views) until `records views` ran, though the page says not to commit the views.
- retries: [tool tools/bulkmode.py] B2: the look parked on "the sprite build showed no sprite at any moment" when the start keys never left the title (0 passes of `Pace pass` at every moment, all eight pictures the same title screen); the dry run did not catch it because a 128K snapshot is refused there (TOOLKIT_FAULTS.md).
- retries: [local: negatives reach the plotter late] B1: negative controls over the first 300 frames never reach this game's plotter (first plot after about 1000 frames): run them over the quick frames.

## Technique use
- patch.scratch-redirect: used: applied in B1 (stores NOP, record + commit hooks); verify IDENTICAL over 2000 frames.

## Lesson use
- lesson.back-buffer-displayed-frame: used: read (survey list), applied in the B1 plan (sprites placed after 0xA432).

## Stage log
- stage 0 (A0): survey of 15706 frames, GATE OK, 1 machine-played call.
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-19 A1 (bulk, Claude Code Opus): back buffer writers scanned, plotter 0xB296 read, card patch.scratch-redirect.
- 2026-12-20 B1 (bulk, Claude Code Opus): sites table, hooks, engine; auto --quick 2000 PASSED (boot OK both, verify IDENTICAL, unit PASS, 3 negatives caught).
- 2026-12-20 B2 (bulk, Claude Code Opus): hide hooks (Default 5), colour rule (standing answer 4, measured), visible-colour report, pace and blitter numbers, record.
- 2026-12-20 stage B3 (pace fix (pattern cache, 0.961), owner look recorded, full verify, hand-in).
