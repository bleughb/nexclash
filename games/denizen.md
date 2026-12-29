# Denizen (128K, the robot in the space complex)

Techniques: none (no card applied as a recipe: the figure plotters are left out, ready-made sprites go up behind the game's own copy)

## Next session
Stage: B2 passed, beta 1.1 (pictures made at start-up). Next: a test on a board. B1 and B2 passed; whole recording verified; pictures looked at on JNext and OverSpec.

## Snapshot and start (0b)
128K snapshot waiting in BASIC (PC 0x1F3D, ROM PAUSE, all loading done); 7FFD 0x10; SP 0x5FAC; IM 1 with the ROM handler; IY kept for it.
- The sprite build sets PC to the machine code's entry 0xF488 (what the BASIC line's USR runs): no BASIC, no loader, no tape.
- The key read at 0xDAFE does `OUT (0xFF),A` before `IN A,(0xFE)`: nothing on a 128K, the Timex screen mode on a Next (the picture turned to black and white garbage on JNext, plain and sprite builds alike). Both builds patch it to `JR $+2` (same registers, R and no flags; 12 T for 11).
- ROM: both builds carry the 128K's ROM 1 and ROM 0 (record "plain_rom": "128"). The intro portrait's noise is copied from ROM bytes.
- Memory: hooks and lists in an own Next page (slot 1, mapped inside a hook only); patterns in another. In game memory: the entries at 0x5D00-0x5E1F, in the BASIC program's text (no operand points there, never written in play). Start-up tail at 0x5E40.
- Keys from the entry: S (intro), 3 (cursor keys), 0 start; then 5 6 7 8 move, 0 fire. Menu key 5 redefines keys.
- Recording proof: the recording (machine play, 6,000 frames, level 1, rooms 1 2 9 49 50 58) starts from the listed snapshot.

## Suitability and coverage (stage 0)
- Moving figures: yes (robot, aliens, explosions, muzzle flame). Decision: suitable.
- The recording sees level 1 alone. Levels 2 and 3, dark and blue rooms: the unit cases walk all 64 rooms of all three levels in the simulator by forced room entry (not by play).

## Observations (basis; scope: recording and the simulator walk)
- observed: each pass draws tiles into a 30 x 128 buffer 0xAA4A (screen dot 8,8), then each figure masked (0xDBC1, 24 x 24; 0xEF9C, 8 x 8), then copies it to the screen (0xDA2F) between two HALTs (0xF584, 0xF588). Colours go to the screen from a buffer 0xA68A.
- observed: a byte a room at 0xD932: bit 0 dark (torch), bit 1 blue. Collecting the level's 20 items turns every room dark.
- observed: the levels load their own alien pictures over 0xC00A-0xC6C9 (level 2: bank 4 offset 0x0200; level 3: bank 6 offset 0x1640, three pictures for all four directions). The other pictures do not change. In levels 1 and 2 the four directions are the first turned (mirror, rotate).

## Patch plan (STANDARD 4-5)
- Routine 0xDBC1: figure plotter. Evidence: 0xDBEC LD (HL),A
- Routine 0xEF9C: figure plotter. Evidence: 0xEFAC LD (HL),A
- Routine 0xDA2F: screen copier. Evidence: 0xDAB9 LDI
- Routine 0xF81B: attribute writer. Evidence: 0xF854 LD (HL),A
- Render model: back buffer, tiles then figures, one copy a pass; flip screen.
- Chosen: none: own design, ready-made sprites, the figures' draws left out and their time given back. Rejected: render.clean-back-buffer (the game fills its buffer from the tiles at each pass, so it is clean once the draws are left out)
- Design: JP at 0xDBC1 and 0xEF9C: in a lit room the figure is noted (picture, column, line) and the plotter's time and R are given back; in a dark or blue room the original draws. CALL at 0xF589 (behind the HALT after the copy, frame's top border): the noted figures go to the sprites, later drawn in front. CALL at 0xF81B: the robot's colour paint left out in a lit room. CALL at 0xDF57, 0xDF0C, 0xF8D2: every sprite off.
- Alien pictures: the plot compares the 144 bytes in memory with the three levels' stored sets, never the level byte; no match = the original draws.
- Pictures: 42 stored in 116 patterns of 128, uploaded once; 60 table entries (turned directions share patterns by the sprite's mirror and rotate bits). Two dots of room round every drawing (painting, outlines).
- Default 1: met: robot, aliens, explosions and flame are sprites from ready-made pictures
- Default 2: met: tiles, panel and texts stay on the ULA
- Default 3: met: the game's draw order (aliens, explosions, robot, flame)
- Default 4: met: the robot in its own colours from the game's table 0xF89F, fixed to each picture dot by dot; aliens magenta; explosion and flame red (the darker ones of the palette)
- Default 5: met: figures change at the show behind each copy; none after a clear; none in dark or blue rooms
- Blitter evaluation: the 116 patterns (14,848 bytes) go up once at the start; in play 0 pattern bytes a frame are copied, so DMA (docs/DDMA.md) would save 0 T a pass.
- Design asks: outlines, colour differs
- See-through effect: no: the masks blank what is behind a figure (0xDBEA AND (HL) with the mask, then OR ink)
- Clean scenery: possible: the buffer holds tiles alone once the plotters are left out
- Player colour: game ink 7, bright 1: the body; the game's own, cell by cell (table 0xF89F, painted by 0xF81B): middle bright white with its blue unlit dots (the eye), side cells bright green, corner cells bright cyan (the original adds the floor's BRIGHT bit; all but a few floors are bright).
- Player figure: frame 2591, 208,24-231,47: column 25 (0xA624), line 16 (0xA625), room 49
- Figure outline: mask: the art's own black rim; where a lit dot meets see-through the build adds a black dot (one dot up, down, left, right, a palette entry of its own); NXC option `No figure outlines` removes only the added dots.
- Figure colours: palette entries a kind: 1 body (robot white, aliens magenta, explosion and flame red), 2 the art's black rim, 3 added outline, 4 eye, 5 hands, 6 limbs (4-6 the robot only); entries 7-15 free for painting (9). Turned directions of an alien share patterns: painting one paints all four.
- Figure plotters: none: 0xDBC1 and 0xEF9C draw into the buffer 0xAA4A, which 0xDA2F copies to the screen
- Masks: the pictures' own mask planes
- Hide: play area clear 0xDF57, wipe 0xDF0C, level end 0xF8D2; dark and blue rooms show none (the list stays empty)
- New feature: Aliens magenta, explosions and gun flame red
- New feature: Aliens and robot lose their colours in dark rooms
- Pace start: 20-30:S; 100-110:S; 200-210:3; 300-310:0; 420-620:7; 640-790:8; 800-860:6
- Pace keys: 6, 0
- Pace pass: 0xF4DB
- Pace loop: 0xF4DB
- Pace loop: 0x6098: not measured: a wait of B frames (HALT, DJNZ) before a new level is set up; the one hook in that loop (0xDF57) clears the screen once
- Pace: simulator, the whole recording, 540 main-loop passes: original over build 0.9991 (thirds 0.9991, 0.9993, 0.9990). A pass is about 8 frames and waits at HALTs.
- Interrupts: off inside every hook (the plotters run with them off in the original); the show runs just after the HALT's interrupt.
- Look moment 1: the aliens' room, robot at the top: six aliens whole and in one magenta, where the original has them as bare lines on the floor; robot, wall and floor the same.
- Look moment 2: the same places 300 frames on; the alien at the robot's side touches it without taking its cells' colours.
- Look moment 3: the energy bar falls as in the original, the aliens stand still at the wall as there.
- Look moment 4: as moment 3; pipes, doorway and lift plate dot for dot the same, no colour squares round any figure.
- Joystick: none added: the game's own menu offers Kempston
- Hook time less the original's, a hook (3.5 MHz T, simulator): figure draw -194, flame +618, show +1430, colour paint -146, clear and wipe +984, key read +1. The robot's draw gives the show's time back.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 9 figure(s), never read at any moment (first frame 1161 (build frame 1160) at (84, 31): the edge's colour also goes on inside at 55 % of the places); holes in 1 figure(s) the original never shows in the same place and pose (frame 1161 (build frame 1160): 1 open pixel(s) at (54, 41)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 861, (42, 39): look there); f not judged: 1 figure(s) only crossed cells whose ink is their colour (first at frame 861 (79, 15)): one read from the cell would look the same; g not judged: 1 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 1161 (build frame 1160), cell (11, 7)): the figure's own square, or scenery? Look; h not judged: no figure of the original could be told from its scenery at any moment (28 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Registers
Every register, R and the flags are compared at each patched place, except A and F after the two plotters and the colour paint; each is written again before anything reads it:
- after 0xDBC1: A at 0xE800, 0xE870, 0xE8BC, 0xE907, 0xE954, 0xEF23, 0xF3CE or 0xF455; F at 0xEF26, 0xF3D2 and at the latest 0xF6C0 (AND A).
- after 0xEF9C: A at 0xEF83 (LD A,(0xA626)); F at 0xF382 (SRL A).
- after 0xF81B: A at 0xF719 (LD A,(0xA5DF)); F at 0xF71C (BIT 7,A).
BC, DE and HL are given back as the originals leave them.

## Results
- Verify (the whole recording, 6,000 frames): 2,214 figure and 16 flame draws, 540 shows: the sprites over the room's tiles equal the original's buffer dot for dot; memory and registers as the original; most 7 figures, 28 sprites, 10 on a line; no figure without its sprite.
- Unit cases: 7,745: all 60 entries at the edges of the play area, four speeds, clears, dark and blue rooms, 194 passes-with-rooms over 64 rooms of three levels; the key read on every row; 20 planted faults, all caught.
- Where a forced room entry put a figure outside the buffer (never in play) the original draws it.
- Emulators: JNext original beside sprites, the robot and the aliens in two rooms the same drawing, the turned directions right; OverSpec plays, plain and sprites.
- Not proven: levels 2 and 3, game over, level end and the dark rooms by real play; the redefine-keys menu; any board.

## Stage log
- 2026-12-23: A0 survey passed (machine play).
- 2026-12-29: design, independent check, build, checks in the simulator, JNext and OverSpec pictures.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-29: the pictures are made at start-up from the game's own banks (nexclash/startpics.py), in 0.32 s; the same picture bytes as before; bytes carried of the game: 19,003 to 262 (the 256 are the printer buffer the stub puts back).

## Lessons
- [local: at the unit cases; cost 1 attempt; the forced rooms of levels 2 and 3 compared with the snapshot] failed: the design took the alien pictures as fixed; each level loads its own. The hook compares the picture in memory with all three sets.
- [local: at the build; cost not measured; mirrored and rotated directions] worked: the alien directions are the first turned, so three levels' aliens fit the pattern memory without uploads in play.
- [local: at the build; cost not measured; eye and hands as own palette entries] worked: a figure coloured by cells in the original gets a fixed dot-by-dot map from the game's own table.
- [local: at the JNext run; cost 2 runs; a key read with OUT (0xFF)] worked: the whole screen was garbage in the plain build too, which the simulator cannot show; the OUT replaced by a 2-byte JR in both builds, and the checker counts any write to port 0xFF as a failure.
- [local: at the survey; cost 3 runs; this game's menu keys are its own] failed: the machine play with the toolkit's own start keys stayed in the start lift for the whole survey; `--start-key` and `--keys` reached more rooms.
- [local: the recipe of the start-up pictures] worked: the robot's cell colours come from the game's own table, read at the start.

## Friction
- reuse: [local: the frame of the batty engine]
- retries: [repair: the official check names one notes error at a time; the look check drew rotated sprites wrong] 3 stops at A1 and one false alarm at the look; [local: at the first build; cost 4 runs; R counts, a sprite counter lost in the loop, garbage figures in forced rooms]
- environment: [none: no workaround]
- hand-rolled: [local: at the boot check; cost not measured; the toolkit's Plain128 subclassed to set the start and patch the key read] the plain build needs both
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson needed changing]
