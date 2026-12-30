# Shadow Warriors (128K, Ocean 1990: scrolling beat 'em up, six rounds)

Techniques: patch.hook-times-itself, patch.hardware-mirror

## Next session
Stage: 0.4. "Painted scenery" (off by default, from a picture pack): streets, figures, panel, texts, and since 0.4 the title and a picture behind each text. Next: a test on a board.
- Fixed in 0.2.1: 0.1 and 0.2 could not be played past round 1. The hook at a round's load (0xFEB5) lost A, the round's number, so every load unpacked round 1 again.
- Why the checks missed it: the replay runs the original and hands each hook the original's memory, one hook at a time, so a fault never carries on; and at this hook only the memory was compared, not the registers. Nobody had played past round 1.
- Now: behind every hook all registers, flags, the stack and the interrupts' state are compared with the game's own code from the same moment; what differs must be proved dead (both runs go on with the game's code until every register is the same, by the same way, with the same memory). All twelve loads are in it, and 0.2's fault is a planted fault.
- Proved on the recording (91,559 frames, 16,305 updates): the pictures, the memory and the registers behind each hook, moment by moment. That is not the same as playing the build through.
- Run in OverSpec from the Browser, with the fix on and with every line off: rounds 1 to 6 one after the other with their real loads, each last enemy, continue in the street and at the last enemy, game over in round 2, a new game, the ending. After each load the round's graphics in memory are those that the original's loader unpacks. Each round's end was reached by a poke inside the round, so the streets themselves were not walked from end to end.
- 0.3 leaves the 0.2.1 build's code as it is: the painted build has its own (`painted_hooks` in the profile).
Not done: the record in docs/records.

## Snapshot and start (0b)
128K, interrupt mode 2. The build starts where the tape's loader starts the game, 0xFD97 (`python -m nexclash.tapestart TZX -o START --at 0xFD97 --machine 128`). A state taken at the title holds round 1 unpacked: 13,382 bytes that are not on the tape; at 0xFD97 it is 411.
- The recording is of the same release: every patched place holds the same bytes. It begins behind round 1's load.
- Start-up tail: 0xBC00, the tile pool, written by 0xFEC1 before anything reads it. NOT below the stack (0x5B71 and up): 0x5B6A-0x5BBF is the game's paging code, and with the tail there fire on the title does nothing.
- After the start the game stands still until the player walks: the original does the same.

## Clash
The original has no wrong colours, but it has holes: its figures stand on whole character cells. A cell with a colour of its own replaces the scenery's cell, and an edge cell cuts black out of the scenery. So black squares go with every figure: of the cells a figure shares with scenery the original changes scenery dots in 69% (539,964 of 777,834 counted; the proof's parts overlap, so 1,273 of 17,578 updates count twice), this build in none.
- Figure outline: shape: one dot of black round the ink, on the whole graphic, not cell by cell; black that is open to the outside is scenery, black enclosed in a figure stays. "No figure outlines" (off) takes the one dot away.
- Rule: ink = the lit dots of the graphic's own cells; wall = ink and its 8 neighbours; sea = what a 4-connected flood from the graphic's edge reaches outside the wall. The sea is transparent.
- Kept by hand: round 6, the last enemy's flame smoke (0x8182, 0x8186: cells from column 8 on, column 7 from row 3) and the platform on chains (0x8192): their black at the edge is their own.
- Left as they are: tables 0x84C8 (phone box, its wreck, car, smoke, tree trunk) and 0x8CC8 (bench, barrel, wrecks, things to pick up, explosions, pole, sign): the black at their edges is their own shade or shadow, cut to shape already.
- Made while the game runs, at each round's load, from the player's copy: nothing of the game is in the patch or here. The unpacker runs at 14 MHz, the silhouettes at 28 MHz take 27 to 36 frames (33 to 45 without outlines) of at least 78 that this frees, and the rest of the original's time is waited out: a load ends 1 to 3 lines after the original's.

## Observations (basis; scope: this recording)
- observed: one loop an update: 0xF906 draws the map into a cell table (0xC470), the plotter (0xF358, all calls from 0xF212) puts the figures in it back to front, 0xF73B copies it to the screen.
- observed: at 0xF3E6, behind the clipping: IX+6/7 place in cells, IX+3 bits 4-6 colour set, bits 0-3 mirrored; IY graphic (width, height, stream); HL stream, B first row, C rows.
- observed: a stream word: bits 0-2 cells to skip, high byte 0 an empty cell, bit 15 the row's last, the rest the cell's picture (0x5CE8-0x7D5F); its attribute at 0x7D62 + number, 0x40 = edge.
- observed: at most 113 sprites (round 5), 56 new patterns and 12 figures an update; 32 sprites on a line.
- observed: the bit-reverse table has one wrong byte, 0xC990 = 0x33 for 0x09. The sprites mirror truly, so up to a few dots of a mirrored figure differ.
- observed: once (frame 88,121) a figure runs past the table's right end and shows at the other side of the next row. The sprites do not.
- observed: graphics change only behind 0xFEB5 (a round is unpacked).
- observed: three callers of the load: 0xFDE4 (a game's start, always round 1), 0xFF63 (the next round), 0xFF15 (the last enemy, A + 0x80). A continue loads nothing.
- observed: H pauses (0xFE71), polled by 0xD158 once an update and all through the pause.
- observed: the game reads R (0xD50C, 0xDE68, 0xEFB5, 0xEFDD, 0xF0DE, 0xFD59 in bank 7): two runs with the same keys part.
- observed: still objects (phone box, lamp post, bench, barrel, tree) have figures behind and before them, in 558 updates both at once at one bench: they are sprites too.

## Patch plan (STANDARD 4-5)
- 0xF3E6 plot: the figure becomes sprites of 16x16 in a list, patterns by the stream address of their first cell, 64 new ones an update at most. What does not fit goes to the game's own plotter (never in the recording).
- 0xF7E5 row 5 of the copy: patterns and attributes go out behind the beam.
- 0xFECA round load: unpack, silhouettes, wait (above); patterns forgotten, palette from the game's table 0xF318. 0xF2DC fade: the sprites fade with the view.
- 0xD1AE keys: Kempston added to the chosen key set; left and right, or up and down, at once = no pad there. 0xFE74: G with H is no pause (G + H opens the cheats).
- Pace: each plot waits for the original's own time, worked out from rows, skips and cells (fit: 6.9 T at worst over 13,121 plots). One plot against the original: median -46 T, from -3,002 to +1,466 (33 states of the replay). The upload in the copy, the rows' calls and the five looks at the pad are a debt that the next update's plots repay; without the pad's share every update was 670 T late.
- Pace measured in OverSpec, same keys in both: an update's last plot begins 66 T later than the original's (mean of 59 updates with the same steps); 5.90 frames an update against 5.88 (the game reads R, so the runs part after a while); fire on the title to round 1's first picture 322 frames against 321. Over an update the hooks' own work never passed the original's plots (910 updates of round 2: at least 1,743 T to spare).

## Painted scenery (0.3, pictures behind the texts 0.4)
The pack is made from a folder of paintings (NEXCLASH_PAINTINGS): six streets of 2048 x 192, the figures, the panel with its letters, digits and icons, and `pages`: the title (256 x 192) and seven pictures of 256 x 112, each with a palette of its own. Without the folder only the 0.2.1 builds are made; without `pages` the texts stand on black.
- Memory: pages 16-19 and 24-33 as before, 20-21 the small pictures and the reader's page, 34-95 the street. 95 is the last page of 1 MB, so it runs there; the panel lies in the free ends of the street's last 16 pages.
- Street: Layer 2, 320 x 256, scrolled to the game's own place in the map. Figures: sprites, 16 sets of colours a round. Shown at row 5 of the game's copy, as before: the Copper changes over beside line 79, so street and figures change in the same frame.
- Panel: Layer 2 with its second palette. The Copper's list has three waits: line 63 (the panel's last 16 lines), 79 (the street), 191 (back). The hooks never write the view's registers, only the list. A colour is written only while the Copper stands still: NEXTREG 0x43 is its register, too.
- Texts: every character of the game goes through 0xF948. Rows 0-9 are digits of the panel, drawn into Layer 2 when they change; the others are sprites, one a letter, coloured by the game's attribute (0x42, 0x44, 0x45, 0x46, 0x47) and, for the strings of the title and the ending (0xCA62-0xCAD8), otherwise. The view is dark then: the sprites' colours are lent.
- Pictures behind the texts: which one is told by a text's first letter, its row and character (title S in row 12, authors M 14, GET READY G 15, guardian P 12, demon T 13, for THE DEMON is printed before PREPARE TO MEET, ROUND CLEAR R 15, CONTINUE C 23, GAME OVER G 16, ending Y 12). They fade with the letters.
- The title has the whole screen: no panel, the Copper stands, the game's name is in the picture and not printed, the best score stands small at the upper right once a game was played. Behind its fade the title stays, black: the game's own panel lies below it.
- 2 MB: the eight pictures stay in pages 96 to 135, read with the first round (62 frames, the title is on show meanwhile). 1 MB: one at a time in pages 88 to 95, over the street's last 8 pages: 9 frames before a text, and 17 frames to read the street again before the first picture of play, in the dark. Which one it is, two marks in pages 96 and 135 tell.
- The start: panel and title come before the game's own unpacker. The start state has the attributes of the game's panel (0x5800-0x593F) black and the reader puts them back behind its first job, pack or no pack: the game reads and writes none of them before its first load.
- Lives and energy: drawn behind 0xDBFE from the attributes the game has set (0x58A2, 0x58E2).
- Fade (0xF2DC): both palettes x step / 7; the letters' too.
- The game's own picture goes on underneath, unseen: its time stays, and what it reads there.
- Pace in OverSpec, both from the same moment of the recording with the dice (LD A,R, five places) held still, so that every update is the same. Frames for 120 updates, every line off against Painted scenery: round 2 from frame 12,000: 723 and 722, from 18,000: 687 and 687; round 5 from 58,780: 959 and 959, from 58,820: 939 and 940.
- Proof (shadow_warriors_painted_check.py): over the recording every picture is compared with one worked out from the paintings, the panel and the texts with what the game's own screen says; each text's picture and its fade dot for dot, too; memory and registers behind each hook as for the other build. The first 3,000 frames also on a Next with 1 MB.

## Cheats (each run in OverSpec against a run without it)
- Infinite lives: 0xD76A and 0xDA99 = 0xB6. Immunity: 0xDFB4 = 0xC9. Infinite credits: 0xF2BD and 0xFE21 = 0. Published, but for 0xFE21.
- Infinite energy: 0xDA88 = 0xB6, 0xDA8E = 7: the bar stays full (the published pair leaves it at 0).
- Harder: half energy: 0xCB25 = 2, 0xDA97 = 2. Harder: one life: 0xCB26 = 1.
