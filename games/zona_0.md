# Zona 0 (128K, isometric arena with walls behind the cars, Topo Soft 1991; pictures made at start-up)

Techniques: none (no card applied: the field stays the game's own, sprites stand where its figure drawer would have drawn).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. The whole recording replayed identical; JNext and OverSpec looked at, menu and play.

## Snapshot and start (0b)
- 128K, port 0x7FFD = 0x10 (bank 0, ROM 1), PC 0x6060, IM 2 with I = 0xFD (257 bytes 0x60 at 0xFD00: JP at 0x6060 to the handler 0x93F0), SP 0x5FFB, border 0. The byte 0x6001 is 1: the 128K game.
- Banks: 7, 3 and 4 hold the map packs of zones 0-4, 5-9 and 10-14 (swapped to 0xAA42 by 0x5D5C), bank 1 the music (0xC000, 0xC04B). In the sprite build bank 6 holds the pack of bank 7 (Trails: memory).
- Start file: the state a person's recording begins with (the loaded game at 0x6060). From the tape: `python -m nexclash.tape2snap TAPE --machine 128` stops at the title program, which waits for a key; its keys SPACE and 0, then the loader's own blocks give a start this engine accepts and builds (same code, the picture table not yet filled in: the engine works the addresses out as the game does, 0xCE18).
- The recording: frames 1-6092 of 128K play; behind that it loses its way.
- Start keys: SPACE at the title and at each text; the game plays with Q, A, O, P, SPACE.
- Both builds carry Sinclair's 48K ROM as their alternate ROM: the random numbers (0x9963) read ROM 0x0000-0x00FF, the copy's delay (0x9A8B) 0x0000-0x015F. The hooks lie in its free bytes from 0x386E.
- Free memory used: 0xE97C-0xE9BD (behind the largest map, before the buffer), start-up tail 0x600F-0x605F.

## Suitability and coverage (stage 0)
- Moving figures: yes: the car, up to 5 enemies, up to 6 blasts, the exit's orb: 13 at once. The field has one attribute (0x07): no clash, but figures and floor are the same white lines.
- Recording: a person's, 6,092 frames, zones 0-3; the other zones and the map changes: by keys in the simulator (below).
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Chosen: none: own design (the figure drawer left out, its figures noted and shown as sprites in the middle of the game's own copy). Rejected: sprites at the interrupt before the copy: the copy ends in the next frame, so figures would be a frame before the ground.
- Routine 0x9443: figure plotter. Evidence: 0x9499 LD (DE),A
- Routine 0x9A5F: screen copier. Evidence: 0x9A71 LDIR
- Routine 0x9753: attribute writer. Evidence: 0x9760 LDIR
- Routine 0x9715: attribute writer. Evidence: 0x972B LDIR
- Routine 0x7EA1: pixel plotter. Evidence: 0x7EB9 LD (HL),A
- Open call 0x794F -> 0x9753: the attribute clear. Disposition: entry: `0x794F CALL 0x9753`: hooked at 0x9755, sprites off
- Open call 0x797B -> 0x9753: the attribute clear. Disposition: entry: `0x797B CALL 0x9753`: hooked at 0x9755, sprites off
- Open call 0x7F21 -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x7F4B -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x801F -> 0x9753: the attribute clear. Disposition: entry: `0x801F CALL 0x9753`: hooked at 0x9755, sprites off
- Open call 0x83CD -> 0x7EA1: the small map's dots. Disposition: fallback: the small map in the panel; stays the game's
- Open call 0x85C4 -> 0x9753: the attribute clear. Disposition: entry: `0x85C4 CALL 0x9753`: hooked at 0x9755, sprites off
- Open call 0x92CC -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x92D9 -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x92E6 -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x92F3 -> 0x9715: a block of the panel coloured. Disposition: fallback: panel, outside the field; stays the game's
- Open call 0x9422 -> 0x9A5F: the copy of the field. Disposition: entry: `0x9422 CALL 0x9A5F`: hooked inside, the sprites change in its middle
- Open call 0x97BE -> 0x9781: the character printer. Disposition: own-site: the two texts over the field are hooked at 0x799B and 0x85F9; every other follows a clear or lies outside the field
- Open call 0xCCA5 -> 0x9753: the attribute clear. Disposition: entry: `0xCCA5 CALL 0x9753`: hooked at 0x9755, sprites off
- Open call 0xCE54 -> 0x9739: the whole-screen clear at the start. Disposition: fallback: runs once before the first pass, no figure is shown yet
- Render model: each pass the field is drawn anew from the map into the buffer round 0xEA01 (0x9AEC), the figures over it (0x9443), then the game waits at 0x93E1 until the interrupt has copied 144 lines of 28 bytes to the screen (0x9A5F, stack copy), five frames a pass, some four.
- Figure plotters: none: 0x9443-0x95BE draws into the buffer 0xEA01, which 0x9A5F copies to the screen
- Drawn over figures: 0x9763-0x9780: the texts READY and OK, solid
- Hooks: 0x9446 (a figure noted: picture, line, place; the drawer is left out, its T and R made up), 0x9A82 (the delay before the copy: as many turns fewer as the hooks need in the interrupt), 0x9A94 with 0x9AE1 (the copy runs as two halves of 72 lines; the sprites change between them), 0x9755 (attribute clear: sprites off), 0x799B and 0x85F9 (READY and OK).
- When: the copy starts about 24,900 T after the interrupt and ends in the next frame. The sprites and the trails change 59,936 to 72,086 T after it: behind the last line of the field, before the first line of the next frame. Ground and sprites change in the same picture.
- Screen place: x = 8 + (E AND 0xF8), y = D (line 152 and more: above the field); from 0xE8 on 256 less and a line lower, as the buffer's rows run into one another. Mirrored: x = 16 + (E AND 0xF8), less 256 where the picture passes byte 32. The sprite window (16-239, 0-143) cuts what the copy does not show.
- Texts over the field: READY (0xA9BF) and OK (0xA9DE) are printed on the screen while the last figures stand. Their boxes are sprites in front of the figures, in the screen's own yellow and blue, until the next copy or clear.
- Port 0xFF: the copy writes 2 and 3 to it (0x9A8F, 0x9AE7): on the Next the Timex screen mode; both are IN A,(0xFF) in every build, the plain one too (without that its play area is stripes on an emulator), same length and time.
- Pictures: 36 (8 of the car, 14 of enemies, 4 blasts of 40 x 40, 10 orbs; two of the car are other two once more) and the two boxes: 128 patterns, all in the sprites' memory at once, with a dot of room round every figure for painting, made at start-up from the player's own memory (docs/profiles/zona_0_pictures.json). Mirrored cars by the sprite's own mirror bit. Nothing is uploaded in play.
- Sprites: at most 73 (13 figures and a box), 14 on a line; the hooks hold no interrupts off; only the trails' page is switched in, inside the game's own DI.
- Map change: 0x5D5C (called at 0x861F) swaps the map pack through the memory 0x6D60-0x9857, where hook sites lie, with interrupts off. Run in the simulator by the game's own keys (0x8626: F, ENTER, L, K, P, O, I held end a zone), nothing poked: all 15 zones and three changes (frames 887, 1787, 2687, the same in original and build); every site whole after each.
- Registers: at every hook's return as the original's, R included, but for these, each written before it is read. After 0x9446: A 0x923D, 0x87FD, 0x7C9C, 0x803D; F 0x9240, 0x8800, 0x7C9D, 0x8040; BC 0x9246, 0x8807, 0x8080; DE 0x9242, 0x87C7, 0x7CC4, 0x90BF; HL 0x7F65, 0x7C5B, 0x7C99, 0x9049; the other set the same way (0xC053, 0x962D, 0xC056). After the copy: A 0x997B. After a text: A, F 0x802C; B 0x962F; E 0x962D.
- Register changed on purpose: 0x9A82 A: the line count 72 of 0x9A94, half the original's 144; 0x9ADD counts it down, twice
- Register changed on purpose: 0x9A8F A: the same count, 72 for 144, run twice by the hook at 0x9AE1
- Time: draws within 355 T of the original's, copies within 470 T over the recording; a pass takes what the original's takes (0.9998 of its pace from copy to copy, every third of the recording).
- Design check edges: x 248-255 lies right of the window and is clipped; the recording never shows it, the unit cases draw every picture there. Ink = paper: only before a zone's first copy, sprites are off then.
- Design check slowdown: none seen: a busy pass takes 1.02 of the usual, at most 3 figures drawn a pass in the recording.
- Design asks: effects, outlines, colour differs
- See-through effect: no: every figure is masked over the field (0x9496 AND (HL), 0x9498 OR (HL))
- Clean scenery: possible: the buffer behind 0x9AEC holds the field alone; not needed, the drawer is left out.
- Player figure: frame 4504, 104,70-127,93: the only figure of that copy, picture 0 mirrored, drawn from 0x7CD9 (D 70, E 88).
- Player colour: game ink 3, bright 1: the game's own large picture of this car in the panel is magenta (attribute 0x43 at rows 19-21); on the field every figure takes the field's white (0x07). Drawn as a softer magenta, #DA48FF.
- Figure outline: shape: 1 dot up, down, left, right in black, the field's paper; where the game's own black edge stands already none is added. Always stored, an entry of its own; option `No figure outlines`.
- Figure without outline: bright blue READY box: the text box of 0xA9BF, a filled square of whole cells in the original too; its edge is the cells' edge
- Figure without outline: bright yellow READY text: the letters that 0xA9BF prints inside that box, blue all round them as in the original
- Figure mask: none
- Figure colours: by the kind drawn: car #DA48FF, its inside #6D246D; enemies #6DB66D, #244800; blasts #FF916D, #914800; orb #91B6FF, #4848B6; boxes the screen's own yellow and blue.
- Colours kept: #DA48FF, #6D246D, #6DB66D, #244800, #FF916D, #914800, #91B6FF, #4848B6: owner 2026-12-30, "Re thgis one, it's excellent"
- Inside: the game's own black dots inside a figure are the kind's dark shade; the gap under a car between its wheels is open and stays see-through; one closed dot of an enemy (picture 25) is filled. Blasts and orbs keep their open gaps.
- Roles: entries 1 body, 2 inside, 3 added outline, 4 the game's own black edge; 5-15 of each sixteen are free for painting.
- Blitter evaluation: not used: no pattern is loaded in play; a list of 73 sprites (365 bytes) goes out by OUT in under 12 % of the time between the field's last line and the next frame.
- Light trails: owner 2026-12-30, "Re thgis one, it's excellent - BUT you can also change the light paths behind the bikes to have a very sutble hue of the vehicle creating it"
- Trail pieces: a cell of the map (0xD53A, 72 x 72 cells of 16 x 8 dots) holds 0 or 1 for the floor, else the vehicle in bits 7-5 (0 the player, 1-5 the rivals) and the piece in bits 4-0; from 0xC0 on the arena. Written at 0x7A99, 0x7A9F (player) and 0x8D95-0x8EA6 (rivals); a crash clears all cells of that vehicle (0x7C66), a new zone unpacks its map anew. The table at 0x5B00 gives the picture, so one rival's trail can flicker.
- Arena walls in trail pieces: the map packs hold low walls of the same pieces; 0x81B7 marks them as vehicle 5 when a zone begins. Only the last zone has a fifth rival, and its map has no such walls. They stay white.
- Gap in a trail: owner 2026-12-30, "RE zona 0 - there's a visible tear in the top row's trails" and "right near the corner on the right". Left as it is: the arena is open there. The player's corner (row 32, column 53: pieces 05, 06, 02) was whole from frame 2682; at 2787, outside the picture, rival 2 crashed into it: the game tests and writes a vehicle's two cells one after the other (0x8D85-0x8DAB), so the rival's upper cell went over the corner before its lower cell met the trail; by 2817 its trail was removed (0x7C66) and with it that cell, now floor.
- Gap in a trail: proof: collision reads the same cell (0x7AB0, 0x7B10). Those two routines, run in the simulator from every cell round the corner, let a vehicle through with a turn in the gap, from inside and from outside; with the corner piece put back there is no way. A joint drawn there would be a wall one can drive through.
- Gap in a trail: count, whole recording: 95 corners (player 58, rivals 37; right, left, top, bottom, each from both ends), all whole when made; this is the only cell lost to another vehicle.
- Trails: how: a tilemap over the screen and under the sprites that holds the trails' own dots alone, sixteen colours a vehicle. In the wait before the copy (interrupts off by the game itself) the map of the 19 x 15 cells on show is made from the game's map; between the two halves of the copy it is shown with the field's fine position. No dot of the screen is changed. Rejected: Layer 2 (128 bytes a piece, not 4), colour squares (the floor's lines would take the hue).
- Trails: dots: the wall's dots only; the floor's line in the same cell stays white. The small map stays the game's own.
- Trails: memory: bank 7's first page, the one the Next can show a tilemap from. The map pack that stood there goes to bank 6, which the game never uses: one byte of its table of banks (0xCDC2, copied to 0x5E3E). The pictures are made at start-up from the game's own tiles and a mask.
- Trails: time: about 4,500 T a pass, taken off the game's wait; what the wait cannot give (the beeper's mode, screens full of trails) the second half of the copy gives back at 28 MHz.
- Trails: checks: at every copy each trail dot lies on a dot of the original's field, and its hue is that of the vehicle whose own write laid the piece (noted at the eleven writes, not read from the number the hook uses). Whole recording: 1,304,304 dots in 784 pictures, no difference; vehicles 0-3 seen, 4 and 5 in the unit cases only.
- Trails: colours: player #DAB6DA, rivals #B6DAB6 beside the field's white; a stronger pair (#DA91DA, #91DA91) was drawn beside it and left out. Entry 1 of each vehicle's sixteen; 2-15 free for painting.
- Default 1: met: every figure the drawer gets is a sprite
- Default 2: met: field, walls, panel, small map and texts stay the game's own screen; the trails' dots get their hue over it
- Default 3: met: the game's order of drawing: enemies, car, orb, blasts, later in front; the two texts in front of all
- Default 4: met: one fixed colour a kind, a black ring of one dot
- Default 5: met: a figure shows from the copy that would have shown it to the next
- Hide 0x9753: attribute clear (menu, ZONA, GAME OVER, map change): sprites off with it.
- Hide 0x9A9E: the copy: a figure not drawn in this pass goes with it.
- Draws 0x9443-0x95BE: figures: sprites.
- Draws 0x9A5F-0x9AE9: the copy, stays.
- Draws 0x9763-0x97B0: texts, stay; READY and OK also as sprites.
- Event menu: no figures; the clear has put the sprites off.
- Event zone end: OK over the field, the last figures stand behind it; then the clear.
- Event game over: a clear, then the text: no sprite.
- Later parts: held: the maps of all 15 zones are in the 128K's RAM (swapped in at 0x5D5C); all 15 zones and the map changes run in the simulator, nothing loads
- Look moment 1: the bike has just hit the wall: the explosion solid, light orange with its dark brown parts and the game's own black edge, where the original's dots drown in the grey field
- Look moment 2: two bikes behind each other along the wall, green and magenta, at the original's places; the drawing of each whole
- Look moment 3: the start of a life: green and magenta bike before the back wall, the READY box over the field as in the original
- Look moment 4: the green bike cut at the view's left edge and the magenta one in the corner of the field, as in the original; nothing stands over the panel
- Pace start: 104-109:SPACE; 248-253:SPACE; 400-430:SPACE; 470-480:P
- Pace keys: P/6:90
- Pace pass: 0x79A5
- Pace measured (JNext, 1,049 frames): 1.0000, worst third 0.9974, slowest stretch 0.9712. Steering keys at random crash the car after 10 to 19 passes, too few to measure: one turn, then SPACE alone
- Look frames: 300: the random numbers (0x995F) read R and step with every pass, so plain and sprite build part when their keys come at other passes
- New feature: Coloured cars, enemies and blasts
- New feature: Light trails in a faint hue of their vehicle (option: plain)
- New feature: Black outlines round figures (option: none)
- Joystick: Kempston and others by the game's own menu (0x6000).
- Look in the simulator, 7 moments of the recording, original beside build: car, enemies, all blast sizes, orb and the OK text stand on the original's dots; the car reads clearly on the white lattice; no figure lacks a part. The owner has seen these moments (Colours kept).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: `- Figure without outline: bright yellow READY text`: no single-colour figure without an outline has that colour at any moment; d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 763, (114, 67): look there); the original hides part of a figure that our sprite shows whole: room of frame 431 near x 112 y 80 (4 moments, 8 % of the figure, bare): look at look/front_scenery.png; cut the figure there, or `- Front scenery: <figure, place: why it is right>`; h not judged: the gaps of 1 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 1381 (build frame 1329) at (96, 96)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: at the free look check; cost 1 run; corner dots of the game's own black edge taken for the added outline] worked: the engine names its pictures with the game's mask (look_pictures).
- [local: a map cell that names its maker] worked: the owner in the cell's upper bits is the tilemap's palette offset as it stands: one AND and one shift a piece.
- [local: at B1, the first picture of the trails; cost 0 runs; the arena's walls taken for the player's old trail] failed: cells of vehicle 5 stood there from the zone's first pass; the map packs told it.
- [kb lesson.free-bank7-for-a-tilemap-by-the-games-bank-table] worked: the game's own table of banks sends its data to an unused bank.
- [local: a copy that ends in the next frame] worked: halve its line count and run it twice: the hook between the halves changes the sprites while the beam is below the field.
- [local: hook sites inside a swap buffer] worked: the game's own zone-end keys lead through every map change without a poke.
- [local: a start state from the tape] worked: the picture table's addresses are worked out as the game's start routine does, so a state from before it builds too.
- [local: at the first tape start; cost 4 runs; keys given to tape2snap] failed: the title program and the game share the address 0x6060; its two keys were pressed in the simulator and the blocks loaded as the loader does.

## Friction
- reuse: [local: the frame of batty] patch, record and verify scaffolding taken over
- retries: [local: at the verify; cost 5 runs; fetches and T of each way] set from the verifier's differences
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: at the map change; cost not measured; a whole 128K machine model] the replay cannot leave its recording
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson changed the design]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-30 design checked by an independent reader, four points put right with the build.
- 2026-12-30 light trails: a faint hue of the vehicle that laid them, option for the original's white.
- 2026-12-30 engine built: sprites from pictures made at start-up; the recording, unit cases, planted faults and the map change pass in the simulator.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
