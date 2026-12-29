# Thanatos (128K file, Durell 1986)

Techniques: none

## Next session
Stage: B2 passed, beta; the build is 1.1. Next: a test on a board. 

## Snapshot and start (0b)
128K file, bank 0 at 0xC000, 7FFD never written in play. IM 2: the vector's JR reads 0x0000 (0xF3 in the ROM and in every page the hooks map there). 
- Pace start: 90-100:ENTER; 142-152:ENTER; 200-210:ENTER; 259-269:2; 370-380:N; 574-584:Z; 600-610:Q; 614-624:A; 657-667:O; 675-685:P; 717-727:SPACE; 788-798:4
- Pace pass: 0x849D
- Figure mask: dragon frame all 4,2-70,26 body: the shading dots under tail, wing and belly: a chequer inside the dragon's drawn body; on the black sky they read as dark skin, over the sea the original lets it through
- Figure mask: dragon frame all 4,2-70,29 body: the same shading, another pose
- Figure mask: dragon frame all 14,6-66,28 body: the same shading, another pose
- Figure mask: dragon frame all 20,28-125,49 body: single dots of the same shading under tail and belly, and of the one-dot outline between the toes; no opening of the figure is filled (moments 1, 3 and 4 enlarged)
- Figure mask: dragon frame all 21,28-125,49 body: single dots of the same shading under tail and belly, and of the one-dot outline between the toes; no opening of the figure is filled (moments 1, 3 and 4 enlarged)
- Figure mask: dragon frame all 4,28-123,49 body: single dots of the same shading under tail and belly, and of the one-dot outline between the toes; no opening of the figure is filled (moments 1, 3 and 4 enlarged)
- Look moment 1: bright green dragon with a black line round it, before the same village and tower; wing half raised and tail tip up in both, the head's jaw closed, open in the original; the dark patch on the ground runs whole up to the dragon's leg; in the original its top rows and right half are missing (colour clash); the shading dots under the body are black, blue in the original.
- Look moment 2: bright green dragon with a black line round it, before the same village and tower; wing folded, tail and head alike in both; the dark patch on the ground runs whole up to the dragon's leg; in the original its top rows and right half are missing (colour clash); the shading dots under the body are black, blue in the original.
- Look moment 3: bright green dragon with a black line round it, before the same village and tower; wing half raised, folded in the original, tail near its pose: the two runs are 29 frames apart and the poses are drawn by chance; the dark patch on the ground runs whole up to the dragon's leg; in the original its top rows and right half are missing (colour clash); the shading dots under the body are black, blue in the original.
- Look moment 4: bright green dragon with a black line round it, before the same village and tower; wing half raised and tail tip up in both, the head held higher than in the original; the dark patch on the ground runs whole up to the dragon's leg; in the original its top rows and right half are missing (colour clash); the shading dots under the body are black, blue in the original; panel as the original.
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
- h_fig (0x7DF4): a picture of the directory in one of its colours is copied, clipped and turned, to the hidden screen; then the game's drawer runs at 28 MHz into the figures' own copy of the page 0x6000-0x7FFF (Next page 25 in slot 3); landscape runs the game's drawer in the game's buffer. h_pre (0x8473): cuts the ground patches, waits the time the drawer would have taken at 3.5 MHz. h_commit (0x8498): after the copy, below the play area, the two screens change places; the other is emptied where it had been drawn on. h_hide (0xD0E4): no figures on a cleared screen.
- R (39 places read it): the drawer's M1 count depends on picture, shift, clip and on the colour cells already drawn, so it is run, not calculated: before a pass's first figure the 512 colour cells go to the own page, and every register and R come out as the original's. The hooks' own M1 cycles are taken off by constants (R_* in the asm).
- What R still differs by between two free runs: the number of interrupts a pass takes. With equal draws given to both, 367 passes make the same drawer calls, R is equal at the first and stays level over runs of passes; it moves by whole interrupts (20 M1 cycles each) when the build's pass is a frame shorter. So poses, drawn by chance, drift apart as in two runs of the original.
- Interrupts inside a hook: the vector's JR reads 0x0000; the pages the hooks map there hold 0 and JP h_irq, which runs the game's routine and adds its M1 cycles to the account.
- Dark patches on the ground (0x8FA2, 0x92C3, 0x9302, 0x925E; scenery that scrolls with the land, first noted as the dragon's shadow): the own page gets the ground lines before the first figure, the figures' masks work on them there, and h_pre takes from the patches' cells the dots the masks have cleared. Scenery drawn after a figure (more patches, waves) makes the cut happen first and the ground be copied again. In the original the rest of the missing dots go with the whole colour cells a figure enters (0x7FC5): colour clash, left out here (the eight stores are NOPs in the own page; with them back the patch has the original's straight cut).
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
- Default 5: met: h_hide (0xD0E4) takes the figures off a cleared screen (title and menus); planted fault "figures left on a cleared screen" caught (14 of 14)
- New feature: figures no longer blank the landscape around them
- Smooth scrolling later: possible in principle (the landscape comes from an object list with dot positions, and both layers are redrawn in every pass), but a pass takes 7 to 9 frames, so it needs in-between pictures or a much faster landscape drawer; no work done.

## Pace
- The hooks save most of the drawer's time and h_pre gives it back: measured T a line for every picture (nexclash/thanatos_pictures.py), T a dot of shift by width and mask kind. Whole passes take 0.9996 to 1.004 of the original's time over five parts of the recording; one pass can be up to 13 % off, the next ones make up for it where the wait for the beam is the cause.

## Not covered
- Pictures the recording never shows (they would be drawn by the game as before) and colours it never gives a known picture.

## Lessons
- [kb lesson.di-in-a-hook-loses-interrupts] worked: a trace of where the interrupt's line found interrupts off put the losses in the hidden screen's emptying, not in the wait for the beam that looked like the cause; EI there.
- [local: a directory of the game's own pictures, read with its own drawer] worked: ink and mask of all 167 pictures came from running the drawer on an empty and on a full buffer; turned and shifted forms follow by two formulas checked on every picture.
- [local: a line round every part of a figure made of parts] failed: the dragon's neck and tail got black seams at the joints. worked: a line only where the game's own mask has its rim.
- [local: time of a skipped routine] failed: call times from a replay with interrupts were 4 to 8 % too long. worked: the same calls timed without interrupts.
- [local: castle rubble in colour 0] failed: drawn as a figure it stood over the wall with its mask (153 dots the original hides). worked: colours 0 to 2 of the castles stay in the buffer.
- [local: the game's mask as the figure's shape] failed: the mask clears whole blocks (a bar over an archer's head, a block between legs), which stand out black on the blue ground. worked: black only inside the body and one dot round it; the check counts apart the body dots that only the wider mask takes away.

- [local: a figure drawn after a wave] failed: figures on a layer of their own stood in front of the sea that the original draws over them. worked: the waves cut the layer too.
- [local: the colours of one actor's pictures taken from one recording] failed: one dragon picture came in cyan once in 105,771 frames. worked: every picture of the dragon in both of its colours.
- [local: the mask measured with colour cells left alone] failed: with a colour the drawer clears whole cells. worked: ask the original's pass which call cleared the dot.
- [local: two runs compared at the same pass in a game that reads R] failed: poses differed and were taken for dither. worked: give both runs the same R values; then every draw call is equal and what still differs is the build's.
- [local: R when the skipped routine's way depends on the screen] worked: run the game's own drawer at 28 MHz on a copy of its page: R, registers and interrupts come out right with no formula, at a seventh of its time.
- [local: a variable of an interrupt routine in the page below 0x4000] failed: with Layer 2's write map on, the write went to the picture (two stray dots, one frame) and R lost the count; the simulator had no such map, the first emulator picture showed it. worked: the variable stands above 0x4000, and the unit cases count writes to the hooks' page while the map is on.
- [local: scenery cut at the end of the pass] failed: patches and waves drawn after the first figure went with it (68 of 2,400 passes, first at frame 18,870; a check of 2,000 frames was clean). worked: cut before any later scenery, copy the ground again for the next figure.
- [local: a missing piece of scenery put down to the mask] failed: half of the dots went with whole colour cells, not with the mask. worked: the game's drawer run twice, with and without a colour.

## Friction
- reuse: [none: nothing to reuse]
- retries: [local: notes and files not yet written] A0 stopped twice on template text; B1 once on the missing sites table
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [local: replay of a part of the recording from a saved state] a scratch script

## Technique use
- patch.preserve-r: used: R compared after every drawer call, at the end of every pass and in the unit cases with interrupts inside the hooks

## Lesson use
- lesson.back-buffer-displayed-frame: helped

## 1.1 (2026-12-29): lost interrupts

1.0 held interrupts off through `h_commit`'s whole work after the copy; the frame interrupts that came while the hidden screen was being emptied (the LDIR) were lost, so the game's interrupt counter and tune ran slow. A trace of where the interrupt's line found them off put every hook-page loss in that loop, none in the beam wait. `h_commit` now turns them on after `enter_d`, as the other hooks do (`h_irq` serves them and keeps R's account).

JNext, 2,125 frames of one scene: 1.0 lost 77 interrupts the original takes, 1.1 none; longest gap 101 to 81 ms (the original's own); passes a second 14.54 and 14.56 against 14.00. Whole recording (selftest --verify --stamp): passed.

## Stage log
- 2026-12-20 stage 0, A1, B1 (figures as sprites cut from the drawer's result at run time; given up).
- 2026-12-28 rebuilt: ready-made pictures on two Layer 2 screens.
- 2026-12-28 whole recording replayed: a missing dragon colour, waves over creatures and the check's own mask put right; all 11,872 passes clean in pieces.
- 2026-12-28 look at equal R: tail and wing pose traced to R; uncut shadow found; look item h still fails.
- 2026-12-28 R kept (own buffer page), ground patches cut by the figures' masks; three planted faults added (14).

## Patch plan
- Runs fast: 2026-12-28, ratio 1.0216 (emulator) is above 1.02: the game runs faster than the original (the overall timing rule); hold it to the original's time with a pace window round the code that got faster
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 9 figure(s), never read at any moment (first frame 1099 (build frame 1086) at (131, 92): the edge's colour also goes on inside at 64 % of the places); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: the gaps of 4 of 9 figure(s), never told from the scenery in the sprite's place and pose (first frame 1099 (build frame 1086) at (149, 100)); 4 moments, pace 1.02 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.02 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
