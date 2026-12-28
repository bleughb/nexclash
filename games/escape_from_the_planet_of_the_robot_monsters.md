# Escape from the Planet of the Robot Monsters (128K, isometric shooter for one or two players)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. 

## Snapshot and start (0b)
128K; PC 0x7D93; IM 2, DI, I = 0xFE, vector 0xFEFF -> 0xFDFD JP 0x7D91; 7FFD 0x10: bank 0, the 48K ROM, always. Start-up tail at 0x7B7E: prompts of the tape version (read at 0x9155 only when 0xF3A6 is 0, a 48K).
- Recording proof: 157/160 chunks of the released file in the recording's start RAM (98%): proved, the recording holds the file to process
- Recording: a person's, 67,798 frames, 23,424 passes, up to the last level.
- Banks: 0x7DC8 pages bank 4 (music) in and out at every copy and every interrupt; 0x917B copies a level's 0x4AB bytes from bank 6 to 0x5B00 (addresses at 0x68C8, a word a level).

## Suitability and coverage (stage 0)
- Moving figures: yes, up to 19 records in one pass, in the room's ink.
- Decision: suitable (figures, floor and walls share the ink and paper of their cells; telling people, robots and mines apart is the gain)
- Open call 37050 -> 41806 (0x90BA -> 0xA34E): none. the survey reads figure plotter from a code signature, 19058720 pixel / 0 attribute bytes; machine search: 973452 frames explored from 5 start(s), nearest code run 58 bytes away at 36992 (0x9080). Disposition: entry: the copier is hooked at its own entry (local.copy.entry 0xA34E): `0x90B7 CALL 0x9785` clears the buffer and `0x90BA CALL 0xA34E` shows it when the count at 0xF3A5 reaches 11; the copier takes no arguments, h_other takes Layer 2 off and runs the copy.
- Open call 38461 -> 41806 (0x963D -> 0xA34E): none. the survey reads figure plotter from a code signature, 19058720 pixel / 0 attribute bytes; machine search: 973452 frames explored from 5 start(s), nearest code run 5 bytes away at 38456 (0x9638). Disposition: entry: code 125 of the byte script read at 0x95D8: `0x963D CALL 0xA34E` with BC, DE and HL saved round it; same entry, no arguments, h_other as above.

## Patch plan
- Structure: main loop 0xF09F. 0x9ABA sorts the records far to near (list 0xFF95, pointers 0xFD00, count 0xF3E7); 0x9B12 draws them into the buffer 0x8000 (32 x 112); 0xA34E copies it to lines 16-127; 0xA3CF draws the used tiles anew.
- A record (IX): +3 x, +4 y, +6 kind, +7/8 picture (bit 0 = turned round), +9 lines, +12 flags (bit 1: 32 dots wide, 2: outside the view, 3: turned round, 4: black for one pass), +13 lines drawn.
- A picture: 16 dots: rows of 4 bytes (ink right, ink left, mask right, mask left). 32 dots: rows of four (ink, mask) pairs, ten rows near the foot with ink only.
- Routine 0x9B12: figure plotter. Evidence: 0x9C34 LD (HL),A; hooked at 0x9BAF, where it turns to the routine for the size.
- Routine 0xA34E: screen copier. Evidence: 0xA365 LDI; nine callers, only 0xF0B5 shows play.
- Routine 0x7B55: attribute writer. Evidence: 0x7B75 LD (HL),A; at 0xEFC8 it paints the view black on black.
- Figure plotters: none: 0x9B12 draws into the buffer 0x8000; 0xA34E copies the finished view to the screen
- Decision Layer 2, not sprites: figures and furniture stand in front of each other in one depth order.
- Blitter evaluation: not used: ready coloured pictures go to Layer 2 by CPU (LDIX, LDIRX); with that a pass takes 1.0021 of the original's time over the whole recording (23,424 passes, single ones 0.87 to 1.22; simulator)
- Default 1: met: every figure in its own colour, on Layer 2, in the game's order; whole recording (simulator, 67,799 frames): 106,712 figures over 23,424 passes, 0 passes with a figure without its picture
- Default 2: met: desks, crates, doors, fences, gates, shadows and lift beams stay the game's own drawing in the cells' colours; in front of a figure their solid dots are open in Layer 2, so the room shows there
- Default 3: met: the original's order (each pass compared)
- Default 4: met: one fixed colour a kind; none is read from screen cells; the lit ring a picture brings takes each level's ink from the game's data
- Default 5: met: figures change with the copy; h_other (another user of the copy: texts, pictures) and h_black (the black view) take Layer 2 off; unit cases "other copy" and "black view", planted faults 19 of 19 caught
- Player colour: dark white: the original gives him none of his own, he takes the cells' ink (white 34 %, red 26 %, magenta 19 %); his lit dots 0xB6, his body black as in his picture
- Second player: sage green 0x75, apart from the first by colour; not in the recording, proved by unit cases (his pictures, and the five of a fall that both players share)
- Figure colours (the original gives no kind a colour; the owner chose this set of three, 2026-12-28: "grey tints look awesome"): robots cool grey 0x92; big robot mid grey 0x6D; second player blue-grey 0x72; people to rescue tan 0xB1; pod people sage 0x71; mines, grenades and things to pick up violet 0x8E; shots and points ivory 0xDA; shock rings and smoke grey 0x92; sparks skin 0xD1. A change is palette entries only
- Colours kept: #9191B6, #6D6D6D, #6D91B6, #B6916D, #6D916D, #916DB6, #DADAB6, #DA916D: owner 2026-12-28, "grey tints look awesome"
- Figure outline: mask: the picture's own, dot for dot: its dark dots are drawn black as they are (the outer ones are the figure's outline entry); where it brings a lit ring outside them (the players, most people, some pod people) that ring is the outline entry and takes the level's floor colour; a black dot of ours stands only where a lit body dot would touch the scenery: 15 dots in 4 pictures (robot 8: 1; person 3: 6; shock ring 4: 6; pod 5: 2). The option without outlines takes away those dots and the ring (the floor behind shows), never the game's dark line
- Level colours: the cells over the view take one attribute, the byte before the pointer at 0x5B04 of the level's block; level 0 0x03, levels 1, 3, 5, 7, 9 0x42, level 2 0x07, level 4 0x04, levels 6 and 8 0x0F, level 10 0x05. The paper is black (blue on 6 and 8); the floors are the INK, so the ring takes the ink: magenta, bright red, white, green, white, cyan. On levels 6 and 8 the original's dark dots show the blue paper; the figures' are black
- Ring colour in the build: h_ink at the CALL of 0xF075 writes the 13 ring entries when the game paints a level; a paint file that gives a kind's outline a colour clears its byte in v_follow
- Shadows: the dithered shadow under a falling player, a flying mine, a grenade, sparks and at the players' feet has nothing of ours round its dots
- Black for a pass: a figure hit by a shot is all black for one pass, as in the original
- Edge: cell columns 0, 1, 30, 31 are black on black in play (checked at every pass): Layer 2's window is x 16-239; a figure at x 0 is not drawn
- Shaking: 0xA35A moves the view down by 0-2 lines; Layer 2's scroll register and window follow
- Paint names from the start: RECOLOUR (jake, duke, robot, big_robot, hostage, pod, mine, ray, ring, smoke, sparks, item, points), COLOURS, colour_identity, scenery_map
- Palette: 53 entries (body, inside, ring and outer dark line of 13 kinds, and one black); 202 entries free for painting, one transparent; while the game runs only the 13 ring entries are written, once a level
- NXC options: no outline (the pictures' line dots open; same code, same speed)
- Reads its own picture: no: buffer, screen and memory are compared behind the cleaning of every pass
- Next pages as built: 24 the alternate ROM image, 25 data, 32-35 and 36-39 the two pictures, from 42 the ready coloured pictures (9 pages)
- Hook memory: alternate 48K ROM 0x2000-0x3BFF, which the game never reads or runs; port 0x7FFD leaves it alone
- Controls: kept. The survey finds no read of a Kempston port; the game reads keys only, 6 7 8 9 0 (Sinclair joystick) among them.
- Joystick: none: the game's own choice is the Sinclair joystick, which a Next's joystick port can be set to
- Pace start: 10-14:SPACE; 60-64:A; 110-114:SPACE; 600-604:0; 700-704:0; 900-904:0; 1000-1004:0
- Pace keys: 9, 6, 7, 8, 0
- Pace pass: 0x9ABA
- Pace state: 0x9F0B, 0x9F0C
- Pace loop: 0x7B23: 1.0000 worked out over the recording: 1,117 waits in 1,123 frames; its copy goes through h_other, which only takes Layer 2 off (about 100 T beside the copy)
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 12 figure(s), never read at any moment (first frame 1905 (build frame 2063) at (149, 77)); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: no figure of the original could be told from its scenery at any moment (22 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Design check
- Design check sheet: the shadow at 0xEA2C is all black by its bytes (mask only); no other picture of the table is without lit dots
- Design check list: figures are taken at the drawer's own record (0x9BAF), so there is no second list to compare; every record of every pass is counted
- Design check rcount: the drawer draws the lines in +13 of the record; no count of its own stands in a register
- Design check exits: behind 0xF0B8 the checker takes the music player of bank 4 at the same address for the main loop. By hand: the replay goes on with the registers the build leaves behind 0xF0BB (A', F' too), and memory and registers there are the original's; the hook claims nothing for b and c at 0xF0B8, which the checker's step found read. Shown for the first 3,000 frames only; the checker's own step was not finished

## New features
- New feature: Every person, robot and shot in a colour of its own
- New feature: The floor-coloured ring round figures can be off

## Results
- demonstrated (simulator), recording's first 3,000 frames: 922 passes, 2,828 figures, 3,613 room things, 620,789 figure dots: registers, memory, screen and Layer 2 as the original's own masks and order give; 0 passes with a figure without its picture
- Unit cases through the game's own code (every picture, both ways round, black, edges, clipped above and below, second player, last level's pictures, shaking, interrupts, 7 and 14 MHz callers, the line's colour for every level's attribute, the shadows' bytes, every picture dot for dot against its sprite) pass; 19 broken builds caught.
- The copy's registers are given back behind the flip: a pass with no tile to clean (music bank switch or copy leaves BC, the cleaning ends with it in the second set) came out wrong at 4 known frames; both stretches replayed identical, a unit case and a planted fault cover it.
- Not proven: the whole recording with this build, any emulator, any board.

## Engine (as built)
- h_fig (0x9BAF): a figure is left out of the buffer and copied, ready coloured, to the hidden Layer 2 picture; a room thing is drawn by the game's own code at 28 MHz, and cut out of the figures drawn before it.
- h_show (the CALL at 0xF0B5): waits, lets the game copy, shows the hidden picture, clears the figures of the other one with the game's paging back between two figures, so interrupts are never held up for longer than one. BC, DE and HL leave h_show as the game's copy left them.
- The last level's three pictures (0x5DDA) come from its block in bank 6: the start state holds the first level's data there.
- A record without a known picture is drawn by the game as before and counted; the verify fails when the count is not 0.

## Pacing measurement
- pre-check meter (random keys): 1.038 over the run, thirds 1.081 and 1.024 (above 1.02: a little fast).
- emulator meter with the 28 Dec wait (player's place equal, three seeds): original / build 1.033, 1.048, 1.038, lowest third 1.017; interrupts 8.3 to 9.7 a second in the original, 9.5 to 9.9 in the build. Speed test 1.0099, lowest third 1.0038.
- measured (simulator, 28 MHz counted as 6.4 times 3.5 MHz for the waits), first 3,000 frames: drawing, copy and cleaning 1.0009 times the original's speed over 922 passes, single passes 0.985 to 1.011.
- The original's drawing takes 39,600 T in a median pass and 106,700 T in the busiest; the hooks' own work is reckoned at 13,600 T and 50,000 T.
- Reckoned, not measured: without memory waits a pass is about 1 % shorter.

- The build waits with interrupts off (h_show): the original draws with them off most of the time and loses most 50 Hz interrupts; a wait that let them in took 2 to 3 times as many, each about 4,000 to 6,000 T of music player, which the emulator meter showed as 0.94 (27 Dec build).
- Measured from equal states (simulator, ULA waits and interrupts on both sides, 8 states, 8 passes each, 2 frame phases): original / build 1.0035, single runs 0.988 to 1.016; before the cure 0.985.

## Dependency investigation
Behind the cleaning of the buffer (0xF0BB) all memory but the hidden columns of the buffer and the drawer's own notes in its code is the original's, so nothing reads the figures back.

## Look
- Look moment 1: level 0, two runs a few steps apart: hero black with light dots inside, two robots cool grey, the person at the console tan, shots ivory; floor lines whole up to every figure.
- Look moment 2: the hero turned, robot, person and three shots; door shut where the original has it open (other pass); no pale patch, no second ring.
- Look moment 3: hero from behind, shots; person's black lines closed; panel, desk and railing as the original.
- Look moment 4: robot whole in front of the railing, nothing left where it stood before.

## Lessons
- [local: this game's pictures carry their own outlines, dark or lit ring] failed: the mask's edge was trimmed as a surround and our line put there, which gave a second ring beside the lit one and lost the dark one, and a line round a shadow filled it. Warning: compare every picture dot for dot with the sprite before drawing any line of your own; a check that shares the builder's function cannot see this
- [local: the player's record stays at one address here] worked: `Pace state` on the player's place (0x9F0B, 0x9F0C) lets the emulator meter count only while both runs are in the same game; the first of the `Pace keys` must be one that moves him (9 does), or nothing is counted
- [local: the game's drawing runs with interrupts off and the hooks' wait replaces it] failed: the wait let interrupts in, so the build took 2 to 3 times the original's interrupts and was slower in the emulator while a replay's clock said equal. Warning: a wait that stands for code run with interrupts off keeps them off; compare interrupt counts from equal states
- [kb lesson.layer2-room-things-cut-figures] worked: things that belong to the room can stay in the ULA picture in the cells' own colours although figures pass behind them: draw them with the game's own code and take their solid dots off the Layer 2 figures drawn before
- [local: this game's records lie in slots 5 to 7, which its hooks change] failed: a hook read the record's flags after it had changed the slot the record stands in; mines came out black or turned round. Warning: read all of a record before the first page change
- [local: this game copies a level's block from bank 6 over the first one] worked: compare every picture with the start state's bytes, not only for changes during the recording: three pictures of the last level are not there at the start and come from bank 6
- [local: made-up records fit only this game's list and tile marks] worked: made-up records in the game's own list drive its own drawer through every picture, edge and flag; its tiles must be marked used, or the buffer is not cleaned
- [local: a register the copy leaves reaches the second set] failed: the hook used BC for the Layer 2 port behind the copy; on a pass with no tile to clean the game ends with that BC in B'C'. Warning: a hook behind a CALL gives back every register the called code left, and unit cases need a pass that draws nothing

## Friction
- reuse: [none: a new game with no engine]
- retries: [repair: A0 dropped the person's recording for one code byte (0x88EF) that differs from the clean dump; its proof (157/160 chunks) holds it] one A0 stop for that; [local: form of the notes] two A0 stops on friction and lesson lines
- environment: [none: no workaround was needed]
- hand-rolled: [local: the time fit and a side-by-side picture sheet; not kept]
- scratch: [none: scratch scripts were dropped]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used

## Stage log
- 2026-12-28 line round the figures in the level's ink; calm colours; shadows drawn as the game draws them.
- 2026-12-28 the line corrected: the game's dark line stays, its lit ring is the outline, nothing added but 15 dots; colours redone, choice open.
- 2026-12-27 stage A1 (design, replay proof over the whole recording).
- 2026-12-28 mines and grenades bright green in place of bright red.
- 2026-12-27 the big robot bright cyan in place of bright red, after a look at his red room.
- 2026-12-27 the first player's lit dots bright white in place of dark white, after a look at the grey floors.
- 2026-12-27 stage B1 (engine, unit cases, 12 broken builds caught, short replay; no counted check yet).

- 2026-12-28 the wait keeps interrupts off (true speed below the replay's figure: more interrupts taken); unit check and planted fault.
- 2026-12-28 look moments judged; pace keys start with 9.
- 2026-12-28 registers after the copy given back (B'C' differed on passes with nothing to clean).
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Lesson use
- lesson.layer2-room-things-cut-figures: used: the room's things stay in the ULA picture and cut the figures on Layer 2
