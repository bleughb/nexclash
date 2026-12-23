# City Connection (48K, side-view car game, paint every road of the city)

## Next session
Stage: A0 (survey and suitability) done; A1 (the design) is open. Inputs: City Connection (1988)(Lemos, Manuel)(PT)(en).z80 sha256 71362e46cc5e; a person's recording of course 1 (18798 frames, London to China, proved 159 of 163 chunks). Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 64812 (0xFD2C); IM 1, DI, I = 0x3F; SP 0xBFF8; border 5; single load.
- Start keys (tested in the simulator from the clean file): SPACE three times (menu highlight to KEYBOARD), ENTER, ENTER (first trail), 1 (one player).
- Controls: O left, P right, Z and M have an effect in play (jump and throw oil expected; function of each not proven). Read by pressing keys in the simulator, not from the recording.
- Gameplay reached: yes, the whole of course 1 in the recording.
- Recording proof: 159/163 chunks of City Connection (1988)(Lemos, Manuel)(PT)(en).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes. The car, police cars, cats and pickups over scrolling city scenery (preview frames).
- GATE: CHECK (1 CALL site not reached). Clash: clear (18.4% of frames).
- Open call 31549 -> 33024 (0x7B3D -> 0x8100): none. the survey reads screen copier from a code signature (read the code), 13728000 pixel / 0 attribute bytes; machine search: 722083 frames explored from 5 start(s); nearest code run: 126 bytes away at 31423 (0x7ABF); prompts answered: 168. Disposition: not yet (stage B1)
- Machine-played calls: 0 (a person's recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x8100 copies the back buffer (0x8000-0x81FF area) to the screen, 99% of pixel bytes; 0x86FD copies attributes; 0x7C99 draws a whole view once; 0x8D07 and 0x96D7 and the interrupt handler compose into 0x8000-0x813F. 96 instruction bytes written during play (44 opcode): check patch sites. LD A,R used as a random number at 0x9636, 0x9D25, 0xA1A3, 0xA40B, 0xA7CD: keep R. Printer buffer 0x5B00-0x5BFF is read before written: keep_printer_buffer. Pace: frame wait; 15730 interrupts in 18799 frames. 48K, no paging.
- observed: kb code match for the attribute copier 0x86FD (army_moves and other games' screen copiers, similarity 1.00): read games/army_moves.md before design.
- inferred: figures are drawn into the back buffer before the copy, so sprites need the composing routines, not the copier.
- settled at A1: plotter, callers, copy (Patch plan). unknown: which of Z and M jumps.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, clear: every figure is black lines whose body takes the paper of the cells behind it (cyan, yellow, red, green, blue). BASIC: no. Edition: 48K, one. In play: yes. Relative: only the attribute copier 0x86FD is the Army Moves family's.
- Structure (read at A1): one pass is 0x7DC5-0x7E32, a list of calls: old figures taken out of the buffer, moves and hits, scenery scrolled (0x8103), figures drawn, roads drawn over them (0x8121), copy (0x8100: HALT, a wait of 463 turns at 0x8152, 24 rows with the stack pointer, colours by 0x86FD). 6 or 7 frames a pass. The buffer is a whole screen in the Spectrum's own order: pixels 0xE300-0xFAFF, colours 0xFB00-0xFDFF; the window is columns 3-28, rows 3-23.
- Figures: one plotter with parameters at 0x8A30 (x), 0x8A31 (y), 0x8A32 (width in bytes), 0x8A33 (height), 0x8A37 (picture); pictures are stored line by line, unshifted. Before a figure is drawn its background is saved (car 0x9004 to 0x8970, others to 0xA46C, 0xFE00, 0xA9A0, 0x92B0); then the mask is stamped (0x8A39: AND, width x height), then the picture two lines lower in height and one line down (0x8A4E: OR). At the next pass the background is stored back (0x8A47).
- Routine 0x8A60: figure plotter. Evidence: 0x8AE3 LD (HL),A
- Routine 0x8B49: figure plotter. Evidence: 0x8BA1 LD (HL),A
- Routine 0x958D: figure plotter. Evidence: 0x95C0 LD (HL),A
- Routine 0x868D: back buffer writer. Evidence: 0x86B4 LDI
- Routine 0x8130: screen copier. Evidence: 0x8193 PUSH HL
- Routine 0x86FD: attribute writer. Evidence: 0x86FD LDI
- Who draws what (return address of the mask call): 0x8C6C the player's car (20 pictures 0x6D0C-0x7341, masks 0x631 further on), 0xA271 the vans (8 pictures 0x5B03-0x5C3E in four pairs, masks 0x5C68-0x5DA3), 0xA05A the cat (0xA08C, 0xA0D4; masks 0xA066, 0xA0AE), 0x9E32 the balloon (0x9B97), 0x9B51 the thrown oil (0x9B83), 0x9ED9 the spike that grows out of the road (0x9BE1, 1 to 11 lines), 0xBA3B the 16 pieces of the car when a life is lost, 0xB165 letters and digits in the window. The two oil cans on the road are cells drawn by 0x958D with a colour each (0x95F2: red).
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x8193 PUSH HL writes the shown screen; the sprites change with the copy); patch.restore-speed (copy and hooks at 28 MHz, the caller's speed given back); patch.preserve-r (0x9636, 0x9D25, 0x9F48, 0xA1A3, 0xB9CD, 0xB9DB, 0xB9F0, 0x7E7C LD A,R: places and choices). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (AND mask and OR, no XOR figure on the screen: 0x8BA0 OR (HL)); patch.scratch-redirect (the hits read the figures in the buffer: 0xA944 LD A,(DE)); patch.attribute-shadow (the plotter writes no colour); optimise.pattern-cache (under 128 patterns are on show at any time, see Pictures).
- Design: the buffer keeps the figures exactly as the original has them, because the game reads them there (0xA944 lays car on van in the buffer and looks for touching pixels; other readers save backgrounds). Only for the moment of the copy they are taken out: the hook at the copy exchanges each figure's cells with the clean cells it kept when the figure was drawn, last drawn first, lets the copy run, and exchanges them back in the other order. So all memory is the original's at every other moment, and the ULA shows the clean street.
- Notes: at 0x8A39 (0E FF 3E A6; every mask call, not for return address 0xB165) the hook keeps the clean cells under the box (width + 1 columns when x is not a multiple of 8) and notes x, y, width, height, mask; the picture comes from the next arrival at 0x8A60 (0E 00 3E B6). At 0x95B9 (01 CC 99, after the tests for being in the window; HL = the cell in the buffer) the two cans: cell and its colour. A note ends when the game stores the background back: the calls of 0x8A47 (0E 00 3E 00) by return address 0x8D06 car, 0xA2BE vans, 0xA155 cat, 0x9E61 balloon, 0x9C5A oil, 0x9EAA spike; 0x95F4 the cans; all at 0x7D13 (a new street is drawn). Text pages copy the buffer again without a new pass: what still stands in the buffer is still shown.
- Roads in front: 0x868D stores the road strips (lines 64-71, 104-111, 144-151, 184-191) over the figures, where the strip has a cell (0x6964 on, bit 7). Those cells are cut out of a figure's pattern when it touches a strip.
- Copy and beam: the original's copy starts at screen line -9 and takes about 350 lines, slower than the beam, so its picture is whole one frame later. The hook takes over at 0x8152 (0B 78 B1, right after the HALT, line -63): exchange, the game's own copy loop at 28 MHz (about 44 lines, done above the window, which starts at line 24), sprites, exchange back, then the wait up to the time the original would have left 0x81D0 (2A 2E 81).
- Pace: nothing in the pass changes but the copy, whose time is waited out in full; notes cost about 3,000 bytes kept a pass (under 2 % at 28 MHz, taken from the same wait). Expected 1.00.
- Interrupts: the copy runs with DI in the original (0x814C); the handler at 0xBFBF plays the engine and the tune from 0xFA1A / 0xBB46: 3.5 MHz inside it.
- Pictures: car 20 x (2 x 2) = 80 patterns, vans 8 x 2 = 16, cat 4, balloon 1, oil 1, spike 1, can 1: 104 fixed, loaded at the start; 16 slots left for figures cut by a road and for the 16 pieces (8 x 8, made from the bytes when drawn). At most 17 figures in a pass seen (16 pieces and one).
- Sprites 16 x 16, 4 bits, clip window x 24-231, y 24-191.
- Hook memory: RAM is full but for 0x5DF0-0x5ECD (222 zero bytes, untouched in the whole recording and the same in both trails) and 0xBF01-0xBF7D: entry stubs there; NOT 0xE263-0xE2DF, blank in the first trail only; hook page, kept cells and patterns in Next pages at slot 0 while a hook runs with interrupts off. ROM code never runs; 152 of its bytes are read. Printer buffer 0x5B00 holds the vans' pictures: start-up tail 0x5DF0.
- Nearest finished game: Bounder (notes, clean picture for the copy); here the figures go back in after the copy.
- Default 1: car, vans, cat, balloon, oil, spike, cans and the car's pieces are sprites, solid, from every caller but the letters'.
- Default 2: street, roads, panel, letters stay on the ULA.
- Default 3: the order of drawing (cat 0x9306 first, car last but one, vans last); roads in front of all.
- Default 4: one fixed colour per figure type from a table by return address: car dark white, vans yellow, cat bright magenta, balloon magenta, oil bright yellow, spike bright red, cans red; all lines black. All are colours the game shows. Provisional.
- Default 5: figures stay as long as they stand in the buffer the game copies: under "PLAYER READY", under "NOW, YOU HAVE DRIVEN ALL THE HIGHWAY", while the bonus counts.
- Hide 0x7D13: the original keeps its figures +1 frames (recording): a new street, first shown by the copy that follows
- Hide 0xF916: not reached with a figure on show: the menu pages write the screen themselves (0xFA54, 0xFA78); sprites off there
- See-through effect: no: mask and picture (0x8AE2 AND (HL), then OR (HL)); only the body's colour is the street's
- Player colour: dark white
- Player figure: frame 2349, 115,88-139,103: the car that faces the way O and P steer and drives along the roads
- Figure outline: mask: the game's mask leaves a black-free ring round the lines; the black lines are the figure's own edge, so the ring gets the outline: 1 pixel, up / down / left / right, black, one colour for all. NXC option `No figure outlines`, off
- Figure colours: by type: each kind has its own pictures
- Items: the cans are sprites; their red cells (0x95F2) are in the kept cells and leave the ULA with them
- Attribute squares: none left
- Paint names from the start: RECOLOUR (car, van, cat, balloon, oil, spike, can), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; streets are built from cells at 0x5F00 by 0x82AC-0x851B).
- Controls: O left, P right, Z and M (one jumps, one throws oil: not told apart); the menu's joystick choices are kept.
- Rooms: a city is (0x802F) AND 3 (table 0xE2E0), and the menu offers two trails with other city data: London, Holland, India, China and Paris, Japan, Egypt, Sydney. The recording plays the first; the second was started by keys (`410-420:SPACE; 470-480:ENTER` in place of `450-460:ENTER`) and its four cities forced (at 0x7DC5 set 0x802F, go on at 0x7D06): the same pictures of car, vans, cat and balloon, no new drawing place. The 16 road plans at 0xBDC0 change only where the roads have gaps.
- Smooth redesign: scrolls 8 pixels a pass at full speed, 6 or 7 frames a pass, both ways; the street is moved in the buffer by unrolled loops (0x88C3, 0x873E, 0x8793) and a new column drawn (0x83E7, 0x8468, 0x84DF) from cells at 0x5F00; far and near rows move at different speeds. Since the ULA is clean at every copy, views between two passes look possible; a ring would be the third step.
- Blitter evaluation: not used because patterns are fixed but for cut ones (a few of 128 bytes a pass); the copy at 28 MHz fits above the window.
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
- Reads its own picture: yes: 0xA944 (car on van, in the buffer), 0x903B, 0xA116, 0x9C0C, 0xBA1D, 0x95DD (backgrounds saved with other figures in them); no-trace trial: 436 of 18,798 recorded frames differ outside the saves. So the figures stay in the buffer and only the copy is clean.
- Not understood: none. Not reached: which of Z and M jumps; the warp page in real play.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 20-60:SPACE; 150-160:SPACE; 200-210:SPACE; 250-260:SPACE; 350-360:ENTER; 450-460:ENTER; 550-560:1
- Pace keys: P
- Pace pass: 0x8158
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: keys found by pressing each key from a saved state] worked: comparing each key against an idle run from the same saved state showed which keys the play reads (O, P, Z, M).
- [local: a buffer the game also uses to test for touching figures] worked: figures cannot stay out of it; exchanging their cells with clean ones only for the copy keeps every other read as it was; found by the no-trace trial (436 frames differ) before any hook was planned
- [local: return addresses at one plotter] worked: one log at the plotter's common body over the whole recording told all eight kinds of figure apart by who called

## Friction
- reuse: [none: toolkit survey and machine player used as they are]
- retries: [none: no counted attempt lost in this stage]
- environment: [none: no network or harness workaround needed]
- hand-rolled: [none: key meanings found by a short scratch script around nexclash.machine]
- scratch: [none: scratch key-press scripts dropped, not needed again]

## Technique use
- [none: stage 0 used no technique card or probe]

## Lesson use
- [none: no shared lesson card was read beyond the stage page's list]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures exchanged for clean cells during the copy, shown as sprites; copy at 28 MHz above the window).
