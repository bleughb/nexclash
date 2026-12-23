# City Connection (48K, side-view car game, paint every road of the city)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2. One hook at the copy; build, engine and verifier are there. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 64812 (0xFD2C); IM 1, DI, I = 0x3F; SP 0xBFF8; border 5; single load.
- Start keys (tested in the simulator from the clean file): SPACE three times (menu highlight to KEYBOARD), ENTER, ENTER (first trail), 1 (one player).
- Controls: O left, P right, SPACE jumps, M throws oil (each pressed alone from a saved state on the road: SPACE lifts the car, M takes one from the OIL count; Z changed nothing); the menu's joystick choices are kept.
- Gameplay reached: yes, the whole of course 1 in the recording.
- Recording proof: 159/163 chunks of City Connection (1988)(Lemos, Manuel)(PT)(en).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes. The car, police cars, cats and pickups over scrolling city scenery (preview frames).
- GATE: CHECK (1 CALL site not reached). Clash: clear (18.4% of frames).
- Open call 31549 -> 33024 (0x7B3D -> 0x8100): none. the survey reads screen copier from a code signature (read the code), 13728000 pixel / 0 attribute bytes; machine search: 722083 frames explored from 5 start(s); nearest code run: 126 bytes away at 31423 (0x7ABF); prompts answered: 168. Disposition: entry: 0x7B3D is CALL 0x8100, whose one body is hooked at 0x8152 and 0x81D0 for every caller; its return address (0x7B40, the GAME OVER page) names a page with no figure, so the hook takes the sprites off; reached by random keys in both trails, 8 times
- Machine-played calls: 0 (a person's recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x8100 copies the back buffer (0x8000-0x81FF area) to the screen, 99% of pixel bytes; 0x86FD copies attributes; 0x7C99 draws a whole view once; 0x8D07 and 0x96D7 and the interrupt handler compose into 0x8000-0x813F. 96 instruction bytes written during play (44 opcode): check patch sites. LD A,R used as a random number at 0x9636, 0x9D25, 0xA1A3, 0xA40B, 0xA7CD: keep R. Printer buffer 0x5B00-0x5BFF is read before written: keep_printer_buffer. Pace: frame wait; 15730 interrupts in 18799 frames. 48K, no paging.
- observed: kb code match for the attribute copier 0x86FD (army_moves and other games' screen copiers, similarity 1.00): read games/army_moves.md before design.
- inferred: figures are drawn into the back buffer before the copy, so sprites need the composing routines, not the copier.
- settled at A1: plotter, callers, copy (Patch plan). unknown: which of Z and M jumps.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, clear: every figure is a solid body of ink with a ring and small details of paper, so it wears the ink of each cell it stands on (black, yellow, red, blue, white). BASIC: no. Edition: 48K, one. In play: yes. Relative: only the attribute copier 0x86FD is the Army Moves family's.
- Structure (read at A1): one pass is 0x7DC5-0x7E32, a list of calls: old figures taken out of the buffer, moves and hits, scenery scrolled (0x8103), figures drawn, roads drawn over them (0x8121), copy (0x8100: HALT, a wait of 463 turns at 0x8152, 24 rows with the stack pointer, colours by 0x86FD): 523.9 lines from the head of the wait to the end of the copy, memory waits included (CMIOSimulator and JNext agree). 4 to 7 frames a pass. The buffer is a whole screen in the Spectrum's own order: pixels 0xE300-0xFAFF, colours 0xFB00-0xFDFF; the window is columns 3-28, rows 3-23.
- Figures: one plotter with parameters at 0x8A30 (x), 0x8A31 (y), 0x8A32 (width in bytes), 0x8A33 (height), 0x8A37 (picture); pictures are stored line by line, unshifted. Before a figure is drawn its background is saved (car 0x9004 to 0x8970, others to 0xA46C, 0xFE00, 0xA9A0, 0x92B0); then the mask is stamped (0x8A39: AND, width x height), then the picture two lines lower in height and one line down (0x8A4E: OR). At the next pass the background is stored back (0x8A47).
- Routine 0x8A60: figure plotter. Evidence: 0x8AE3 LD (HL),A
- Routine 0x8B49: figure plotter. Evidence: 0x8BA1 LD (HL),A
- Routine 0x958D: figure plotter. Evidence: 0x95C0 LD (HL),A
- Routine 0x868D: back buffer writer. Evidence: 0x86B4 LDI
- Routine 0x8130: screen copier. Evidence: 0x8193 PUSH HL
- Routine 0x86FD: attribute writer. Evidence: 0x86FD LDI
- Who draws what (return address of the mask call): 0x8C6C the player's car (20 pictures 0x6D0C-0x7341, masks 0x631 further on), 0xA271 the vans (8 pictures 0x5B03-0x5C3E in four pairs, masks 0x5C68-0x5DA3), 0xA05A the cat (0xA08C, 0xA0D4; masks 0xA066, 0xA0AE), 0x9E32 the balloon (0x9B97), 0x9B51 the thrown oil (0x9B83), 0x9ED9 the spike that grows out of the road (0x9BE1, 1 to 11 lines), 0xBA3B the 16 pieces of the car when a life is lost, 0xB165 letters and digits in the window. The two oil cans on the road are cells drawn by 0x958D with a colour each (0x95F2: red).
- Chosen: patch.pixel-ownership (the sprite owns every pixel of the figure's body and lies on it; the ULA keeps the game's own drawing); patch.display-atomic-switch (hook.updates_visible_image true: 0x8193 PUSH HL writes the shown screen; sprites and copy change in one gap below the picture); patch.pace-limiter (the original's 523.9 lines waited out); patch.restore-speed; patch.preserve-r (0x9636, 0x9D25, 0x9F48, 0xA1A3, 0xB9CD, 0xB9DB, 0xB9F0, 0x7E7C LD A,R: places and choices). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (AND mask and OR, no XOR figure on the screen: 0x8BA0 OR (HL)); patch.scratch-redirect (the hits read the figures in the buffer: 0xA944 LD A,(DE)); patch.attribute-shadow (the plotter writes no colour); optimise.pattern-cache (110 patterns are fixed or loaded at rest, 18 slots are left for cut ones).
- Design (changed at B1): one hook, at the copy. The figures stay in the buffer AND on the ULA as the game draws them: their shape is right there, only the ink is the cell's; a sprite that covers the whole body lies on each. The hook reads the figures from the game's own records, not from the plotter: at 16,000 copies in both trails, with lost lives, that list and the plotter's calls were the same. Only the two cans, whole cells with a colour of their own, give their cells the covered colour back for the time of the copy.
- Which figures: by the return address of the copy: 0x7E32 play: car, balloon, vans, oil, spikes, cat, cans; 0x7D7C, 0x7D85 READY and 0xB642 warp ride: the car, none while its window is black; 0xB93F lost life: vans, oil, spikes, cat, 16 pieces; 0x79E0, 0x7B10 bonus page: the can; 0x7AD7: the can and the balloons so far, one every 12 pixels from x 100; every other page: none. Records: car 0x8006, 0x8007, 0x8A35; balloon 0x9A23; vans 0xA01A; oil 0x9A15, 0x9A1C; spikes 0x9A28, 0x9A2E (as many lines as their sixth byte less one); cat 0xA00F; cans 0x932A, 0x9334; pieces 0x6C00.
- Roads in front: 0x868D stores the road strips (lines 64-71, 104-111, 144-151, 184-191) over the figures, where the strip has a cell (0x6964 on, bit 7). Those cells are cut out of a figure's pattern when it touches a strip.
- Copy and beam: the hook takes over at 0x8152 (0B 78 B1, right after the HALT). The interrupt's sound makes that line -59 to +5, 13 % of the passes later than -40; so the hook first waits for line 192. Then, all below the picture: the sprites are made and the cut patterns loaded, and from line 248 on, the frame's end, sprites shown, can cells freed of their colour, the game's own copy at 28 MHz (69 lines in JNext), which ends before line 24 of the next frame. The original's copy is slower than the beam and shows its picture whole from that same frame on. At 0x81D0 (2A 2E 81) the cans' colour goes back and the hook waits until the original would be there.
- Pace: nothing in the pass changes but the copy, whose time is waited out in full; no other instruction is touched. Expected 1.00.
- Interrupts: off from the game's DI (0x814C) to its EI (0x81DC), the hook lies inside; the handler at 0xBFBF (tune, engine) never runs at 28 MHz.
- Pictures: 94 fixed patterns loaded at the start (car 20 pictures, vans 8, cat 2, balloon, oil, spike, can, debris; `make_tables`), 16 for the pieces of the car's present picture, loaded in the waiting time when the picture changes, 18 for patterns cut by a road.
- Sprites 16 x 16, 4 bits, clip window x 24-231, y 24-183 (row 23 is the lowest road, always whole, in front of every figure).
- Hook memory: nothing in the game's RAM: stubs in free ROM bytes (0x3920), page 21 at slot 0 and the pattern banks 13-16 at slot 1 while the hook runs. Start-up tail 0xBFB3-0xBFE7 (stack, interrupt entry): its bytes matter nowhere in the recording. Printer buffer 0x5B00 holds the vans' pictures: kept.
- Nearest finished game: Bounder (records noted, padded copy); here nothing is noted and the figures stay on the ULA.
- Default 1: met: car, vans, cat, balloon, oil, spikes, cans and the car's pieces are sprites, solid; letters stay.
- Default 2: met: street, roads, panel, letters stay on the ULA.
- Default 3: met: the order the game draws in: car first, then balloon, vans, oil, spikes, cat, cans; roads in front of all.
- Default 4: met: one fixed colour per figure kind from a table in the build (`KINDS`): car dark white, vans and spikes bright red, cat bright white, balloon and oil bright yellow, cans red; details and outline black. All are on show in the first city (the A1 list had bright magenta, shown nowhere, and dark yellow and magenta, shown only in later cities; bright yellow vans were hard to see on Egypt's yellow walls). No screen cell is read. Provisional.
- Default 5: met: figures stay as long as the original shows them: the sprites are made anew at every copy from what stands in the buffer it copies: under "PLAYER READY", on the bonus page, while the lost car's pieces fly.
- Hide: none: the original never removes its figures but by copying a buffer without them: the sprites change with that copy (0x8152, measured on the recording: +1 frame, the frame the copy is first seen in); no other instruction takes one off, and the menu's own pages (0xFA54, 0xFA78) come after a copy of an empty page.
- See-through effect: no: mask and picture (0x8AE2 AND (HL), then OR (HL)); the body is ink, only its colour is the street's
- Player colour: dark white
- Player figure: frame 2349, 115,88-139,103: the car that faces the way O and P steer and drives along the roads
- Figure outline: mask: the game's mask blanks a ring round the body; its pixels above, below, left and right of the body are the outline, 1 pixel, black, one colour for all. NXC option `No figure outlines`, off
- Figure mask: car frame 0 10,4-17,9 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 3 14,4-21,9 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 6 9,9-12,15 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 7 10,9-12,14 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 8 19,9-21,14 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 9 19,9-22,15 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 10 15,2-21,4 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 11 18,3-22,5 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 12 9,3-13,5 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 13 10,2-16,4 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 19 10,11-12,13 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 19 16,4-20,8 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: car frame 19 19,11-21,14 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 0 7,9-15,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 0 19,8-21,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 1 7,9-15,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 1 19,8-21,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 2 2,8-4,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 2 8,9-16,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 3 2,8-4,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 3 8,9-16,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 4 2,9-8,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 4 13,9-17,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 5 6,9-10,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 5 15,9-21,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 6 6,9-10,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure mask: van frame 7 13,9-17,11 body: a window or a light; the game's mask blanks every pixel of it
- Figure colours: by type: each kind has its own pictures
- Items: the cans are sprites; for the copy their cells (0x95F2 paints them red, on dark paper cyan) get the colour of the cell under them back, so no can leaves a square on the ULA
- Attribute squares: none left
- Paint names from the start: RECOLOUR (car, van, cat, balloon, oil, spike, can), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; streets are built from cells at 0x5F00 by 0x82AC-0x851B).
- Controls: O left, P right, SPACE jumps, M throws oil (each pressed alone from a saved state on the road: SPACE lifts the car, M takes one from the OIL count; Z changed nothing); the menu's joystick choices are kept.
- Rooms: a city is (0x802F) AND 3 (table 0xE2E0), and the menu offers two trails with other city data: London, Holland, India, China and Paris, Japan, Egypt, Sydney. The recording plays the first; the second was started by keys (`410-420:SPACE; 470-480:ENTER` in place of `450-460:ENTER`) and its four cities forced (at 0x7DC5 set 0x802F, go on at 0x7D06): the same pictures of car, vans, cat and balloon, no new drawing place. The 16 road plans at 0xBDC0 change only where the roads have gaps.
- Clean scenery: not: the figures stay on the ULA under their sprites; an exchange during the copy (the A1 design) would make it possible
- Smooth redesign: scrolls 8 pixels a pass at full speed, 4 to 7 frames a pass, both ways; the street is moved in the buffer by unrolled loops (0x88C3, 0x873E, 0x8793) and a new column drawn (0x83E7, 0x8468, 0x84DF) from cells at 0x5F00; far and near rows move at different speeds. The hook waits about 390 of the copy's 524 lines doing nothing: time for views between two passes; for them the street must be shown without its figures (as designed at A1: exchange them during the copy).
- Blitter evaluation: CPU: at most 36 cut patterns' bytes (18 x 128) and one set of pieces (2,048 bytes) a pass, below the crossover; the copy is the game's own at 28 MHz and lies in time the original waits anyway
- Draws 0x8193-0x81B4, 0x86FD-0x873B: the copy, stays (0x870B also fills the bottom road).
- Draws 0x7CAF-0x7CB1, 0x7CC6-0x7CC9, 0xFA36, 0xFA7E: menu pages, stays.
- Draws 0x8AE3, 0x8BA1: figures: sprite; letters: stays; background put back: erases.
- Draws 0x95C0, 0x95F2: cans, sprite.
- Draws 0x961F-0x962F: background under the cans, erases.
- Draws 0x86B4, 0x86D6: roads over the figures, stays, cuts them.
- Draws 0x8629, 0x8685: street put back under the roads, erases.
- Draws 0x88C4-0x896B, 0x8458, 0x84A4, 0x851B: the street scrolled, new column, stays.
- Draws 0x93E8, 0x943B-0x946D, 0x94A5, 0x9762-0x9764, 0x9805: street cells, road colours, panel, stays.
- Draws 0xAC87, 0xACB4, 0xAD01-0xAD72, 0xB49C-0xB4A1, 0xB4BE, 0xB4EF-0xB4F0, 0xB671, 0xB6D4-0xB6DF, 0x7986: the warp page and its black window (only behind a turned decision), stays.
- Draws 0xB03A-0xB04B, 0xB0E9: letters in the window, stays.
- Draws 0x5F16, 0xFA05, 0x7C54-0x7C62, 0xF8A3-0xF8AF, 0xF9E9-0xF9FA, 0xFA4C, 0xFCD3-0xFCD5, 0xFCF3-0xFCFC: start-up and menu code moved or run in what is later the buffer, stays.
- Event first start: menu pages, street drawn, "PLAYER NO.1 READY?" with the car waiting; figures shown.
- Event menu: figures none.
- Event room change: "NOW, YOU HAVE DRIVEN ALL THE HIGHWAY !!": figures stay while the bonus counts; go at 0x7D13.
- Event lost life: the car's 16 pieces fly for 60 passes (0xB803), sprites; then a new street. Reached by random keys, not in the recording.
- Event game over: page by 0xB006 after 0x7C4A (buffer cleared), figures none; behind the last life.
- Event second game: 0x7D06, as the first start.
- Event pause: not found.
- Event box: none.
- Event pick-up: a can goes from its list (0x95FF), its cell with it.
- Event level end: as room change.
- Event ending: none seen; the cities come round again.
- Reads its own picture: yes: 0xA944 (car on van, in the buffer), 0x903B, 0xA116, 0x9C0C, 0xBA1D, 0x95DD (backgrounds saved with other figures in them); no-trace trial: 436 of 18,798 recorded frames differ outside the saves. The figures stay in the buffer, so every read is the original's.
- Not understood: none. Not reached in real play: the warp (0xB400). Forced once in each trail (0x8009 bit 5 set at 0x7DFE), in the simulator and in OverSpec beside the original: equal copy by copy. Its colours fade by an AND mask (0xB780) until the window is black for one copy, 6 frames: no car is shown then (`h_list`), as in the original.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 20-60:SPACE; 150-160:SPACE; 200-210:SPACE; 250-260:SPACE; 350-360:ENTER; 450-460:ENTER; 550-560:1
- Pace keys: P, SPACE, O
- Pace pass: 0x814D
- Pace third: quiet 0.8373: drift: updates 0 to 260 take the same frames in both runs (within 4 in 1,020); from update 261 on two different games: the original loses its car at update 340 and counts READY (3 frames an update) while the build still drives (6 to 8), the build loses its own at update 401; READY takes 64 frames in 20 updates in both
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look moment 1: London, the car in a jump: the same picture in both, dark white with its windows and wheels in black and a thin black edge; two red cans without the square round them. One can stands on another road than in the original: the game drops them by R, which a line of time changes
- Look moment 2: the car is lost: red van and white cat stand where the original has them black, the van in the next of its two pictures; the small white stones of the car are at other places (chosen by R), each whole, none left behind
- Look moment 3: PLAYER NO.1 READY: the car waits on the road above the text, at the same place, text and street untouched
- Look moment 4: the car jumps over a red van; the cat under the bridge a few pixels further on; streets, roads and panel the same in both
- Speed revisit: 2026-12-23, pace 0.9947 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: frame 1161 (build frame 1162): the notes call a gap of car body, the build leaves one of that size and place open (at (205, 96)); the outline of 1 of 8 figure(s), never read at any moment (first frame 861 (build frame 857) at (119, 49)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 891, (116, 46): look there); h not judged: the gaps of 5 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 1161 (build frame 1162) at (125, 53)); 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (by hand, not B3's stamp): 18,798 frames, 2,750 copies, 9,667 figures: registers with R, all memory, screen, sprites (1,655,687 pixels against the plotter's own calls) and the original's picture (968,217 pixels of ink): nothing differs.
- Free play with random keys (SPACE, the jump, among them) in all eight cities of both trails, with lost lives, READY and bonus pages (2,640 copies): nothing differs.
- Visible colour: method: the attribute byte of every cell under a sprite pixel and of every can after each copy, against the game's own record of the cell; 44,352 cells checked, 0 hold a figure colour; the original had 4,007 (the cans).
- Pace: a copy with its wait: original 117,400 T with memory waits, build within 547 T of it at 688 copies.

## Lessons
- [local: keys found by pressing each key from a saved state] worked: comparing each key against an idle run from the same saved state showed which keys the play reads (O, P, Z, M).
- [local: a buffer the game also uses to test for touching figures] worked: figures cannot stay out of it; exchanging their cells with clean ones only for the copy keeps every other read as it was; found by the no-trace trial (436 frames differ) before any hook was planned
- [local: return addresses at one plotter] worked: one log at the plotter's common body over the whole recording told all eight kinds of figure apart by who called

- [local: the picture sheet read with ink and mask the right way round] failed: the design called the figures black lines filled with the cell's paper; they are solid ink with details of paper. The mask was drawn in light blue where it KEEPS the scenery. Cost: the whole exchange of cells was planned for nothing; warning sign: the lost car's pieces are plainly solid. Draw ink, blanked and kept pixels as three marks before a figure is described
- [local: the time of a copy taken from a simulator that knows memory waits] failed: the plan had about 350 lines for the copy and the start at line -63; it is 450 (474 with memory waits) and the start swings by 64 lines with the interrupt's sound. CMIOSimulator, JNext and OverSpec agree within half a line; measure the start line over many passes, not one
- [local: the figures read from the game's records instead of its plotter] worked: list and plotter calls were equal at 16,000 copies, so no hook touches the pass, R or the free RAM; the return address of the one copier tells which records count
- [local: a use of lesson.back-buffer-copy-and-sprite-commit-timing, whose evidence list is full] worked: wait for line 192, then sprites and copy together
- [local: random keys without the jump key] failed: the design's random play held O, P, Z and M; the jump is SPACE, so no run ever jumped. Press every key alone from a state in play and look at the player's own place, not at any changed byte
- [local: a hook at the head of a counting loop] failed: the site is reached at every turn of the wait in the original, 463 times a copy; the replay compared the copy 463 times until it asked for the loop's first count

- [kb lesson.fades-need-sprites-off] worked: one bit set at the test for it played the whole warp beside the original, and showed a white car on a window faded to black. Look for every fade

## Friction
- reuse: [none: toolkit survey and machine player used as they are]
- retries: [none: no counted attempt lost in this stage]
- environment: [none: no network or harness workaround needed]
- hand-rolled: [none: key meanings found by a short scratch script around nexclash.machine]
- scratch: [none: scratch key-press scripts dropped, not needed again]

## Technique use
- patch.pixel-ownership: used: the sprite owns every pixel of the body, the ULA keeps the game's drawing
- patch.pace-limiter: used: one window round the copy, each timed by itself
- patch.display-atomic-switch: used: sprites and copy in the gap below the picture
- patch.restore-speed: used
- patch.preserve-r: used, at both hooks

## Lesson use
- lesson.back-buffer-copy-and-sprite-commit-timing: used

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures exchanged for clean cells during the copy, shown as sprites; copy at 28 MHz above the window).
- 2026-12-23 stage B1 (one hook at the copy; design changed: figures stay on the ULA under their sprites).
- 2026-12-23 after B2: the warp forced; the car stood white on its black window for 6 frames: fixed.
