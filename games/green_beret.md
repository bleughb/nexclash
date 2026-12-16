# Green Beret (Imagine, 1986; 48K) - engine `green_beret` (pilot game: unattended, no hardware)

## Next session
Stage 4. 1.5 test: Painted scenery from green_beret.nxb beside the patch; test copy and release candidate in
~/Dev_Projects/nexclash/test/Green Beret nxb/, not yet played by the owner. The release candidate needs a loader that
reads INF1 nxb and writes the pack's path; nxc's of 2026-12-16 does not, so only the test copy shows the paintings.
Credits (Jon, 2026-12-16): he painted the figure colours, stages and intros; INF1 colours_by and credit name him
(the .nfo's Enhanced source).
`selftest.py --game green_beret --verify --stamp` is due (the record's painted MD5s changed): a maintainer runs it.
Inputs: the record's (green_beret.z80 c1a76349, four recordings, the owner's pictures beside the snapshot).
Start with: the owner's KS3 test of the 1.5 test copy (checklist "1.5" below), then the 1.4 answers ("Painted scenery:
decided here").
Read: this file. Open: everything under "Open".

Techniques: `detect.gameplay-screen-readers`, `detect.tracked-unit`, `patch.runtime-colour-map` (recipe and results: docs/records/green_beret.json)

## Painted scenery from the .nxb (1.5, 2026-12-16; evidence/2026-12-16-nxb-green-beret)
The eight pictures and their palette moved out of the .nxc into green_beret.nxb (draft 1.0, codec
nxc.layer2-blocks8-zx0@1, docs/formats/NXB.md), read through the shared reader asm/lib/nxb_reader.asm on page 40
(INF1 `nxb=green-beret-1986 green-beret.stages.1 1 20:1024`), into pages 72-79 (banks 36-39, free in every build); all below page 96, so a 1MB Next holds it.
Keys: stage n kind 0 number n, its intro kind 1, the palette kind 2 number 0.
- Where it reads: the game already stops for an intro, so the reader loads there, not by streaming: at the intro's
  first column the palette (once a session) and the intro's picture, at its second the stage's; the stage's pages
  unpack one a column while the intro shows. An intro with no picture still loads its stage in its columns.
- No pack, a wrong one or a spoilt entry: that stage or intro has the game's own scenery, Layer 2 off, not tried again.
- The recipe: the pack's entries pending assets, both ways (`python -m nexclash.green_beret_painted
  export|import|roundtrip`); the cheats and loading screen NXCR assets (nxc exports, recipe_codecs reads back);
  features for every hook and cheat.

Results (builds: painted 2511c29c, Enhanced + painted 2142aa2e, off 3bc33732 / 75b25faf unchanged; pack 48,594 bytes,
SHA-256 0be50115):
green_beret_painted.verify, the pack on a model card (nexclash/esxsim.py serves NextZXOS's calls and checks the
automap, the alt ROM, DI and the caller), each build on the four recordings: 172,914 hook events IDENTICAL, 22,521
updates read back (726,437,376 pixels); card reads in 14 intro hooks (90,946 bytes), none at a first view or in play;
the longest hook 325,372 instructions (the stage's read, the intro's second column), the longest without a card
read 75,915. No pack and two spoilt-entry cases (stage 2 + intro 3, intro 1 + stage 3): the same recordings IDENTICAL,
no failures; a pack of another game_id, fits or codec: its header read (512 bytes), refused, the game's own scenery.
OverSpec, NextZXOS, nxc's loader: card reads in the two intros only (evidence README).
The .nxc: 64,552 bytes (1.4's was 108,334), the toggle 5,292 bytes (1.4: 49,038).

## Painted scenery: the design (1.4, 2026-12-01; pilot runs/green_beret/painted-scenery)
A toggle over 1.3 (kind 3): off is 1.3 byte for byte; on, the owner's painted stages scroll on Layer 2 under the
sprites and his painted intros replace the game's. Design and sites at the top of asm/green_beret_painted.asm.
- Scroll: a step = FFB1 + 1 = 2 px (AA0C at A386 and A3CB, the blit at A38C). After every blit of play the ground is
  the stage picture at world x = 2*(FFB1-112) + screen x - 16 on all four recordings but the truck AF12 parks at
  stage 1's end; the grass (A75D) runs on its own 8-px counter.
- Layer 2, by measurement: a tilemap fits only bank 5 or bank 7's first 8K (211 tiles; stage 1 needs 244 in one
  view). Stores: 8x8 blocks + a column-major map (the .nxb codec), unpacked into pages 58-70; Layer 2 pages 52-57.
- The game's own drawing over its scenery shows through (index 0 = 0xE3): AB60's changed pixels for one update
  (weapon shot, truck), GAME OVER, the parked truck. Rocket noses: the game's shape in his rocket's colours.
1.4 results kept by 1.5: 5,828 AB60 plots, all 676,121 changed pixels shown; the parked truck's 236,236 pixels and 20
GAME OVER cells the only read-back exceptions. Pace (1.4, JNext 1.1.104, the toolkit's meter): painted quiet +0.18%,
busy +0.49%, sound +0.49%; with Enhanced +0.36 / +0.49 / +0.56%; off 0.00%. 1.5 not re-measured (the meter has no card).

## Painted scenery: decided here (the owner was not asked; say so on the test)
1. Rocket noses: the game's shape in his rocket's colours (his picture has background there).
2. AB60's drawing (the weapon shot, the truck) and GAME OVER show through in the game's own ULA colours.
3. The intro's stage-name colour cycling is not shown (his painted name is static).
4. With Enhanced: both on together (his painted figures over his painted stages).

## Current colour choices

Builds: plain, Spectrum sprites, Enhanced sprites; each sprite choice also with the tape's loading screen. The menu's one Enhanced set: the coloured intros with the owner's arcade painting.

Spectrum: swatch 15 is the 1-px dark grey ring, RGB333 333 (109, 109, 109); a ring pixel is in the four-connected exterior and touches the original black ink in one of eight directions; 134 figures, 12,490 ring pixels, 1,221 beyond the source rectangles.

Enhanced: swatch 2 is black; the 8,962 navy pixels on the original ink turn black, the 3,176 on non-ink keep their RGB in swatch 15; all 4,958 painted grey rim pixels are transparent. The prone frames `9880` and `98E0` carry the owner's corrections from the painting PNG.

## Enhanced intro (1.3, 2026-11-27; pilot runs/green_beret/enhanced-captives)
A bank-7 tilemap from the scenery tiles (brick $77A0, prisoners $77F0..$782F; stage names from the table at $A304),
revealed eight pixels per original attribute-column update; sites $A21D (entry, 1,862 T), $6658 (column, 429 T),
$A4AE (exit, 272 T), all as the original's; the exit restores the display before the HUD wipe at $A4DE. Both colour
choices passed the four recordings; Enhanced also the 28 column checks and three deliberate display faults.

## v1.0 for the .nxc (2026-11-06, pilot runs/green_beret/nexclash2)
Edge rule `trim_pixels` (figures of 0xA78F of 12+ lines; 56 images) as the colour map's transparent bits. Hooks
latch the game's clock (NR 7) and write it back. Alt ROM: Sinclair's ROM from bank 47 + the hooks. R not kept (the
game tests only bit 7, which the ISR sets). Then: replay IDENTICAL, 52 clock cases, 18 of 18 negatives.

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
Kind: between A and B. Figures have black ink and leave attributes alone, as B, but their bodies take the scenery's colours crossing cells, like Cobra (49-57 %). Owner's verdict: clash. The menus: key choice only, no colour option. Build.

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
The original plot code still runs, with its screen writes redirected: each plot site maps Next page 26 at slot 2, so 0x4000-0x57FF land in a scratch screen; the plot's end unmaps: a plot leaves every register as the original and takes its time; only hook time adds. The one exception: the mine plotter leaves its last screen read in AF', proven dead on every event by running on for 12,000 instructions with both values (verify's dead_af).
Sites: top of asm/green_beret_hooks.asm, SITES_ORIG in the module. Code 772 bytes in alt ROM image 1 at 0x386E, 492 in page 26. State in page 26 at 0x5800-0x5FFF: cache keys, stamps, class table, BUF; ISR touches none of it. Interrupts are off in 0xA5FE.
Sprites: 4-bit 16x16, up to 2 x 2 per figure. Cache 32 entries of 4 patterns, keyed gfx, mask low, lines; the entry idle longest goes, never one on show (age < 2). Frame end hides the slots not plotted; the two screen wipes (0x64F4, 0x64E6) hide all. Clip x 16-239 (margin columns are black on black).
Tail: 54 bytes at 0x8342 in both builds, put back before the game starts (restore_tail, Alien 8's method): the tail jumps to the alt ROM image's free span after the register block (0x38B8 plain, 0x3BCF sprites), which copies a backup over it and runs the tail's register restore again. That scenery-buffer row is NOT written before read: the screen copier (0xA9C7) shows it before the first draw at the start of play, so the old builds showed the tail's bytes for 0 to 26 frames (median 11, gb_nocheat; the snapshot holds zero there). rom_paths' tail proof (2026-11-04) caught it on 2026-11-23; work/tailtest.py compared RAM at checkpoints and missed it. No span is write-first in all four recordings. The plain build carries an alt ROM (Sinclair's) for this. Booted to the game PC 0x8273: plain RAM equals the snapshot, the sprite build differs only at the hook sites. First choice 0x9400 was graphics of stage 4: the stage-4 recording's scan caught it.
Colour route: Spectrum's padded patterns in pages 28 on, page 27 mapping a source address to its pattern and on-screen origin; Enhanced keeps the arcade colour planes and a palette offset per cache entry, each group 15 opaque swatches (15: navy detail). Both sheets: canvas grey (100, 100, 100) is transparent.

## Painting sheets

Build both choices with `python nexclash.py auto GAME.z80 --no-record --nex -o OUTPUT`. The owner's 5,225-entry painting is the Enhanced default in `docs/profiles/green_beret_arcade_colours.json`. Export its 1:1 sheets with `python -m nexclash.green_beret_art GAME.z80 OUTPUT`.

Import the edited PNG with `python nexclash.py recolour OUTPUT/green_beret_enhanced.nex EDITED.png --layout OUTPUT/green_beret_enhanced_PAINTING_SPRITES_layout.json --game green_beret` (the build's own filename if the snapshot's name differs); keep each PNG beside its layout; the next edit starts from the refreshed pair and painted NEX.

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
- [none: no new finding]
- [doc docs/PLAYBOOK.md §6a. The one full verification] The MD5 auto printed for the toggle builds was before the last build pass rewrote them;
  the record takes the files' (21f36cfb, not e0301f4e).
- [local: load at the pause] An intro is a pause the game makes anyway: the reader's whole job (a 13,282-byte entry
  and its CRC) fits one intro column, so nothing streams; the verifier counts card reads by hook.
- [local: OverSpec card reads] A breakpoint stop refuses `keys`: log instead (`watch_io` port 0xE7, the card's chip
  select, and `watch` FFB1, `log: 1`). A state saved at the patch menu holds the .nxc it read.

## Friction
- reuse: [none: engine came whole from the pilot clone]
- retries: [none: rebuild gave the published d982d5ae]
- environment: [none: the record's sprite MD5 named the pre-trim build; corrected]
- hand-rolled: [none: nothing written by hand in the import]
- environment: [local: maintainer's step] `selftest.py --game green_beret --verify --stamp` exits 3 without push
  access (2026-12-16); the verify recipe ran through auto with the four recordings instead.
- scratch: [local: kept with the evidence] drive.py, place.py (OverSpec) and make_kit.py, game-specific: in
  evidence/2026-12-16-nxb-green-beret.
- scratch: [local: dropped] 2026-11-23: gb_tailspace.py (bytes never read before written; tool gap BRIEFING C2 #46) and gb_tailglitch.py (result in Build design).

## Technique use
- detect.gameplay-screen-readers: helped (Painted scenery too: `scan --writers` found the stage-end truck's AF12).
  detect.tracked-unit: helped. patch.runtime-colour-map: helped, simplified to a keep plane.
- patch.iff-safe-read: helped: HLIB_IFF_DI in HOOK_IN.

## Lesson use
- [none: card only]

## Stage log
- 2026-12-16 (stage 4, below): the shared reader; esxsim.py (a model Next's card calls); the recipe's pack entries
  both ways, its features; OverSpec, NextZXOS Browser, card's loader. Read the reader, nxb.py, nxcout's packaging
  and nxcr.create with their callers.
- 2026-12-01: Painted scenery (1.4 test): the scroll found and proven on all four recordings, Layer 2 chosen by
  measurement, the toggle built over both colour builds, a model verifier (every hook event, Layer 2 read back after
  every update), OverSpec captures from the patch menu, pace. Read the engine's auto, the hooks' setup and intro code,
  the Skool family's shared layer (origin/add-skool-daze) and Super Tank Simulator's painted hooks for their model.
- 2026-11-27: Combined the two Enhanced treatments, carried the approved map unchanged, and added the Spectrum ring. Read the engine, art and intro modules and the hooks together to reconcile setup addresses, plane formats and verifier assumptions.
- 2026-11-03 stages 0-3 in one session (pilot, unattended), about 1 h, ~55 tool calls, 0 user rounds.
- 2026-11-23 maintenance: the full re-verify for the Codex review PR failed the tail proof; restore_tail in both builds, record MD5s, re-stamped.
- 2026-12-16 stage 4 (1.5: Painted scenery from the .nxb): survey skipped: no new analysis: a packaging change of the 1.4 toggle.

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

## Hardware checklist for the 1.5 test (Painted scenery from the .nxb)
1. Test copy from c:/nxc/Tests/Green Beret nxb/: 9 Painted scenery on (with and without 8 Enhanced colours), ENTER:
   the painted intro revealed column by column, then the stage's first view. 2. Play: the painting scrolls with the
   figures, no tear, jump, stop or stutter; weapon shots and the stage 1 truck over it in the game's colours; GAME OVER
   shows; shown-through pixels see-through, not magenta. 3. Stage 1's end, a death, game over: the next intro and the
   stage come back painted. 4. Painted scenery off: 1.3 exactly. 5. The .nxb renamed or removed: the game's own
   scenery, the game plays. 6. The release candidate: the game's own scenery with this loader (it writes no path yet).

## Open
- 1.5 (2026-12-16): the owner's KS3 test of the test copy; the release candidate shows the paintings only with a loader
  that reads INF1 nxb (nxc's does not yet). nxc's tools pass the recipe but cannot export the pack's entries (pending:
  no codec nxc.layer2-blocks8-zx0@1 there or in recipe_codecs); the .nxc's figure patterns, the Enhanced painting and
  palettes and the intro tilemap are not recipe assets yet. The verify stamp is due (Next session).
- 1.4 (with 1.3's Enhanced) played by the owner on the KS3 2026-12-01: good; "Painted scenery: decided here" not
  answered item by item. Stage 3's end and stage 4's boss paths are in no recording (read back in OverSpec only).
- Stage 3's end (helicopters) was reached by cheat, not finished by the bot; the true end of the game unreached. Boss paths of stage 4 not reached.
- The stage 4 boss and the ending still need recordings.
