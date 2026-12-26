# Gauntlet (US Gold, 1986; 48K code, the 128K's AY)

## Next session
NXC 1.7 (2026-12-16, "1.7"): a candidate and a test build in test/Gauntlet 1.7 nxb, not played on a Next; the
stamp is owed. Inputs (private): specnext reference/gauntlet and the front sheets (see "1.7"). Checks: selftest
--game gauntlet / gauntlet_tape, doccheck.

## New features
- New feature: Steady speed (option)

## 1.7: the front end from the .nxb (2026-12-16)
Jon, 2026-12-16: the five painted front-end pages go in a .nxb behind Painted scenery; without it, the game's own
screens; playfield and panel stay in the base; paintings credited to Jon Attree. He asked for the line on by default;
every toggle starts `[OFF]` in the format, so it starts off.
- Banks 31-46 are zeros in every build. Bank 3's lower page (page 6; the game never pages bank 3) holds the shared
  reader and the job. The set-up's `front_pack` calls `nxb_run` once, before the title: each entry (kind 1, 1-5)
  read into pages 16-18 (24K at most), CRC and its six strip lengths checked, each zx0 strip unpacked to exactly 8K
  in its picture's banks, the hero selection's centre and pointers built into pages 62-63. A failed entry leaves
  its pages empty: that screen is the game's own. Nothing is read in play.
- INF1 `nxb=gauntlet-1986 gauntlet.front.1 2 3:1024`; `NEXCLASH_PACK_PATH` makes a test build. Codec
  nxc.layer2-256x192-zx0@1 (new). Pack: 26,234 bytes.
- Menu: the standard main line Colour clash fix (1.6: "Painted graphics"); with two toggles the loader shows 7 of
  the 8 cheats (No non-generated enemies has no line).
- The owner's sheets, read back from 1.6's banks (evidence/2026-12-16-nxb-gauntlet/sheets16/), rebuild 1.6 byte
  for byte; the reference has none, so the record's builds paint the front end without his edits.
- Results (evidence/2026-12-16-nxb-gauntlet/README.md): the recording IDENTICAL on all four builds; 19 model-card
  cases, 9 of 9 broken readers caught; the read 24.1 frames at 28 MHz, 26.4 in OverSpec, before the title; none in
  play; the pages equal 1.6's; the round trip identical.

## Fix off with no tape (NXC 1.6, 2026-12-01)
- The owner's three layers: TAP1 (applied with the fix on and off) holds the start, SIT1 (fix on only) the build.
  `tape_start()` gives gauntlet_start.z80 our own code at 0x5D00 (432 bytes; BASIC's spare memory, no recording
  touches 0x5CFC-0x5EFF) and JP 0x5D00 at 0xFF12. HAND copies block 0x81 and the main game from pages 52-56 through
  MMU slot 0, writes FTAB, and jumps to 0x8400, as e_main does. T_LOAD (CALL at 0x9247) is e_load on slots 0-1 with
  its own stack: block 0 for flag 0x80, then the next, back to 1 after the last. 0x9206 JP 0x9221 skips "start the
  tape" (as e_ld0) and 0xB494 RET the rewind prompt (as REWIND).
- TAP1 copies a tape bank only in runs of 16 matching bytes, so with the fix off 52 bytes around the build's sites in
  pages 53-56 are missing. FTAB writes the tape's bytes over each span `site_spans()` names (sites joined when under
  16 bytes apart) with our three sites in them.
- `delivery_tests()`: the hand-over and 35 level loads (all 31 blocks, the wrap, 0x80 again) on start + tape pages
  alone, equal to the build's own e_main and e_load (registers but R, RAM, MMU); 5 negatives. Run in auto (the
  front-end start with both sides) and in `make_nxc()`, which also checks the .nxc's real fix-off pages.
- JNext, fix off (plain .nex from `nxc.py --original`): front end, hand-over at frame 1351, level 1 from block 0;
  then a forced level exit (0x847D = 0x80, level 8 at 0x8403) and block 1 from memory at frame 2607, played. No
  ROM loader, no tape. Levels 1-7 are in block 0; from level 8 each level is a load.
- NXC 1.6 is built from 1.5's own builds (rebuilt from it): both builds byte for byte 1.5's; the reader's .nex differs
  only in its menu's version text. No new hardware claim.

## Painted tape front end (1.4 test copy, 2026-11-28)

The tape front end supplies two full Spectrum pictures at 0x8600 and 0xA500 and three text pages. The title, credits, instructions, player count, heroes and controls use five Layer 2 pictures in banks 32 through 46. The original player prompt and controls still draw through transparent windows. The hero pointer switches the selected 16 by 16 region to the game’s own flashing pixels. Returning from player count restores the centre medallion. The main game switches back to its playfield and panel layers.

The main-game font supplies four class score tables and the initials editor. The active initial keeps the original cursor. There are 2,185 lookup entries and 16 tile palette lines. The panel definitions use page 59 when the tile definitions reach the level tape. Extra lookup entries fit in the unused first half of a panel cache line.

The 1.3 live projectile masks now receive material colours per pixel. Axes and swords use metal and wood, arrows have a shaft and tip, fireballs have a bright core, and rocks have a lit edge. Each shooter keeps its own colours through impact.

Owner edits to the first six pages go in a private `gauntlet_front` directory beside the start snapshot. Both hero sheets share the four quarters. The builder reports conflicting edits to a shared pixel. To apply edits to score and initials sheets, run `python tools/gauntlet_score_sheet.py INPUT.json OUTPUT.json LAYOUT.json ...` and build with the resulting private colour map.

## Projectile sprites (1.3 test copy, 2026-11-28)

- The game has two player shots at 0x8430 and 0x8450, plus up to 16 four-byte enemy records from 0x5B20. The hook at 0x8CB6 remembers the shooter's kind before an impact clears bit 6. The hooks at 0x8DFB and 0x8EBF save the live bitmap and destination before the original plot. The 8 by 8 rock uses the low byte of each word. The wider plot combines two pairs of lower source rows onto shared scanlines.
- The original plot, its attribute writes, the game screen and the copies run as before. Before each shot the hook saves the scenery it touches in page 58. The tile pass uses the first saved copy of each cell, including when shots overlap. It uploads the next set of masks to unused patterns, switches the sprite attributes and hides surplus slots. The copy waits account for the extra drawing work.
- The four player colours are Thor's red-orange, Thyra's ice blue, Merlin's gold and Questor's leaf green. All four RGB samples occur in their respective character paintings. The demon fireball is orange and the lobber's rock is sandstone. Impacts keep their shooter's colour.
- The reference runs the game's two plotters on cleared cells, then compares those masks with the visible hardware slots. It checks the original composite cells at the copy and at interrupts. The main replay checked 837 shots, 222 erased slots and 2,364 interrupts with shots visible. Its 3,202 updates matched over 15,698 frames. One update was 197,458 T over the original. The extra block 2 run covered 94 shots in 1,900 frames, including 46 compact rocks.
- OverSpec captures from blocks 2 and 10 show three and four shots. All 349 shot pixels and 718 surrounding painted pixels matched. In a separate two-player run the wall trainer lets both players' shots travel through a painted wall. A tape playthrough reached level 1 with Steady speed, Infinite health and Shoot through walls.
- The private toolkit patch uses both US Gold tape sides and the original eight trainer blocks from the owner's 1.2 test copy. Both pace settings and all 256 trainer subsets rebuilt the expected complete NEX in 512 comparisons. Twenty simulated hand-overs covered each trainer individually, all off and all on at both speeds.

## Result (2026-11-19)
Techniques: `patch.hybrid-display-replacement`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

Whole recordings of blocks 1, 2 and 10 from the "rewind tape" prompt, and block 1 again from a cut in play (61,548 frames).

| | |
|---|---|
| Builds | from the play cut: gauntlet_p1_sprites.nex 1ad7e77e (painted, the original's pace), gauntlet_p1_steady.nex 255412ee, plain ad2ec631; blocks 2 and 10: ccb49e72 / 67e0ae62, 7c357316 / f60f6e52 |
| Verify | IDENTICAL on all four: 11,502 updates; every register with R and all game memory after each of the five hooks; 7,361,280 cells of the hidden copy against the painted map (2,396,518 painted cells shown); every 4th frame's tiles against the visible screen (10,735 frames, none off) |
| Tiles | at most 146 distinct tiles in a pass (205 slots); no cell left unpainted for want of a slot |
| Steady | the steady build's hooks and tile layer IDENTICAL on the first 3,000 frames of each (the wait itself: unit cases) |
| Unit | PASS: 25 cases (first pass on a dirty page, the same picture twice, the pass counter's wrap, no free slot, slots taken from cells off the screen, the steady wait from 0, 1, 2, 3 and 7 frames) |
| Negative | 5 broken builds a recording, all detected |
| Pace | the hooks take 0.03% to 0.08% of a recording's time less than the copies and the clear they stand for; an update within about 1,300 T, but the first (one clear's time, once) |
| Emulator | both builds of the play cut start and run in OverSpec (scripted, 4 captures each); nobody has played them |
| Known differences | none in the game. The steady build is a different pace by design: an update every 3 frames |

## Feasibility (2026-11-18; block 1's snapshot)
- 128K snapshot of the 48K game: 7FFD 0xD0 (ROM 1, bank 0, paging locked). IM 2 (I 0xDB, 0xDADA -> 0xA29F): sound and
  a frame counter (INC (IY+24) = 0x8497). The game runs in the main thread.
- A hidden copy of the screen at 0xC000-0xDAFF. Every update: `HALT / DI`, three stack copies (0x9CDC: the top third,
  the attributes, the rest of the 20-row window: 35,796 + 10,587 + 53,684 T, always the same), the handler called by
  hand, then the hidden copy cleared (0xB4FF, 34,357 T) and everything drawn again.
- Everything is drawn by four plain block plotters (0x9DD2 16 x 16, 0x9E4B 8 x 16, 0x9EA0 16 x 8, 0x9ED7 8 x 8): no
  mask, no shift, the block's attribute written to its cells. Creatures move on the 8-pixel grid, one ink on black.
- 284 block pictures in all 31 block recordings (607 with the walls' colour schemes), 867 distinct 8 x 8 cells in them;
  the monster generator's box is mixed at run time from 109 more cells.
- An update takes 3 to 8 frames (mean about 5): the slowdown the owner remembers. At most 189 distinct non-blank cells
  in the window at once (five long recordings).
- The tape's levels load in 31 blocks through the ROM loader; a block snapshot starts at the "rewind tape" prompt.

## Build (stage 2, 2026-11-19; asm/gauntlet_hooks.asm, nexclash/gauntlet.py)
Nothing of the game changes; the Next's tile layer shows a painted tile over each cell it knows.
- `e_c1 / e_c2 / e_c3` (the three CALLs of the copies): 28 MHz, the game's own copy, its own time waited out. Before
  the first copy the tile pass: each of the window's 640 cells of the hidden copy is looked up by its 8 bytes and its
  attribute (two 8-bit sums pick one of 1,024 chains; the entry's 9 bytes are compared); a painted cell gets a map
  entry and, when it has none, a tile definition (205 slots: the map's own bytes for the window's rows take 50 of the
  256; the slot no cell of this pass shows is taken, its owner forgets it); any other cell the clear tile.
- `e_cl` (the CALL of the clear): 28 MHz with nothing mapped and no wait (interrupts are on there and the handler reads
  the ROM); the time it saves is added to the first copy's target. It pays for the pass on a screen full of walls.
- `e_pre` (the CALL after the game's `HALT / DI`): nothing at the original's pace. Steady speed: the game at 28 MHz and
  each update shown 3 frames after the last (the original's fastest), by the game's own frame counter.
- The tile layer: bank 7's first 8K (the 48K game never pages it), map and definitions from its first byte, clipped
  to the window; palette of 16 lines, index 0 clear. The page is cleared by the first pass.
- Code in the alt ROM from 0x2800 (the game loads through the ROM below it); state page at slot 0, the tile layer's
  page at slot 2, the cell table at slots 3-5 inside the pass (interrupts off: the game's own DI).

## Panel (2026-11-19; owner: "Can you fix up the hud?")
- The status panel (screen rows 20-23: the class, score, health, keys, potions, the logo, PRESS FIRE) is drawn by the
  game straight on the screen. The tile pass copies its 4 rows aside, and each of its 128 cells that changed since the
  last pass is looked up by its bytes alone and drawn as 64 painted pixels on Layer 2's last page (lines 160-191), or
  cleared. Layer 2 lies over the ULA and the tile layer; its colour 0 is the transparent one.
- Why Layer 2 and not tiles: with the panel on the tile layer one pass showed 192 distinct tiles of the 195 slots left.
- A cell left of column 16 whose ink is its paper is hidden by the game (a number kept dark) and stays hidden. The logo
  (columns 16-31), which the game blinks and colour-cycles the same way, is shown steady: 45 cells redrawn at every
  blink cost about 55,000 T, and the brief asked for one painting.
- 69 panel cells painted by a second Codex pass (gold logo, red class name, parchment labels, bright digits).
- Verify: Layer 2's page equal to the painted panel after every pass; a unit case changes a digit on the screen.
- After the panel: builds gauntlet_p1_sprites.nex 546393f1, _steady e93290d1 (blocks 1, 2, 10: ed5bd3bd, c7984e3a,
  66c98358); all four recordings PASSED again; 6 broken builds each; pace -0.016% to +0.072%; block 10 has 21 of 2,041
  updates more than 5,000 T over (a pass that redraws many panel cells).

## Levels from memory (2026-11-19; owner: "Yes" to starting it)
- The tape's second side is 31 headerless blocks: the first with flag 0x80, the rest 0xC0. The game's loader (0x9203)
  asks the ROM (CALL 0x056B at 0x9247, up to 0x1100 bytes at 0xC000) for flag 0x80 at the start of a game and for 0xC0
  after that, so it takes whichever 0xC0 block comes next on the tape; it accepts a block by its 0xFF end mark and
  runs the block's own code at 0xC000.
- With `--tape SIDE_B.tzx` (profile `tape_sets`: US Gold, Erbe and Kixx hold the same blocks) the build carries the
  blocks in pages from 40 and answers the CALL from them (`e_load`: block 1 for 0x80, then 2 to 31 in order and round
  again from 2); the "start the tape" messages and their key wait are passed (`e_ld0`), the "rewind tape to start of
  side 2, then press space" prompt is a RET (0xB494).
- Proof: recording 1 holds the real tape load of block 1; the hook's bytes at 0xC000-0xD010 equal it. A unit case asks
  35 times and gets the blocks in tape order. Each later archive recording's snapshot holds its own block's bytes
  (blocks 2-31 matched to recordings 2-31 by content, runner-up far behind). From the end of recordings 1, 2 and 9 the
  next block from memory installs and the game reaches its next update.
- Runs in OverSpec from the block-1 snapshot: the attract loop, fire, "LEVEL : 1", the level.
- Not done: the record and the .nxc for the tape build; the title, the controls menu and the choice of character live
  in a front end that loads the main game from side A (the block-1 snapshot is the main game with player 1 = warrior,
  player 2 = valkyrie, Sinclair joystick keys); the valkyrie, wizard and elf, the thrown weapons and player 1's logo
  are not painted (no archive recording shows them).

## The whole game from the tape (2026-11-19; owner: "Yes go ahead")
- Side A: a BASIC loader, the front end (flag 0x80, 21,008 bytes at 0x8600: title, credits, the heroes' screen, the
  controls menu), then flag 0x81 (2,881 bytes at 0x73DA) and flag 0x82, the main game (30,583 bytes at 0x8400). The
  tape's loader (0xFF00) calls the front end, then loads the two blocks and jumps to 0x8400. The front end leaves the
  choices at 0xFFFB-0xFFFF (controls, player 2's hero at 0xFFFE, player 1's at 0xFFFF); the main game's start builds
  each player's 32 pictures (33 bytes each: attribute, 16 x 16) at 0x5F00 and 0x6320 from them.
- A build from the front end's snapshot with both sides (`--tape SIDE_A --tape SIDE_B`): the two blocks sit in pages
  from 52, the main game's with this build's CALLs already in it; `e_main` (the loader's instruction after the front
  end returns, 0xFF12) copies both and jumps. The loader's stack is in slot 2, so the hook uses none.
- The start: the archive's Main Title recording, cut at frame 72: its "stop tape and press space" is answered and the
  title picture is on the screen. The setup puts the printer buffer back (the loader's stack is there).
- Proof: the front end's recording runs the tape's own code (IDENTICAL, 2,153 frames). The hand-over is a unit case
  from the snapshot (both blocks where the loader puts them, the main game the tape's but for the build's sites,
  nothing else written) with one broken build. No recording crosses the hand-over or a level change.
- The cell table has a fourth page at 0xE000 during a tile pass (1,999 cells; a hook has its own stack and interrupts
  are off, so the game's stack page can be away).
- The other heroes: the valkyrie, the wizard and the elf (32 pictures each, taken from the game's own tables after its
  start with each choice) and the panel's cells for them are painted (377 cells added; 15 palette lines).
- .nxc: made by the nxc repository's tool against the tape set (`make ... --also SIDE_B --start gauntlet_start.z80
  --tape-bank 20..28`): the main game and the level blocks are copies from the player's tape, none of them carried;
  it rebuilds both builds byte for byte. "Steady speed" is a toggle, off by default.

## Painting (2026-11-19, first pass)
- Sheet of 716 pictures (607 tiles with their colour schemes, 109 generator pieces) painted by a Codex pass after the
  arcade game (58 colours, 9 palette lines); the owner's painting folder `nexclash-gauntlet`; `sheet2colours.py` makes
  `gauntlet_colours.json` (1,553 cells), kept beside the snapshots: it holds the game's pictures, so not in this repo.
- 216 cells are painted differently in two pictures that share them (the first is kept).

## Hardware checklist

Version 1.2 was played on a KS3. For 1.4, check the hero pointer and player prompt, two-player fire, a lobber, the initials cursor and both pace settings on a real board.

## Open
1. 1.4 was played on a KS3 (good); 1.7 is not yet. Steady speed: the owner has not tried it.
2. The painted map holds the game's pictures: the playfield's and panel's are still in the .nxc (1.7 moved the
   front end's to the .nxb).
3. The owner has not reviewed the painting (tiles, panel, the three later heroes) in play.
4. Check the class tables and changing initials on the board.
5. Kixx and Erbe tapes hold the same blocks (profile `tape_sets`); the .nxc accepts the US Gold set only so far.
6. 1.7: the owner's front sheets belong in the reference.

## Decisions
- 2026-11-23 (owner): show the game's original hero and monster shots as flat-colour hardware sprites, keeping the game screen intact.
- 2026-11-19 (owner): "Go ahead with you recommendation": everything painted, on the tile layer.
- 2026-11-19 (owner): the slowdown "might be an opportunity to fix that in the nxc patch option": the steady build.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [local: live front end] Reuse the tape screen underneath transparent Layer 2 regions for selection and flashing. The same character picture needs separate centre states for player count and hero selection.
- [local: projectile masks] Run the actual plotter on blank cells for its reference mask. The wide Gauntlet plotter advances C instead of D twice, so simply expanding consecutive source rows distorts its drawing.
- [local: a clear's speed-up pays the pace] e_cl must run the clear at 28 MHz (its saved time pays for the tile
  pass) and give back the caller's speed within STACK (6 bytes): A kept for the clear, the speed below it, EX (SP),HL
  to restore it without touching the clear's outputs (F = 66, B = 0). The replay alone passed a fix that lost A:
  it always enters with A = 0 at 3.5 MHz; the unit case at speeds 1-3 caught it.
- [kb lesson.grid-blocks-no-plot-hooks: this game's design] A game that draws only grid-aligned blocks needs no plot hooks: the picture is looked up
  from the finished hidden screen, so nothing of the game is touched and scrolling needs no tracking.
- [kb lesson.pace-window-needs-tick: this game's hooks] A pace window longer than a frame loses a frame unless its clock is read inside it: the
  pass on a full screen took 70,000 T too long until it read the clock every row.
- [local: this game's hooks] A hook where interrupts are on cannot map the state page when the handler reads the ROM:
  the clear's hook only changes the speed and its saved time is waited out in a hook that runs with interrupts off.
- [local: this game's verifier] A broken build must be one the data can show: "attribute not compared" cannot fail
  here, because the attribute already picks the chain.
- [kb lesson.snapshot-intake-state: this game's intake] The archive's block snapshots are taken at the "rewind tape" prompt; a build that starts
  in play needs the recording cut at a frame where the game waits at its HALT.

- [local: this game's tape] A multiload's blocks and a front end's hand-over need no recording across them to prove the
  bytes: one recording that holds a real tape load fixes the layout, and the rest compare with the tape file itself.
- [local: this game's colours] Pictures no recording shows can be taken from the game's own tables once its start is
  understood (the heroes), but anything drawn at pixel positions (shots) has no finite set of cells: decide that at
  the design stage, not after the painting.
- [local: this game's start] A front end's snapshot can open on a tape prompt: cut the recording past it and the build
  opens on the title, with the cut's recording still proving the rest.
- [local: this game's tape start] TAP1 fills a tape bank only where 16 or more bytes match the tape: bytes between
  a build's sites closer than that are missing with the fix off. A loader that hands over code from those pages
  restores those spans from its own table and is checked on the .nxc's real pages.
- [local: this game's pack job] A model of slots keeps one copy a slot: a page mapped at two slots at once (the
  reader's buffer at slot 4 and 6) lost the second entry's writes. Map each slot back before the next entry, and
  have the model refuse a page at two slots.
- [local: this game's negatives] A broken reader must be one the case can show: junk between two strips passed the
  missing end check, as the next strip started there anyway; the case puts the stray byte at the entry's end.

## Lesson use
- [none: 1.7 read no shared lesson; the pack job follows docs/formats/NXB.md, Cobra 1.5 and Game Over 1.4]

## Friction
- environment: [local: art inventory] The owner painting folder was unavailable. The private map, original tables and 31 level recordings supplied the inventory.
- reuse: [local: this game's module] the Simpsons engine's hook runner and report shape (that branch is not merged).
- retries: [local: this game's hooks] three pace fixes (debt cap, the clock in the pass, the clear as a second source).
- environment: [local: this machine] `auto` on a whole block takes about 10 minutes; three in parallel.
- hand-rolled: [local: this game's module] a paged memory view for five pages, the tile layer and Layer 2 as plain pages.
- scratch: [local: private run folder] NOTES.md and collect.py; the trace and timing scripts were session scratch.

## Technique use
- patch.pace-limiter: helped; its debt carried the tile pass's cost to the later copies' waits.
- patch.preserve-r: helped: the library in the wrappers, an inline form where nothing may be mapped.
- patch.hybrid-display-replacement: helped: the idea of a Next layer over an unchanged original display; here the
  original's routines are not replaced at all.
- patch.restore-speed: helped: the library in the wrappers.

## Stage log
- 2026-12-16: NXC 1.7, the front end from the .nxb; a model card; OverSpec under NextZXOS.
- 2026-12-01: NXC 1.6, fix off with no tape. Read e_main/e_load and the level loop (0xB381, 0x8503, 0x9175); one JNext run with a forced level exit.
- 2026-11-28: 1.4 private test copy. Read both engine and hook implementations to trace front-end bank changes, live pointer updates, the projectile upload and panel lookup. The tape menu route and private editable sheets accompany the published-format patch in the test folder.
- 2026-11-28: 1.3 test copy. Read the engine and its hooks to locate the pre-copy display pass, trace both projectile writers and extend their same-state verifier. Generated both records' builds and the private tape patch.
- 2026-11-18/19: stages 0-2 in one session (32 recordings replayed, the art set counted, a Codex painting pass, hooks,
  verifier, steady speed), about 4 h, about 60 tool calls, 3 user rounds.
