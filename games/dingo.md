# Dingo (48K, single-screen fruit maze, XOR figures with painted colour cells)

Techniques: `detect.gameplay-screen-readers`, `detect.tracked-unit`, `patch.xor-overlay-keep-ula`, `detect.pacing-structure`

## Next session
Stage: 3 build done, verified (see the Stage log). Built: engine, hooks (asm/dingo_hooks.asm), sites table docs/sites/dingo.json, record, detector. Start with: a hardware look at the sprite colours and the walk-in, then the pause and menu screens (hide point not found, see "## Design changes
- Commit point: analyst design 0x93CD (`CALL 0x9460` before the HALT) became 0x9402 (the loop's end test), with the hide at the loop exit 0x9409. Why: 0x93CD is the per-level init, executed a handful of times. Earlier warning sign: the stage-2 analysis read the listing without counting executions at that address.
- Patterns: build-time conversion from the snapshot became lazy conversion from live RAM at the first show of a variant (monster and Ted images are zero in the snapshot).
- Hide rule: "old equals new, so hide" for every figure became monsters in state IX+7 = 2 only; Ted with the dummy new place (160,0) is hidden; Dingo is shown at the end of the walk-in.
- Sites table: docs/sites/dingo.json.planned became docs/sites/dingo.json with the engine registered; value site `local.loop.exit.target` renamed `local.leave.target`.

## Not covered").
Findings not yet lessons: none; every one is in "## Visible-colour check
Method: the verify runs each paint routine (monster 0xA552, Dingo 0xC0FA, Ted 0xC3EA) on the same live state in the original and in the patched build and compares every attribute cell written; it also checks each shown sprite's palette block against its figure type (monsters block 0, Dingo 1, Ted 2). Count over the whole recording: the original paint stores wrote 889,332 attribute cells in 168,852 paint-routine runs, the patched code wrote none.

## Lessons".

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler, resume IM 1 stack return to RAM 0x8FD7), IM 1, DI, I 0x3F, SP 0x5E7B, border 0, BASIC leftover `CLEAR 25000` with USR 32768 (RAMTOP 0x61A8). The plain conversion's tail is at 0x5B00 (survey, short run); the hook areas below come from the whole-recording survey.

## Identity
- Own bytes: `! 2011 BY SOKURAH;TARDIS.DK` at 0xF006, BASIC line "DINGO IS LOADING", help text "DINGO WILL SQUASH TED" (Tardis Remakes 2011). The first screens show the Dingo title pictures. Agrees with the listed title, no mismatch.

## Suitability and coverage (stage 0)
- Machine 48K (no 7FFD, no AY in the survey; port writes are the beeper and border only).
- Moving figures: yes, six at most at one time (see Observations). Clear colour clash: each moving figure paints the 2x2 (3x2 when not cell aligned) attribute cells it stands on with its own colour (monsters 0x43 bright magenta, Dingo and Ted 0x47 bright white), over cells whose own colours are the multicolour fruit and grass tiles.
- Recording: human, 46,627 frames (about 15.5 minutes), enters play at frame 1052 (first player plot) and plays levels 1 to 3 and beyond (the level counter reads 03 by frame 6500). Plotter callers never reached: see Observations.

## Observations (basis; scope: whole recording, 46,627 frames, unless said)
- observed: five XOR plotters, all direct to the screen (no back buffer, no block copy): 0xC13B monsters (4 records, 130,278 calls, mostly from 0xA456), 0xC065 Dingo (34,948 calls, one caller 0x91F4), 0xC318 Ted (3,626 calls), 0x9D6C + 0x9DEA Dingo's walk-in between levels (4,508 / 4,467 calls). Every plot draws the old position (erase) and the new one as 16 rows x 3 bytes shifted by x and 7, XORed; shifted graphics are pre-built (8 shifts, base 0xE34E for Dingo and monsters, 0x6C00 for Ted, tables 0xFEB8 and 0xFEFB).
- observed: figure records 0x5E88, stride 21, count byte 0xEF63 = 4 at every sampled frame and 4 distinct record addresses in all 130,278 monster plots (0x5E88, 0x5E9D, 0x5EB2, 0x5EC7). Fields: +0 live, +2 x, +3 y, +5 +7 +9 graphic parts (+6 and +9 are 0 or 1), +10 +11 previous x y, +15 spawn timer, +17 type. Dingo is not in the table: x y at 0xEF51 0xEF52, previous 0xEF55 0xEF56, graphic bytes 0xEF4F 0xEF50. Ted: presence 0x7F77 (0xFF = absent), x y 0x7F78 0x7F79, graphic 0x7F7A, previous 0x7F7B 0x7F7C.
- observed: per update at most 6 figures plotted (monsters 4 + Dingo + Ted; peak plot calls in one frame 7, because a monster can be plotted twice in a death or spawn update); Dingo alone during the walk-in. All positions inside x 7-233, y 0-172 (old positions of a spawning monster use the dummy y 0 / x 0xA0), 16x16, so no sprite is ever partly off the play area.
- observed: figures move on almost every update (monsters 29,448 to 30,644 position changes in 32,441 to 32,697 plots, Dingo 24,781 in 34,948, Ted every plot), pixel-aligned (x steps of 1 pixel), so the shifted-graphic path is the normal path.
- observed: colour cells. Monster paint 0xA552 (stores 0xA564..0xA597, value 0x43), Dingo paint 0xC0FD (0xC106..0xC139, 0x47), Ted paint 0xC3EA (0xC404..0xC437, 0x47). 36 `LD (HL),A` instructions, all opcode 0x77.
- observed: scenery tiles are drawn by 0x9D40 and the writers 0x8FFD, 0x90C7, 0x9944; not figure paint, they stay.
- observed: pacing. Loop `HALT` at 0x93D0, then Dingo update 0x91DC, monsters 0xA2D0, Ted and the rest; frame-wait. 6,070 updates in the first 9,001 frames: 1 frame 5,783, 2 frames 283, 4 frames 1. T per update median 66,869 (p10 66,421, min 65,678, one frame is 69,888 T), slack before the next interrupt median 16,560 T, p10 9,564, p1 3,968. Share of updates whose slack is below the added work: 1.4 % at 2 ms (7,000 T), 79.7 % at 5 ms, 0.9 % at 1 ms. The five plots cost about 6,500 to 8,300 T each, so the update spans the whole frame (plots race the beam in the original too).
- inferred: the game logic uses figure coordinates for hits (box test of 25 pixels at 0xA5E8..0xA602 for monsters, 0xA713..0xA729 for Ted), never pixels.
- unknown: the three call sites to the player plotter that the survey lists as never reached (0xA605, 0xA72C, 0xC608) are the monster-hit, Ted-hit and Ted-move paths; because the hooks sit on the plotter entries they cover them anyway, but what Dingo looks like there (squash graphic?) is unmeasured when the recording never reached them.

## Attribute readers (the stop question; whole recording)
- `scan --range 0x5800-0x5AFF --writers` over 46,628 frames: ONE reading instruction, 0x906D (routine 0x905C: row B, column C to HL = attribute address, A = attribute byte). 149 reads. Every one of the 22 static CALL sites is followed by `LD B,n / LD C,n / LD A,n` before the value is used, i.e. the routine is used as an address calculator for the cell fill 0x90BD and the loaded A is overwritten. (Six read sites by return address: 0x9B84 0x9B94 0x8C29 0x8CB9 0x97ED 0x98F6 and four singles.)
- Proof that no logic depends on the painted colours: replay of the whole recording with every one of the 36 paint stores undone right after it executes (same instruction count, so the recording stays in step): 889,332 stores undone, 46,627 frames, digest of every 1 KB of 0x4000-0xFFFF except the attribute file compared with the unpatched run every frame: zero frames differ (pixels and all game state identical).
- Verdict: NOT the attribute-shadow class. The paint is cosmetic and can be removed.

## Design
- Technique `patch.xor-overlay-keep-ula`: the plotters keep XORing the ULA pixels exactly (nothing else reads them, the game uses coordinates), the 36 attribute stores of the three paint routines are made inert, and each figure is a hardware sprite over its ink. The picture is scenery plus sprites; the cells keep the scenery colours.
- Hook sites (docs/sites/dingo.json): plotter entries 0xC13B (monsters, IX = record), 0xC065 (Dingo), 0xC318 (Ted), 0x9D6C and 0x9DEA (Dingo's walk-in draw and erase). Each hook reads the new position and picture, writes one shadow-table entry (6 bytes per sprite) and returns to the plotter. Commit point 0x9402 (the loop's end test `LD A,(0xF0CC); CP 255; JR NZ,0x93D0`), once per update, writes the shadow table to the sprite attributes (nextreg 0x34 to 0x39); loop exit 0x9409 (`CALL 0x8CF5`) hides all six sprites. Walk-in, which has its own HALT at 0x9853, commits at its plot hooks.
- Hide rules: a monster plotted with its old place equal to the new one and state IX+7 = 2 is covered by a dropped object, so it is hidden; Ted with the dummy new place (160,0) is leaving, so he is hidden; everything else plotted is shown. A figure not plotted in an update keeps its last shadow entry.
- Sprites: slot 0 to 3 monsters, 4 Dingo, 5 Ted; 6 in use at most (the verify saw 6). Patterns: 4-bit 16x16, 128 bytes. Dingo's 16 images are static in RAM (0xE34E), but the monster and Ted shifted images (0x6000-0x77FF) are zero in the snapshot and are built by the game at run time, so the hook converts a pattern lazily from live RAM the first time a variant is shown (8 monster variants, 16 Dingo, 8 Ted). An odd shift aliases the even one in Dingo's data, so his sprite x is x AND 0xFE except in the walk-in.
- Colours: monsters bright magenta (0xE3, palette block 0), Dingo bright white (0xFF, block 1), Ted bright cyan (0x1F, block 2). The game painted monsters 0x43 and Dingo and Ted 0x47.
- The attribute stores: each `LD (HL),A` (0x77) of the 36 becomes `CP (HL)` (0xBE), same 7 T. Proven by the verify: the code after each paint routine overwrites the flags before use, and only a dead stack slot differs.
- R: the game reads R at 0x91CE for its random numbers; every hook is set to leave R as the original would (`patch.preserve-r`), and the verify compares R at every hook return.
- Hook memory: 0xA8FE.. (region never touched by the game, 0x400 allowed) holds the hooks, the shadow table and the pattern tags; setup stub at 0xD000. No alt ROM, so the tail is the converter's (0x5B00, printer buffer).
- Pace: hook time over the whole recording is measured by the verify (patched minus original instruction time at 28 MHz); per-site figures are in the verify output and the Stage log. Not repaid by any speed-up: the original's frame-wait HALT absorbs it.
- Blitter / DDMA: not used: the only bulk transfer is the one-off 128-byte pattern upload per new variant (32 in a whole play), a few hundred bytes of OUTs spread over the first minutes; a DMA set-up costs more than it saves at that volume.

## Memory (whole recording, 46,628 frames; survey scan)
- Never touched: 0xA8FE-0xAD1D (1,056 bytes), and five smaller gaps. Hook code (entry hooks, the commit, the pattern conversion: 854 bytes built) goes in 0xA8FE-0xAD1D (the snapshot's bytes there are not zero but never change or run). The shadow table and pattern tags sit in the same area (all 0x400 bytes allowed there are enough).
- Start-up tail: 0x5B00 (printer buffer 0x5B00-0x5BFF not touched in the recording, above the lowest SP 0x5E5D); the plain conversion's tail was checked there by the short survey. The ROM interrupt handler (IM 1, 0x0038) runs 138 distinct instructions, reads IY (sysvars 0x5C3A), keeps 16 bytes below the interrupted SP; slots 1, 3 and 7 are never touched.
- No instruction wrote to any hook site over the whole recording (`scan --writers` on 0x9D5B-0x9EFF, 0xA552-0xA598, 0xC065-0xC1F4, 0xC318-0xC420, 0x93BC-0x9410: 0 writers each), so no self-modifying site; the plotters' own graphics (0xE34E, 0x6C00) are read only.
- Screen writers other than the figure plotters (tile, text and HUD writers, 0x8C3B.. to 0xB07C) are not touched by the design.

## Not covered
- Anything the recording does not show: levels beyond those played, the game-over and high-score screens (text only), the squash animations at the three unreached call sites.
- Beam racing: the original plots for most of the frame; the sprite commit is once per update, so a sprite and the ULA figure can differ for part of a frame. Unmeasured on hardware.
- Sprite colour with the ULA hole: where a figure crosses lit scenery the ULA shows a hole in the scenery colour under the sprite; the sprite covers the ink only, the box outside the ink shows scenery. Hardware look unchecked.
- Reads of R: the game reads R for its random numbers (0x91CE); R must be preserved (`patch.preserve-r`) and is a documented exception for the original-vs-hook compare only if the hooks change R.
- Pause and menu screens: no recording of them was found; only the loop exit 0x9409 hides the sprites (proven). If a pause path keeps the loop running with the figures drawn, the sprites show over it: not covered.
- Bullets and effects: this game has none beyond the six figures; objects are tiles drawn by the scenery writers and stay in the ULA.
- Spawn ghost left to the ULA as the original does; figures damaged by the game's own put-image writers show whole (sprite over damage), 149,891 checks.
- Stack headroom: the lowest SP seen is 0x5E5D; the hooks push a few registers on it; not checked against a deeper path.
- No hardware test; sprite look over lit scenery unchecked.

## Open
- Reconsider when the pause and menu screens are reached by a recording: whether the sprites must be hidden there (only the loop exit 0x9409 is proven to hide them).
- Reconsider the batch finding (the whole-recording survey missing for T120) and a shared undo-the-stores differential probe when the coordinator or a second game asks.

## Lessons
- [kb lesson.figure-colour-cells-read-back-as-map: the whole-recording reader scan plus an undo-the-stores digest compare settled it] worked: the stop question (does anything read the cells the figures paint) was settled in two steps over the WHOLE recording: `scan --range 0x5800-0x5AFF --writers` lists the readers of the attribute file (one instruction, 149 reads), and a replay with every paint store undone right after it runs (same instruction count, RZX stays in step) compared 1 KB digests of all RAM except the attribute file every frame (889,332 stores undone, 46,627 frames, zero differing frames). A reader list alone shows that a read exists, not that its value is used; the digest compare shows that nothing depends on it. Applies to any game whose figure paint is a set of identifiable store instructions; does not cover a read-back that only changes the attribute file itself (that is cosmetic).
- [kb lesson.figure-colour-cells-read-back-as-map: the first undo set missed Ted's paint routine] failed: the first undo run covered the monster and Dingo paint (24 stores) and "zero frames differ" was nearly reported; Ted's own paint routine (12 more stores at 0xC404-0xC437) was found only when reading the callers of the paint helpers, so a second whole-recording run (15 minutes) was needed. The warning sign was that the survey's writers list was truncated ("106 more instructions in 26 spans"). Take the store set from each figure plotter's dynamic extent (or all attribute stores outside the scenery routines), not from the first paint routine found.
- [local: Dingo's shared plotter helpers] failed: the stage-0 note and the gate said the attribute stores were "blind stores at 0xA564-0xA58C, 0xA593-97" and the read-back "not fully settled"; the stores are inside a routine called from the monster plotter, but two more figure types (Dingo 0xC0FD..., Ted 0xC3EA...) paint through their own copies. The gate counted only the monsters.
- [deferred Open: reconsider when the coordinator places batch findings] process: BATCH_ANALYST says out_full exists for the game; for T120 only the 5,001-frame survey existed, and the whole-recording survey (two replays of 46,627 frames) took over 35 minutes while other probes ran: start it first, in the background, before reading any code.
- [kb lesson.count-moving-figures-not-plotter-records: six figures at most from per-entry plot counts] worked: counting plot calls per frame by plotter entry over the whole recording (hook at each plotter entry, key by caller and record) gave six figures at most (peak 7 calls, one double plot) where the survey's raw call counts (11,000 per 5,000 frames) suggested a plotter full of records; the record table has four entries and the same four addresses in all 130,278 monster plots.
- [local: hook on plotter entries covers unreached callers] worked: the three CALL sites the gate listed as never reached (0xA605, 0xA72C, 0xC608) call plotters whose entries the recording does reach from other sites; a hook on the entry covers every caller, so the coverage gap matters only for what the figure looks like there, not for the hook sites.

- [deferred Open: reconsider when another analysis-only branch needs a sites table] failed: the analyst brief asks for docs/sites/<slug>.json, but with no engine registered the first push turned the draft PR's doccheck job red ("dingo is not an engine of nexclash/engines.py", from `selftest --rules`); renamed to dingo.json.planned (one extra push). Warning sign: sitetable rules list every docs/sites/*.json against the engine registry; run `selftest --rules` before the first push.

- [card patch.xor-overlay-keep-ula §Did not work when] failed: the analyst design put the commit at 0x93CD (`CALL 0x9460` before the HALT); the build showed that is the per-level init, run once, so the sprites were never committed per update. The commit moved to 0x9402 (the loop's end test) and the hide to the exit at 0x9409. Cost one rebuild and re-prove. Warning sign: a "call before the HALT" read from a listing without checking how often the replay executes it; count executions over the recording (34,947 at 0x9402, a handful at 0x93CD). Applies when the main loop has several calls ahead of its wait.
- [card patch.xor-overlay-keep-ula §Did not work when] failed: the design built sprite patterns at build time from the snapshot; Dingo's images are static but the monsters' and Ted's shifted images (0x6000-0x77FF) are zero in the snapshot because the game builds them after load. Fixed by converting lazily from live RAM at the first show of a variant. Warning sign: a graphics area that is all zero in the start snapshot; check it before planning a build-time pattern table.
- [card patch.xor-overlay-keep-ula §Did not work when] failed: the first truth model for the verify treated a plot whose old place equals its new place as "the XOR cancels, so hide": the second XOR of the same image leaves the figure drawn when old and new images differ, and stationary Dingo and Ted were hidden. Narrowed to monsters in state IX+7 = 2 (covered by a dropped object); Dingo, Ted and every other monster stay shown. Applies to any XOR plotter that erases and draws in one pass; fix by comparing against a layer model rather than guessing from positions.
- [local: Dingo's walk-in and Ted's leaving cases only matter here] failed: the first full run of the quick driver showed 22 mismatches in 46,627 frames: 19 at level starts (Dingo's walk-in plot is followed by the update's commit with no plot in between, so the shadow flag was cleared) and 3 at Ted leaving (new place the dummy (160,0), sprite left at the ghost). Fixed by setting Dingo shown at the end of the walk-in hook and hiding Ted with a branch-free test (R stays fixed). Found only by running the whole recording once; a 3,000 frame run was clean.
- [local: the exit hook's tail differs from the other hooks, so one R constant did not fit it] worked: every hook sets R to the original's value; the unit and replay compare caught the first build's +6 on every hook (and +1 on the exit hook) before any full run; the verify message names the delta to add. Applies whenever the game reads R (here for its random numbers at 0x91CE).
- [local: replaying both paint routines on identical state gave a whole-recording proof for this game's three routines] worked: replacing the 36 paint stores by `CP (HL)` at the same 7 T. The verify ran the original and the patched paint routines on the same state 168,852 times over the whole recording: the original wrote 889,332 attribute cells, the patched code none, and only a dead stack slot below SP differed (exempted by a window, static check of the flags). Does not cover code that reads the flags straight after a paint routine (none here).
- [local: spawn ghost is the game's own artefact] worked: a monster's first plot XORs its image at the dummy old place (160,0) in the original too, leaving ink there; the verify excludes that 16x16 box while a ghost is present instead of trying to hide it (14.3 million ghost pixels counted, all left to the ULA as the original shows them).
- [local: the game overwrites its own figure ink with put-image routines] worked: other writers (0x9CE0, 0x8FED, 0x9911, 0x9CFC, 0xAEC8, 0xC255) overwrite part of a figure's ULA ink; the sprite shows the whole figure. The verify tolerates a difference only inside bytes written by those writers within the figure's 3x16 footprint (149,891 checks), and clears the set on an exact match.
- [local: this game's two HALTs at 0x93D0 and 0x9853 absorb the added hook time] worked: the frame-wait HALT at 0x93D0 and the walk-in's own HALT at 0x9853 absorb the hook time; no pace change was needed (per-site hook T in the verify output). A conversion with a HALT-paced loop and measured slack needs no limiter.
- [local: the commit unit test here runs the speed helper at all four CPU speeds] worked: the shared speed helper restores the CPU speed around the hooks; the unit test runs the commit at all four speeds.
- [local: R_* constants all equal on this game] process: the hooks all ran six ahead of the original, so one constant fits every hook; the exit hook needed +1 more because it ends with a different tail. A single reading of the unit message ("add N to the hook's delta") is enough; no need to count by hand.
- [local: sjasmplus rejects a name beginning with a digit after dots] failed: the site name `local.loop.exit.target` became `0x9409_TARGET` in the asm and the assembler stopped; renamed to `local.leave.target`. Warning sign: a site name whose last part is a hex literal; keep value sites named by what they are.

## Friction
- reuse: [none: the shadow-table commit and the lazy pattern conversion are specific to this game's three plotters; the shared speed and R helpers were reused unchanged]
- retries: [local: the causes are named here, verifier-mistake and design-change, with the counts]  verifier-mistake: first truth model wrong (old equals new), IX clobbered by the walk-in hook and exit R off by one, each found by the unit or replay compare; design-change: commit point 0x93CD was the per-level init, moved to 0x9402; wrong-hook-site: none other] about 4 attempts
- environment: [none: no git or harness workaround needed]
- hand-rolled: [none: the verify, the units and the ten negatives are in nexclash/dingo.py; the scratch scripts below were probes only]
- scratch: [local: probe scripts that answered one question each (frame-by-frame plot trace, per-site execution counts over the whole recording) and have no use on another game's recording] reprove.py (re-proved plotter entries, paint stores, commit point and free memory over all 46,627 frames: 34,947 commits, 130,278 monster / 34,948 Dingo / 3,626 Ted / 8,975 walk-in plots, 889,332 paint stores), qv.py (the verify driver to a frame count), dbg1.py to dbg5.py (state traces around the mismatches), ed1.py to ed12.py (patch scripts)

## Technique use
- detect.gameplay-screen-readers: helped: one scan gave the only reader (0x906D) and its value is unused, so the paint could go
- patch.xor-overlay-keep-ula: helped: used as designed (rev 3): ULA kept, sprites over the figures, paint stores made inert; the first commit point was wrong (see the failed bullets)
- patch.preserve-r: helped: R compared at every hook return
- patch.restore-speed: helped: the commit unit test runs at all four speeds
- detect.pacing-structure: helped: the frame-wait HALT absorbs the hook time
- detect.tracked-unit: helped: record table 0x5E88 stride 21 and the fixed Dingo and Ted variables give every position and picture

## Lesson use
- lesson.nop-stores-keep-timing: helped: the paint stores became CP (HL), same 7 T
- lesson.stage-sprites-commit-once: helped: one commit per update at 0x9402, shadow table written by the hooks
- lesson.visible-colour-per-figure-type: helped: one palette block per type (monsters, Dingo, Ted), checked in the verify per figure
- lesson.figure-colour-cells-read-back-as-map: helped: measured before design, as it says
- lesson.count-moving-figures-not-plotter-records: helped: six figures at most, as the sprite slots

## Stage log
- 2026-12-13 stage 2 (analysis and design, no build) (whole-recording attribute-reader scan and undo-the-stores differential, figure census, pacing, sites, design): about 1.4 h, about 110 tool calls, 1 retry (verifier-mistake).
