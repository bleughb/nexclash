# Impossible Mission (48K, flip-screen search game with robots)

Techniques: none (no card applied: the game's screen stays its own, ready-made sprites lie over its XOR figures).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Agent, robots, electricity and the hand as solid sprites.

## Snapshot and start (0b)
- 48K; the game installs IM 2 itself (I = 0x84, handler 0x6565). Plain and sprite builds carry Sinclair's 48K ROM as their alternate ROM: 0x7B88 and 0x9E00 are CALL 0x006F, a JP (HL) byte that the Next's own ROM does not hold.
- Recording proof: 156 of 159 chunks of the file to process are in the recording's start RAM.
- Start keys: `50-60:0` at the menu; keyboard: CAPS left, Z right, P up, L down, B or SPACE fire.

## Suitability and coverage (stage 0)
- Moving figures: yes (the agent, up to three robots, their electricity, the pointer hand of the music rooms and the pocket computer).
- GATE: OK. Clash: clear (4.5 % of frames). Decision: suitable.

## Patch plan (STANDARD 4-5)
- Routine 0x9326: figure plotter. Evidence: 0x9339 LD (DE),A
- Routine 0x8E19: figure plotter. Evidence: 0x8E1F LD (DE),A
- Routine 0xAEE4: figure plotter. Evidence: 0xAEEB LD (DE),A
- Routine 0x7C31: figure plotter. Evidence: 0x7C37 LD (DE),A
- Routine 0x6984: rectangle filler. Evidence: 0x698F LDIR
- Render model: figures are composed from ready pictures into buffers (the agent 0xBB80/0xBC40, robots 0x8100 + 0x100 a record) and XORed straight onto the screen, off at the old place and on at the new one in one loop. Screen wipe 0x6984, curtain 0x683D, reveal 0x685F.
- Chosen: none: ready-made hardware sprites over the game's own screen, its XOR left as it is. Rejected: render.clean-back-buffer (no buffer: the game XORs straight on the screen)
  Every dot an XOR changes is one of the figure's ink dots and lies under the sprite's body; the sprite's inside covers the furniture. No store of the game is changed.
- Design: design/design.json and design/model.py of this run (0 unexplained dots in 136,198 frames). Changed from it: the XOR stores are not removed (above), and no range of game memory is used: hooks and pictures lie in Next pages, the entries in free bytes of the ROM image. The design's four free ranges are not used.
- Figure plotters: 0x9326-0x9358, 0x8E19-0x8E3B, 0xAEE4-0xAEF6, 0x7C31-0x7C55: the agent, the robots, the electricity, the pointer hand
- Drawn over figures: 0x946C-0x9470: the lift platforms, XORed eight lines high when a lift moves; a figure standing there stays in front as a sprite
- Drawn over figures: 0x9F46-0x9FD9: the Searching box is copied over the screen; a figure under it stays on top as a sprite
- Pictures: 35 of the agent (each also as the body alone for the lift shaft), 7 robot, 4 electricity, the hand with 24 and with 22 lines; 608 patterns. The agent's pose is copied to one of two sets of six patterns when it changes; the others are loaded once.
- Beam and pace (agent 0x9326, robots 0x8E00, hand 0x7C31): the XOR leaves old dots on the screen until it has run, so a sprite moved at once stood beside its old figure. The hook waits until the raster (NextReg 0x1E / 0x1F) is outside the lines of both places, moves the sprites, and the entry runs the game's XOR at 28 MHz (hand: from 0x7C22 to 0x7C56); then it waits for the lines the XOR took at 3.5 MHz (agent 118, robots 40: the hook's own lines taken off, from the draw's start; interrupts held off as in the original, on in the lift), so a pass is no faster. Waits lie between lines -56 and 224, never across the interrupt at 248. Electricity (0xAEE4, one toggle) and robots put on or taken off (0x8E0C / 0x8E19) show or hide, never move.
- Depth: electricity, robots, the agent, the hand in front.
- Default 1: met: every XOR figure is a sprite from ready-made pictures
- Default 2: met: rooms, furniture, text and panel stay the game's own screen
- Default 3: met: XOR has no order; chosen: electricity, robots, agent, hand
- Default 4: met: the figures black as the game's ink, the hand bright white
- Default 5: met: a figure shows while the game's picture of it stands; off (`hide_sprites`) under the curtain, at wipes, at the end pictures and while the agent dissolves
- Design asks: outlines
- See-through effect: no: the XOR draws (0x8E1E XOR (HL)) are how the game draws over its scenery, no designed effect; here a figure is solid, its open gaps show the room
- Clean scenery: not: the rooms are drawn by code and the game's screen is kept
- Player figure: not told: the frame and box are to be read from the game's record with a picture (open)
- Figure outline: shape: 1 pixel up, down, left, right, the room's paper (byte at 0xBF22); none on the lift shaft screen (on from the program's start, at 0x9B82 for every new game and at 0x9D65 on leaving a room; off at a room paint 0x6973); the hand black; option "No figure outlines"
- Player colour: game ink 0, bright 1: rooms paint bright cyan 0x68 or green 0x60 paper with black ink; black with a paper-coloured outline
- Figure colours: black figures (the game's ink), inside and outline the room's paper; the hand bright white with a black outline (read on any cell colour).
- Roles: body 1, inside 2, outline 3; entries 4-15 of each sixteen are free for painting. Room paint writes entries 2 and 3 of the first three blocks only (switch: v_follow in the hook page).
- Blitter evaluation: not used because a pose change copies at most 768 bytes, under 5 % of the game's two-frame cycle
- New feature: Solid figures: furniture no longer shows through
- New feature: Thin figure outlines (option: No figure outlines)
- Joystick: the game's own menu offers Kempston and Interface 2.
- Pace start: 50-60:0, 400-800:Z
- Pace keys: Z, CAPS
- Pace pass: 0x8E52
- Pace loop: 0x91EB: 0.9886 worked out over the recording (20,000 frames): 5 waits, 5 with hook work, 4 end a frame late
- Pace loop: 0x922B: 0.9919 worked out over the recording (20,000 frames): 21 waits, 21 with hook work, 19 end a frame late
- Look moment 1: the first robots' room: the robot before the candy machine is whole and black with a cyan rim, where the original turns it red, blue and white; the agent stands a few steps further left (he came in 12 frames later with the same key held), solid, no colour square.
- Look moment 2: the robot at the bed stays solid before the red bed, where the original shows the bed through it; the bed and the candy machine keep their colours.
- Look moment 3: agent and three robots solid, floors, lifts and furniture as the original's, nothing left behind where the robots came from.
- Look moment 4: the robot again before the candy machine, whole; its place, pose and the two others' the same as in the original.
- Pace: 0x8E52 is the robots' round, once every 2 frames in both builds (JNext, 1,310 frames: 537 passes plain, 542 sprites). JNext, frame of each step of a held run right (374 steps over 590 frames, two rooms and the lift): 1.002 of the original (first rooms 0.998, robots' room 1.005), never more than 2 frames apart; with 48 lines for a robot it was 0.983, in the robots' room 0.954
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9980 (simulator; emulator 1.1074) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: the gaps of 1 of 2 figure(s), never told from the scenery in the sprite's place and pose (first frame 1101 (build frame 1113) at (24, 25)); 4 moments, pace 1.00 (simulator; emulator 1.1074); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.1074); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Observations (basis; scope: this recording)
- observed: 3,000 frames of the recording and later windows: build and original alike at every patched place, sprites equal to the figures the XORs have on the screen.
- observed: the agent is always shown on the ULA as well; at the right edge of the lift screen the game wraps his right columns to the left 8 lines lower, and that wrapped part stays without sprite (the original's look).
- observed: measured, simulator (3.5 MHz T from the sprite move to the last XOR write, unwaited original): agent 25,000 (112 lines), robot 10,300 (46), hand 12,700 (57), electricity 2,300 (10). At 28 MHz at most 20, 9 and 11 lines. The beam passed a moving figure's lines in 305 of 803 agent moves, 255 of 1,102 robot moves and 148 of 279 hand moves at 3.5 MHz; in none of the checked moves now.
- observed: the verifier takes lift or room from the game's stack (the main flow's return addresses), not from the build; 0x9333 is EI in the lift loop only, 0x9D65 draws the agent before it.
- observed: JNext, 19 consecutive running frames: one figure in each; no outline on the first lift screen. The build's agent stands up to 10 pixels (under 3 frames of walking) behind the plain one after 645 frames of play; the gap did not grow over those 19 frames.
- observed: during the death dissolve the agent's sprite is off and the game's own dots show.
- not seen: game over, the time-up end picture (0xB100 is not reached in the recording).

## Lessons
- [local: at the build; cost 0 runs; XOR figures without patching the stores] worked: sprites over the XOR's own dots keep the game's memory byte-exact.
- [local: at the unit cases; cost 1 run; the picture maker changed its source array] failed: electricity pictures held extra dots; the mask was copied before holes were added.

- [local: JNext pictures; cost 1 run; XOR figures that stay under a sprite] worked: beam-free move, then a fast redraw with the pace held; a checker that never looks at the beam or at the game's own screen state misses both faults.
- [local: at the pace count; cost 1 run; a wait that takes a routine's time] failed: the wait with interrupts on ran the frame handler the original's DI had lost, rooms 0.90; held off again it is 1.00.
- [local: at the speed test; cost 3 runs; a pass address that comes in bursts] failed: 0x8E5A runs once a robot, twenty times in a quarter second and then not at all, so the meter's thirds compared nothing; 0x8E52, once a round of the robots, beats every 2 frames in both builds.
- [local: at the whole recording; cost 1 run; hook code in the ROM's free bytes 0x386E-0x3CFF] worked: a figure over the top of the screen makes the game's XOR read those bytes and write them back; harmless, named in the record.

## Friction
- reuse: [local: the entry and verifier scheme of roller_coaster and technician_ted] taken over.
- retries: [local: at B1; cost 1 stop; site names HAND_BUF and HAND_BUF_OLD, one the start of the other] no counted attempt lost; [repair: look check item c took an outline in the room's colour for ink of the figure] 1 precheck; [local: at the speed; the robots' wait of 48 lines was too long, 0.954 in their room] 2 rebuilds
- environment: [none: nothing of the machine or the tools stood in the way]
- hand-rolled: [local: per-hook check windows; cost none; whole replays take minutes] the verify takes frame windows.
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card applied]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-29 repair: no doubled figures, no outline on the lift screen from the start; checks for both.
- 2026-12-29 A1 and B1: design checked and repaired, hooks built, plain, sprite and no-outline builds, unit cases and 12 broken builds.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
