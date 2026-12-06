# Fred (48K, Indescomp 1983; Quicksilva 1984 = same code, English text)

Techniques: `patch.hybrid-display-replacement`, `patch.display-atomic-switch`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `optimise.pattern-cache`, `detect.pacing-structure`, `detect.routine-removal`

## Next session
The engine builds the Spanish release. The NXC catalogue finaliser in contributors/fred takes its
outputs and the Quicksilva TAP to make the bilingual package. See Results and Hardware checklist.
Open: physical Next testing, an untrained recording that includes death, and the raster check.

## Build (stage 2-3, built to Decisions)
- Files: nexclash/fred.py, asm/fred_hooks.asm (its header is the design), docs/profiles/fred.json, the engines.py
  line, docs/records/fred.json. Target: the Spanish tape; start state from it by `fred.start_state` (tap2sna, PC
  764D, md5 19d41a3b558a17891b8dc62ecc6df973). Infinite energy = trainer (POKE 31171,0), off by default.
- Sites (original bytes checked): 764D start (once), 6409 stamp, 64F1 un-stamp, 6460 map build, 7AE3 map clear,
  6391 repaint start, 63DB row end. Trampolines B82E-BA3D, tail BB00, hook page 21, patterns pages 24-26.
- The hooks log the stamps that are in the map. At a repaint the sprite figures leave the map (the cells under
  them go back), their sprites are built in the sprite bank not on show (0-63 / 64-127; 162 four-bit patterns
  cached in the 128 slots), each figure is switched in the row pass of its middle row together with the one it
  replaces, and after row 22 every stamp is back: game RAM is the original's at every site.
- On the ULA: scenery, panel, text, exit hatch, "Fred outside", tombstone, the whole game-over repaint (caller
  7C02); also any figure past a limit (40 log entries, 32 figures, 64 sprites, 20 cells, 3 KB of log) and the
  figures in the map when an un-stamp comes out of order (the log is dropped).
- ROM: the game reads it as random data, so alt ROM image 1 is Sinclair's ROM whole with no hook byte in it. The
  tail's register block sits in RAM page 27 at slot 1 until the start hook's way out puts the ROM back. Hook
  page at slot 1 inside a hook only, a pattern page at slot 3 during an upload only. 28 MHz inside, the caller's
  speed back; R as the original leaves it; interrupts as the game has them.
- Body option: `NEXCLASH_FRED_SOLID` = all (default) | none | figure names. A rebuild.
- Not built: the raster check of Decisions 9 (no raster in the simulator: not verifiable). The plain middle-row
  schedule ships. DMA: not used (pattern uploads are OTIR at 28 MHz, 6.5 MB over the recording; no 2D copy for DDMA).
- First build (hook page at slot 1, no alt ROM): passed every simulated check, crashed in OverSpec (Lessons).

## Results (2026-12-05; simulation, one emulator look, no hardware)
The recording was MADE WITH INFINITE ENERGY (79C3 = 00 in its snapshot) and is replayed so. It holds no energy
loss, death, game over, initials or high-score screen. Those paths: unit tests and forced calls only, not play.
- Differential test, whole recording (129,121 frames, both machines from the original's state at every site):
  9,768 repaints (play 9,738, hatch 24, "Fred outside" 6), 40,140 stamps, 39,829 un-stamps, 1,564 map builds, 6
  map clears, 214,886 row ends. Registers with R, all 64K except the sites and a 96-byte dead stack window, port
  writes, speed and paging back: IDENTICAL, 0 failures. No jump into a patched instruction.
- Picture: 38,179 figures as sprites (most sprites at once 39); 9,510,375 sprite pixels equal to the model's;
  179,642 sprite switches in their row pass; 232,861 window cells taken off the ULA, 5,200,588 original figure
  pixels found on a sprite in the same colour, 0 under a later figure's black edge. Stamps at a repaint: sprites
  38,179, outside the window 1,645, ULA 300; un-stamps out of order 290; a ULA figure over a sprite figure 0.
- Hook time per update: 4,090 T at the game's clock + 82,190 T at 28 MHz on average (about 14,400 T, 1.6 % of an
  update), most 55,513 T in one. Not compensated: the game runs about that much slower. Deepest stack use 26
  bytes (36 with an interrupt inside a hook).
- Unit tests (forced, not play): every site at 3.5 / 7 / 14 / 28 MHz 64 of 64; one interrupt inside each hook at
  373 points (198 with the hook page mapped, 35 with a pattern page, 19 with the register block's page); the
  start hook; death (six colour-cycle repaints, one Fred sprite in inks 5..0, the other figures kept) and game
  over (no sprite); no sprite before the menu; un-stamp out of order; log, sprite, figure and size limits.
- Negative controls: 10 of 10 caught (the game-over and start ones by unit tests only).
- Start-up model: both builds boot with and without NEXLOAD; the sprite build also over a system ROM that
  differs in every byte. ROM paths on NextZXOS's ROM3 (enNextZX.rom md5 8c34d957): sprite build every byte as
  recorded; plain build 6,423 bytes differ (Open 9). That check compares the alt image, not RAM at slot 1: the start hook's unit
  test and negative control cover the page.
- .nxc applied to the tape = the sprite .nex byte for byte; trainer on = one byte (79C3); a tape with one byte
  changed is refused. .nxcr: both recipe suites pass; the catalogue release checker verifies 2 target/view
  combinations and 5 exports. Workbench (checkout build with its source codec, not a shipped package): inspect
  "verified", 5 assets exported, all preview-only. Nothing is declared editable.
- Recipe: mapped for export, preview only: sprite patterns (derived), 21 UDGs, two high-score pictures, loading
  screen (from the tape file). Located with addresses, not mapped (no codec fits): figure tiles, menu and logo,
  other text, scenery blocks, beeper tunes.
- OverSpec headless (an emulator look, not hardware): menu, key 2 then 4, walk, fire; Fred and a rat alone on
  the sprite layer with the ULA hidden. Stills: nxc-intake/fred/captures/build.
- Outputs (nxc-intake/fred/build), MD5 from disk: plain .nex 0e313f674f8081b901f0d5c1b08895b6, sprite .nex
  3c811c56039ee09fefe74d10fa4d9f04 (the engine's own report lines print the pre-automap MD5: Lessons).
- Record docs/records/fred.json stamped by `selftest.py --game fred --verify --stamp` (NEXCLASH_NEXT_ROM set,
  NEXCLASH_ROM_PATHS_CACHE=off): rebuild and the full verification again, SELFTEST PASSED, same two MD5s.

## Hardware checklist (nothing here has run on a board)
- Boots from NextZXOS and plays past the first interrupt (the first build did not, in OverSpec).
- Figures: none missing, doubled or left behind; Fred over a rope shows the rope around him, not a black box.
- The repaint: a figure may sit one or two frames off its rows while the band passes (as designed); look for a
  sprite split by the raster, which the missing raster check would have avoided.
- Pace against the original (expected about 1.6 % slower) and beeper sound unchanged.
- Death: colour cycle on Fred, the other figures still; tombstone and "SE ACABO" with no sprite; initials; high
  scores; a new game starts with no stale sprite. Menu options 1-3.
- Level end: Fred at the hatch, then "Fred outside". Trainer on: energy never drops.

## Facts (basis: observed in the recording by probe unless marked; addresses hex)
- 48K, IM 1 (ROM handler), interrupts on in play: 13,802 accepted in 15,001 frames; off inside ROM BEEPER.
- Tape: BASIC loader + one CODE block 16384,30766 (screen, system variables, BASIC line, game 5D38-B82D),
  `RANDOMIZE USR 30285` (764D). Spanish block SHA-256 f5b4f0f9b87a4304..., Quicksilva dda67f2276fa505b...
- Releases: the two blocks differ above 5D38 in 694 bytes, all text but one pad byte (AC34). No code or graphic.
- **The recording's snapshot is not the tape image**: 79C3 holds 00 where both tapes hold 3D (`DEC A` in the energy
  routine 79C0: infinite energy, POKE 31171,0). Other differences: system variables, key table 7D57-7D5F, 7F48-7F49.
- Rendering model: **cell map + full redraw composer; figures are stamped into the map, never plotted**.
  - Maze: generated per level by 61B4 into E000-E41F (33 x 32 block bytes); seed `LD A,R` at 61C1 and 61C6 (the
    only R readers); random bytes read from ROM through the pointer at 628D.
  - Cell map ECC0-F43F: 32 x 30 words, bits 15-13 ink, 12-0 tile; built from the maze by 6460 (block table 64D3,
    blocks 4 x 5 cells). Tile n = 8 bytes at 9400 + 8n, 1 bpp, no mask. Tiles 0-159 scenery, 160-761 figures.
  - Composer 6391 (+ 62D3 screen address, 6442 attribute): 22 rows x 24 cells from the pointer at 638F to char
    rows 1-22, cols 1-24; per cell 8 bytes (63C6) and attribute ink | 40 (6452). Paper always black, BRIGHT on.
    Called at 790A (play), 7AD1 (exit climb), 7B13 (level end), 7BBB (death), 7BFF (game over).
  - Stamp 6409 (wrapper 68F4; Fred 63DF): saves the covered cell words, writes consecutive tile numbers with the
    figure's ink (immediate operand per class; Fred's at 6400 is rewritten: red when hit, cycled at death). Size is
    self-modified (6411 rows, 6413 cols, 642E stride). Un-stamp 64F1 (wrapper 68FC, Fred 64E1), reverse order,
    after the compose and the sound effects.
  - 6AEE (Fred only): a blank Fred tile gets its saved cell back (cell-level transparency); a non-blank Fred cell
    over a saved cell whose ink is not 5 or 6 = collision. **Stamps are game state** (collision reads cell inks).
  - Play loop 77F1...79BC: stamps (fixed order), 6AEE, compose, sound effects 79EB (flags AFFE), un-stamps, logic.
- Clash: none at pixel or attribute level (one source per cell). The visible fault is **cell cut-outs**: a figure
  cell replaces the cell under it whole (9,768 repaints: Fred cells over a visible rope cell 49,106 times; ghosts
  over 2,440 wall and 7,748 rope cells; figure over figure about 4,500 times).
- Decode check: window rebuilt from cell map + tile bytes at 9,767 composes (all 129,120 frames) and compared with
  the screen: 5,156,976 cells x (8 bytes + attribute), 0 mismatches; every tile 0-761 shown at least once.
- Figure classes: 12 sprite classes (first tile, cells, frames: nexclash/fred.py FIGS) + exit hatch (tile 722,
  4x5), "Fred outside" (742, 4x5), tombstone (906, 3x3; never reached). Inks are code operands: Fred 6 (2 when
  hit), rat 3, drop 4, ghost 7, mummy 7, vampire 3, chameleon 4, skeleton 7, bullet 6, puff 5, pickups 5.
- Draw order, back to front: bullet, rat, drop, ghost, mummy, vampire, chameleon, skeleton, puff, Fred, pickups,
  firing arm / hatch.
- Other screen writers (HUD only): 60D3 score digits, 62F4 screen build, 8E02 energy bar attributes, AEC8
  minimap, ROM print for all text (ROM font; 21 UDGs copied from 8B62 to FF58 by 60B0).
- Recording reach (address census, all frames): game start 1, level exits 6, maze builds 7, final choice screen 1.
  **Never reached**: death 7BA2 / 7BBB, game over 7BFF / 7C08, high-score entry 7E7C, attract screen and tune 603B
  / 6128, menu options 1-3 (7C54, 7C78, 7C9C), custom game B3B0. 6353 (mirror) has no caller.
- Death and game over (code + a forced call of 7BA2; never in play): entered by `JP C` at 78F5 after every
  stamp, before the compose and the un-stamps. Six times: ink 5..0 to 6400, stamp Fred 7BB8 (saving his own
  cells into 6518), compose 7BBB, beep. Then the tombstone (save pointer 0000 = ROM), compose 7BFF, "SE ACABO",
  a delay of about 26M T, 7DE1 (high-score entry), 603B, menu.
- Level end 7AC5 (reached 6 times): four times { 664B, hatch 9366, Fred 63DF, compose 7AD1, un-stamp Fred }, then
  the map is zeroed at 7AE3 and "Fred outside" stamped (save pointer 0000) before compose 7B13.
- Sound: ROM BEEPER 03B5 through 7ABB (16 sites), blocking, interrupts off. No AY.
- Asset ledger (addresses, formats, proofs): nxc-intake/fred/evidence/assets.md, owner's machine.

## Feasibility (PLAYBOOK 3d; measured before the build)
- Pacing (detect.pacing-structure; pacing_census, frames 1-6,000; stamp log, all frames): no HALT, FRAMES unread,
  idle 0 T: pace = CPU time. One update = one repaint: 13.22 frames on average (median 12, p90 15, p99 21);
  composer 479,462 uncontended T every call = 8.34 frame interrupts (code below 8000: compare pace in frames,
  never in T). Added hook time slows the game one for one; nothing is lost.
- Dependencies (detect.routine-removal): composer call 790A skipped, 979 of 979 updates identical in RAM outside
  the screen and in registers (frames 1-12,000; local copy of the probe, Open 4). The composer writes only the
  screen and its stack. Game code reads screen memory only for the HUD. Not probed: the other call sites.
- Budgets: stamps per repaint <= 23; figures in the window <= 22; 16x16 sprites <= 39; <= 19 on one row.
- Constraints: the game reads 16,374 of 16,384 ROM bytes as random data (frames 1-30,000): it must see Sinclair's
  ROM, byte for byte. R is read at maze build only (replays feed the recorded values). Interrupts are on at every
  site: the ROM handler needs >= 18 stack bytes and touches slots 0, 2, 6, 7. Stamps are game state until 6AEE
  has run. Hook RAM: B82E-BBFF is never loaded or used; 7F89-8C09 is the high-score screen's data, not free.
- Repaint against sprites (all 9,767 repaints; nxc-intake/fred/evidence/repaint; a two-rate contention model
  checked against OverSpec's write times): one repaint = 8.36 frames; the TV shows the change travel down for 9
  frames; scenery moves in 70.8 % of repaints; the original shows a 4-row figure half-drawn for 1.45 frames on
  average. Frames a sprite and its rows disagree (mean / max): all switched at the start 4.91 / 9; at the end
  4.77 / 9; each at its middle row 1.29 / 3, the raster inside the sprite at the switch in 6 % of draws; with a
  raster check 1.23 and no split sprite (modelled, not built). Compose off screen: not chosen (question line 12).
- Patch plan as built: the cards on the "Techniques" line (hybrid display = sprites over the untouched repaint;
  atomic switch per figure). Not used: pace-limiter (hooks add time), figure-glide (question line 9).

## Decisions
- 2026-12-05, question line 0 ("convert Fred at all?"): **yes**. Owner's words as relayed by the coordinating
  session (this session did not hear them first-hand): "why wouldnt we do the sprite engine?". The answer does
  not say (b) or (c) (multi-colour figures later through colour sheets): open, with line 4.
- 2026-12-05, stage gate released. Owner's words after being shown the design question, as relayed by the
  coordinating session: "okay finish this to completion nxc/nxcr produced for both". No line-by-line answer.
  Every value below is a **default taken on the owner's instruction to finish, not chosen by them line by line;
  changeable** (the question's own default where it has one, otherwise the option closest to the original):
  - 0: (b) convert. (c) multi-colour figures: not in this build.
  - 1: every figure a sprite, except 1a the exit hatch (stays on the ULA) and 1c "Fred outside" and the tombstone
    (stay on the ULA). 1b pickups are sprites.
  - 2, 3: scenery, panel and text on the ULA; the game's own draw order, per pixel.
  - 4: the figures' own colours. 4a red-while-hit and the death colour cycle stay on the sprite. 4b nothing extra.
  - 5: sprites off under full-screen menus. 5a, 5b: option (i), those two screens stay exactly as now.
  - 6: bullet, firing arm, hit puff, POP are sprites like the rest.
  - 7: B, solid, every figure; a build option so see-through or a per-figure mix is a rebuild.
  - 8: no outline beyond the 1-pixel edge of "solid".
  - 9: the repaint as now; each sprite moved when the repaint reaches its middle row, with the raster check (the
    plain middle-row schedule if the raster check cannot be verified in the simulator).
  - 10a: built for the tape's original bytes; infinite energy = trainer option, off by default. The recording
    carries the POKE, so every verification replays it with that option ON. 10b: no second recording; death, game
    over, initials and high scores are unit tests and forced calls only, never "verified in play".
  - 11: Spanish core; NXC finaliser adds Quicksilva. 12: not taken.

## Open
1. Recording: made with infinite energy. A second one without the POKE that dies, enters initials, shows the
   high-score screen and uses menu options 1-3 would put those paths in play. Until then: unit tests only.
2. Raster check on the sprite switch (Decisions 9): needs a raster model in the simulator or a board.
3. The catalogue accepts the Quicksilva re-release TAP. The alternate TZX marked [a] has six further
   differences in code and graphics and has not been qualified.
4. tools/probes/routine_skip.py drops port reads made by interrupts accepted inside the skipped routine and
   reports "identical 0" on Fred; a local copy that records them gives 979 of 979. Shared probe unchanged.
5. No tape-against-snapshot step in stage 0: the POKE was found by a hand-made byte diff.
6. No shared renderer of "ULA + planned sprites" stills for a game that plots nothing.
7. games/trap_door.md "Open" waits for a second no-clash game at stage 1: this is it.
8. Not done: audio comparison; any Workbench import; hardware; pace in an emulator against the original.
9. The plain .nex runs on the Next's ROM: Fred's random numbers differ there. A plain build cannot carry an
   alt ROM in this toolkit.
10. No shared tool shows the TV picture per frame of a slow redraw.
11. Shared checks not changed here (outside this session's limits): the ROM path check does not look at RAM
    left at slot 1 by a build with an alt ROM (observed: a build without the start hook passes it); nothing
    refuses a RAM page at slot 0-1 inside a hook when the Next's ROM is not modelled.

## Lessons
- [local: Fred's renderer] Figures are cell words in a map (observed, 5,156,976 cells, 0 mismatches): no clash,
  only cell cut-outs. Same class as Trap Door.
- [deferred Open: reconsider when stage 0 gains a tape-against-snapshot step] A recording's start snapshot can
  carry a POKE (observed: 79C3 = 00 against 3D on both tapes); only a byte list against the tape's block shows it.
- [probe tools/probes/rzx_census.py] Reach is more than the plot-caller gate: 37 entry points over 129,120 frames
  in 128 s showed death, game over, high-score entry and three menu options at count 0 (observed).
- [deferred Open: reconsider when the shared removal probe records port reads of interrupts inside the routine]
  A routine that spans frames under the ROM IM 1 handler makes the probe report every update as differing.
- [local: Fred's code is below 8000] Uncontended T understate real time: composer 479,462 T = 6.86 frames by
  count, 8.34 frame interrupts a call in the recording (observed, 985 calls). Pace figures in frames only.
- [local: Fred's free RAM] "Untouched" RAM 7F4A-8C09 is a screen the recording never shows, not free.
- [deferred Open: reconsider when a second cell-map game needs stage 1 stills] Stills of "ULA + planned sprites"
  for a game with no plot routine were rendered from a log of map stamps per compose (demonstrated, 12 stills).
- [local: Fred's repaint] The composer needs 8.36 frames and the raster laps it once a frame: figures show cut in
  two for up to 2 frames (observed). A sprite switched when the composer reaches the figure's rows disagrees with
  them about as long as the original shows those rows mixed.
- [deferred Open: reconsider when a second game needs the TV picture per frame of a slow redraw] Frame number and
  T of each screen write plus a two-rate contention model fitted on full frames give that picture (demonstrated).
- [backlog C2 #11] CALLs the recording never ran (7BB8, 7BEF, 7BBB, 7BFF, 60C7) were found by reading; the gate
  lists only unreached CALLs to routines it classed as plotters.
- [deferred Open: reconsider when a second engine maps a RAM page at slot 0 or 1 inside a hook] A hook page at
  slot 1 with interrupts on passed 129,121 frames of differential test and crashed in OverSpec: on the Next the
  ROM below it is NextZXOS's, whose IM 1 handler calls 386E (observed). The test's ROM was Sinclair's.
- [kb lesson.whole-alt-rom-image: a game that reads the ROM as random data] That is the reason FOR the whole alt
  ROM image, not against it (first read backwards): without it Fred reads NextZXOS's bytes (6,423 differ). No hook
  byte in the image; the register block in a RAM page until a start hook puts the ROM back (demonstrated).
- [kb lesson.stamp-reads-rom-paths-cache] The first stamp run verified and then failed its input audit on the
  ROM-path cache the earlier auto run left; with the cache off it stamped. The lesson existed; not looked up.
- [deferred Open: reconsider when the playbook's stage 2 order is next edited] An emulator boot-and-play look
  takes a minute and found what the 17-minute full run could not: do it before the full run.
- [local: Fred's report lines] The MD5 an engine prints on its own build lines is taken before auto's automap
  step; the delivered file's differs (observed: 881a752d against 3c811c56). Lines now say "pre-automap".
- [local: Fred's verifier] A site's second original instruction (63DC) is a real PC in the replay, not an
  operand byte: count it against its predecessor instead of flagging it as a jump into a patch.

## Friction
- reuse: [deferred Open: reconsider when a second cell-map game needs stage 1 stills] stamp log, decode check and
  three-panel still renderer written from scratch; Fred-specific addresses, reusable shape.
- retries: [deferred Open: reconsider when a second engine maps a RAM page at slot 0 or 1 inside a hook] two
  full runs: the first build's fault showed only in the emulator, after the run. Also the removal probe's false
  alarm (Open 4), three quick runs lost to my own verifier faults, one stamp run (cache, Lessons).
- environment: [local: the intake folder's env file is outside this repository] its variables are not exported,
  so child Python processes saw none; the built Workbench has no packaged codec beside it (source codec used).
- hand-rolled: [backlog C2 #11] disassembly, operand cross-reference, tape-against-snapshot diff and ROM reads by
  game code were done with scratch scripts; no shared command covers them.
- scratch: [deferred Open: reconsider when a second cell-map game needs stage 1 stills] 20 scripts kept in
  nxc-intake/fred/evidence/scripts on the owner's machine; none moved to tools/probes (additive-only session).

## Technique use
- detect.pacing-structure: helped: update length and zero idle in one run.
- detect.routine-removal: helped: composer display-only at 790A (through a local copy of the probe, Open 4).
- tools/probes/pacing_census.py: helped: 6,000 frames in 26 s.
- tools/probes/rzx_census.py: helped: the paths the recording never reaches.
- tools/probes/routine_skip.py: no help: false alarm under the ROM interrupt handler (Open 4).
- patch.hybrid-display-replacement: used: its "sprites over the untouched display first" step is the stage 2 start.
- patch.preserve-r: used: its replay exception fits (R is a seed read twice per maze).
- patch.figure-glide: used: read for question line 9; not chosen.
- patch.whole-altrom-image: corrected: first rejected on a wrong reading; it is what makes the build run.
- patch.display-atomic-switch: used: two sprite banks, switch per figure at its middle row.
- patch.restore-speed: used: every hook, checked at four clocks.
- optimise.pattern-cache: used: key table over the 128 slots.

## Lesson use
- lesson.negative-control-must-reach-path: used: count each broken hook against a passing baseline; a missing replay state leaves its controls unreached.

## Stage log
- 2026-12-05 stage 0-1: survey (15,000 frames, then all 129,121 in 56 min: no desync, GATE CHECK, 1 CALL never
  reached, 60C7), renderer by disassembly and whole-recording probes, asset ledger, design question. Cards read
  in part: patch.hybrid-display-replacement, patch.preserve-r, patch.figure-glide, detect.pacing-structure.
- 2026-12-05 follow-up (3d): repaint timing on the whole recording, switch schedules compared, death path forced
  from a RAM image; question line 9 reworded, line 12 added. doccheck PASS.
- 2026-12-05 stage 2-3: engine, hooks, verifier, unit tests, negatives; first full run PASSED on a build that
  crashed in OverSpec (slot 1 over NextZXOS's ROM); rebuilt with the whole alt ROM image and a start hook; full
  run PASSED with the Next's ROM modelled; .nxc, .nxcr, record stamped. Whole-module reads: finders_keepers.py (verifier
  shape), nextboot.py and z80tonex.py in part (start-up and ROM view). Cards read: patch.whole-altrom-image.
  No commit, nothing published. doccheck PASS.
- 2026-12-06 stage publish (Bilingual catalogue build reproduced from both tapes, shared negative-control reporting and canary checked).
