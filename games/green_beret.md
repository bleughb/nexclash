# Green Beret (Imagine, 1986; 48K) - engine `green_beret` (pilot game: unattended, no hardware)

## Next session
Stage 4. 1.4 test: the menu toggle "Painted scenery" (the owner's painted stages and stage intros on Layer 2) is a test
copy in ~/nxc-test/Green Beret 1.4 test/, not yet played by the owner. 1.3 (Spectrum grey ring, combined Enhanced) still
awaits a physical Next test.
Inputs: pilot run folder (green_beret.z80 md5 c1a76349, work/reference/green_beret/*.rzx), the owner's pictures beside
the snapshot (the record's inputs; auto builds the painted outputs only when they are there).
Start with: the owner's answers on the 1.4 test (below, "Painted scenery: decided here"), then the hardware checklist.
Read: this file. Open: everything under "Open".

Techniques: `detect.gameplay-screen-readers`, `detect.tracked-unit`, `patch.runtime-colour-map` (recipe and results: docs/records/green_beret.json)

## Painted scenery (1.4 test, 2026-12-01; pilot runs/green_beret/painted-scenery)
A toggle over 1.3 (kind 3): off is 1.3 byte for byte; on, the owner's painted stages scroll on Layer 2 under the
sprites and his painted intros replace the game's. nexclash/green_beret_painted.py; design and sites at the top of
asm/green_beret_painted.asm. auto builds it when his pictures are beside the snapshot (the record's inputs).
- Scroll: a step = FFB1 + 1 = 2 px (AA0C at A386 and A3CB, the blit at A38C). After every blit of play the ground is
  the stage picture at world x = 2*(FFB1-112) + screen x - 16 on all four recordings (pilot work/scrollproof.py) but
  the truck AF12 parks at stage 1's end; the grass (A75D) runs on its own 8-px counter.
- Layer 2, by measurement: a tilemap fits only bank 5 (game RAM) or bank 7's first 8K (211 tiles; stage 1 needs 244
  in one view). Stage store: 8x8 blocks of colour indices + a column-major map, ZX0-packed per page; 2 pixel
  columns a step. 48,606 bytes in 1.3's zero pages 39-45 and the alt ROM's 0x3CB0-0x3CFF (bank 47's copy), the same
  on both colour builds; Layer 2 (bank 26) and the stores (pages 58-70) at run time only.
- The game's own drawing over its scenery shows through (Layer 2 index 0 = 0xE3): AB60's changed pixels for one
  update (weapon shot, truck), text in the window in play (GAME OVER), the parked truck where the buffer differs from
  the original ground. Rocket noses: his picture has background there; the game's nose shape is painted in, in his
  rocket's colours (`nose`). Intros: revealed with the game's own column; the name's colour cycling is not shown.

Results (2026-12-01, builds 741cdbe3 painted, 7a6653d4 Enhanced + painted; off = 3bc33732 / 75b25faf):
green_beret_painted.verify on the four recordings, each build: 172,914 hook events, every register (but R) and all
game RAM as the original's after each; 22,521 updates read back (726,437,376 window pixels) equal to the painting at
FFB1 but the 236,236 parked-truck pixels and 20 GAME OVER cells; 5,828 AB60 plots, all 676,121 changed pixels shown;
the intros (6.4M pixels) and the stage reveals (8.1M) read back. Pace (the toolkit's meter, JNext 1.1.104, keys
keyed to updates, lockstep at every update, 300 updates a scene): painted quiet +0.18%, busy +0.49%, sound +0.49%;
with Enhanced +0.36 / +0.49 / +0.56%; 1.3 0.00% (longest interrupt gap 79.9 ms against 39.9: the intro's first
column and the stage's first view). OverSpec 72e9179: the four stages, intros, stage clear, Enhanced.

## Painted scenery: decided here (the owner was not asked; say so on the test)
1. Rocket noses: the game's shape in his rocket's colours (his picture has background there).
2. AB60's drawing (the weapon shot, the truck) and GAME OVER show through in the game's own ULA colours.
3. The intro's stage-name colour cycling is not shown (his painted name is static).
4. Painted scenery with Enhanced: both on together (his painted figures over his painted stages).

## Current colour choices

The normal build produces the plain conversion, Spectrum sprites and Enhanced sprites. Both sprite choices have a tape-loading-screen variant. The patch menu offers one Enhanced set. It combines the coloured stage intros with the owner’s arcade painting.

Spectrum uses swatch 15 for the one-pixel dark grey ring, RGB333 333 (109, 109, 109). A ring pixel must be in the four-connected exterior and touch the original black ink in one of eight directions. Across 134 figures there are 12,490 ring pixels, including 1,221 beyond the source rectangles.

Enhanced uses swatch 2 for black. The 8,962 navy pixels on the original ink turn black. The 3,176 navy pixels painted on non-ink keep their RGB in swatch 15. All 4,958 painted grey rim pixels are transparent. The two prone frames at `9880` and `98E0` include the owner’s corrections from the painting PNG.

## First Enhanced intro build (1.3 test, 2026-11-27)

Menu option 8 starts off. In this earlier intro-only test, the default loading build was `b65abbdf8cb470307ee527b69a2f0205`. Enhanced loading was `915f4ee12d950aaf1961a4030a651261`. Both retain the tape menu and the gameplay sprite treatment from 1.3.

The screen uses scenery tiles. The renderer reads one brick at $77A0 and eight prisoner tiles at $77F0..$782F. The four gameplay plotters had zero hits during the first intro. A bank-7 tilemap holds 1,280 map bytes and eleven 32-byte patterns. The second ULA palette lets the original brick reveal, text masks and four shadow columns show through. The message uses the arcade's teal and stage names use the orange STAGE label. The stage table at $A304 supplies all four names.

The tile clip advances eight pixels at each original attribute-column update. This keeps stale bitmap bits in the unrevealed area black. The entry at $A21D takes 1,862 T. The column at $6658 takes 429 T. The exit at $A4AE through the next table read takes 272 T. All three match the original. The exit restores the normal display before the HUD wipe at $A4DE. In OverSpec, all four stage displays matched the expected 256 × 192 pixels. Six 320 × 240 samples outside the intro matched the 1.3 build. Both colour choices passed the four recordings, each covering 84,810 input frames and 32,810,944 gameplay picture-pixel comparisons. Enhanced also passed the 28 column checks and all three deliberate display faults. Evidence and the playable menu are in the pilot run `green_beret/enhanced-captives`.

## v1.0 for the .nxc (2026-11-06, pilot runs/green_beret/nexclash2, refactor-final ecabb13)
Owner, after playing the INF1 build (462c599c): trim the white edge, then push. Edge rule `trim_pixels` (figures of
0xA78F of 12+ lines): a non-dark pixel outside the figure and more than 1 px from every dark pixel is transparent,
applied as the colour map's transparent bits (`trimmed_map`); 56 images, not the player's frames nor the 8-line
weapons, mines keep their mask. Hooks latch the game's clock (NR 7) and write it back at exit. Alt ROM: the whole
image is Sinclair's ROM from bank 47 + the hooks. R: not kept and not needed (the game tests only bit 7, which the ISR
sets; work/v1/rtest.py). Results then (simulation, JNext 1.1.104): replay IDENTICAL on the 4 recordings, 106 figure
units, 52 clock cases, 18 of 18 negatives; pace +0.00% quiet, +0.09% busy, +0.06% sound; .nxc 975489b8. Open then:
the 128K file's title screen (another snapshot), trainers not re-run in JNext.

## Inputs
Snapshot: archive "Green Beret (1986)(Imagine)[a2][a2].z80", md5 c1a76349d08289810323bae0e62a9102. 48K, at the control menu, PC 0x8273 in RAM, IM 2, EI, SP 0xFEFB, no BASIC, ROM used only as harmless data reads (0x0000, 0x0100, 0x0200: erases at an unset address).
Why not the plain "(Imagine).z80": it stops in BASIC at PAUSE 0 (PC in ROM, md5 486eefea), which a .nex cannot resume on ROM3 (docs/LEARNINGS.md). ZXDB filecheck returned 502 for every MD5 at the time, so the listing of [a2] is unconfirmed; a 128K release exists, "(128K).z80", b742f799, ZXDB entry 0002134 from the pilot's candidates, same game with AY: not converted.
Keys: 1 keyboard, then any six keys (these runs: Q A O P M N for up, down, left, right, stab, shoot), Y at HAPPY, stab at STAB TO START.
Recordings (no Fuse, work/lib.py + rec_*.py, biased random keys; cheats only in the RZX snapshots):
| Recording | Frames | Cheats | Reaches |
|---|---|---|---|
| gb_nocheat | 16,778 | none | stage 1, deaths, game over, restart |
| gb_cheat | 26,018 | lives, immunity | stages 1-3 up to the end of stage 3's run |
| gb_weap | 12,012 | + weapon, ammo | stages 1-2, weapons, shots, pickups |
| gb_stage4 | 30,002 | + stage poke 3 | the prison camp stage |

## Clash check (work/clash_check.py, gb first run d4, 20,001 frames)
Plots 25,485. 44.3 % of figure plots span more than one attribute. Ink pixels 3,495,540: 0 % non-black: figures are black ink. Body pixels 3,673,643 (mask 0, gfx 0) show the cell's paper: 44.1 % of plots show their body in two or more colours (bright cyan, white, cyan, red, green, yellow). Figures never write attributes.
Kind: between A and B. Figures have black ink and leave attributes alone, as B, but their bodies take the scenery's colours crossing cells, like Cobra (49-57 %). Owner's verdict: clash. No colour option in the menus (only key choice). Build.

## Rendering model
Loop A37E: wait on R bit 7 (set by the ISR's LD R,255), A386/A389 in-place scroll of the sky scenery (0xAB18: reads the screen, each byte := the next), A38C blit (0xA9B9, DI, LDI chain from the buffer 0x8000-0x87FF, lines 104-167, 28 columns), A38F CALL 0xA5FE figures, A392 CALL 0xC21A, logic, A3B0 score, A3E9 EI. About 2 TV frames per loop.
| Plotter | Site | Draws | Data |
|---|---|---|---|
| 0xA78F | 0xA7DF | player, enemies, explosions etc | 4 bytes x 2N lines, gfx via SP, mask via BC, preshifted 4 phases, cell-aligned x; y < 82 ORs with no mask |
| 0xA8BA | 0xA8E8 | small masked objects | 2 bytes x 8 lines, (mask, gfx) words, 4 phases |
| 0xAFA5 | 0xAFD8 | bullets | 2 bytes x 3 lines, OR only, erases its old image first (leaves holes in fresh scenery: an original glitch) |
| 0xAE40 | 0xAE5D | ground mines (called inside 0xA5FE, after the figures) | 3 bytes x 6 lines, mask + gfx, line 162 |
Left on the ULA: scenery, HUD, text; 0xAB60 (the 8-byte x 16-line weapon shot, drawn after the frame end, over figures in the original, under them here); 0xADB2 (opaque 4-byte stage-1 scenery strip, lines 88-111).
Dropped: a figure at column 29+ wraps its last bytes to the far side a row down, in the original; at column 31 that reaches visible column 2 for a moment (frame 19032 of gb_stage4). The sprite clips at x 239 instead.
Readers of the screen, `scan --writers`: the plotters' own AND, the scroll, a wipe, the attribute effects; nothing decides on pixels (verify compares all memory).

## Build design
The original plot code still runs, with its screen writes redirected: each plot site maps Next page 26 at slot 2, so 0x4000-0x57FF land in a scratch screen; the plot's end unmaps. So a plot leaves every register as the original and takes the original's time; only hook time adds. The one exception: the mine plotter leaves its last screen read in AF', proven dead on every event by running on for 12,000 instructions with both values (verify's dead_af).
Sites: top of asm/green_beret_hooks.asm, SITES_ORIG in the module. Code 772 bytes in alt ROM image 1 at 0x386E, 492 in page 26. State in page 26 at 0x5800-0x5FFF: cache keys, stamps, class table, BUF; ISR touches none of it. Interrupts are off in 0xA5FE.
Sprites: 4-bit 16x16, up to 2 x 2 per figure. Cache 32 entries of 4 patterns, keyed gfx, mask low, lines; the entry idle longest goes, never one on show (age < 2). Frame end hides the slots not plotted; the two screen wipes (0x64F4, 0x64E6) hide all. Clip x 16-239 (margin columns are black on black).
Tail: 54 bytes at 0x8342 in both builds, put back before the game starts (restore_tail, Alien 8's method): the tail jumps to the alt ROM image's free span after the register block (0x38B8 plain, 0x3BCF sprites), which copies a backup over it and runs the tail's register restore again. That scenery-buffer row is NOT written before read: the screen copier (0xA9C7) shows it before the first draw at the start of play, so the old builds showed the tail's bytes for 0 to 26 frames (median 11, gb_nocheat; the snapshot holds zero there). rom_paths' tail proof (2026-11-04) caught it on 2026-11-23; work/tailtest.py compared RAM at checkpoints and missed it. No span is write-first in all four recordings. The plain build carries an alt ROM (Sinclair's) for this. Booted to the game PC 0x8273: plain RAM equals the snapshot, the sprite build differs only at the hook sites. First choice 0x9400 was graphics of stage 4: the stage-4 recording's scan caught it.
Colour route: Spectrum stores the padded patterns in pages 28 onward. Page 27 maps the source address to the pattern and its on-screen origin. Enhanced keeps the arcade colour planes and per-cache-entry palette offset. Each Enhanced group has 15 opaque swatches. Swatch 15 holds navy detail. Both sheets use canvas grey (100, 100, 100) for transparency.

## Painting sheets

Build both choices with `python nexclash.py auto GAME.z80 --no-record --nex -o OUTPUT`. The owner's 5,225-entry painting is the Enhanced default in `docs/profiles/green_beret_arcade_colours.json`. Export its 1:1 sheets with `python -m nexclash.green_beret_art GAME.z80 OUTPUT`.

Import the edited PNG with `python nexclash.py recolour OUTPUT/green_beret_enhanced.nex EDITED.png --layout OUTPUT/green_beret_enhanced_PAINTING_SPRITES_layout.json --game green_beret`. Substitute the actual build filename when the snapshot has a different name. Keep each PNG beside its layout. Use the refreshed pair and painted NEX for the next edit.

## Defaults taken (a human would have decided these)
1. Every figure a sprite, from every caller of the four plotters. 2. Scenery, HUD, text on the ULA. 3. Depth: plot order, all sprites over all scenery. 4. Colours: figures have none of their own (ink black, body the cell's paper). Default chosen as Cobra: bright white body, black dark pixels; nothing painted. 5. No menus over the play area; GAME OVER is a ULA box in the sky, figures stay frozen as sprites.
ALWAYS-ASK, decided here: solid: follows the mask everywhere, so in the sky (y < 82), where the original has no mask, bodies are opaque white rather than see-through. Bullets and mines: mines as sprites with body; bullets dark only. The weapon shot (0xAB60) stays on the ULA: behind figures here, in front in the original; its body is the cell's paper. CLOSE CALL for a human.

## Lessons
- [local: padded sprite edge] Flood the exterior on a padded raster. The four plotters include black pixels on source boundaries. Isolating each emitted hardware figure catches lost margin pixels and palette bank errors on frames the recordings seldom draw.
- [local: stage intro] The name is selected at $A1FF before the wall is built. The stage-4 recording starts after that selection and retains MISSILE BASE. Set $FFDF to 3 before $A1FF to see PRISON CAMP. The first HUD wipe is inside $A46A. Returning from that routine is too late to switch the display back.
- [local: start screen] A snapshot saved after the tape's screen was overwritten loses what the original shows behind
  its menu; the build can put the tape's screen back in screen memory at the start (the boot check sees it through the
  patch's apply, the replay never touches it) and the .nxc shows it while patching (build_screen=nex).
- [deferred Open: reconsider when a second game's survey misses a plotter that a pixel-vs-sprite check finds] [kb lesson.survey-misses-plotters] The survey's routine table missed the mine plotter and the small plotter's order; a comparison of original pixels and sprites found both, by frame.
- [kb lesson.redirect-slot-2-scratch-screen: a plot that keeps running into a scratch page] Redirecting slot 2 keeps every register and the timing with almost no hook code: no padding, no register model. Works where the game does not read the screen for logic and the ISR stays out of slot 2.
- [kb lesson.prove-free-memory-by-access-scan: a scan on one stage is not enough for a tail] 0x9400 looked untouched until the fourth stage's recording.
- [doc LEARNINGS 2.2 Memory proofs] The scenery buffer looked written-before-read by a RAM-at-checkpoints test, but the copier puts it on screen before its first draw. The import carried a stamp from before the tail proof, so the 11-04 census never saw this game.
- [local: my error, nothing general to change] `dec l` between CP and JR NZ made every cache lookup hit: use `dec hl`, which keeps the flags.
- [kb lesson.reach-states-by-poke: stage poke] 0xFFDF poked just after the start reaches a later stage; the display's STAGE shows 01.

- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] A toggle cannot add banks: Painted scenery's code
  and 47,683 packed bytes went into pages 1.3 lists and leaves zero in both colour builds; Layer 2 and the stores in
  run-time-only banks. Bytes for the alt ROM past a build's hook range must go into Sinclair's ROM copy (bank 47): the
  stub copies the hook page only to the register block (the first build's trampolines read 0xFF on the machine).
- [deferred Open: reconsider when a third painted-scenery game needs a layer] Painted scenery has a cell-step layer
  (Skool family) and a pixel-step one (this game): merge them into one shared layer and read-back checker then.
- [local: my error] A hook that saves both register sets with EXX must swap back before it reads the game's HL: the
  text and AB60 hooks read HL' (cyan bars in the first OverSpec run; the model verifier then pinned it).
- [local: this game's printer] It also prints into RAM (0x67E1..): a text hook keeps to screen addresses.
- [local: my error, nothing general to change] A routine that unpacks through slots 6-7 must put the game's pages back before the next game variable is
  read (FFDF and FFB1 read garbage after the first unpack; the stage-2 reveal scrolled wrong in the model).
- [kb lesson.reach-states-by-poke] OverSpec: choose a stage by poking FFDF at the intro's first reveal column (0x6644),
  set after the start key's first frames; a breakpoint set before a `keys` step is met inside it and `continue` runs on.

## Friction
- reuse: [none: the engine came in whole from the pilot clone]
- retries: [none: the rebuild gave the published d982d5ae first time]
- environment: [none: the record's sprite MD5 still named the build before the edge trim; corrected on import]
- hand-rolled: [none: nothing written by hand in the import]
- scratch: [local: dropped] 2026-11-23: gb_tailspace.py (bytes no recording reads before writing; the tool gap is BRIEFING C2 #46) and gb_tailglitch.py (frames from the tail's first read to its first write; result in Build design).

## Technique use
- detect.gameplay-screen-readers: helped. detect.tracked-unit: helped. patch.runtime-colour-map: helped, simplified to a keep plane.
- detect.gameplay-screen-readers: helped (Painted scenery: `scan --writers` found every writer of the play window and
  the buffer, the stage-end truck's AF12 among them).

## Stage log
- 2026-12-01: Painted scenery (1.4 test): the scroll found and proven on all four recordings, Layer 2 chosen by
  measurement, the toggle built over both colour builds, a model verifier (every hook event, Layer 2 read back after
  every update), OverSpec captures from the patch menu, pace. Read the engine's auto, the hooks' setup and intro code,
  the Skool family's shared layer (origin/add-skool-daze) and Super Tank Simulator's painted hooks for their model.
- 2026-11-27: Combined the two Enhanced treatments, carried the approved map unchanged, and added the Spectrum ring. Read the engine, art and intro modules and the hooks together to reconcile setup addresses, plane formats and verifier assumptions.
- 2026-11-03 stages 0-3 in one session (pilot, unattended), about 1 h, ~55 tool calls, 0 user rounds.
- 2026-11-23 maintenance: the full re-verify for the Codex review PR failed the tail proof; restore_tail in both builds, record MD5s, re-stamped.

## Results (stamped 2026-11-23, `selftest.py --game green_beret --verify --stamp`, NEXCLASH_MAINTAINER=1; simulation only)
Builds (restore_tail, automap off): green_beret_sprites.nex bdfaa782be7651d631fb1eabd2b51598, green_beret.nex 0679156534b3372bfb2280262b39bcb1; boot OK. ROM paths COMPLETE, pass: both builds, every recording, every ROM byte the game runs as recorded, tail put back before the game starts. First stamp 2026-11-03 (462c599c, before the edge trim and the tail proof); a first try then failed on 4 pixels (margin wrap, frame 19032 of gb_stage4), and the verifier counts wrapped bytes since.
| Recording | Frames | draw | plot | plot2 | mine | small (outside draw) | wipe | Picture pixels | Verify |
|---|---|---|---|---|---|---|---|---|---|
| gb_nocheat | 16,779 | 991 | 3,061 | 41 | 59 | 312 (32) | 14 | 1,346,040 | IDENTICAL |
| gb_cheat | 26,019 | 8,065 | 34,185 | 1,196 | 4,059 | 1,917 (20) | 14 | 14,539,816 | IDENTICAL |
| gb_weap | 12,013 | 3,575 | 13,850 | 310 | 1,368 | 358 (8) | 10 | 4,883,792 | IDENTICAL |
| gb_stage4 | 30,003 | 9,890 | 40,316 | 1,169 | 4,385 | 1,532 (4) | 2 | 14,386,232 | IDENTICAL |
Every hook ran. Allowed differences are counted in the report, not failed: sky pixels above line 104, holes the small plotter erases, margin-wrap bytes. So "IDENTICAL" covers registers and memory but the screen and AF' after a mine plot, and the picture below line 104 apart from those two named exceptions.
Unit PASS (geometry at the edges for all four plotters, cache, hide, slot guard, colours). Negatives (2026-11-03) 16 of 16 DETECTED: 15 on gb_weap to frame 6000, "wipe keeps sprites" on gb_cheat to frame 14000, since gb_weap has no wipe with sprites up in that span (it was MISSED there). Two ("plots reach the ULA", "plot end leaves slot 2 mapped") were detected by the replay crashing on a bad opcode, not by a comparison. Negatives ran on the same hook code as the stamp; only verifier reporting changed after.
JNext 1.1.104 headless: both builds reach play, and stage 2 with trainers 1 and 7 (png/green_beret_jnext.png). Sprite-only layer: jn/s3000lay.png. Same schedule: game counter 53 in 400 frames in both builds, cold cache; same scroll at frame 14000. One sample, not a timing proof. Hook cost, modelled: about 47K T at 28 MHz per draw on gb_stage4.
Colour route: recolour on a throwaway painting 1.3 s; JNext showed it (jn/painted.png). Not the default.

## Hardware checklist for the 1.3 test build
1. Boot: control menu; 1, six keys, Y, stab. 2. Figures stay white and black across cyan, white, red scenery; no attribute squares on them. 3. Sky: bodies white above the scenery. 4. Weapon shots behind figures. 5. Stage screens, game over, restart: no stray sprites. 6. Speed against the plain .nex. 7. The first frames of play: no stray pixels in the scenery (the old tail showed there).

## Hardware checklist for the 1.4 test (Painted scenery)
1. Menu: 9 Painted scenery on (with and without 8 Enhanced colours), ENTER: the painted intro is revealed column by
   column, then the stage's first view the same way. 2. Play: the painting scrolls with the figures, no tear or jump
   at a step; the panel and the black margins as before. 3. Weapon shots and the stage 1 truck show over the painting
   (in the game's colours). 4. GAME OVER shows. 5. Stage clear and death: the next intro and the stage come back
   painted, no stale picture. 6. Speed against 1.3 with the toggle off. 7. Toggle off: 1.3 exactly. 8. The shown-through pixels are
   see-through, not magenta (index 0 relies on the global transparency 0xE3, as 1.3's Enhanced intro does).

## Open
- 1.4 test (Painted scenery): waiting on the owner's play test and his answers to "Painted scenery: decided here".
  The stage 3 end and the stage 4 boss paths are not in any recording; stage 3 past pixel 1984 and stage 4 past 3690
  were read back only in OverSpec captures, not in the model verifier.
- 1.3 (2026-11-27, owner's KS3 round on 1.2): no white edge (the edge rule drops 1.0's 1 px ring too: every body
  pixel outside the outline is transparent) and the game's menu on the tape's loading screen again
  (green_beret-loading.scr in screen memory at the start, and in green_beret_sprites_loading.nex so the .nxc shows it
  while patching). Waiting on the owner's KS3 test. 1.2 played on the KS3 2026-11-27, good.
- Stage 3's end (helicopters) was reached by cheat, not finished by the bot; the true end of the game unreached. Boss paths of stage 4 not reached.
- Physical KS3 test of the Spectrum ring, the Enhanced sprites and the intro-to-play transition. The stage 4 boss and the ending still need recordings.
- 2026-11-27: 1.3: edge ring removed, tape loading screen at the start + _loading build; quick replay of gb_weap and gb_cheat (3,000 frames each) IDENTICAL, units PASS (106 edge-rule figures).
