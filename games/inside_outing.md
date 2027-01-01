# Inside Outing (48K file, isometric house treasure hunt, one walking man)

Techniques: `patch.scratch-redirect`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Next: whole recording, pre-check, counted check. Inputs: inside_outing.z80, one recording of 217,855 frames, all 27 rooms.

## Snapshot and start (0b)
48K program in a file saved on a 128K (so the sites table says 128K; a 48K file of these bytes: only with this engine named); PC 57517 (0xE0AD); IM 2, DI, I = 0xA8; up to 12 bytes below the interrupted SP; border 0. Plain: Inside Outing (1988)(Edge, The).nex: tail at 0x64E3 (128 bytes nothing touched in the survey's 15,000 frames; NOT free over the whole recording, see Memory scan); 0x5B00-0x5BFF kept (243 bytes the game reads there, first 0x5B01); simulated boot: OK (registers, RAM, ROM view, paging).
- The build's tail: 0x64F1-0x657F, dead over the whole recording. The recording's start was saved on a 128K that ran the 48K program: the engine takes 48K and 128K snapshots of the same bytes.
- Recording proof: 145/159 chunks of Inside Outing (1988)(Edge, The).z80 in the recording's start RAM (91%; needs 64): proved, the recording holds the file to process
- Start keys (tried by the assistant in the simulator): 1 (Kempston), then fire; the man then walks with the Kempston directions.

## Suitability and coverage (stage 0)
- Moving figures: yes (the walking man and small household creatures in isometric rooms; preview.png).
- GATE: OK - every CALL site to the top plot routines in code that ran was reached
- Colour clash: none seen (each room is drawn in one ink; figures wear the room's colour). Survey 1.5%.
- The game list calls it 128K; the listed file and the recording run as 48K.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xB096 (45206) writes 99% of the pixel bytes, called from 0xB003, 0xBC62, 0xBD46 (0xBC90), 0xB606; it reads 0xDDC0-0xDEBF and 0x6780-0x67BF; 0xB08C / 0xB091 (entries just before it) write attributes. Its operands are set by 0xD554, 0xB0FB, 0xB104 and others (96 self-modified bytes in the run: patch sites must be checked against them).
- observed: 0xBC62 takes room positions from 0x6798-0x6799 and reads 0x5E00-0x5E7F; scratch variables at 0x6780-0x6799 (in the ROM-free RAM below the code).
- observed: IM 2 (table at 0xA800, handler 0xA901 with DI, counter at 0x67C7); interrupts mostly on (14786 accepted in 15001 frames). Printer buffer 0x5B00 is read before it is written (keep_printer_buffer needed).
- inferred: rooms and figures are composed in buffers and copied to the screen in blocks by 0xB096, so figures merge with furniture in the buffer; a sprite hook belongs where each figure is put into the buffer.
- unknown: the figure draw routine and its callers, depth order against furniture, how many creatures a room holds; 17 screen writers or callers never ran; keyboard option 4 (the man did not move with keys tried after it: it may ask for defined keys without saying).

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: a room has one ink, so up to 18 people, beasts and things have the colour of floor, walls and furniture; telling them apart is the gain. BASIC: no. Edition: 48K, one load. In play: yes. Relative: none in code; nearest by build: nosferatu_the_vampyre (box composer, back to front).
- Seen: the whole recording, 217,855 frames, all 27 rooms of the table 0xEA00, from the menu to the last room; the design's table drawn by a program and compared after every copy to the screen.
- Structure (read at A1): a turn 0xAA0D waits for four counted interrupts (0x67FA), then the hero 0xBE0F, creatures 0xCDFD, falling 0xC5B2, take and put 0xC61B, 0xBC62 draws. 0xBC62 goes through the objects from the highest number down; one marked "draw anew" (0x5E00 bit 1) gets a box round its old and new place (0xBC90), 0xB606 composes everything that touches the box in the buffer 0xDDEE (sorts at 0xB6B5, paints with CALL 0xB16C at 0xB874, back to front), 0xBC85 CALL 0xB096 copies the box to the screen. 0xBD46 does the same for one object.
- Objects: arrays of 0x80 bytes: flags 0x5D80 (bit 7 mirrored, 6 second picture, 5 on show, 4 stands in the room and is sorted, 3 can be taken, 0 moves by itself), marks 0x5E00, picture 0x5E80, x 0x5F80, y 0x6000, z 0x6080, ends 0x6180 and 0x6200, box on screen 0x6280, 0x6300 (0: not on show), 0x6380, 0x6400. The hero is number (0x679C); (0x6798) is one past the last.
- Pictures: descriptor of 8 bytes at 0xD8E6 + 8 x number (from 128: 0xDBC6): x and y offset, width, height; bitmap at 0x6803 + word (0x6805 + 2 x number): width in bytes, one byte, then rows of pairs ink, mask; mirrored through the table at 0x5B00. Pictures 23, 45, 46 (wall patterns) are written anew for each room at 0xD532.
- Place (0xB9C2): X = 1.5 x (x - y + (0xDF97)), Y = (0xDF99) - (x + y + z - 48), plus the offsets; the game's X 0 is pixel 8 of the screen. Clip window 0xDF8F-0xDF96.
- Which objects are figures: by picture number, only with flag bit 4: hero 12, 13, 30-37 (the same pictures under another number than (0x679C): three men in the last room); woman 88-91; mouse 164-167; bird 180-183; flame 168-171; wandering plant 56; billiard ball 151; gem 17; things 16, 43, 50, 51, 57-62, 86, 140, 160, 162, 173-176. Without bit 4 they are icons on the panel and stay.
- Routine 0xB16C: figure plotter. Evidence: 0xB5A9 LD (HL),A
- Routine 0xB096: screen copier. Evidence: 0xB12C LD (DE),A
- Routine 0xB08C: attribute writer. Evidence: 0xB091 LD (HL),A
- Routine 0xD60F: character printer. Evidence: 0xD622 LDIR
- Figure plotters: none: drawn into the buffer 0xDDEE, which 0xB096 copies to the screen
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0xB12C LD (DE),A copies the buffer 0xDDEE; plot.call_target_redirectable true: 0xB874 CALL 0xB16C is the only place that paints an object; the figures' pictures are emptied, no call is changed); patch.scenery-edge-masks (what the game paints after a figure cuts it); patch.pace-limiter (hook.faster_than_original true: the copier at 0xB122 runs at 28 MHz, its time is waited out). Rejected: patch.xor-shadow (no XOR); optimise.pattern-cache (each figure owns its patterns, at most 83 on show); patch.preserve-r is a rule kept, no card (0xD234 LD A,R seeds the dice at each new game).
- Decision Layer 2, not sprites: at most 18 figures would need 123 of the 128 patterns with their margin, cut and sent anew for each box; on Layer 2 a box is put together from dots, no figure can lack a sprite, and the cuts by furniture are exact.
- Design, start-up: the figures' bitmaps in the game's memory get ink 0 and mask 255 (4,632 bytes, 0x6991-0xA744): the painter runs the same instructions (time and fetches compared at every window) and every room comes out without figures.
- Design, hooks as built: 0xBC85 and 0xBD5E (a window to the screen): the game's own copy at 28 MHz, then the noted objects from far to near on Layer 2: figures as coloured dots, furniture after the first figure as holes; one figure with nothing in front goes straight to Layer 2, all else is put together in a second picture and copied, so no half-made picture is ever seen.
- 0xB042 (a strip of a new room, or of the menu): the same for 8 x 192 dots; an outline dot that belongs in the strip beside goes there. The menu's letters cover no figure there.
- 0xB874: the object's number is noted (0x6700-0x677F, free bytes). 0xB6A6 (objects outside the sort: panel): noted too, and a panel icon with a figure's picture gets the true picture for that one call. 0xA901: an interrupt inside the fast part gets the caller's speed and the game's page in slot 6.
- Order: the list 0xB606 makes for this very box, not one made once for the room: the game's sort (0xB6B5) can answer differently for another set of objects. model.py holds it as a program; it equals the game's at all 93,219 boxes.
- The original's own faults, not copied: a figure that has just turned and is drawn by another object's box before its own is painted up to 8 pixels off (618 paints in the recording); a picture's last column is left out when it alone falls on a byte of its own, so it flickers as the figure walks (0xB17D-0xB1A9). The build draws both whole.
- Two pictures at once: the game changes a figure's number (0x5E80) and side (flag bit 7) first and places it (0x6580, flag bit 1, box: 0xB9C2) when its own window is drawn. A window of another object between the two takes the columns from the new number (0xB178) and the dots from the old picture (0xB27C): the original shows stray dots; the emptied pictures give stray dots in the bare room too, because the painter then reads past them. The build sees it (`placed`, `wider`) and paints that window once more with the game's painter, without its figures (`again`).
- Pieces: 41 numbers have a figure's bitmap and a smaller descriptor (63: 1 byte, 5 lines, a small part on furniture); each has a row of its own in the table.
- The file is saved inside the interrupt's first instructions (0xA903), which the build replaces: it starts at 0xA901 with what had run taken back.
- replay proof: 93219 pictures (86235 boxes, 6984 strips of new rooms), 138096 figures, 0 unexplained; changes 82452, early 0, late 0 by more than one frame (9371 with lines one frame late); scenes forced: 80 runs of random real play from 40 places, energy gone, game over, second game, pause, restart, all four controls (516,023 frames, 94,310 copies, 0 differ); not reached: a test switch
- Proof of menu, pause, restart, end of the energy: figures and texts equal at every copy and every frame between.
- Beam 0xBC85: the copy takes 678 to 58,749 T, 10,317 in the middle, at any place of the beam. The original changes line by line, the build at the end of the same copy: 8,401 of 78,417 changes have lines one frame late, none more, none early.
- Beam 0xB042: strips: 970 of 4,035 changes have lines one frame late, none more, none early; no figure ever stands without its own strip of the room.
- Interrupts: IM 2, 0xA901: counts 0x67C7 and 0x67FA, sound 0xD67B with long loops of OUT; saves AF, BC, HL; touches no slot and no R. It must run at 3.5 MHz (the sound is timed by its loops): a hook at 28 MHz lets it in with the speed set back.
- R: read at 0xD234 only (dice of a new game): R is handed back as the original leaves it.
- Sprite memory: not used. At most 18 figures in a room.
- Time: see Pacing measurement.
- Pace: a turn is four interrupts when its work fits (232,751 T in the middle), 15,036 of 44,014 turns take longer, the game catches up through 0x67FA. The 100 busiest turns with memory waits: 3.3 frames in the middle against 3.4 counted without. Expected 1.00; measured: see Pacing measurement.
- Memory scan: free over the whole recording: zeros 0x64F1-0x6580 (144 bytes), 0x66F1-0x677F (143), 0xA91A-0xA9A8 (143); the survey's 0x64E3 is not: 14 bytes from there are used later. The start-up tail goes to 0x64F1 or 0xA91A.
- Start: PC 0xE0AD in the game's own set-up code, not in the ROM; the texts read Sinclair's letters from 0x3C00 (0xD61B), so the ROM comes with the build.
- Reads its own picture: no: the whole recording with all figure pictures emptied: memory equal at 223 moments but the pictures, the buffer and dead stack bytes (0x5D3A-0x5D55). The copier reads the screen at the box's edge bytes (0xB124, 0xB139) and gets the clean room.
- Changed bytes: the CALLs at 0xBC85, 0xBD5E, 0xB042, 0xB874, 0xB6A6, three bytes at 0xA901, the emptied bitmaps, 0x6700-0x677F. The game rewrites operands at 0xB10D, 0xB117, 0xB126, 0xB12A, 0xB13B, 0xB13F and in the painter 0xB2F9, 0xB2FD: none in a hooked instruction.
- Default 1: met: hero, creatures and things are solid, on Layer 2 in place of hardware sprites for the reason above, cut by what stands in front.
- Default 2: met: rooms, furniture, digits, energy, icons, texts stay on the ULA.
- Default 3: met: the game's own order for each box and its own masks.
- Default 4: met: one fixed colour a kind from one table, never read from the screen.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Player colour: game ink 6, bright 0: the room's one ink, no colour of his own (26 % yellow, 22 % cyan, 21 % bright cyan of his dots): dark white, the ink of no room, so he is found in all of them
- Player figure: frame 5000, 137,84-151,126: object (0x679C), its box at 0x6280-0x6400, 8 pixels to the right
- Figure outline: mask: the pictures carry their own black edge; where a lit pixel has none (cage, phone, glasses, mouse, flame, bird: 1 to 40 pixels a picture) the build adds a black one, 1 pixel, up, down, left and right. NXC option `No figure outlines`: the added dots go, the pictures' own edge stays
- Game mask: hero a: picture 0x9AB7, mask 0x9AB8, 16x42, rows, clear, 2 pictures 0xAA apart, bytes 2 apart: 0xB16C draws it
- Game mask: hero b: picture 0x9C0B, mask 0x9C0C, 24x42, rows, clear, 2 pictures 0xFE apart, bytes 2 apart: 0xB16C draws it
- Game mask: hero c: picture 0x9E07, mask 0x9E08, 16x42, rows, clear, 2 pictures 0xAA apart, bytes 2 apart: 0xB16C draws it
- Game mask: bird: picture 0xA5A7, mask 0xA5A8, 24x17, rows, clear, 4 pictures 0x68 apart, bytes 2 apart: 0xB16C draws it
- Holes: mask 1, ink 0: open (between legs and arms, the cage)
- See-through effect: no: mask and ink; the default (solid) stands
- Attribute squares: none left: the game colours no cell for a figure
- Figure colours: by picture number; the hero and the three men of the last room share pictures and are told apart by (0x679C)
- Figure colours: by type: man, woman, ball bright green: each is met in one room only, in that room's ink
- Figure colours: by type: mouse bright cyan; bird dark green (reads on white-striped walls and yellow rooms, apart from mouse and things)
- Figure colours: by type: plant bright green: a plant; gem bright magenta: apart from plants and rooms of green (seen beside the woman in room 11); flame and things to take bright yellow
- Items: what can be taken is bright yellow; gems bright magenta in the room; panel icons stay as the original draws them
- Paint names from the start: RECOLOUR (hero, man, woman, mouse, bird, flame, plant, ball, gem, thing), COLOURS, colour_identity, scenery_map (picture numbers of the objects without figure group; walls 23, 45, 46 by room).
- Cells that hide a figure: none. Room 25 has 15 flashing cells at its left edge (column 1): a figure there no longer flashes.
- Controls: menu 1 Kempston, 2 Interface 2, 3 Plus 2/3, 4 keyboard (0xD589 reads by table 0xD5B0); ENTER (key 0x1E) walks backwards, H pauses, R starts again. Read from the code and tried in the simulator; no person confirmed them.
- Hide 0xBC85: the original keeps its figures +0 frames (recording): the copy itself takes a figure away (taken, melted, shut in the cage) and the sprite goes at its end.
- Hide 0xB042: the original keeps its figures +0 frames (recording): the old room's figures go strip by strip with their room.
- Rooms: all 27 of the table visited in the recording, 25 of them again in forced play.
- Clean scenery: possible: the ULA holds the room without figures all the time
- Smooth redesign: rooms do not scroll. Figures move once in four frames; a glide is a possible later option.
- Blitter evaluation: CPU: rows of 10 to 34 dots, a block transfer a row costs its set-up
- Draws 0xB0DD, 0xB12C, 0xB137, 0xB141: buffer to screen, stays, clean room.
- Draws 0xB2F2-0xB354, 0xB37A, 0xB3B7-0xB3FD, 0xB469-0xB50C, 0xB55A-0xB5A9: objects into the buffer: figures: empty there, on Layer 2; furniture, digits, icons: stays.
- Draws 0xB018-0xB01A, 0xBD30-0xBD38: buffer cleared, erases.
- Draws 0xB67B, 0xB6A3: not a picture: the list of objects of the box, behind the buffer, stays.
- Draws 0xB08C-0xB093: colours of a strip, stays.
- Draws 0xD5E7, 0xD5FE: colours of the panel lines, stays.
- Draws 0xD611-0xD63B: menu letters into the buffer, stays.
- Event first start: the menu 0xAFD0: room 2 with the hero comes in strips under the texts; figures with their strips.
- Event menu: figures stand still, on show as in the original; the start redraws lines 168-191 without the texts.
- Event room change: 0xAFDE: 30 strips over about 120 frames, no black; old figures stay until their strip is overwritten.
- Event lost life: none: one energy bar.
- Event game over: 0xAA79: energy gone: all stands for 100 frames, figures on show, then the menu comes in strips.
- Event second game: as the first start (forced: 46 times).
- Event pause: H at 0xAA55: the picture stands, figures stay, no text.
- Event box: none.
- Event pick-up: 0xC61B: the box of the thing is drawn without it; the icon on the panel is an object without flag bit 4 and stays on the ULA.
- Event level end: none.
- Event ending: room 30 (0xAAA5): the bed room with three more men, 10,000 points; play goes on, nothing else is shown.
- Not understood: none. Not reached: the shortcut CAPS SHIFT and SPACE with (0x67FB) set (0xAA78 RST 0, a test switch no code sets in play).
- Biggest risk: the hook's time in boxes with many figures and much furniture.
- Design check list: none: the figures are taken from the object arrays and the order the painter is called in, not from a list read by one place.
- Look moment 1: hall: hero in the doorway, white, solid, cut by its frame; phone, vase yellow.
- Look moment 2: the same: no hole, no square.
- Look moment 3: the same: digits, energy as before.
- Look moment 4: the same: nothing left.
- Design asks: effects, outlines, colour differs, items
- Joystick: none: the game reads Kempston itself (menu 1)
- Pace start: 100-130:2; 200-230:0; 400-459:8; 460-609:7; 700-712:6
- Pace keys: K:RIGHT, K:LEFT, K:UP, K:DOWN
- Pace pass: 0xAA18
- Pace loop: 0xC9FD: not measured: 0xAF99: four pictures of one thing, 3 whole interrupts after each, the game stands still; a window is at most 0.32 frame longer
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9992 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 1 of 3 figure(s), never told from the scenery in the sprite's place and pose (first frame 1013 (build frame 1017) at (95, 90)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: People, animals and things in colours of their own
- New feature: Thin black outline where a figure had none (option)

## Results
- demonstrated (simulator): the first 9,000 frames and frames 98,200-100,400: registers with R, memory, the bare screen, the picture dot for dot but for the outline; every figure on show has its dots.
- Counted, not compared with the original's screen: dots of last columns the original leaves out. A window in which the original paints a figure with two pictures at once (50 in these frames, 372 dots, at most 247 in one) is compared with the same window painted by the original's own code from settled figures. A wrong dot of the original counts as known only until a window covers it; any other dot that differs at the end of a pass is a failure.
- Every place where whole replays had found faults: none left; frames 80,000 to the end (217,855) replayed without a difference.
- Unit cases through the game's own code (all 49 pictures both ways, edges, new rooms, outlines, interrupts, speeds): 18 kinds pass, 22 of 22 broken builds caught.
- Paint: the outline comes off the finished build as paint and gives the option's build byte for byte; a paint map changes pictures and palette only; 12 of 16 entries of each kind are free.
- Looked at, original beside build: twelve moments in nine rooms.
- Seen in an emulator (JNext), beside the plain build: menu, start, first two rooms (before the ring repair).
- Start-up check compares the alternate ROM and every start-up page with the verifier's model.
- Not proven: the whole recording in one run; any board; a file saved before the game's set-up code ran.
- Limit: a mirrored figure cut by the right edge between two bytes is garbled in the original; not met in the first 9,000 frames; the build draws it whole.
- Limit: an outline dot of a figure that stands right beside a window (not in it) may be taken away until that figure is drawn again.
- Limit: where furniture hides part of a figure, a single outline dot can stay beside the hidden part (12 of 4,122 passes). Not cured: trimming costs pace (about 0.006).

## Engine (as built)
- Layer 2 entry = kind x 16 + 1 body, 2 inside, 3 outline (0: the outline put where nothing was, same colour); the other 12 of each kind are free for painting. Defaults are palette bytes (`BODY`), none read from the screen.
- Ring: the line of dots round a window lies on objects that end where the window begins; the game's list for the window lacks them. Does a figure end there (the hook keeps a list of those drawn in the room), or does one come out from under the outline, the game's sort runs once more for the window with its ring (no painting, its bytes put back); a figure placed since then (not by a step on the spot) ends in the ring where its own window ended.
- Paging: the code stands in the alternate ROM from 0x2300 and again, with variables, in a RAM page that is in slot 1 in the fast part only; there slot 0 holds Layer 2 or the second picture, slot 6 the pictures. The ROM is back before game code runs: the game stores to ROM addresses (0xCA06, 0xE0CA) and reads the letters.
- R: the painter's hook leaves 6 fetches more for each object; the copy's hook, which always follows, takes them off before anything reads R (0xD234).

## Pacing measurement
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for memory waits), first 9,000 frames: a window takes 8,376 T in the original, 11,382 T in the build; the most one window was longer: 22,548 T. A turn waits for four interrupts: a usual turn has 111,000 T to spare for its 8,000 T more; turns longer than that run at 0.974 of the speed, all 1,499 turns together, with the game's own catching up through 0x67FA, at 0.984 (0.986 before the ring's second sort). Below 1.00: revisit (the depth sort 0xB6B5 at 28 MHz). JNext: 0.999.
- What a window overran is taken from the waits of the next ones, up to 20,000 T.

## Dependency investigation
As under "Reads its own picture": none.

## Lessons
- [local: a sort that looks at pairs only within the box] worked: the order of figures and furniture is taken for each box from the game's own list, not once for the room; a program of the sort equals the game at all 93,219 boxes.
- [kb lesson.empty-the-graphics-replay-the-recording] worked: figure pictures emptied (ink 0, mask 255) and the whole recording replayed: memory equal.
- [kb lesson.tail-place-needs-no-reader-either] failed: the survey's free place 0x64E3 is used after its 15,000 frames; the scan of the whole recording gives 0x64F1. Warning: check a tail over the whole recording. Cost: none.
- [local: forced play found what the recording did not] failed: the first table drew 8 of 94,310 forced boxes wrong at the clip edges, though the recording had none; the painter's byte steps now serve every object.
- [local: a flag in a page the ROM is filled from] failed: the start-up set "this is the RAM page" before the alternate ROM was filled from that page, so the ROM said the same and the first interrupt took the wrong way; the verifier's model set the flag for itself and never saw it. Now the flag stands where Sinclair's ROM holds 0.
- [local: an entry of 0 used as a name] failed: 'no outline before' was 0, the same as an empty dot, so the outline round a window copied a figure's dots outside it. Check what is written, not only what was there.
- [local: a start inside a replaced instruction] failed: the saved PC was in the build's own jump.
- [local: what an outline covered cannot be worked out later] worked: an outline taken away must give back what stands behind it; one put where nothing was has its own entry (0 of the kind): taking it away brought back a figure's column that no window had painted.
- [local: the ring round a window needs the list of a larger window] worked: a gem's outline, gone on from a thing whose box only touched the window, left three dots of it bare for 332 passes. The verifier holds every dot an outline leaves against the original's own screen.
- [local: figures the build empties in the game's own memory] worked: the file keeps the game's bytes, the start-up maker reads them (figures, holes, the true copy by copy()), and the setup empties them behind the maker; a recipe cannot write where it reads.

## Friction
- reuse: [none: runner and survey]
- retries: [local: own-bytes lines written late, one stop]
- environment: [none: busy shared PC only]
- hand-rolled: [none: preview and dis covered the looks]
- scratch: [none: notes filler only, dropped]

## Technique use
- [none: survey only, no card applied]

## Lesson use
- [none: none read beyond the survey list]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (hooks, engine, unit cases, ten broken builds; the first 9,000 frames).
- 2026-12-28 repair: one dot at a pass end (frame 98,836) after an outline was taken away.
- 2026-12-28 repair: the outline that goes on from an object right beside the window (frame 126,920). Builds: the record.
- 2026-12-31 1.1: the figure pictures and the kept copy of the game's bytes are made at start-up from the player's own copy (about 1 s).
