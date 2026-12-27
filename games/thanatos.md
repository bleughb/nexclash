# Thanatos (128K file, Durell 1986)

Techniques: none

## Next session
Stage: engine rebuilt 2026-12-28 (Layer 2 pictures); the counted whole verify, both emulators, the speed test and the look on a real screen are owed. No counted B2 check used.

## Snapshot and start (0b)
128K file, bank 0 at 0xC000, 7FFD never written in play. IM 2: the vector's JR reads 0x0000 (0xF3 in the ROM and in every page the hooks map there). 
- Pace start: 90-100:ENTER; 142-152:ENTER; 200-210:ENTER; 259-269:2; 370-380:N; 574-584:Z; 600-610:Q; 614-624:A; 657-667:O; 675-685:P; 717-727:SPACE; 788-798:4
- Pace pass: 0x849D
- Look moment 1: fault: bright green dragon with black line, wing raised in both; tail in another pose (R); a solid black bar stands under the belly: the whole shadow, whose top rows the original's dragon blanks; on the blue ground the tail's shading dots are black, blue in the original.
- Look moment 2: fault: wing raised in ours, not in the original, and tail in another pose (R); a solid black bar stands under the belly: the whole shadow, whose top rows the original's dragon blanks.
- Look moment 3: fault: wing as the original, tail in another pose (R); a solid black bar stands under the belly: the whole shadow, whose top rows the original's dragon blanks.
- Look moment 4: fault: wing as the original, tail in another pose (R); a solid black bar stands under the belly: the whole shadow, whose top rows the original's dragon blanks; panel, moon and castle as the original.
- The start keys are the recording's own menu keys: they define Q A O P SPACE.
Recording: 105,771 frames of a person's play, from its own snapshot.

## How the game draws
- One pass: landscape and castles, then creatures, then the dragon, all into a back buffer (dots 0x6000-0x6FFF, colour cells 0x7000-0x71FF); then 0x8473 plays the tune and the copier 0x849D PUSHes the buffer to the screen (rows 12-15 first) and clears it. No HALT: a pass takes 4 to 17 frames, mostly 7 to 9.
- 0x7DF4 is the one masked drawer: HL = picture (lines, width and mask kind, dots), B = its lowest line (highest when upside down), C = cell, A = dots to the right, 0x7AD2 = flags (bit 7 turned round, 6 upside down, 5 without its mask), 0x7AD3 = colour. Colour 128 = "as the cells are": landscape.
- 0x830A sets the lowest line for pictures (0x7E68): 124 while creatures are drawn, so that the sea covers the serpent.
- The castles' filler (0x8CE8) reads the buffer's colour cells (bit 1 = red): red, blue and black castle parts must stay in the buffer. Lines (0x831E) are castle outlines and gates.
- 0xD0E4 clears the screen for title and menus.
- Map: the object list walked by 0x8661; position 0xFD14.

## Build
- Route: Layer 2, two screens of 128 lines. Counted over the whole recording: up to 45 figure pictures and 24,000 dots in one pass, about 20 pictures for the dragon alone, up to 40 x 30 dots each; 167 pictures in 293 colour pairs (every dragon picture in both of the dragon's colours, green and cyan) hold over 100,000 dots. 128 sprites / 64 patterns do not hold that, and one line can cross more than 12 of them.
- Routine 0x7DF4: figure plotter. Evidence: 0x7FD4 LD (HL),A
- h_fig (0x7DF4): a picture of the directory in one of its colours is copied, clipped and turned, to the hidden screen; landscape runs the game's drawer. h_pre (0x8473): waits the time the skipped drawer would have taken. h_commit (0x8498): after the copy, below the play area, the two screens change places; the other is emptied where it had been drawn on. h_hide (0xD0E4): no figures on a cleared screen.
- The pictures are read from the game with its own drawer at build time: body = its ink; inside = dots the body encloses, or that stand between two body dots (shading at an open edge); line = up/down/left/right neighbours of the body. Every other dot the game's mask clears is see-through (4,987 dots in 152 pictures: under the horses, between legs and stones). No line where the mask leaves a joint between two parts of the dragon open. All 167 pictures looked at on one sheet: no exception needed.
- Colours: each figure keeps the game's own colour (dragon green, serpent yellow...), BRIGHT as the drawer paints it; the line is black, because the original shows the rim of the mask as black on the blue ground and the red castles; it does not show on the black sky. Option: no outline (dots left out of the pictures, no other code).
- Painting: 42 kinds with three palette entries each; from entry 127 on the palette is free. Box with one dot of margin round every picture.
- The sea's waves (0x9C3F, 0x9D40) are drawn after the creatures that stand in it: before the game's drawer draws one, the hook takes away the figures' dots it covers (a second kind of picture, in the transparent entry).
- A figure in colour makes the game's drawer clear the whole colour cells it stands in; the build does not. The check reads from the original's own pass which call cleared a dot, and counts such dots with the wider mask.
- Moon and sun stay in the game's screen; the dragon passes in front of them.
- Blitter evaluation: not used: ready pictures go to Layer 2 by CPU (LDIRX), up to 24,000 dots a pass; with the time given back whole passes take 0.9996 to 1.004 of the original's over five parts of the recording (simulator)
- Default 1: met: every picture the recording draws as a figure is on Layer 2; the check allows no figure for a pass without its picture (pictures never shown: see Not covered)
- Default 2: met: landscape and castles are drawn by the game's own drawer, moon and sun stay; the sea's waves take the figures' dots away
- Default 3: met: figures are laid in the order of the game's own drawer calls; the shown Layer 2 screen is compared dot for dot
- Default 4: met: each figure keeps the game's own colour as its drawer paints it (the dragon green or cyan); none is read from screen cells
- Default 5: met: h_hide (0xD0E4) takes the figures off a cleared screen (title and menus); planted fault "figures left on a cleared screen" caught (10 of 10)
- New feature: figures no longer blank the landscape around them
- Smooth scrolling later: possible in principle (the landscape comes from an object list with dot positions, and both layers are redrawn in every pass), but a pass takes 7 to 9 frames, so it needs in-between pictures or a much faster landscape drawer; no work done.

## Pace
- The hooks save most of the drawer's time and h_pre gives it back: measured T a line for every picture (nexclash/thanatos_pictures.py), T a dot of shift by width and mask kind. Whole passes take 0.9996 to 1.004 of the original's time over five parts of the recording; one pass can be up to 13 % off, the next ones make up for it where the wait for the beam is the cause.

## Not covered
- Pictures the recording never shows (they would be drawn by the game as before) and colours it never gives a known picture.
- R: the game takes chances from R (LD A,R, 39 places) and the hooks do not keep it (card patch.preserve-r: owed). With the same R values given to both runs, 367 passes made the same draw calls; without, dragon, wing and tail differ from the first pass on. Pace is not the cause.
- Shadow: the game's drawer draws it whole and the dragon's mask then blanks its top rows; the hook skips that mask, so the whole shadow shows (open fault).

## Lessons
- [local: a directory of the game's own pictures, read with its own drawer] worked: ink and mask of all 167 pictures came from running the drawer on an empty and on a full buffer; turned and shifted forms follow by two formulas checked on every picture.
- [local: a line round every part of a figure made of parts] failed: the dragon's neck and tail got black seams at the joints. worked: a line only where the game's own mask has its rim.
- [local: time of a skipped routine] failed: call times from a replay with interrupts were 4 to 8 % too long. worked: the same calls timed without interrupts.
- [local: castle rubble in colour 0] failed: drawn as a figure it stood over the wall with its mask (153 dots the original hides). worked: colours 0 to 2 of the castles stay in the buffer.
- [local: the game's mask as the figure's shape] failed: the mask clears whole blocks (a bar over an archer's head, a block between legs), which stand out black on the blue ground. worked: black only inside the body and one dot round it; the check counts apart the body dots that only the wider mask takes away.

- [local: a figure drawn after a wave] failed: figures on a layer of their own stood in front of the sea that the original draws over them. worked: the waves cut the layer too.
- [local: the colours of one actor's pictures taken from one recording] failed: one dragon picture came in cyan once in 105,771 frames. worked: every picture of the dragon in both of its colours.
- [local: the mask measured with colour cells left alone] failed: with a colour the drawer clears whole cells. worked: ask the original's pass which call cleared the dot.
- [local: two runs compared at the same pass in a game that reads R] failed: poses differed and were taken for dither. worked: give both runs the same R values; then every draw call is equal and what still differs is the build's.

## Friction
- reuse: [none: nothing to reuse]
- retries: [local: notes and files not yet written] A0 stopped twice on template text; B1 once on the missing sites table
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [local: replay of a part of the recording from a saved state] a scratch script

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.back-buffer-displayed-frame: helped

## Stage log
- 2026-12-20 stage 0, A1, B1 (figures as sprites cut from the drawer's result at run time; given up).
- 2026-12-28 rebuilt: ready-made pictures on two Layer 2 screens.
- 2026-12-28 whole recording replayed: a missing dragon colour, waves over creatures and the check's own mask put right; all 11,872 passes clean in pieces.
- 2026-12-28 look at equal R: tail and wing pose traced to R; uncut shadow found; look item h still fails.
