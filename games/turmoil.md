# Turmoil (48K, platform and ladder game collecting oil, Bug-Byte 1984)

Techniques: `patch.display-atomic-switch`, `patch.whole-altrom-image`, `patch.tail-restore`

## Next session
Stage: B2 passed (beta release); B3 (full-recording proof, the owner's look) is optional. Inputs: rec_snapshot.z80 sha256 64bd4fbed082, rec.rzx sha256 281de5ea4172, 183380 frames. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

## Snapshot and start (0b)
48K; PC 52429 (0xCCCD); IM 2, DI, I = 0xCF; up to 24 bytes below the interrupted SP; border 0. Start-up tail: in the printer buffer, its bytes put back from the alt ROM before the game starts (`patch.tail-restore`), in both builds: 0x5EE0, the survey's place, holds picture data the recording never draws, and the converter's place under the stack holds system variables the ROM reads (0x5C8F, frame 4,527); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 123/154 chunks of Turmoil (1984)(Bug-Byte).z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 1 CALL site to a routine in code that ran was never reached by the recording (open call below; a report, not a stop). Seen: the mechanic (player, cyan in the game's own colour), arabs, a car, falling oil drops and a swinging rope, over brick platforms and ladders.
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: fallback: the original look is drawn: 0x66E9 CALL 0x648F prints the level's digit in the panel (0x66E6 stores it as the text), a scenery printer no hook touches
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s) (the snapshot; rec.rzx frame 1; rec.rzx frame 57; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: fallback: the original look is drawn: 0x66E9 CALL 0x648F prints the level's digit in the panel (0x66E6 stores it as the text), a scenery printer no hook touches
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x6366: shifted figure plotter: IX+1 indexes a pointer table at page 0x76, IX+4/IX+5 position, row loop 0x637D-0x63DF (screen address by 0x62A5), then attribute cells stored 0x63EB-0x6400. 0x6402 is its sibling with the same set-up (read at A1: the same picture mirrored left to right). Callers of 0x6366: 0x6800 0xD111 0xD8AA 0xE32E; of 0x6402: 0xD10E 0xD8AD 0xE347 0xE35A.
- observed: Records: loop 0xD8B0 over 3 records of 11 bytes at 0x76C4 (arab enemies); a record page 0x78xx is treated as special (LD A,IXh; CP 0x78 at 0xD883 and 0xDE5D): the player.
- observed: 0xD7F4 is called once per update from 0xDC63 and reads a movement list at (IX+6/7); the survey names it a figure plotter by signature, the writes in its row come from what it calls.
- observed: 0x648F: inline-text character printer (text after the CALL); 0x66F1, 0xD06E also cell printers (scenery, objects).
- observed: Pacing: IM 2, I = 0xCF, handler 0xCCCC, 13664 interrupts in 15057 frames.
- observed: Start keys (simulator, from the recording's start state, which is at the title): S starts (T is training). In play I left, P right, Q up, Z down, M drop oil (as the title screen says; I P Q Z seen to move the player).
- inferred: The player is the 0x78xx record drawn through 0x6366; figures are erased and redrawn in place on the screen, no back buffer.
- observed: Figures paint their own colour into 2 x 3 cells (0x63EB-0x6400) and store the whole box of the picture, paper included: ladders and platform rails change colour and are cut away behind a figure (frames 300, 700).
- settled at A1: 0x6402, the car, the drops, the rope and the hits (Patch plan).

## Patch plan (STANDARD 4-5)
- Structure (read at A1): main loop 0xD033-0xD06B, no HALT, no back buffer: 0xD46C falling drop, 0xD5C5 spilled oil (8 records), 0x66F1 moving platforms, 0xDFA4 rope, 0xD424 player and can, 0xD8B0 Arabs (3 records), 0x5B3E a wait that stands in for missing Arabs, 0xD525 drop key. Each mover erases itself with 0x62E1, which prints the cells under it again from the character map (page in (0x5B06)), then moves, then draws. Every test for floors, ladders and hits reads that map (0x67D5) or the records (0xD8CC, 0xE03F): no game logic reads the screen.
- Routine 0x6366: figure plotter. Evidence: 0x63AF LD (HL),A
- Routine 0x6402: figure plotter. Evidence: 0x645A LD (HL),A
- Routine 0x6232: figure plotter. Evidence: 0x6273 LD (HL),A
- Routine 0x64F7: figure plotter. Evidence: 0x6545 LD (HL),A
- Routine 0x62E1: erase. Evidence: 0x6334 LD (0x633A),A
- Routine 0x648F: character printer. Evidence: 0x64C3 LD (DE),A
- Routine 0x66F1: character printer. Evidence: 0x678A LD (DE),A
- Routine 0xCD72: other. Evidence: 0xCD72 LD (0x5C91),A
- Records: IX+0 state (0 none), +1 picture (6366 / 6402: index into the pointer table in page 0x76; 6232 / 64F7: +1, +2 the address), +3 colour, +4 y of the BOTTOM line, +5 x. Picture: height, width in pixels, then rows from the bottom up, 2 bytes a row (6366 / 6402) or 1 (6232 / 64F7).
- Figure census (whole recording, 183,380 frames, 35,056 passes): player 0x786A, 35,082 draws, 10 pictures 11-16 x 20-22 (0x5D 0x6F 0x71 0x8C-0x98), from 0xD10E / 0xD111; Arabs 0x76C4, 0x76CF, 0x76DA, 71,574 draws, 24 pictures 2-16 x 16-22, from 0xD8AA / 0xD8AD (steps come through 0xD998); can 0x783B, 33,168 draws, 1 picture 8 x 9, from 0xD466 / 0xD469; falling drop 0x7878 and its splash 0x77A3, 32,500 draws, 15 pictures 8 x 1-11, from 0xD4B1; oil dropped by the player 0x775B + 9n, 4,850 draws, from 0xD4B1 / 0xD63B. Usually 3 figures and 2 small ones a pass, at most 13 and 8.
- Not figures: 0x6800 draws the car (records 0x6C77, pictures 0x00-0x26: it is built up as oil arrives) and 0xE32E / 0xE347 / 0xE35A the instruction page; these callers keep the ROM-side routine unchanged. Cans standing on the floor are map characters.
- Settled at A1: hook.updates_visible_image true (0x63AF LD (HL),A writes the shown screen); render.composition.xor false (0x63A2 RL D shifts picture bits over the screen bits: an opaque box); render.target.back_buffer false (0x62B2 ADD A,0x40: screen addresses); render.paints_figure_attributes true (0x63EB LD (HL),B; 0x62DF LD (HL),A); mem.hook_page_slot_free true for slots 4 and 5 (the 0xCCCC handler never touches them; the data there, 0x8A02-0xBFFF, is level maps read by the main line only); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (0x67E8 LD A,(HL) reads the map); exec.game_reads_r false.
- Design (as built): the eight moving callers go to the hooks; each sets the figure's own sprites at once and then runs a copy of the same plotter in which every store to the screen is a read of the same cell (LD A,(HL) where A is dead, 7 T, the same access; two places swap or reload a register so that every register, the flags and R end as the original's), so the game's time and records stay the original's and nothing is painted. Sites: 0xD10E and 0xD111, 0xD8AA and 0xD8AD, 0xD466 and 0xD469, 0xD4B1, 0xD63B: all 3 bytes, an address changed. A record or picture the build does not know goes to the game's own plotter: the original look, never a missing figure. Every living figure is drawn once a pass (35,082 passes of the recording, no exception), so 0xD033 (LD SP: 3 bytes) takes the sprites of every record not drawn in the pass off, and those of a drop the game has just taken away (0xD4F6). 0x6591 (LD DE,0x4000: a new picture goes to the screen) takes all off. When a level is done the car drives off for about 9 seconds without a pass (0xD6FE on, interrupts off): 0xD6FF (LD HL,0x3200) first takes off the sprites of oil and drops the game has erased by then; the player, the can and the Arabs stand, as in the original. The erase 0x62E1 stays: it prints the same scenery again and is also how cans on the floor and a rope behind a figure are put right.
- The player's death (pictures 83, 85, 87, 89, then the puff 77, 79, 81, 91) is not in the recording, whose player never dies: found in the free run of the bulk look, then checked on a 3,600-frame machine play with five deaths.
- The can's picture (0x77F5) is changed by the game as it fills: 0xD5A1 flips two bits in two rows for each part, 0 to 5 (0x783B): six patterns, chosen by that count.
- Past the right edge the game goes on at the left one, on the same line (0x63C0 LD H,0; 3,300 draws of the recording): each record has a second set of sprites 256 pixels to the left.
- Pictures: from the game's tables at build time, both pointer pages and the small addresses above; each figure gets a 1-pixel ring, so 16 wide becomes 18 and takes 2 x 2 tiles, the usual 14 takes 1 x 2. Mirrored pictures use the sprite mirror flag. 37 figure pictures, 18 small ones and the six cans, each cut to the width of its ink: 126 of 128 patterns (4-bit), sent once at the start; 54 sprites, each record its own.
- Hook memory: the entries and the four plotter copies are in the alt ROM image (from 0x3880, unused bytes of the 48K ROM, the start-up tail's backup behind them; the game runs ROM code at 0x03B5 and 0x24BA, so the image keeps every other byte); the sprite code, its tables, variables and stack are in one own 8K page mapped at slot 5 (0xA000) inside a hook only.
- Stack: main 0x5CF6 down, lowest seen 0x5CD0; the hooks keep 4 bytes on it (the plotter itself takes 8 later) and use their own stack in the hook page, with interrupts as the game has them: the handler at 0xCCCC touches nothing in slot 5 (checked with an interrupt at eight places inside the hooks).
- Timing: the game free-runs, a pass takes 343,000 T in the median (4.9 frames). The hooks run at the game's own speed, because the interrupt handler plays the sound with the CPU and an interrupt inside a 28 MHz hook would play one tick of it eight times too fast. A draw's hook takes about 2,900 T, the loop top 2,000 to 3,000 T; every hook counts its T, and the draws of the player and the Arabs pay all of it back: their plotter copies leave out rows (their work is not used by anything) and wait for the rest, to the T for the common cases. Measured on every draw of 5,000 frames: 0 to 14 T left over a draw (up to 300 T past the screen's edge).
- Whole recording (outside the record's quick verify): lockstep() over all 183,379 frames, 35,108 passes, 26 level ends: every byte of memory equal at every pass, every figure's ink under a sprite and no sprite ink without its figure, every other cell equal but one: from frame 153,623 the original keeps one pixel of the player at x 120, y 107 (his picture changed from 15 to 14 pixels wide before the erase); the build paints no figure, so it has no such pixel.
- Pace (measured): 1.001 over the strict windows of the divergence check (467 and 440 passes, P held and no key).
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x63AF LD (HL),A); patch.whole-altrom-image (0xCD26 CALL 0x03B5 and 0xCD94 JP 0x24BA run ROM code, so the image is the whole ROM). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0x63A2 RL D, no XOR); patch.scratch-redirect (no buffer); patch.attribute-shadow and patch.ink-rectangle-sprites (the paint is simply left out, nothing reads it: 0x67E8); patch.pace-limiter (the hooks pay their own time back exactly, no clock needed); one list shown at the loop top, the first design (0xD42A LD IX,(0x5B09): the can is placed from the player's new position in the same pass, so sprites set at each draw move when the original's figures do, a pass earlier); patch.isr-deferral (0xCCCC plays sound only); patch.preserve-r (exec.game_reads_r false); patch.figure-glide (10 updates a second would look smoother, but the sprites would leave the ladders and the rope; a later NXC option).
- Nearest finished game: Chuckie Egg (figures drawn straight on the screen, stores taken out of the plotters, sprites set at the draw). Differences: here the drawers are shared with the car and a menu page, so callers are redirected and the routines kept; sprites are set by copies of the drawers; pictures are mirrored; the picture box is opaque.
- Blitter evaluation: CPU: about 150 bytes a pass in blocks of 5, below the crossover; nothing is copied in play: patterns are uploaded at the start, a draw sends 10 to 40 sprite bytes in blocks of 5, below the crossover.
- Default 1: every moving figure is a sprite at all eight caller sites: player, Arabs, carried can, falling drop with splash, dropped oil.
- Default 2: platforms, ladders, rope, car, cans on the floor, HUD and text stay on the ULA.
- Default 2: met: lockstep() replays the recording on the whole build and finds every cell away from the figures the same as the original's, colours included, at every pass and at the level's end; no hook writes the screen.
- Default 3: the original's order: drop and dropped oil at the back, then player, can, Arabs 1 to 3 in front.
- Default 3: met: each record has its own sprites, numbered in the draw order 0xD042-0xD054 (drop 0, oil 2-17, splash 18, player 20-27, can 28, Arabs 30-53), a higher number in front.
- Default 4: one fixed colour per figure type from a table in the build: player cyan (not bright), the original's; all Arabs magenta (the original shows it at frame 100; the game draws them in the player's new colour, so they need another one); drop, splash and dropped oil yellow, the game's own; the can as the game sets it. Provisional.
- Default 4: met: INKS in nexclash/turmoil.py, one entry a figure type, never read from the screen; the player 0x16 (cyan).
- Default 5: sprites off when a new picture is copied to the screen (0x6591), so at every new level, instruction page and title (0x6582 only clears the buffer at 0xE500, the old picture still shows); no window opens over play.
- See-through effect: no: the picture is stored as an opaque box (0x63AF); solid inside the shape, open between the legs, the box round it gone.
- Player colour: game ink 5, bright 0: the game writes it with him (measured over the recording, 2026-12-26); one fixed colour, the black outline kept over ladders and bricks. 12 palette entries (4-15) are free for paint
- Player figure: frame 140, 26,98-35,119: record 0x786A, moved by I and P, alone in front of black; the can is not yet carried
- Figure mask: none: the pictures have no mask; body from the shape, only 1 and 2 pixel dots inside the figures are filled black
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures: they are single colour and cross white ladders and red and white bricks. NXC option `No figure outlines`, off: pattern data alone (figpaint)
- Figure colours: game: oil can: 0xD4F0 LD A,6 makes it yellow when filled and 0xD57A LD A,7 white when emptied (0x783E); it tells the player whether he carries oil
- Attribute squares: all go: 0x63EB-0x6400 (6 cells) and 0x62DF (1 cell) paint nothing for a moving figure.
- Paint names from the start: RECOLOUR (player, arab, can, drop, oil), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the character map at (0x5B06) is the hook for a later scenery paint). Paintable: ink, inside, outline = entries 1 to 3, 4 to 15 (12) free; 61 pictures, margin round all.
- Controls: the game's own keys (I P Q Z M), its second key set and its Kempston read (0xE1BE IN A,(C)) stay.
- Pace start: 5-12:S
- Pace keys: P
- Pace pass: 0xD048
- Not covered: the end-of-level drive (0xD708) moves only the car, which stays on the ULA.
- Design asks: effects, outlines, colour differs, items
- Look moment 1: same platforms, ladders and panel as the original; the player dark white at the right wall, two Arabs magenta, one on a ladder with its rungs whole beside him (the original's white Arab blanks the ladder); the splash dots yellow. The Arabs stand elsewhere than in the original: another course of the game
- Look moment 2: the player dark white (white as the bricks in the original, from the cell colours); one Arab at the top on a ladder, one falling, both whole and magenta, black between their legs; splash dots over the blue walkway leave its colour alone
- Look moment 3: two Arabs side by side on the left platform, each whole with a thin black edge over the bricks; the original's Arab turns the end of a red platform white, the build's platform stays red; the drop yellow. The original has lost a life here, the build not
- Look moment 4: an Arab over a ladder and green moss: both keep their colours, a thin black edge parts him from the rungs; a second Arab on the lower floor; no square, no figure left behind. Again another moment of the game than the original's
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-22 225 unknown of 274 divergence(s); first: divergence at pass 3, frame 24 not proven timing or fault: registers R differ at the return of hook 0xD111 (at 0xD427): build R=60, original R=5A (after an interrupt was taken inside a hook call (hook 0xD111): the original gets it as many T after the site, at most at the return); evidence {'byte': N
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 2 figure(s) the original never shows in the same place and pose (frame 313 (build frame 312): 1 open pixel(s) at (201, 135)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 134, (132, 121): look there); g not judged: items the notes keep on the ULA ("platforms, ladders, rope, car, cans on the floor, HUD and text stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: the gaps of 3 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 313 (build frame 312) at (49, 135)); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.
- [local: Turmoil writes its player cyan with the figure] failed: 1.0 drew him dark white; the game writes him cyan. 1.1: cyan.
- [local: the survey window covers 8 % of this long recording] failed: the survey stopped at 15,057 of 183,380 frames and lists 0x8A02-0xBFFF as untouched; it holds the maps of later levels. Cost: none, seen before the memory plan. Warning sign: 13,008 of those 13,822 bytes are not zero
- [local: one draw routine here serves figures and scenery] worked: a census of record address, caller and picture at each plotter over the whole recording split moving figures from the car and the menu page in one run
- [kb lesson.dropped-rows-pay-for-hooks] worked: a free-running game whose time is its drawing keeps its pace when the stores become reads instead of being skipped

- [local: a small picture that is also a gauge] failed: the pictures were taken to be fixed; the can's graphic changes as it fills, found at frame 900 by the replay because the model reads the live picture bytes. Cost: one rebuild. Warning sign: a routine (0xD5A1) that writes into the graphics
- [kb lesson.dropped-rows-pay-for-hooks] worked: because the plotter copies run one for one with the originals, the whole recording can be replayed on the patched game with only the hook instructions left out of the count: every byte of memory and the whole picture compared at each pass, about 100 frames a second
- [local: this game's order of clear and copy] failed: the design hid the sprites at the picture clear (0x6582), which clears a buffer off the screen; the copy 0x6591 is the moment the old picture goes. Found by reading its destination
- [card patch.tail-restore §Evidence] failed: the converter's tail under the stack covered ATTR_T and MASK_T (0x5C8F), which the ROM reads at frame 4,527; the 2,500-frame trial passed and B1's 10,849-frame check failed (one attempt). `Untouched` in the survey is not dead: 0x5EE0 holds picture bytes. Warning sign: a tail inside 0x5C00-0x5CB5 in a game that calls the ROM's print or line code

- [local: this game leaves its main loop for 9 seconds at a level's end] failed: an oil spill erased in the last pass of a level kept its sprite for 9 seconds (26 times in the recording), because sprites go off at the next pass; found by timing every erase to the next loop top over the whole recording. Warning sign: a hide at the loop top and a game that leaves its loop

- [local: a census of a recording whose player never dies] failed: the census of 183,380 frames missed four pictures of the player's death; the build drew them the old way (its fallback), and the look's free run showed a cyan player on an attribute square. Cost: one free precheck, a tighter pattern layout. Warning sign: lives never fall in the recording. Render the whole picture table, not only what was drawn
- [kb lesson.hook-dead-registers-compare-at-return] failed: it named five things no memory comparison shows: C, the flags and R after a hook, and a return address in the alt ROM read by a shared routine's RET. Give back every register, and let plotter copies call copies, not the game's own subroutines

- [kb lesson.sound-in-fast-window] failed: hooks at 28 MHz with waits in them let 7 % of the passes take an interrupt at 28 MHz, one sound tick eight times too fast; seen as single passes 12,700 T short in a time comparison of both games. The hooks now run at normal speed and pay their time back. Warning sign: a handler that calls the ROM beeper
- [kb lesson.dropped-rows-pay-for-hooks] worked: a plotter whose stores are gone holds a time budget: rows left out plus a wait pay for the hooks to the T, and the fetches left out go into R
- [kb lesson.look-moment-out-of-step-own-screen] process: this game's random numbers take in the interrupt counter, so original and build meet other Arabs after about 60 to 90 passes and the look compares different moments; a figure on empty black cells then reads as a stale sprite. Three earlier builds were flagged there (free prechecks) with one or more of the keys tried; the whole-game replay shows no sprite without its figure


## Friction
- reuse: [local: engines] la_corona_encantada's verifier shape, the speed macros, hooklib, simpool, figmask and figoutline used as they are
- retries: [local: design changes] sprites set at the draw instead of a list at the loop top; six can pictures
- environment: [none: nothing at intake]
- hand-rolled: [local: needs a second engine whose plotter copies run one for one] lockstep(): a recording replayed on the whole patched game with the hook instructions not counted; any engine whose plotter copies run one for one could share it
- scratch: [local: censuses] picture, record and edge counts over the whole recording, outside the repo; results in the plan

## Technique use
- patch.display-atomic-switch: used as designed: helped
- patch.whole-altrom-image: used as designed: helped
- patch.tail-restore: used: neither the converter's nor the survey's place for the tail is dead

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.nop-stores-keep-timing: used
- lesson.incremental-draw-engines: used
- lesson.sound-in-fast-window: helped: named the cause of the short passes
- lesson.look-moment-out-of-step-own-screen: helped: explained item e, does not cover a build with no ink on the ULA

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage B1 (hooks, build, replay of the whole patched game).
- 2026-12-22 stage A1 (design: plotter copies without stores, sprites shown once a pass).
- 2026-12-23 stage B2 (hooks at the game's speed with their time paid back, death pictures, record, look): survey skipped: the survey entry of stage 0 stands, nothing was surveyed again.
- 2026-12-26 1.1: the player cyan, as in the original.
- 2026-12-27: outline and colours are paint (parts declared); default build as before.
