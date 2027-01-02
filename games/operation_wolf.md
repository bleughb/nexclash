# Operation Wolf (128K, Ocean 1988 scrolling light-gun shooter)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Inputs: operation_wolf.z80 (the recording's start state), operation_wolf.rzx (a person's, 35,396 frames). Hooks: asm/operation_wolf_hooks.asm; engine and verifier: nexclash/operation_wolf.py.

## Snapshot and start (0b)
128K; PC 0x5D5D, IM 2 (I=0x99), DI, SP 0xB3AC, border 0 (recording's snapshot). Start-up tail: at 0x9000 in the view's buffer; every build starts in a small routine at 0xFBF0 (bank 0, empty bytes the game never touches, behind its last picture), which puts the 128 bytes there back, and then goes on at 0x5D5D; printer buffer in use (keep_printer_buffer). Boot checked for every build.
- Start-state warnings (survey): snapshot may be taken mid bank swap: BANKM (0x5B5C) says bank 6, 7FFD has bank 0. Handled by: name 0xC000+ addresses by bank and read through bank128.view; the build takes the 7FFD value from the snapshot header.
Start keys (read from the recording's port reads, not run by hand): 1 at frame 60, then in play Q A O P and SPACE.
- Recording proof: 150/157 chunks of Operation Wolf (1988)(Ocean)(128K).z80 in the recording's start RAM (96%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview: soldiers, vehicles and the sight move over the scrolling scene). GATE: OK - every CALL site to the top plot routines in code that ran was reached. 56 screen writers/callers never ran (first 15,000+ frames).
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x9E48 is the screen copier (95% block copy) from 0x8780-0x98FF, 0x8280-0x82FF and 0x8080-0x80FF; 0x9E5C is a masked stack-fed plotter (POP, AND/OR); buffer writers 0xBF4E, 0xBFCA, 0xBFE6 (screen-sized, scenery scroll) and 0xA58F (run under 0x9E48 / 0xBFFC).
- observed: interrupts mostly off (7,758 accepted in 15,766 frames): pace is the game's own run time, needs a `Pace pass` at B2. R read by random at 0x9C29, 0x9C85, 0xA070, 0xA27D. 7FFD banks 0, 1, 3 paged at 0xC000; screen stays bank 5. 93 self-modified bytes (10 opcodes).
- inferred: play-area is one ink per scene, figures share the scenery ink; survey measures clash on 6.1% of frames (mostly panel and scene changes not checked).

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: view and figures have one ink a scene; telling soldiers, hostages and things to shoot for apart is the gain. BASIC: no. Edition: 128K, one load. In play: yes. Relative: none in code; nearest by build: hydrofool, bobby_bearing (composed in a buffer, then copied).
- Seen: the whole recording, 35,396 frames, all six scenes to the end text; compared after every copy and at every interrupt between.
- Structure (read at A1): one pass from 0x9AD1 (EI, HALT, sound, DI): objects 0x9ADA-0x9BC4, new ones 0x9FFE, copy of the view 0x9D4A-0x9DBB, then the next view into the buffer 0x8000-0x97FF (laid out like the screen): landscape 0x9DBE-0xBFFC, objects 0x9DF8-0x9E5B, gun sight 0x9E5C-0x9EEF. The copy shows what the pass before composed: 160 lines of 23 columns, buffer line + 32, column + 6 (table of 20 address pairs at 0xA8CF).
- Object table 0x9800: 16 entries of 16 bytes: +0 picture (0xFF free), +1 x in steps of 2 pixels (x>>2 column, x&3 chooses one of four moved pictures), +2 line, +0x0B depth 6 (far) to 1. Sight: 0x9E60 column, 0x9E61 row, in cells.
- Pictures: address at (the high byte in 0x9E46) x 256 + 4 x (number + moved copy): data address, rows, 4 x width; data are pairs mask, ink, rows left to right and right to left in turn. The table lies in the paged bank and differs from scene to scene: THE KIND DEPENDS ON SCENE (0x9AB9) AND NUMBER; the full table is kinds.py. A width of one byte has as many rows as the count, all others twice the count.
- Kinds: enemies; vehicles (car, helicopter, boat, tank); friends (nurse, stretcher, hostage, child); things to shoot for (magazine, grenade, bottle, animals); weapons in flight; blasts and hits; speech bubbles; the gun sight.
- On the ULA: landscape, panel, text; pictures 0x3F and 0x41 of scene 5 (the waiting aeroplane, never moves).
- Routine 0x9EB6: figure plotter. Evidence: 0x9EBC LD (HL),A
- Routine 0xA5B3: figure plotter. Evidence: 0xA5B7 LD (HL),A
- Routine 0xBF4E: back buffer writer. Evidence: 0xBF61 LD (HL),E
- Routine 0x9D4A: screen copier. Evidence: 0x9D56 LDI
- Routine 0xA84D: attribute writer. Evidence: 0xA84F LD (HL),A
- Routine 0xA438: character printer. Evidence: 0xA44E LD (HL),A
- Routine 0xA575: erase. Evidence: 0xA57D LDIR
- Chosen: patch.display-atomic-switch (the figures are drawn on a hidden Layer 2 picture and shown right behind the game's own copy, 0x9DB8); patch.restore-speed (hooks run at 28 MHz and give the caller's speed back); patch.pace-limiter (the time the hooks win is waited out). Rejected: a grid of hardware sprites (up to 77 squares of 16 x 16, four kinds in one square); patch.xor-shadow (mask and ink, no XOR); optimise.pattern-cache (the picture is composed anew every pass).
- Hook 0x9DF8 (a pass begins to draw): the hidden page is emptied where its last figures stood.
- Hook 0x9E4E (each object): its ready coloured picture goes on the hidden page, or, for the waiting aeroplane, into the buffer as in the original, and out of Layer 2 where it hides what flies behind it. An unknown picture is left to the game's own plotter.
- Hook 0x9EB6: the sight, the same. Then the rest of the original's time is waited out.
- Hook 0x9DB8 (end of a row of the copy): behind the last row the two pages change places.
- Hook 0x9CB8 (end of a scene): the view's ink counts down to black; the figures go when it is black. Hook 0xA83F: the view is cleared, the figures with it.
- Hook 0x7F81 (end of a life): the view dissolves with random masks (R); the figures dissolve with the same masks, 41 frames. Hook 0x7F72: the change of the memory bank, with the bytes that cure the crash.
- Order: depth 6 to 1, in a depth the table's order, the sight last.
- replay proof: 8570 pictures (copies to the screen; 17989 interrupts between them), 42572 figures, 0 unexplained; changes 7728 (figures change half way through the copy), early 0, late 0; scenes forced: 41 runs of real play from 40 places (96,394 frames, 41,510 copies, 0 differ): 42 deaths by damage, 30 continues, CONTINUE run out, high-score list, menu, second game, one scene end; two runs end in a reset that is the original's own (named under Biggest risk); not reached: DEFINE KEYS, the joystick choices, a new high-score name in forced play; not understood: none
- Trial of the route: the whole recording with what 42,572 figures write taken back at once: every frame replays, the screen equals the design's clean landscape at all 2,579 moments compared (0 differ); memory equal at 70 moments but for the buffer.
- Beam: the copy runs 61,812 T, starting 14,016 to 24,826 T after the interrupt; the picture changes in one step behind it. Timing step of the design check: 8,570 changes, 552,130 lines, none early, none late.
- Interrupts: IM 2 (I 0x99), taken only in the HALT of 0x9AD1 and in waits and texts; off while composing and copying. Banks 0, 1, 3 at 0xC000, one a scene.
- R: read as a random number at 0x9C29, 0x9C85, 0xA070, 0xA27D and in the dissolving 0x7F8B: the hooks add the count of the code they replace.
- ROM: no ROM code runs, but the game READS it: three times in the recording (frames 17,758, 31,532, 33,100) a new object is taken from a table past its end, ten bytes from 0x000F, 0x00E0 or 0x00FF. The ROM has to be back whenever the game runs and must be the same bytes; no hook code in the ROM's place that stays.
- Time: the original plots a byte in about 36 T and more for each row (the design said about 85 T a byte). A pass of the build waits out what it wins.
- Pace: a pass is three frames (8,212 of 8,570), else four (353) or five (5). No pass may take under three interrupts, and none may lose a frame. Free time at the HALT of 0x9AD1 in the original: 210 T at least, 3,306 at 1 percent, 43,220 in the middle.
- Memory scan: THE SURVEY'S TAIL 0x5CD8 IS NOT FREE: the menu's text lies from 0x5CD8 to 0x5D47 and is read. Free over the whole recording and empty: 0x5D48-0x5D5C, 21 bytes; the start-up tail has to fit there and do the rest from a Next page. The hooks need no other game memory.
  CORRECTED 2026-12-26: was "21 bytes at 0x5D48 only", is also unused over all 35,396 frames: bank 0 0xFBE8-0xFFE6, banks 1 and 3 0xFDB1-0xFFE6, bank 4 0xFF1C-0xFFE6 (only while that bank is paged), proven by a whole scan.
- Start: PC 0x5D5D, not in the ROM. The menu is the first thing; 1 chooses the keyboard.
- Reads its own picture: no: see the trial of the route.
- Figure buffer: 0x8000-0x97FF: drawn by 0xA599-0xA83C, 0x9DF8-0x9EEF; copied by 0x9D4A-0x9DBB: the figures and the sight are on Layer 2, not drawn into it
- Patched bytes: three each at 0x9DF8, 0x9E4E, 0x9EB6, 0x9DB8, 0x9CB8, 0xA83F, 0x7F81 and 0x7F72 (names in the sites file), and one byte in banks 4 and 6 (the cure); 192 bytes at 0xFBF0 in bank 0 (the start routine). The game writes none of them.
- Default 1: met: every object and the sight are drawn in their own colour, solid inside their mask, on Layer 2 in place of hardware sprites (see Rejected).
- Default 2: met: landscape, panel and text stay on the ULA.
- Default 3: met: the game's own depth order and masks.
- Default 4: met: one fixed colour a kind: enemies bright red, vehicles, speech bubbles and the sight bright white, friends bright green, things to shoot for bright magenta, weapons in flight bright cyan, blasts bright yellow. The original shows every one of these colours in the view at some time.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Player colour: game ink 7, bright 1: the gun sight takes the ink of the scene (yellow 43 % of the time, white 30, cyan 16), none of its own. One fixed colour, bright white, a decision of this build: it must be found at once on every scene
- Player figure: frame 27665, 131,11-139,19: the gun sight (0x9EB6), the player's only figure
- Figure outline: mask: the pictures carry their own black ring (105 of 139 without a gap; the rest have gaps of 1 to 25 pixels, the largest the mine's blast 0x05 and the big soldier): the build closes them, 1 pixel up, down, left and right, one ring round what one object draws. NXC option `No figure outlines`, off
- Game mask: SIGHT: picture 0xBB4F, mask 0xBB4E, 16x16, rows to and fro, clear, 3 pictures 0x40 apart, bytes 2 apart: 0x9EB6 takes mask and ink in pairs, POP DE; AND E; OR D; the black between the lines of the cross is its own
- Holes: outside the mask: open
- See-through effect: no: everything is masked
- Attribute squares: none: the view has one ink for all cells
- Figure colours: fixed by scene and picture number
- Items: magazines, grenades, bottles and the animals that give them: bright magenta, the only such thing in the view
- Paint names from the start: RECOLOUR (sight, enemy, vehicle, friend, item, weapon, blast, bubble; each with body, inside and outline of its own), COLOURS, colour_identity, scenery_map (16 x 16 tiles of the landscape in the paged bank). The figures take 24 palette entries, the engine 3; 229 are free for a painter.
- Cells that hide a figure: none: ink on black everywhere in the view
- Controls: 1 keyboard, 2 Sinclair, 3 Kempston, 4 cursor, 5 define keys; keyboard Q, A, O, P, SPACE fires, M throws a grenade. Read from the menu, the code and the recording; no person confirmed them.
- Player keys: start: 1 keys (Q A O P, SPACE fires, M grenade), 2 Sinclair, 4 cursor, Q W E R T together pause, SPACE goes on and at CONTINUE
- Player keys: mouse: with the option Mouse it moves the gun sight, left fires, right or middle throws a grenade, the keys work too
- Keys seen (emulator, finished build): each line above. Choice 3 (Kempston) does nothing with the stick at rest: 0x7A9D goes back to the menu when port 0x1F reads 0, as the Next's does; a stick held while 3 is pressed is not tried. Choice 5 not tried.
- Sight: 0x9E60 column (06 to 1B), 0x9E61 row (04 to 16), in cells of 8 dots; 0x9E5C moves it one cell a pass (three frames) in each direction held, no acceleration, and tests each wall for equality, so a value past a wall would run on. The shot (0xA10A) and the grenade (0xA195) use the same two bytes later in the pass.
- Fire and grenade: no input byte is kept. 0x9EF3 calls the reader 0xA544 and 0x9EF6 (JR NZ) leaves the shot out; the grenade's reader 0xA54C has its own once-a-press flag (0xA55A) behind the JR Z at 0xA553. The operands of all six readers (0xA524-0xA553) are written by the menu: no hook can lie in them.
- Mouse: patch x 9DE8 (9E60) 06..1B limit 3C /4; y 9DEB (9E61) 04..16 limit 3C /4; left 9E91 (9EF7)=00/30; right+middle 9E91 (A553)=18/28; org 3400; ram 3F00; page 18: moved at the start of composing (interrupts off), before the keys; 4 counts a cell; the buttons change the two jumps above. The hooks lie behind the engine's own (end 0x3390); 0x4000-0xBFFF has 21 free bytes. Never with Original look, which has no page 24
- Hide 0x9CB8: the original keeps its figures +0 frames (recording): they go black with the view, 6 of 6 scene ends.
- Hide 0xA83D: the original keeps its figures +0 frames (random keys): the view is cleared here, 42 deaths and 6 scene ends.
- Rooms: six scenes, all played to their ends.
- Clean scenery: possible: with the plots left out the ULA holds the landscape alone all the time
- Smooth redesign: the view scrolls 2 pixels every three frames at most; a smooth redesign is possible later, the landscape is rebuilt from tiles every pass.
- Blitter evaluation: not used. Clearing and drawing are done by the CPU at 28 MHz, whose time is waited out anyway; see-through dots must be skipped one by one (docs/DDMA.md)
- Draws 0x9D56, 0x9D83, 0x9D86, 0x9DB3: the view, stays, clean landscape.
- Draws 0xBF61: landscape tiles into the buffer, stays.
- Draws 0xBFCF, 0xBFEB: empty and filled stripes of the landscape into the buffer, stays.
- Draws 0xA5B7: objects into the buffer (0xA599-0xA83C, one routine a width): sprite (Layer 2); the aeroplane's parts: stays.
- Draws 0x9EBC: gun sight into the buffer, sprite (Layer 2).
- Draws 0xA84F: colours of the view, stays.
- Draws 0xA57D: clears screen or view, erases.
- Draws 0xA44E, 0xA468, 0xA473: small letters and score with their colour, stays.
- Draws 0xA492, 0xA494, 0xA4A4, 0xA4AB: large letters with their colour, stays.
- Draws 0xA29B, 0xA29E, 0xA2CD: rounds and grenades left, stays.
- Draws 0xA3A8, 0xA3BC, 0xA3C7: damage bar, stays.
- Draws 0x7F91: the view dissolves, stays; the figures with it.
- Draws 0xA8AD, 0xA8C0: the map between scenes, unpacked in the buffer, stays.
- Event first start: menu, then OPERATION INITIATED, map, round text; no figures until the first copy.
- Event menu: text only.
- Event scene start: the first pass composes, the second copies: figures come with the landscape.
- Event scene end: 0x9CA4: the ink counts down, black, text, score counting, map.
- Event lost life: 0x7F79 (forced): the view dissolves in seven colours, figures too, then text and CONTINUE with a countdown, once a game.
- Event game over: 0x9FBC (forced): the high-score list, then the menu.
- Event second game: as the first start (forced).
- Event pause: Q W E R T held together stops the game (loop near 0xA517), another key goes on; test the build's sprites and pace in the pause.
  CORRECTED 2026-12-26: was "none in the code that ran; 0x9F44 tests five keys at once and can never be true", is the pause above (0x9F44 is another, switched-off test), proven by a whole scan.
- Event box: none.
- Event pick-up: a shot item disappears, the panel fills.
- Event ending: text, high score, list; no figures.
- Not understood: what the animals of scenes 1 and 2 give. Not reached: DEFINE KEYS and the joystick choices (no figures there).
- Biggest risk: the original can reset itself: a dead soldier falling past the lower edge (picture 0x25, line 0xA0) is drawn past the buffer's end over the object table, and the next pass jumps into the ROM; two of 40 forced runs, never in the recording. The build leaves the plot out and cures it: from that moment it cannot be compared with the original any more.
- Look moment 1: two small soldiers, one half behind the left edge, the other behind the sight; same places and poses, red with black edges, the sight bright white; landscape, text and panel the same.
- Look moment 2: three soldiers in the middle, a cyan weapon cut by the view's lower edge, a magenta magazine beside it; each where the original has it, nothing of the ground shows through.
- Look moment 3: a parachutist in front of the house, the helicopter above him cut by the top edge, two soldiers cut by the left and right edges; cut at the same dots as in the original.
- Look moment 4: two parachutists, one over the wall, two soldiers below; same as the original, the sight clear on the wall's edge.
- Design asks: effects, outlines, colour differs
- Pace start: 60-66:1; 1050-1055:0
- Pace keys: Q, A, O, P, SPACE
- Pace loop: 0x79C6: 1.0000 worked out over the recording: 792 waits, 6 with hook work, 0 end a frame late
- Pace loop: 0xA235: 1.0000 worked out over the recording: 3930 waits, 58 with hook work, 0 end a frame late
- Pace loop: 0xA83E: 1.0000 worked out over the recording: 55 waits, 24 with hook work, 0 end a frame late
- Pace pass: 0x9AD1
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 1356: 7 open pixel(s) at (84, 76)); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 5 of 15 figure(s), never told from the scenery in the sprite's place and pose (first frame 1356 at (80, 79)); 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: Every figure in a colour of its own kind
- New feature: Black outline round every figure (option)
- New feature: Dots beside the view are cut off (option)
- New feature: Shooting the boss's gun flash no longer crashes
- New feature: A soldier falling low no longer resets the game

## Results
- demonstrated (simulator), this build: the whole recording, 35,396 frames, all six scenes: 8,576 passes, 8,570 copies, 37,964 figures of 117 picture forms, 8,576 sights, 12,311,342 figure dots, 40 steps of fading, 55 clearings, 6 changes of the memory bank: registers, R, memory, screen and Layer 2 IDENTICAL after every one.
- Unit cases through the game's own code (every picture of all six scenes, every width at every column, the aeroplane, fading, dissolving, the bank, the gun flash, a soldier falling low, callers at 3.5 to 28 MHz, the options) pass; 16 broken builds caught.
- Looked at, original beside build: all six scenes, 13 moments: soldiers, two behind each other and one behind a car, a helicopter cut by the view's edge, a large soldier with an item, a blast, speech bubbles: same places and poses, solid, landscape whole.
- Mouse option (emulators, no real mouse): the sight stops at columns 6 and 27, rows 4 and 22; of five shots on a figure four hit, one unclear, five beside none; right or middle held throws one grenade (also in MAME). Simulator: 40 passes, same keys and R, mouse still: registers, RAM as the original's.
- Page 24 (OverSpec, the real build in play, register 0x51 at each stop): sites 9DE8, 9DEB, 9E91 and hooks 3400, 3482, 3504: 290 times each, lowest and highest 18; interrupt 5D5D: 291 times, 18, never inside a hook (interrupts off there). One level, 870 frames.
- Not proven: a real mouse; any board; DEFINE KEYS and the joystick choices (no figures there).

## Engine (as built)
- Pictures: 562 pictures of six scenes and the sight stand ready coloured, one byte a dot, in 13 pages of 8K. Each kind has its own palette entries for body, inside and line, so options and a paint file's "figures" change the palette only.
- No figure outlines: the line's entries become see-through; the same code runs at the same speed.
- Stray dots: the original draws figures into columns beside the view's right edge that its copy partly shows; the build cuts them off, an option shows them.
- The aeroplane that waits in scene 5 belongs to the landscape: it is plotted into the buffer; its shape is cut out of Layer 2 only when something was drawn before it in the pass.
- Time: counted by rows and dots, 28 MHz as 6.4 times 3.5 MHz (memory waits); what a pass wins against the original is waited out at its end, what it loses the next pass makes good.
- Registers and R leave every hook as the original's code leaves them. No interrupt comes while a hook runs.
- The original's plotter writes past the end of its buffer, into the object table, for wide pictures at the bottom right and for 8-byte-wide pictures on odd lines; the build does not.

## Start-up pictures
- From 1.6 the 13 pages are made before the game starts from the player's own copy (`Patch.recipe`, nexclash/startpics.py; the asm's `pics`): 0.98 s at 28 MHz; maker in banks 32 to 34. `nexclash.derived`: 9,684 bytes of pictures before, 0 now; 386 bytes of copies stay.
- Against the builds that carried them (ac145e3f, options caa7d097, f22f1f97, 6861e9f3): every page but the loader's the same, in the model and in OverSpec, palettes too; painted builds too. Planted faults stop the build.

## Pacing measurement
- measured (emulated Next with memory waits, sprite build against plain, the same 13 states of the recording, 99 passes with equal object tables, T from the interrupt to the HALT): 1.0014 of the original's time together; single passes 0.985 to 1.019 (-2,526 to +3,186 T of about 160,000). A view without figures is 1,550 T longer (1.0 percent), a crowded one 2,300 T shorter.
- measured (emulated Next, 600 updates, same keys): 1.0 percent longer and 3.9 percent shorter in two runs, not the same play: the HALT's wait feeds R, the game's random numbers.
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz), whole recording: the replaced parts take 1.021 of the original's time, 674 T a pass of three frames (210,000 T); 99 percent of the passes at most 4,121 T more, the worst 8,232 T. Against the free time of each pass 3 of 8,576 come one frame later.
- Free time at the HALT in the original (simulator): 210 T at least, 1 percent of the passes under 3,306 T, half of them over 43,220 T.
- measured (the check's own meter, emulated Next, recorded keys at the same passes): 1.0097.

- measured (emulated Next, option Mouse, keys / mouse): 3.005 and 3.000 frames a pass, off 3.015 (another play). The hooks take 1,356 T a pass (about 1,541 moving) of 210,000 (simulator).

## Dependency investigation
The whole recording was played with what the figures write taken out of the buffer at once: every frame replays, the screen equals the clean landscape at all 2,579 moments compared, memory is equal but for the buffer. So the game never reads its picture back. The verifier compares registers and all memory again at every hooked place.

## Lessons
- [local: this game loads another picture table for each of its scenes] failed: the same number is a chicken, a bubble or a big soldier from scene to scene. Warning: list pictures by scene before naming kinds, and look at the numbers never shown too. Cost: 10 minutes.
- [local: the recording of this game shows no death, so forced play did] worked: 40 random runs showed that the view dissolves at a death, which the recording never shows, and a crash of the original itself.
- [local: this game keeps its menu text where the survey saw free bytes] failed: the survey's tail lies on the menu's text. Warning: scan over the whole recording, menus included; a drawing buffer is no safe place either: figures over its edge read the outer columns before they are written (frame 1173); bytes that are put back need no such place. Cost: one check.
- [local: this game reads object kinds past the end of its own table] worked: a count of data reads below 0x4000 found objects taken from ROM bytes.

- [local: only this game has a figure that belongs to the landscape too] failed: the big aeroplane, plotted in the buffer and cut out of Layer 2 as well, made passes up to 20,600 T too long; 185 of 8,576 would have lost a frame. Warning: compare every pass's time with the free time at the HALT, not the average. Cost: one round
- [local: this game has its object table right behind the view buffer] worked: the comparison of all memory after each picture named two overruns of the original that nobody had seen

- [local: the crosshair has lit lines with one dot between them] failed: the look counts 16 black dots in its inner corners as a second outline pixel, although each touches a lit dot. Warning: a thin open figure needs its own look at item c. Cost: two rounds

- [local: this game's menu writes the operands of its key readers] worked: a game that stores no input byte is fired by changing the jump behind its key test, held and put back each pass; the operands of the key readers were no place, the menu writes them. Cost: one read of the code.
- [local: this game's high-score text is such a place] failed: a trial's hooks at 0x7C00 crashed the game before play, text from 0x7DA7 is read at the start. Warning: scan the trial's own run first. Cost: one round

## Friction
- reuse: [local: the replay core of the bobby_bearing design]
- retries: [repair: an outline pixel that touches the figure is no second pixel out] the free look check stopped twice at the gun sight's inner corners; the start-up tail over bytes the game reads, an undeclared scratch byte and a start key pressed too early were ours
- environment: [none: no workaround]
- hand-rolled: [local: proof, forced play and route trial at the design; a side-by-side picture sheet; not kept]
- scratch: [none: nothing kept]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used

## Lesson use
- lesson.back-buffer-displayed-frame: used (figures change with the visible copy)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, unit cases, planted faults, free pre-check; no counted check yet).
- 2026-12-27 stage B1 and B2 passed at the first counted check; whole recording verified; JNext and OverSpec looked at.
- 2027-01-03 1.6: Mouse; start-up pictures.
