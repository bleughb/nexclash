# technician_ted (48K, Hewson platform game, 1984)

Techniques: none (no card applied as a recipe: the copy to the screen takes its rows from the game's own clean copy; ready-made sprites)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: technician_ted.z80, technician_ted.rzx (130,755 frames).

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
48K, PC 0xC062 (RAM), IM 1, DI, SP 0x5BFB (printer buffer), border 1; BASIC line RANDOMIZE USR 24114. Plain-.nex boot: simulated boot OK (tail 0x5B00, converter default); SP in the printer buffer so the 0x5B00 strategy is unavailable.

- The title page waits for a key with interrupts off (0xC084-0xC08F reads the half row ENTER to H between two notes of its tune). The build of
  2026-12-21 "with 0 updates in 60,000 frames" did not hang: its start-up took 11.1 frames (patterns, alt ROM), the plain build's 0.1, and the
  test's ENTER at frames 5 to 9 was over before the title looked. Press from frame 60 on.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 99% of the analysed seconds). GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (the recording is a person's play; GATE OK, no open call)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xB7CC: figure plotter. Evidence: 0xB7D5 LD (HL),A
- Routine 0xB803: screen copier. Evidence: 0xB811 LD (HL),A
- Routine 0xB409: attribute writer. Evidence: 0xB42B LD (HL),A
- Render model: the update (0xAF5D) draws the moving belts into the work buffer 0x8000 (0xB398), ORs the objects (0xB94F) and Ted (0xBD89, 0xAFE2,
  0xBEBE in the title room) into it, copies the changed rows and colours (work colours 0xA000) to the screen from 0xB009 on, waits for FRAMES, and
  puts the work buffer right from the clean copy at 0x9000. Ted's hits are found in the work buffer (0xB9EF) and the work colours (0xBA3B).
- Room table: 0xA471 (places of the room data), set up by 0xAE77 from the room number 0xA422; rooms 0-47, 48 the title room. Objects: records of 33
  bytes at 0x7E00 (at most 5), their own colour at +9; belts at 0x7FD0.
- Figure plotters: none: the figures are ORed into a work buffer and copied to the screen with the room
- Design: two operands of the copy (0xB00A: 0x40 to 0x50, 0xB424: 0x48 to 0x4A) take the clean rows and colours, so the screen shows the scenery
  alone; hook at 0xAF93 copies the belts' cells into the clean copy; CALLs at the four plots list sprites; the list goes on show at 0xB00B, where the
  original's copy begins; 0xAE77 hides, loads the room's pictures; 0xAA83 (title page) hides. Work buffer, hits and the game's code stay.
- Pictures: 194 (Ted 16, objects 176, the title figure, the end's prize), 486 patterns in four banks; a room needs at most 122 of the 128 places with
  Ted's 32; most sprites 19 in the unit cases. Lists of a room's pictures: `rooms` in the profile (place, turn, width, rows), found by
  running the game's 0xAE77 and 0xB82E for each room until every record repeats.
- Depth: draw order, later in front: the objects, then Ted.
- Default 1: met: Ted and every object of the 49 rooms are sprites from ready-made pictures; whole recording: 64,474 passes, 226,671 objects, none without its sprite
- Default 2: met: the screen gets the clean rows and colours (copy operands 0xB00A, 0xB424), so rooms, belts, clock, bar and texts are the game's own; whole recording equal to the original without figures
- Default 3: met: draw order kept: the objects in the game's order, then Ted in front
- Default 4: met: Ted dark white, each object the ink of its own colour byte (record +9), never read from the screen
- Default 5: met: a figure is shown as long as the game draws it; what the game hides (ink = paper) has no sprite
- Blitter evaluation: not used: a hook lists sprites and copies the belts' few cells, 4,500 T an update (3 % of it); pattern loading once a room at most 36,000 T; pace 1.0001 in the simulator, 1.0006 in an emulator
- Look moment 1: Ted jumps under the hooks, wheel at the left, gun top right, gates and MUDL sign: all at the original's places; bar and clock 08:31 the same.
- Look moment 2: Ted walks, one step apart; wheel, gun, scenery, clock the same.
- Look moment 3: Ted in the air, 4 dots apart; the wheel's spokes and the BANG gun as the original.
- Look moment 4: Ted falls, 4 dots apart; the rest the same.
- Outline (option): 1 pixel up, down, left, right, in the room's own ground colour (black or blue; red in one room), black where the ground is light.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each figure's sixteen are free for painting (12).
- Player colour: game ink 7, bright 0: the ground of 48 of the 49 rooms has white ink, not bright; Ted has no colour of his own and takes the cell's
- Objects' colours: each keeps the ink of its own colour byte (record +9); the paper box it dragged along is gone.
- Hidden objects: an object whose colour byte has ink and paper alike is hidden by the game (the end, frames 128,245 on: the bell before its turn, the note once Ted has it): no sprite.
- New feature: Figures keep their own colours over the scenery
- Interrupts: on in every hook; an interrupt inside one runs the ROM's routine from the hooks' page and R gets its fetches (hlib_r_isr).
- Joystick: none: the game reads Kempston itself (0xAB8B IN D,(C) with BC = 0x001F in a loop, bit 5 set in 0xA45B when it is there)
- Pace start: 208-217:ENTER
- Pace keys: O, P, X
- Pace pass: 0xAF5D
- Pace: an update takes two frames by the game's own count (0xBFDD: FRAMES less 2, what is left over is made up), so the hooks' 4,500 T an update
  (3 % of it, at 28 MHz) come out of the tune's loop; a room's pictures cost at most 36,000 T once.
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 420, (29, 103): look there); g not judged: whether the build or the original changed the colour of cells a figure has left: 4 in frame 518 (build frame 519) (first cell 25, 3); 10 in frame 818 (build frame 820) (first cell 25, 1); h not judged: the gaps of 3 of 9 figure(s), never told from the scenery in the sprite's place and pose (first frame 818 (build frame 820) at (98, 101)); 4 moments, pace 1.00 (simulator; emulator 1.0006); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0006); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: 193 of 194 pictures worked out with no dot of our own, 1.0 s at start-up. Not solved: the prize, which the game joins from two tables by XOR; its picture is carried.
- [local: a start key pressed before the title looks] failed: a build that "never starts" in the emulator was only slower to boot than the key was held;
  cost: one lost attempt. Sign: the plain build plays, interrupts stay 0, the game's title waits with interrupts off: measure the boot in frames first.
- [local: a clean copy beside the work buffer] worked: a game that composes in a work buffer beside a clean copy needs no hook on its copy to
  the screen: change the copy's source operand to the clean copy; hits and time stay the game's.
- [local: hlib_r_isr stands at 0x0038 itself] worked: a JP to it adds one fetch to R; the page's 0x0038 must be its first byte.
- [local: a unit test's register list] failed: SkoolKit's register 13 is no register; a filler there moved ADD HL,SP and looked like a fault of the hook.
- [local: a room set-up past the last room] failed: rooms 49 to 51 came out of the set-up looking real, but they overwrite Ted's pictures; the room count
  is in the game (0xAD36: 49 rooms).

## Technique use
- [none: no card chosen; own design]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-21 first engine (sprites converted at run time over the original's figures); 2026-12-22 its speed.
- 2026-12-28 engine rebuilt: bare scenery on the screen, ready-made pictures, paintable; hidden objects of the closing scene repaired; whole recording (130,755 frames) identical, free checks passed.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Friction
- reuse: [local: hook pages at slot 0/1 with their own interrupt entry] the scheme of the earlier engines was taken over; only the page's 0x0038 had to be its first byte
- retries: [kb lesson.game-hides-a-figure-in-its-papers-colour] the first whole run failed only in the closing scene (frame 128,245): hidden objects were shown; one repair, one more whole run
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [none: the room list comes from the game's own code run in the simulator, kept in the profile]
- scratch: [none: no script is needed again]

## Lesson use
- lesson.game-hides-a-figure-in-its-papers-colour: corrected: written from this game: an object with ink = paper has no sprite
