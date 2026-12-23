# phantomas (48K, flip-screen XOR platform explorer, Dinamic 1986)

Techniques: `patch.xor-overlay-keep-ula`, `patch.attribute-shadow`, `patch.pace-limiter`

## Next session
Stage: B1 passed; B2 (full verifier) open. Inputs: Phantomas (1986)(Dinamic)(ES)(en).z80 (file to process, MD5 0d8fdbddccbaaee55f6301bb98e2ed6e); recording start snapshot rec_snapshot.z80; recording rec.rzx (sha256 3e92d3d8d582, 102678 frames). Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K, PC 0xC7F8 (title tune), IM 1, DI, SP 0x5F92, border 0; plain .nex boots in simulation, tail at 0x5CC0, printer buffer 0x5B00-0x5BFF holds the plotter parameters (keep_printer_buffer).
- Recording proof: 145/159 chunks of Phantomas (1986)(Dinamic)(ES)(en).z80 in the recording's start RAM (91%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes (player and up to 5 moving objects, XOR, 16x16). GATE: CHECK - 5 CALL sites never reached; frames 1-15000 of 102678 analysed.
- Open call 53829 -> 53876 (0xD245 -> 0xD274): none. attribute-only: draws no pixels; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: own-site: the callee 0xD274 empties the window by three CALLs (0xD279, 0xD281, 0xD289), all three hooked (`local.wipe.top`, `.middle`, `.bottom`), so every caller passes the hook.
- Open call 64449 -> 53876 (0xFBC1 -> 0xD274): none. attribute-only: draws no pixels; machine search: 551913 frames explored from 8 start(s); nearest code run: 23 bytes away at 64472 (0xFBD8). Disposition: own-site: the same callee, the same three hooked CALLs (`local.wipe.top`, `.middle`, `.bottom`).
- Open call 64531 -> 55378 (0xFC13 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: entry: the printer's own entry 0xD852 is hooked (`local.print.entry`, LD HL,(0x5B04) replayed, all registers as before): it prints as always, its colour goes to the shadow as well.
- Open call 64582 -> 55378 (0xFC46 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64581 (0xFC45). Disposition: entry: the printer's own entry 0xD852 is hooked (`local.print.entry`, LD HL,(0x5B04) replayed, all registers as before): it prints as always, its colour goes to the shadow as well.
- Open call 64653 -> 55378 (0xFC8D -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64652 (0xFC8C). Disposition: entry: the printer's own entry 0xD852 is hooked (`local.print.entry`, LD HL,(0x5B04) replayed, all registers as before): it prints as always, its colour goes to the shadow as well.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD0C1 is the one XOR plotter (94% of pixel bytes), parameters in 0x5B04 (graphic), 0x5B06 (x, y in ROM coordinates, y up: screen row = 175 - y), 0x5B08 (height) and 0x5B09 (width) in cells, 0x5B12 (flags), 0x5B13 (attribute); DI at entry, EI at exit. It paints attributes through 0xD1AC and draws scenery too (callers 0x70D6, 0x70FB, 0x7132, 0x7152).
- observed: player: 0xCC7B (XOR, graphics from 0xABB8 by frame 0xCD8D/0xCD8E, position 0xCD8B x,y; CALL 0xD0C1 at 0xCCBE). 0xD201 handles his cells.
- observed: moving objects: table at 0x5B7D, count 0x5B7C is 0 or 2-5 (census over 15000 frames), 16 bytes each, drawn and moved by 0xCEBC (XOR at 0xCEBE, again at 0xCF6C / 0xCFDE); called from 0xAE9E. Static items drawn once by 0xCD6C; pickups by 0xCE2C (XOR loop at 0xCE12); life bar by 0xD094.
- observed: main loop 0xAE88 (1645 passes in frames 161-4999, about 3 frames a pass). Timing is its own code: a busy wait at 0xAEB6-0xAEC0 with a per-room value from the table at 0xFF80 (index 0x5B86), interrupts mostly off. Beam-chase wait 0x6E7C then copy at 0x7111.
- observed: controls table 0xD63D: O, P (sideways, order not checked), Caps Shift, Z, ENTER (-> 0xB02D), Symbol Shift (aborts to 0xAE13). Menu at 0xD394: 6/7 change the control option (0xD63C, 1 keyboard), ENTER starts. CEBC uses the ROM calculator (RST 40): keep IY.
- observed: XOR see-through: figures show scenery inverted inside them (84 of 112 draws over foreign ink).
- observed (A1): 0xD0C1 takes A = 1 erase, 2 player or fixed piece, any other value draw; graphic word 0x5B04, x 0x5B06, y 0x5B07 (screen line 175 - y), height 0x5B08 and width 0x5B09 in cells; graphics are cell by cell, 8 bytes each, left to right, shifted at draw time.
- observed (A1): with one list entry per (graphic, x, y, width, height), each plot toggling its entry, the list holds exactly the objects of 0x5B7C plus the player at every pass (3,638 passes). Life-bar plots (0xD0B1) are left out.
- observed (A1): attributes: 0xD1AC paints the box, 0xD1E6 paints the same box in a second map 0x5FD0-0x62CF (screen attribute + 0x7D0), 0xD1DB reads that map back when the player is drawn. Game logic reads the screen's own attributes: 0xCC65 and 0xCBDF-0xCC1C test bit 6 (bright = an object or a deadly cell), through the address from 0xCEAC. It also reads pixels (0xCC2B-0xCC3F and 0xCC4B floor and walls, 0xCDB0 and 0xCE4A switches).
- observed (A1): attribute writers in 9,000 frames: 0xD1CE (the box painter), 0xD2AE, 0xD308, 0xD400, 0xD877 (room set-up and text), 0xBF53 (event flash), 0xCE73 and 0xCE9F (switches), ROM 0x0C08; 0xB858 (colour cycling) later in the recording.
- observed (A1): a pass is 159,028 T median (p10 92,591, p90 223,888, min 69,538): number and size of the plots plus the per-room busy wait 0xAEBD. LD A,R stands at 0xFCB3 and did not run.
- inferred: clash measure is low (3.1% of frames), so the gain is Next sprites with own colour plus the smoothness route.
- unknown: the five unreached CALL sites (two attribute, three text); behaviour past frame 15000; whether collision reads screen pixels.

## Patch plan (STANDARD 4-5)
- Routine 0xD0C1: figure plotter. Evidence: 0xD0FE LD (HL),A
- Routine 0xB45C: figure plotter. Evidence: 0xB47A LD (HL),A
- Routine 0xD1AC: attribute writer. Evidence: 0xD1CE LD (HL),A
- Routine 0xD1F2: other. Evidence: 0xD1FB LDIR
- Routine notes: 0xD0FE is preceded by 0xD0FD XOR (HL); 0xD1F2 copies the room's attributes to the second map 0x5FD0.
- Route: sprites laid exactly over an unchanged XOR picture, with an attribute shadow. Nearest finished game: cauldron (the same two cards, 48K, one XOR plotter with many callers); then incredible_shrinking_fireman. Different here: figures sit at any pixel (shifted by the plotter), the logic reads attributes in two places only, and the object records give the colour.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xD0FD XOR (HL); logic reads pixels, so the picture must stay). Chosen: patch.attribute-shadow (render.paints_figure_attributes true: 0xD1CE LD (HL),A; screen.gameplay_reads_figure_attributes true: 0xCC65 LD A,(HL); mem.hook_page_slot_free true: slot 4 with interrupts on, any slot in a hook that holds them off). Chosen: patch.pace-limiter, patch.restore-speed, patch.preserve-r (hook library defaults). Rejected: patch.xor-shadow (logic reads figure pixels: 0xCC4B), patch.scratch-redirect (no back buffer), optimise.pattern-cache (at most 24 sprites, a picture is sent only when it changes).
- Hooks (as built, B1; code: entries in the alternative ROM image at 0x386E, the work in a Next page of its own at slot 0 that also holds the ROM's interrupt code):
  - 0xD0C2 (32 F1 D1), behind the plotter's DI: JP e_plot, every caller. (A jump in front of the DI let an interrupt in now and then that the original loses.) A figure already in the list = an erase: at the calls that are followed by a new draw (0xCCBE for the player, 0xCEBE, the rocket's, the helicopter's, the ball's) its sprites stay until that draw moves them, elsewhere they go at once. The four calls of 0xCC7B that take the player off for a scene (0x6E6A, 0x6EEC, 0xBC0C, 0xBCB9) are among the second kind, and so is 0xCD81, which draws the objects of a room a second time. New patterns go to a second set not on show, the sprites move while the beam is off the old and the new lines, the plotter's body runs at 28 MHz, the hook waits to the original's time. The three EI at 0xD16C, 0xD179, 0xD187 are NOPs: the hook does it.
  - 0xB45C (F5 E5 4F): the arrows' plotter (room 61), the same way; an arrow at x = 0xD8 is not drawn again.
  - 0xD1AC (E5 D5 ED): the box painter, written again: cells of 0x5800-0x5AFF go to the shadow only, the second map 0x5FD0 as before.
  - The readers themselves, not the address helper: 0xCBDF, 0xCBEC, 0xCBF7, 0xCC04, 0xCC11, 0xCC1C (LD A,(IX+n)) and 0xCC65 (LD A,(HL) / AND 0x40) are CALLs that read the shadow.
  - 0xD1F2 (21 00 58): the colours to the second map. Only after the window was emptied are they taken from the screen; else from the shadow, which holds what the original has on its screen, figures' boxes included (0x6E72, 0xBB3D and 0xFBED call it with figures on show).
  - 0xD279 (CD 8E D2): the window is about to be emptied: the figures' colours to the screen, the sprites off.
  - 0xAECB (DD 21 3D): once a pass, behind the room's scene: an erased figure that no draw followed goes.
  - Colours the game changes, to the shadow too: 0xCE73, 0xCE9B, 0xBF4C, 0xB6FD, 0xB84A, 0xFCA2, and 0xD852, the character printer (doors and texts printed in a room). 0xB07C (game over) only marks the shadow old.
  - 0xAFA5: the Kempston port 0xDF becomes 0x1F, the same joystick (0xDF is the SpecDrum on a Next).
- Default 1: met: player, walkers, birds, clouds and platforms that move, rocket, helicopter, hand and flash: every caller of 0xD0C1 but the life bar and the start tower, which never moves; the arrows of 0xB45C.
- Default 2: met: rooms, frame, life bar, text and the wall switches stay on the ULA.
- Default 3: met: the game's draw order: objects in list order, the player in front.
- Default 4: met: one fixed colour a figure: the player dark white, each object the ink of its own record. No screen cell is read.
- Default 5: met: hide_sprites runs as the original begins to empty the window (its own picture of the figures, coloured, is what it then wipes); in the pause and the flashes the figures stay, as in the original.
- Default 5: figures stay as long as the original shows them, to the line and the beam at every emptying; at game over (0xB046), in the flashing rooms and in the pause they stay.
- Hide 0xD279: the original keeps its figures +1 frames (recording): so does the build: its hook gives the screen their colours and takes the sprites off, and the original's own picture is wiped line by line
- Hide 0xAECB: the original keeps its figures +0 frames (recording)
- Player colour: dark white
- Figure colours: game: objects of the list 0x5B7D: 0x5B13 is painted by 0xD15B, constant for the object's life (two discs of one shape in the first room: yellow and magenta; the yellow one and the dark white player pass each other there: two figures); fixed: player, rocket, flame, hand, flash and arrows dark white, helicopter bright cyan (its colour in room 3, also in the flight where the original takes the cells')
- Player figure: frame 8071, 45,118-58,133: the masked man drawn by 0xCC7B from 0xCD8B, the routine the control keys reach
- Attribute squares: none on the display: the objects' boxes go to the shadow, so a cloud or a tower keeps its colours when a bird crosses it.
- Items: the wall switches (pixels by 0xCE12, one cell of colour by 0xCE73 / 0xCE9F) stay on the ULA: black paper, one ink cell that holds only the switch, so no square shows.
- See-through effect: yes: the figures are XORed over the scenery (0xD0FD XOR (HL)), scenery shows inverted inside them; the default build is solid, the original's look is the NXC option `Original see-through`, off
- NXC options: `No figure outlines`, `Original see-through`; one byte each in the hooks' page (which of the four sets of pictures is sent), so they go together. All four sets lie in every build, with the default's sprite places: an option never changes a place or a time.
- Figure outline: shape: no mask exists (XOR); 1 pixel, up / down / left / right only, black; the menu line `No figure outlines` gives the build without it
- Holes: a non-ink pixel enclosed by ink is black body; one joined to the outside is transparent (between the legs, rotor and frame of the helicopter, the rocket's struts).
- Colours of the 2 x 2 to 3 x 3 cell graphics are one ink each; body gaps black.
- Paint names: by graphic address, one record a picture: player 0xABB8 and 0x73BC (18 each), helicopter 0x77D4, rotor 0x784C, tail rotor 0x78EC, rocket 0x7B0C and 0x7B6C, flame 0x7BBC, hand 0xAA50, flash 0xAB30, arrow 0xA978, and every moving object of the 64 room tables; scenery hook: scenery_map.
- Proved over the whole recording (102,678 frames): one list switched by every draw of both plotters and emptied at 0xD274 holds 1 to 7 entries at every pass of 0xAE88 (42,516 passes) and is never left with more; at most 18 sprites.
- Pictures: 194 from the file (64 room tables, scenes, player), 190 of them drawn in the whole recording; looked at on one sheet: 0x73BC-0x7BEC (the player in a space suit, helicopter, rocket, start tower), 0x80A0, 0x8210, 0x9000-0xAB70 objects up to 3 x 3 and 2 x 5 cells, 0xABB8-0xAE17 the player, 0xA978 the arrow.
- Sprites: each figure at its exact pixel; 18 x 18 pixels with its outline = 4 sprites of 16 x 16, 4-bit, up to 6, the rocket 8; eight places of 8 sprites and two sets of 8 patterns each (all 128 pattern slots); the player's place is the last, in front. At most 7 figures and 24 sprites at once.
- Pace plan: the plotter's time by size and x AND 7 with contention (mean of 24 beam places, table PLOT_T in the engine) is waited out on the video line (pace library, debt carried on); a pass's small hooks are made up for by a constant.
- Controls: Kempston is in the game's own menu (6 / 7 choose, ENTER starts): kept.
- In play: yes. Clash: yes, in the cells a figure crosses. BASIC: no. Edition: 48K, English file; the recording is the Spanish text of the same program.
- Rooms: 1 to 64 (0x5B86; set it at 0xAE88 and go on at 0xAE71; the old room stays under the new one then). 0 and 65 up are no rooms.
- Draws 0xD0FE-0xD108: every figure, sprite over it; the life bar's mark (0xD0B1) and the start tower's four pieces (0x7132), stays.
- Draws 0xB47A: the arrows of room 61, sprite over them.
- Draws 0xCE1E: a wall switch or a thing taken, stays.
- Draws 0xD1CE: the figures' colour boxes, to the shadow only.
- Draws 0xCE73, 0xCE9F, 0xD877 in a room, 0xB700-0xB708, 0xBF53, 0xFCAB-0xFCAD, 0xB858, 0xB07C: colours of switches, door sign, lightning, walls, the whole window, stays.
- Draws 0xD296, 0xD2AE: the window emptied, erases.
- Draws 0xD308, 0xD400, 0xD4FD-0xD50A, 0xC35F: colours of panel, menu and title, stays.
- Draws 0xD862, 0xD877: characters and their colours, stays.
- The ROM draws for 0xC36D, 0xD2CF, 0xD322, 0xD389, 0xFC31: texts, stays.
- Event first start: title, menu, then the first room; all after 0xD274.
- Event menu: figures none.
- Event room change: figures are wiped with the room (0xD274).
- Event lost life: no lives; the life bar shrinks, figures stay.
- Ways a figure ends: (1) drawn over by its next picture; (2) the window emptied (0xD274, all 19 callers by 0xD279); (3) the game's sweep of the objects (0xCD6C): at once; (4) the player taken off for a scene (0xBB40, 0xBC0C, 0xBCB9, 0x6E6A, 0x6EEC): at his erase, or at the next erase of another figure (h_alone); (5) no draw follows in the pass: at 0xAECB.
- Drawn over a figure: no text, no curtain, over the whole recording (under a figure only the thing he takes and the switch he presses change). The end text after the last scene is not reached.
- Event game over: figures stay while the window flashes (0xB046, all four causes), then are wiped with it, in its last yellow: 0xB046 (06 30 3E) is hooked to say that the shadow is old.
- Event second game: from the menu.
- Event pause: ENTER during play (0xB02D): the game stands until another key; figures stay, nothing is drawn.
- Event box: none.
- Event pick-up: figures stay (0xCE12).
- Event level end: none; one map.
- Event ending: rocket and helicopter scenes (0x7070, 0xBE50) run through 0xD0C1.
- Reads its own picture: yes at 0xCC2B, 0xCC4B (floor and walls), 0xCDB0 (switches), 0xB470 (arrows); no-trace trial: 30 of 80 forced rooms differ. The picture stays as it is.
- Not understood: none.
- Pace start: 40-60:ENTER
- Pace keys: Q,P
- Pace pass: 0xAE88
- Blitter evaluation: not used because the only block moved is sprite patterns of 128 bytes; CPU output at 28 MHz, a DMA send may be tried at B1 (docs/DDMA.md).
- Not covered: the five open calls (three text, two attribute, no figure).
- Unconvertible: the life bar and the switches stay as the original.
- Design asks: effects, see-through, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9964 (simulator; emulator 1.0022) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); f not judged: the notes say the game sets the colours of objects of the list 0x5B7D: 1 figure(s) change colour (one figure changes colour with its pose or place, 4 times, 2 colours: #FFFF00 at frame 166 (99, 119), #B6B6B6 at frame 171 (87, 120)); 1 figure(s) only crossed cells whose ink is their colour (first at frame 65 (41, 116)): one read from the cell would look the same; h not judged: the gaps of 3 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 361 (build frame 360) at (170, 76)); 4 moments, pace 1.00 (simulator; emulator 1.0022); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0022); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Verify: the recording plays on the original; at every hook the original and the build run from the same state and must end the same: registers with R, all memory (dead stack apart), and in the shadow the colours the original has on its screen in the window. The sprites on show must be the original's switched figures: place, colour, pattern bytes, the player in front. Never a sprite changed while the beam is on it. Each picture is also proved on the original's screen: its draw changes exactly these pixels, once for every shift met.
- The same over a free play with random keys through all 64 rooms.
- Erased figures, at every frame of the recording, drawn in or not: none stays longer than 2 frames.
- Keys beside the original in an emulator: pause taken and left with taps of 1, 2 and 3 frames at 24 moments (paused again at once 0, 2, 24 times; original 0, 1, 24); walk and jumps with taps of 2 to 25 frames right after a room change: 5 frames and more always taken in both, 2 frames missed now and then by either.
- Seen in an emulator beside the original: all rooms, a room change frame by frame (the figures dissolve with it, line by line), the helicopter's and the rocket's journeys, arrows, hand, colour room, pause, game over, second game.
- Time: the first 12 draws run at the game's own speed and are timed by the video line; the table's times, taken without contention, are scaled by that measure (128 without contention, 132 in one emulator).

## Verify (B2)
- Pace of the build against its own original: 0.997 in the simulator, 1.002 in the emulator (busy third 1.009, quiet third 1.002). Against the plain .nex it reads 3 % slower: that one runs on the Next's 48K ROM, whose calculator is quicker than Sinclair's (6,400 to 7,200 T against 8,200 T for the calls between taking a figure off and drawing it); the build brings Sinclair's ROM along.

- Whole recording on the final build: 102,678 frames, 381,425 plotter calls: no difference; 194 emptied windows with figures on show, 0 sprite lines shown after their clearing.
- Look moment 1: the first room in both; bird, discs, dish and player at the same places, a step on; solid, black edge, no square of colour round any
- Look moment 2: the same room; the yellow disc is on show, in the original it is just taken off (its flicker)
- Look moment 3: the empty window between two pages, black in both, no figure
- Look moment 4: the disc before the player: he is dark white and whole; in the original the disc's square colours half of him yellow
- Divergence check, English build against the English original: PASS, timing only.
- Memory scanned over the whole recording: the start-up tail 0x5CC0-0x5D0F is never read, written or run.
- The look check's item g (squares left behind) is the original's doing: round the first room's bird the build holds the room's own colour 0x07 at every frame looked at, the original the bird's 0x44.
- Editions: the file to process is the English one, the recording is of the Spanish one. 1,286 bytes of RAM differ and nothing moves: every hooked place and every expected byte of the sites table is the same in both. Different: texts (0xB788-0xB805, 0xBF74, 0xC386-0xC3B1, 0xD487-0xD4D1, 0xD5E6-0xD639), letters (0xC111-0xC12F, 0xC1D8-0xC1DF, 0xFC3B), single bytes 0xC756 and 0xD516, and variables and stack below 0x60A0. A comparison run needs each edition's own original.

## Lessons
- [local: this game's own check, the card has the toggled list already] worked: counting the toggled (graphic, x, y, size) list against the game's own object count at every pass proved the pairing of draws and erases before any hook: 3,638 passes, no entry left over.
- [local: the first look at A0 read the attribute painting as display only] failed: the attribute readers 0xCBDF-0xCC65 test the bright bit that the object painter sets, so dropping the paint would change deaths; found with `scan --range 0x5800-0x5AFF --writers`. Early sign: a second attribute map 0x5FD0 kept beside the screen's.

- [local: a survey cut at 15,000 frames] failed: "the one XOR plotter" was true only up to there; room 61 has a second one (arrows), and three more colour writers run later; found by comparing the drawing places of all 64 rooms and of the whole recording with the plan; cost none before the build

- [kb lesson.displaced-loop-entries] failed: two hooks lay over the target of a jump (0xFCC6 to 0xFCA6, 0xCE46 / 0xCE8A to 0xCEA1). The comparison site by site (41,000 frames equal) could not see it; in an emulator a player fell through a floor. `loopcheck hookspan` finds it before any run: do it right after the first build.
- [local: a forced room and a play with random keys, both versions from the same state at every site] worked: 64 rooms in minutes, no recording needed
- [local: sizes taken from the design] failed: height and width of the plotter's box were the wrong way round; the first sheet of pictures showed it

- [local: this game calls the ROM's calculator for every object] failed: the pace looked 3 to 6 % too slow against the plain .nex, and the waits were blamed; times taken at each step of one pass showed the game's own ROM calls. Measure against the .z80
- [local: a scale measured by the build itself] worked: 12 draws timed at the start give one factor for the machine's contention: pace 1.00 with and without it

- [local: this game's title plays its tune in stretches and reads the keys between them] failed: start keys held for 6 frames were missed by one build and taken by another; the original misses them too, at other frames. One press of 20 frames passes title and menu; a second one is the pause

- [local: the model shared the hooks' idea of an erased figure that waits for its draw] failed: the comparison at every hook was clean while the player's sprite stood 101 frames in the air. Count at every frame how long a figure stays that the original has taken off; prefer a rule (another figure is taken off: his draw is not coming) to a list of scenes

- [local: this game's own picture of every figure stands under its sprite] failed: figures taken off when their third of the window was empty stood up to a frame over a half or wholly black room (9 of 62 changes, found frame by frame by an independent tester). Worked: at the wipe's first instruction their colours to the screen, then the sprites off: the game wipes its own picture; the verifier follows the beam over every sprite line

## Friction
- reuse: [none: only the toolkit commands were used]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: throwaway replay counting scripts, not kept]

## Technique use
- [none: no card or probe changed a decision at stage 0]

## Lesson use
- [none: the survey's shared lessons were listed but none was relied on at stage 0]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: XOR overlay with an attribute shadow).
- 2026-12-23 stage B1 (hooks, engine, verifier; both versions frame by frame in an emulator).
- 2026-12-23 A1 corrected from the game's own file and the whole recording: arrows, three colour writers, picture list.
