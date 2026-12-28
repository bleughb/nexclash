# How to be a Complete Bastard (128K, side-view house game of pranks on party guests)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed 2026-12-28 (beta). Next: a test on a board; B3 is optional. Inputs: complete_bastard.z80 (the recording's start state), complete_bastard.rzx (a person's, 48438 frames). Hooks: asm/complete_bastard_hooks.asm; engine and verifier: nexclash/complete_bastard.py. Next: the counted check, the look, a test on a board.

## Snapshot and start (0b)
128K; PC 56 (0x0038); IM 1, DI, I = 0x00; up to 26 bytes below the interrupted SP; border 0. Plain: start.nex: tail at 0x5C7A (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); simulated boot: nextboot.check models 48K start-up only.
- Recording proof: 215/221 chunks of How to be a Complete Bastard Game (1987)(Virgin Games)(128K).z80 in the recording's start RAM (97%; needs 95): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes. The player and party guests walk in one or two room strips; objects and menus share the lower strip.
- GATE: CHECK - 3 CALL sites never reached (0x89F5, 0x8E0B, 0x93B9). A report, not a stop.
- Colour clash: little or none to see (survey: CLEAR, 13.0% of frames; each room strip is one ink on one paper, so figures have no colour of their own).
- Machine-played calls: 0 (recording: rec.rzx, a person's; listed in survey/open_calls.json)
- Open call 35317 -> 37674 (0x89F5 -> 0x932A): none. the survey reads rectangle filler from a code signature (read the code), 112896 pixel / 0 attribute bytes; machine search: 24441 frames explored from 11 start(s) (the snapshot; rec.rzx frame 13049; rec.rzx frame 13190; rec.rzx frame 13314; rec.rzx frame 14249; rec.rzx frame 14390; rec.rzx frame 14514; rec.rzx frame 14524; rec.rzx frame 14665; rec.rzx frame 14789; rec.rzx frame 14999); nearest code run: 0 bytes away at 35317 (0x89F5); prompts answered: 9; the search saw it run, the replay of the written file did not. Disposition: entry 0x89F5 CALL 0x932A: the routine takes no argument; the hook stands on its first instruction, so every caller meets it
- Open call 36363 -> 37674 (0x8E0B -> 0x932A): none. the survey reads rectangle filler from a code signature (read the code), 112896 pixel / 0 attribute bytes; machine search: 363272 frames explored from 11 start(s) (as above); nearest code run: 43 bytes away at 36406 (0x8E36); prompts answered: 9. Disposition: entry 0x8E0B CALL 0x932A: as above
- Open call 37817 -> 37941 (0x93B9 -> 0x9435): none. the survey reads character printer from a code signature (read the code), 53584 pixel / 0 attribute bytes; machine search: 363272 frames explored from 11 start(s) (as above); nearest code run: 14 bytes away at 37831 (0x93C7); prompts answered: 9. Disposition: entry 0x93B9 CALL 0x9435: prints text in the lower half, which stays on the ULA; no hook in it
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xBEDF and 0xBEF0 block copy the room strips to the screen (1655 calls, 1344 bytes a call); 0x932A fills the lower strip; 0x9435 prints text (small buffer 0x9300-0x937F); attribute writers 0x7F3A and 0x92D4.
- observed: IM 1, 10805 interrupts accepted in 15001 frames, up to 26 bytes below the interrupted SP, frame wait; SP used as a data pointer (lowest 0x4024); 48 operand bytes of running code rewritten (0x83B2 onwards).
- observed: bank 5 on show throughout; no 7FFD write paged a bank at 0xC000 in these frames.
- observed: 3 bytes of the printer buffer are read before written (first 0x5B66): keep_printer_buffer, another tail; hook page slot not free (survey).
- observed: start menu 1 keyboard, 2 Kempston, 3 Sinclair, 4 cursor, 6 start game; 6 starts play (tested in the toolkit's model from the recording's start state).
- observed: every person is black like the furniture, on one paper a room (cyan, white, green, yellow; green and red with the 3D specks on), and the 16 guests share two bodies and eight heads, so each head belongs to two people.
- observed: the whole recording (48,438 frames) read at A1: 7,054 passes, one every 3 to 5 frames, 13 of the 14 rooms, all 16 guests, at most 5 guests and the player in a room, each shown twice (the lower half is the room seen from the other side).
- unknown: nothing the design needs; see `Not reached` in the Patch plan.

## Patch plan (STANDARD 4-5)
- First questions: clash: people, furniture and wall lines are one black on one paper, so two people or a man before a cupboard melt into one shape; telling them apart is the gain. BASIC: no. Edition: 128K file, Virgin 1987, a 48K program (no 7FFD write in the recording). In play: yes.
- Nearest finished game: contact_sam_cruise (figures in the game's own depth order on a Layer 2 picture over the ULA). Different here: no scroll and no cell grid; the whole picture is made anew in a buffer and shown by one copy, so whole pictures change places.
- Structure (read in code, proved by the replay): 20 records a room, one byte each on page 0xFE: +0x00 flags (1 in use, 2 turned, 4 sides swapped), +0x14 x, +0x28 y, +0x3C height row, +0x50 facing, +0x64 type, +0x78 pose. Record 0 is Adrian (type 0), 1-5 guests (types 1-8 men, 9-16 women), 6-19 things (types 17-73). Types 1-16 take their upper 8 rows from the head table 0x76E1 (196 bytes for each pair of types).
- A pass (0x81DE): 0x8516 makes each half in its buffer (0xC350 upper, 0xC900 lower; 26 bytes x 56 rows, the first two bytes of a row are margin): far doorway 0x8806, the records from the far wall to the near wall (sorted at 0x872D, ties by number), near doorway 0x8806 over all; 0xBEBD waits for the interrupt, waits 18,200 T more and copies both halves behind the beam; 0xC07F clears the buffers to floor dots.
- Place of a record: 0x85DB-0x86E7; type table 0xB3C2 (10 bytes: rows, two extents, bytes a pose, three picture addresses). A picture: count byte (1 = two bytes wide, else three), then mask and ink bytes a row, one of the two turned round by the table at page 0xFD.
- Routine 0xBF6A: figure plotter. Evidence: 0xBFAC LD (BC),A
- Routine 0xBFCC: figure plotter. Evidence: 0xC012 LD (BC),A
- Routine 0x8806: back buffer writer. Evidence: 0x883C LD (BC),A
- Routine 0xBEDF: screen copier. Evidence: 0xBF19 PUSH HL
- Routine 0x932D: rectangle filler. Evidence: 0x9331 LD (HL),0x00
- Routine 0xB26E: attribute writer. Evidence: 0xB279 LD (DE),A
- Routine 0xBB93: attribute writer. Evidence: 0xBB96 LD (HL),A
- Routine 0x9435: character printer. Evidence: 0x9497 LD (HL),A
- Figure plotters: none: drawn into the buffers 0xC350 and 0xC900, which 0xBEDF copies to the screen
- Chosen: patch.restore-speed (hooks run at 28 MHz and give the caller's speed back); patch.display-atomic-switch (the figure picture is made on a hidden page and shown after the copy: 0xBED1 CALL 0xBEDF). Rejected: patch.preserve-r (LD A,R only at 0x7D00 and 0x7D05, start-up code before the snapshot); optimise.pattern-cache, patch.figure-glide (no sprites); patch.xor-overlay-keep-ula (no XOR); patch.scratch-redirect (the buffer keeps its place).
- Decision Layer 2, not sprites: things and the near doorway stand in front of figures and figures in front of each other in most passes, up to 12 figures at once; sprites would need newly cut patterns nearly every pass, a picture made in the game's order needs none. Two Layer 2 pages (256 x 192, 8 bits), clear but for the figures, over the ULA.
- Design, a pass: at 0xBF6A and 0xBFCC the type in 0xC1A8 decides. Type 0-16: the person's ready coloured picture (34 rows x 26 dots, line round him in it) goes on the hidden page at the same place, the buffer gets nothing. Type 17 up: the game's own plotter runs at 28 MHz, and where people of this picture lie under it the solid dots of the thing are cleared from the hidden page. Same for the near doorway (0x85D8). After the copy (0xBED1) the pages change places, and the page now hidden is cleared where its people stood.
- Player hidden in the cooker: action 4 (0x8C64) gives record 0 the type 34, he becomes a piece of furniture until the game ends.
- Design, the end of a figure: by halves, with Layer 2's window: 0x932A clears the lower half, 0x7F2D the upper one, 0xB244 writes big letters over the whole upper half (every cell ink = paper), 0xBB93 colours a half (ink = paper when the lights are out): that half shows no people from the first instruction on. It comes back with the next copy or colouring.
- Default 1: every figure of 0xBF6A and 0xBFCC (types 0-16; their eight callers are the jumps at 0x8700-0x8726) is shown solid in its own colour, on Layer 2 in place of hardware sprites, for the reason above
- Default 2: met: rooms, furniture, doorways, texts, meters and score stay on the ULA; the screen holds the room without its people
- Default 3: met: the original's order, because the picture is made in the game's own order (each pass compared)
- Look moment 1: two floors of the party: two men bright red, a woman blue behind the door frame, one bright blue in front of the jug; white faces, walls and furniture as the original, same places.
- Look moment 2: the woman passes in front of the walking man and hides him, as in the original; no square round anyone.
- Look moment 3: the man upstairs seen from behind, all red as the original is all black; the other half in front of the mats.
- Look moment 4: both men turned again; Adrian in the mirror and the plants stay black scenery; nothing left behind.
- Default 4: met: one fixed colour per person: Adrian black as in the original, with a line in the room's own paper colour; guests 1-16 red, bright red, bright blue, blue, bright blue, bright red, blue, red, bright blue, bright red, red, blue, bright blue, bright red, red, blue: the Spectrum's own colours, four each (2026-12-28: no light colours, owner: bright yellow is horrible); their light dots bright white. No bright cyan (it vanishes on the cyan walls) and no green for 12 and 16 (they walk in the green room): every type was checked against the papers of the rooms it is seen in (cyan, white, green, yellow)
- Default 5: figures stay as long as the original shows them: they change only at the copy, at the line the game clears, and at the cell whose ink becomes its paper.
- Hide 0x932A: the original keeps its figures +0 frames (recording): the lower half is cleared line by line in half a frame, its people go at the first line, up to half a frame early
- Hide 0x7F2D: the original keeps its figures +1 frames (recording): the upper half, the same routine, before the end texts and the menu; its people go at the first line
- Hide 0xB244: the original keeps its figures +40 frames (recording): counted by pixels over the whole screen: the lower half keeps its figures, and the upper half's dots stay in memory; its 24 x 7 cells take ink = paper one by one within 12,000 T, the people of that half go at the first
- Hide 0xBED4: the original keeps its figures +4 frames (recording): that is the next pass: here one picture takes the place of the other. The old picture ends where the new one is whole; the copy runs from picture line 16 to 239, always behind the beam, so both change between two frames
- Blitter evaluation: used for clearing only (a figure's 34 rows of 26 bytes on the page just hidden, and a cleared line's figure dots, by zxnDMA fill); not used for the figures, because their transparent dots must be skipped one by one (LDIX / LDDX) (docs/DDMA.md)
- See-through effect: no: the masks blank the figure's body (0xBFA9 AND E)
- Player colour: game ink 0, bright 0: every room writes one attribute with ink 0 into all cells of the view (0xBB93; seen 0x28, 0x38, 0x20, 0x30); he is the one all black person: his light dots and the line round him show the wall's own paper, written by the hook at 0xBB93 when a room's colour changes
- Player figure: frame 7886, 81,26-91,57: record 0, the one the keys move (0x8342, 0x834A), beside the tree in the garden
- Figure outline: shape: 1 pixel, up / down / left / right, in the room's paper colour, round Adrian and every guest (2026-12-28; before, the guests' was clear); made round the whole figure, head and body together. NXC option `No figure outlines`, off
- Figure mask: guest frame all 0,10-3,18 body: light dots of her arm, blanked by the game's own mask (0xBFA9 AND E)
- Mask used: the game's mask, holes between arms and body open as in the original
- Figure colours: by type: the type number names the person
- Attribute squares: none: no figure or thing ever colours a cell
- Items: things stay on the ULA in the room's one black, as in the original: no thing moves; no attribute squares
- Paint names: RECOLOUR (adrian, guest_01 ... guest_16: body, inside, line are palette entries of their own), COLOURS, colour_identity, scenery_map
- NXC options: no outline; guests in black (as Adrian); original look.
- Clean scenery: possible: the game's own buffer without its people is the clean room; nothing reads the people back
- Smooth redesign: no, because nothing scrolls; the figures step 4 dots or 1 row every 3 to 5 frames and could glide between passes later (they are made anew each pass at a known place)
- Reads its own picture: no: people's graphics blanked over the whole recording: only the two buffers and one dead stack byte (0x6132) differ
- Rewritten by the game in its drawing code: 0xBF08, 0xBF23, 0xBF25, 0xBF3B (the copy's own addresses), 0xBF63, 0xBFC8, 0xC02E, 0xC054, 0xC07B, 0xC1A2, 0x8834 (saved stack), 0x85B5, 0x85B8, 0x85E9, 0x8620, 0x8640, 0x86F6, 0x8709, 0x872C (half, view and flags for the record drawn). No hook on them.
- Beam: the copy starts 18,200 T behind the interrupt and stays behind the beam; the pages change at its end, on picture line 229 to 239 (reckoned with the original's memory waits, 300 passes): below the view (lines 8-127) and before the next frame.
- Pace plan: a plot costs the original 1,400 to 6,000 T, a doorway 10,500; every hook books the original's time (type, rows) against its own and waits the rest out, 100 rounds of 26 T ahead until both halves are made, where the rest is waited out (0xBEBD). Target 1.00, never more.
- Interrupts: IM 1, the ROM's handler (keys, FRAMES at 0x5C78); the game turns them off in every plotter and in the copy (0xBEC7-0xBEDD) and on again after. The hooks do the same for a shorter time. No sound in the interrupt; 7FFD is never written in play, slots 0 and 7 stay as they are.
- Hook memory: one RAM page at slot 1: hooks and tables from 0x2000, the ROM's bytes from 0x386E on (the printer reads the font: 0x9441). Pictures at slot 0, Layer 2 at slots 0 or 6 and 7 only with interrupts off, but for the clearing behind the copy.
- Start in the ROM: PC is 0x0038, so Sinclair's ROM comes with the build: the 48K ROM, not 128K ROM 1.
  CORRECTED 2026-12-26: was "Sinclair's ROM" without saying which, is 48K: 128K ROM 1 calls 0x386E-0x3AD6 at every interrupt (seen in the recording), which lies under the hook page in slot 1; with another ROM the hook page must be proved again. Proved by the ROM bytes at 0x0049 (CALL 0x386E in 128-1.rom, CALL 0x028E in 48.rom).
- Next pages: hooks 24; Layer 2 32-35 and 36-39 (changed by its bank register); 136 ready pictures from 42 (17 people x 8 poses, turned round by copying backwards).
- Free over the whole recording: 0x5C7A-0x5CF9 (start-up tail), 0x5D34-0x5EFF, 0x6BDA-0x6C4F (wholescan, 48,438 frames).
- Draws 0x7D17-0x7D22: start picture, screen cleared and title strip, stays.
- Draws 0x7D58-0x7D5E: start picture's colours, stays.
- Draws 0x7DA3: menu colours, stays.
- Draws 0x7E01: colours of the word THE before the end texts, stays (ink and paper differ: figures stay until 0x7F2D, one frame at most).
- Draws 0x7E79: the cat of the ending, stays.
- Draws 0x7EF6, 0x7F14: frame round the rooms at the start, stays.
- Draws 0x7F4B: menu bar, stays.
- Draws 0x92EB: bar over the chosen line in the lower half, stays.
- Draws 0x9331-0x9339: clears a half, erases.
- Draws 0x9497-0x949C: text, stays.
- Draws 0xB01F-0xB021, 0xB0FB-0xB100, 0xB125: meters, stays.
- Draws 0xB098-0xB0AF: letters won, colours, stays.
- Draws 0xB1BA, 0xB1D7: score, stays.
- Draws 0xB279: big letters in the upper half, erases.
- Draws 0xBB96-0xBB9D: room colours, stays (A = 0: lights out, erases).
- Draws 0xBF19-0xBF38: the copy to the screen, stays (the room without its people).
- Draws 0xBFAC-0xBFBA, 0xC012-0xC020, 0xC03F-0xC046, 0xC066-0xC06D: records into the buffer, sprite for types 0-16 (shown on Layer 2), stays for things.
- Draws 0x883C-0x8852: doorways into the buffer, stays.
- Draws 0xC08F-0xC19E: buffer cleared to floor dots, stays.
- Event first start: rooms and figures come with the first copy (0xBED4).
- Event menu: the lower half's people go at 0x932A, text by 0x9435.
- Event room change: 0xBB93 gives the old picture the new room's colours, the copy of the same pass brings the new room with its people: nothing is taken off.
- Event lost life: the game has none.
- Event game over: figures stay, drawn by 0xBF19, until 0x7F2D; five endings (0x8BEE = 1-5) and quit (ENTER and G), each forced and compared with the table.
- Event second game: as the first start; run after quit and after each ending.
- Event pause: the game has none (0xB356 waits for a key in the text menu: figures of the upper half stay).
- Event box: text menu in the lower half: figures of the lower half go at 0x932D, the upper half stays as it is.
- Event big letters: the upper half's people go at 0xB244, come back at 0xBB93; the lower half stays.
- Event lights out: action 0 (0x8C1D), 1,530 frames: all figures go at 0xBB93 with A = 0 and come back at the next 0xBB93. Forced only.
- Event 3D specks: action 17 (0x8D41): papers green and red, one a half. One palette entry cannot be both, so while the papers differ people are drawn into the buffer too and Adrian's light dots are open: the wall's own paper shows. Forced only (unit case).
- Event thrown or broken things: a thing's type changes (0xBBA7), its figure stays until the next pass, as all things.
- Event pick-up: chosen in the text menu; a thing taken leaves its record at the next pass, figures stay in the upper half.
- Event level end: the game has none; a letter won (0xB07B) only colours rows 22-23, figures stay.
- Event reset: action 13, object 87: 0x8CD4 JP 0x0000 resets the machine: the hook there takes Layer 2 off and puts the ROM back first. Forced only.
- Event ending: action 0xB0B7 with 16 letters, text and cat, no figure; reached in the recording.
- Replay proof: 7054 pictures, 25702 figures, 0 unexplained (19082 half-frames under a text box not compared); changes C 594 (sample of 300 passes, all 294 event frames; planned hook times, nothing built), early E 0, late L 7 (clears 0, big letters 7, colours back 0); scenes forced: 6665 pictures, 0 unexplained (56 rooms x views, 22 of 23 actions, 11 ends and runs); action 13 resets the machine and has no line in the table (left out)
- Not reached: in the recording lights out, 3D specks, the cooker, the reset, room 1, views 8 and 12 (keys 1 and 2 when drunk): all forced and compared, but the reset.
- Not understood: none.
- Design asks: effects, outlines, colour none
- Controls: O, P, Q, A, SPACE; F; ENTER with G quits; Kempston, Sinclair and cursor on the menu (0xB37B, 0xB35D): kept.
- Pace start: 30-40:6
- observed: known limit: a covered guest keeps up to 23 line dots beside the covered part (308 of 497 pictures); trimming them costs 5,000 to 11,000 T a pass (pace 0.91 to 0.95). The line has the wall's colour: not seen in JNext at any of 8 moments.
- Pace keys: P,A,O,Q
- Pace pass: 0xBEBD
- Pace loop: 0xBEC6: 1.0068 worked out over the recording: 7054 waits, 7054 with hook work, 0 end a frame late
- Pace loop: 0x901A: 1.0000 worked out over the recording: 650 waits, 65 with hook work, 0 end a frame late
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 2 of 13 figure(s), never told from the scenery in the sprite's place and pose (first frame 341 (build frame 340) at (61, 40)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: Every party guest in a colour of his own
- New feature: Outline round everybody in the wall's colour (option)

## Results
- demonstrated (simulator): the first 20,000 frames: 2,545 passes, 11,974 people, 45,218 things, 5,580 doorways, 3,250,841 figure dots: registers, memory, screen and Layer 2 IDENTICAL after every pass; the original's screen is what the model draws. That build waited 130 T more a pass than this one (10 short passes ended up to 111 T late); this one the same way over the first 5,450 frames (413 passes, none late). Whole recording: owed to the counted check.
- Unit cases through the game's own code: 136 pictures with people, things and doorways over each other (every type and pose, both ways round, all edges), room colours, two papers, lights out, big letters, both clearings, interrupts at any place of the hooks, callers at 3.5 to 28 MHz, memory with and without waits, reset; 17 broken builds caught.
- What a skipped plot owes (T, R, registers) is a formula with 1,360 unit cases against the simulator.
- Not proven: any board; more than 24 people drawn in one picture (the recording has 12 at most: the 25th would be drawn by the game).

## Engine (as built)
- Pictures: 136, each 26 x 34 dots with room for the line; body, light dots and line are entries of their own for each person, so options and a paint file's "figures" change the palette only.
- A guest's head: his pose alone tells which of his four heads the game takes (all 8 pairs seen); an unknown pair: the game's own plotter.
- Things: the game's plotter at 28 MHz draws them, then the mask and ink bytes are read again and their solid dots come off the hidden picture, only when somebody drawn before stands near.
- Time: booked in rounds of 26 T; constants measured in the simulator, for memory that waits at 28 MHz; the start-up measures the board (290,000 T against the picture lines) and counts 0.8 of it where memory does not wait.
- R is not kept: read at 0x7D00 and 0x7D05 only, before the start state.

## Pacing measurement
- measured (simulator, 28 MHz counted as 8 times 3.5 MHz), first 413 passes: from wait to wait 0.980 to 1.000 of the original's length (short and long ones), none longer; all together 0.996. Memory waits of the original: not modelled.

## Dependency investigation
People's graphics blanked over the whole recording change only the two buffers and one dead stack byte (0x6132): the game never reads its picture back. The verifier compares registers and memory again at every hooked place and goes on with the build's registers.

## Lessons
- [local: reserve settled 4 rounds further] worked: 4 late passes (72 T over) now 32 T or more under
- [local: trim of line dots beside covered parts] failed: 0.91 to 0.95 at ten things
- [local: one compose buffer and one copy a pass] worked: the depth order, places and pictures read from the records gave every dot of 7,054 passes; the pass compared before the copy finds a wrong mask in seconds
- [local: the record decides nothing, the type does] failed: record 0 was first taken for the player at all times; the forced action 4 turned him into a cooker
- [local: forced actions found three events the recording never shows] worked: lights out, coloured 3D rooms and a reset stand in one jump table (0x8BEF); running all 23 entries took one minute
- [local: the paper of each room is one byte the hook sees] worked: black people keep their colour: light dots and line are palette entries that follow the wall's paper; two papers at once need the original's dots under them
- [kb lesson.pace-reserve-settled-before-wait] worked: with work at both ends of a pass (clearing behind the copy) compare from wait to wait; keep a reserve of some rounds while the view is made and settle it before the wait, else the last hooks end late
- [kb lesson.measure-28mhz-memory-once] worked: hook costs counted for slow 28 MHz memory (6.4 times 3.5 MHz) make a fast board (8 times) 7 percent quick when most of a pass is hooked: measure the board once at start-up and scale

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [local: two stops before any test: a design line missing at A1, and at B1 a site name that was the start of another]
- environment: [none: no workaround]
- hand-rolled: [local: a side-by-side picture sheet from the simulator; not kept]
- scratch: [none: key-press screen script dropped]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used

## Lesson use
- lesson.back-buffer-displayed-frame: used (pages change after the visible copy)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: people on two Layer 2 pages, made in the game's own drawing order).
- 2026-12-27 stage B1 (engine, unit cases, 17 broken builds caught; no counted check yet).
- 2026-12-28 reserve 4 rounds less.
