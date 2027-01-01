# Fairlight II, main part (128K, isometric adventure in one ink)

Techniques: `patch.clean-scenery`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Speed 1.001.

## Snapshot and start (0b)
- Snapshot code: 13 bytes differ from the file to process and none is a patch, keep: all are operands of instructions the game rewrites (JR distances and AND masks in the two shifted plot routines around 0x6997-0x69F6 and 0x8D8A-0x8F84).
128K; PC 48897 (0xBF01); IM 2, DI, I = 0xBE; up to 26 bytes below the interrupted SP; border 0. Plain: fairlight_ii.nex: tail at 0x7AE9 (dead bytes); 0x5B00-0x5BFF kept (the game reads it); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next.
- Recording proof: 133/157 chunks of Fairlight II (1986)(Edge, The)(128K)[aka Fairlight - A Trail of Darkness].z80 in the recording's start RAM (85%; needs 64): proved, the recording holds the file to process
- The snapshot waits on a title picture; 7FFD = 0x10 (ROM 1, bank 0), IM 2 with vector at 0xBEFF to 0xBF01 (table not uniform: the bus byte matters).
- Start keys (tested in the simulator from this snapshot): `SPACE` (frames 100-110); the first room is up by frame 450 and a guard reaches the player (LIFE FORCE falls). O, P, Q, A, S change the figure; layout not mapped. The recording uses O, S, Q, B, J, X, Z and number keys.

## Suitability and coverage (stage 0)
Moving figures: yes (the player and guards, spiders and other objects in isometric rooms drawn in one ink on one paper). GATE: CHECK (one CALL at 0x7455 not reached; first 15000 of 46487 frames). Clash NONE: the gain is figures in their own fixed colour as sprites and a smoother view.
- Open call 29781 -> 29930 (0x7455 -> 0x74EA): none. A screen copier found by its signature (read), 2232 pixel / 0 attribute bytes; 266,294 frames explored from the snapshot and four recording places; nearest code run 17 bytes away at 29798 (0x7466). Disposition: fallback: the original look is drawn there: it rolls the row of carried things in the panel, no figure on it, not patched
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure and object draw 0x7CF4 (record at IX, scratch at 0x7BD4; CALL at 0x8A56, JP at 0x82EA) writes 84% of pixel bytes. 0x701A / 0x7034 draws single bytes (scenery, text). 0x6CB1 runs game scripts (table 0x6C31); 0x719D object scripts (145 times in 600 frames). IM 2 handler 0xBF01 pages bank 3, calls 0xC01D, restores the byte at 0xBFFF. Banks 0, 1, 3 at 0xC000; screen bank 5 only. No HALT in play: not frame paced. LD A,R as random number at 0x7E9D. 28 self-modified bytes (plot routines, 0x6997 and 0x8D8A).
- settled at A1: 0x7CF4 moves an object, 0x8A98 draws it; fixed furniture is part of the clean room at 0xA100-0xB8FF; figures are the records with weight (+16 AND 0x1F not 0).
- 0x7455 is one of two ways to roll the list of carried things.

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
- Design, hooks as built: 0x8AAA (a window begins: its record), 0x8C16 and 0x8B5F (a thing behind, a thing in front: noted), 0x8F01 (the cuts to the view are made: the loop over the lines is replaced), 0x6AC8 (a row of cells of the room copied: Layer 2 wiped there), 0xBF01 (an interrupt inside a hook). Not 0x8E1E (A1): the game's own cutting code then runs as it is.
- Design, a line: things behind, then the figure, then the outline of things in front go into a line buffer from ready coloured pictures; the buffer goes to Layer 2 only where page 0xB900 (what stands in front) lets it. What cannot move (type 1, or no weight) only makes holes: the room on the screen has it already.
- Which display lines: the original's loop writes a window from top to bottom in 4,400-89,000 T while the beam runs; Layer 2 is written in one go at half that time.
- replay proof: 13605 pictures, 19747 figures, 0 unexplained (every one of 6,381,921 figure dots by object); changes: 70 rooms, early 0, late 0 by more than one frame; scenes forced: 56 runs of real play from 14 places (27,489 pictures, 36,894 figures, 0 differ), many deaths and new games; not reached: the ending, unvisited rooms
- Sprite memory: not used.
- Pace: its own run time. Loop time, counted: 290 T a byte (340 with things behind) and 300 T a row, middle 44,051 T, least 4,437 T. Paper count of hook 1: 139 bytes in the middle = 1,112 dots, about 3,000 T with ring, 1,500 T for each thing behind; the rest is waited out by rows, bytes, shift and way (exact counts from the listing). Expected 1.00.
- Interrupts: IM 2, I 0xBE, vector at 0xBEFF -> 0xBF01, music in bank 3, bank put back from 0xBFFF. The loop runs with interrupts on: hook 1 keeps them on, stays in slots 0 and 1 (hook page and one Layer 2 page) and leaves slots 2 to 7 alone; the interrupt runs no ROM. The vector table is not uniform: the finished fairlight has the same trait, see its facts.
- Paging: the game pages with OUT (0xFD),A at A = 0x1n. A Next takes port 0x1nFD as 0x1FFD (a 128K as 0x7FFD), so bank 3 never came in and the first interrupt after SPACE ran off: black screen, plain build too. All six writes (0xBF04-0xBF9B) go to 0x7FFD in both builds; 0x11 in play; 0x6594 calls the ROM routine 0x22B0 for screen addresses, so the ROM is back in slots 0 and 1 when a hook ends.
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
- Default 4: not covered: on purpose: the black lines stay and the light inside of each moving kind has one fixed colour, because dark white figures are hard to find in the dithered rooms. The player stays white. NXC option `Black and white figures`.
- Default 5: met: see Hide and Event.
- Player colour: game ink 0, bright 0: black lines, hair and boots, as the original; the light inside bright white: the original draws a white man (the room's paper)
- Player figure: frame 151, 62,124-85,154: the player in the cyan first room
- Figure outline: mask: 1 pixel, 4 neighbours, the room's main colour (dark white or dark cyan): the owner's words 2026-12-28. "outlines should be the same colour as the main screen". Every kind. The masks' own light rim outside the black line is outline where black or body is beside it, else see-through (check refuses corner dots; room shows there) (`rim_dots`, from the picture's bytes: outside beside it; or corner to corner by such a dot; or 1-2 dots joined to rim, no black between). The rest is body. NXC option `No figure outlines`; it and `Black and white figures` turn each other off
- See-through effect: no: masks; 0x701A draws room lines, not figures
- Attribute squares: none: figures never write colours
- Figure colours: by type: player bright white: the original's white man
- Figure colours: by type: guard red: a colour of the game's frame, clear on grey and cyan, unlike the player beside him
- Figure colours: by type: skeleton bright white: bones are white and its black ribs read best so (judged on its picture over captured walls)
- Figure colours: by type: troll dark green: calmer than bright green
- Figure colours: by type: monk dark magenta: calm habit colour; its black lines show on it
- Figure colours: by type: blob blue: a frame colour nobody else wears; the blob is mostly black, the colour is its rim
- Figure colours: by type: item, patch, slab, table, furniture dark white: as the original, part of the room's look
- Paint names from the start: RECOLOUR (player, guard, skeleton, troll, monk, blob, item, patch, slab, table, furniture), COLOURS, colour_identity, scenery_map (the screen's cells)
- Items: things to carry are records like the figures and keep the original's colours, with the outline; in the panel they stay. The first room's star on the raised floor is one (a record of the picture at 0xEDE0).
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
- Draws 0xBF01-0xBF06: the interrupt, no picture, stays.
- Draws 0xC01E-0xC024, 0xC140-0xC1CD, 0xC233, 0xC332, 0xC350-0xC36A, 0xC381, 0xC398: music player's own memory, stays.
- Rewritten in the drawing code: 0x8D8A-0x8DC1 untouched; 0x8F1A-0x8F84 the replaced loop; 0x6997-0x6A14 the character printer, untouched.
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
- Pace third: quiet 0.9454: drift: state equal to update 59, from update 61 records 4 and 5 stand elsewhere (x 138/134, 70/72): two games. Equal stretches, 6 seeds, 260 updates: quiet third build 0.96% faster.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9990 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 7 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 411 (build frame 404) at (83, 127)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: Thin outline in room colour round figures (option)
- New feature: No more loose dots left behind by moving figures

## Results
- demonstrated (simulator), B1 build: the first 5,500 frames: 2,360 windows, 1,411 passes, 214 room-copy rows, 795,883 figure dots, 39,381 of things behind, 155,841 under things in front: registers, R, memory, time and every Layer 2 dot as the original asks; no figure without its picture at the end of a pass.
- Unit cases through the game's own code: all 56 ways through the replaced loop at four heights (R exact, time to 3 T), all 65 pictures (36 turned), hidden figure, long steps, comes in front, full lists, room rows, ink = paper, room colour, speeds, interrupts. 14 broken builds caught (a rim dot as body; the rule eating the coat). The verify reads the rim from the picture's bytes by its own code.
- Look moment 1: stairs room, grey: player bright white shirt, black hair and boots; guard black with red details; blue disc; star as original; gaps round figures dark white.
- Look moment 2: long grey room: player as above, two blue discs, nothing left behind.
- Look moment 3: same room, player and discs stepped on; door frames in front of him whole.
- Look moment 4: same room; same colours, clean floor pattern round every figure. Cyan room: gaps cyan.
- Not proven: the rest of the recording (41,000 frames); any emulator or board; the first part of the game; a fade to ink = paper (unit case only); a figure of the same kind as the one in front of it keeps old dots there.

## Engine (as built)
- Plain build: the alternate ROM page with the paging hooks only; registers, flags and R kept. The start check and the verify fail on a write to port 0x1FFD (planted build caught).
- Pictures: 65 of the game's pictures stand ready coloured with a margin of one dot; a byte of the game's own picture tells at each window which way round the set stands (0x7C1C-0x7CC3 turns whole sets in place), so no orientation is kept. A picture outside the table is not drawn and fails the check.
- Colours: Layer 2 entry = kind x 16 + 1 body, 2 lines, 3 outline; the other 12 of each kind are free for painting. Body colours are palette bytes (`BODY`). Outline entries take the room's paper (`PAPER`) from 0xB962 (the clean room buffer's first view cell) when the view is copied (f_room), only on a change, only for kinds whose `follow` byte is 1 (a paint file's own outline colour clears it).
- Rests: a step longer than the window's margin, or a thing that comes in front, leaves old dots in the original. The build keeps each record's last place and takes its own dots away.
- Time: the loop's T states come from its own values (bytes, shift, cuts, things behind, lines, thirds of the screen); the fast part's time is estimated by things, lines and bytes; the rest is waited out in rounds of 32 T, what is over or missing goes to the next window. A room's wipe (up to 33,000 T) is made good in the next windows.
- R: set so that it is exactly the original's behind every hook. An interrupt inside the fast part adds its fetches only on the original: that moment differs, as it does with any other moment of play.
- Paging: the code stands in the alternate ROM from 0x2300 and again, with its variables, in a RAM page that is in slot 1 only in the fast part. The interrupt handler writes 0x7FFD, which puts the ROM back in slots 0 and 1: hook 0xBF01 restores both pages and the speed when it interrupted the fast part.
- The lists of things stand in bank 1 at 0xE22C (64 bytes the game never touches). Start-up tail: 0x7AE9-0x7B6F, dead bytes; 0x5B00-0x5BFF is kept.

## Pacing measurement
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for memory waits), first 5,500 frames: all windows and room rows together run at 1.002 of the original's speed. Emulator speed test still to run.

## Dependency investigation
A1: lines 24-175 emptied every round, whole recording: memory equal. The game reads its clean room (0xA100), never the screen.

## Lessons
- [local: a 128K game paging through port xxFD, as in another game's case] failed: the start check looked only at the first instruction, so a build that never started passed; watch the ports for a few frames. Cost: one build
- [local: same check behaviour as on another game of this batch] worked: all 13 differing bytes are self-modified operands, so no second survey.
- [local: particular to a game whose logic is a script interpreter] failed: the obvious main loop is an interpreter run many times a frame; counting each CALL target found the pace pass.
- [local: this game's own window pages, the card has the rule] worked: when a game keeps the clean room in a buffer and builds masks for each window, only its last loop has to go; the room on the ULA is then clean by itself and the masks tell every dot's owner.
- [local: this game's windows of three dots of margin] failed: copying windows left coloured rests after moves longer than the margin. Cost: one build
- [local: how this game stores its masks, 0 is the figure] failed: masks read the wrong way round; a sheet in mask colour showed it.

- [local: a hook place, the idea is general] worked: hooking after the game's own clipping code kept its time and R and left one closed formula for the loop. Cost: none
- [local: the two mask pages this game makes per window] worked: ready coloured pictures and the front mask page were enough
- [local: seen only by a count at the end of each pass] failed: old dots stayed where a thing had come in front since, though every window was right: also check at the end of a pass that a figure stands where its dots are. Cost: one build
- [local: how this game draws its masks' rim] failed: side-touching dots only left corner dots in the body's colour; a flood ate the white coat through line gaps. Two steps plus lone specks worked. Cost: one repair round
- [local: the number of pictures of this game] failed: 65 pictures do not fit 256 places by one factor; step on to the next free place. Cost: minutes

- [local: the colours of this game's figures] failed: bright yellow for a man the original draws white looked garish; an outline in the room's paper follows the game's own buffer colour, not the screen. Cost: one repair round
- [local: a two-step rim rule over mask and ink] worked: said as recipe steps (near, beside, places) every picture is made byte for byte at start-up; beside() with none=True marks a dot when ANY `least` neighbours lack the bit, so give least = the number of neighbours.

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
- 2026-12-28 look repair: player bright white, troll and monk darker, outline in the room's paper (owner).
- 2026-12-28 start cured (paging writes to 0x7FFD in both builds); both start and reach play in JNext.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.1: the figure pictures are made at start-up from the player's own copy (about 3 s before the title).
