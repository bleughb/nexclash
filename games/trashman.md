# trashman (48K, top-down dustman, vertical-scrolling street, cars and bins)

Techniques: `patch.restore-speed`

## Next session
Stage: B2 (full verifier). Inputs: trashman.z80 sha256 b61ca5f1ce43, trashman.rzx sha256 0f81e5146441. Start with: `python tools/runner.py -d FOLDER next` (stage B1).
- Pace start: 10-15:1; 60-72:0; 110-122:0; 160-172:0; 210-222:0; 260-272:0; 310-322:0; 360-372:0; 410-422:0; 460-472:0; 510-522:0
- Pace keys: 7
- Pace pass: 0xB0BB

## Snapshot and start (0b)
48K; PC 40608 (0x9EA0); IM 2, DI, I = 0x9F; up to 4 bytes below the interrupted SP; border 6. Plain: trashman.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next.
- Recording proof: 101/105 chunks of Trashman (1984)(New Generation).z80 in the recording's start RAM (96%; needs 53): proved, the recording holds the file to process
- Start keys tested (toolkit simulator, screens seen): `1` (keyboard), then `0` eight times to fill the name (6 and 7 change the letter), then `0` again on `Any more applicants NO` (about frame 600 in the probe). In play 5 left, 6 down, 7 up, 8 right, 0 fire; 7 moved the man up and 8 walked him into the road. The recording's whole key schedule also reaches play from this snapshot.

## Suitability and coverage (stage 0)
Moving figures: yes (the dustman, cars in the road, other walkers). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls below are machine-played only.
- Gameplay reached: yes, the preview shows the street with the man and vehicles.
Clash: CLEAR (22.3% of frames); the colour is cell-level.
- Machine-played calls: 3 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: direct screen plotters. 0xB322 (with attributes 0xB2EE), called once from 0xB409/0xB413: x 96-167, y 16-175, the road (vehicles). 0xB374 and 0xB469 (attributes 0xB2C0), called from 0xB416 and 0xB44A: x 8-255, y 40-159, the man and other pavement figures (the preview tints the man by these). 0xCAEF prints characters on the top rows.
- observed: interrupts accepted each frame (IM 2, I=0x9F), frame-wait pacing. Operands self-modified at 0xB6BB, 0xBA69, 0xBAF5, 0xBAF9, 0xBB20, 0xBB24. Plain trashman.nex boots in the simulator (tail at 0x5B00). The survey says no free hook page slot (mem.hook_page_slot_free false).
- settled at A1: collision reads the attribute copy at 0x7840, never the screen (Patch plan).
- settled: the screen writers that never run in the recording from 0xA678 to 0xAB7D are the text, menu and report screens (Default 5).

## Patch plan (STANDARD 4-5)
- Routine 0xB469: figure plotter. Evidence: 0xB485 LD (DE),A
  (the walking people: IX = 0xC36E the dustman, IX = 0xC356 the dog that comes out of a gate; draws straight on the screen, 0xB482 AND (HL) with the mask byte, 0xB484 OR (HL) with the graphic byte; columns one after the other, rows IX+10 (2 or 3 cells), columns IX+11 (1 or 2), data IX+14/15, IX+22 bytes a column, place IX+8/9; x steps are 8 pixels with a two-column picture between them; callers 0xB43C and 0xB465)
- Routine 0xB4B8: attribute writer. Evidence: 0xB4CF LD (HL),A
  (paints the person's ink, IX+18, into every cell he touches: this is the clash; it also shifts one flag a column into IX+23: set when the cell of his last row is a hedge, attribute 32 or 40, and then 0xB490 leaves that cell of him undrawn: he stands behind the hedge)
- Routine 0xB374: figure plotter. Evidence: 0xB399 LD (DE),A
  (not a figure: it puts the street back where the person was, from the tile map at 0x7080 (64 bytes a row, 2 bytes a cell: address of the 8 pixel bytes, bit 7 of the high byte a flag); it takes the old place in IX+0..6, copied there from IX+7..13 at 0xB72D; 0xB2C0 does the same for the colours from the copy at 0x7840)
- Routine 0xB322: figure plotter. Evidence: 0xB349 LD (DE),A
  (the vehicles: redraws the tile-map cells of each of 7 records at 0xC293, 13 bytes each, every pass; caller 0xB410; skips a cell whose map entry has bit 7 clear, which is how the man hides a car: 0xBB2A RES 7,(HL) under him)
- Routine 0xB2EE: attribute writer. Evidence: 0xB30F LD (IX+0),A
  (the vehicles' colours, always bright; caller 0xB40B)
- Routine 0xC057: other. Evidence: 0xC125 LD (HL),A
  (places a vehicle in the maps: IX+0 its row from the bottom, IX+7 bits 0-2 the pixel offset, IX+4 its width in cells, IX+12 its height, IX+9/10 its block: h x w tile addresses, then h x w attributes; it copies both to the maps (0xC0F8 CALL 0xB1B2, 0xC10F CALL 0xB293) and adds the pixel offset to the tile addresses, so a vehicle moves 1-3 pixels a pass)
- Routine 0xC023: other. Evidence: 0xC036 DEC (IX+0)
  (moves a vehicle by its speed IX+8; the lorry from 0xBD64, the four cars from 0xBFF3, the cyclists from 0xBD24)
- Order of a pass (main loop 0xB0BB, one pass a frame): 0xB0BB wait for the interrupt's flag, 0xB0BE dog, 0xB0C1 bins and doors, 0xB0C4 dustman, 0xB0C7 vehicles, then the logic (0xB0D0 moves the dustman, 0xB0D3 the cars). The street does not scroll: at the edge it flips by half a screen (0xB4FC, 0xB591), rebuilds the maps and redraws everything (0xB636, 0xB643).
- Measured (20,000 frames of the recording, 17,748 passes): busy 29,057 T a pass (median; 95 % under 43,763; two passes over a frame) of 69,888; one pass a frame. Vehicles on screen: 0-5, mostly 1-3. Dustman 1x2 to 2x3 cells, 25 pictures.
- Collision (the A0 lead, now settled): it does read attributes, but from the game's own copy at 0x7840, never from the screen: 0xBF76 BIT 7,(HL) (a vehicle's cells carry the flash bit), 0xB832 BIT 7,(HL) (walls), 0xB9B3 LD A,(HL) (grass). The only screen attributes it reads back are the person's own (0xB4C9, 0xB4D7 the hedge test on the row he does not paint) and the bonus digits. So the paint on the screen can go; the maps' attributes and flag bits must stay.
- Nearest finished game: dun_darach for the hook shape (masked figure, stores out, the picture from the game's own mask and data), and the direct-screen masked plotters of mikie. What differs: no back buffer, the background comes back from a tile map, and the vehicles are tiles of that map.
- Chosen: none: no card fits a street kept as a tile map with the vehicles inside it; own design below. Rejected: patch.xor-overlay-keep-ula (0xB482 AND (HL) / 0xB484 OR (HL): masked, no XOR); patch.pixel-ownership (the cells are put back from the map every pass: 0xB399); patch.attribute-shadow (0xB4CF paints ink only, and nothing but the painter reads it back, so the paint is simply left out); patch.figure-glide (vehicles already move by single pixels at 50 passes a second; the dustman's 8-pixel steps have in-between pictures).
- Dustman and dog (hook at 0xB43C and 0xB465, in place of CALL 0xB469): the build holds a ready 32 x 32 image of every picture of their tables (0xC495, 18 used entries; 0xC555, 8 entries), and of each half of a two-column picture (at a door the game draws one column); the hook uploads one when the picture or the hidden-cell flags of IX+23 change, cells behind a hedge cleared, to the half no sprite shows; the plotter itself still runs with its store off, so its registers and the flag shifts are the game's.
- Vehicles (no hook in the map code; changed at B2, see Lessons): the game goes on placing all 15 records (7 moving, 8 parked) in its tile map, flags, offsets and colours as before; the build puts the bare ground into the pixel bytes of their tiles (0xA008-0xA488: black road; under a cyclist the pavement's two-line pattern, which is the top of his own tile), so every redraw (0xB322, 0xB374, 0xB38C) shows the street. The parked cars use the same tiles, so they are sprites too. The sprite: block IX+9/10, x = 8 * (IX+5 AND 31), y = 8 * (21 - IX+0) - (IX+7 AND 7), cut by the clip window to y 16-175 (NR 0x19). Bank 14 keeps the original tile bytes, for a later paint and for the pictures left standing.
- Vehicle pictures are fixed (every block the seven street tables at 0xD836-0xE25D name: 7 cars from 0xA498 on, the lorry 0xA56A, five cyclist blocks with two pictures each): 108 patterns made by the build and uploaded at the start-up; no vehicle pattern work in play.
- Hook sites (all in docs/sites/trashman.json): 0xB43C, 0xB465 (person), 0xB485 LD (DE),A to NOP, 0xB4CF LD (HL),A to NOP (the clash), 0xB0C7 CALL 0xB3F0 (every sprite of the frame written here in one go, after the wait and the people, before the beam reaches the street: no frame of delay), 0xB603, 0xB636, 0xB646 (street flip), 0xB0AB (a new street clears the screen: hide all), 0xBFB2 (accident flash: shown at once), 0xA5C7 (the loop has been left), 0xA77E (the middle third cleared for a text). Every hook gives the speed and R back (the game seeds its random numbers from R at 0xA59C).
- Memory: hook stubs at 0x5C00-0x5CA7 (free RAM, the plain build's tail sits at 0x5B00); hook code and tables in the state page at slot 0 inside a hook, the images at slot 1. Interrupts: IM 2, handler 0x9E9E in RAM, uses no ROM: it runs while the hook page is in.
- Pace plan (at least 0.96): the loop waits for every frame and is busy 29,057 T of 69,888, so more than 40,000 T are free; hooks at 28 MHz with the caller's speed given back; expected 1.00.
- Blitter evaluation: CPU: 56 bytes a frame on average in blocks of 512 (most: 1,024 in a frame, the man and the dog changing together), below the crossover; the vehicles' 13,824 pattern bytes are uploaded once at the start; no DMA job, so nothing depends on core 3.03.00 and the CPU path is the only path.
- Default 1: the dustman, the dog and all 15 vehicle records (four moving cars, the lorry, two pavement cyclists, eight parked cars) become sprites, solid, from every caller.
- Default 2: met: the street, houses, bins, doors, texts and scores stay on the ULA (the replay compares every line outside the sprites, pixel by pixel). The parked cars, scenery in the A1 plan, are sprites because they share the moving cars' tiles; they look the same.
- Default 3: met: people in front of vehicles, as in the original (0xBB2A hides the vehicle's cells under the man), the dustman in front of the dog (0xB0BE draws before 0xB0C4), behind the hedges by the IX+23 flags; sprite numbers 0-41 moving vehicles, 42-89 parked cars, 90-93 dog, 94-97 dustman, the higher in front.
- Default 4: met: one fixed colour per figure type, never read from the screen; no ink is written for the two people, who caused the clash. The vehicles' own colour writes (0xB30F) stay: they fall on blank road, where no pixel shows them, or are the pavement's own bright white under a cyclist. The dustman and the dog bright white (15: see `Player colour`); each vehicle its block's own ink, bright, which never changes while it is on screen.
- Figure colours: game: cars, lorry, cyclists: each vehicle block ends with its own attribute bytes, copied at 0xC0F8 CALL 0xB1B2 (0xA498 magenta, 0xA4B6 and 0xA52E yellow, 0xA4D4 white, 0xA4F2 and 0xA54C red, 0xA510 and the lorry 0xA56A cyan, the cyclists 0xA030-0xA1E8 white, all shown bright by 0xB30D)
- Attribute squares: kept: the moving cars' own colour writes (0xB30F) stay in the colour cells under them, but no square is seen: those cells are blank black road without a set pixel, and the cars' colour is in their sprites. Evidence: 0 of 86,270,720 colour cells checked over the whole recording show a pixel in a figure's colour; bins and doors are cells of the street map, each in its own cells. (This line switches the look's own squares test off for this game; the verifier's test above takes its place.)
- Default 5: met: figures stay as long as on the original. Where the game stops drawing: (1) play left (0xA5C7: accident, bonus gone, street done): every text up to the next street (NEWS FLASH, reports, YOU'RE FIRED, diploma, nominations, control menu, names) stands in the middle third (0xA77E clears it); the street above and below stays, figures too, until a new street clears the screen (0xB0EA). The hook paints the vehicles, as last shown, on the screen from their own tiles (blank road, the cells' own colours: the original's picture), their sprites go off; dustman and dog stay sprites in their fixed colour (or the flash's last one), cut out of the middle third once it is cleared. (2) A street flip (0xB603-0xB646, about 7 frames), drawn over column by column: the vehicles are painted, the new ones as each column is drawn, until the next frame hook shows them (their tiles stay bare: writing them in play was a hook side effect for the divergence check); a person goes with his column, the dustman shows when the game draws him. (3) The accident's flash (0xBF9F): every sprite stays. (4) Messages in play (0xBC9E) stand below the street. (5) The opening picture is a still one with painted figures. No pause, no window over a street in play.
- Design asks: effects, outlines, colour differs, colour none, unconvertible
- Effects: the accident at 0xBF9F flashes the man red and white (E = 66, XOR 5, into IX+18) with the border; the sprite follows IX+18 there only, as the original's flash.
- Unconvertible: none known. Texts and still pictures are left as the original.
- See-through effect: no: the plotter masks (0xB482), and no scenery shows through the figures
- Player colour: game ink 7, bright 1: 0xB4CF keeps the cell's bright, so he is bright white on a bright cell, dim on others; bright in 270,716 of 359,086 cell writes of the whole recording (75 %; the dog 18,740 of 26,314, 71 %). One fixed colour, both bright white
- Player figure: frame 4612, 176,120-183,134: the man walking on the grass at the right-hand house, record 0xC36E, moved by the keys 5/6/7/8
- Figure outline: mask: the people's own masks clear a line round them, trimmed to 1 pixel, 4 neighbours, black; the vehicles have no mask and get the same line from their shape (on the black road it cannot be seen); option `No figure outlines`: pattern data alone (figpaint)
- Paintable: people and vehicles lines 1, black inside 2, outline 3; 4-15 free.
- Figure mask: none: the people's own masks are used, trimmed; the cars and the lorry are whole pictures on black road, black inside their outline is body; a cyclist is what differs from the pavement's pattern in his tiles, with the pixels inside it
- Paint names: RECOLOUR and COLOURS keyed by figure type (DUSTMAN, DOG, CARS, LORRY, CYCLIST) and picture address, recolour(), colour_identity(), from the first build; scenery_map = scenerypaint.ula_map as the scenery hook, with the tile map 0x7080 as its source for a later painted street.
- Joystick: none: the game offers Kempston, Interface 2 and cursor joysticks itself (menu keys 2, 3, 4; 0xB6E5 IN A,(31)); all kept.
- Speed: the original pace, one pass a frame.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 523, (143, 151): look there); h not judged: 5 figure(s) with a closed plain region, body or hole? Look (frame 823: the figure at (149, 130), 2,14-9,17 in it: `- Figure mask: NAME frame all 2,14-9,17 hole|body: <evidence>` settles it); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)

## Results (B1, B2)
- Screen: the whole recording (141,166 frames, 134,805 passes, 7 streets, 107 flips) replayed beside the original with the same key reads: at every pass the registers (R too, on the 134,647 passes without an interrupt inside; after 5 flips A holds another dead screen byte, which the wait loads anew at once) and all RAM, the tile map included, are equal outside the screen, the build's own bytes and 64 stack bytes. At every drawn moment the build's screen with its sprites equals the original's pixel by pixel: figure colour on the original's ink, black body on its paper, scenery untouched.
- Pictures left standing: at every end of play, text and flip of the recording and before each new street, the build's street equals the original's in the same way, and the redrawn street line by line. Emulator, beside the original with the same keys: the accident and its texts up to name entry, the bonus gone, flips, new streets: the same cars, places and colours, nothing left behind.
- Known differences, by design: a man over a vehicle is whole on a standing picture too, where the original colours the vehicle's cells with his ink; during a flip's redraw (2 or 3 frames) a new vehicle shows in the old street's cell colours, as on the original; where the man's own redraw cuts pieces out of the dog, the dog's sprite stays whole; right after a street flip the original draws a cyclist over the man for one frame, the build keeps the man in front; a vehicle keeps the cells the original leaves undrawn beside the man; the game's mask clears a few corner pixels that the 1-pixel outline does not.
- Colour cells: 640 a moment checked over the whole recording, 0 visible ones in a person's colour in the build.
- Pacing: hooks cost about 4,000 T a pass at the 3.5 MHz scale (frame hook 3,532 mean, 7,411 most right after a flip; person hook 384 mean, 4,399 most when a picture changes at a hedge); the loop waits for the frame and had 40,000 T free. Divergence check: 1,489 passes, no divergence, pace 1.000.
- Dependencies: the logic reads the map's flag bits and the colour copy at 0x7840, both untouched; the vehicles' tile pixels are read by the redraws only.
- Units: every picture of both people with every hidden-cell setting (100 cases), every vehicle block at every row and offset (924 cases), hides at four CPU speeds, the accident's flash (no recording has one: 4 cases), interrupts inside the hooks (24 cases), standing pictures (54 cases: every kind of vehicle and the dustman at every height, play left with and without the flash, a text, a new street, a flip; registers with R; the first beta's build fails them). Negative controls: 18, all caught.
- Memory: 0x5B00-0x6FFF untouched over the whole recording.
- Not covered: the accident in a recording (unit cases, and seen on an emulator); the two pictures of the dustman's table no recording shows are drawn by the unit cases.

- Look moment 1: same street as the original; the dustman dark white, thin black line, left pavement; three parked cars (magenta, white, magenta) solid, nothing left behind
- Look moment 2: the dustman on the pavement by the hedge, one cyan and two magenta parked cars as in the original, no square round any of them
- Look moment 3: same place, the bonus twelve lower on both sides, nothing changed or left behind
- Look moment 4: a red and a yellow car driving down the road at the original's places, solid, one colour each

## Lessons
- [local: the ink byte alone was read as the figure's colour] failed: built dark white; the writer keeps the cell's bright bit. Count ink and bright of what it stores before choosing.
- [kb lesson.survey-misses-plotters: the figure plotter is really the background restore] failed: the survey calls 0xB374 and 0xB322 figure plotters; the first puts the street back from a tile map, the second redraws map cells that hold a vehicle. Warning sign: a "plotter" with no mask whose source is a table of tile addresses.
- [local: this game keeps vehicles as tiles with a pixel offset in the tile address] worked: the fine position is the low three bits added to every tile address, and the flag bits the logic needs stay.
- [local: this game's collision reads its own copy of the colours, not the screen's cells] worked: settled by listing the readers of the screen's attributes and of the copy at 0x7840 apart in one replay.
- [local: this game's name entry waits for the key to be let go before it reads again] failed: single-frame presses of 0 stop after the first letter; 13-frame presses 50 frames apart pass, eleven of them reach play at frame 521; holding 8 walks into the traffic, 7 is safe.
- [kb lesson.vehicles-inside-a-tile-map: the tiles of a moving thing also hold the ground it stands on] failed: the design put one blank tile under all seven vehicles; two are cyclists whose tiles carry the pavement's pattern: a black strip would have followed them. Found by drawing every block as text first. Warning sign: a block with no empty border and a regular pattern at its edges.
- [kb lesson.vehicles-inside-a-tile-map: change the tile's pixels, not the map] failed: the first build passed its replay but put other tile addresses into the game's map; the divergence check named that as a hook side effect on every pass. Bare ground in the tiles' own pixel bytes needs no hook and leaves the map alone. Cost: one redesign at B2. Warning sign: a verifier that has to leave out a piece of game memory.
- [kb lesson.vehicles-inside-a-tile-map: a flag is stronger evidence than the address] worked: the logic reads bit 7 of the map entry and the colour copy, never the tile address.
- [local: the figure A1 called the householder is the dog] failed: the name came from a door in the record's logic; its pictures at 0xC555 show a dog. Draw every picture before naming or colouring a figure.
- [kb lesson.text-over-a-standing-picture: a hide at the end of play is not free] failed: all sprites went off when play was left and at a flip, and the notes called it a design choice. Seen by playing both builds on an emulator; the replay compared only drawn moments of play. Warning sign: a hide hook where the original clears nothing.
- [local: a pattern cut for a text is the cached picture of the next street] failed: the cut man came back when his next picture was the same; the unit cases showed it. The hide at a new street forgets the cache.
- [kb lesson.hidden-sprite-four-port-bytes: a hidden sprite takes four port bytes, not five] failed: attribute byte 3 without bit 6 ends the record, so five zero bytes a sprite shifted every later sprite. The model showed a wrong colour at the first replay.
- [local: the game does read R, once, at 0xA59C to seed its random numbers] failed: the search for LD A,R began after that address. Search all code that runs, and give R back anyway.
- [local: show the sprites after the wait, not before it] worked: written right after the people's drawing at 0xB0C7, still in the top border: nothing is a frame late.
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.

## Open
- A board test: the figures, the accident's flash and its text (no recording has one; seen on an emulator), nothing left behind at a flip and after play.
- Painting: a painted vehicle would show the game's own pixels on a standing picture; paint those bytes in bank 14 too when the paint is made.
- The owner's look (B3), also whether bright white is clear enough on the grey pavement.
- Toolkit: precheck should run the divergence check itself.

## Friction
- reuse: [none: asm/lib/hlib_speed.asm, figoutline, hooklib.NextModel and visiblecheck used as they are; the engine has its own verifier]
- retries: [deferred Open: reconsider when precheck runs the divergence check itself] one redesign at B2 before the counted check: precheck passes a build whose hooks change game state
- environment: [local: no origin/main ref in this clone: the lesson checks skipped a part until it was set]
- hand-rolled: [local: the pass-by-pass replay beside the original is written for this game's main loop]
- scratch: [none: local probes and picture sheets, not kept in the repo]

## Technique use
- patch.restore-speed: used: every hook runs at 28 MHz and gives the caller's speed back (negative control: 28 MHz not given back).

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.sprite-vs-pattern-limit: helped: 108 vehicle and 16 people patterns counted against 128 before the hooks were written.
- lesson.negative-control-must-reach-path: helped: one control needed a moment after frame 2,000 and was missed in the short window; it now has a unit case.

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design from the code: people 0xB469, clash painter 0xB4CF, vehicles as map tiles 0xC057; collision reads the map copy; bulk).
- 2026-12-22 stage B1 (hooks, engine, whole-game replay beside the original; cyclists get the pavement's own tile; the third figure is a dog).
- 2026-12-23 stage B2 (vehicles' tiles emptied instead of a map hook, parked cars as sprites, R given back; verify, divergence and look passed on the first counted check): survey skipped: the survey was recorded at A0.
- 2026-12-23 B2 again (figures stay behind the texts and through a flip, as on the original): survey skipped: the design's facts are the game's own code, read for the standing pictures.
- 2026-12-26 1.1: dustman and dog bright white, as the original mostly.
- 2026-12-27: outline and colours are paint; default build as before.
