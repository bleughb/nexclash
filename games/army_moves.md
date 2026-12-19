# Army Moves (Imagine / Dinamic, 1987, 128K, both parts)

## Next session
Stage: 4 (hardware). Hardware: untested. v1.1 published as .nxc 1.1 (2026-11-08, nxc repo d622047) after the owner played it in JNext: Enhanced colours (menu, off by default) with a backdrop that comes on with it and a "Backdrop off" line. v1.0 (nxc 388fd7d) was default only.
Inputs: Army Moves (1987)(Imagine)(128K)[re-release].z80, MD5 9c14e2564e3f9956ff6ff973dac77537; loading screen `army_moves_loading.scr` beside the snapshot (the block named army0 on the same re-release's .tap, MD5 288afbcd), staged by the record, never in this repo. Enhanced also needs the player's own Spec256 sets `Army Moves (Part 1) (English).256` (MD5 cff317d2) and `Army Moves (Part 2) (English).256` (MD5 b8f4aa91) beside the snapshot, and Spec256-Games' palette `spec256-palette.pal` (MD5 b095dc99, licence not established, the file Booty uses) beside them (record rework "enhanced"); `army_moves_art` makes the colour tables from them at build time. Never in this repo.
Build: 1.3 (a release candidate; "1.3: Painted scenery" below): `nexclash.py auto` writes `NAME_sprites.nex` (339146b3) and, with the screen beside the snapshot, `NAME_sprites_loading.nex` (2c74cfb0), and the same with Painted scenery's line alone (`NAME_painted_loading.nex`, 7344b105; the patch's rule refuses it without Enhanced). With `NEXCLASH_ARMY_MOVES_ENHANCED=1` and the sets it also writes `NAME_enhanced_loading.nex` (0a764c8e, `--colours Enhanced`) and `NAME_enhanced_painted_loading.nex` (9bd94a9c, `--colours Enhanced --toggle "Painted scenery"`), the same without the screen, and the picture pack `army_moves.nxb`. `NEXCLASH_PACK_PATH=c:/...nxb` makes a test build with its pack path written in. Until 1.2 the builds were the published patch's (`nxc.py PATCH GAME --bare`), with an `_enhanced_nobd` build for the Backdrop off line.
Checks: `selftest.py --game army_moves --verify`: the four recordings with R, ABI cases, 10 broken builds; the rework replays two of them on Enhanced with the backdrop against an independent picture model, its ABI cases and 18 broken builds. Pace, soak, flicker, beam audit and real loader are in Evidence, not in the repo.
Pending: hardware checklist; Enhanced part 2 room changes (see Known issues); phases past the fourth, the rest of part 2 and natural completion.

## Facts
- A true 128K release: AY music from the ISR, part 1 code in bank 4 (offset +0x6A0), part 2 in bank 6, up to 0xA1FE; the plotter above that is never swapped.
- Same library as Game Over. Clean bitmap 6B90, attributes 77C0; work bitmap 5DC0 (104 rows x 30), attributes 69F0.
- Clash: A36C = RET in most plots: figures take the cell's ink (the jeep goes red over the bridge, jets blue over the sea); painted plots (A36C = FD) change scenery around them.

## Decision
As Game Over: original bitmap on the ULA, clean attributes, ordered double-buffered Layer 2 ink. New here: an unpainted part 1 figure (graphics C000..D3FF) draws in the sky's ink, the colour it has in the open; unpainted scenery plots (clouds, mountains, islands) and part 2's unpainted items punch.
The copy's DE at return differs (attributes last): the hook restores it. Direct screen clears (BA84, with HL on the screen) hide the overlay. A460 is the copy reversed: the game captures the screen into the clean buffer (title text and logo, each part's start). Attributes on the screen differ from the original's only in cells painted at the last copy, so a hook at the capture puts those back from the work buffer first; V_CAP says whether the last copy's work is still what the original's screen holds.

No DMA here: the overlay is cleared and drawn by the CPU, interrupts stay on for the AY tempo, and a DMA burst could lose an /INT; the windows have room for it.

## Enhanced
Layer 2 full screen, double buffered, over the unchanged ULA: every figure, all the scenery and the panel's labels, one byte a pixel from the English sets, matched to this release's graphics by content (part 1: 69 of 71 records; part 2: 85 of 87). Part 1's scrolling rows are a ring. Backdrop: part 1's sky and clouds, part 2's jungle; only behind the scenery, never on title or text screens.
Departures from the sets: panel digits and text stay ULA text through a green-tinted ULA palette; the title logo (a different logo in this release) keeps the Spectrum colours; POINTS and PHASE are drawn from this release's bits in the FUEL label's two colours; figures keep a black edge where their mask is opaque; colours from 192 up are a fixed nearest colour; part 2's backdrop is a steady jungle (the set switches it with a game variable).
Until 1.2 the backdrop came on with Enhanced and a "Backdrop off" line took it away (V_BDT). Since 1.3 the backdrop is not in Enhanced: it is the Painted scenery line's, off by default, read from the .nxb picture pack (below). Enhanced alone plays on black; the default look is unchanged. Every option fits a 1MB Next (top bank 47).


## 1.3: Painted scenery from the .nxb picture pack (2026-12-16)
Jon, 2026-12-15: every painted backdrop goes in the game's .nxb, read through the shared reader; the line is Painted
scenery, off by default, greyed out when the pack is missing; Enhanced colours keeps only figures and items. The
parts' backdrops were Enhanced's, with a "Backdrop off" line, so the line's sense turns round: Painted scenery off is
1.2's "Backdrop off" on, and 1.2's default look (no options) is 1.3's. Built as Game Over 1.4 (same library, same
reader job).
- The pictures are not in any build. Pages 52-59, where 1.2 kept them, are zeros. Bank 37's lower page (page 74, at
  slot 7 while it runs) holds the shared reader (asm/lib/nxb_reader.asm, NXB_MAXE 8, its buffer page 52) and this
  game's job (pk_on, nxb_job, pk_read). The set-up calls `nxb_run` once, with Enhanced, before the game starts: if
  pk_on is set (the Painted scenery line) and the pack is there, part 2's entry (kind 0, number 2) is read whole into
  pages 52-55, its CRC-32 and length (32,768) checked, and copied to 56-59; then part 1's into 52-55. V_BDP1 /
  V_BDP2 in the hook page name a part's pages only once they hold its picture; Enhanced draws a backdrop only from
  those. Any failure: that part on black, the game plays. Nothing is read in play.
- V_BDT is 1 in every build (the 1.2 code still reads it); the rule `Painted scenery needs Enhanced` is the patch's,
  so the key turns Enhanced on with it.
- The path is the page's offset 1024, INF1 `nxb=army-moves-1987 army-moves.backdrops.1 1 37:1024`: a loader that
  knows picture packs writes it. A release build carries none; `NEXCLASH_PACK_PATH=c:/...nxb` makes a test build
  that carries one.
- The pack: army_moves.nxb, .nxb 1.0, 2 entries (part 1's sky gradient and clouds, part 2's dark jungle), codec
  nxc.layer2-256x128@1 (a 256x128 Layer 2 picture as it is, 32,768 bytes; Game Over 1.4's), fits
  army-moves.backdrops.1, written by nxb.build / nxb.declare from the same pages 1.2 built, so the pictures are
  1.2's byte for byte.
- The recipe (.nxcr): the palette and every plot and tile record (enhanced-palette, part-N-plot-*, part-N-tile-*)
  editable both ways; the ULA's 16 colours (ula-colours, new codec nxc.next-palette-8@1) and the two backdrops
  (part-N-backdrop, nxcr.pack-entry@1) as pending assets, read both ways by nexclash/recipe_codecs.py.
  `NEXCLASH_ASSETS_FROM=FOLDER` builds every option and the pack from an export. Since 2026-12-16 nxcr.create masks
  a pending asset's spans too: ula-colours (bank 10, 16 bytes) in both Enhanced views, so nxc takes an edit of it.

Results, 2026-12-16:
- Builds (`NEXCLASH_ARMY_MOVES_ENHANCED=1 nexclash.py auto ... --no-record --nex`, no path): default 2c74cfb0,
  Enhanced 0a764c8e, Enhanced with Painted scenery 9bd94a9c (the _loading builds), all boot OK in the simulator.
- Replay (`... --rzx p1full.rzx --rzx p2full.rzx --rzx p1cheat.rzx --rzx p2cheat.rzx`): the four recordings on the
  default, on Enhanced and on Enhanced with Painted scenery's pictures read, 121,839 frames, 190,334 hooks with R,
  23,394 Layer 2 pictures and 392,313,149 pixels against the independent model (with the backdrops where the pack
  put them): IDENTICAL, the same counts as 1.2's run (p1cheat replayed from each start's own snapshot, as the
  engine does); unit 1,568 ABI cases; 18 of 18 broken builds caught; ROM paths COMPLETE; Result PASSED. The
  verified builds are the ones above, byte for byte.
- The pack read at start-up: 17 set-up cases on a model card through the shared reader's own code PASS (as Game
  Over's: both parts; either entry spoilt; no pack; another game's pack, fit or codec; one part alone; an entry a
  byte short or long; a damaged header; the line off; no path; the line without Enhanced); 5 of 5 readers with a
  fault caught. The read adds 1,589,779 instructions, 8,184,704 T-states (292.3 ms at 28 MHz, card time apart) and
  13 card calls to the start-up, before the game's menu; none in play.
- Pack: 66,080 bytes, 2 entries, SHA-256 27d3abcb4ccd4fa23fffb795f2837e3e51df4122cd5b8e954fa53b997bc2027c.
- The 1.3 candidate (nxc.py make as for 1.2, then INF1 `nxb`, then PAK1:
  evidence/2026-12-16-nxb-army-moves/make_release.py) passes jattree/nxc/tools/nxcr_check_release.py (4 views, 160
  exports). With nxc main's nxc.py: default, Enhanced and Enhanced with Painted scenery equal the toolkit's builds;
  Painted scenery alone is refused by the rule.
- Round trip: 163 assets exported (160 through NXC Workbench's worker, 3 pending), all read back unchanged, rebuilt:
  .nxc, .nxb and .nfo the same byte for byte. Edits reach the build: a backdrop pixel changes only part 1's entry;
  a plot pixel, a tile pixel, a palette colour and a ULA colour change the .nxc.
- Masks (2026-12-16, evidence/2026-12-16-nxcr-masks): the candidate remade with the fix above, .nxc, .nxb and .nfo
  byte for byte, the .nxcr's set-0 and set-0-1 masks with ula-colours' span. nxc PR #78's nxcr_check_release: 4
  views, 163 exports, 0 pending, no warning (before: ula-colours unmasked in set-0, set-0-1). A ULA colour edited
  through nxcr_preview export / import reaches both Enhanced views and nothing else; the toolkit's build from the
  same export gives the same .nxc byte for byte. The old recipe refuses that edit.
- OverSpec under NextZXOS 26.11a, test build, Painted scenery on, part 1 played: with the pack both parts' pictures
  in pages 52-59 equal to the pack's entries, the sky gradient and clouds behind the bridge; pack missing, Enhanced on
  black; part 1's entry damaged, part 1 on black and part 2's picture read; another game's pack refused, on black.
  Card reads end before the game's menu in every case (the reader's two entries at frames 2222-2234 of 2671); none in
  about 1,750 frames of play. The candidate with nxc main's loader: lists and plays, Enhanced on black (no path).
  Repeated on the final kits (the pack, and the candidate with nxc main's loader): the same; the entries at frames
  2204-2216, the game's menu at 2636.
- `selftest.py --game army_moves` and `--game army_moves_edcf1548` rebuild every output; doccheck passes. Not played
  on a Next. The stamp is owed: a maintainer runs `python selftest.py --game army_moves --verify --stamp`.

## Cheats
Off by default, each tested alone in the simulator (3 seeds x 4,000 frames, same keys with and without): Infinite lives 33067 = 0 and in the stored part 1; Immunity 35741-35744 and in the stored part 1. Lives never fall with either; 4 lost without. Left out: the archive's Jeep doesn't fall and No enemies (no clear result).

## Known issues
- Enhanced, part 2: a new room takes 40 to 55% longer (up to 20 frames for the first), the colour drawing of 100 to 240 tiles; the next passes pay it back (whole runs -0.03 to -0.14%).
- Part 2's small items and bullets the game leaves unpainted still take the cell's ink, as in the original.
- Scenery plots keep the cell's ink, as in the original: the clash removed is figures against scenery.
- JNext counted 3 interrupts lost in 2,734 frames in one part 2 run, 1 in another, none in the other four; the original lost none there. Cause not found. AY writes stay within 2.5% of the original's over each run.

## Evidence (review run runs/army_moves/release-20261108, JNext 1.1.104; emulator and simulator only)
Pace, `nexclash.pace` against the original on a 128K machine, game state in lockstep; negative = faster. The fixture stops the ISR stepping the RND seed (BA58 INC HL made NOP) in both, test copies only.

| Scene | Seed | Updates | All | Quiet third | Busy third | Worst 20 updates |
|---|---:|---:|---:|---:|---:|---:|
| Part 1 | 1 | 640 | -0.61% | -0.93% | -0.39% | +0.31% |
| Part 1 | 2 | 640 | -0.65% | -0.93% | -0.50% | +0.31% |
| Part 1 | 3 | 640 | -0.63% | -0.93% | -0.46% | +0.31% |
| Part 2 | 1 | 800 | -1.24% | -1.79% | -0.88% | -0.27% |
| Part 2 | 2 | 800 | -1.24% | -1.79% | -0.91% | -0.21% |
| Part 2 | 3 | 800 | -1.22% | -1.79% | -0.87% | -0.27% |

K windows: plot 107/16, restore and copy 119/16. Soak, 15 emulated minutes a part: no freeze, loop or crash. Flicker: out of step 0, one-frame transients 0 in both parts. Publication: 613 Layer 2 flips, 0 inside the play rows; without the beam wait 30 of 92, so the check can fail. Real .NEXCLASH loader on private NextZXOS 26.11 card copies: default, each cheat and both, output equal to nxc.py, reaching play. Loader SHA-256 4e063f60.

v1.1 review run (runs/army_moves/release-20261108b): default whole runs -0.59 to -1.08%, worst 20 updates +0.05%; Enhanced part 1 -0.59%, worst 20 updates +0.18%; Enhanced part 2 as in Known issues. Replay on the exact builds in all three modes, 121,839 frames, 190,334 hooks with R, failures none; negatives 10/10 default, 18/18 in each Enhanced mode; soaks, flicker and the real loader (default, Enhanced, Backdrop off, cheats) equal to nxc.py.

## Hardware checklist
Nothing has run on a Next. To check: Layer 2 timing and the beam wait (JNext's so far); the clock and the AY tempo in play; both parts through the real loader; 1MB Next (top bank 47).

## Technique use
- patch.pace-limiter: used: plot, restore and copy run whole at 28 MHz inside K windows.
- patch.preserve-r: used: R compared at every hook and in the ABI cases.
- patch.restore-speed: used: the caller's clock restored after every hook; a negative catches it.
- patch.whole-altrom-image: used: Sinclair's 48K ROM as the whole alt ROM.
- patch.display-atomic-switch: used: the Layer 2 flip happens below the play area, checked by the beam audit.
- verify.update-locked-pace: used: lockstep pace runs on the test fixture.

## Lessons
- [kb lesson.pace-lockstep-fixture: lockstep fixture] Original and build drift apart through the ISR's RND seed; a test-only fixture (BA58 INC HL made NOP in both) keeps whole pace runs in lockstep.
- [local: capture trap] The game captures the screen into its clean buffer at the title (A460, the copy reversed), so the title logo came out grey until a hook put the painted cells back first. Found only by looking at the soak sheet; the replay now fails a build without the repair.
- [kb lesson.auto-snapshot-class-detector: detector input] The first draft of the detector read `.banks`, which only the converter's snapshot class has: auto's skoolkit snapshot never matched. The published bytes were not affected. Detect on `.memory` for that class.
- [kb lesson.palette-origin-and-check: licence of a set's palette] 1.1 committed the Spec256-Games palette as army_moves_palette.json in docs/profiles/ (since removed), byte for byte the palette Booty and Lunar Jetman keep out of the repo (licence not established). It is now a local input beside the sets, MD5-pinned as Booty's; the output bytes are unchanged. Check a palette's origin before committing it.
- [local: the published default reserves Enhanced's banks] From 1.1 the published default lists zero banks up to Enhanced's top page, as the review build made it; its bytes differ from 1.0's with no hook changed, so auto builds the default that way (reserve=True) to match the published patch.
- [local: this game's pack job] Two 32K pictures through the shared reader with its buffer in the pictures' own pages: part 2 read into 52-55 and copied to 56-59, then part 1 into 52-55; V_BDP names a part's pages only once its picture passed, so a damaged entry leaves that part alone on black (demonstrated: the model card's spoilt cases and OverSpec's damaged entry). Game Over 1.4 uses the same job.
- [local: this engine's _verify wrapper] verify() returns the states only with collect=1; the pooled wrapper unpacked three values from every mode and failed when the first long replay ended, after an hour. A --quick run through the whole pooled path (replays, unit tests, negatives) before the long run catches that in minutes.

## Lesson use
- [none: 1.3 read no shared lesson; the pack job follows docs/formats/NXB.md and 3D Stock Car 1.2]

## Friction
- reuse: [none: the Game Over engine was the base, no new shared tool needed]
- retries: [local: a broken build needs its event] The capture negative passed at 900 frames because no capture happened yet; it has its own longer stop. The first full verify desynced on p1cheat.rzx at frame 1948 because auto stripped its later snapshots; those are separate starts, not autosaves, so auto now replays each from its own snapshot when the stripped replay desyncs.
- environment: [none: the pilot venv and references were enough]
- hand-rolled: [local: review scripts] Pace, soak and loader runs were driven by scripts in the review run, not the toolkit.
- scratch: [local: review run] Its work folder stays in private evidence.

## Stage log
- 2026-11-08 Stage 3: engine, overlay and proofs; owner played it; .nxc 1.0 published (nxc 388fd7d).
- 2026-11-08 Upstream: `auto`, registration and record added; the engine bytes are the published ones, MD5 85ba62ef.
- 2026-11-08 v1.1: Enhanced and backdrop; .nxc 1.1 published (nxc d622047); main rebuilds default 1b60bd04, Enhanced c8cb9484, Backdrop off 9825b827.
- 2026-11-09 Spec256-Games' palette moved out of the repo to a local input beside the sets (as Booty's); default 1b60bd04, Enhanced c8cb9484, Backdrop off 9825b827 unchanged.
- 2026-12-16 v1.3 (release candidate, not published): the parts' backdrops move to the .nxb picture pack; Painted scenery replaces Backdrop off; default 2c74cfb0, Enhanced 0a764c8e, Enhanced with Painted scenery 9bd94a9c.
