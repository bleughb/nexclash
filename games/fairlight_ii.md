# Fairlight II, main part (128K, isometric adventure in one ink)

Techniques: `patch.clean-scenery`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B1 built, the short uncounted checks pass; next: the whole recording (engine's verify), pre-check, counted check. Inputs: fairlight_ii.z80 sha256 da6ec0b933cf, one person's recording of 46,487 frames, 70 rooms. Hooks: asm/fairlight_ii_hooks.asm; engine and verifier: nexclash/fairlight_ii.py. Only the main part (indoors) is supported; the first part (outdoors) is a separate load with other pictures.

## Snapshot and start (0b)
- Snapshot code: 13 bytes differ from the file to process and none is a patch, keep: all are operands of instructions the game rewrites (JR distances and AND masks in the two shifted plot routines around 0x6997-0x69F6 and 0x8D8A-0x8F84).
128K; PC 48897 (0xBF01); IM 2, DI, I = 0xBE; up to 26 bytes below the interrupted SP; border 0. Plain: fairlight_ii.nex: tail at 0x60B7 (below the stack, checked safe); 0x5B00-0x5BFF kept (200 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 133/157 chunks of Fairlight II (1986)(Edge, The)(128K)[aka Fairlight - A Trail of Darkness].z80 in the recording's start RAM (85%; needs 64): proved, the recording holds the file to process
- The snapshot waits on a title picture; 7FFD = 0x10 (ROM 1, bank 0), IM 2 with vector at 0xBEFF to 0xBF01 (table not uniform: the bus byte matters).
- Start keys (tested in the simulator from this snapshot): `SPACE` (frames 100-110); the first room is up by frame 450 and a guard reaches the player (LIFE FORCE falls). O, P, Q, A and S each change the figure (turn, step or crouch); the full key layout is not mapped. The recording uses O, S, Q, B, J, X, Z and number keys.

## Suitability and coverage (stage 0)
Moving figures: yes (the player and guards, spiders and other objects in isometric rooms drawn in one ink on one paper). GATE: CHECK (one CALL at 0x7455 not reached; first 15000 of 46487 frames). Clash NONE: the gain is figures in their own fixed colour as sprites and a smoother view.
- Open call 29781 -> 29930 (0x7455 -> 0x74EA): none. the survey reads screen copier from a code signature (read the code), 2232 pixel / 0 attribute bytes; machine search: 266294 frames explored from 5 start(s) (the snapshot; fairlight_ii.rzx frame 13108; fairlight_ii.rzx frame 14308; fairlight_ii.rzx frame 14583; fairlight_ii.rzx frame 14999); nearest code run: 17 bytes away at 29798 (0x7466); prompts answered: 2. Disposition: fallback: the original look is drawn there: it rolls the row of carried things upwards in the panel (read at A1), no figure is on it and nothing of it is patched
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure and object draw 0x7CF4 (record at IX, scratch block at 0x7BD4), called from 0x70D2 region (CALL at 0x8A56, JP at 0x82EA); it writes 84% of pixel bytes to the screen. 0x701A / 0x7034 draws single bytes (OR or XOR, self-chosen) for scenery and text. 0x6CB1 is a byte-code interpreter for game scripts (dispatch table 0x6C31). 0x719D / 0x71A0 runs the object scripts (145 times in 600 frames, about one in 4). IM 2 handler 0xBF01 pages bank 3 and calls 0xC01D, then restores the byte kept at 0xBFFF. Banks 0, 1, 3 paged at 0xC000; screen bank 5 only. No HALT runs in play: the game is not frame paced. LD A,R used as a random number at 0x7E9D. 28 bytes of code are self-modified (plot routines around 0x6997 and 0x8D8A).
- settled at A1: 0x7CF4 moves an object, 0x8A98 draws it; furniture that cannot move is part of the clean room kept at 0xA100-0xB8FF.
- settled at A1: figures are the records with weight (+16 AND 0x1F not 0); masks, depth, main loop 0x8A4E and memory: Patch plan. 0x7455 is one of two ways to roll the list of carried things.

## Patch plan (STANDARD 4-5)
- First questions: clash: none in colours (each room has one ink on one paper), but figures have the room's two colours and get lost in the floor patterns. BASIC: no. Edition: 128K. In play: yes. Relative: fairlight (same maker, a colour picture of every figure on Layer 2 over the untouched room).
- Seen: the whole recording, 46,487 frames, 70 rooms; every window's bytes and every finished picture compared with the design's picture.
- Structure: main loop 0x8A4E: for each of the objects 0x7CF4 (moves it, then JP 0x8A98 draws it if it changed); an object script engine (0x6CB1) runs rooms, texts and panel. One round in 3.4 frames.
- View: lines 24-175, columns 2-29 (limits at 0xC030-0xC035). One colour for the room: black on dark white, or black on dark cyan.
- Scenery: drawn once into 0xA100-0xB8FF (laid out like the screen, address + 0x6100) and copied by 0x6A2F at 0x7552. All furniture that cannot move is in it.
- Records: 20 bytes each at 0x9D90, count at 0x7B73: +0 left x, +1 y counted from below of the top line, +2 width, +3 height, +4/5 picture, +6..+11 place and size in the room, +12 type, +14 state, +16 bits 0-4 weight, bit 5 hidden. Record 0 is the player. Furniture in front of a figure is a record of type 1 or 3 with a mask picture or none.
- Pixel rule: picture (width/8 x height bytes, 1 = black) then its mask (0 = figure). For a window the game makes three pages: 0xBA00 (0 = this figure's dot, things in front taken out), 0xBB00 (1 = a movable thing behind it), 0xBC00 (that thing's picture), and 0xB900 for the window's edges. Dot = the figure's own, else the thing behind, else the clean room. 6,381,921 figure dots and all others: 0 differ.
- Who is who: type 0xC0: state 8 player (also on the carpet 0xEB84, 0xEC92), 5 player in a jump or off the ground (record 0 too, same pictures), 9 guard, 4 skeleton, 0xB troll; 0x80 monk; 0xA0 creeping blob; 0x20, 0x2A, 0x2C things to carry; 0x2D a white patch; 0 with weight: table and lift slab.
- Routine 0x8A98: figure plotter. Evidence: 0x8F5A LD (HL),A
- Routine 0x8C46: back buffer writer. Evidence: 0x8DBC LD (HL),A
- Routine 0x6A2F: screen copier. Evidence: 0x6AB5 LDIR
- Routine 0x67CD: character printer. Evidence: 0x69E8 LD (HL),A
- Routine 0x701A: pixel plotter. Evidence: 0x7034 LD (HL),A
- Routine 0x738E: other. Evidence: 0x7478 LDIR
- Chosen: patch.clean-scenery (routine.display_only_effects true: 0x8F5A LD (HL),A writes what nothing reads; without that loop the room stays clean on the ULA by itself); patch.pace-limiter (hook.faster_than_original true: 0x8F5A LD (HL),A stands in a loop of about 44,000 T that a 28 MHz loop replaces); patch.preserve-r (exec.game_reads_r true: 0x7F0F and 0x7E9D LD A,R). Rejected: patch.display-atomic-switch (one Layer 2 page, each window put right in one go); patch.scratch-redirect (nothing to redirect, the loop is replaced); patch.xor-shadow and patch.xor-overlay-keep-ula (masks, no XOR).
- Decision Layer 2, not sprites: up to 40 x 34 dots, figures cut dot by dot by doors, stairs and each other, and the game hands out just that cut for each window. One Layer 2 page (256 x 192, 8 bits) over the ULA, cut to x 16-239, lines 24-175.
- Design, hooks as built: 0x8AAA (a window begins: its record), 0x8C16 and 0x8B5F (a thing behind, a thing in front: noted), 0x8F01 (the cuts to the view are made: the loop over the lines is replaced), 0x6AC8 (a row of cells of the room copied: Layer 2 wiped there), 0xBF01 (an interrupt inside a hook). The A1 place 0x8E1E was given up: the game's own cutting code in front of 0x8F01 then runs as it is, with its own time and R.
- Design, a line: things behind, then the figure, then the outline of things in front go into a line buffer from ready coloured pictures; the buffer goes to Layer 2 only where page 0xB900 (what stands in front) lets it. What cannot move (type 1, or no weight) only makes holes: the room on the screen has it already.
- Which display lines: the original's loop writes a window from top to bottom in 4,400-89,000 T while the beam runs; Layer 2 is written in one go at half that time.
- replay proof: 13605 pictures, 19747 figures, 0 unexplained (every one of 6,381,921 figure dots by object); changes: 70 rooms, early 0, late 0 by more than one frame (figure lines one frame early 24,195, late 29,185 of 343,908 looked-at, planned times, nothing built); scenes forced: 56 runs of real play from 14 places (27,489 pictures, 36,894 figures, 0 differ), many deaths each followed by a new game, the question `0 to end game`; not reached: the ending (the recording stops in play), rooms the recording does not visit; not understood: none
- Sprite memory: not used.
- Pace: its own run time. Loop time, counted: 290 T a byte (340 with things behind) and 300 T a row, middle 44,051 T, least 4,437 T. Paper count of hook 1: 139 bytes in the middle = 1,112 dots, about 3,000 T with ring, 1,500 T for each thing behind; the rest is waited out by rows, bytes, shift and way (exact counts from the listing). Expected 1.00.
- Interrupts: IM 2, I 0xBE, vector at 0xBEFF -> 0xBF01, music in bank 3, bank put back from 0xBFFF. The loop runs with interrupts on: hook 1 keeps them on, stays in slots 0 and 1 (hook page and one Layer 2 page) and leaves slots 2 to 7 alone; the interrupt runs no ROM. The vector table is not uniform: the finished fairlight has the same trait, see its facts.
- Paging: 0x7FFD by the interrupt (bank 3) and 0x11 in play; 0x6594 calls the ROM routine 0x22B0 for screen addresses, so the ROM is back in slots 0 and 1 when a hook ends.
- R: read at 0x7E9D and 0x7F0F (random turns of monsters): the hook puts R to what the loop would have left, by the same counts as the time.
- Stack: 0x6115-0x6137 in play, one thread; 0x8E0E uses SP to clear pages. Hooks may use the game's stack for a few words, or their own.
- Hook memory: bank 3 0xC9E4-0xFFFF is zeros and untouched but only paged in the interrupt; the hooks live in their own pages. Banks 4, 6 and 7 are never paged. No variables in 0x2000-0x3FFF of a ROM copy.
- Sound: music and effects in the interrupt; the beeper by the ROM at 0x67C8. No hook runs over them.
- Memory scan: bank 1 0xE22C-0xE4D6, 0xDD69-0xDF0B (zeros), 0x7AE9-0x7B6F: never read, written or run in the recording and twelve runs of forced play.
- Reads its own picture: no: whole recording with lines 24-175 emptied after every round: all memory equal at 13,605 places but for left-over bytes under the stack pointer (0x6111-0x6116).
- Build's own bytes: 0x8F1A-0x8F1A: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F19, 0x8F1B-0x8FA6: an operand inside the replaced loop over a window's lines (the shift of the picture), set before every use by code the hook skips with it
- Build's own bytes: 0x8F37-0x8F37: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F36, 0x8F38-0x8FA6: an operand inside the replaced loop over a window's lines (whether things stand behind), set before every use by code the hook skips with it
- Build's own bytes: 0x8F49-0x8F49: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F48, 0x8F4A-0x8FA6: an operand inside the replaced loop over a window's lines (whether the window is cut on the left), set before every use by code the hook skips with it
- Build's own bytes: 0x8F67-0x8F67: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F66, 0x8F68-0x8FA6: an operand inside the replaced loop over a window's lines (whether it is cut on the right), set before every use by code the hook skips with it
- Build's own bytes: 0x8F84-0x8F84: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F83, 0x8F85-0x8FA6: an operand inside the replaced loop over a window's lines (whether things stand behind, second place), set before every use by code the hook skips with it
- Nearest finished game: fairlight (Layer 2 over the untouched ULA). Different here: the clean room exists at 0xA100, so figures leave the ULA altogether and get a colour by kind.
- Default 1: met: figures are solid, on Layer 2 in place of hardware sprites, for the reason above.
- Default 2: met: rooms, fixed furniture, frame and panel stay on the ULA.
- Default 3: met: the game's own cuts for each window.
- Default 4: not covered: on purpose: the black lines stay, the light inside of each moving kind has one fixed colour, because black on dark white figures are hard to find in the dithered rooms (compared original beside build). Things, furniture, table and slab as the original. NXC option `Black and white figures` gives the original's look (palette bytes only).
- Default 5: met: see Hide and Event.
- Player colour: game ink 0, bright 0: black lines, as the original; the light inside bright yellow: the easiest to find on the grey and the cyan walls of dark white, bright white and bright yellow (dark white melts into the walls, bright white is weaker on the grey floor)
- Player figure: frame 151, 62,124-85,154: the player in the cyan first room
- Figure outline: mask: 1 pixel, above, below, left and right of the figure's mask, not over things in front; bright white round the six moving kinds (dark white and the kind's own colour separate the black lines from the dithered walls less), dark white round things and furniture. NXC option `No figure outlines`; it and `Black and white figures` turn each other off (both change the outline entries)
- See-through effect: no: masks; 0x701A draws room lines, not figures
- Attribute squares: none: figures never write colours
- Figure colours: by type: player bright yellow: clearest of the three tried on grey and cyan walls
- Figure colours: by type: guard red: a colour of the game's frame, clear on grey and cyan, unlike the player beside him
- Figure colours: by type: skeleton bright white: bones are white and its black ribs read best so (judged on its picture over captured walls)
- Figure colours: by type: troll green: a frame colour, clear on both walls, the black body stays readable (judged on its picture over captured walls)
- Figure colours: by type: monk magenta: a frame colour; the lines of the habit show on it, not on blue
- Figure colours: by type: blob blue: a frame colour nobody else wears; the blob is mostly black, the colour is its rim
- Figure colours: by type: item, patch, slab, table, furniture dark white: as the original, part of the room's look
- Paint names from the start: RECOLOUR (player, guard, skeleton, troll, monk, blob, item, patch, slab, table, furniture), COLOURS, colour_identity, scenery_map (the screen's cells)
- Items: things to carry are records like the figures; they keep the original's dark white and black; in the panel they stay as they are
- Controls: the recording uses O, S, Q, B, J, X, Z and the number keys. Read from the code and the recording, no person confirmed them.
- Hide 0x6A2F: the original keeps its figures +0 frames (recording): they stand still while the next room is drawn out of sight, then go with the copy, 116,000 T from top to bottom; hook 4 follows it.
- Beam 0x6A2F: any line, as in the original.
- Texts over the window: none; texts are in the panel, lines 0-23.
- Cells that hide a figure: none; doors and stairs cut by mask, not by colour.
- Rooms: 70 room copies in the recording.
- Clean scenery: possible: the game keeps the clean room at 0xA100, and the ULA stays clean once the loop no longer writes
- Smooth redesign: flagged: figures step 2 dots, about 15 rounds a second; in-between places are a later project of its own.
- Blitter evaluation: not needed: windows are small and mostly mixed dots; the CPU at 28 MHz has twelve times the time it needs
- Draws 0x8F5A, 0x8FA0: the figure's window to the screen, Layer 2 in place of a sprite.
- Draws 0x6770: colour of a character, stays.
- Draws 0x69E8, 0x6A16: characters and carried things in the panel, stays.
- Draws 0x6AB5, 0x6B1F: the new room and its colours to the screen, stays.
- Draws 0x6D4A, 0x6D80: panel cells cleared, stays.
- Draws 0x6F6D, 0x6FD2: fill walls and floors with their patterns while a room is built, stays.
- Draws 0x7034: lines of the room, stays.
- Draws 0x743D, 0x7478, 0x74CA, 0x750A: the row of carried things rolls, stays.
- Draws 0x8B6F, 0x8BC2-0x8BC9: list of things behind, no picture, stays.
- Draws 0x8D48-0x8D5C, 0x8DBC, 0x8DE2: masks of the window into 0xBA00-0xBC00, stays, read by hook 1.
- Draws 0x8E13-0x8E17: clears those pages, stays.
- Draws 0x8F0F: window edges into 0xB900, erases (part of the replaced loop).
- Draws 0x74FE: fills the roll's edge row, stays.
- Draws 0xBF01-0xBF06: interrupt saving registers, no picture, stays.
- Draws 0xC01E-0xC024, 0xC140-0xC1CD, 0xC233, 0xC332, 0xC350-0xC36A, 0xC381, 0xC398: music player's own memory, stays.
- Rewritten in the drawing code: 0x8D8A, 0x8D9C, 0x8DAD, 0x8DC1: untouched, that part runs on; 0x8F1A, 0x8F37, 0x8F49, 0x8F67, 0x8F84: replaced loop; 0x6997, 0x69A9, 0x69B1, 0x69BB, 0x69C6, 0x69CF, 0x69D7, 0x69DA, 0x69E4, 0x69E6, 0x69EF, 0x69F6, 0x6A07, 0x6A0F, 0x6A14: character printer, untouched.
- Event first start: title picture, frame and panel, then the first room by 0x6A2F; Layer 2 is clear from the start.
- Event menu: none; SPACE leaves the title.
- Event room change: 0x6A2F: hook 4 wipes with the copy. The colours of a cyan room come after its dots (0x6B1F), as in the original.
- Event lost life: one life: LIFE FORCE counts down to 0, player and guard stand still where they are (state 8, no picture of their own), 60 to 80 frames later the first room is copied.
- Event game over: as lost life; LIFE FORCE shows 99 again before the room changes, the figures stay until 0x6A2F.
- Event second game: reached by force many times: the first room again, same code.
- Event pause: not seen.
- Event box: `0 to end game` and other texts stand in the panel.
- Event pick-up: the record gets hidden (+16 bit 5) and its window is drawn without it.
- Event level end: none.
- Event ending: not reached: the recording stops in play.
- Not reached: the ending, rooms the recording does not visit. Not understood: none.
- Biggest risk: the wait and R must be counted exactly for every shift, width and way of the replaced loop, with interrupts on.
- Design asks: effects, outlines, colour differs
- Joystick: none: the game reads Kempston itself (0x7C0D IN A,(0x1F) when bit 3 of its flag byte at IY+6 is set)
- Pace start: 100-110:SPACE
- Pace keys: O
- Pace pass: 0x8A69
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## New features
- New feature: Thin light outline round people and things (option)
- New feature: No more loose dots left behind by moving figures

## Results
- demonstrated (simulator), this build: the first 5,500 frames of the recording: 2,360 windows, 1,411 passes, 214 rows of room copies, 795,883 dots of figures, 39,381 dots of things behind and 155,841 dots under things in front: registers, R, memory, time and every dot of Layer 2 as the original's masks and its new screen ask; no figure without its picture at the end of any pass.
- Unit cases through the game's own code: all 56 ways through the replaced loop (width, shift, cuts, things behind) that the two parts' recordings ran, at four heights each: R exact, time worked out to 3 T; all 65 pictures, 36 of them turned round too; hidden figure, long steps, a thing that comes in front, full lists, room rows, ink = paper, speeds, an interrupt at 24 places. 11 broken builds caught.
- Looked at, original beside build: ten moments of the first 5,400 frames (cyan room, door frames in front, stairs, monk, table, slab, white patch).
- Not proven: the rest of the recording (41,000 frames); any emulator or board; the first part of the game; a fade to ink = paper in play (never seen, unit case only); a figure of the same kind as the one in front of it keeps old dots there.

## Engine (as built)
- Pictures: 65 of the game's pictures stand ready coloured with a margin of one dot; a byte of the game's own picture tells at each window which way round the set stands (0x7C1C-0x7CC3 turns whole sets in place), so no orientation is kept. A picture outside the table is not drawn and fails the check.
- Colours: Layer 2 entry = kind x 16 + 1 body, 2 lines, 3 outline; the other 12 of each kind are free for painting; the default colours are palette bytes (`BODY`, `OUTLINE` in the engine), none read from the screen.
- Rests: a step longer than the window's margin, or a thing that comes in front, leaves old dots in the original. The build keeps each record's last place and takes its own dots away.
- Time: the loop's T states come from its own values (bytes, shift, cuts, things behind, lines, thirds of the screen); the fast part's time is estimated by things, lines and bytes; the rest is waited out in rounds of 32 T, what is over or missing goes to the next window. A room's wipe (up to 33,000 T) is made good in the next windows.
- R: set so that it is exactly the original's behind every hook. An interrupt inside the fast part adds its fetches only on the original: that moment differs, as it does with any other moment of play.
- Paging: the code stands in the alternate ROM from 0x2300 and again, with its variables, in a RAM page that is in slot 1 only in the fast part. The interrupt handler writes 0x7FFD, which puts the ROM back in slots 0 and 1: hook 0xBF01 restores both pages and the speed when it interrupted the fast part.
- The lists of things stand in bank 1 at 0xE22C (64 bytes the game never touches). Start-up tail: 0x7AE9-0x7B6F, dead bytes; 0x5B00-0x5BFF is kept.

## Pacing measurement
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for memory waits), first 5,500 frames: all windows and room rows together run at 1.002 of the original's speed. The speed test on an emulator is still to run.

## Dependency investigation
The A1 run emptied lines 24-175 after every round over the whole recording: all memory equal. The game reads its clean room (0xA100), never the screen.

## Lessons
- [local: same check behaviour as on another game of this batch] worked: listing the differing bytes against the survey self-modifying list before the code check showed all 13 are rewritten operands, so the recording was kept without a second survey.
- [local: particular to a game whose logic is a script interpreter] failed: the obvious main loop address is a script interpreter run many times a frame; counting how often each CALL target runs was needed to pick a pace pass.
- [local: this game's own window pages, the card has the rule] worked: when a game keeps the clean room in a buffer and builds masks for each window, only its last loop has to go; the room on the ULA is then clean by itself and the masks tell every dot's owner.
- [local: this game's windows of three dots of margin] failed: copying the game's windows one for one left coloured spots: a figure that moved further than the window's margin leaves a rest, hardly seen in the original's one ink, but bright in colour. Look for rests before copying windows.
- [local: how this game stores its masks, 0 is the figure] failed: the masks were read the wrong way round at first; the picture sheet with mask colour showed it at once.

- [local: a hook place, the idea is general] worked: hooking behind the game's own clipping code instead of in front of it kept that code's time and R as they are and left one closed formula for the loop. Cost: none
- [local: this game's pages of masks] worked: pictures ready coloured plus the one mask page of things in front were enough; the pages of things behind serve the check as an independent truth
- [local: seen only by a count at the end of each pass] failed: old dots of a figure stayed where a thing had come in front of it since; every single window was right. Warning: also ask at the end of a pass whether a figure stands where its dots are. Cost: one build
- [local: the number of pictures of this game] failed: one factor for a table of 256 places without two pictures on one place does not exist for 65 pictures; stepping on to the next place does. Cost: minutes

## Friction
- reuse: [none: a new game with no engine]
- retries: [local: the form of this engine's own bytes lines] one stop of the free pre-check, no attempt lost
- environment: [none: no workaround was needed]
- hand-rolled: [local: a side-by-side picture sheet from the verifier's states; not kept]
- scratch: [none: scratch scripts were dropped]

## Technique use
- patch.clean-scenery: used
- patch.pace-limiter: used
- patch.preserve-r: used
- patch.restore-speed: used

## Lesson use
- [none: no shared lesson was asked for by the build]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (hooks, engine, unit cases, 11 broken builds caught, first 5,500 frames compared; no counted check yet).
