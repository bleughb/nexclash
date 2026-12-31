# Outcast (48K, CRL 1987, flip-screen; figures as sprites, pictures made at start-up)

Techniques: none (no card applied: the screen stays the game's own, sprites stand where its figure drawers would have drawn).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Sprites for the player, the enemies, birds, bursts and shots; pictures made at start-up.

## Snapshot and start (0b)
- 48K, IM 2 with I = 0xFE; the snapshot stands at PC 0xC11E, SP 0xFFF9, interrupts off.
- Start file: the state a person's recording begins with (the loaded game). No tape of it has been tried.
- A snapshot taken later in play is accepted too: tried with 12 states from frames 4,300 to 66,500 of the recording.
- Keys: a key ends the title tune, then 1 (keyboard), then SPACE; play with O, P, Q, M, SPACE; 9 pauses (again: go on), 0 restarts.
- Single load: no tape routine is entered in the recording.
- Start-up tail 0xB600-0xB67F, inside the window buffer 0xB540 that the game composes before it reads it.

## Suitability and coverage (stage 0)
- Moving figures: yes: the player, up to 3 enemies or birds, their bursts and the shots; at most 8 figures at once in the recording.
- Recording: a person's, 67,063 frames; it reaches the end of the game (100 %).
- Decision: suitable
- The knowledge entry's survey (docs/kb/games/outcast.json) ran on the first 2,000 frames of the recording.

## Patch plan (STANDARD 4-5)
- Chosen: none: own design (the three figure draws are left out; each notes a sprite, and the end of the pass shows them). Rejected: a change of the scenery copy at 0xC459: the figures are not drawn there.
- Routine 0xC620: figure plotter. Evidence: 0xC626 LD (DE),A
- Routine 0xE425: figure plotter. Evidence: 0xE42D LD (DE),A
- Routine 0xC459: screen copier. Evidence: 0xC487 LDI
- Routine 0xC5D3: rectangle filler. Evidence: 0xC5E0 PUSH DE
- What they do: 0xC620 is masked, 3 bytes wide, 24 or 32 lines, called from the draws at 0xE7B4 and 0xDAEC; 0xE425 draws the shot's 8 x 8 picture; 0xC459 copies the window buffer 0xB540 to screen lines 48-127 once a main-loop pass; 0xC5D3 clears lines 0-47 behind the beam, by the stack.
- Render model: the figures are drawn by the interrupt (0xE6D1) straight onto the screen, every frame: shots, player, enemies; the scenery behind them is copied in by the main loop.
- Figure plotters: none: the hooks stand at the calls (0xE7B4, 0xDAEC, 0xE425) and the masked drawer at 0xC620 is then not called for a figure; the three draws are every draw of a figure in the recording (151,388)
- Drawn over figures: 0xE72C-0xE74B: an 8 x 8 marker cell printed after the shots; a shot's sprite is cut in that cell
- Drawn over figures: 0xC58E-0xC5C1: the text at the end of the game; the sprites in the sky are off while it stands
- Stand check: 4 `left over` in the sky (frames 6132, 32871, 56244, 60461) are a false alarm: the original draws a figure at that place in each of those frames (0xC620) and wipes lines 0-47 behind the beam in the same frame (0xC5D3); the check looks after the wipe.
- Joystick: none: the game reads Kempston itself (0xC3EE IN A,(0x1F), item 2 of its own menu)
- Hooks: 0xE7B4 (player), 0xDAEC (enemies, birds, bursts), 0xE425 (shots), 0xE705 (end of the pass: the sprites are shown), the other draw places outside the interrupt (pause, ending, the travel map) and the screen clears and changes (sprites off).
- Pace: the interrupt waits by the lines drawn, so a pass is paced by processor time: the hooks burn the time of the drawing they leave out.
- Registers: left out of the compare behind the draws: A F BC DE HL A'F' (tools/deadcheck.py: PASS over 8,000 frames); 0xDB4B is an operand stored before each use (0xDB05).
- Build's own bytes: 0xDB4B-0xDB4B: written by 0xDB05-0xDB05; read by 0xDB4A-0xDB4A: the operand of the OR that colours an enemy's cells, stored before every use by code the hook at 0xDAEC skips with the drawing; no other code reads it
- R: read at 0xCA4D, 0xDBCD, 0xE471 and 0xE643 for random numbers: every hook counts the fetches it replaces.
- Pictures: 58 (8 of the player, 6 of a bird, 4 bursts, 30 of four enemy kinds, 10 shots), made at start-up from the player's own memory in 0.56 s. A cache of patterns is filled by DMA in play; at most 3 pictures are new in one pass.
- Blitter evaluation: used: a picture's patterns are loaded by DMA only when they are not in the cache: 779 of 85,179 draws of the player and the enemies (design's stubs on the recording's 61,219 interrupts); a hook takes about 1,270 T with a load, 750 T without.
- The eight pictures of the player are turned in place by the game; the sprite's mirror bit follows the game's own byte for each.
- Figure outline: shape: the artist's own black line; none is added. The NXC option `No figure outlines` (made from the patterns alone) leaves that line out.
- Default 1: met: the three draws that show a figure (0xE7B4, 0xDAEC, 0xE425) are left out and every one is a sprite (151,388 in the recording)
- Default 2: met: scenery, panel, texts and the marker cell of 0xE72C stay on the game's own screen; no hook writes there
- Default 3: met: sprites in the order of the game's draws (0xE6D1: shots, player, enemies), the later one in front (NextReg 0x15 = 0x01)
- Default 4: met: one fixed colour a kind; the artist's black line is the outline
- Default 5: met: sprites off at the screen clears and changes, in the pause, the ending and the travel map (the hide sites beside 0xE705)
- See-through effect: no: 0xC620 draws a figure through its own mask, which clears the whole body
- Room for an outline: one dot round every figure but the player's. The player's 32 lines fill two rows of patterns: a margin above and below needs a third row (two more patterns, six sprites instead of four, 768 bytes a picture instead of 512).
- Figure colours: by kind, the paper the game writes for it: player white; kinds 1-5 white, yellow, cyan, yellow, green (table 0xC7D9); shots white; lines black.
- Palettes: entry 1 body, 2 lines inside, 3 lines round it, 4-15 free for painting.
- Difference in look: when the player falls into a pit the original writes no colour for his cells (0xE7BB), so he shows in the pit's colours; the build keeps him white.
- Time: the main loop's pace over the captured passes 1.0003 (worst second 0.9974); in the whole verify 0.9967 (worst second 0.9854); without the burn 1.215.
- Speed on JNext (frames a pass, plain over build, keys by frame, no key in play): start area 0.998 (423 passes); with enemies about, from a state at frame 21,500, 0.993 by the usual passes (914; the two plays differ).
- SD save: not added: no tape routine is saved through: no CALL or JP to the ROM's save or load routines stands in its memory and none is entered in the recording; the high score table is lost at power off as in the original.
- Look frames: 300: the random numbers are read from R (0xCA4D, 0xDBCD, 0xE471, 0xE643), so the plain and the sprite build show other enemies after some seconds
- Pace start: 50-89:Q; 250-289:1; 350-389:SPACE
- Pace keys: SPACE, M
- Pace pass: 0xC833
- Pace loop: 0xD411: 0.9967 worked out over the recording: 236 waits, 236 with hook work, 3 end a frame late
- Pace loop: 0xD5F8: 1.0000 worked out over the recording: 145 waits, 145 with hook work, 0 end a frame late
- Pace loop: 0xD817: 1.0000 worked out over the recording: 68 waits, 35 with hook work, 0 end a frame late
- Pace loop: 0xD868: 1.0000 worked out over the recording: 34 waits, 34 with hook work, 0 end a frame late
- New feature: You and enemies keep their colour rising and sinking
- New feature: No smeared second arrow or old figure image
- New feature: No old picture for a frame while you turn
- New feature: End-of-game text is never covered by a bird
- Speed revisit: 2026-12-30, pace 0.9961 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); g not judged: 1 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 450, cell (12, 9)): the figure's own square, or scenery? Look; h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Looked at
- Look moment 1: the player in his robe stands before the hut's door, solid white in the original and in the build; trees, roof, path and panel are the same in both.
- Look moment 2: the original is caught while it draws the player, only his feet show; the build shows the whole figure in the same place.
- Look moment 3: the original shows a white square of cells on the path and no player at that instant; the build shows the whole figure and the path keeps its yellow.
- Look moment 4: the player's feet are yellow in the original, coloured by the path's cells; in the build the robe is white down to the ground.
- JNext, plain beside build: menu, start, walking, shots of birds and enemies, a death in a pit, game over, the high score table, a name typed in and listed. Sprites stand where the original's figures do in the same pose; the table and the name are the same.
- At the game over reached from frame 21,500 the original leaves a bird's dots across the second and third text lines; the build's text is clean (the two plays had their birds in other places).
- JNext: the build without outlines, at the start and walking: figures show their fill alone, the artist's black edge gone.
- OverSpec: menu, pause and go on, deaths, game over, the table, a second game.
- Simulator: all pictures on a patterned floor, and 8 moments of the recording.
- Not seen: an enemy kill's burst on an emulator, the end of the game played through on an emulator, a board.

## Checks
- Whole recording: 67,063 frames, 151,388 figure draws, 62,210 sprite layers, 33,958,878 dots compared, no fault; 96 pictures caught while the game was turning them are shown turned; 1 text at the end, no figure left behind it.
- The recording replayed with the screen put back after every figure draw stays in step: the game never needs its figures on the screen.
- Unit cases and 30 planted faults: all caught (4,600 frames).
- Paint: the 58 figures' colours are changed on the finished file (check of nexclash/figpaint.py passed).

## Lessons
- [local: at the speed test; cost 2 runs; random play] failed: the two runs part after 111 frames (random numbers go by timing), so the pair meter cannot measure it; the step meter's frames a pass gave the figure.
- [local: mid-game states for the emulator] worked: states cut from the recording, built plain and sprite, reach a game over with a high score in two minutes instead of a long played run.
- [local: at the states for the emulator; cost 2 builds; a site over a rewritten operand] failed: the whole instruction run was compared as fixed bytes, so every state taken in play was refused; the operand's byte is masked now.
- [local: time left out at the draws] worked: a hook burns what the drawer would have cost, counted from the lines and the flags; the pass keeps its pace.

## Friction
- reuse: [local: start-up pictures and sprite check] the shared recipe and checks served as they are
- retries: [local: at the speed test; cost 2 runs; the pair meter] random play, then the step meter
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: at the pictures on an emulator; cost 1 script; states from the recording]
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson changed the design]

## Stage log
- 2026-12-29 survey and design begun.
- 2026-12-30 design checked by an independent reader and repaired; engine built; whole recording verified.
- 2026-12-30 finish: OverSpec and JNext looked at, speed measured, a state taken in play accepted.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
