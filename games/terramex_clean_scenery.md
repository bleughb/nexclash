# Terramex: the option "Clean scenery" (split from terramex.md, size budget)

State 2026-12-23: built and proved in the simulator, seen in OverSpec; not tested on a board. Off on every menu.

## Next session
Start with: the owner's hardware test (checklist below). Then the same option for the next game: nexclash/cleanscenery.py.

## What it is
The colours of the scenery stay inside its drawn shapes: hills, bushes, clouds, palms and cacti lose their 8 x 8 colour
squares. Layer 2 (sprites over it, the ULA under it) is see-through but for the pixels the sheet changes, at most 700 or so a
room; the ULA keeps every byte the game draws, so no shape, text or panel can differ.
- Sheet: docs/profiles/terramex_clean_scenery.json, made once by `terramex.clean_sheet` from the game's own tiles and all 72
  rooms (rule: nexclash/cleanscenery.py): 119 entries (53 proved, 66 proposed and looked at), 1,449 cells in 33 rooms; 35
  places keep the game's colours: six tiles turned down by eye, and tiles 181, 268, 269, whose graphics the game animates (`CLEAN_KEEP`). The other 39 rooms need nothing. Tiles 256-383 of the
  sheet = tiles 128-255 of the second set (0x918D swaps the sets for the 15 rooms at 0x9AC6).
- Build: asm/terramex_clean_hooks.asm = terramex_hooks.asm with CLEAN_SCENERY; profile section clean_hooks; its page is page 34
  (bank 17, its own bank), Layer 2 pages 36-39 and 42-45 (two buffers, run-time only). In the .nxc it is the colours line: a set may bring a bank, a
  toggle may not (docs/NXC_PATCHES.md 1), so the default needs no spare page.

## Hooks (all only in the option's build)
| Site | Hook | What |
|---|---|---|
| 0x990E CALL 0x99A4, the room build | e_build | the new room's pixels into the Layer 2 buffer not on show; the wait for the beam; the game's own build at 28 MHz; the time saved waited out |
| 0x99EB, a tile of the build done | e_cell | at row 11, the beam below the play area: every sprite off, the buffers change over |
| 0x9A4D, 0x9A52: a tile changes in play (7 calls) | e_tile1, e_tile2 | that cell's entry off, or on again if its own tile is back |
| 0x916A: the 512 colour cells XOR 0x3F (0xB1E8, 0xB1EE) | e_inv | Layer 2's second palette (colours inverted), and back |
| 0x93AF, the menu's clear (as the default) | e_clear | Layer 2's clip window goes with the sprites', a third at a time; then off |
An entry shows only while the map 0xF800 holds, in its cell, the tile it was made for. A changed tile keeps the old cell's
colour in the original too; it is shown as the game has it. The new room comes complete, with its clean colours,
in one frame (the original draws it over about 5); the last room stands whole until then, its figures and clean colours too.
The game's build starts when the beam has shown row 0 and takes about 14 lines a row, the beam 8: it stays behind the beam.
The time until play goes on is the original's (BUILD_WAIT): 94 T more a room, mean.

## Results (2026-12-23; clean 98adebfb, with No figure outlines b0a9d0a2)
- Whole recording, 51,148 frames, in the simulator: 17,787 passes, 86 room set-ups in 57 rooms, 43,551 tile changes, one leave
  of play: registers (R included), memory and screen as the original's; every Layer 2 pixel the sheet's, on a coloured pixel,
  over a cell that holds exactly its tile; nothing left behind: no mismatch. The check keeps the build's own screen and back
  buffer from event to event (`PlayArea`): started from the original's, items the build never draws looked like faults.
- Unit: all 72 rooms, 380 tile changes on changed cells (both routines, away and back), 66 inversions, leaving play: pass.
  The inversion (0x916A) is in no recording; seen in OverSpec with the room's state set by hand.
- Room changes: at every row of every build the check asks for the beam's line: the last picture whole while it is shown, no row
  drawn before the beam has passed it, the figures and buffers changed between line 128 and the frame's end (line 171
  to 192 over the recording), each new row ready before the next frame's beam. The hooks before this one fail it.
- Negative controls, 11 of 11 caught: the beam not waited for; tile changes, room set-ups, inversion not followed; last room left on; left on after
  leaving play; one cell to the right; a colour not in the sheet; a black pixel coloured; no tile test; R not handed back.
- Pace: JNext, 600 updates from the start, seeds 1 / 2: +0.30 / +0.74 % (0.997 / 0.993; default +0.81 / +1.05 %). Simulator,
  whole recording: 1,103 T a frame over the original (default 628), 1.6 %: about 0.98. Worst frame 52,621 T, at a room change.
- With the other options: No figure outlines (built, verified 3,000 frames, both on from the .nxc give the same bytes);
  painted figures (recolour on the option's build changes only the paint and its table).
- OverSpec, default beside option: start, walking, room changes frame by frame (the last room whole with its figures, then the new one complete and clean), lost life, game over, the inverted colours, CAPS SHIFT + Q to the menu and the choice
  screen: nothing left on Layer 2.

## Hardware checklist
Colour inside the shapes, the same shades as round them; nothing of the last room; a place where scenery changes; the menu
after game over; speed and music.

## Lessons
- [kb lesson.redraw-behind-the-beam-changes-in-one-frame: a drawer slower than the beam never shows a half room] failed: starting below
  the play area, the beam overtook the last rows; one Layer 2 buffer, filled after the build, was up to 51 lines late.
- [local: animated tiles] failed: the first sheet held tile 268, whose graphic the game rewrites in play (0x929F, as 181 and
  269): its colours lay on black pixels after 28,338 of the 43,551 tile changes in the recording; worked: compare the tile table with the start
  state at every pass, and leave animated tiles out of the sheet.
- [local: replay from the original's screen] failed: checking the option against a screen that starts from the original's memory
  at every event reported items as faults, first from the screen, then from the back buffer; worked: carry the build's own.

## Friction
- reuse: [none: the clone, the recording and the engine were ready]
- retries: [local: replay from the original's screen] three whole-recording runs (about 19 minutes each) before the check was right.
- environment: [none: no workaround]
- hand-rolled: [none: the replay and pictures use the engine's own verify and an emulator script]
- scratch: [none: scratch scripts stay outside the repository]

## Technique use
- [none: no card fits yet; the cell rule follows patch.layer2-scenery-ring (a cell shows only while it holds what it was made for)]
