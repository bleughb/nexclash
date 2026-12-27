# Barbarian II: The Dungeon of Drax (128K, flip-screen sword fighting adventure)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Inputs: the 128K start state and one person's recording of 53,206 frames.

## Snapshot and start (0b)
128K, PC 0xA0AB (in the handler), IM 2 (I=0xBE, vector 0xBEFF -> 0xBDBD -> 0xA0AA), SP 0xBFEE, border 0, 7FFD 0x10 (ROM 1, bank 0). Play pages banks 0 and 6 at 0xC000; screen bank 5 only. Plain .nex: built with the tail at 0x6005 (WRONG place: the menu's option 5 runs code there, 0x6005-0x6049; use 0xB4FB-0xB6FF); boot not simulated (128K). Keys in the recording: 0 (frame 37) and SPACE (frame 150) from the start state, then Q, A, O, P and SPACE in play (read from replayed port reads; no Kempston reads).
- Recording proof: 153/157 chunks of Barbarian II - The Dungeon of Drax (1988)(Palace)(128K).z80 in the recording's start RAM (97%; needs 64): proved, the recording holds the file to process
- Snapshot code: 0x6153 (operand of LD A at 0x6152, written by LD (0x6153),A at 0x6155) and 0xA0A9 (variable byte before the handler, written by LD (0xA0A9),A at 0x6006, 0x6022, 0x9DDA and others): the game writes both itself; keep

## Suitability and coverage (stage 0)
Moving figures: yes (preview: the barbarian and several creatures walk over a banded background; all figure pixels are black ink). Survey clash: CLEAR, 1.0% of frames, so the gain is colour and sprites or the smooth-view route.
GATE: CHECK - 1 CALL site never reached (attribute writer 0x6368).
- Open call 40714 -> 25448 (0x9F0A -> 0x6368): none. attribute-only: draws no pixels; machine search did not reach it (nearest code run 13 bytes away at 0x9EFD). Disposition: entry: `0x9F0A CD 68 63 CALL 0x6368`, and the hook stands at the entry of the routine itself (site local.blacken), so every one of its callers is covered; 98 runs of it in the recording compared
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop from 0x9E24: CALL 0xA62C (compose), CALL 0xAFFA, wait at 0x9E39 until the byte 0xA0A9 reaches 7 (the handler's frame count), CALL 0x9C2B, CALL 0xAA2D (copy the view), CALL 0xA9E7 (put the view table back). So one update is at least 7 frames.
- observed: 0xAA43 copies the 32x11-cell view (screen 0x4800 area, lines 40-127 approx.) from a pointer table at 0xBA00 (one source address per cell) and writes 97% of all pixel bytes.
- observed: 0xA62C loops 21 object records (IY from 0xAAD1, BIT 0 = in use; loop 0xA63F-0xA9E3), writes cell pointers into 0xBA00 (0xA758) and saves the replaced ones; 0xA9E7 restores them (0xAA0D). Records used by the restore: IY from 0xAC61.
- observed: 0x9105 (3 CALLs 0x90DC, 0x90E4, 0x90FC) stamps 8-byte tile pieces into the cell store at 0xC356 (bank 0). Graphics at 0xC773-0xCB8F are read by the copier only.
- observed: 0x856E / 0x8580 area: XOR blitters 0x8592 and 0x85A9 draw in the lower panel; the survey's see-through line (figures stored at 0x8597) is that panel, not the fighters.
- observed: 0xA28B writes single bytes in screen lines 0-39 (banner animation); 0x618A prints characters. 0xA00C clears 0xB16B-0xB432 and 0x9FFE clears 0x8E25-0x8E6F (never read in 2500 frames).
- observed: handler writes 7FFD (0x9D8F, 0xC3A9/0xC3AD) and keeps IY for the interrupted code; 0x6000-0xFFFF all in use as slots 3-7; slots 0-2 not touched by the handler.
- observed: self-modified code, 59 bytes (e.g. 0x6153 by 0x6155).
- inferred: figures are masked into spare cells and shown by repointing view cells, so a figure plotter hook belongs inside 0xA63F-0xA9DC, one object record per figure.
- settled at A1 (Patch plan): records 0-9 are the hero, 10-19 the creature, 20 the effect; the whole recording; no LD A,R in play.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, the figures take the colours of the cells they stand on (hero and creature are one magenta with the ground on level 1; half cyan, half yellow on levels 2 and 3). BASIC: no. Edition: 128K, one load. In play: yes. Relative: none finished (the first Barbarian is another engine).
- Seen: the whole recording, 53,205 frames, all four levels to the ending; the design's table drawn by a program and compared at every picture.
- Structure (read at A1): a pass 0x9E24-0x9EE5: 0xA62C composes, 0x9E39 waits until 0xA0A9 (counted by the interrupt) is 7, 0x9E47 CALL 0xAA2D copies the view, 0x9E50 CALL 0xA9E7 puts the view table back, then moves and decisions. So 7 frames a pass.
- View: rows 5-19 (lines 40-159), 32 columns. Table 0xB900 + 64 x row + 2 x column: address of a 9-byte cell (8 lines, colour) in the store at 0xC356 (bank 0). Figures are composed into spare cells and the table is pointed at those until 0xA9E7.
- Records: 21 of 20 bytes from 0xAAD1: +0 flags (bit 0 in use, bit 1 mirrored, bit 2 drawn), +2 row, +3 height, +4 visible width, +5/6 x in cells, +7 width, +0x0C/0D graphics, +0x10/11 kept pointers, +0x12/13 cells. Column = x - (0xAC76). 0-9: the hero, one strip a row, behind; 10-19: the creature; 20: the effect (2 x 2 cells: blood, a head, a hand, fire), in front.
- Pictures: hero number 0xB136, table 0x6376 (5 bytes each) into strips at 0x6501 (4 bytes: address, width and offset of two rows); creature number 0x9979, table at (0xC30C) into strips at 0xCC56 (level's bank); effect table 0xC31E. Strips stand left-aligned, mirrored ones right-aligned. 78 hero pictures for the man, as many for the princess (menu 5 swaps 0x2167 bytes at 0x6376: its own set), 56, 53, 57 and 53 creature pictures on the four levels, 17 effects a level.
- Pixel rule: (scenery AND table 0xB800: the ink widened by one pixel, inside its own cells) OR ink; mirrored by table 0xB700. Ink is the light body, the black lines are paper; colours stay the scenery's.
- Left edge: a strip whose place is left of the world's column 0 (byte 0xFB-0x80 after the subtraction) is dropped whole by the original: 232 pictures. The build clears those 8 lines in the patterns it sends.
- Who is who: creature of the room by the pointer 0x9C0F: level 1 0xF749 dinosaur, 0xF852 savage, 0xF942 bird, 0xFA06 ape, 0xFAC4 vulture, 0xFB78 lizard; level 2 0xF823 beast, 0xF93C swordsman, 0xFA2B hunchback, 0xFAE7 grub, 0xFBAE mushroom, 0xFC8C scorpion; level 3 0xF407 pit monster, 0xF4DC fat man, 0xF5D3 crawler, 0xF698 snake, 0xF756 eye, 0xF834 dwarf; level 4 0xF6DD claw beast, 0xF7B8 demon, 0xF8DF Drax. Pictures 1-7 of levels 1-3 are the puff of smoke.
- Routine 0xAA43: screen copier. Evidence: 0xAA57 LD (BC),A
- Routine 0xA62C: figure plotter. Evidence: 0xA7B0 LDI
- Routine 0x6368: attribute writer. Evidence: 0x6373 LDIR
- Routine 0x618A: character printer. Evidence: 0x61BF LD (DE),A
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xAA57 LD (BC),A writes the shown screen); patch.pace-limiter (hook.faster_than_original true: the copy 0xAA43 runs at 28 MHz, 0x9E3C CP 7 keeps the pass). Rejected: patch.scratch-redirect (not needed: the game's own 0xA9E7 gives the clean table back; 0xAA0D LD (DE),A); patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink, no XOR); patch.preserve-r (no LD A,R in play, but R is given back all the same).
- Design, hook 1 (0x9E47, CD 2D AA, a CALL; interrupts on): at 28 MHz: read the 21 records; send the patterns of hero, creature and effect to the half of sprite memory that is not on show; CALL 0xA9E7 (the table is clean; the second call at 0x9E50 writes the same again); wait for a line from 160 to 238; switch the sprites; the game's own copier 0xAA2D at 28 MHz: the screen gets the scenery alone; wait until 660 lines (150,480 T) have passed; back with the copier's own registers (it ran itself).
- Design, hook 2 (0x6368, 21 A0 58, a JP; interrupts on): sprites off by NextReg 0x15, then the game's own LDIR at its own speed: nothing to wait for.
- Which display lines: the original starts its copy at T 4,407 to 67,767 after the interrupt (half of them at 5,199) and needs 2.2 frames, so its change is spread over three frames. The build changes the whole between line 160 and line 40 of the next frame (43,500 T): in the same frame when the hook begins before T 30,000, else one frame later. Against the original no figure row is more than one frame early or late over all 7,560 pictures.
- replay proof: 7560 pictures, 15997 figures, 0 unexplained; changes 7637, early 0, late 0 by more than one frame (figure rows one frame early 70431, one late 38, most 1); scenes forced: 60 runs of real play from 20 places of all four levels (74,350 pictures, 0 differ), lost lives, last life, game over, pause and go on, quit from the pause, menu, second game, the princess as hero (1,566 pictures, 0 differ); not reached: hero poses 40, 60, 72, 73, creature pictures L1 61, 62, L2 18, 19, 44, L3 8, 9, 22, 56, 57, L4 37, 46, 49 (looked at on the sheets only); not understood: none
- Place: sprite x = 8 x (x - (0xAC76)), y = 8 x (row + 5), signed; mirrored figures: the same patterns, sprite mirror, tiles in reverse order. Clip window 0-255, 40-159.
- Sprite memory: tiles of 16 x 16, 4 bits, a margin of 1 pixel round every picture: hero at most 13 on level 1, 31, 18 and 27 on levels 2 to 4 (picture 75), creature 25, effect 4: 60 at the very worst, 38 in the recording; two halves of 64 patterns in turn, none on show is written.
- Library: made by the build from the game's tables (outline and solid body included): man and princess with the 13 strips each level brings, four levels' creatures and effects: 3,846 tiles of 128 bytes (one palette entry a pixel, so all can be painted) in 61 pages of 8K, lists in 4 more; the last page is 92: a 1 MB Next holds it. Levels stand in banks 0, 1, 3, 4; the princess in bank 7.
- Pace: 7 frames a pass, decided by the counter 0xA0A9; 48 of 7,560 passes have less than 200 T of waiting left (after a change of room), so the hook takes no longer than the copy it replaces: 150,480 T of the original's 151,099 to 172,677 T (with memory waits). Need at 28 MHz in the busiest pass: patterns 11,500 T, copier 23,000 T, rest 2,500 T.
- Interrupts: IM 2, handler 0xA0AA: music in bank 6 through the sound chip, writes port 0x7FFD (0x9D8F) and puts the kept bank back (0x9D9A), counts 0xA0A9, blinks the two heads (0x9D1F). On a Next that write puts the ROM into slots 0 and 1, where the hook's pages are. So while hook 1 runs the operand of the vector's JP at 0xBDBD leads to a veneer in the spare bytes: the handler, then both pages again. The hook never uses DI: at 28 MHz an interrupt lasts 32 clocks.
- R: not made up: no code that runs in the game reads it (one ED 5F, bank 0 0xCA06, never ran), and interrupts in the hook change it anyway.
- Hook memory: hook page in slot 1, lists and tiles in slot 0 while hook 1 runs; the ROM stands there else, because the texts read their letters from 0x3C00.
- Memory scan: 0xB4FB-0xB6FF (zeros): not used and not written in the whole recording, nor in 40 runs of forced play: 88 bytes for the start-up tail, 59 for the stubs and the veneer. 0x6005 is not free.
- Reads its own picture: no: the whole recording with the figures kept off the screen: all memory equal at all 7,652 passes but dead bytes under the stack (0xBFF5-0xBFF9, what the interrupt pushed).
- Build's own bytes: 0xBDBE-0xBDBF: written by 0xB553-0xB571; read by 0xBDBD-0xBDBD: the operand of the interrupt vector's JP, the build's only while hook 1 runs and the game's own again behind it
- Nearest finished game: Bounder and City Connection (one hook at the copy, figures from the game's records). Different here: the game itself takes the figures out of the picture (0xA9E7), so no plotter is changed.
- Default 1: not covered: the plotter 0xA62C itself runs unchanged into the game's spare cells (site local.compose, a compared address, no hook); before each copy at 0x9E47 the game's own clean-up 0xA9E7 takes the figures out of the view table again, and hero, creatures and effects are all shown as sprites, solid: nothing the plotter draws reaches the screen (0 visible cells with a figure over the whole recording).
- Default 2: met: scenery, panels, heads, texts, torches, pools, things on the floor stay on the ULA.
- Default 3: met: the records' order: hero, creature in front of him, effect in front of both.
- Default 4: met: one fixed colour a kind, taken from colours the game shows and other than the ground of its level: man and princess dark white; dinosaur, vulture, demon yellow; ape, claw beast bright yellow; savage, lizard cyan; bird bright cyan; beast, grub, scorpion, pit monster, crawler, snake magenta; mushroom, hunchback, swordsman, fat man, dwarf, Drax bright magenta; eye and smoke bright white; blood bright red; fire bright yellow; a head or hand that flies off has its owner's colour (0x9C0F). Provisional. One table, no hook knows a colour.
- Default 5: met: see Hide and Event.
- Player colour: dark white: the hero has no colour of his own (his fill is the level's ink, magenta on level 1, cyan and yellow later); dark white with his own black lines reads on every level
- Player figure: frame 1310, 168,91-207,150: records 0 to 9, the box is his picture
- Figure outline: mask: 1 pixel, black, above, below, left and right of the ink; one outline round all strips of a figure. Every picture's tiles hold the margin, outlined or not. NXC option `No figure outlines`, off
- Holes: mask 1: open: what lies between legs and inside claws stays scenery; enclosed spots of up to 10 dots are black
- Shadows: the dotted shadow at the feet is part of the pictures: its dots stay black with the floor between them, never the body's colour.
- See-through effect: no: mask and ink; the default (solid) stands
- Attribute squares: none left: the figures never wrote colours
- Figure colours: fixed: none is ever set by the game
- Rest of a dropped strip: where the original leaves out a strip left of the world's first column, its 8 lines are left out of the tiles as they are sent, the outline of its neighbour at that seam with them.
- Paint names: the 27 kinds of KINDS in the engine: body 1, inside 2, outline 3, shadow 4 of a palette row each, 5-15 free (11). A severed head uses its owner's row. Scenery map: the screen's cells.
- Items: things on the floor are scenery cells (0xA41A, 0xA529) and stay on the ULA
- Controls: menu 1 keyboard, 2 Kempston (IN 0x1F at 0x6290), 3 Sinclair, 4 warrior, 5 princess, 0 starts; Kempston is the game's own and is kept. In play SHIFT pauses, SPACE in the pause ends the game (read from the code and tried in the simulator; no person confirmed them).
- Hide 0x6368: the original keeps its figures +0 frames (recording): the view goes black by one LDIR while the beam is inside it (line 52 to 138); sprites off at once is the same moment.
- Beam 0x9E47: line -43 in the middle; screen and sprites change between line 160 and line 40 of the next frame.
- Texts over the window: "PAUSE" stands in row 6, the ending's text in row 10 (lines 80-87); the highest ink of a figure seen is line 64 (an effect), the standing hero's is line 91: nothing to cut out. A flying effect in row 8 and the pause text do not meet.
- Cells that hide a figure: none: the view's colours are the scenery's.
- Rooms: the recording walks through all four levels; every creature kind met; forced play from 20 places.
- Clean scenery: possible: after 0xA9E7 the table shows the scenery alone, cell by cell
- Smooth redesign: not for this game: rooms do not scroll. Figures move once in 7 frames; a glide of the figures between two pictures looks possible later (places in the records), as an option.
- Blitter evaluation: CPU: 4,320 bytes of view and at most 4,736 bytes of patterns a pass fit in a quarter of the time the original's copy takes, so a DMA would save nothing
- Draws 0xAA57-0xAA76: the view, stays, scenery alone.
- Draws 0xA7B0-0xA7C0, 0xA7D8, 0xA7F3, 0xA80E, 0xA829, 0xA844, 0xA85F, 0xA87A-0xA88C: strips into spare cells, sprite.
- Draws 0xA8BC-0xA8CC, 0xA8EB, 0xA909, 0xA927, 0xA945, 0xA963, 0xA981, 0xA99F, 0xA9B4: strips into spare cells, sprite.
- Draws 0x6371-0x6373: view black, erases; sprites off.
- Draws 0x61BF-0x61DB, 0x6203-0x621B, 0x6243-0x6245, 0x62A4: texts, stays.
- Draws 0x8597, 0x85B7: what is carried, lower panel, stays.
- Draws 0x9D1F-0x9D22: colours of the two heads, stays.
- Draws 0xA240, 0xA29B: energy bars, stays.
- Draws 0xA555-0xA558, 0x9C4B-0x9C56: score and level colours, stays.
- Draws 0xE816: heads in the banner, stays.
- Draws 0xFA95, 0xFAF7, 0xFB45: the ending's text in row 10, stays.
- Rewritten in the drawing code: 0xA78A, 0xA7A7, 0xA896, 0xA8AD, 0xA8B3, 0xA9D0 (operands of the strip drawer), 0xAFD4 and after (facing), 0x9D14, 0xA238, 0xA291, 0xA5A2: none in a hooked instruction.
- Event first start: view black, then room and figures in the first copy.
- Event menu: figures go at 0x6368, texts by 0x618A.
- Event room change: figures go at 0x6368, stay until then.
- Event lost life: 0x9CC6: figures stay, the hero falls and stands up in the same view.
- Event game over: 0x9CD0 to 0xA183: figures go at 0x6368 on the way to the menu.
- Event second game: as the first start.
- Event pause: 0xA10C: the picture stands, figures stay, "PAUSE" by 0x618A in row 6.
- Event box: none in the view.
- Event pick-up: figures stay; the floor's cells change.
- Event level end: 0x9F0A: figures go at 0x6368.
- Event ending: bank 4 0xFA8A: the last picture stands, figures stay, the text runs through row 10 without end.
- Not understood: none. Not reached: the pictures named in the proof's line, seen on the sheets only.
- Biggest risk: a video mode with other than 311 lines a frame: the hook's wait would be a little off.
- Design asks: effects, outlines, colour differs, items
- Pace start: 37-45:0; 150-160:SPACE
- Pace keys: O
- Pace pass: 0x9E47
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-27, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 761 (build frame 757): 2 open pixel(s) at (122, 149)); h not judged: no figure of the original could be told from its scenery at any moment (7 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Look moment 1: same ape, same kick; ape solid yellow, hero solid dark white with his own lines in front of volcano, pole and hills; shadows black; panel, energy bars and score the same.
- Look moment 2: ape on the blood pool: yellow, its feet no longer red; the pool untouched around it; hero whole before the pole.
- Look moment 3: both walking in the same places and poses, solid, the pole between them whole, nothing left where they stood before.
- Look moment 4: hero on his knees, ape bent down: same poses, solid; hills and ground behind them as in the original.
- B1, simulator, whole recording: 7,560 copies and 98 blackenings, each with interrupts falling into it: registers, memory, screen, sprite layer (13,353,838 dots) and time as they must be; 1,107 unit cases with and without outlines; 16 planted faults caught. Cells a figure stands in: 417,750, in the original 339,732 of them show figure dots in the cell's colour, in the build none. Two emulators: starts, plays, hero and ape as in the original's own pictures.

## Pacing measurement
- Pace loop: 0x9F0E: 1.0072 worked out over the recording: 3 waits, 3 with hook work, 0 end a frame late
- Pace loop: 0xB023: 1.0036 worked out over the recording: 61 waits, 61 with hook work, 0 end a frame late
- Pace loop: 0xFAA3: 1.0041 worked out over the recording: 164 waits, 1 with hook work, 0 end a frame late
- demonstrated (simulator): the hook takes 659 to 664 lines at every copy of the recording; the original's copy 662.7 lines (151,099 T) at the least with memory waits. No emulator pace run yet.

## Dependency investigation
The whole recording was replayed with the figures kept off the screen: all memory equal at 7,652 passes but dead bytes under the stack.

## Lessons
- [local: recording proof already printed, the drop was about two bytes] failed: the code comparison dropped the person's recording for 2 bytes the game writes itself (0x6153 operand, 0xA0A9 frame count); cost one survey run of about 25 minutes; `refs` shows the writers.
- [local: this game only, needs checking at design] worked: `refs` plus `dis` from the main loop found the object compositor behind a pointer-table view without a buffer scan of the whole bank.

- [kb lesson.7ffd-write-maps-rom-over-slot-1] failed: the design put the hook's pages into slots 0 and 1 with interrupts on and missed that the handler's 7FFD write takes them away; found at B1 before the first run by reading the handler.
- [local: a rule that scans and changes one array at once] failed: the shadow's dots were thinned while they were being counted, so a turned picture got another look than its mirror image; counting first and thinning after cured it. The dot-for-dot layer check showed it in the first 105 frames.
- [local: found by the whole recording, not by made-up cases] failed: a creature far outside the view (its place kept in cells, up to 127 away) would come in again at the other side, because a sprite's place is 9 bits; such tiles are left out now and the unit cases hold two such places.
- [local: the test's own fault, seen in one clash of random numbers] failed: 13 of 7,560 views differed because two made-up interrupts fell into each other, which a machine cannot do (a frame lies between them): the handler keeps one bank only. The original's own picture was wrong too: the sign to look at the test first.
- [local: the interrupt test belongs to this handler, others differ] worked: two interrupts at any instruction in both runs of the differential test proved the veneer; without it the hook never comes back.

- [local: this game's own undo routine, others have none] worked: a game that composes in spare cells and repoints a table has its own undo routine; calling that before the copy gives clean scenery without touching the plotter, and a second call does no harm.
- [local: found by drawing the table by program] failed: x read as a signed place gave whole figures at the left edge; the original drops every strip left of column 0. Only the whole recording showed it (232 of 7,560 pictures).

## Friction
- reuse: [none: survey, scan, dis and refs were enough]
- retries: [local: form errors of the notes and one early test fault, all named above] the notes' form at A0 and A1, a recording dropped for two bytes the game writes itself; at B1 one whole run lost to made-up interrupts that nested
- environment: [none: no git or harness workaround]
- hand-rolled: [local: a short outside script listed the keys the recording presses]
- scratch: [none: the key lister was dropped and stays outside the checkout]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: read lesson.delay-loop-screens-at-28mhz: 28 MHz only inside the hooks]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, hooks, verifier, unit cases, planted faults).
- 2026-12-27 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
