# Shadow Warriors (128K, Ocean 1990: scrolling beat 'em up, six rounds)

Techniques: patch.hook-times-itself, patch.hardware-mirror

## Next session
Stage: first playable version, 0.1. Whole recording verified (91,559 frames); played in OverSpec. Next: a test on a board; the owner's word on what the sprites are to be used for (below, "Clash").
Not done: the painting parts of the engine contract (`RECOLOUR`, `COLOURS`, `scenery_map`), the record in docs/records, round 6 looked at in an emulator (replay only).

## Snapshot and start (0b)
128K, interrupt mode 2. The build starts where the tape's loader starts the game, 0xFD97 (`python -m nexclash.tapestart TZX -o START --at 0xFD97 --machine 128`). A state taken at the title holds round 1 unpacked: 13,382 bytes that are not on the tape; at 0xFD97 it is 411.
- The recording is of the same release: every patched place holds the same bytes.
- Start-up tail: 0xBC00, the tile pool, written by 0xFEC1 before anything reads it. NOT below the stack (0x5B71 and up): 0x5B6A-0x5BBF is the game's paging code, and with the tail there fire on the title does nothing.
- After the start the game stands still until the player walks: the original does the same.

## Clash
The original has next to none. Its figures stand on whole character cells; a cell with a colour of its own replaces the scenery's cell, and an edge cell only cuts black out of the scenery, whose colour stays. All papers are black. Each figure in its own cell colours over the scenery in its own IS the original's picture: 16,305 of 16,305 updates.
So the patch has no "Colour clash fix" line. The sprites are the ground for movement between the 8-dot steps, painted figures or the arcade's colours.

## Observations (basis; scope: this recording)
- observed: one loop an update: 0xF906 draws the map into a cell table (0xC470), the plotter (0xF358, all calls from 0xF212) puts the figures in it back to front, 0xF73B copies it to the screen.
- observed: at 0xF3E6, behind the clipping: IX+6/7 place in cells, IX+3 bits 4-6 colour set, bits 0-3 mirrored; IY graphic (width, height, stream); HL stream, B first row, C rows.
- observed: a stream word: bits 0-2 cells to skip, high byte 0 an empty cell, bit 15 the row's last, the rest the cell's picture (0x5CE8-0x7D5F); its attribute at 0x7D62 + number, 0x40 = edge.
- observed: at most 113 sprites (round 5), 56 new patterns and 12 figures an update; 32 sprites on a line.
- observed: the bit-reverse table has one wrong byte, 0xC990 = 0x33 for 0x09. The sprites mirror truly, so up to a few dots of a mirrored figure differ.
- observed: once (frame 88,121) a figure runs past the table's right end and shows at the other side of the next row. The sprites do not.
- observed: graphics change only behind 0xFEB5 (a round is unpacked).
- observed: H pauses (0xFE71), polled by 0xD158 once an update and all through the pause.
- observed: the game reads R (0xD50C, 0xDE68, 0xEFB5, 0xEFDD, 0xF0DE, 0xFD59 in bank 7): two runs with the same keys part.
- observed: still objects (phone box, lamp post, bench, barrel, tree) have figures behind and before them, in 558 updates both at once at one bench: they are sprites too.

## Patch plan (STANDARD 4-5)
- 0xF3E6 plot: the figure becomes sprites of 16x16 in a list, patterns by the stream address of their first cell, 64 new ones an update at most. What does not fit goes to the game's own plotter (never in the recording).
- 0xF7E5 row 5 of the copy: patterns and attributes go out behind the beam.
- 0xFEB5 round load: patterns forgotten, palette from the game's table 0xF318. 0xF2DC fade: the sprites fade with the view.
- 0xD1AE keys: Kempston added to the chosen key set; left and right, or up and down, at once = no pad there. 0xFE74: G with H is no pause (G + H opens the cheats).
- Pace: each plot waits for the original's own time, worked out from rows, skips and cells (fit: 6.9 T at worst over 13,121 plots). One plot against the original: -152 to +96 T.

## Cheats (each run in OverSpec against a run without it)
- Infinite lives: 0xD76A and 0xDA99 = 0xB6. Immunity: 0xDFB4 = 0xC9. Infinite credits: 0xF2BD and 0xFE21 = 0. Published, but for 0xFE21.
- Infinite energy: 0xDA88 = 0xB6, 0xDA8E = 7: the bar stays full (the published pair leaves it at 0).
- Harder: half energy: 0xCB25 = 2, 0xDA97 = 2. Harder: one life: 0xCB26 = 1.
