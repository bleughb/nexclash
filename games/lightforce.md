# Light Force (Faster Than Light, 1986) - stage 3: built, proved in software 2026-12-07; no hardware run

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.tracked-unit`, `detect.routine-removal`, `patch.pace-limiter`, `patch.restore-speed`, `patch.preserve-r`, `patch.whole-altrom-image`, `patch.display-atomic-switch`, `optimise.pattern-cache`

## Next session
Stage: 3 done in software (build, full verification, record stamped, .nxc + .nxcr). Next: 4, the owner's play.
Files: nexclash/lightforce.py, asm/lightforce_hooks.asm, docs/profiles/lightforce.json, docs/records/lightforce.json,
and the entry in nexclash/engines.py. Release verification uses SkoolKit 10.2.
Inputs: the start snapshot from Robert Maines' [RZX Archive recording](https://www.rzxarchive.co.uk/l.php) (`lightforce.rzx`, 45,275 frames, 15 min; MD5 9319573580e2...);
the nearest TOSEC dump differs in 844 bytes above the screen. The .nxc accepts that snapshot and 8 TOSEC tapes
(TAPES in the engine). Reference: private, `~/nxc-intake/lightforce` (media, media/tapes, reference, probes,
evidence, build/auto = the outputs).
Rebuild: `nexclash.py auto SNAP --rzx RZX --nex --tape TAPE -o OUT` (12 min; TAPE = the tape the recipe names, the
others are found beside it); `--quick 2000` for a first pass. Menu cases alone: probe `lf_menu_tests.py` (seconds);
the menu in OverSpec: `lf_menu_play.py`.
Start with: the owner's answers to "Design decisions" (every line is a default), the Spanish wording, "Hardware
checklist".
Open work: colour sheets and recolour (patterns are made at run time: `patch.runtime-colour-map`); a second
recording; the emulator pace / flicker checks (docs/CHECKS.md: not run).

## New features
- New feature: In-game menu: press G and H together in play
- New feature: Spanish text (option Language)

## Snapshot (0b)
48K. PC 0x0038 with 0xAE0C on the stack: the title's HALT loop under IM 1, I = 0xE3. `inspect` warns "loader
snapshot"; it is not one (the BASIC line is a leftover).

## Survey (2026-12-05, the whole recording)
- Gate OK: every CALL site to the top plot routines in code that ran was reached (45,275 frames).
- Interrupts: IM 1 (ROM) x668 at the title; IM 2 x12,949 in play, vector 0xE3FF -> 0x5D5D -> JP 0xD2A8. The handler
  uses R (`LD A,R` at 0xD718), EXX and AF'; up to 46 bytes of stack. Slot 1 never touched.
- Sound: the ROM beeper (OUT at 0x03E1).

## Stage 1 analysis (2026-12-05)
Basis in brackets: observed (trace or probe), read (disassembly), inferred.
- Structure [read]: play runs inside the IM 2 handler with interrupts off. 0xD2A8 saves registers, bumps FRAMES and
  calls 0x9A73: copy the back buffer to the screen (0xD24B), sound request (0xDDB5), restore pass (0xA7C2 ->
  0xDC25), game logic and all drawing (0x9F61). The foreground at 0x9A5F only loops on the sound player 0xDDCC.
- Back buffer [read + observed]: circular. Attributes 0xE500-0xE7FF, pixels 0xE800-0xFFFF, 32-byte rows; scroll
  state 0xB603 (cell row), 0xB604 (line). The copier moves 31 columns x 184 lines and 23 attribute rows by LDI.
- Plotter [read + observed]: one entry, 0xD80C. A = type (bit 0 = block, bit 7 = mirror), B = graphic id, C = mask
  id, HL = position. Ways in: CALL at 0xA391, 0xA45A, 0xA4A7; JP from 0x9F41 (the ship), 0xA1E4 (shots, through
  the dispatcher's `JP (HL)` at 0xA7B5) and 0xD7F9 (the object wrapper 0xD7DD: aliens, type 2, colours from (IX+9)).
- Graphics [read + observed]: table 0x62BC, 256 x 4 bytes (pointer, cell rows with bit 7 = mask, width with bit 7 =
  orientation); data 0x66BE-0x9963: 89 graphics and 22 masks. A graphic is, per cell row, `width` attribute bytes
  then 8 lines; a mask is lines only. The same table holds the scenery stamps.
- Pixel polarity [observed]: inverted: empty space is all-ink bytes on paper 6; in a figure a set bit is ink, a
  clear bit shows the cell's paper. Masked plot: buffer AND mask OR graphic (0xDA81-0xDA86).
- Colour [read + observed]: a figure attribute of 0x38 keeps the buffer cell's paper and bright and sets only ink;
  any other value replaces the cell's attribute (0xDA46-0xDA67). Two compare / replace pairs are patched in per
  plot from 0xC4D9, or from the pointer at 0xB5D2 for type 2.
- Masked plots (types 0 and 2) save the cells under them in a list at 0xAFA0; the next update's restore pass puts
  them back: 40,479 plots, 22 kinds, in the recording. Block plots (type 1) are never restored and were
  cell-aligned in all 3,171 plots: permanent scenery edits, 29 kinds.
- Readers [observed, whole recording]: no code outside the renderer reads a back-buffer byte a figure owns:
  collisions are not pixel or attribute tests on the paths the recording takes.
- Depth [read]: figures are plotted after the scenery, the ship last.
- Clash [observed]: 67 % of updates; median 8 pixels, maximum 76: paper-coloured corners around the ship and
  bullets over land.
- Text [read]: the printer 0xA88F draws into the back buffer, font at 0x5FE0 + 8 x code (59 glyphs, space to Z);
  0xA848 prints the string after its CALL (position code 0x16, row, column; text to 0x5E).

## Feasibility
- Pacing [observed]: no frame wait. An update takes 124,776 to 675,641 T (median 256,984) with interrupts off; the
  next interrupt starts the next one: 3.44 TV frames an update on average. Added time moves an update to the next
  frame boundary. The sound plays in the foreground in what is left of a frame.
- Budgets [measured, `cost`]: plotter 14,590 T median, up to 13 calls an update, 15.7 % of all time; restore pass
  9,000 T, 4.1 %; screen copy 120,322 T, 50.0 %.
- Consumers [observed]: figure bytes in the buffer have no reader but the renderer. R: the handler reads it, so
  every hook keeps R as the original leaves it.
- Side effects with a consumer [observed, whole recording]: the plotter leaves the graphic's record, with the
  height and width it clipped, at 0xB5AF-0xB5B2, and game logic reads it afterwards (0xA579 / 0xA594, 0xA2E5 /
  0xA2F3 / 0xA302; inferred: hit-box sizes). So the plotter's entry-to-clip code stays and only what follows 0xD959
  is hooked. The save list 0xAFA0-0xB2A1 and the plotter's variables 0xD7F0-0xD80B have no other reader.
- Removal experiment: `tools/probes/routine_skip.py --call 0xA4EF` inconclusive (it expects a CALL run once per
  update in foreground code); the read traces stand in.
- Sprites [measured]: 22 kinds = 78 patterns of 16 x 16; at most 13 figures and 40 hardware sprites an update; 8
  sets of the four colour bytes, at most 7 figure x colour combinations (24 patterns) an update: the pattern cache.
- Sprite from source [measured, whole recording, probe `lf_sprite_proof.py`]: for all 40,479 masked plots every
  buffer byte written == (old AND mask) OR graphic from the figure table's data, every attribute == the rule at
  0xDA46-0xDA67, and the address follows from (L, H). So a sprite needs only: graphic id, mask id, the four colour
  bytes patched into 0xDA4B / 0xDA4F / 0xDA53 / 0xDA57, and the position. Figure data is constant.
- Position [read from 0xD86B-0xD94E, then measured]: (L, H) is the figure's centre in 2-pixel units. Play-area
  line = 320 - 2H - 4 * rows, screen y = that + 8; screen x = 2 * (L - 2 * width - 64). x is on a byte boundary in
  39,777 plots and 4 pixels off in 702, where 0xDB3E builds a nibble-shifted copy in the printer buffer
  (0x5B00-0x5B22) one byte wider; other x offsets draw nothing (0xDA0F). The copier shows buffer columns 1-31 and
  play-area lines 0-183 at screen lines 8-191: the sprite clip window is x 8-255, y 8-191.
- Not exercised [measured]: no plot in the recording is clipped or off screen. The top clip lowers the height by
  whole cell rows and the masked draw still starts at the figure's FIRST row; the bottom clip cuts the height in
  2-line steps, and a height that is not whole rows misdraws in the original.
- Tail [measured, whole recording]: 0x5F00-0x60DF is zero in the snapshot and on the tape and never read or written.
  `convert --tail 0x5F00`: nextboot.check [] with the tail's 79 bytes excluded. Under NEXLOAD 255 bytes of
  0x5B00-0x5BFF differ from the snapshot: the game writes 0x5B00-0x5B22 before reading them, never the rest.
- ROM [observed]: the ROM prints 9,815 characters (score digits) and the sound is the ROM's BEEPER: ROM code
  stays, hooks go in a whole alt-ROM image.
- DMA / DDMA (docs/DDMA.md) [measured in the replay]: not used. A plot hook is 1,112 T on average at 28 MHz (a
  pattern build, on a cache miss only, up to 16,051 T); the commit writes at most 40 sprites x 5 bytes with OUTINB.
  The one large copy is the game's own copier (5,704 bytes), run whole at 28 MHz: a DMA or DDMA copy would only
  lengthen the wait that follows (pace ORIGINAL). No core gating or fallback needed.
- Constraint: "pace as the original" is a requirement (default).

## Engine design (as built)
- The plotter and its buffer are left alone (its record at 0xB5AF-0xB5B2 has readers). Three sites:
  0xD959 `LD HL,(0xD808)` -> `JP h_plot`: note the figure (sprite attributes into a list), then the game draws it
  into the buffer as before. 0x9A74 `CALL 0xD24B` (the update's copy) -> `CALL h_copy`: write the noted sprites, run
  the game's OWN restore 0xDC25 on a private stack and put back the list head and the four operands it changed (so
  the game's later restore runs exactly as before), run the game's copier at 28 MHz (the screen gets scenery only),
  then wait for the copier's original time (135,305 T on a 48K, contention included) less the hooks' time.
  0xD24B `LD A,(0xB604)` -> `JP h_menu`: every other copier call turns the sprite layer off.
- Which figures: the game's save list says how many are in the buffer; only the last that many notes are shown.
- Patterns: 16 x 16 pieces, 4 bits a pixel, built from graphic, mask and the four colour bytes: a set graphic bit is
  ink in or out of the mask, a clear bit inside the mask is paper, the rest is transparent. Cache key: graphic,
  mask, colour bytes, which way round, rows shown; two generations of 64 patterns. Limits: 48 figures or 88 sprites
  an update (the recording's most: 13 and 40); beyond them the earlier figures of that update are not shown.
- Memory: hook code and state in page 24, at slot 1 only inside a hook; veneers at 0x386E in a whole alt-ROM image
  (Sinclair's ROM); tail 0x5F00; setup at 0xD000 in the stub (palette, clip window x 8-255 y 8-191, NR 0x4B = 8).
- In-game menu (docs/PAUSE-MENU.md; owner 2026-12-06): `asm/pause/runtime.inc` in the hook page. h_copy reads G + H
  inside its debt window (a miss costs no time and no R); a hit runs the menu on the hook's stack, interrupts off,
  page 26 (bank 13) holding the screen. Options switches the two trainers' bytes live. The runtime takes the game's
  byte at 0xBEF0 for its controller flag: zeroed around the call. Its two pictures are packed by the engine
  (`menu_screen`) and written at HOME_ART / OPTIONS_ART.
- Original graphics (`Patch(stock=True)`): one site, the same CALL -> h_stock: keys, then the copier with every
  register and R as the game's CALL leaves them (R_STOCK measured), on the hook's stack. No sprite set-up.
- Languages (`LANGUAGES`): Spanish, this build's own wording (not a release's), in the release's slots and five
  fixed fields. The start state is the title already drawn, so a language build's title is redrawn at build time by
  the game's own code (0xAD84 to 0xADF4: `title_redrawn`; with the release's text it gives the snapshot's picture
  back, checked each build). Four builds (VARIANTS), named in NAME_outputs.json; `a.nxc_language_profile`.
- Not built: colour sheets and recolour (ENGINE_CONTRACT asks for them with a new engine).

## Design question (asked 2026-12-05; PLAYBOOK 3c defaults + this game's exceptions)
Full text: `evidence/stage1-design-question.md` (private). Line 4's exception: many figure cells carry no colour of
their own (attribute 0x38) and show the ground's paper: a sprite needs one colour there, yellow or a painted sheet.

## Design decisions
- 2026-12-05, owner: go ahead with sprites ("why wouldnt we do the sprite engine?", in reply to "go ahead at all?").
- 2026-12-05, owner: "okay finish this to completion nxc/nxcr produced for both". No line was answered one by one: each value below is the question's DEFAULT, taken on that instruction
  and changeable:
  1 every masked figure a sprite, kinds the recording never draws included; 2 scenery, HUD, score, text and the 29
  block kinds stay on the ULA; 3 depth = plot order, later over earlier; 4 the figure's own colours, and cells with
  no colour of their own (attribute 0x38-0x3F) take yellow paper; 5 sprites hide on every screen the play update
  does not draw; 6 shots and explosions are sprites; 7 masks kept exactly; 8 the game's black edging kept; 10 pace
  as the original. 11 no second recording exists: paths the recording does not take are unit-tested only. 12 the
  .nxc targets the recording's snapshot (tapes added 2026-12-06, below).
- 2026-12-06, owner: "always need to include pokes"; the menu's main line is always the standard "Colour Clash Fix".
  Tape targets: my proposal, to which the owner added "and we need pokes".
- 2026-12-06, owner: "i cant disable colour clash ... in game menu should be default for all games, and can we add
  language like we did for fred?". Taken as: the original graphics as a choice (a reader's menu holds the main line
  ON by the format), the in-game menu in every build, a second language. Spanish and its wording are MY choice, to
  be confirmed; `text_by` is not set.

## What the defaults make visible (to confirm with the owner)
- Line 4: over a planet, water, ice or trees the original shows a figure's uncoloured cells in the ground's colour;
  the build shows them yellow (an alien over the cyan planet has yellow in its ring).
- Line 4: half a cell across (702 of 40,479 plots) the original colours a figure by SCREEN cell; the build keeps
  each part in its own colour.
- The picture changes at once in the top border (the copier at 28 MHz); the original's copy took 1.9 frames and tore.
- A figure cut by the bottom edge to a height that is not whole rows: the original misdraws, the build cuts cleanly.

## Results (2026-12-07 run, Next session's command)
- MD5: lightforce_sprites.nex 353b79a714f4b9d50651451dd2d629c4; lightforce_stock.nex 859d5631ed1dc2d22a4752a0ff06cbdc;
  lightforce_sprites_es.nex 60f517d1751dd8160ce951963a3c8bcd; lightforce_stock_es.nex a86d5c555fc2b8e010344dd73db34539;
  plain lightforce.nex 4d8a1afa11efdc4e7a03aa8475f7e7cd (as 2026-12-05). Boot of each: simulated, converter loader
  and NEXLOAD, registers with R and all 48K RAM. rom_paths: pass, 45,275 frames, Sinclair's ROM (2026-12-05, alone,
  on NextZXOS's ROM3: sprite build as recorded; the plain build runs 2 differing bytes, 0x004B, 0x004C).
- Replay IDENTICAL: 45,275 frames, 53,435 hooks (40,479 figures, 12,949 update copies, 7 other copies), registers
  with R at every hook, 14,837,545 sprite pixels against the game's data, 83,093,733 display bytes, game RAM the
  original's at every update's restore (12,949), most sprites on show 40, 39,168 pattern bytes uploaded.
- Pace in the replay: -2 parts per million (an update is 1,074 lines).
- Unit PASSED: 120 ABI cases (four CPU speeds, five R phases); 361 positions of all 26 masked pairs (the unseen
  ones included) against the ORIGINAL's own screen, 124,700 pixels; 8 hide cases; 18 guard cases.
- Menu PASSED (simulated): the original-graphics hook with no key, 10 cases at five R phases, as the game's CALL,
  with its R control; one key alone, 4; G + H, 2, 3, 4, ENTER on a scripted keyboard, sprites and original graphics,
  English and Spanish: the two pictures, the POKEs' bytes, the hook ending as with no key (registers with R, RAM,
  sprites, MMU); a hook that never calls it caught; Spanish differs from English in 888 bytes, all text or title.
- Negatives: 14 of 14 counted (`runchecks.negatives`): 12 broken builds (9 by the replay, 3 by the unit cases) and
  the menu's two controls.
- OverSpec 0.8.20261207 (`evidence/menu-2026-12-07`): in each of the four builds 21 checks pass: Home and Options
  byte for byte, both trainers on, off, on, seven NextREGs, 0xBEF0 and the second ULA palette as before, the game
  going on unhit. The four trainer choices played from the patch: none, 5 lives lost and game over; Infinite
  lives, destroyed, count 5; Immunity, never destroyed, 0xB580 falls unseen; both, unhit. Spanish read on screen:
  title, menus, messages, level intro, table. Not run: soak, look sheet.
- .nxc: the snapshot and 8 TOSEC tapes (TAPES, with what is refused and why); each gives all four
  builds exactly, each trainer changing only its bytes. The start state is the title screen: 16.2K to 16.9K of it
  is on no tape, carried once per tape layout (5; TAPE_RESIDUAL). Menu: Infinite lives, Immunity (off), Colour
  clash fix (off for original graphics), Language [English / Spanish]. PRF1: untested on a Next. What a Next loader starts with
  the fix off (packed, by NXC's nxc.py), Spanish: boots in OverSpec, the same 21 checks pass.
- .nxcr (names the FTL .tzx): 4 layouts, 100 mapped assets, all preview-only: 23 figure and 19 mask sheets, the
  font, 8 ground stamps, 25 text slots and 23 Spanish ones, the loading picture. Declared unmapped: level
  layout, HUD, sound, animation order, the in-game menu. NXC's release checker (main 01dd5fd): the pair as
  published passes, 4 layouts and 100 exports; 51 sheets and the loading picture exported through the Workbench's
  source build equal the game's and the tape's bytes; the 48 slots decode from each layout's banks.

## Hardware checklist (owner; nothing here has been run on a Next)
1. The .nxc loads from the NXC menu with a release tape beside it; the title shows; K, five keys, ENTER, ENTER, fire.
2. In play: no colour clash where the ship, its shots or an alien cross land; every figure where it should be.
3. Speed and sound as the original through a busy wave; no tearing of the play area.
4. Sprites gone on the title, the redefine-keys screen, game over and the high-score table (not in the recording).
5. An alien over a planet or over the ice level: is yellow in its uncoloured cells acceptable (line 4)?
6. Each trainer chosen on the menu: as in OverSpec (Results).
7. G + H in play: the menu, Options, each trainer on and off, ENTER; the picture and sound as before it.
8. Colour clash fix off (the Next's loader), and Spanish: the right build starts; the title reads in Spanish.

## Open
- Never reached in the recording: game over, the high-score table and name entry, the joystick menu; the plotter's
  clip paths; graphic 0x12 / mask 0x13 and masks 0xAF, 0xB0, 0xB1 (unit cases only). A second recording.
- Alien class records and animation order not decoded. The build does not show the
  loading picture; the recipe names one tape, and the picture's offset is that tape's.
- Spanish: wording unreviewed; the score line (L, HI) and the joystick names stay English; ON / OFF in the menu are
  the shared runtime's. The original-graphics hook adds about 220 T an update (under 0.1 %): not paced.
- Toolkit findings parked for a maintainer session (Lessons, Friction): `pacing_census.py` and `routine_skip.py` on
  an update inside the interrupt handler; `inspect`'s loader warning; a shared pace check that takes real time; the
  release checker's missing text export; a repackage-only command; nxc.py's residual refusal when the start state
  is later than the load; a shared packer and unit cases for the in-game menu; `runtime.inc`'s fixed 0xBEF0.

## Stage log
- 2026-12-05: stages 0-3: owner answered line 0, then "finish to completion", defaults taken. Whole reads:
  docs/ENGINE_CONTRACT.md; nexclash/comando_quatro.py and its .asm. Record 304 stamped; kb entry; no commit.
- 2026-12-06: `package` added (two trainers, 8 tape targets, the hardware proof line, the loading picture in the
  recipe); full run and stamp repeated; no commit.
- 2026-12-07 stage 3 (refreshed to main 6e643db8; in-game menu, original-graphics build, Spanish; whole reads: asm/pause/runtime.inc, docs/PAUSE-MENU.md; full run and stamp repeated; no commit): usage not found (no Claude Code transcript for this folder: --usage TEXT).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.exact-silhouette-from-plotter-run: the two-canvas run was the unit cases' truth and found three faults
  the replay shared with its own reading: graphic bits outside the mask are ink, the masked top clip starts at the
  first row, the clip offset counts bytes as plotted] demonstrated, 361 positions.
- [kb lesson.compare-final-frame-with-original: the original's screen was the second comparison] demonstrated.
- [kb lesson.original-time-by-running-it: run it WITH 48K contention (skoolkit CMIOSimulator): the copier is 120,243 T
  without and 135,305 T with] measured.
- [deferred Open: reconsider when a shared pace check exists] observed: a verifier that starts every hook at line
  fraction 0 shows a pace drift that is not there; carry real time into the Next model.
- [local: this game's pace constants] measured: D_PLOT 37, D_COPY 93 / 94 by turns leave -2 parts per million.
- [local: this game's pixel polarity] observed: figures are paper (clear bits) edged in ink.
- [local: this game's colour rule] read: attribute 0x38 in a figure means "keep the cell's paper".
- [deferred Open: reconsider when a maintainer session takes toolkit work] observed: `tools/probes/pacing_census.py`
  reports one frame per update when the whole update runs inside the interrupt handler; its T per update is right.
- [deferred Open: reconsider when a maintainer session takes toolkit work] observed: `inspect` calls a finished game
  a "loader snapshot" when the dump keeps the tape's BASIC line and the PC is in the ROM's IM 1 handler.
- [local: this game's start state] measured: a snapshot taken at the title holds 16.2K that no tape does; a tape
  target then needs its own limit.
- [local: this game's trainers] played: the recording never takes a hit; each was tried in OverSpec on its .nex.
- [deferred Open: reconsider when a maintainer session takes toolkit work] observed: nxc.py refuses such a tape with
  "is the tape encrypted or packed?"; neither was so.
- [local: this game's start state] observed: a title-screen snapshot holds the title's text as pixels; the game's
  own print-and-copy code, run at build time, redraws it for a language.
- [deferred Open: reconsider when a maintainer session takes toolkit work] observed: `asm/pause/runtime.inc` reads
  0xBEF0 as its controller flag; here that byte is the game's (0x18): zero it around the call.
- [local: sjasmplus] observed: a macro argument is substituted inside the label passed to it (`miss` in `pz_miss`).
- [local: a reader's menu] read: a .nex that carries its menu holds the main line ON (NXC-FORMAT): an emulator
  cannot switch the fix off; the stock-graphics profile is the route.

## Technique use
- detect.pacing-structure: used: update inside the handler
- detect.gameplay-screen-readers: used: no outside reader of figure bytes
- detect.tracked-unit: used: one entry, three types
- detect.routine-removal: used: its probe did not fit (update inside the handler)
- patch.pace-limiter: used: the hlib debt and one wait at the copy; the target is the contended time
- patch.restore-speed: used: four entry speeds
- patch.preserve-r: used: constants calibrated from the replay
- patch.whole-altrom-image: used: veneers at 0x386E
- patch.display-atomic-switch: used: one run at the copy
- optimise.pattern-cache: used: two generations of 64

## Lesson use
- lesson.exact-silhouette-from-plotter-run: helped: the unit cases' truth
- lesson.compare-final-frame-with-original: helped
- lesson.original-time-by-running-it: helped: with contention
- lesson.negative-control-must-reach-path: used: the controls are counted

## Friction
- reuse: [deferred Open: reconsider when a maintainer session takes toolkit work] ENGINE_TEMPLATES does not name
  Comando Quatro for "back buffer + save list" games
- retries: [local: this game's copier time] three pace targets before the contended time
- environment: [local: a shell that keeps its directory] a `cd` to another repo moved every later command
- hand-rolled: [deferred Open: reconsider when a maintainer session takes toolkit work] `~/nxc-intake/tools/z80dis.py`,
  `xrefs.py`, `mcp_steps.py` (OverSpec step driver) were written by hand
- scratch: [local: private evidence] probes stay in `~/nxc-intake/lightforce/probes`
- environment: [deferred Open: reconsider when a maintainer session takes toolkit work] `selftest --verify --stamp` after
  an `auto` run fails its input audit on the ROM-path replays kept in `~/.cache`; NEXCLASH_ROM_PATHS_CACHE=off
- retries: [deferred Open: reconsider when a maintainer session takes toolkit work] a packaging-only change (trainers,
  targets, proof text) costs the full run and the stamp again: no repackage-only command
- environment: [local: report lines] the engine prints its MD5s before `auto` rewrites each .nex (Automap)
