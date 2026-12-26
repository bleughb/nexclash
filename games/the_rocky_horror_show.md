# the_rocky_horror_show (128K, side-view flip-screen adventure, walking figure in one-colour rooms)

Techniques: `patch.preserve-r`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B2 done (beta). Then: a hardware round (no torn figure while walking, pace, the lift, the ending), then B3.

## Snapshot and start (0b)
128K; PC 38846 (0x97BE); IM 2, DI, I = 0x80; up to 16 bytes below the interrupted SP; border 0. Plain: the_rocky_horror_show.nex: tail at 0xB6AB (the plotter's shift buffer, filled by every plot before it is read; 0x619A, taken first, is room data read at frame 42112); 0x5B00-0x5BFF kept (90 bytes the game reads there, first 0x5B06); simulated boot: OK (nextboot.check, both loaders). The user tests it on the Next with the stage-1 question.
- Recording proof: 211/261 chunks of Rocky Horror Show, The (1985)(CRL Group)(128K).tzx in the recording's start RAM (81%; needs 64): proved, the recording holds the file to process
- File to process: Rocky Horror Show, The (1985)(CRL Group)(128K).tzx (md5 264c7b99c892000ee88e7078ea56bc4f), taken because the person's recording proves it (211 of 261 chunks). The list's file, the (128K).z80 (md5 f4da342da5156371b5b8075f673b9b5c), was not taken: it holds 0 of the recording's 130 chunks and is a different build from 0x8000 up.
- Start state: the recording's own start snapshot (PC 0x97BE, 128K).
- Start keys tested (toolkit simulator from that state, screens seen): `B` (Brad; Janet is the other), `ENTER` (keyboard), then `M` walks right and `Z` turns or acts. The recording also uses A, N and SPACE.

## Suitability and coverage (stage 0)
Moving figures: yes (the player and other characters; the preview shows a rider on a motorbike among them). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none.
Clash: CLEAR (2.7% of frames); rooms are one colour, so the gain is figure colour and smoothness.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed (corrected at A1): work buffer 0xC000-0xCFFF and clean room 0xD000-0xDFFF, both in bank 0, screen layout, 128 lines; the play copy is 0x9E4B-0x9E54 (LDIR, no wait).
- observed: IM 2 (I=0x80, handler 0x8181, its JP operand rewritten by 0x86B2), interrupts every frame; a fixed wait at 0x83FB before the block copy at 0x8405 (only when a room is entered; keep its length). LD A,R at 0xA8BE and 0xB09C. 90 bytes at 0x5B00-0x5BFF are read; tail at 0x619A.
- observed at A1: every figure goes through one plotter, 0x85B4; the hero in the lift is drawn by 0x88AD and 0x8439 instead.
- observed at A1: no collision test reads a picture (boxes in 0xAEC4 and 0xB020).

## Patch plan (STANDARD 4-5)
- First questions: clash: none in the strict sense: a room has one ink on one paper, so hero, the other people, the motorbike and the scenery share the same colour, and all are line drawings: people disappear in front of railings and curtains; telling them apart is the gain. BASIC: no. Edition: CRL 1985, 128K tape (211 of 261 pieces in the recording's start). In play: yes, to the ending.
- Nearest finished game: druid (clean scenery copy, work buffer, screen, a new picture every few frames). Different here: the whole room is copied to the buffer on every pass, so nothing is put back figure by figure, and the copy to the screen waits for nothing.
- Structure (read in code, proved by the replay): a pass starts at 0x97FC: LDIR clean room 0xD000 to the buffer 0xC000 (4096 bytes, screen layout of the upper two thirds, 128 lines), room things drawn into the buffer (torches 0x981F, lift 0x98CA and 0x9969, doors 0x9AB0), people moved, people of the hero's room listed at 0xA128 and sorted by line (0x9BF0 to 0x9C49), drawn from the farthest to the nearest (0x9C53 to 0x9D31), room 13 its four things (0xB2F6), then 0x9E4B copies the buffer to the screen, 0x9E6A looks at the pause key, JP 0x97FC. No HALT: a pass lasts as long as its work, 3 frames to 8, median 3.9; interrupts are on (music in bank 1, clock, thermometer).
- The figure table: 8 records of 8 bytes from 0xA0BB: +0 room (0xFF = nowhere), +1 x, +2 line, +3/+4 the figure's own routine, which turns its picture round when needed, counts its step and gives HL picture, B line, C x, D height, E bytes wide. #0 0xA530 the figure in a long dress, #1 0xA33A the hunched man, #2 0xA58D high hair, #3 0xA378 the strong man, #4 0xA3C0 the motorbike, #5 0xA4B7 or 0xA4AC the hero's partner, #6 (0xA0EB) 0xA430 the hero, 0xA994 when he has lost his clothes (0x81CC), #7 0xA5CB short hair, #8 0xA6BB the hunched man's bolt, #9 0xA644 and #10 0xA668 pieces of the room (two pillars in room 0, statues and pots in room 6).
- Picture data: width x height bytes of ink, then as many of mask (mask AND, then ink OR). Any dot place: x 0 to 255, line 0 to 127, cut at line 128. Pictures are turned round in memory (0x8222), hero and partner change places in memory when the other hero is chosen (0x935E), 0xA60E changes the hair of 0xE608 for one plot and back. The motorbike's turn (0xA3EB, 0x168 bytes from 0xE000) also turns the first 40 bytes of the long dress' first picture 0xE140: a slip of the game, seen at frame 39203. So make the sprite patterns from the picture in memory at the plot, never from a list of addresses.
- Routine 0x85B4: figure plotter. Evidence: 0x8643 LD (BC),A
- Routine 0x8439: other. Evidence: 0x8457 LD (DE),A
- Routine 0x88CB: other. Evidence: 0x892F LD (DE),A
- Routine 0x97FC: back buffer writer. Evidence: 0x9805 LDIR
- Routine 0x9E4B: screen copier. Evidence: 0x9E54 LDIR
- Routine 0x83F1: screen copier. Evidence: 0x8405 LDIR
- Routine 0x8408: attribute writer. Evidence: 0x8411 LD (HL),A
- Routine 0x9434: character printer. Evidence: 0x9467 LD (DE),A
- Chosen: patch.restore-speed (28 MHz in the hooks, the caller's speed back); patch.preserve-r (0xA8BE, 0xADE7 and others read R: give back what the left-out plots would have counted); patch.display-atomic-switch (all sprites change in one border). Rejected: patch.xor-overlay-keep-ula (nothing is drawn by XOR); patch.layer2-scenery-ring (the game keeps its own clean room); optimise.pattern-cache (at most 18 pieces a picture, made anew from memory).
- Design, a pass: the game runs as it is. (1) 0x85B4 starts with a jump to a stub. The return address on the stack tells a figure (0x9C7D, 0xA6E9, 0xB329, 0xB333, 0xB33D, 0xB347) from a piece of the room (all others: balustrade 0x9CC0, 0x9CDB, 0x9CF7, pillars 0xA659, 0xA65E, room 6 0xA67A to 0xA6B1, the speech box and new rooms 0x81E6). Pieces are drawn by the game as before. A figure is noted (0x9C73, x, line, height, width), its pattern made at once from the picture in memory, not drawn. (2) A piece drawn after a figure stands before it: the figure's dots that the piece covers (its mask 0 or its ink 1) are cleared from the figure's pattern. That is the whole depth: figure over figure is the sprite order, room over figure is a cut. (3) The hero in the lift: see below. (4) 0x9E4B: the list is closed; then the game copies the buffer. (5) The interrupt 0x86B7 changes the sprites.
- The hero in the lift (A1A9 set, one pass in seven): not plotted. 0x88AD puts his front picture (0xF6D8, OR, no mask) into the lift's picture (0x72A8, 32 rows of 3 bytes) on entry; 0x88CB draws it as the lift moves (strip from 0x7218, his rows 48 to 79, place 8 x E, B + 48 - (HL - 0x7218) / 3, only rows inside B to B + C - 1); when it stands, 0x997B draws him (0x8439) over the door (place 8 x C, 8 x B). Design: leave both ORs out (0x88AD and the CALL at 0x997B) and show him as a sprite with his own mask (the 64 bytes after the picture); dots under lines of the lift or door are cleared, so the bars stay in front.
- Default 1: met: every person, the motorbike, the bolt and the four things of room 13 are hardware sprites with 4-bit patterns: at most 12 figures (bolt pieces counted) and 18 pieces of 16 x 16 in one picture, 12 on a line, 16 new ones in a pass; the two halves of the pattern memory take turns
- Default 2: met: the rooms, panel, texts, lift, doors, objects and the speech box stay on the ULA
- Default 3: met: the game's own order by line, nearest last; pillars, statues, balustrade, lift bars and box in front by cutting
- Default 4: met: one fixed colour per person, see Figure colours
- Default 5: not covered: out of date; figures stay exactly as long as the original shows them (also in a pause, a pick-up and under the speech box), so there is no hide call for menus.
- Hide 0x8405: the original keeps its figures +1 frames (recording): a new room is copied over the old picture after a HALT (0x83F8) and a wait; the copy runs behind the beam, so the old picture is on show for one more frame. At 0x83F1 set the flag "sprites off at the second interrupt from now" (the HALT's own is the first). 90 room changes in the recording.
- Hide 0xAEF7: the original keeps its figures +0 frames (forced): the death effect makes the whole screen white on white at once. Sprites off at 0xAEF7. The same at 0xB403 (end, start page).
- See-through effect: no: the masks blank the body; solid stays, the original look is an NXC option
- Player colour: dark white
- Colours: the original gives figures no colour (room ink: black, red, cyan, blue): the coloured set is the default, `Dark figures black` the NXC option.
- New feature: figures no longer tear or flicker while they walk
- Player figure: frame 300, 125,94-136,121: record 0xA0EB, routine 0xA430, pictures 0xE9D8 to 0xEBD7 (sideways), 0xF4D8 (away), 0xF658 (to the front), the one the recorded keys move
- Figure outline: shape: 1 pixel, up / down / left / right, on every figure: the light people in their own colour round the drawing's black lines (without it hair and lines are lost in the four dark rooms, on ice, at the balustrade), the dark figures black (a coloured drawing needs an edge on the bright rooms). The margin is in every box and the outline is data: the option takes it away
- Mask used: the game's own less its rim of paper colour (dots of the mask without ink that touch a dot outside the mask, diagonals too); holes open as in the original
- Figure colours: by the routine that draws, not by the picture (hero and partner change places in memory): hero dark white, partner pink, high hair orange, short hair sky blue, strong man gold, long dress violet, hunched man green, motorbike red, bolt red, syringe sky blue, disc white, mushrooms red
- Attribute squares: none needed: rooms have one ink and one paper; objects lying about have their own two colours (0xF1 written at 0x83B4), which stay. A person who walks before the black stage opening of room 3 or an object no longer changes colour
- Items: pieces of the machine and keys lie in the picture of the room and stay on the ULA
- Paint names: RECOLOUR by figure (player, partner, high_hair, short_hair, strong_man, long_dress, hunched_man, motorbike, bolt, syringe, disc, mushroom): NAME its colour, NAME.line, NAME.inside, NAME.outline (a clear mask takes it away), NAME.4 to NAME.15 (12 free entries of 16); by picture, any dot: picture.CHECK.WxH.ROW.BYTE (check = the hook's own sum of the ink bytes, so a picture keeps its paint when the game moves it; a turned picture has its own). Room for all 71 known pictures. scenery_map: the ULA rooms
- NXC options: `No figure outlines`; `Dark figures black` (black lines, dark white inside and round them). Not built: brown hair for the hero, steady pace
- Clean scenery: possible: 0xD000 is the clean room, on every pass; with the figures left out the buffer is clean too
- Smooth redesign: no scrolling: rooms change as whole pictures. "Steady pace" could even the step (plots take 14,000 to 108,000 T).
- Reads its own picture: no: proved: with every figure taken out of the buffer on all 11208 passes the recording runs on alike for 47,609 frames (all other memory compared at 336 points; at four of them one dead byte below the stack differs, 0xB9FA). Collision: boxes (0xAEC4, 0xB020)
- Random numbers: 0xA8BE LD A,R chooses the side the motorbike comes from; 0xADE7 and 0xB09C LD A,R make only border noise (box, pick-up); 0x908C LD A,R makes the wait of the start page's lightning; 0xA89C counts on from its own seed 0xA8B3 (torches, people's rooms at a new game). A plot counts R by a fixed number for each width, height and dot place (rcount.py, 38 cases, every one a single value; 2 less when the figure crosses line 64 or 128), so give R that number and the recording can be followed.
- Rewritten by the game in its drawing code: operands only: 0x81F7, 0x8446, 0x847E, 0x943B (which page: screen, buffer or clean room), 0x83F3, 0x8409, 0x9444, 0x902E, 0x88AE, 0x88B1, 0x88B6, 0x9C73 (the figure's routine), 0x9C76 (nothing to plot), 0x9E5B (one object's colour), 0xA6EB, 0xA71E, 0x8700, and the interrupt's jump 0x8182. The hook sites 0x85B4, 0x88AD, 0x997B, 0x9E4B, 0x86B7, 0x83F1, 0x9E15, 0xAEF7 and 0xB403 are never written.
- Beam: the copy lasts 102,518 to 116,208 T with memory waits, about a frame and a half, and starts anywhere in the frame, so the original shows a mixture of old and new lines on nearly every pass. The sprites change as a whole in one border. At 0x9E4B read the raster line: if the copy starts before about 38,000 T after the interrupt (line 103 of the picture) the sprites change at the first interrupt after it, else at the second. 313 passes with memory waits, 40,064 lines: 26,411 lines change in the same frame as the original, 4436 one frame before, 9217 one frame after, none by two. Since the room behind is still and the copy no longer carries figures, nobody sees the copy.
- Blitter evaluation: CPU: patterns are made dot by dot from two bit planes, no copy to hand over: 101 bytes a frame on average, 428 a pass, at most 2,304 (18 pieces) in one pass; attributes 5 bytes a sprite: blocks of 128 below the crossover
- Pace plan: a pass has no clock but its own work, so the hook pays back what it saves, at the plot itself. Time of a plot with memory waits, h lines, w bytes, s = x and 7: 464 + h (211.4 + 107.8 w + 94.9 s + 68.0 w s) (+ 3.8 h when s is not 0), within 45 T; the hook must wait out the rest. The sum is wrong by 133 T a pass at most; pace 1.0000 (minimum 0.96). The plots are 17 percent of a pass in the median and 51 percent at most (251,736 T), so there is plenty of time: the smallest plot of a person is 14,128 T, making its four pieces needs about 2500 T at 28 MHz. The left-out ORs of the lift are paid the same way (constant).
- Interrupts: IM 2, I = 0x80, vector 0x8181 (JP, operand 0x8182): 0x97BD in the start, 0x86B7 in play, 0x8368 (EI, RET) on pages, 0xAFFF in the death effect. The handler 0x86B7 pages bank 1 for the music and puts 0x10 back: write the sprites before that, at its first instruction, 7FFD untouched. Interrupts are on during the plots: the list must be closed (flag last) before the handler may use it.
- Stack: 0xB9FE; the plotter gives BC, DE, HL back as they came (the callers go on with them) and leaves IX = BC, IYh = D, IYl = E + 1; it uses AF, AF' and the other register set. The stub should leave the same.
- Hook memory: 0x8101-0x8178 (120 bytes, bank 2, after the interrupt table) and 0x66D1-0x67C7 (247 bytes, bank 5): not used and not written over all 47,609 frames. Lists, tables and patterns in Next pages at slot 0 or 1 while a stub runs (the ROM must be back for text, font 0x3C00; the lift picture and rooms' pieces are at 0x5E00 to 0x7FFF).
- Free over the whole recording: 0x8101-0x8178, 0x66D1-0x67C7 (banks 4 and 6 are empty too).
- Next pages: 24 hook code, lists and planes (slot 1); 25 to 29 tables, outline flags and painted pictures (slot 0, only while a hook maps them)
- Draws 0x8643: figures and pieces of the room, sprite for the figures, stays for the pieces.
- Draws 0x8457: lift, doors, things of a room, the hero in the standing lift; stays, the hero sprite.
- Draws 0x892F-0x8939: the lift as it moves, stays.
- Draws 0x9805: the clean room to the buffer, stays.
- Draws 0x9E54-0x9E68: the buffer to the screen and one object's colour, stays.
- Draws 0x8405-0x8411: a new room and its colours, stays.
- Draws 0x8208, 0x848B, 0x8761: cells of rooms, objects, clock digits, the thermometer, stays.
- Draws 0x83B4-0x83B6, 0x86F4, 0xB169-0xB16C, 0xB512: colours of objects, of the flashing pole in rooms 5 and 7, of the found pieces on the panel, stays.
- Draws 0x829E-0x82A2, 0x868C, 0x85A0, 0x8817, 0x9D90, 0xB650: buffer only: empty the buffer, room 3's dark opening, room 12 turned round, the lift's rope, an object taken, boxes of room 6; stays.
- Draws 0x9467: texts, stays.
- Draws 0xAEA5: the buffer with the speech box to the screen, stays.
- Draws 0x9059-0x907C, 0x90AC-0x911B: start page and its colours, stays.
- Draws 0xAF25-0xAF6D, 0xAF9E-0xAFAC, 0xAFD9-0xAFDB: the death effect and its text page, erases.
- Draws 0xF867-0xF9CE, 0xFAD1-0xFBD3: end and credits pages in bank 3, stays.
- Event first start: start page, B or J for the hero, then keys, room 0; figures from the first copy at 0x9E4B on.
- Event menu: 0x9032: picture page with lightning; no figure.
- Event room change: 0x878C, 90 in the recording and 281 forced: see Hide 0x8405. In rare cases it happens in the middle of the plots (one in the recording, frame 34024): begin a new list there, the figures plotted after it belong to the new room.
- Event lost life: the game has one life: too many meetings with the motorbike (0xAD88, counted at 0xA9C9), the bolt (0xA745), a meeting with the long dress in rooms 9 and 12 (0xACB3) and the flag 0x9893 set at 0x9AFA lead to 0xAEF7. Other meetings take the clothes (0x81CC) and may open the speech box.
- Event game over: 0xAEF7, forced 15 times; sprites off at once.
- Event second game: 0x9125, forced 23 times, with either hero.
- Event pause: P (0x9E76): the game waits, the picture and the figures stay.
- Event box: the speech box 0xADD7 (one in the recording, 87 forced): drawn into the buffer over the figures through the same plotter (0x81E6) and copied four times at 0xAEA5 with four texts, without a new pass. Clear the figures' dots under the box from the patterns and change the sprites at the interrupt after 0xAEA5's start as at 0x9E4B.
- Event pick-up: 0xB08B (noise, picture stands) then 0xB0AC: object taken, the pass starts anew at 0x97FC, or goes on at 0xB0D5 with a fresh clean room.
- Event level end: none.
- Event ending: 0x9E15: a line of text straight on the screen, lines 48 to 55, over the figures, for 105 frames: clear lines 48 to 55 of the patterns there; then 0xB403.
- Replay proof: 11209 pictures, 15216 figures, 0 unexplained dots (47609 frames, the whole recording to the ending; buffer, screen and the build's view (6482 room pieces in front); 11297 play frames on show compared too); changes C 11205 (every one the game's own copy of the buffer), 313 of them with memory waits: early E 0, late L 0 by two frames or more of 40064 lines (a new picture stands one frame before the original's lines on 4436 lines, one after on 9217); scenes forced: 51171 pictures, 165455 plots, 0 unexplained (108 random plays from 23 places of the recording and the start page, in all 14 rooms: 15 deaths, 258 pictures of the speech box, 23 new games, 11 times the heroes changed over, pause); all figures taken out of the whole recording change nothing else
- Not reached: the hero in the lift without clothes and in forced play (20 rides in the recording only); read in the code.
- Not understood: none.
- Design asks: effects, outlines, colour none
- Controls: B or J chooses the hero; keyboard M right, N left, A up, Z down, SPACE act, P pause; joystick choice of the start page: kept.
- Pace start: 60-68:B; 140-148:ENTER
- Pace keys: M, N
- Pace pass: 0x9E4B
- Approved by standing answers, 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Runs fast: 2026-12-26, ratio 1.0503 (emulator) is above 1.02: the game runs faster than the original (the overall timing rule); hold it to the original's time with a pace window round the code that got faster
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; g not judged: items the notes keep on the ULA ("the rooms, panel, texts, lift, doors, objects and the speech box stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 1.05 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look; B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1, B2)
- Player's colour (whole recording): the hero takes the room's ink (black on yellow, magenta, green; red on white; red, blue or yellow on black; cyan on blue): no colour of his own, so dark white with his black lines. With the outline he reads well in all 14 rooms.
- Site changes against the design: the 257-byte interrupt table points to 0x6767 (all handlers covered, 0x86B7 unchanged); 0x83F5 in place of 0x83F1 (its operand is rewritten); one OR (HL) at 0x88B8 is a NOP in place of leaving 0x88AD out.
- Entries of a figure: 1 the drawing's lines, 2 inside, 3 outline, 4 to 15 free. The 1-pixel margin costs no sprite: every picture has it but one half-made one (0xE140 at frame 39203); the 8 x 8 bolt is put one dot into its 16 x 16 sprite.
- Paint proof: a made-up file (several colours, green outline, one removed, dot-by-dot painting) on the finished build: all cases and 2,300 frames pass, same pace.
- Speed in the emulator, same state, same keys, busiest place of seven of the 14 rooms: 0.995 to 1.003, the game's state equal at every pass. The speech box takes 127 frames in the original too. Speed test, build e79d5de7: 1.02, worst third 0.98 (flagged, below 1.00).

- Look moment 1: same room (hall), scenery, panel the same, clock 98; hero left of the pillar, solid dark white, black lines, outline; nothing left behind.
- Look moment 2: same room, clock 97; as moment 1.
- Look moment 3: same room, clock 97; as moment 1.
- Look moment 4: same room, clock 96; as moment 1.

- hookdiff leftover 0x9E4B (frame 266): not real; the statue pixels show in the original 2 to 6 frames later (slow copy lags the sprite). Toolkit: use a window.

## Lessons
- [local: one plotter draws every figure here, so its R count is a table] worked: when a plotter's R count depends only on width, height and dot place, a table of single values lets a build follow the recording with its figures left out
- [local: this game's copy to the screen waits for nothing] worked: for a copy that waits for nothing, choose the first or second interrupt after its start by the raster line; compare per line with the original, not per picture
- [local: figures and room pieces share one plotter here] worked: pieces of a room drawn after a figure by the same plotter need no sprites; clear the covered dots from the figure's pattern and the room keeps its own colours
- [local: the hero in the lift has a drawer of his own here] failed: the first proof was 0 unexplained while the hero in the lift was still part of the scenery, because he is drawn into the lift's picture by another routine; look at twenty pictures in the build's colours, the replay cannot find a figure that was never named.
- [kb lesson.whole-recording-checks-before-hooks] failed: a start-up tail "never read" had been surveyed over 15,001 of 47,610 frames; it was the data of a room entered later. Take such a place only from a scan of the whole recording, or use a buffer that is always filled first
- [kb lesson.paint-by-picture-check] worked: find a picture's paint by a sum of its own bytes at the plot, not by its address
- [local: this engine keeps lines, inside and outline as two bit planes] worked: a piece of the room clears both planes, one table turns them into pattern bytes, and painting stays data
- [local: objects and people of this game are placed by chance] failed: two builds placed their objects differently and one stood in a speech box for 54 s; start both from one state of the recording and compare the game's state at every pass

## Friction
- reuse: [none: not recorded]
- retries: [none: not recorded]
- environment: [none: not recorded]
- hand-rolled: [none: not recorded]
- scratch: [none: not recorded]

## Technique use
- patch.restore-speed: helped
- patch.preserve-r: helped
- patch.display-atomic-switch: helped

## Lesson use
- [none: not recorded]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: figures as sprites from the one plotter, room pieces and lift bars in front by cutting, sprites changed in one border during the game's copy).
- 2026-12-26 stage B1 (hooks, engine, painting as data, both builds boot).
- 2026-12-26 stage B2 (verifier passed, 11 of 11 broken builds caught; beta).
