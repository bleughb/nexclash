# Battlecar Marauder (128K, vertical-scrolling buggy shooter over tiled ground)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B2 passed 2026-12-23 (beta 1.0). Open: a board test, the owner's look, then B3 (the full replay and stamp). Inputs: Battlecar Marauder (1988)(Hewson Consultants)(128K).z80 sha256 f80ab625dba2, marauder.rzx sha256 6d172ec522a0. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

## Snapshot and start (0b)
128K; PC 7997 (0x1F3D); IM 1, EI, I = 0xA0; up to 26 bytes below the interrupted SP; border 0. Plain: Battlecar Marauder (1988)(Hewson Consultants)(128K).nex: tail at 0x62E2 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (185 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory) | 128K BASIC: every statement pages ROM 0 - the Next build must not run it (Commando: loader run in the toolkit + a front end, games/commando.md). Handled by: A1/B1: the run snapshot is BASIC at PAUSE before RANDOMIZE USR 32768; any key then starts the game code. Run it to 0x8000 in the toolkit and build from there; BASIC is never run on the Next.
- Recording proof: 151/161 chunks of Battlecar Marauder (1988)(Hewson Consultants)(128K).z80 in the recording's start RAM (94%; needs 64): proved, the recording holds the file to process

- The build's start (B1): the loader is run at build time (SPACE, frame 30, the loading picture unchanged) and on through the game's first act, the copy of 0xF400 over 0x5B00-0x60C1 (0xFC04-0xFC0E); that state is the build's. The .nex starts in a front end at 0x5D80 (a key over the picture, or 3 seconds) that enters the copy at 0xFC04; the start-up tail is at 0x5D00. Both lie under the copy, so every byte is the game's own again at 0xFC0F (boot check: all RAM and registers equal there). The survey's tail place 0x62E2 is no free place: it holds the texts of the pick-ups (REVERSE, GUN JAMED); 0x76FD-0x7FF2, untouched by this recording, reads as later level data. Neither is used.
- Start state for the runner (B2): `start/marauder.z80` in the runner folder, the engine's own start_state() of the file to process (PC 0xFC0F, past the front end's place). The toolkit's simulator looks for the run snapshot's PC in the booted build, and the file's PC is in 128K BASIC, where no build goes; both files give byte-identical .nex files.
- Start keys (tested in the original, free run): frames 30-34 SPACE (ends PAUSE, menu appears), 200-205 G (start game); play passes 0x84B8 from frame 207 (641 passes by frame 1500). With no keys 0x8000 never runs.
- Menu: G start, R redefine keys, J select joystick, S sound toggle. Default keys (table 0x8552): Q up, A down, O left, P right, M fire, SPACE smart bomb.

## Suitability and coverage (stage 0)
Moving figures: yes (preview and simulator screens: the player's battlecar, a yellow aircraft, shots, over tiled ground). GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 40 screen writers or callers never ran (mostly text and later-event paths).
- Machine-played calls: 0 (the recording is a person's; the A0 check left no open calls).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer; 0xAADB (screen copier, stack-driven, 93 % of pixel bytes) is called once from the main loop 0x84B5 and calls the compositor 0x9548 from 0xAB5E / 0xAB79 (row lists, SP used as pointer).
- observed: main loop 0x847C EI, HALT, ...; 0x84E3 is a software delay (length 128 minus 16 x (0xFA44)); one update every 2 frames in the simulator's first 1300 play frames; 7975 interrupts in 15000 recording frames.
- observed: object dispatcher 0x9528 walks a list in page 0xFD (from 0xFD01, end index (0xFA0C)) and jumps through a handler table in page 0x80.
- observed: masked figure plotter 0xB1B3 (POP, AND / OR, x6), called from 0xB366 and 0xB45E; its image address comes from a table indexed by A off HL.
- observed: back buffer writers 0x87C3, 0x9D6A, 0x977D (into 0xFD00-0xFD7F, run under 0x9528) and 0x9548 (0xAB00-0xABBF).
- observed: IM 2, I = 0xFE (handler reached through 0xFFFF); the handler switches stack (LD SP,32767), uses EXX and writes 7FFD; banks 0 and 3 are paged at 0xC000; screen 5 only.
- observed: see-through line of the survey: figures stored by 0xB1B3 take the scenery's colours (kept as an NXC option by default).
- inferred: figures and ground tiles are merged in the row compositor, so the hooks must take figure data at 0xB1B3 / the handlers, not from the buffer; the player is the car held near the screen centre.
- settled at A1: the object types and the player (type 0x03), over all 51,487 frames (Patch plan).

## Patch plan (STANDARD 4-5)
- Structure (read at A1): there is no back buffer. 0xAADB redraws the whole 224 x 144 view on the screen every update, 8 lines at a time from the tile records at 0x8200 (0xABBD PUSH AF), and calls 0x9548 for every object as soon as its row is finished. 0x9548 takes the object from the list in page 0xFD (record R: -1 next, +0 y, +1 type, +2 picture, +4 x; y and x count 2 pixels; screen x = 2 * x - 16) and jumps through the table at 0x8000 + type. So all 35 object types pass one three-byte point, 0x9558 INC E / LD A,(DE) / JP (HL), with B = y, DE = R + 1, HL = the drawer.
- Routine 0x9548: other. Evidence: 0x9548 LD B,(HL)
- Routine 0xAADB: screen copier. Evidence: 0xABBD PUSH AF
- Routine 0xB1B3: figure plotter. Evidence: 0xB1F8 LD (HL),A
- Routine 0xB399: figure plotter. Evidence: 0xB3D9 LD (HL),A
- Routine 0xB54F: figure plotter. Evidence: 0xB572 LD (HL),A
- Routine 0xB4CC: figure plotter. Evidence: 0xB4F9 LD (HL),A
- Routine 0xB23A: figure plotter. Evidence: 0xB274 LD (HL),A
- Routine 0xB2BD: figure plotter. Evidence: 0xB2F6 LD (HL),A
- Routine 0xB499: figure plotter. Evidence: 0xB5B3 LD (HL),D
- Routine 0x9EF4: character printer. Evidence: 0x9F11 LD (HL),A
- Routine 0x93F0: rectangle filler. Evidence: 0x93FD PUSH HL
- Object census (whole recording, 51,487 frames, 25,307 updates, 90,612 draws; at most 14 objects an update):
  - figures, become sprites: 0x03 the player's car (16 x 16, 8 headings, 25,283 draws), 0x09 the player's shots and 0x0B enemy shots (4 x 4, at most 6 and 7), 0x1F domed crawler (16 x 16), 0x21 / 0x23 / 0x2D tank, 0x25 / 0x31 walker, 0x29 / 0x2B / 0x33 / 0x41 / 0x43 / 0x45 rolling mines and drones (16 x 16, pictures 0-3 and 10-17 are the 4 shifts of 3 poses), 0x35 small missile (16 x 8), 0x2F the supply aircraft (32 x 32) with its restore entry 0x3B, 0x39 its dropped pod (16 x 7).
  - scenery, stay on the ULA: 0x05 / 0x0D / 0x0F / 0x11 / 0x13 / 0x15 / 0x17 / 0x19 / 0x1B / 0x1D, the emplacements built into the block they stand on: 16 x 16 opaque blocks (0xB5B3 stores, no mask), cell-aligned, moved only by the scroll, in the block's own colours.
  - effects and text, stay on the ULA: 0x27 the explosion (32 x 32, 6 pictures), 0x37 the score labels 500 / 750. 0x07, 0x3D, 0x3F draw nothing (0x9E68 RET).
- Settled at A1: mem.hook_page_slot_free true inside the hook (0xAADF DI until 0x9511 EI: no interrupt from the start of the compositor to the end of 0x9470, so any slot may be mapped during a draw and at the commit); render.composition.xor false (0xB1F6 AND E, 0xB1F7 OR D: masked); render.target.back_buffer false (0xAADB writes the shown screen); hook.updates_visible_image true (same); render.paints_figure_attributes false but for type 0x2F (0xB1A5 LD (HL),C paints 3 cells, 0xAACF puts them back) and the lamp of type 0x17 (0xB437 LD (HL),C); exec.game_reads_r: 0x66BF LD A,R, once at start-up, outside every hook.
- Design: one hook at 0x9558 (3 bytes: JP into the hooks). Scenery, effect and text types replay the three instructions. A figure type draws nothing on the ULA: the hook looks the picture up by (type, picture), adds its sprites to this update's list at the position the drawer uses, and returns to the drawer's caller (0xAB61 / 0xAB7C). No erase is needed, because the view is redrawn in full each update. A second hook at 0x84B5 (CALL 0xAADB) sets all sprites in one burst when the view is complete (still with interrupts off) and hides those not drawn. Types 0x2F and 0x3B are taken together, so the aircraft paints and restores no colour cell.
- Pictures: made at build time by running the game's own drawers for each (type, picture) on an empty canvas and on a full one: that gives ink and mask exactly, joined over the 4 shifts into one picture placed to the pixel. Type 0x35 is shifted at run time by 0x9470 from 0x8300, and the car by 0x8A64 into 0xFB00: their source pictures are used. About 30 pictures, under the 128 patterns (16 x 16, 4-bit); at most about 60 sprites.
- Hook memory: alternative ROM image, 0x2000-0x3CFF. The game never runs ROM code (12,000 frames: 0 fetches below 0x4000) but its printer reads the ROM font (0x9F02), so 0x3D00-0x3FFF keep the ROM's bytes. Hook state in the same RAM page, mapped with interrupts off. The handler's 7FFD writes (0x9E98, 0x9EA4) leave the alternative ROM selected.
- Timing: one update is exactly two frames (25,155 of 25,307), because the view takes 51,000-97,600 T with interrupts off and loses the interrupt in the middle. The original waits at 0x847D for 7,157 T at least and 69,030 T at most, so the lightest update is only 1,900 T from fitting into one frame, which would double the speed. The hooks must give back the time they save: the commit burns the sum of the drawers' measured times (0x03 2,786; 0x09 / 0x0B 380; 0x1F 2,302; mines 1,600-2,300; 0x2F 6,356 T) less its own cost, 3.5 MHz code untouched, hooks at 28 MHz. Expected pace 1.00.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xABBD PUSH AF writes the shown screen; all sprites change in one burst after the view); patch.restore-speed (hooks at 28 MHz, the caller's speed given back); patch.whole-altrom-image (0x9F02 LD HL,0x3C00 reads the ROM font, no ROM code runs). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0xB1F6 AND E, no XOR); patch.scratch-redirect (no buffer: 0xAADB writes the screen); patch.pixel-ownership (every pixel is redrawn each update); patch.isr-deferral (interrupts are already off, 0xAADF DI); patch.pace-limiter (the game keeps time by HALT at 0x847D; only the saved time is given back); patch.figure-glide and patch.inbetween-views (25 updates a second and the ground scrolls with the figures: a figure moved between updates would slide over the ground).
- Nearest finished game: Commando (same kind of object list, jump table and 128K sound handler; alternative ROM hooks, one entry per object). 0x9548 is byte for byte the dispatcher of Space Harrier. Differences: here the view is redrawn in full, so there is no erase, no scenery restore and no walk-box depth; one hook replaces Commando's seven.
- Blitter evaluation: CPU: 7 sprite attributes of 5 bytes an update on average (25 updates a second), no pattern bytes in play (all 95 patterns are sent once at start-up), below the crossover; the view 0xAADB is the game's clock and stays as it is; no DMA path and no core gate.
- Default 1: met: every figure of the census (19 types, 145 pictures) is a solid sprite, every caller included (0xAB5E and 0xAB79 both reach 0x9558); a picture the recording never showed goes to the game's own drawer.
- Default 2: met: ground, emplacements, explosions, score labels, HUD and text stay on the ULA (verify: screen and memory equal to the original run without its figures at every update).
- Default 3: met: depth is the original's: the list is sorted by y and a later draw covers an earlier one, so sprites are numbered in draw order, later in front.
- Default 4: met: one fixed colour per figure type, set once in the sprite palette, never read from the screen, from a table in the build: car dark white; the player's shots bright white; enemy shots bright red; crawler bright magenta; tanks bright green; walkers bright cyan; mines and drones bright red (0x29, 0x41), bright magenta (0x2B, 0x43) and bright green (0x33, 0x45); missile bright cyan; aircraft bright yellow; pod bright white. The colours are provisional, chosen among those the game shows.
- Default 5: met: every sprite goes when the screen is cleared (0x93F0, before the menu and after the game's end). 0x656B, named at A1, is the big-letter printer of the texts and needs no hook: over the whole recording nothing but the view routine changes the view between two updates, and in a keyless run to the game's end the clear comes first. A clip window of x 16-239, y 0-143 keeps the sprites off the HUD.
- See-through effect: yes: every figure takes the colours of the ground cells it crosses (0xB1F8, 0xB572 store pixels only; inks 6, 3, 5 and 7 seen in one figure); the picture itself is masked. Kept as the NXC option `Original see-through`, off
- Look moment 1: same place, the first corridor; the car stands on the tiles as one solid sprite, dark white with its own black lines and a thin black edge; the original was caught before its car was drawn in this frame; emplacements, pads and the panel equal; nothing left behind
- Look moment 2: same place, a life later; two crawlers, bright magenta and solid, the later one in front of the other; the original shows them a little apart in the tiles' cyan with an explosion below (the pictures are 34 frames apart); nothing left behind
- Look moment 3: same place, 1 life left; the car in the same spot and pose as the original, dark white here, cyan like the floor there; the green lamps of the pads equal; nothing left behind
- Look moment 4: same place, no life left; two solid crawlers in the same magenta as before, the explosion under them on the screen as in the original, which was caught with its second crawler not yet drawn; nothing left behind
- Look, more kinds (own pictures of nine updates of the recording, original beside build): car, both shots, crawlers, tanks, walkers, magenta mines and green drones each in one colour over cyan tiles, sand, magenta road and red and yellow brick; explosions, palms, craters and emplacements unchanged. Not seen by eye: the aircraft, its pod and the missiles (compared pixel by pixel in the replay only). A magenta crawler on the magenta road stands out by its black edge alone
- Player colour: dark white
- Player figure: frame 960, 113,97-128,112: the car, type 0x03, one record, moved by the keys; alone on black before the first ground arrives
- Figure outline: mask: the game's own mask with its surround taken off (figoutline.trim), then 1 pixel up / down / left / right, black, one colour for all figures; the figures are single colour and cross grey, cyan and yellow ground. On by default, the NXC option `No figure outlines` gives the build without it: pattern data alone (figpaint)
- Paintable: ink 1, inside 2, outline 3; 4-15 free. The two shot kinds have no inside dot.
- Walker shadows: the walkers' mask holds a blank patch beside the figure, their shadow on the sand; it is part of the body in every pose (black), as the original shows it. The general trimming dropped it in poses 4 to 6, which would have made it flicker (seen in the pictures at B2, frame 7100)
- Figure colours: by type: 0x1F, 0x21 and the mines have their own pictures; the two shot types share one 4 x 4 picture and are told apart by type (0x09 the player's, 0x0B the enemy's)
- Attribute squares: kept: only the lamp in emplacement 0x17 (0xB437 LD (HL),C from the table at 0x81C7), a coloured light that is part of the block and the game's own signal; the aircraft's three painted cells go
- Paint names from the start: RECOLOUR (one table and pattern set per type above), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the tile records at 0x8200 are the hook for a later ground paint).
- Controls: the game's own keys and its joystick choice (menu J) stay.
- Pace start: 30-34:SPACE; 200-205:G
- Pace keys: Q,M
- Pace pass: 0x84B8
- Not covered: levels after the recording's last one; type numbers that never appeared fall through to the original drawer.
- Built (B1), where it differs from the design: the drawer's time is spent in the object hook itself, a count per picture measured at build time from the game's own drawer, not in one sum at the commit: every ground row is drawn at the original's beam time. The car and the missile are shifted into a buffer after an update for the next one (0x8A64, 0x9470), so their sprite takes the picture of that moment (0xFA30; a copy of the missiles' directions kept by e_view), not the record's newer number. The mines', crawlers' and walkers' shifted pictures (buffers at 0xF400, filled while a level runs) are made from the unshifted ones at build time.
- Whole recording (the B2 build, 51,487 frames, 25,308 updates, 58,208 figures, 7,861,801 sprite pixels): screen, memory and colour cells equal to the original run without its figures at every update, every sprite pixel as the game's own drawers make it, all 51 shifted pictures met and equal; 1,582 updates also run whole against the original on through the two shifters, every register equal. Update time over the original: mean 278 T, least -1,054, most 3,217 (light updates of one figure 53 to 743).
- R and side effects (B2): the game reads R once a game, at its start (0x66BF, the random seed), right after the menu's screen clear; e_clear hands R back exactly there. In play R is not kept: the HALT of every update steps it with the time waited. Free runs of the original and the build from the start state with the same keys (G, then all four directions with fire held), 4,000 frames: 1,678 updates each, in the same frames, and after every one the game's variables (0xFA00-0xFA7F) and object records (page 0xFD) equal, but for 0xFA47-0xFA49, the three colour cells the aircraft's drawer saves for its restore entry, both of which the build takes over. The divergence tool itself refuses 128K games
- Callers: 0xAADB has one, 0x84B5 (25,308 calls in the recording, all of them main-loop updates); the object jump 0x9558 is reached from 0x9548 only (called at 0xAB5E and 0xAB79, both inside 0xAADB); the screen clear 0x93F0 has two, 0xFC39 (start-up) and 0x9413 (menu and level screens), called twice in the recording, both before the first update
- Small differences kept: a missile is not shown in the first update of its life (the original draws an old buffer then); while the game still fills its shift buffers for a new kind of enemy it draws another kind's picture for a moment, the build the right one.
- Design asks: effects, see-through, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 407, (140, 68): look there); h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [doc docs/stages/A0.md §Steps] failed: the survey called 0xAADB a back-buffer copier and listed four "buffers"; they are a tile table, a run of PUSH code and the object list. Cost: none, read before the design. Warning sign: the "buffer" addresses hold code
- [local: one dispatcher for every object type of this game] worked: a probe at the jump of the dispatcher (type, picture, position, time, screen before and after) gave the whole object census in one replay
- [kb lesson.added-hook-time-costs-whole-frames] worked: the reverse case: an update that loses one interrupt by being long must not become shorter; measure the largest wait as well as the smallest

- [kb lesson.speedup-changes-game-speed-when-paced-by-duration] worked: a hook that draws nothing in a game whose update must not get shorter waits out the replaced drawer's own time inside the hook (one count per picture, measured at build time by running that drawer): whole updates stay within a few hundred T of 51,000-97,000, and nothing else moves in the frame
- [kb lesson.picture-is-the-one-last-shifted] failed: the first look-up took the picture number from the object record; the car and the missile are shifted into a buffer after an update, for the next, so the record can already hold the next picture. Cost: one replay. Warning sign: a routine after the draw writes the graphic buffer
- [kb lesson.shared-shift-buffers-hold-old-enemy] failed: pictures cut out at build time through the drawer's pointers were wrong for the shifted poses: the buffers are filled during play and shared between enemy kinds. Cost: one attempt. Warning sign: 24-pixel wide noise in a 16-pixel figure
- [local: one record type of this game has another x unit] failed: the pod's drawer halves x once more (0x8DCD), so its x is in pixels, not in 2-pixel units; found by drawing every picture on an empty screen

- [doc docs/stages/A0.md §Steps] failed: two places named unused at A0 / A1 because this recording never touched them (0x62E2, 0x76FD-0x7FF2) hold pick-up texts and data of the kind the game reads further on; overwriting them would have broken a later level unseen. Cost: one check. Warning sign: the bytes are not zero. The place used is one the game itself copies over before use

- [local: only the walkers of this game carry a shadow in the mask] failed: figoutline.trim took the walkers' shadow for surround in three of eight poses, so it would have flickered; every pixel check passed, since the build and the check share that rule. Found by looking at original and build side by side. Cost: one rebuild

- [local: the game's one read of R is its random seed] failed: the first clear hook changed R just before the game seeds its random numbers from it, so the build's first game met other enemies than the original's with the same keys. Warning sign: the look's moments showed the enemies in other places. Cost: one precheck
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.

## Friction
- reuse: [none: nothing further to reuse at stage 0]
- retries: [none: no attempt was lost to the toolkit]
- environment: [none: no git, harness or network workaround]
- hand-rolled: [none: no missing command was done by hand]
- scratch: [none: a throwaway start-key probe, not kept]

## Technique use
- [none: no technique card or probe was used in the survey stage]

## Lesson use
- lesson.outline-is-paint-not-code: used
- [none: no shared lesson was opened beyond the list the survey printed]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: one dispatcher hook, sprites per object type).
- 2026-12-22 stage B1 (hooks: three sites, sprites from the game's own drawers, time kept).
- 2026-12-23 stage B2 (three hooks: every figure a sprite, each drawer's time kept; pace 1.00, 12 negative controls caught).
- 2026-12-27: outline and colours are paint; default build as before.
