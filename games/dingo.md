# Dingo (48K, single-screen fruit maze, XOR figures with painted colour cells)

Techniques: `detect.gameplay-screen-readers`, `detect.tracked-unit`, `patch.xor-overlay-keep-ula`, `detect.pacing-structure`

## Next session
Stage: 2 analysis and design done, no build. VERDICT: continue (HARD, difficulty 3): not the attribute-shadow class; the clash is the figures' own colour-cell paint, which nothing reads. Inputs: game.z80 (sha256 8dae39e61295, 39,892 bytes), rec.rzx (sha256 40ab820e62fb, 46,627 frames, human). Start with: the hook table in "## Design" (entry hooks on the five XOR plotters, NOP-equivalent over the 36 attribute stores, sprite commit before the HALT at 0x93D0), then a verify that compares the ULA bitmap and all game RAM against the original every update and the sprite state against a model of the figure state.
Findings not yet lessons: none; every one is in "## Lessons".

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler, resume IM 1 stack return to RAM 0x8FD7), IM 1, DI, I 0x3F, SP 0x5E7B, border 0, BASIC leftover `CLEAR 25000` with USR 32768 (RAMTOP 0x61A8). The plain conversion's tail is at 0x5B00 (survey, short run); the hook areas below come from the whole-recording survey.

## Identity
- Own bytes: `! 2011 BY SOKURAH;TARDIS.DK` at 0xF006, BASIC line "DINGO IS LOADING", help text "DINGO WILL SQUASH TED" (Tardis Remakes 2011). The first screens show the Dingo title pictures. Agrees with the listed title, no mismatch.

## Suitability and coverage (stage 0)
- Machine 48K (no 7FFD, no AY in the survey; port writes are the beeper and border only).
- Moving figures: yes, six at most at one time (see Observations). Clear colour clash: each moving figure paints the 2x2 (3x2 when not cell aligned) attribute cells it stands on with its own colour (monsters 0x43 bright magenta, Dingo and Ted 0x47 bright white), over cells whose own colours are the multicolour fruit and grass tiles.
- Recording: human, 46,627 frames (about 15.5 minutes), enters play at frame 1052 (first player plot) and plays levels 1 to 3 and beyond (the level counter reads 03 by frame 6500). Plotter callers never reached: see Observations.

## Observations (basis; scope: whole recording, 46,627 frames, unless said)
- observed: five XOR plotters, all direct to the screen (no back buffer, no block copy): 0xC13B monsters (4 records, one call per record per update, 130,278 calls, callers 0xA456 129,129 and the death / spawn paths 0xA304 0xA381 0xA385 0xA398 0xA3B6 0xA667 0xA673), 0xC065 Dingo (34,948 calls, one caller 0x91F4), 0xC318 Ted (3,626 calls, callers 0xC5E8 0xC5C5 0xC62E 0xC60B 0xC66D), 0x9D6C + 0x9DEA Dingo's walk-in between levels (4,508 / 4,467 calls, callers 0x984D / 0x984A and a few). Every plot draws the old position (erase) and the new one as 16 rows x 3 bytes shifted by x and 7, XORed; shifted graphics are pre-built (8 shifts, base 0xE34E for Dingo and monsters, 0x6C00 for Ted, tables 0xFEB8 and 0xFEFB).
- observed: figure records 0x5E88, stride 21, count byte 0xEF63 = 4 at every sampled frame and 4 distinct record addresses in all 130,278 monster plots (0x5E88, 0x5E9D, 0x5EB2, 0x5EC7). Fields: +0 live, +2 x, +3 y, +5 +7 +9 graphic parts (+6 and +9 are 0 or 1), +10 +11 previous x y, +15 spawn timer, +17 type (0-3 in 99.5 % of the plots; even values up to 232 in a few hundred plots, in the death / spawn paths: unclassified). Dingo is not in the table: x y at 0xEF51 0xEF52, previous 0xEF55 0xEF56, graphic bytes 0xEF4F 0xEF50. Ted: presence 0x7F77 (0xFF = absent), x y 0x7F78 0x7F79, graphic 0x7F7A, previous 0x7F7B 0x7F7C.
- observed: per update at most 6 figures plotted (monsters 4 + Dingo + Ted; peak plot calls in one frame 7, because a monster can be plotted twice in a death or spawn update); Dingo alone during the walk-in. All positions inside x 7-233, y 0-172 (old positions of a spawning monster use the dummy y 0 / x 0xA0), 16x16, so no sprite is ever partly off the play area.
- observed: figures move on almost every update (monsters 29,448 to 30,644 position changes in 32,441 to 32,697 plots, Dingo 24,781 in 34,948, Ted every plot), pixel-aligned (x steps of 1 pixel), so the shifted-graphic path is the normal path.
- observed: colour cells. Monster paint 0xA552 (stores 0xA564..0xA597, value 0x43), Dingo paint 0xC0FD (0xC106..0xC139, 0x47), Ted paint 0xC3EA (0xC404..0xC437, 0x47). 36 `LD (HL),A` instructions, all opcode 0x77.
- observed: the scenery tiles are drawn by 0x9D40 (attribute copy 0x9D5B from the table 0xCFC0) and the screen writers at 0x8FFD, 0x90C7, 0x9944; they are not figure paint and stay.
- observed: pacing. Loop `HALT` at 0x93D0, then Dingo update 0x91DC, monsters 0xA2D0, Ted and the rest; frame-wait. 6,070 updates in the first 9,001 frames: 1 frame 5,783, 2 frames 283, 4 frames 1. T per update median 66,869 (p10 66,421, min 65,678, one frame is 69,888 T), slack before the next interrupt median 16,560 T, p10 9,564, p1 3,968. Share of updates whose slack is below the added work: 1.4 % at 2 ms (7,000 T), 79.7 % at 5 ms, 0.9 % at 1 ms. The five plots cost about 6,500 to 8,300 T each, so the update spans the whole frame (plots race the beam in the original too).
- inferred: the game logic uses figure coordinates for hits (box test of 25 pixels at 0xA5E8..0xA602 for monsters, 0xA713..0xA729 for Ted), never pixels.
- unknown: the three call sites to the player plotter that the survey lists as never reached (0xA605, 0xA72C, 0xC608) are the monster-hit, Ted-hit and Ted-move paths; because the hooks sit on the plotter entries they cover them anyway, but what Dingo looks like there (squash graphic?) is unmeasured when the recording never reached them.

## Attribute readers (the stop question; whole recording)
- `scan --range 0x5800-0x5AFF --writers` over 46,628 frames: ONE reading instruction, 0x906D (routine 0x905C: row B, column C to HL = attribute address, A = attribute byte). 149 reads. Every one of the 22 static CALL sites is followed by `LD B,n / LD C,n / LD A,n` before the value is used, i.e. the routine is used as an address calculator for the cell fill 0x90BD and the loaded A is overwritten. (Six read sites by return address: 0x9B84 0x9B94 0x8C29 0x8CB9 0x97ED 0x98F6 and four singles.)
- Proof that no logic depends on the painted colours: replay of the whole recording with every one of the 36 paint stores undone right after it executes (same instruction count, so the recording stays in step): 889,332 stores undone, 46,627 frames, digest of every 1 KB of 0x4000-0xFFFF except the attribute file compared with the unpatched run every frame: zero frames differ (pixels and all game state identical). In the first 4,000 frames the attribute file itself differs in 2,441 frames, so the patch is not inert.
- Verdict: NOT the attribute-shadow class. The paint is cosmetic and can be removed.

## Design
- Technique `patch.xor-overlay-keep-ula`: the five plotters keep writing the ULA bitmap exactly (nothing else reads it either, the game uses coordinates), the attribute stores of the 36 paint sites are made inert, and each figure is a hardware sprite exactly over its ink in front. The picture is scenery plus sprites, the cells keep the scenery colours (the clash goes away), the XOR holes the figure leaves over lit scenery are covered by the sprite.
- Hook sites (docs/sites/dingo.json.planned: rename to dingo.json when the engine is registered): plotter entries 0xC13B (monsters, IX = record), 0xC065 (Dingo), 0xC318 (Ted), 0x9D6C and 0x9DEA (Dingo's walk-in): the hook reads the figure state at entry (all of it is in IX or the fixed variables), records the sprite target in a shadow table and returns to the plotter by replaying the replaced bytes. Commit point: the call at 0x93CD (`CALL 0x9460` before the HALT at 0x93D0) writes the shadow table to the Next sprite attributes once per update; a record or Ted that was not plotted in the update is hidden at the commit (record dead 0x5E88+21n+0 = 0, Ted absent 0x7F77 = 0xFF). Hide points: level start, death, walk-in end.
- Sprites: slot = record index 0 to 3 for monsters, 4 Dingo, 5 Ted; 6 at most, against 128 in total and 105 per line. Patterns: the 16x16 unshifted image of each graphic selector (shift 0 of the pre-shifted data, first two bytes of each three-byte row): Dingo 16 images (direction byte 0xEF4F 0-3 x frame byte 0xEF50 0-3, all 16 seen), Ted 8 images (byte 0x7F7A 0-7, all seen), monsters selected by record byte +6 (0 or 1 in every plot; the exact image index also depends on +5 and +7, builder to derive from 0xC13E-0xC17E), so a few dozen patterns in all; the pattern cache keeps them in the 128 pattern slots (`optimise.pattern-cache`), a graphic is uploaded once.
- Colours (proposals, one per figure type): monsters 0x43 bright magenta as the original paint, Dingo and Ted bright white as the original paint (one of the two could be changed to tell them apart: Ted bright cyan is the proposal).
- The attribute stores: replace each `LD (HL),A` (0x77) of the 36 sites by `CP (HL)` (0xBE), same 7 T and same access, so timing and every register but F are unchanged (the flags are rewritten by the next instruction in every one of the three paint routines: to be proven by the verify, not assumed).
- Start-up tail and hook memory: see "## Memory".
- Pace estimate: the hooks add about 300 T per plot (five to seven plots) plus the commit (about 1,500 T for six sprites): about 3,500 T = 1 ms; the original loses 0.9 % of updates to a whole frame at that much added work. Whether hook time is repaid (`patch.pace-limiter`) is for the builder to measure; the frame-wait HALT at 0x93D0 absorbs it when the slack is there.

## Memory (whole recording, 46,628 frames; survey scan)
- Never touched: 0xA8FE-0xAD1D (1,056 bytes), 0xA097-0xA2CF (569), 0x9E5A-0xA07D (548), 0xBDFE-0xBFFF (514), 0x8881-0x8A74 (500), 0x81FE-0x83EB (494). Hook code (five entry hooks, the commit, the pattern conversion: estimated 600 to 900 bytes) goes in 0xA8FE-0xAD1D, the sprite shadow table and the pattern cache tags in 0x9E5A-0xA07D or 0x8881 (to be sized by the builder; the proposal, not a proof of fit).
- Start-up tail: 0x5B00 (printer buffer 0x5B00-0x5BFF not touched in the recording, above the lowest SP 0x5E5D); the plain conversion's tail was checked there by the short survey. The ROM interrupt handler (IM 1, 0x0038) runs 138 distinct instructions, reads IY (sysvars 0x5C3A), keeps 16 bytes below the interrupted SP; slots 1, 3 and 7 are never touched.
- No instruction wrote to any hook site over the whole recording (`scan --writers` on 0x9D5B-0x9EFF, 0xA552-0xA598, 0xC065-0xC1F4, 0xC318-0xC420, 0x93BC-0x9410: 0 writers each), so no self-modifying site; the plotters' own graphics (0xE34E, 0x6C00) are read only.
- Screen writers other than the figure plotters (not touched by the design): tile and text writers 0x8C3B.., 0x8ED8, 0x8FFD, 0x90C7, 0x9553, 0x960D, 0x9907 (291,392 pixel bytes, 9,106 calls, one of its eight callers 0x9538 unreached), 0x9944, 0x9B2E..., and the attribute writers 0xAE92 and 0xB07C (HUD, lives and level text, 11,156 and 378 stores; not classified further).

## Not covered
- Anything the recording does not show: levels beyond those played, the game-over and high-score screens (text only), the squash animations at the three unreached call sites.
- Beam racing: the original plots for most of the frame; the sprite commit is once per update, so a sprite and the ULA figure can differ for part of a frame. Unmeasured on hardware.
- Sprite colour with the ULA hole: where a figure crosses lit scenery the ULA shows a hole in the scenery colour under the sprite; the sprite covers the ink only, the box outside the ink shows scenery. Hardware look unchecked.
- Reads of R: the game reads R for its random numbers (0x91CE); R must be preserved (`patch.preserve-r`) and is a documented exception for the original-vs-hook compare only if the hooks change R.

## Open
- Reconsider when another analysis-only branch needs a sites table: `selftest --rules` fails a docs/sites table whose game is not registered in engines.py, so the analyst's table is kept as docs/sites/dingo.json.planned (the builder renames it).
- Reconsider the batch finding (the whole-recording survey missing for T120) and a shared undo-the-stores differential probe when the coordinator or a second game asks.

## Lessons
- [kb lesson.figure-colour-cells-read-back-as-map: the whole-recording reader scan plus an undo-the-stores digest compare settled it] worked: the stop question (does anything read the cells the figures paint) was settled in two steps over the WHOLE recording: `scan --range 0x5800-0x5AFF --writers` lists the readers of the attribute file (one instruction, 149 reads), and a replay with every paint store undone right after it runs (same instruction count, RZX stays in step) compared 1 KB digests of all RAM except the attribute file every frame (889,332 stores undone, 46,627 frames, zero differing frames). A reader list alone shows that a read exists, not that its value is used; the digest compare shows that nothing depends on it. Applies to any game whose figure paint is a set of identifiable store instructions; does not cover a read-back that only changes the attribute file itself (that is cosmetic).
- [kb lesson.figure-colour-cells-read-back-as-map: the first undo set missed Ted's paint routine] failed: the first undo run covered the monster and Dingo paint (24 stores) and "zero frames differ" was nearly reported; Ted's own paint routine (12 more stores at 0xC404-0xC437) was found only when reading the callers of the paint helpers, so a second whole-recording run (15 minutes) was needed. The warning sign was that the survey's writers list was truncated ("106 more instructions in 26 spans"). Take the store set from each figure plotter's dynamic extent (or all attribute stores outside the scenery routines), not from the first paint routine found.
- [local: Dingo's shared plotter helpers] failed: the stage-0 note and the gate said the attribute stores were "blind stores at 0xA564-0xA58C, 0xA593-97" and the read-back "not fully settled"; the stores are inside a routine called from the monster plotter, but two more figure types (Dingo 0xC0FD..., Ted 0xC3EA...) paint through their own copies. The gate counted only the monsters.
- [deferred Open: reconsider when the coordinator places batch findings] process: BATCH_ANALYST says out_full exists for the game; for T120 only the 5,001-frame survey existed, and the whole-recording survey (two replays of 46,627 frames) took over 35 minutes while other probes ran: start it first, in the background, before reading any code.
- [kb lesson.count-moving-figures-not-plotter-records: six figures at most from per-entry plot counts] worked: counting plot calls per frame by plotter entry over the whole recording (hook at each plotter entry, key by caller and record) gave six figures at most (peak 7 calls, one double plot) where the survey's raw call counts (11,000 per 5,000 frames) suggested a plotter full of records; the record table has four entries and the same four addresses in all 130,278 monster plots.
- [local: hook on plotter entries covers unreached callers] worked: the three CALL sites the gate listed as never reached (0xA605, 0xA72C, 0xC608) call plotters whose entries the recording does reach from other sites; a hook on the entry covers every caller, so the coverage gap matters only for what the figure looks like there, not for the hook sites.

- [deferred Open: reconsider when another analysis-only branch needs a sites table] failed: the analyst brief asks for docs/sites/<slug>.json, but with no engine registered the first push turned the draft PR's doccheck job red ("dingo is not an engine of nexclash/engines.py", from `selftest --rules`); renamed to dingo.json.planned (one extra push). Warning sign: sitetable rules list every docs/sites/*.json against the engine registry; run `selftest --rules` before the first push.

## Friction
- reuse: [none: no earlier game here has three XOR plotters with their own paint helpers; the undo-the-stores differential was written new in the scratch folder]
- retries: [kb lesson.figure-colour-cells-read-back-as-map: one extra whole-recording run (15 minutes) because the first undo set missed Ted's paint routine (cause: verifier-mistake); one red CI job from the sites table (see the failed bullet)]
- environment: [none: no git or harness workaround needed in this stage]
- hand-rolled: [none: the undo-the-stores differential and the figure census have no shared command; written as scratch scripts, see scratch]
- scratch: [deferred Open: reconsider when a second game needs an undo-the-stores differential] attrdiv.py, figcensus.py, figvar.py and readsprobe.py stay in the scratch folder: a probe needs a registered smoke test on a reference game

## Technique use
- detect.gameplay-screen-readers: helped: one whole-recording scan gave the only reader (0x906D) and the call-site check showed its value unused
- patch.xor-overlay-keep-ula: used: the design above; not yet built
- detect.tracked-unit: helped: record table 0x5E88 stride 21 gives position and graphic of each monster

## Lesson use
- lesson.nop-stores-keep-timing: helped: the paint stores become CP (HL), same 7 T, as the design says
- lesson.figure-colour-cells-read-back-as-map: helped: measured before design, as it says
- lesson.count-moving-figures-not-plotter-records: helped: see the worked bullet

## Stage log
- 2026-12-13 stage 2 (analysis and design, no build) (whole-recording attribute-reader scan and undo-the-stores differential, figure census, pacing, sites, design): about 1.4 h, about 110 tool calls, 1 retry (verifier-mistake).
