# rec_snapshot (48K, platform and ladder game collecting oil, Bug-Byte 1984)

## Next session
Stage: A1 (design) closes with this check; B1 (the hooks) is open. Inputs: rec_snapshot.z80 sha256 64bd4fbed082, rec.rzx sha256 281de5ea4172, 183380 frames. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 52429 (0xCCCD); IM 2, DI, I = 0xCF; up to 24 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5EE0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (201 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 123/154 chunks of Turmoil (1984)(Bug-Byte).z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: CHECK - 1 CALL site to a routine in code that ran was never reached by the recording (open call below; a report, not a stop). Seen: the mechanic (player, cyan in the game's own colour), arabs, a car, falling oil drops and a swinging rope, over brick platforms and ladders.
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Open call 26345 -> 25743 (0x66E9 -> 0x648F): none. the survey reads character printer from a code signature (read the code), 616456 pixel / 77057 attribute bytes; machine search: 1000825 frames explored from 7 start(s) (the snapshot; rec.rzx frame 1; rec.rzx frame 57; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 8 bytes away at 26353 (0x66F1); prompts answered: 126. Disposition: not yet (stage B1)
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
- Design: the moving callers go to hook copies of the four plotters in which every store to the screen is a read of the same cell (LD A,(HL) or CP (HL), 7 T, the same access; 0x63E6-0x63FE uses the carry, so LD A,(HL) there), so the game's time and records stay the original's to the T state and nothing is painted. Sites: 0xD10E and 0xD111, 0xD8AA and 0xD8AD, 0xD466 and 0xD469, 0xD4B1, 0xD63B: all 3 bytes, an address changed. The hook notes (record, picture, mirrored, y, x) in a list for this pass. At the loop top 0xD033 (LD SP: 3 bytes) one burst shows the list and hides the rest. The erase 0x62E1 stays: it prints the same scenery again and is also how cans on the floor and a rope behind a figure are put right.
- Pictures: from the game's tables at build time, both pointer pages and the small addresses above; each figure gets a 1-pixel ring, so 16 wide becomes 18 and takes 2 x 2 tiles, the usual 14 takes 1 x 2. Mirrored pictures use the sprite mirror flag. About 35 figure pictures and 18 small ones: about 105 of 128 patterns (4-bit); at most 3 x 4 + 4 + 13 sprites.
- Hook memory: one own 8K page mapped in slot 5 (0xA000) inside a hook and put back on leaving; the entry stubs in the spare part of the ROM image (0x386E-0x3CFF). The game runs ROM code (0x03B5 sound, 0x24BA line), so the image keeps every ROM byte outside that span.
- Stack: main 0x5CF6 down, lowest seen 0x5CD0, the handler takes 24 bytes of it: the hooks keep to 4 bytes on it and use their own stack in the hook page with interrupts off for a few instructions only.
- Timing: the game free-runs, a pass takes 343,000 T in the median (4.9 frames; 262,797 to 426,854 for the middle 90 %). The plotter copies keep their time; the added work is 3 to 7 list entries of about 60 instructions and one commit of about 30 sprites, at 28 MHz about 2,500 T of game time a pass, under 1 %: expected pace 0.99. If it reads below 0.96, the commit is paid back out of the wait at 0x5B3E and the erase of the figures.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x63AF LD (HL),A); patch.whole-altrom-image (0xCD26 CALL 0x03B5 and 0xCD94 JP 0x24BA run ROM code, so the image is the whole ROM). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0x63A2 RL D, no XOR); patch.scratch-redirect (no buffer); patch.attribute-shadow and patch.ink-rectangle-sprites (the paint is simply left out, nothing reads it: 0x67E8); patch.pace-limiter (hooks add time, they save none); patch.isr-deferral (0xCCCC plays sound only); patch.preserve-r (exec.game_reads_r false); patch.figure-glide (10 updates a second would look smoother, but the sprites would leave the ladders and the rope; a later NXC option).
- Nearest finished game: Chuckie Egg (figures drawn straight on the screen, stores taken out of the plotters, sprites set at the draw). Differences: here the drawers are shared with the car and a menu page, so callers are redirected and the routines kept; the list is shown once a pass; pictures are mirrored; the picture box is opaque.
- Blitter evaluation: not used because nothing is copied: patterns are uploaded at the start, a commit is about 30 x 5 bytes (docs/DDMA.md); the no-blitter path is the default.
- Default 1: every moving figure is a sprite at all eight caller sites: player, Arabs, carried can, falling drop with splash, dropped oil.
- Default 2: platforms, ladders, rope, car, cans on the floor, HUD and text stay on the ULA.
- Default 3: the original's order: drop and dropped oil at the back, then player, can, Arabs 1 to 3 in front.
- Default 4: one fixed colour per figure type from a table in the build: player dark white; all Arabs magenta (the original shows it at frame 100; the game draws them in the player's new colour, so they need another one); drop, splash and dropped oil yellow, the game's own; the can as the game sets it. Provisional.
- Default 5: sprites off when the picture is cleared (0x6582), so at every new level, lost life, instruction page and title; no window opens over play.
- See-through effect: no: the picture is stored as an opaque box (0x63AF); solid inside the shape, open between the legs, the box round it gone.
- Player colour: dark white
- Player figure: frame 140, 26,98-35,119: record 0x786A, moved by I and P, alone in front of black; the can is not yet carried
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures: they are single colour and cross white ladders and red and white bricks. NXC option `No figure outlines`, off
- Figure colours: game: oil can: 0xD4F0 LD A,6 makes it yellow when filled and 0xD57A LD A,7 white when emptied (0x783E); it tells the player whether he carries oil
- Attribute squares: all go: 0x63EB-0x6400 (6 cells) and 0x62DF (1 cell) paint nothing for a moving figure.
- Paint names from the start: RECOLOUR (player, arab, can, drop, oil), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the character map at (0x5B06) is the hook for a later scenery paint).
- Controls: the game's own keys (I P Q Z M), its second key set and its Kempston read (0xE1BE IN A,(C)) stay.
- Pace start: 5-12:S
- Pace pass: 0xD048
- Not covered: the end-of-level drive (0xD708 scrolls the car with interrupts off): the last sprites stand until the picture is cleared, as the figures do in the original.
- Design asks: effects, outlines, colour differs, items
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: the survey window covers 8 % of this long recording] failed: the survey stopped at 15,057 of 183,380 frames and lists 0x8A02-0xBFFF as untouched; it holds the maps of later levels. Cost: none, seen before the memory plan. Warning sign: 13,008 of those 13,822 bytes are not zero
- [local: one draw routine here serves figures and scenery] worked: a census of record address, caller and picture at each plotter over the whole recording split moving figures from the car and the menu page in one run
- [kb lesson.nop-stores-keep-timing] worked: a free-running game whose time is its drawing keeps its pace when the stores become reads instead of being skipped

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- patch.display-atomic-switch: used (chosen in the design, not built yet)
- patch.whole-altrom-image: used (chosen in the design, not built yet)

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.incremental-draw-engines: used

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: plotter copies without stores, sprites shown once a pass).
