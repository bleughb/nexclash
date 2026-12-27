# Enigma Force (128K, icon-driven sci-fi action adventure in a side-view ship)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Inputs: enigma_force.z80 (the recording's start state), enigma_force.rzx (a person's, 38261 frames). Hooks: asm/enigma_force_hooks.asm; engine and verifier: nexclash/enigma_force.py. Program to process: MD5 5a5b3544d3bdeb4780b104f796cc81f4.

## Snapshot and start (0b)
128K; PC 63109 (0xF685); IM 2, DI, I = 0x80, vector 0x80FF -> 0xE0E0 (table of 257 equal bytes); up to 30 bytes below the interrupted SP; border 0. Start-up tail at 0x71B7, put back in every build (Engine, as built); 0x5B00-0x5BFF kept (the game reads it).
- Recording proof: 160/164 chunks of game.z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process
- Start (tried in the simulator from the start state): a controls menu (1 keyboard, 2 Kempston, 3 Protek, 4 Sinclair, 5 Fuller, 0 select); 1 then 0 leads to the intro messages.
- 7FFD: bank 0 at 0xC000, screen bank 5; the survey saw no bank paged in and no screen switch over the frames surveyed.

## Suitability and coverage (stage 0)
- Moving figures: yes (the crew and their enemies in the view; a pointer on the icon panel).
- GATE: CHECK - 1 CALL site(s) to these routines, in code that ran, were never reached (survey.md).
- Open call 41502 -> 36254 (0xA21E -> 0x8D9E): none. attribute-only: draws no pixels; machine search: 453109 frames explored from 5 start(s); nearest code run: 4 bytes away at 41506 (0xA222); prompts answered: 19. Disposition: entry 0xA21E CALL 0x8D9E: the caller gives the colour in E (0xA21D LD E,(HL)) and nothing else, as the calls that ran do; the hook stands inside the routine (0x8DA0), so every caller meets it
- Decision: suitable (the view is one ink: four heroes, their enemies and the room share one colour; the gain is telling them apart)

## Observations (basis; scope: this recording)
- corrected at A1: the game runs in a main loop (0x826E); the IM 2 handler 0xE0E0 does pointer, panel scroll, the copy 0xA426 and sound. Survey's text: observed: the whole game runs from the IM 2 handler (every screen writer's caller is the handler); 0xA92x builds the view into a back buffer at 0xF600 from a 28 x 8 cell map at 0xFE00 and 8x8 tiles from 0xE564; 0xA6B8-0xA8xx write shifted AND/OR masked rows into the same buffer (figures, inferred from the mask form); 0xA426 copies the buffer to the screen (64 lines, 28 bytes wide, addresses from a table through SP); 0xA4F5 and 0xA47F copy the icon panel; 0x8DEF is a XOR plotter writing the screen, called from 0xE10D; 0x8D9E writes attributes; 0xB22F prints characters. 38 self-modified bytes, 1 opcode (0x8754). Survey clash 2.2 % of frames, worst 72 cells.
- inferred: 0x8DEF draws the panel pointer; the figures to convert are composed by the masked writers around 0xA6B8-0xA8xx, above the background copy.
- observed at A1: the figure list is 0x8101 (6 records), its drawer 0xA89C; see the patch plan.

## Patch plan (STANDARD 4-5)
- First questions: clash: people, beams and room are one ink (the colour of the hero you steer) on black: up to six people in the same suit melt into one tangle; telling them apart is the gain. BASIC: no. Edition: the file's, 1985, a 48K program in a 128K snapshot (7FFD never written in the recording). In play: yes.
- Nearest finished game: contact_sam_cruise (figures in the game's own depth order on a Layer 2 picture over the ULA). Different here: no scroll, nothing of the room ever stands in front of a figure, and the whole view is made anew in a buffer and shown by one copy.
- Structure (read in code, proved by the replay): view buffer 0xF600, 32 bytes x 64 rows, 28 bytes shown at x 16-239, y 8-71. People: 6 records of 25 bytes at 0x8101: +0 who (bits 0-5; 0xFF empty), +0x11 bit 7 to draw, then 7 bytes for the plotter: +0x12 picture table, +0x14 picture (bit 7 turned round), +0x15 x, +0x16 depth, +0x17 buffer address. Who: 0-3 the heroes, 4 Zoff, 5 up the enemies. The steered hero is (0x876F).
- Shots: 6 records of 11 bytes at 0xB3DC; a blast 16 x 16 at each end (0xB781) and a beam of 2-dot pieces between, drawn 1/2/3 parts by depth among the people.
- A pass (main loop 0x826E): room from the 28 x 8 map 0xFE00 into the buffer (0xA8FA, tiles 0xE564 or 0xE1B4), people step (0xA95D), doors into the map (0xACA8), shots (0xB41E), people and shots drawn from far to near (0xA89C), bit 4 of 0xE16F set: the next interrupt that has no panel scroll to do copies the view (0xE158 CALL 0xA426). One pass in 4 to 5 frames.
- A picture: table entry of 6 bytes (ink, mask, routine). 0xA651: 24 x 32 dots; 0xA7A3: 16 x 32; 0xA78F: 16 x 16. Dots become (screen OR ink) AND mask: a mask dot 0 is black body, also over the room.
- Routine 0xA636: figure plotter. Evidence: 0xA6C8 LD (HL),A; it jumps through the picture table to 0xA651, 0xA7A3 or 0xA78F (0xA807 LD (HL),A), which nothing else enters
- Routine 0xA8FA: back buffer writer. Evidence: 0xA925 LD (DE),A
- Routine 0xA426: screen copier. Evidence: 0xA433 LDI
- Routine 0x8D9E: attribute writer. Evidence: 0x8DA5 LD (HL),E
- Routine 0xA222: character printer. Evidence: 0xA273 LD (DE),A
- Routine 0xB22F: character printer. Evidence: 0xB241 LD (DE),A
- Routine 0xA29E: rectangle filler. Evidence: 0xA2A7 LD (HL),A
- Chosen: patch.restore-speed (hooks run at 28 MHz and give the caller's speed back); patch.display-atomic-switch (the figure picture is made on a hidden page and shown right after the copy 0xA426). Rejected: patch.preserve-r (no LD A,R ran); optimise.pattern-cache (no sprites); patch.xor-overlay-keep-ula (the only XOR draws are the panel's pointer and icons, which stay).
- Decision Layer 2, not sprites: a beam passes behind one person and in front of the next, up to 17 blasts and 6 people in one picture, clipped at the window; drawing in the game's own order gives all of it without a rule of our own.
- Design, a pass: the buffer gets the room only. 0xA636 is replaced for its three callers: the ready picture goes on the hidden Layer 2 page at the same place. The beam's two loops (0xB6E8, 0xB737) put their dots there too. After the copy (0xA473) the pages change places; the page now hidden is cleared where its things stood (at 0xA89E or 0xF232, before the first plot).
- Design, end of the figures: 0x8D9E colours the view cell row by cell row. A row with ink = paper (E = 0x09 at 0xA131 before the report page; every ninth colour of the big flash 0x7D44) hides its figures: Layer 2's window starts below that row; a row with ink unlike paper brings them back, until 0xA29E clears the view: then the shown page is empty until the next copy.
- Default 1: every person and shot of 0xA636 (callers 0xA8F5, 0xB7E0, 0xF254) and every beam is shown in its own colour, on Layer 2 in place of hardware sprites, for the reason above
- Default 2: met: rooms, doors, things on the floor, panel, pointer, texts stay on the ULA; the screen holds the room without its people
- Default 3: met: the original's order, because the picture is made in the game's own order (each pass compared)
- Default 4: met: one fixed colour per person: the four heroes the game's own inks of the view, brightness included (see Player colour); the others have none of their own in the game: Zoff bright magenta; enemies 5-6 bright white, 7-14 bright yellow, 15 up dark magenta (even) or bright green (odd), so that none is a hero's double. Beams and blasts bright white
- Default 5: figures stay as long as the original shows them: they change only at the copy, at a cell row whose ink becomes its paper, and at 0xA29E
- Hide 0xA131: the original keeps its figures +0 frames (recording): CALL 0x8D9E with ink = paper before the report page; the hook goes with each cell row, no line early or late
- Hide 0xA134: the original keeps its figures +0 frames (recording): CALL 0xA29E clears dots that are invisible already
- See-through effect: no: the masks blank the body (0xA6C6 AND B); the XOR draws of the survey (0x8E2B, 0x8E2F, 0x8EB2) are the panel's pointer
- Player colour: game by level: the game gives each hero a colour of his own: 0x9A78 holds 42 05 04 06, read at 0xA21D for the view: red (ink 2, bright), cyan (ink 5), green (ink 4), yellow (ink 6), these three not bright; his portrait has the same (panel table 0x81EE). He keeps it, steered or not; dark white for the steered one is an NXC option
- Player figure: frame 9044, 68,28-76,59: the record whose number is in 0x876F, alone in the room, the one the keys move
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all; a dot of the game's mask stays only inside the figure (closed in by it and its outline) or right beside a lit dot; lit dots without a black neighbour get one
- Mask used: the game's own, holes open as in the original, without its wide edge and corner dots: the room shows there
- Figure mask: red hero frame 2956 10,3-29,14 body: the box is the look's region between the red hero and the green one, who touch; the 4 sprite pixels (81,37) (82,37) (81,38) (82,39) of frame 2956 are the green hero's own dots, in his colour, beside the rest of him. The original has them black under the red hero's wide mask edge, which this build leaves out. No gap of the red hero is filled.
- Figure colours: by who (+0 of the record; at 0xA8F5 HL = record + 0x19), and 0x876F for the steered one; in the ending (0xF254) by the picture table: 0xBAAE red, 0xC499 cyan, 0xC295 green, 0xCB71 yellow
- Attribute squares: none: the view has one colour for all its cells
- Items: things on the floor are cells of the map (0x843F), they stay in the room's colour; icons keep their colours
- Paint names from the start: RECOLOUR (steered, hero_red, hero_cyan, hero_green, hero_yellow, zoff, enemy_white, enemy_yellow, enemy_magenta, enemy_green, shot), COLOURS, colour_identity, scenery_map (rooms 0-54 by 0x8770, tiles 0xE564 / 0xE1B4)
- NXC options: no outline; steered hero white; black box figures (entry 19 without its proper mask); original look. Each name has its own Layer 2 palette entry, so an option changes the palette only.
- Clean scenery: possible: the buffer without the plots is the clean room; the whole recording runs on alike with the figures taken out after every pass (nothing but buffer and window differs)
- Smooth redesign: no, because the view does not scroll (rooms change whole); only the icon panel moves, by cells (0xA47F, 0xA4F5). People step every 4 to 5 frames and could glide between passes later: record and picture are known at each pass
- Reads its own picture: no: proved, see Clean scenery
- Random numbers: 0x86D4 reads the game's own bytes 0x8000-0xBFFF one after the other (pointer 0x81EC). A hook's bytes there change the game's chance: 3 of 1,827 numbers of the recording came from planned hook bytes, and the replay would leave its track. So 0x86E2 (LD A,(HL); POP HL; RET) gets a hook too: it gives back the original byte for the patched addresses. The plotter writes shifts into its own code (see Rewritten): none of them was read as a number in the recording, but the hook should write them as the plotter does.
- Rewritten by the game in its drawing code: 0xA68D, 0xA6A8, 0xA722, 0xA744, 0xA7C2, 0xA7D8, 0xA7EE, 0xA834, 0xA84A, 0xA866 (shifts and rows), 0xA91D (tile set), 0xA9F2, 0xAD2A, 0xAD31, 0xB550, 0xE15C, 0x8E18, 0x8E98, 0x9076, 0x82C5, 0x82EA, 0x8839, 0x8712, 0x8754, 0xA28B, 0xA293. No hook on them.
- Beam: the copy starts at 20,389 T or later (line 91), 492 T a row, always behind the beam: the whole picture changes between two frames. The pages change at its end, 58,400 to 66,500 T after the interrupt with memory waits; the last chance is 86,016 T (48K) or 87,096 T (128K).
- Blitter evaluation: not used. Clearing and drawing are done by the CPU at 28 MHz, whose time is waited out anyway; transparent dots must be skipped one by one (docs/DDMA.md)
- Pace plan: a person costs the original 17,900 T, a blast 7,500 T; the ready picture (26 x 34 dots at 28 MHz) about 3,300 T with its clearing, a blast 1,300, a beam piece 30: less than the original in all 135 passes measured, by 6,500 T at least. The main loop waits for the copy (0x8282), but a pass that is done earlier can catch an earlier interrupt: so each hook waits out the original's time. Target 1.00.
- Interrupts: IM 2, I = 0x80, handler 0xE0E0. The hooks in the main loop run with interrupts on, as the original's plotter does; the handler uses the game's own memory only, so slots 2 and 3 must be the game's whenever interrupts are on. The page change sits in the handler. Sound: loops at the game's speed (0xE18D, 0xF2B6, 0xA28A), no hook in them. 7FFD is never written.
- Hook memory: one page at slot 1: 0x2000-0x3FFF is never read or run (recording and 19 forced runs). Slot 0 stays Sinclair's ROM: the key routine 0x028E-0x02B2 runs and 0x0000 is read once; it comes with the build. Hooks map pictures and Layer 2 at slot 2 or 3 only with interrupts off, for less than one row of cells at a time, or write Layer 2 through slot 0 with interrupts off.
- Free over the whole recording: 0xFF00-0xFFC7 is not used but holds the game's bytes and lies too high for the start-up tail; the survey's 0x6714 is NOT free (used at frame 25380). Taken: 0x71B7, never touched in 38,261 frames, its bytes put back.
- Next pages as built: hooks 24; Layer 2 32-33 and 34-35 (two pictures of lines 8-71, changed by the scroll register), 36-37 always empty; ready coloured pictures from 38.
- Draws 0xA6C8-0xA6DD, 0xA76A-0xA77F, 0xA807-0xA815, 0xA882-0xA890: people and blasts into the buffer, sprite (shown on Layer 2).
- Draws 0xB6EA, 0xB739: beams into the buffer, sprite (shown on Layer 2).
- Draws 0xA925: room into the buffer, stays.
- Draws 0xA433-0xA469: the copy, stays (the room without its people).
- Draws 0x8DA5: colour of the view, stays; erases where ink = paper.
- Draws 0xA2A7: clears the view, erases.
- Draws 0xA226-0xA22C, 0xA241-0xA251, 0xA273: text pages in the view, stays.
- Draws 0x8E2B-0x8E33, 0x8EAE-0x8EB6: pointer on the panel (rows 72 up only), stays.
- Draws 0x93C1, 0x93F5-0x93FC, 0x9411-0x9416, 0x9429-0x942E: lines round the chosen icon, stays.
- Draws 0x94C3-0x94D6, 0x9533: colours of the chosen icon, stays.
- Draws 0x96E8-0x9715: icons on the panel, stays.
- Draws 0x9A5E-0x9A6C: things the heroes carry, under the portraits, stays.
- Draws 0xA4A2-0xA4D6, 0xA518-0xA54C, 0xA578-0xA5A5: panel scroll by one cell, stays.
- Draws 0xA5EA-0xA5FF: one icon cell, stays.
- Draws 0xB241-0xB25C: speech boxes below the view (rows 9-11), stays.
- Draws 0xF13D-0xF15F: panel cleared at the start, stays.
- Draws 0xF17F: colour of the chosen menu line, stays.
- Event first start: after the menu text pages, the big flash (0x7D44) without figures, then room and figures with the first copy.
- Event menu: 0xF0FC, no figure on show. After 0 the text pages and the flash run by themselves: the first copy comes about frame 2042.
- Event room change: 0x8424 makes the new room and its people; the last picture stays until the next copy, as in the original. Once in the recording (frame 19203) and never elsewhere the original's copy catches the first cell of the next room; this cell stays on the ULA as it was.
- Event change of hero: the room takes his colour at once (0x8D9E); his figure keeps his own colour.
- Event lost life: a hero dead (0xB939): the game's list decides, nothing else is drawn; the picture follows it at the next copy. Forced.
- Event game over: all dead: report page (0xA11F), figures go at 0xA131. Forced.
- Event report page: the same way out and back (0x9A7C): four times in the recording; figures come back with the next copy.
- Event second game: 0x8212: like the first start. Forced.
- Event pause: the game has none (the report page stops play).
- Event box: speech boxes lie below the view: figures stay.
- Event pick-up: a cell of the map changes, icons on the panel; figures stay.
- Event level end: the game has none.
- Event ending: 0xF214: bridge room, the saved heroes drawn once (0xF254), one copy, then 80 colour flashes: figures stay and keep their colours. 15 mixes of survivors forced.
- Event self-destruct: 0x8333, 0x83E1: big flash 0x7D44 over the view; every ninth colour has ink = paper: figures go and come back by the rule above. Forced.
- Replay proof: 8134 pictures, 14747 figures, 0 unexplained dots (38261 frames; 8130 copies, 34023 frames between copies compared too; 4206 blasts, 58768 beam pieces; 1 cell of the next room shown by one copy, explained); changes C 8130 (every one a copy), 347 of them with memory waits: early E 0, late L 0 of 22208 lines, two frames or more 0; ends of figures at ink = paper: 18, early 0, late 0 of 1152 lines; scenes forced: 163516 pictures, 352697 figures, 0 unexplained (all 55 rooms, 6 last lives, self-destruct count, bombs, 15 endings, second game); the figures taken out of the buffer over the whole recording change nothing else; not reached in real play: the self-destruct end, bombs, the defeat, Zoff dead by a shot (0xB86C, neither forced)
- Not reached: in the recording the self-destruct end, bombs, the defeat (all forced); Zoff killed by a shot (0xB86C) neither there nor forced: it changes the list only, no drawing code of its own.
- Not understood: why the drawer now and then plots one person twice at the same place (seen in forced play); the same dots come out, and the hook does the same.
- Design asks: effects, outlines, colour none
- Controls: 1 keyboard, 2 Kempston, 3 Protek, 4 Sinclair, 5 Fuller, 0 starts: kept.
- Look moment 1: same room; red hero left, yellow in front of the cyan one right, the round green hero behind them, each where the original has him and in his own colour, solid with black edges; room, portraits and icons the same; the pointer a few dots on.
- Look moment 2: the round green hero now behind the red one, whose edge parts them; the cyan one behind the yellow one's shoulder; same poses and places; nothing left where they stood.
- Look moment 3: as moment 2 in both; green hero's face clear beside the red one; panel scrolled alike.
- Look moment 4: as moment 3 in both; door, floor lines and things on the floor whole round the figures; no dots left.
- Pace start: 20-30:1; 60-70:0; 2050-2055:0
- Pace keys: M, N, S, W, 0
- Pace pass: 0xA426
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 2356 (build frame 2359): 1 open pixel(s) at (168, 25)); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 1 of 7 figure(s), never told from the scenery in the sprite's place and pose (first frame 2356 (build frame 2359) at (132, 38)); 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: Every person and shot in a colour of its own
- New feature: Black outline round people and shots (option)
- New feature: Two pictures without a mask get a proper one

## Results
- demonstrated (simulator), this build: the whole recording, 38,261 frames: 8,133 passes, 8,130 copies, 14,746 figures, 3,787 shots, 58,765 beam rounds, 111 picture forms, 5,273,036 figure dots, 1,826 random numbers and the ending: registers, memory, screen and Layer 2 IDENTICAL after every one.
- Unit cases through the game's own code (every picture, both ways round, the right edge, dying enemies, unknown tables and beams, interrupts at any place, 3.5 to 28 MHz callers) pass; 16 broken builds caught.
- Looked at, original beside build: nine moments, among them six people with beams behind one and in front of another, blasts, two entry-19 pictures, a report page and a room change.
- 418 calls draw nothing in the original (a picture whose routine is a RET); the game's own code runs them.
- Not proven: any board; shift patterns of a beam that the recording does not hold (drawn by the game's own loop).

## Engine (as built)
- Pictures: 101 forms were seen in the recording; every picture of the seven tables stands ready coloured, 26 x 34 dots with its outline, and is turned round by copying it backwards. Each kind has its own palette entries for body, inside, outline and added line, so options and a paint file's "figures" change the palette only; single bytes are painted with "entries" (docs/COLOURS.md).
- Where masks are missing: entry 19 of two tables uses its ink as its mask and shows a black box over the room; the default build makes a mask from the figure's shape, an option keeps the box.
- Beams: a round draws one dot or a pair. The design knew pairs only; the bits 1, 4, 0x10, 0x40 falling and 0x80, 0x20, 8, 2 level are single dots. An unknown pattern is drawn by the game's own loop.
- Time: a hook takes the time of the original's code (a table by picture and shift, a sum by beam rounds), draws at 28 MHz and waits the rest out in rounds of 26 T; what one hook overdraws the next ones make good, at most 0x400 rounds. Slowdown in busy scenes is therefore the original's.
- Interrupts stay on in the hooks. The handler's first bytes are hooked: when it interrupts a hook, the ROM goes back to slot 0 and the caller's speed is set until its RETI.
- The two pictures change places right behind the copy; the hidden one is emptied when the next pass begins.
- Start-up tail: the sprite builds put the 128 bytes at 0x71B7 back at the first interrupt. The plain build has no hook page: a small routine in the view buffer (0xFC00, always written before it is read) puts back the tail and the three bytes at the start address with all registers kept.
- Random numbers: the reader at 0x86E2 gives the original bytes for the patched places; 818 T instead of 27 T (1,042 numbers in 20,000 frames), booked at once and taken off the next pass.

## Pacing measurement
- measured (emulated Next with memory waits, sprite build against plain, 600 updates, same keys): 0.7 and 0.9 % shorter in two runs; quiet third 0.5 and 0.9 %, busy third 0.5 % shorter; worst 20 updates 3.2 % longer (play drifts apart there).
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for the waits), whole recording: passes 0.969 of the original's time on average (99 % within 0.917 and 0.992); on purpose, as each pass gives back 806 T for what the hooks add elsewhere: copy +235 T of 31,437, view colour +230 T, each interrupt's entry +90 T; a random number's +791 T come off the next pass. Clearing 1.003.
- Long passes, whole recording: 27 of 8,133 take longer than the original's (18,110 T together, at most 3,936), five of them by over 1,000 T (four of 13,726 T, one of 17,279 T: too short for the work of their figure); all passes together are 10.5 million T shorter. With the copy, interrupts and random numbers counted, 2 of 8,126 copies come one frame later than the original's and 96 one frame earlier: the loop is never behind the original's frame count and 94 frames ahead at the end.
- Before the waits and the small costs were counted the same test showed 2.8 % longer (quiet third 4 %).

## Dependency investigation
The figures were taken out of the view buffer after every pass over the whole recording: nothing but buffer and window differs, so the game never reads its picture back. The verifier compares registers and all memory again at every hooked place.

## Lessons
- [local: a build-time question of this game, for the toolkit list] worked: look for random numbers that come from the game's own code bytes (here 0x86D4 reads 0x8000-0xBFFF): a hook placed there changes chance although no LD A,R exists; give back the original bytes at the reader
- [local: a proof run on the original alone] worked: taking the figures out of the buffer after every pass and running the whole recording on is a full proof that nothing reads the picture
- [local: the survey saw the first 15,000 frames only] failed: 128 bytes named free after 15,000 frames were used at frame 25380; ask the whole recording
- [local: tail bytes put back in two steps] worked: when no free place holds zeros, put the tail over bytes that are only read late and restore them: by the first interrupt in a hooked build, by a routine in a buffer whose first access is a write in the plain one
- [local: a beam round is one dot or two] failed: the design listed pairs of dots only; single dots came out wrong in about 300 of 4,269 pictures until the replay showed it. Warning: list every value a self-shifting pattern takes, at each entry. Cost: one build
- [local: fewer dots are also less time] worked: single passes were compared too fast as well as too slow; short passes that pay back an overdraft show up only there
- [local: this game only, its buffer layout] worked: a writer scan of the copy routine's source (0xF600) finds the composer and the masked figure writers that the screen-writer table does not list, because they never touch the screen.
- [local: numbers of this game's hooks; the rule is general] failed: hooks calibrated in a simulator without the memory waits of 28 MHz, and small costs outside the timed part (interrupt entry, random numbers, copy) left uncounted, played 2.8 % slow although every pass measured 1.005. Warning: run the emulator's speed test before calibrating a pass; an intro without figures that is already slower points at the uncounted entry. Cost: one round
- [local: this game's reader hook; the rule is general] failed: a small hook's time covered by a flat share for each pass made 13 copies of the recording a frame late (2 since), where several random numbers fell in one round. Warning: book a hook's time at once, and count copies by frame, not only the average. Cost: one build

## Friction
- reuse: [none: a new game with no engine]
- retries: [none: no attempt was lost to the toolkit]
- environment: [none: no workaround was needed]
- hand-rolled: [local: the design's replay proof and a side-by-side picture sheet; not kept]
- scratch: [none: scratch scripts were dropped]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used

## Lesson use
- lesson.back-buffer-displayed-frame: used (figures change with the visible copy)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, unit cases, 16 broken builds caught, free pre-check; then the heroes' own inks and the 1-pixel outline; no counted check yet).
- 2026-12-27 the plain build starts in the code that puts its tail's bytes back (it had a jump at the game's own start address, inside a loop of the sound player); sprite builds unchanged.
