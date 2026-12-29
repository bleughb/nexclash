# Turbo the Tortoise (128K, side-view platform game)

Techniques: `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B2 (build and verifier). Next: a board test; B3 (whole recording, the file to process) is optional.

## Snapshot and start (0b)
File to process: 128K, PC 0x7554, IM 1, DI, I = 0xBE; it is saved before the game code is in place (0x7554 is the loader stage). The recording's start state: PC 0xEDED, IM 2 (I=0xEE, handler 0xEDED, EI / RETI), SP 0xEDEA, 7FFD 0x10, border 0. Run on for a while, the file holds the same code as the recording. Simulated boot: not run (128K).
- Recording proof: 228/274 chunks of Turbo the Tortoise (1992)(Hi-Tec)(128K).z80 in the recording's start RAM (83%; needs 118): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Gameplay reached: yes, the person's recording plays (preview.png: tortoise, enemies, pickups, a large frog, scrolling levels in two colour schemes).
Moving figures: yes (tortoise, enemies, pickups, seen in preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Clash NONE: 0.2% of 15001 frames. First 15000 of 82657 recording frames surveyed.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: screen copier 0xCE43 (block copy, 98% of the pixel bytes, one call site, called from the top level and 0xD14F); the figures are composed in the buffer it reads, no screen writer draws them.
- observed: 0xE5E0 / 0xE5E6 / 0xE5F4 (plain writes through the stack pointer) draw at x 40-207, y 24-47: the panel. 0xE68C draws whole screens; 0xE6CD copies attributes.
- observed: interrupts mostly off (4992 accepted in 15001 frames); the game times itself; 46 self-modified bytes (0x8254-0x825C written by 0x4028, code in screen memory among them); 7FFD pages banks 0 and 1 at 0xC000, screen bank 5 only.
- observed: keys the recording presses (first 6000 frames): P, O, Q, A, SPACE, and 1 once; no Kempston read as pressed. P first at frame 234, after 1 (frame 64) and SPACE (frame 118).
- observed: dry run (simulator, recording's start state) passes: `60-70:1; 115-125:SPACE; 200-210:SPACE`, held P, 0xCE43 500 passes, first at frame 237.
- observed: the earlier machine play of the file alone saw another copier address (0xF041); not reconciled, do not use it.
- inferred: P right, O left, Q jump or up, A down (from how often each is pressed; not tested one by one).
- observed at A1: the figures are plotted into the buffer 0xF000 by six routines (0xE312, 0xE367, 0xE1E6, 0xE26C, 0xE3CE, 0xE415) from the records at 0xAE00; the recording plays all six levels to the ending.

## Patch plan (STANDARD 4-5)
- First questions: clash: none in the strict sense: every figure is black lines on the paper colour of the scenery (cyan, yellow, white, green), so hero, enemies, lifts, boxes and scenery all share one colour; telling them apart is the gain. BASIC: no. Edition: Hi-Tec 1992, 128K (228 of 274 pieces of the file in the recording's start). In play: yes, all six levels to the ending.
- Nearest finished game: batman_the_movie (same way of drawing: buffer 0xF000-0xFFFF in bank 0 in 8 bands of 16 lines, pairs of mask and ink with every second line backwards, stack copier); turrican_2 for one picture change an update at a copier after the HALT. Different here: the buffer is drawn anew from the map on every pass, so nothing has to be put back.
- Structure (read in code, proved by the replay): a pass is 0xCCB6 to 0xCD21: score, records moved (0xD6FA lifts, 0xD14F hero, 0xD8D8 enemies, 0xD6A1 thrown shells), scroll (0xD0E4), music, then 0xCF43 draws the clean view from the tile map into the buffer 0xF000-0xFFFF (32 bytes x 128 lines; line y at 0xF000 + 256 x (y & 15) + 32 x (y >> 4)), then the figures (0xCCE5 to 0xCCFC), music, and 0xCE43 waits for the interrupt (EI, HALT, DI) and copies columns 3 to 28 to the screen, lines 64 to 191. One pass is three frames, seldom two.
- The figure table: 16 records of 32 bytes from 0xAE00: 13 enemies and things (0xAE00-0xAF9F), two thrown shells (0xAFA0, 0xAFC0), the hero (0xAFE0), drawn in this order, so the hero is in front. Before them, when 0xED39 is not 0, the record that 0xED3A points to is drawn once by itself (0xCCEB, a boss that rises or sinks behind the others: 7996 passes in the recording) and, if its bit 3 of +0 is set or bit 4 of +0x12 is clear, again in its turn. +0 flags: 0 in use, 1 fixed picture (+10 is its address), 2 walks (+9 is the step), 3 may stand at every 4th dot, 4 turned round, 5 out of view (written by the drawer, read by the collision test: keep it), 6 hidden, 7 no collision. +1 plotter (word at 0xED00 + it, + 8 when turned), +2/+3 x in the level, +5 line, +6 height, +10/+11 picture or list of pictures.
- Place: x = record x less the scroll 0xED2B (0 to 255, else not drawn), line = +5 with bit 0 cleared (128 and up: cut at the top), screen = 64 + line. Wide figures (+0x12 bit 4 set, +0 bit 3 clear) may also stand at x -24 to -1: then the byte place is x + 256 and the line is 16 less. Picture word: list + ((x & 4) XOR (4 if turned)) / 2 for figures that stand still, + (step & 12) / 2 for walkers: the two or four pictures of a list are the same art drawn at dot 0 and dot 4.
- Picture data: pairs mask, ink; two lines at a time, the second line runs backwards; turned pictures use the table of turned bytes at 0xAD00. Height is cut to an even number and at the bottom of the buffer. design.py holds all of this as a program (function record and function plot).
- Routine 0xE312: figure plotter. Evidence: 0xE335 LD (DE),A
- Routine 0xE367: figure plotter. Evidence: 0xE390 LD (DE),A
- Routine 0xE1E6: figure plotter. Evidence: 0xE216 LD (DE),A
- Routine 0xE26C: figure plotter. Evidence: 0xE2A4 LD (DE),A
- Routine 0xE3CE: figure plotter. Evidence: 0xE3EF LD (DE),A
- Routine 0xE415: figure plotter. Evidence: 0xE43B LD (DE),A
- Routine 0xCF43: back buffer writer. Evidence: 0xCF74 LD (HL),E
- Routine 0xCE43: screen copier. Evidence: 0xCE5A PUSH BC
- Routine 0xE590: character printer. Evidence: 0xE5A7 LD (HL),A
- Routine 0xE601: character printer. Evidence: 0xE60A LD (HL),C
- Routine 0xE68C: erase. Evidence: 0xE6A4 LD (HL),A
- Routine 0xE6CD: attribute writer. Evidence: 0xE6D6 LD (HL),A
- Routine 0xE6EA: other. Evidence: 0xE6F4 LDIR
- Chosen: patch.restore-speed (28 MHz in the hooks, the caller's speed back); patch.display-atomic-switch (sprites change right after the HALT, before the copier starts). Rejected: patch.preserve-r (nothing that runs reads R); patch.xor-overlay-keep-ula (nothing is drawn by XOR); patch.layer2-scenery-ring (the game draws its own clean view on every pass); optimise.pattern-cache (24 pieces at most, sent anew when they change).
- Design, a pass: the game runs as it is, tests and flags included. The figure drawer reaches all six plotters through one CALL at 0xE1E1, whose address it writes itself (0xE166); that store now goes to a free word (0xACFE) and the CALL is a jump to the hook e_fig: it finds the picture in a table by its address, notes x, line, height, picture and plotter, adds the time of the plot to a sum and goes on at 0xE1E4: the buffer stays clean. A picture the table does not know is plotted by the game as before. At 0xCD05 (CALL 0xCE43) e_copy makes the sprite list in the game's order, sends the patterns into the half of the pattern memory that is not on show, waits out the rest of the sum and goes to 0xCE43. At 0xCE46 (LD HL,0x4811, first instruction after EI, HALT, DI) e_show writes the sprite attributes and goes on. No hook sits on EI, HALT or DI.
- Default 1: met: every figure, lift, box and thing is a hardware sprite with 4-bit patterns: at most 13 records and 30 pieces of 16 x 16 in one picture, 11 pieces for a boss, 11.8 pieces on average, room for a 1-dot margin on every side included (without it 24, 9 and 9.8); the two halves of the pattern memory (64 each) take turns
- Default 2: met: the scrolling scenery, panel, texts and the panel picture stay on the ULA
- Default 3: met: the original's order: the record behind all, 0xAE00 up, hero last and in front
- Default 4: met: one fixed colour per kind, see Figure colours
- Default 5: not covered: figures stay on show exactly as long as the original shows them (under a pause and at a level's end too); menu and text pages have no figures, so no hide call was added
- Look moment 1: same room as the original; the tortoise is solid dark white with its black lines and a 1-dot outline, in front of the block at its right as before; the apple red and whole; nothing left behind
- Look moment 2: same room, the tortoise standing still: solid, the lines readable on the yellow, the apple red; the outline under its feet lies on 1 line of dots of the ledge; nothing left behind
- Look moment 3: same room, same picture as moment 2: every figure whole and solid, colours clear, scenery and panel as the original, nothing left behind
- Look moment 4: same room, same picture again (the hero does not move in these moments, so they show no motion and no overlap of two figures)
- Hide 0xE68C: the original keeps its figures +0 frames (recording): the wipe clears even lines from the top and odd lines from the bottom, one of each a step, about 33 frames, over the last picture in white on black (colour 0x47). A sprite window cannot follow that. So when figures are on show e_wipe has the game's own plotters draw the last table into the buffer and its copier put that on the screen, takes the sprites off and lets the game wipe its own picture. The wipe's first wait (0xE698, about 23,000 T) is shortened by the time used. IX, IY and the second set are given back: the door's code goes on with them.
- See-through effect: no: the masks blank the body; solid stays, the original look is an NXC option
- Player colour: dark white
- Player figure: frame 3801, 120,86-140,109: record 0xAFE0, pictures from 0xB575 to 0xBC34, the one the recorded keys move
- Figure outline: shape: 1 pixel in each kind's own body colour, on by default: without it the hero's black line runs into black scenery (seen in front of a block in the first level; pictures of five levels looked at). The game's mask adds a rim of paper colour, one dot wide, outside that line: the rim is left out (dots of the mask without ink that touch a dot outside the mask, diagonals too), or it would show as a coloured edge. The outline lies outside that line (up / down / left / right), in the room every sprite has for it; the menu option "No figure outlines" or a paint file makes its dots see-through
- Mask used: the game's own less the rim, holes open as in the original
- Figure colours: by type, only colours the original shows: hero dark white; points white; sparkle and star burst yellow; objects red; gift boxes bright yellow; flag red. By level pair (0xED1C) and picture address: pair 1: caveman dark yellow, tortoise foe magenta, lava beast red, winged flyer magenta, egg dark yellow, frog boss green, fur beast magenta, its shots red, small bird red, ice mole dark cyan, snowman and icicle and snowball cyan, squirrel magenta, lifts and stones dark white. Pair 2: sphinx red, digger cyan, cobra dark cyan, spike and dagger and beetle and spider red, crates and barrel and rat dark yellow, flask and bat magenta, witch dark cyan, ghost cyan, skull white, candle red, big bird boss magenta, knight boss dark cyan. Pair 3: robot magenta, drone red, bolt yellow, post and lift dark white, drip and splash green, dog dark yellow, wheel dark cyan, bird magenta, punk magenta, policeman dark cyan, balloon magenta, hammer boss dark cyan, last boss dark yellow with red shots. The table is "pictures" in the profile, checked against a sheet of all 223 pictures: five entries of the design were wrong (0x978F and 0x9327, 0x97EF, 0x978D of pairs 1, 2, 2, 3 had a neighbour's kind; 0xAA4B is a squirrel).
- Attribute squares: none needed: the scenery's colours are two flat bands (8 character rows each, set once a level at 0xCCA2)
- Items: boxes, objects, flag, points are records like the enemies: sprites, solid inside their own line
- Painting: kinds are the names in COLOUR of the engine. 16 colour sets by name (SETS of the engine; kinds of one set share it); in each: entry 1 the line, 2 the body, 3 the outline, 4 to 15 free: 12 a set, 192 in all, for paint files; entry 3 holds the outline, in the body's colour. No hook writes a palette entry at run time. A paint file sets body, line and outline of a kind (kind:NAME) and any dot of any picture; recolour() changes only the patterns, the palette and the colour set byte in a finished .nex, nothing is assembled. scenery_map: tile map 0x5B00, 256 x 8 tiles, level pair 0xED1C, part 0xED1B
- NXC options: built: No figure outlines (outlines on as delivered; pattern data only, same code and speed). Possible: hero dark white, green, orange or the scenery's own colour; rim of the original; original look; no slowdown (leave out the paid time: about one busy pass in eight takes two frames for three)
- Clean scenery: possible: the buffer after 0xCF43 and before the first plot is the clean view, on every pass
- Smooth redesign: yes, a good one: sideways only, in steps of 4 dots, a new view every three frames (about 17 a second). Level drawer 0xCF43 (16 x 16 tiles, 14 x 8 on show; art shifted by 4 dots in the second set 0x6300), map 0x5B00 one byte a tile (low five bits and the top three make the address), 256 x 8. Writers of the play area: the buffer copier only, and the wipe. A strip of far scenery moves by rewriting tiles (0xD114 from 0xB060, table 0x7BD3), so it would need a second layer or the same tile writes. All three steps look possible; nothing built.
- Reads its own picture: no: proved: with every figure taken out of the buffer on all passes the recording runs on alike for 82,657 frames (all other memory compared at 430 points)
- Random numbers: none that runs. 0xEC25 LD A,R and 0xEC3B LD A,R stand in the beeper effects for a machine without the sound chip (0xEBEA on), which never run on a 128K (0xED25 is set).
- Rewritten by the game in its drawing code: 0xE1E2 (which plotter, for each figure), 0xE269 and 0xE30F (SP), 0xE607 and 0xE622 (place and SP of the panel's digits), 0xE598, 0xE59D, 0xE5A9, 0xE5BA, 0xE5BF, 0xE5CE (font, place and colours of the text printer), 0xE700 (panel picture or its colours), 0xDF54 (which bit of the tile kind is tested), 0xE84E, 0xE895 (memory bank of the next level), and once a level 0xCF5E, 0xD116, 0xD363, 0xDAEE, 0xDCB3, 0xDE83, 0xDF38, 0xE7A9. The hook sites 0xE166, 0xCD05, 0xCE46, 0xE68C are never written; 0xE1E1 is the CALL whose address the patched 0xE166 no longer writes.
- Beam: the copier starts at the HALT and stays 4637 T or more ahead of the beam on every line (339 passes with memory waits), it ends at 53,153 T; so the whole new picture is on show in that frame. The sprites change at 0xCE46, before line 0. The hook there may take at most about 4000 T; it needs about 400 at 28 MHz (24 sprites x 5 bytes), because the patterns go up before the HALT.
- Blitter evaluation: candidate: the pattern uploads. CPU (OTIR at 28 MHz) today: 1,257 bytes a pass of three frames on average, 3,584 at most, in blocks of 128 (about 340 T of 3.5 MHz time a block); with zxnDMA about a sixth of that. Gain: only the one pass in 25 whose uploads take longer than the plots they stand for (10 lines at most). Not built: pace is 1.00 without it. The game's own copier stays: it is ahead of the beam as it is.
- Pace plan: the game has no clock but the HALT, so the hook pays back what it saves. Time of a plot with memory waits, v = pairs of lines really drawn: 0xE3CE 167.5 v + 162; 0xE312 238.6 v + 181; 0xE1E6 455.5 v + 203; 0xE415 233.5 v + 149; 0xE367 325.6 v + 216; 0xE26C 628.3 v + 211; 153 when nothing is left to draw. The sum is wrong by 151 T at most; with it 339 of 339 passes take the frames of the original, pace 1.0000 (minimum 0.96). At most 25,549 T a pass. Without paying back 44 of 339 passes would lose a frame.
- Interrupts: IM 2, I = 0xEE, handler 0xEDED is EI, RETI. Interrupts are off but for the HALTs and three waits (0xCB3A, 0xCE0B, 0xE73F). Music runs inside the pass (0xEA30, called three times), so nothing in the hooks can be interrupted. 7FFD stays 0x10 in play.
- Stack: 0xEDEA down to 0xEDDD, 14 bytes only, a level's hero data lies right below (0xEDD4): the hooks must set their own stack. The plotters leave with SP = 0xEDE6 and RET to 0xE1E4; 0xE1E6 and 0xE26C are entered with the same depth.
- Hook memory: stubs in a copy of the ROM at 0x2800, code, notes, picture table and variables in one Next page at slot 0, patterns and palette in ten pages (banks 13 to 17) at slot 1 while a hook runs, own stack in the state page; start-up tail in 0xAC7B-0xACFD, plotter address in 0xACFE (0xAC7B-0xACFF: not used and not written over all 82,657 frames). The ROM is back for text (font 0x3C00).
- Free over the whole recording: 0xAC7B-0xACFF, 0xEC4A-0xECFF, 0xEF01-0xEFFF.
- Next pages: state 1, ROM copy 2, sprite patterns 10 (634 pieces of 128 bytes with the margin; 538 without; turned ones by the sprite's mirror bit).
- Draws 0xCE5A-0xCF09: the buffer to the screen, stays.
- Draws 0xCF74-0xD0DF: scenery into the buffer, stays.
- Draws 0xE216-0xE2FC: figures 48 dots wide, sprite.
- Draws 0xE335-0xE353, 0xE390-0xE3B8: figures 24 dots wide, sprite.
- Draws 0xE3EF-0xE401, 0xE43B-0xE453: figures 16 dots wide, sprite.
- Draws 0xE16D: a flag of a record, no drawing; the fact page saw it hit the screen in a wild run only, stays.
- Draws 0xE5A7-0xE5CF: texts and their colours, stays.
- Draws 0xE60A-0xE61B: digits of the panel, stays.
- Draws 0xE6A4-0xE6A5: the wipe, erases (see Hide).
- Draws 0xE6D6-0xE6DC: colours of the whole screen or a band, stays.
- Draws 0xE6F4-0xE711: picture of the panel and its colours, stays.
- Draws 0xE7F7-0xE7FA: far scenery shifted at a level's start, buffer only, stays.
- Event first start: menu, text of the level, panel; figures from the first copy on.
- Event menu: 0xCAF2 text pages; no figure.
- Event room change: a door (0xD5E8 on): the hero sinks into the door, wipe, new part of the level; eight times in the recording.
- Event lost life: 0xDC7C then 0xD1B0: the hero's record rises with picture 0xB549's list for 32 passes, then the new life flashes (bit 6 of +0 every second pass); no wipe. In the recording once, forced 131 times.
- Event game over: 0xCDDC: wipe, text, count-down to go on (0xCE03) or back to the menu. Forced 38 times.
- Event second game: 0xCAD0. Forced four times.
- Event pause: F (0xCD08): the game waits in 0xE72E, picture and figures stay. Forced 108 times.
- Event box: none in play.
- Event pick-up: 0xDB81: the record becomes the points picture 0xBC35 and rises; 208 in the recording.
- Event level end: 0xCD24: 32 passes after the boss's object is taken, wipe with the figures, text pages; six in the recording.
- Event ending: 0xCDC7: wipe of a text page, last text; no figure.
- Replay proof: 26685 pictures, 105049 figures, 0 unexplained dots (82657 frames, all six levels to the ending; buffer and screen both compared; 53062 play frames on show compared too; 14 wipes over a play picture, 462 frames, only the line being cleared differs); changes C 26685 (every one a copy of the buffer right after a HALT), 339 of them with memory waits: early E 0, late L 0 of 43392 lines, the copier stays at least 4637 T ahead of the beam (planned for the new pictures, nothing built); scenes forced: 82069 pictures, 311677 figures, 0 unexplained (74 random plays from 35 places in all levels: 131 lives lost, 38 games over, 37 times gone on, 4 new games, 108 pauses, doors, 4 level ends); all figures taken out of the whole recording change nothing else
- Register IYL is not compared in one case: a mirrored figure past the right edge (x + width over 32 columns) makes the original's plotter stop one pair early and leave 1 where the hook leaves 0 (3 of 26685 passes, frames 68524, 69331, 69334). Over the whole recording the first use of IY after a copy is always a load (0xDA3D, 0xDF79, 0xDFDB, 0xD75D, 0xEAB3, 0xE383), so nothing reads the leftover.
- Not reached: the script test 0xE0CB, a hero pushed off a lift by the ceiling (0xD563) and the cut at the top for turned 48-dot figures (0xE271): in neither the recording nor the forced play; read in the code, the same table and plotters serve them.
- Not understood: none.
- Player colour, reason: over the whole recording (25,981 pictures, 252,648 cells under him) his ink is always black and the paper is the level's own: yellow 37%, cyan 34%, white 16%, green 13%: he has no colour of his own; dark white stands out on all four, the snow included.
- Design asks: effects, outlines, colour none
- Controls: menu: 1 start, 2 keyboard (O P Q A SPACE), 3 Kempston (port 0x1F, 0xE46F), 4 Sinclair: kept.
- Pace start: 60-70:1; 115-125:SPACE; 200-210:SPACE
- Pace keys: P
- Pace pass: 0xCE43
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9989 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: a copy ahead of the beam] worked: a copier that starts at the HALT and stays ahead of the beam lets sprites change in the same border with nothing else to synchronise; measure the smallest lead with memory waits, it is the hook's budget
- [local: the numbers belong to this plotter only] worked: the time of a plot is a straight line in the lines drawn; six pairs of numbers pay the time back to within 151 T a pass
- [kb lesson.survey-misses-plotters: a digit printer named] failed: it named the panel's digit printer as OR plotters; the buffer plotters were not found
- [local: this game's own wipe between scenes, no other game seen] worked: a wipe that closes from both ends in alternate lines cannot be followed by a sprite window; paint the figures into the screen under the sprites first
- [local: fixed in the runner, which now counts every bank of a 128K file] failed: A0 dropped the person's recording because the proof counted only the 48K view; cost: a machine route with less coverage.

- [local: this game's drawer writes its own CALL, others do not] worked: six plotters behind one self-written CALL need one hook at the CALL and one redirected store, not six entry hooks
- [kb lesson.hook-register-state-at-resume: the game's own routine called in a hook] failed: the wipe hook ran the game's own copier and lost IX, IY and the second register set the door's code goes on with; only the replay of a door found it. A hook that calls the game's own routines saves every register they use.
- [local: became the picture table of the profile] worked: a sheet of every picture under its table name found five wrong kinds before any hook was written

## Friction
- reuse: [none: survey and runner only]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: throwaway scratch only, dropped]

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used

## Lesson use
- [none: no shared lesson read beyond the stage page's list]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage 0 repeated on the newer toolkit: the person's recording is kept (228/274 chunks; the differing code bytes are in place once the file runs); gameplay surveyed.
- 2026-12-24 stage A1 (design: figures as sprites changed right after the game's HALT, clean buffer from the game's own scenery drawer).
- 2026-12-26 stage B1, B2 (hooks, engine, verifier; colour by the measured cells, identity sheet, room for outlines, paint entries).
