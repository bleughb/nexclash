# Zorro (48K, U.S. Gold 1986 flip-screen platform adventure)

Techniques: `patch.display-atomic-switch`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B1 passed. B2 not started: the divergence check calls the box's bytes a fault (at most 64 can be declared, up to 204 differ); it waits for a larger declared buffer in the toolkit.

## Snapshot and start (0b)
48K; PC 0x0039, IM 1, DI, I = 0x3F, border 7, SP 0x6366 (recording's snapshot: a loader snapshot, BASIC running). Plain .nex: tail at 0x5B00; simulated boot OK.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: build from a state taken after the USR target (run the loader in the toolkit with the recording's keys); not done at A0.
Start keys (read from the recording's port reads, not run by hand): 3 at frame 103, ENTER at 239 and 258, then Kempston RIGHT / UP / LEFT in play.
- Recording proof: 116/146 chunks of Zorro (1986)(U.S. Gold).z80 in the recording's start RAM (79%; needs 64): proved, the recording holds the file to process
- Snapshot code: 0xEC02-0xEC03 is an instruction operand the game stores itself (LD (0xEC02),HL at 0xEBFE): runtime state, keep

## Suitability and coverage (stage 0)
Moving figures: yes (preview shows Zorro and several enemies). GATE: CHECK - 1 CALL site never reached in code that ran (the open call below). 2 screen writers/callers never ran.
- Open call 59808 -> 62162 (0xE9A0 -> 0xF2D2): none. role unknown (read the code), 378655 pixel / 0 attribute bytes; machine search: 808115 frames explored from 8 start(s); nearest code run: 11 bytes away at 59819 (0xE9AB); prompts answered: 3. Disposition: entry: the called routine is hooked, not the call: the hooks stand inside the called routine itself, behind its only way to the screen, so this caller is covered like 0xD1AA
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF2D2 walks an object list at 0x637E (IX, 13 entries, 10 bytes each: +0 x, +1 y, +4 type/frame below 55) and calls 0xF596: the figure plotter (71% of pixel bytes, 96 bytes a call); called from 0xD1CD, 0xD1F0, 0xDC8C, 0xDE1B, 0xDFEA and 0xE9A0 (never run).
- observed: 0xED18 is a shifted plotter (E below 24 selects the graphic), 0xF618 sets attributes for the same list (IX+1/+4, copies previous position to +2/+3, +5: erase/redraw by previous position).
- observed: pace frame-wait, IM 1, 8,691 interrupts in 16,619 frames; no R reads; self-modified operand at 0xEC02 only.
- settled at A1: the ink each record sets is its byte +9; figures are the 13 records and nothing else.
- settled at A1 (Patch plan): record 0 is the hero; 0xE9A0 is not needed (the same drawing pass); erasing is 0xF5A2 from each record's own store.

## Patch plan (STANDARD 4-5)
- First questions: clash: some: in most rooms every ink is black, so the figures recolour nothing, but hero and guards are the same black as the lines, windows and doors behind them and as each other; in the two cave rooms (22 % of the recording) their blue recolours yellow ladders and pillars. Telling hero, guard and wall apart is the gain. BASIC calls every pass, all drawing is code. In play: yes.
- Seen: the whole recording, 47,759 frames: all 15 rooms, up to the lady's tower and the end page. Random keys from 18 places, the hit hero and the last life forced.
- Structure (read at A1): BASIC line 140 to 160 calls 0xEBF8 for ever; a pass is 0xD1AA with interrupts off: moves, scenery, then 0xF2D2 brings the 13 records of 0x637E to the screen. It takes the records that changed, joins those that touch each other into one box, copies the box from the screen to 0xF848, puts back what lay under them (0xF5A2), draws them (0xF618) and copies the box to the screen (0xF4AA). No wait anywhere: 3 to 5 frames a pass, as long as the work takes.
- Record (10 bytes, 13 from 0x637E): +0 x, +1 y, +4 picture as wanted; +2, +3, +5 the same as shown now; y 0xC0 and over: not there; +6 state in 0xF2D2; +7/8 its store of what lies under it; +9 the ink it sets. Place: column (x / 2) - 32, half a cell more when x is odd; y is the screen line.
- Who is who: record 0 the hero, 1 his sword or what he carries, 2 the guard, 3 the guard's sword, 4 to 12 the room's things: barrels, ropes, crate, platforms, key, plant, bell, boot, cup, bull, lady, prisoners, money bag, ladder pieces.
- Pictures: list at 0xB736: 55 pictures, each with two places in the cell, picture and mask: hero 0 to 7, guard 8 to 11, swords 12 to 18, barrel 19, hit star 23, plant 26. People and plant have a mask with a ring; the others' mask is their own ink.
- Routine 0xF618: figure plotter. Evidence: 0xF696 LD (DE),A
- Routine 0xF5A2: erase. Evidence: 0xF5DF LD (DE),A
- Routine 0xF4AA: screen copier. Evidence: 0xF4CF LD (HL),A
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0xF696 LD (DE),A draws into the box at 0xF848, 0xF4CF LD (HL),A shows it; plot.call_target_redirectable true: the plotter has one caller, 0xF498, and is left running with an empty picture; screen.gameplay_reads_figure_pixels false: the trial below); patch.display-atomic-switch (hook.updates_visible_image true: 0xF4CF LD (HL),A; the sprites change right after the box they stood in is shown). Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink: 0xF692 AND C); patch.attribute-shadow (0xF6F0 LD (DE),A is simply left out, nobody reads the colours); optimise.pattern-cache (13 records own their patterns, 31 sprites at most); patch.pace-limiter; patch.preserve-r (no LD A,R in the game).
- Design, changed at B1 (the plan's version kept the figures out of the box store 0xF848, which made 1.8 KB of game memory differ in every pass): the box is shown BEFORE the figures are drawn into it. Hook 0 (0xF485, DD 21 F6, by JP, back to 0xF489): the box holds the bare scenery now: call the game's own copy (0xF4A6; its last JP at 0xF4EA becomes RET), keep the registers it leaves, go on with the drawing. The figures are then drawn into the box as ever and shown by nobody. 0xF6F0 12 (LD (DE),A) becomes 1A (LD A,(DE)): the cells keep their colours. From one and the same state a box leaves all game memory as the original's, but for the colour of cells two figures share. Over a game the box and its stores (0xF848-0xFFFF) differ, see Reads its own picture.
- Design, hook 1 (0xF4A3, 3A 40 CD, by JP, goes on to 0xF322 with the copy's registers): at 28 MHz set the sprites of all 13 records from +2, +3, +5 (not from +0, +1, +4: those are the next step). No pattern is sent while playing: all 110 pictures are 117 patterns.
- Design, hook 2 (0xEFA3, 1C 16 00, once a row of a new room, 22 times): does INC E, LD D,0, then the sprites' clip window starts at line E * 8 (NR 0x19); after the last row (E = 24) all sprites off, clip window back to line 16. The new room covers the old figures row by row in the original too.
- Design, hook 3 (0xD189, CD 00 F2): the three lines of the end page (rows 1 to 3) cover what stands there: cut the text's cells out of the sprites. In room 7 the four cells of the heart that a shown record covers get that record's ink (row 4, columns 6 to 9), as the original's figures leave them: the heart under the pair turns black at the ending.
- Design, hook 4 (new at B1: 0x0D6B in the ROM copy, CD AF 0D, BASIC's CLS): ENTER and SYMBOL SHIFT held together go back to BASIC line 40, whose CLS clears the page for the joystick question: all sprites off.
- Proved by drawing them: with the patch the screen holds the bare scenery; scenery plus these records is the original's screen, every pixel, in all 10,158 pictures of the recording, and every colour in 9,835; in the other 323 four empty cells of the cave (rows 4 and 6, columns 26 and 27) hold a left-over ink that shows only where a figure passes. Live with random keys: 9,177 of 9,177 in 13 rooms. A hit hero, his next life and the last life: 217 of 217.
- Which display lines: the passes run free of the beam: a box is shown at any line, in the original torn when the beam is inside it. The sprites are set in under 5 lines of time right after the box; at worst one figure is cut at one line for one frame.
- Pace: hook 1 takes 1,570 T a box (at most 2,517), once to four times in a pass of 240,000 to 330,000 T: 0.99. To get 1.00 let the copy at 0xF4CA run at 28 MHz and wait the rest out, less the hook's time.
- Sprite memory: 4-bit patterns: 122 of 128, all pictures from the start (19 of the 110 pictures are made by the game when it starts, by turning others round: the build makes them the same way); each picture's 16 x 16 grid begins where it takes the fewest new patterns. 6 are left for figures the end page's text cuts: the recording never has more than 5 there; a seventh piece would go off. At most 25 sprites on show.
- Hook memory: entries in the ROM copy's blank stretch (0x386E-0x3942), code, tables and variables in Next page 21, at slot 0 while a hook runs (interrupts are off in every pass), patterns in pages 40 and 41, at slot 2 while a text cuts a figure.
- Memory the build uses: in the game's own RAM only the start-up tail 0x5B00-0x5BFF: never run, read or written over the whole recording. BASIC and its ROM run all the time: the ROM copy must stay the 48K ROM but for its blank stretch. No variables in 0x2000-0x3FFF of the ROM copy.
- Reads its own picture: only to show it again: the box is copied from the screen (0xF452), so in the original a figure that is not being redrawn comes along in it, and in the build it does not. Both games side by side over the whole recording (47,759 frames, 25,212 stops): the same path; every game byte that differs is in the box and its stores, 0xF848-0xFFFF, at most 204 at a time, at 43 percent of the box stops: the difference never leaves them.
- Figure buffer: 0xF848-0xFB1F: drawn by 0xF43C-0xF46D, 0xF5A2-0xF5F0, 0xF618-0xF6A7; copied by 0xF4A6-0xF4EA, 0xF618-0xF6A7: the box is filled from the screen (0xF453), where the build has no figures; its figures are sprites
- Figure buffer: 0xFB22-0xFB69, 13 times 0x60 apart: drawn by 0xF618-0xF6A7; copied by 0xF5A2-0xF5F0: what lay under each record in the box, so without the other figures too
- Figure buffer: 0xFB6E-0xFB7F, 13 times 0x60 apart: drawn by 0xF5A2-0xF70F; copied by 0xF5A2-0xF70F: the cells' colours under each record; in the original the ink of another figure there, in the build the scenery's
- Bytes the build changes in the game: 0xF485-0xF487, 0xF4A3-0xF4A5, 0xF4EA, 0xF6F0, 0xEFA3-0xEFA5, 0xD189-0xD18B; in the ROM copy 0x0D6B-0x0D6D and its blank stretch.
- Start: the start file stands in BASIC at the joystick question (line 100): begin the build after USR 52624 (recording frame 700 is in play), or let BASIC ask as now.
- Nearest finished game: Bounder (sprites from the game's own records, right after its copy). Different here: no wait for the beam at all, and BASIC between the passes.
- Default 1: met: all 13 records are sprites, solid; one plotter, one caller.
- Default 2: met: rooms, water, palm, ladders, fixed things, panel, texts stay on the ULA.
- Default 3: met: record 0 in front, record 12 at the back, as the original draws them (from the last to the first).
- Default 4: met: one fixed colour a kind from a table: hero black, blue in the caves (see below), guard dark red (bright red is on no screen of the original; dark red is, in rooms 2, 6, 7 and 10), each sword as its owner; the room's things keep the ink the game gives their record (black in the house, yellow and magenta in the cave). No screen cell is read. Provisional.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0xEFA3: the original keeps its figures +6 frames (recording): the new room is drawn from the top, one row of cells in a quarter of a frame, over the old figures; the clip window follows row by row.
- Hide 0xF4A3: the original keeps its figures +0 frames (recording): a record whose +3 is 0xC0 or more was taken off by the box just shown.
- Hide 0xD189: the original keeps its figures +0 frames (recording): only the cells of the end page's two lines are cut, as the text is printed over them.
- Beam 0xF4A3: any line; see Which display lines.
- Cells that hide a figure: none in the rooms seen: black ink on black paper never lies under a figure, the caves' paper is black and the ink set there is bright blue.
- Figure colours: game: the room's things take the ink of record byte +9: 0xF6ED OR (IX+9): 0 in the house, 6 and 3 for platforms, bag and ladder pieces in the cave; the hero follows it too since 1.1; the guard's 0x41 (bright blue) in the cave is replaced by his fixed colour
- Attribute squares: none left
- See-through effect: no: mask and ink (0xF690 XOR 0xFF, 0xF692 AND C, 0xF695 OR (HL)); the default (solid) stands
- Player colour: game ink 0, bright 0: record byte +9 is 0 in the house: black; 0x41 in the caves (0xF6ED OR (IX+9)): bright blue there, as in the original (dark white in 1.0; owner 2026-12-26: "not every game should have a white character").
- Player colour, chosen from pictures of nine rooms: black in a 1-pixel ring of the light walls' dark white. On the light walls he is the original's; on yellow walls, windows, ladders and black doors the ring parts him from the lines. Bright white was tried: a halo. In the caves (black paper) he and his sword take palette 7, bright blue, no ring needed.
- Player figure: frame 2498, 53,144-71,164: record 0 at 0x637E (0xE8E2 writes it from his place); the box is the ink of his picture 2 at the record's place
- Figure outline: mask: people and plant bring a ring of paper: its pixels above, below, left and right of the ink stay, 1 pixel, the hero's dark white, the others' black; swords get a ring from their ink, the black things of the rooms a dark white one: not seen on the light walls, it keeps them visible over black walls and doors. The original shows some of them light there (the carried plant before a wall) and loses others itself (keys and tools before the black doors); with the edge all can be seen. Without it: things in the cave's colours and the black pictures whose ink never lies over black in the whole recording (`BARE`). NXC option `No figure outlines`, off
- Holes: the masks' own: between legs and arms open
- Game mask: hero_1b: picture 0xBBCA, mask 0xBC12, 24x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: hero_3: picture 0xB938, mask 0xB97D, 24x23, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: hero_4: picture 0xBD50, mask 0xBD80, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: hero_4b: picture 0xBDB2, mask 0xBDE2, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: hero_5: picture 0xBE14, mask 0xBE44, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: hero_5b: picture 0xBE76, mask 0xBEA6, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: guard_9: picture 0xC182, mask 0xC1B2, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: guard_9b: picture 0xC120, mask 0xC150, 16x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Game mask: guard_11: picture 0xC2A8, mask 0xC2F0, 24x24, rows, set: 0xF68A-0xF696 clears the box by the mask, then ORs the picture in
- Figure colours: by type: hero and guard fence with the same sword picture (12 to 18), each in his own colour: record 1 is the hero's sword, record 3 the guard's
- Figure mask: bull_head frame 0 5,6-6,6 body: an eye; the game gives this picture (29) no mask; the build paints eyes and nose in the wall's dark white, which is what the original shows there
- Figure mask: bull_head frame 0 9,6-10,6 body: the other eye, the same evidence
- Figure mask: bull_head frame 0 7,11-8,11 body: the nose, the same evidence
- Items: things to fetch are sprites
- Paint names from the start: RECOLOUR (hero, guard, sword, barrel, star, plant, thing), COLOURS, colour_identity, scenery_map (room lists at (0x7400 + 2 * room), tiles by 0xED18)
- Controls: BASIC asks: 1 keys, 2 Interface 2, 3 Kempston, 4 cursor; the game's own Kempston stays. ENTER and SYMBOL SHIFT held together at a pass's end (line 150) go back to the question.
- Rooms: 0 to 14 (0xCD04), all in the recording, 13 of them (not 0 and 7) with random keys too.
- Clean scenery: possible: stored cells put back in every pass: the screen holds the scenery alone
- Smooth redesign: none: one screen a room; figures move by half cells every 3 to 5 frames and could glide on the way (figures only)
- Blitter evaluation: CPU: a box writes 5 bytes a sprite (at most 22 sprites: 110 bytes), no pattern is sent while playing: below the crossover, nothing to hand to the blitter
- Draws 0xD195: colours of rows 2 and 3 for the end page, stays.
- Draws 0xD2B5: row 1 cleared for the high score, stays.
- Draws 0xD7C3-0xD7C7: a few cells of the room coloured once, stays.
- Draws 0xED62: tiles of a new room and scenery that moves, stays.
- Draws 0xEFBA: colours of a new room, stays.
- Draws 0xF28C: letters and digits, stays; on the end page they cut the figures.
- Draws 0xF4CF: box to the screen, stays, with scenery only.
- Draws 0xF606: colours under a record put back, erases; writes what is there.
- Draws 0xF6F0: ink of a figure's cells: sprite, writes nothing now.
- Rewritten in the drawing code: 0xEC02 (kept HL of BASIC) only. The list on the fact page (by 0x11EC) is the ROM clearing memory after a forced fall into BASIC.
- Event first start: first room, figures from the first pass on.
- Event menu: BASIC page, figures none.
- Event room change: 0xEF49: records emptied without erasing, the room drawn over them; figures go at 0xEFA3 row by row.
- Event lost life: a star (picture 23) in the hero's place for some 15 passes, then he drops in from above: all records, no other drawer (forced: 0xCD11 = 0xEE). Forced by random play from 16 places of the recording: hit by the rolling barrel in room 10 (three times), twice in room 13, by the guard's sword in rooms 0, 1, 2 and 5: every picture and every frame's end equal.
- Event game over: as lost life, then the end page over the still room and a tune (0xF712); the room's things stay (forced; the page is in the recording too).
- Event second game: 0xD183 and the first room, as the first start.
- Event pause: 0xF804: a text at the top (0xD152), figures stay; not reached (its key was never pressed).
- Event box: none.
- Event pick-up: the thing's record moves with him or its y goes to 0xC0.
- Event level end: none, one map of 15 rooms.
- Event ending: the hero climbs to the lady's window, then the end page; figures stay (recording, frame 47,700).
- Not understood: none. Not reached: the pause; the high score line in play.
- Biggest risk: small: hook 1 reads the shown half of the records, never the wanted half; the look of the hero's colour.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 100-106:3; 236-242:ENTER; 272-278:ENTER
- Pace keys: K:LEFT, K:RIGHT, K:UP, K:DOWN, K:FIRE
- Pace pass: 0xF2D2
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look moment 1: build aaf05804: same room, the hero falls beside the ladder; dark white with his black ring (black since 1.1); bull, barrels, lying man, horseshoe as in the original, their dark white edge not seen on the light wall.
- Look moment 2: build aaf05804: same place; hero with his sword before the black pillar: his body covers it, the ring parts him from the light wall; the bull's eyes light as in the original.
- Look moment 3: build aaf05804: same place; the guard steps out of the left doorway, dark red, plain before the black arch where the original loses him; the horseshoe is away in both.
- Look moment 4: build aaf05804: same place; guard gone in both, nothing left in the doorway; horseshoe back in both; no coloured cell anywhere.
- Speed revisit: 2026-12-23, pace 0.9938 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: frame 1479 (build frame 1484): the notes call a gap of bull_head body, the build leaves one of that size and place open (at (243, 160)); the outline of 1 of 8 figure(s), never read at any moment (first frame 579 (build frame 581) at (234, 162)); the outline of 3 black figure(s) beside outlined ones (first frame 579 (build frame 581) at (195, 172)): a black outline would look the same: look; d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 294, (55, 34): look there); h not judged: the gaps of 2 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 579 (build frame 581) at (19, 94)); 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Engine `zorro`: the box is shown one step earlier, sprites from the records' shown half in place of the copy.
- NXC options: `No figure outlines`, `Guards bright red`.
- Painting: lines, inside and outline are palette entries 1, 2 and 3 of each kind, 4-15 (12) are free, holding the Spectrum's colours.
- Not as the original: the bull's eyes and nose are solid: the pole behind him no longer shows through one eye (one pixel, five pictures of the recording); the ring of paper round the plant is gone (black on light walls it cannot be seen); figures do not colour the cells they stand in, the heart at the ending apart; black things have a dark white edge.

## Lessons
- [local: states cut from the recording as trial builds] worked: the game's state at nine frames, each converted with every candidate look, showed the busiest rooms and the caves in one sheet; the start room alone would have hidden that a black hero is a hollow outline in the caves
- [local: this game starts out of a running BASIC program] failed: the plain build had no ROM of its own and fell into NextZXOS's welcome page on the emulator that boots NextZXOS; the boot check on Sinclair's ROM passed. A plain build of a start file with its PC in ROM or BASIC needs Sinclair's ROM (tailplace.PlainAltrom)
- [kb lesson.outline-only-where-no-contrast] failed: black things as black sprites without an edge were gone over black walls where the original shows one of them light (the plant); found by the independent tester, not by the verifier, whose model had the same black.
- [local: figures kept out of the box this game copies back from the screen] failed: the plan's four bytes left 1.8 KB of the box store different in every pass; showing the box one step earlier brings that down to at most 204 bytes, not to none. A verifier that starts both codes from one state at each box cannot see it; the divergence check and a side by side run of the whole recording do
- [local: pictures the game makes when it starts] worked: compare the picture bytes of the start file with those at the end of the recording before cutting patterns; 19 of 110 were empty in the file.
- [local: a plotter that stores what lies under it is made to write the same back] worked: four bytes, no time, no hook; the records' own "shown now" fields then place every sprite exactly.
- [local: the hit hero forced with a small counter] failed: the counter runs downwards and small values end in one pass; its last value in the code (0xDD) gave the right start (0xEE). Cost: one run.

## Friction
- reuse: [none: survey only]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: no missing command]
- scratch: [none: scratch kept outside the repository]

## Technique use
- patch.display-atomic-switch: helped

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: four changed bytes keep the figures off the screen, sprites from the thirteen records right after each box is shown).
- 2026-12-24 stage B1 (hooks, engine, forced scenes).
- 2026-12-24 stage B2 (side by side verifier, edges of the black things, real deaths, look, B2 passed): survey skipped: survey done at stage 0, kept in the run folder.
- 2026-12-26 1.1: Zorro black in a ring of the walls' colour, blue in the caves by his record's ink byte; the option for a black hero gone.
