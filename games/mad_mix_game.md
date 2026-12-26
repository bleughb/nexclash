# Mad Mix Game (128K, scrolling maze-eater, one sprite queue)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed (2026-12-23), beta; B3 (the full-recording stamp) waits for the owner's look and a board test. Inputs: mad_mix_game.z80 (the recording's start state), mad_mix_game.rzx (133018 frames, person), file to process Mad Mix Game (1988)(Topo Soft)(ES).tzx.

## Snapshot and start (0b)
128K, PC 0x9510 (inside the interrupt handler), IM 2 (I=0xF6, vector 0x6060 -> JP 0x950F), SP 0x5FEF, border 0, 7FFD 0x10 with bank 0 at C000. The snapshot is at the title menu. Plain .nex: tail at 0x5B01; simulated boot not run (128K).
Start keys (tried in the simulator): 0 starts ("0 JUGAR"), "FASE 1" waits for a second 0; `50-60:0; 200-210:0` reaches play (dry run pass, 123 passes of 0x95B0 in 600 frames). 5 ("5 DEMO") starts the game's own demo: the same play with the game moving him; the pace and the look use it (no title passes in the count, no death every 80 updates as with one key held).
- Recording proof: 131/186 chunks of Mad Mix Game (1988)(Topo Soft)(ES).tzx in the recording's start RAM (70%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (player, ghosts and items in the recording's preview frames). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable
Recording of the file to process: proved by content (131 of 186 chunks).

## Observations (basis; scope: this recording)
- observed: 0x950F (interrupt handler) calls 0x9534 and 0x8F55 (DI, table-driven; looks like sound). 0x9534 runs when the flag 0x91C2 equals 1: 0x95B0 (copier: attribute LDIR, then an SP-driven pixel copy of the buffer at 0xE400 area), then 0x945A between OUT (0xFF),1 and OUT (0xFF),0.
- observed: 0x945A walks (0x91C9) records of 10 bytes at 0x9F9A, masked (POP DE; AND E; OR D; LD (HL),A) straight to the screen after the copy; record +2/3 screen address, +4 rows, +5/6 graphic stream, +7..9 opcodes it patches into its own store sites (clipping). 0x91D0 fills one record (refuses when 10 queued); 10 CALL/JP sites (0x621C, 0x625D, 0x64F0, 0x6639, 0x81A9, 0x844F, 0x8568, 0x8705, 0x9198, 0x9967).
- observed: 0x967D / 0x972A / 0x9899 compose the scrolling map into the buffer (0x5B00 up, LDI runs). Flag 0x91C2 is written at 0x9677. LD A,R at 0x83C0 (random numbers). No 7FFD paging write seen over the recording; no bank switching.
- observed: the recording survey covers the first 15000 of 133018 frames; 0 open calls below machine-played.
- inferred: every moving figure goes through the one queue and 0x945A, so one hook point (0x945A or 0x91D0) can replace all figures; the player is one of the queued records (which is not told).
- unknown: which record is the player; figure colours (cells of the map, yellow or white by level); whether 0x91D0 also draws into the buffer (the survey's role table counts 1.5M buffer bytes under it); what OUT (0xFF) is for; later levels beyond the frames surveyed.

## Patch plan (STANDARD 4-5)
- Routine 0x945A: figure plotter. Evidence: 0x9497 LD (HL),A
- Routine 0x95B0: screen copier. Evidence: 0x9609 PUSH BC
- Routine 0x95AB: attribute writer. Evidence: 0x95AC LD (HL),A
- Routine 0x91D0: other. Evidence: 0x9240 LD (IX+2),L
- Roles (read at A1): the game builds the view in a buffer at 0xE400 and queues its figures (0x91D0: A bit 7 = mirrored, bit 6 = upside down, bit 5 = panel, B = graphic 0-63, D = y, E = x / 2, at most 10). 0x9675 sets 0x91C2 and halts; the interrupt handler then runs 0x95B0 (colours, then 144 lines pushed to the screen) and 0x945A (masks the queued figures onto the screen) and empties the queue. No figure is erased: the next copy covers it.
- What is wrong with the original's picture: the copy takes almost one whole frame (69,568 T), so for the first frame of every update the view shows with its old or no figures: figures flicker at every step (3 of 12 pictures of the player command show no player). Figures have the level's one colour, black lines on it, and vanish in the patterned floor; only the player gets a square of another colour (0x95D6-0x95E2, 3 x 2 cells).
- Routine notes: census of the recording, all 133,018 frames, 36,868 updates, no desync: 1 to 4 figures in most updates, never more than 9 of 10 places; updates 3 frames apart in 50%, 4 in 42%, 2 or 5 in the rest. Player: CALLs 0x621C, 0x64F0, 0x6639 (graphics 0-25, 57), and 0x8705 at the fixed middle place while he dies (0, 3, 6, 58-61); shot 0x625D (26); ghosts 0x81A9 (27-36); the two other creatures 0x844F (37-39) and 0x8568 (45-53); bursts and points 0x8705 (40-44, 54-56, 62); lives 0x9967 (2, in the panel). Never upside down (A bit 6 is 0 in every call). All 63 graphics but the blank 63 ran.
- Design: the figures leave the ULA and become sprites. The plotter 0x945A keeps running in full, but its six AND E / OR D pairs (0x9495, 0x949B, 0x94A1, 0x94A7, 0x94AD, 0x94B3) are AND A / OR A: the same time, and every store writes back the byte it read. (A1 planned to change the 24 bytes of the clip table 0x94E0; that would have left other bytes in the game's records and in its own code, so B1 patches the plotter: the game's memory stays the original's.)
- Hook e_note at 0x92DD (LD A,(0x91C3), inside the queue routine): every refusal is behind it, interrupts are off (0x92DC) and DE, BC are free, so it keeps x, y, the picture and its direction beside the record in 182 T and gives R back exactly. (A1 planned 0x91D0, where interrupts are on and refused figures come by too.)
- Hook e_show at 0x9547 (CALL 0x945A, in the interrupt handler, interrupts off): shows the (0x91C9) queued figures' sprites in queue order in one burst, hides the rest, then runs the original 0x945A. It runs about 3,000 T into the frame after the copy, before the first line of the window (line 16, about 17,900 T): figures and view change in the same frame, no tear, no flicker.
- Hook e_after at 0x954A (XOR A / OUT (0xFF),A after the plotter): the caller's speed back, the wait, R as the original's, A = 0. The sound that follows runs at the game's own speed.
- Panel figures (0x9967, the lives, y 154: a view figure is refused there) stay on the ULA: e_show draws them itself, with the game's own shifted picture.
- Site 0x95D6: LD A,(0x6037) becomes LD A,(0x6018), the level's colour: the player's square is painted in the level's own colour, same time.
- Port 0xFF: 0x95F1, 0x9545 and 0x954B write it; on the Next that is the Timex screen mode. The first two become IN A,(0xFF) (DB FF), as the finished Mad Mix 2 does: same bytes and time, A is not used after them (checked: 0x95F3 loads SP, 0x945A loads A); the third is behind e_after (in the plain build IN A,(0xFF) too: 0x8F55 loads A).
- Hides: sprites off at 0x9174 and 0x918D (frame and menu drawn), whenever e_show runs with an empty queue, and when the view's ink is its paper (a fade). A message over the view does not hide them: the original's figures stay on the screen under it too (checked at every frame of the replay).
- Patterns: 63 graphics at 0x9E8E (word, flags, rows), 24 x 24 with their own mask, never rewritten but for their direction (0x93DB turns a graphic round in place: the engine takes them once from the file, facing their first way, and uses the sprite's mirror flag). With the outline they need 192 parts of 16 x 16, more than the 128 the sprite memory holds: each update sends the patterns of its own figures (up to 4 a figure) between the copy and the first line of the view.
- Chosen: none: each update's own patterns are sent, at most 40 (5 KB), done before the beam reaches the view and paid for by the plotter's time. Rejected: optimise.pattern-cache (not needed: nothing is on the screen while they are sent, and sending costs less than the plotter saves); patch.scratch-redirect (not needed: the plotter writes back what it read); patch.xor-overlay-keep-ula (masked: 0x9495 AND E, 0x9496 OR D).
- Blitter evaluation: CPU: 1,300 to 2,000 bytes an update as a rule (10 to 16 parts), 5,120 at most, in blocks of 128 by OUTI at 28 MHz (about 260 T each, at 3.5 MHz T), 5 attribute bytes a sprite; the plotter's saved time pays for all of it, so a faster upload would only lengthen the wait (docs/DDMA.md); the copier 0x95B0 stays as it is, its time is the game's pace.
- Nearest finished game: Mad Mix 2 (same authors and core: copier, port 0xFF, printer) for the machine side; Gyroscope's design (masked plotter kept running without effect, sprites shown in one burst) and Nebulus for the figures. Different here: figures come from a queue, so one hook sees them all.
- See-through effect: no: 6 figure plotter(s) measured, none draws the scenery through its figures; the default (solid) stands
- Default 1: every queued figure a sprite: player in all his forms, ghosts, the droppers, bursts, points.
- Default 2: maze, tiles, frame, lives, score, messages stay on the ULA.
- Default 3: depth: queue order, later over earlier (enemies first, player and his shot last), all in front of the maze, as drawn.
- Default 4: one fixed colour per figure by its graphic number: player (0-25, 57-61) dark white, player's shot (26: four black dots with no body, so the dots take the colour, in a black line) bright yellow, hunting ghosts (27-32) bright red, frightened ghosts (33-36) bright cyan, the two other creatures bright green (37-39) and bright magenta (45-53), bursts and points (40-44, 54-56, 62) bright white. The black lines inside stay black.
- Figure colours: game: first ghost, second ghost, third ghost, fourth ghost: the game itself turns each ghost from hunter to frightened and back (flag 0x6021, read at 0x8175 to pick its pictures): bright red while it hunts, bright cyan for as long as it can be eaten. By the flag and not by the picture, as the game has one picture from behind for both (31, 32) and for the last 50 updates shows both faces in turn (0x817B-0x8184); that warning stays, in cyan.
- Default 5: sprites off in the menu, on level and message screens, and in the view while nothing is queued.
- Player colour: dark white (the default); in the original he has the level's colour, or a white or yellow square.
- Player state: while a power lasts the original flashes his square (0x6037, 0x616B-0x6192). The build shows it by the game's own pictures of him (other graphics 3-25), his colour stays. No `Player in game colour` option: the game gives him no fixed colour of his own (0x6037 follows the level).
- Player figure: frame 8071, 128,79-145,95: the round figure at the fixed middle of the scrolling view, queued after the enemies by 0x621C with E = 64, D = 56
- Figure outline: shape: bright white, 1 pixel, up / down / left / right of the whole figure (its body and its own black line). The original clears a light surround round every figure, in the level's colour, so it stands off the black pattern of the floor; A1 left it out, and on the grey levels the dark white player was then hard to find. One colour for all figures (palette place 15, `RING`), changed in one place. NXC option `No figure outlines`: pattern data alone (figpaint).
- Paintable: black lines 2, type colour 1, outline 15; 3-14 free.
- Figure body: mask 0 with no ink, enclosed by the black line: solid in the figure's colour; pixels outside the line are open (between the hippo's legs, round the shot).
- Items: the pills are tiles of the maze (they scroll with it, in its colour, no square) and stay; everything the queue draws is a sprite.
- Unconvertible: the special squares and tracks that are maze tiles, the pills and the door stay as the original.
- Effects in this game: bursts and points are queued figures like the others: same picture, time and place, drawn by sprites; the level's colour flash (0x61A1) stays as the original.
- Paint names: player_0..25, shot, ghost_27..32, scared_33..36, creature_37..39, burst_40..44, dropper_45..53, points_54..56, player_gone_57..61, burst_62.
- Scenery hook: an empty stub at the end of the copy (0x9543), for painted maze tiles later (Mad Mix 2's Enhanced shows the way).
- NXC options: `No figure outlines`. `Smooth scrolling` later (the view moves 4 pixels an update of 3 to 5 frames; patch.inbetween-views).
- Risk: on the dark white levels the player's body has the floor's own colour; the outline sets him off, as the surround and his white square do in the original.
- Pace: every update lasts as long as the original's. e_note costs 182 T a figure, e_show about 120 T an update and 260 T a pattern (28 MHz); the plotter, which shows nothing now, runs at 28 MHz too and e_after waits out its own time less those costs (tables PAD, PART_TURNS). In the emulator, update by update on the game's own demo while both runs hold the same game (45 updates, 1 to 6 figures): within about 50 T on average, of 200,000 to 330,000. Target 1.00, floor 0.96. Two free runs part after 80 to 90 updates (see R below), so a ratio over a free run compares two different games.
- Registers and stack: e_note uses DE and BC only (loaded at 0x930E-0x9316 before use); e_show may use everything but SP (0x945A reloads IX, the handler saved the rest at 0x950F). 0x945A and 0x95B0 use SP as a data pointer, no hook runs inside them.
- Memory: hook code, variables and tables are one RAM page at slot 1 for the whole run: over the whole recording the game reads no ROM above 0x0315 (0x0000-0x015F for a delay, the rest for noise and random numbers), runs none, never pages, and its handler does not touch slot 1. The game's memory holds nothing of the build but its patched bytes. The start-up tail keeps 0x5B01.
- ROM bytes: 28 of those the random numbers read (0x83C4 XOR (HL), 0x0002-0x0073) differ in the Next's own ROM; no other instruction reads them but the delay: other random choices, nothing else (rom_paths_known).
- R: 0x83C0 LD A,R feeds the ghosts' choices: both hooks give R back exactly. HALT counts R too, so any hook time changes the ghosts' later choices: two free runs part after about 85 updates (a different game, not a slower one).
- Controls: the menu has keyboard, joystick and Sinclair choices and redefine (its own Kempston choice stays); nothing to add.
- Pace start: 50-60:5
- Pace pass: 0x95B0
- Default 2: met: nothing but the figures left the ULA: at every update the view on the build's screen is the game's own buffer (0xE404) byte for byte, and every other screen byte is the original's, the lives in the panel included.
- Default 3: met: sprite numbers rise in queue order, so a figure queued later is in front; overlapping figures in the replay show the original's pixels.
- Default 4: met: seven palette groups set once at the start-up (setup, `palette`), the outline the same bright white in all; each sprite carries its picture's group; nothing is read from the cells.
- Look moment 1: the same place of the maze; the player at the view's middle, solid dark white with his black lines and a clean white edge, in the original's place and pose (there in the level's yellow, in a yellow square); nothing left behind.
- Look moment 2: the same place; the player and two frightened ghosts, solid bright cyan, one cut by the view's left edge where the maze is cut too; the original's picture is caught in its frame with no figures (its flicker).
- Look moment 3: the same place; the player solid, his edge clean over wall and floor; a ghost's rim at the left edge; the original has another ghost at the gate and none at the left (the ghosts choose their way with R, so the two games have parted); no mark on the ULA where a figure was.
- Look moment 4: the same place, a corridor between black walls; the player solid and easy to see on both; the square of white cells the original paints round him is gone; nothing left behind.
- Design asks: effects, see-through, outlines, items, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-22, pace 0.9858 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 550, (11, 29): look there); f not judged: the notes say the game sets the colours of first ghost, second ghost, third ghost, fourth ghost: 1 figure(s) change colour (one figure in two colours at different times: #00FFFF at frame 1042 (88, 13), #FF0000 at frame 1248 (192, 13)); h not judged: no figure of the original could be told from its scenery at any moment (7 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [none: reading and replays only; no approach was tried and dropped] failed: none (A1)
- [local: finding the start keys of this game only, nothing general to share] worked: rendering the simulator screen after each key press showed the menu needs 0 twice before play.
- [kb lesson.r-fixup-keeps-interrupt-counts] failed: the A1 plan put the queue hook at the routine's entry, where interrupts are on: giving R back there would need padding or a window in which an interrupt's own count is lost. Cost: none, seen on paper. Earlier warning sign: an EI at the end of the same routine.
- [kb lesson.r-fixup-keeps-interrupt-counts] worked: the hook moved behind the routine's own DI, where every refused call is already gone and the next instructions reload BC and DE: 182 T, no register saved, R given back exactly over the replay.
- [kb lesson.neutralise-a-masked-plotter-by-its-operators] worked: AND E / OR D made AND A / OR A in the plotter leaves the game's records and its self-modified store bytes as the original's; changing its clip table would have spread build bytes through both.
- [local: the bulk look's rule already says it; A1 decided against it on paper] failed: the design left out the light surround the original clears round its figures ("no second ring"). The look's item c failed, and side by side pictures of the grey levels showed why: black line on black pattern, a dark white player on dark white ground. Cost: one precheck, and 192 patterns in place of 117, so patterns are now sent every update. Earlier warning sign: a mask wider than the figure's own black line.
- [local: one picture used for two states of one figure; the look's item f names the rule] failed: colours by picture number alone made a frightened ghost red each time it went up, as the game draws both kinds from behind with one picture. Found by the look, not by the replay check, whose model had the same table. Earlier warning sign: the design's list gave the frightened ghosts four pictures and the hunters six.
- [local: this game's own check; the rule is in the card's verification part already] failed: the first negative controls all looked caught while the verifier still had a fault of its own; once it was right, two of eleven (figures left on the ULA, the player's square kept) went by unseen. Cost: one B1 run. Earlier warning sign: a control counted as caught in a run whose good build failed too.
- [local: the card added-hook-time-costs-whole-frames states this rule and holds its six examples already] failed: a wait set from the simulator alone (update time equal to 16 T there) still came 60 T and 100 T a figure late in the emulator, and two of the first 45 updates of the demo lost a frame. Cost: one more build. Earlier warning sign: the game's stack and variables lie in contended memory, so its own code runs slower when a hook moves it against the beam.
- [local: the card added-hook-time-costs-whole-frames states this rule and holds its six examples already] worked: logging the cycle counter at five addresses in both builds, update by update while the game is the same, told the hook's cost from the game's own and gave the correction in one run of a minute.
- [local: this game's shift routine] worked: comparing the sprites with the pixels the original had just drawn found that the game cuts a mirrored figure where its shift leaves three bytes; the build shows the whole figure.
- [local: a second build's marker byte outside the patterns] worked: dropped; recolour() reads one outline dot instead.

## Friction
- reuse: [local: no engine with a whole-run hook page on a 128K game was at hand] the engine follows Preliminary Monty (event differentials) and Zombie Calavera Prologue (paint map, pictures)
- retries: [local: no counted attempt lost; three free prechecks failed the look] outline missing, then the ghosts' colour twice
- environment: [none: no workaround needed]
- hand-rolled: [local: run-folder probe] the wait before every HALT over the whole recording, to say what the hooks' time costs, as two free runs of this game part company
- scratch: [none: screen rendering scripts outside the checkout, dropped]

## Technique use
- patch.preserve-r: used (both hooks give R back; compared at every event)
- patch.display-atomic-switch: used (all sprites in one burst before the beam reaches the view)

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.port-ff-timex: used: the three port 0xFF writes become reads, as in Mad Mix 2
- lesson.nop-stores-keep-timing: used: the plotter runs in full and writes back what it read

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: queue and copier read, queue census, plan).
- 2026-12-23 stage B1 (hooks, engine, differential replay; the queue hook and the way the plotter is silenced changed against the plan).
- 2026-12-23 stage B2 (outline in place of the light surround, patterns sent each update, ghosts coloured by the game's own state, the wait measured in the emulator; passed at the first counted check).
- 2026-12-27: outline and colours are paint; default build as before. The no-outline build lost its marker byte (0 now, as in the default build; only the toolkit read it): new MD5.
