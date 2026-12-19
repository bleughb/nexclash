# Game Over (Imagine / Dinamic, 1987, 128K, both worlds)

## Next session
Stage: 4 (hardware). Hardware: untested. v1.1 published as .nxc 1.1 (2026-11-08, nxc repo d622047) after the owner played it in JNext: Enhanced colours (menu, off by default) with a backdrop that comes on with it and a "Backdrop off" line; the default's plot windows now come from what each plot draws. v1.0 (nxc 388fd7d) was default only.
Inputs: Game Over (1987)(Imagine)(128K)[re-release].z80, MD5 e1c2ff3cfbd4f6f5a84034d57b666acf; loading screen `game_over_loading.scr` beside the snapshot (from the same re-release's 48K-128K tape, block 2, MD5 3cdb0cbb), staged by the record, never in this repo. Enhanced also needs the player's own Spec256 sets `Game Over (Part 1) (English).256` (MD5 a09c3862) and `Game Over (Part 2) (English).256` (MD5 e15865a5) beside the snapshot (record rework "enhanced"); `game_over_art` makes the colour tables from them at build time. Never in this repo.
Build: 1.4 (a release candidate; "1.4: Painted scenery" below): `nexclash.py auto` writes `NAME_sprites.nex` (15eb0de4) and, with the screen beside the snapshot, `NAME_sprites_loading.nex` (8eef81ec), and the same with Painted scenery's line alone (`NAME_painted_loading.nex`, 57dac832; the patch's rule refuses it without Enhanced). With `NEXCLASH_GAME_OVER_ENHANCED=1` and the sets it also writes `NAME_enhanced_loading.nex` (e5fa1c95, `--colours Enhanced`) and `NAME_enhanced_painted_loading.nex` (522dbce0, `--colours Enhanced --toggle "Painted scenery"`), the same without the screen, and the picture pack `game_over.nxb`. `NEXCLASH_PACK_PATH=c:/...nxb` makes a test build with its pack path written in. Until 1.3 the builds were the published patch's (`nxc.py PATCH GAME --bare`), with an `_enhanced_nobd` build for the Backdrop off line.
Checks: `selftest.py --game game_over --verify`: the six recordings with R, ABI cases, 9 broken builds; the rework replays three of them on Enhanced with the backdrop against an independent picture model, its ABI cases and 15 broken builds. Pace, soak, flicker, beam audit and real loader are in Evidence, not in the repo.
Pending: hardware checklist; world 2 room changes (below); later rooms, world 1's end and its code screen; cheats (the archive's POKEs do not match this release).

## Facts
- A true 128K release: AY music from the ISR (no beeper), world 1 code stored in bank 4 (offset +0x5C6), world 2 in bank 6; a swap copies it into 0x8000+. So sites go in the live code and both images. World 2 drawing sites are world 1's +0x28.
- Rendering model: back-buffer composer. Clean bitmap 5DC0, attributes 6AE0; work bitmap 6CA0 (112 rows x 30), attributes 79C0; restore then plots then copy (AF4B / AF73 entries). Screen RAM is never read by the game (only the CLS LDIR).
- Clash: B47E paints a figure's whole box in the work attributes, ink only: scenery in the box changes colour (2-3% of scenery pixels). B47E = RET: plots that do not paint (pillars in front).

## Decision
The owner's standard: the original look with colour clash removed. No figures on sprites: plots overlap in the game's own order, and scenery is drawn over them.
- ULA bitmap = the original's, every byte. Attributes shown = the clean buffer (one operand at the copy).
- Layer 2 overlay (double buffered, published with the copy, below the play area): each painting plot writes its ink pixels in the figure's colour and index 254 (also transparent) on opaque mask pixels; a non-painting plot punches. AF06's attribute block (the barrel) recolours 254 to its paper and ink to its ink.
- Original plot, restore and copy bodies run whole at 28 MHz in K windows (hlib_pace) which pay for the overlay; since 1.1 a plot's window comes from what it draws (rows, columns, width, shift), fitted to JNext's timing of the original within 0.1%, and scene changes tick the overlay's debt; hlib interrupt time in a window is waited out (isr_extra) so the beat with the frame does not move the pace.
- CPU clear, no DMA: interrupts stay on (AY tempo) and a DMA burst can lose an /INT; the budget is ample.

## Enhanced
Layer 2 full screen, double buffered, over the unchanged ULA: figures, scenery, frame, panel and text, one byte a pixel from the English sets, matched by content: 95 of 95 plot records in each world, all at the sets' addresses; the font in the sets' colours. Backdrop: world 1's planet and starfield; world 2's stars in rooms 0 to 4 and none from room 5, the sets' own rule. Only behind the scenery.
Departures from the sets: figures keep a black edge where their mask is opaque; colours from 192 up are a fixed nearest colour (the power bar is a paler red); the earth-shake (world 1, BF20) does not shake the picture in Enhanced; the very first menu is in Spectrum colours until the game first prints it.
Until 1.3 the backdrop came on with Enhanced and a "Backdrop off" line took it away (V_BDT). Since 1.4 the backdrop is not in Enhanced: it is the Painted scenery line's, off by default, read from the .nxb picture pack (below). Enhanced alone plays on black; the default look is unchanged. Every option fits a 1MB Next (top bank 47).


## 1.4: Painted scenery from the .nxb picture pack (2026-12-16)
Jon, 2026-12-15: every painted backdrop goes in the game's .nxb, read through the shared reader; the line is Painted
scenery, off by default, greyed out when the pack is missing; Enhanced colours keeps only figures and items. The
worlds' backdrops were Enhanced's, with a "Backdrop off" line, so the line's sense turns round: Painted scenery off
is 1.3's "Backdrop off" on, and 1.3's default look (no options) is 1.4's.
- The pictures are not in any build. Pages 52-59, where 1.3 kept them, are zeros. Bank 38's lower page (page 76, at
  slot 7 while it runs) holds the shared reader (asm/lib/nxb_reader.asm, NXB_MAXE 8, its buffer page 52) and this
  game's job (pk_on, nxb_job, pk_read). The set-up calls `nxb_run` once, with Enhanced, before the game starts: if
  pk_on is set (the Painted scenery line) and the pack is there, world 2's entry (kind 0, number 2) is read whole into
  pages 52-55, its CRC-32 and length (32,768) checked, and copied to 56-59; then world 1's into 52-55. V_BDP1 /
  V_BDP2 in the hook page name a world's pages only once they hold its picture; Enhanced draws a backdrop only from
  those. Any failure: that world on black, the game plays. Nothing is read in play.
- V_BDT is 1 in every build (the 1.3 code still reads it); the rule `Painted scenery needs Enhanced` is the patch's,
  so the key turns Enhanced on with it.
- The path is the page's offset 1024, INF1 `nxb=game-over-1987 game-over.backdrops.1 1 38:1024`: a loader that knows
  picture packs writes it. A release build carries none; `NEXCLASH_PACK_PATH=c:/...nxb` makes a test build that
  carries one.
- The pack: game_over.nxb, .nxb 1.0, 2 entries (part 1 and part 2: world 1's red planet and starfield, world 2's
  stars), codec nxc.layer2-256x128@1 (a 256x128 Layer 2 picture as it is, one byte a pixel, 32,768 bytes; new),
  fits game-over.backdrops.1, written by nxb.build / nxb.declare from the same pages 1.3 built, so the pictures are
  1.3's byte for byte.
- The recipe (.nxcr): the palette, both worlds' fonts and every plot record (enhanced-palette, part-N-font,
  part-N-plot-*) editable both ways; the two backdrops as pending assets (part-N-backdrop, nxcr.pack-entry@1), read
  both ways by nexclash/recipe_codecs.py (the new nxc.layer2-256x128@1). `NEXCLASH_ASSETS_FROM=FOLDER` builds every
  option and the pack from an export.

Results, 2026-12-16:
- Builds (`NEXCLASH_GAME_OVER_ENHANCED=1 nexclash.py auto ... --no-record --nex`, no path): default 8eef81ec,
  Enhanced e5fa1c95, Enhanced with Painted scenery 522dbce0 (the _loading builds), all boot OK in the simulator.
- Replay (`... --rzx w1full.rzx --rzx w1b.rzx --rzx w2full.rzx`): the three recordings on the default, on Enhanced
  and on Enhanced with Painted scenery's pictures read, 81,291 frames, 329,062 hooks with R, 17,472 Layer 2
  pictures and 316,428,930 pixels against the independent model (with the backdrops where the pack put them):
  IDENTICAL, the same counts as 1.3's run; unit 1,120 ABI cases; 15 of 15 broken builds caught; ROM paths
  COMPLETE; Result PASSED. The verified builds are the ones above, byte for byte.
- The pack read at start-up: 17 set-up cases on a model card through the shared reader's own code PASS (among them
  both worlds; either entry spoilt; no pack; another game's pack, fit or codec; one world alone; an entry a byte
  short or long; a damaged header; the line off; no path; the line without Enhanced); 5 of 5 readers with a fault
  caught. The read adds 1,556,812 instructions, 8,184,610 T-states (292.3 ms at 28 MHz, card time apart) and 13 card
  calls to the start-up, before the game's menu; none in play.
- Pack: 66,080 bytes, 2 entries, SHA-256 e32bc6f3828a2e59e177000f39f846f6d0b852afcc00f198dabdd9dd3f6f8b2c.
- The 1.4 candidate (nxc.py make as for 1.3, then INF1 `nxb`, then PAK1:
  evidence/2026-12-16-nxb-game-over/make_release.py) passes jattree/nxc/tools/nxcr_check_release.py (4 views, 195
  exports). With nxc main's nxc.py: default, Enhanced and Enhanced with Painted scenery equal the toolkit's builds;
  Painted scenery alone is refused by the rule.
- Round trip: 197 assets exported (195 through NXC Workbench's worker, 2 pending), all read back unchanged, rebuilt:
  .nxc, .nxb and .nfo the same byte for byte. Edits reach the build: a backdrop pixel changes only world 1's entry, a
  plot pixel and a palette colour change the .nxc.
- OverSpec under NextZXOS 26.11a, test build, Painted scenery on, world 1 played: with the pack both worlds' pictures
  in pages 52-59 equal to the pack's entries, the red planet behind the play; pack missing, Enhanced on black; world
  1's entry damaged, world 1 on black and world 2's picture read; another game's pack refused, on black. Card reads
  end before the game's menu in every case (the reader's two entries at frames 2228-2240 of 2667); none in about
  1,750 frames of play. The candidate with nxc main's loader: lists and plays, Enhanced on black (no path).
  Repeated on the final kits (the pack, and the candidate with nxc main's loader): the same; the entries at frames
  2214-2226, the game's menu at 2635.
- `selftest.py --game game_over` and `--game game_over_ed0b9f53` rebuild every output; doccheck passes. Not played on
  a Next. The stamp is owed: a maintainer runs `python selftest.py --game game_over --verify --stamp`.

## Known issues
- World 2 room changes run up to 6.7% long in the default (about 2 frames) and the next pass is faster; Enhanced within 1%. One 20-update stretch of +4.94% (default, world 2, seed 2) not explained. Whole runs -0.4% (1.0: -1.1 to -1.8%).
- Scene changes in world 1: up to +3.3% default, +5.9% Enhanced (about 1 frame).
- A plot the game makes without painting is treated as scenery in front, so it stays in the cell's colour, as in the original.
- JNext counted 1 interrupt lost in 3,753 frames in one world 1 run and none in the other five; the original lost none. Cause not found. AY writes stay within 3.5% of the original's over each run.

## Evidence (review run runs/game_over/release-20261108, JNext 1.1.104; emulator and simulator only)
Pace, `nexclash.pace` against the original on a 128K machine, game state in lockstep; negative = faster. The fixture stops the ISR stepping the RND seed (BA58 INC HL made NOP) in both, test copies only.

| Scene | Seed | Updates | All | Quiet third | Busy third | Worst 20 updates |
|---|---:|---:|---:|---:|---:|---:|
| World 1 | 1 | 800 | -1.06% | -2.21% | -0.20% | +2.26% |
| World 1 | 2 | 300 | -1.12% | -1.95% | -0.45% | +0.83% |
| World 1 | 3 | 720 | -1.25% | -2.23% | -0.33% | +1.56% |
| World 2 | 1 | 340 | -1.29% | -0.64% | +0.60% | +2.97% |
| World 2 | 2 | 540 | -1.50% | -2.78% | +0.43% | +4.53% |
| World 2 | 3 | 640 | -1.75% | -3.42% | -2.89% | +35.02% |

K windows: plot 103/16 in world 1, 100/16 in world 2, restore and copy 118/16. Soak, 15 emulated minutes a world: no freeze, loop or crash. Flicker: out of step 0, one-frame transients 0 in both worlds. Publication: 874 Layer 2 flips, 0 inside the play rows; without the beam wait 322 of 808, so the check can fail. Real .NEXCLASH loader on a private NextZXOS 26.11 card copy: output equal to nxc.py, reaching play. Loader SHA-256 4e063f60. The shifted-picture path (BF20 set) was reached by a test poke and looked at, not replayed.

v1.1 review run (runs/game_over/release-20261108b): whole runs default -0.4 to -1.05%, Enhanced -1.3 to -2.2%; quiet and busy thirds within about 2% except Enhanced world 2's busy thirds, up to -2.33% (faster). Replay on the exact builds in all three modes, 81,291 frames, 329,062 hooks with R, failures none; negatives 9/9 default, 15/15 in each Enhanced mode; soaks, flicker and the real loader equal to nxc.py. 1 interrupt lost in 2,232 frames (Enhanced, world 2), the game's own DI sections in its sound code, as in Army Moves.

## Hardware checklist
Nothing has run on a Next. To check: Layer 2 timing and the beam wait (JNext's so far); the clock and the AY tempo in play; world 2's pace on long passes; both worlds through the real loader; 1MB Next (top bank 47).

## Technique use
- patch.pace-limiter: used: plot, restore and copy run whole at 28 MHz inside K windows, the plot's per world.
- patch.preserve-r: used: R compared at every hook and in the ABI cases.
- patch.restore-speed: used: the caller's clock restored after every hook; a negative catches it.
- patch.whole-altrom-image: used: Sinclair's 48K ROM as the whole alt ROM.
- patch.display-atomic-switch: used: the Layer 2 flip happens below the play area, checked by the beam audit.
- verify.update-locked-pace: used: lockstep pace runs on the test fixture.

## Lessons
- [local: lockstep fixture] A test-only fixture (BA58 INC HL made NOP, the ISR's RND seed step) gives lockstep pace runs.
- [local: pace windows] A pace window with interrupts on saves the handler's time, and FRAMES counts them; hlib interrupt time in a window is waited out so the beat with the frame does not move the pace.
- [kb lesson.auto-snapshot-class-detector: detector input] The first draft of the detector read `.banks`, which only the converter's snapshot class has: auto's skoolkit snapshot never matched. The published bytes were not affected. Detect on `.memory` for that class.
- [kb lesson.published-build-steps-in-engine: reserved top page] The default lists zero banks up to Enhanced's top page; the constant for a build without the sets (83) was above the sets' real top (75), so main's default differed from the published one by four empty banks. It is 75 now, and the default builds without the sets.
- [local: this game's pack job] Two 32K pictures through the shared reader with its buffer in the pictures' own pages: world 2 read into 52-55 and copied to 56-59, then world 1 into 52-55; V_BDP names a world's pages only once its picture passed, so a damaged entry leaves that world alone on black (demonstrated: the model card's spoilt cases and OverSpec's damaged entry). Army Moves 1.3 uses the same job.
- [local: this engine's _verify wrapper] verify() returns the states only with collect=1; the pooled wrapper unpacked three values from every mode and failed when the first long replay ended, after an hour. A --quick run through the whole pooled path (replays, unit tests, negatives) before the long run catches that in minutes.

## Lesson use
- [none: 1.4 read no shared lesson; the pack job follows docs/formats/NXB.md and 3D Stock Car 1.2]

## Friction
- reuse: [none: the shared pace and hook libraries were enough]
- retries: [local: pace windows] K was swept per world (final-K100 kept as the run before d06b37d).
- environment: [none: the pilot venv and references were enough]
- hand-rolled: [local: review scripts] Pace, soak and loader runs were driven by scripts in the review run, not the toolkit.
- scratch: [local: review run] Its work folder stays in private evidence.

## Stage log
- 2026-11-03 First report blocked: figures as hardware sprites did not suit the scenery drawn over them.
- 2026-11-08 Stage 3: Layer 2 overlay, proofs; owner played it; .nxc 1.0 published (nxc 388fd7d).
- 2026-11-08 Upstream: `auto`, registration and record added; the engine bytes are the published ones, MD5 66d81454.
- 2026-11-08 v1.1: Enhanced and backdrop, plot windows from what each plot draws; .nxc 1.1 published (nxc d622047); main rebuilds default cb0c403d, Enhanced 548bf3db, Backdrop off b7c17340.
- 2026-12-16 v1.4 (release candidate, not published): the worlds' backdrops move to the .nxb picture pack; Painted scenery replaces Backdrop off; default 8eef81ec, Enhanced e5fa1c95, Enhanced with Painted scenery 522dbce0.
