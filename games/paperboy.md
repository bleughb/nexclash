# Paperboy (48K, diagonal-scrolling newspaper delivery arcade game)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.restore-speed`, `patch.preserve-r`, `patch.tail-restore`

## Next session
Next: close B2 (the check of the default player colour), then a hardware round (B3's full replay of 41,850 frames was not made). Engine nexclash/paperboy.py, asm/paperboy_hooks.asm, docs/sites/paperboy.json. Inputs: Paperboy (1986)(Elite Systems) [2].z80 sha256 73a0e4436b7c, rec.rzx sha256 9aee940057e3 (41850 frames, a person).

## Snapshot and start (0b)
48K; PC 53218 (0xCFE2); IM 2, DI, I = 0xF2; up to 2 bytes below the interrupted SP; border 0. Plain: Paperboy (1986)(Elite Systems) [2].nex: tail 53 bytes at 0x5B00, put back from the alt ROM before the game starts (0x6CD0, named free after 15,000 frames, is a picture read at frame 15551; 0xF540 is free but a tail must end below 0xC000); 0x5B00-0x5BFF kept (186 bytes the game reads there, first 0x5B26); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 157/159 chunks of Paperboy (1986)(Elite Systems) [2].z80 in the recording's start RAM (99%; needs 64): proved, the recording holds the file to process
- File: the [2] snapshot of the folder is used: the recording holds 157/159 of its chunks and differs from it in 2 bytes; the other listed snapshot differs in 4094 bytes (130/158).
- Start keys (dry run, original): menu shows `0 start game, 1 select keyboard/Sinclair`; `1 then 0` selects Sinclair and starts (6 left, 7 right, 8 down, 9 up, 0 throw). The recording presses the same.
- Pace start: 20-23:1; 60-70:0; 660-664:9
- Pace keys: 9, 0
- Pace pass: 0xBB72

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: the paperboy and street obstacles move over scrolling scenery). GATE: CHECK, 1 open CALL site below machine-played.
- Gain: boy, people, cars and street are one cyan on black; in the lower right corner the boy turns half magenta. Own colours tell them apart; smoother steps can follow later.
- Never surveyed: recording frames 15000 onwards (days after Tuesday, later obstacle course, high score entry); they were only looked at as pictures.
- Open call 50634 -> 60677 (0xC5CA -> 0xED05): none. the survey reads screen copier from a code signature (read the code), 8606400 pixel / 0 attribute bytes; no machine search reached it. Disposition: entry 0xC5C7 CALL 0xC5E4 / 0xC5CA CALL 0xED05: the copier takes no arguments (it loads every register itself); hooked at its entry 0xED05 (copier.entry)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop 0xBB72 ... 0xBBB6 (JP 0xBB72). It restores backgrounds (0xBBDA -> 0xEB8D, plain copies from save area 0xF320), scrolls the back buffer, draws figures, then copies with 0xED05 (CALL at 0xBBB3; stack copy, 120 rows of 22 bytes from buffer 0x8000, buffer row 25 bytes).
- observed: figure plotter 0xEAC4 (B = x pixel, C = y, HL = graphic offset from 0x6850; 24 rows, 24 px wide shifted into 4 bytes through staging 0xEB83; masked AND/OR; rows outside 25..143 skipped). Callers 0xBC4C, 0xBC7F, 0xBC89, 0xC277, 0xC3D6, 0xC51C, 0xC55A, 0xC570, 0xC729, 0xC7CB, 0xC9C2.
- observed: player: position (0xCC6A),(0xCC6B), frame word (0xCC6D), drawn at 0xBC43 -> 0xEAC4.
- observed: scroll is diagonal, content moves left and down: 1 px steps done in the buffer by 0xED6B (RL through the rows) and 0xEDBD (copy up by one row); 0xE9F2 / 0xE9FD / 0xEA0B make 1, 2 or 4 px steps (chosen near 0xBE9x). Measured on screen over three stretches: mostly (-4,+4) px per update, (-1,+1) when slow, rarely (-2,+2); an update every 3 to 7 frames, most often 4 to 5 (about 10 a second).
- observed: interrupts mostly off (578 accepted in 16141 frames), IM 2 handler at 0xFFFF only returns; LD A,R used as random at 0xCE5E and 0xD400; 62 instruction bytes written during play (speed steps patch 0xED71.. and 0xEDC0).
- observed: PAPERBOY logo animation is drawn by 0xCECA/0xCED3 (x 64-183, y 40-55), not a game figure. Status text 0xECDD.
- inferred: scenery is composed in the same buffer before figures, so hardware sprites would need the 0xEAC4 calls hooked and the buffer left scenery-only (0xEB8D restores then become idle). A smooth route would display the 4 px step as 1 px steps.
- observed: new scenery comes from the map (0x8CD0 up, 28 bytes a map row, pointer 0xEABE) by 0xEA38: 23 tiles along the top and 22 down the right edge each time 8 dots are done; tiles 0x5B1E (street) and 0xF600 (course), 8 bytes each.

## Patch plan (STANDARD 4-5)
- First questions: clash: little (the lower right corner turns figures magenta), but all figures and the street share one cyan: telling them apart is the gain, so sprites. BASIC: no. Edition: 48K, Elite 1986, file [2] (the recording's). In play: yes.
- Nearest finished game: bounder (scrolling back buffer, the game's own plots run and are left out of the shown copy). Different here: diagonal scroll by dots, no interrupt clock, nothing of the scenery ever in front of a figure.
- Structure (read in code, proved by the replay): buffer 0x8000, 25 bytes x 128 rows, row 0 at the bottom; shown are 22 bytes x 120 rows at x 8-183, y 64-183. A figure at (B, C) stands at x = 8 + B, its lowest row at y = 207 - C.
- A pass (0xBB72): old figures are taken out (0xBBDA), the boy moves and the buffer scrolls 1, 2 or 4 dots left and down (0xBC8C), others move (0xC2DE), backgrounds are saved (0xBC13), figures drawn (0xBC50), copy (0xED05). One pass in 3 to 7 frames, not tied to the interrupt.
- Drawing order, back to front: up to 2 street figures from far to near (0xC21F, records 0xF5E0, 11 bytes: +2 on, +3 x, +4 C, +5/+6 picture, +9 state), car in two halves (0xBC74), up to 4 papers (0xBFF8, 0x7F1B, 4 bytes each), the boy (0xBC43) last.
- Pictures: 0x6850 + HL, 24 x 24 dots, 72 bytes ink then 72 bytes mask, lowest row first, not pre-shifted. Papers 0xE9B2 + HL, 8 ink then 8 mask bytes.
- Routine 0xEAC4: figure plotter. Evidence: 0xEB1B LD (IY+$00),A
- Routine 0xEC02: figure plotter. Evidence: 0xEC3A LD (IX+$00),A
- Routine 0xED05: screen copier. Evidence: 0xED15 PUSH DE
- Routine 0xEB8D: erase. Evidence: 0xEBAB LDI
- Routine 0xEA8F: back buffer writer. Evidence: 0xEA9F LDI
- Routine 0xED6B: scroller. Evidence: 0xED71 RL (HL)
- Routine 0xECDD: character printer. Evidence: 0xECEF LD (DE),A
- Chosen: patch.restore-speed (hooks give the caller's speed back); patch.display-atomic-switch (clean picture and sprites change together while the window is not being shown, 0xED05); patch.pace-limiter (the copy waits the original's time out); patch.preserve-r (each hook gives R back: 0xCE5E, 0xD400 read it); patch.tail-restore. Rejected: patch.layer2-scenery-ring (kept for the smooth redesign); patch.xor-overlay-keep-ula (masked plots, 0xEB16 AND).
- Design, plot: 0xEAC4 (entry) and the paper call 0xC021: add (picture, x, C) to a list, then let the game draw into its buffer as always. The first one since the last copy first saves the window's part of the buffer (2,640 bytes by LDI at 28 MHz): that is the street without figures.
- Design, copy: 0xED05: wait until the window is not being shown, copy the saved clean picture (not the buffer) to the screen at 28 MHz, set the sprites from the list, empty the list, wait out the rest of the original's time. No list (page ends, cleared buffer): the buffer itself is copied and all sprites go off.
- This one rule covers play, crash pictures (0xC51C, 0xC55A, 0xC570 draw the boy alone; the others are gone there in the original too), last life, end of day, second game.
- Not figures (callers 0xC729, 0xC7CB, 0xC9C2: the 250 signs; 0xC826: broken windows, letter boxes): drawn into the street for good, stay cyan.
- Lying figures: a figure that was hit (0xC3D6) and a paper that landed (0xC13D) are drawn into the street for good and scroll with it. They keep their colour: a second list, moved by (0xCCA1) dots at each 0xBE8F, sprites behind all others. An entry goes when it has left the window, when a sign or a patch is drawn over its box, or at 0xBBCC. The same dots stay on the ULA below. Taken in only when wholly inside rows 25-143. At most 5 in the recording.
- Default 1: every moving figure of 0xEAC4 and 0xEC02 is a sprite, solid, by the callers named above
- Default 2: met: street, signs, panel, texts and papers in the bag stay on the ULA
- Default 3: met: the original's order (each picture compared); no scenery stands in front of a figure
- Default 4: met: one fixed colour per kind: boy bright cyan; skater bright yellow; go-kart, sports car, BOOM bright red; dancer bright magenta; tyre bright green; van bright magenta; man with the drill dark yellow; mower dark red; cat, spanner and papers bright white; bundle, ZAP and the crash sign bright yellow; SPLOSH bright cyan. The picture's dark dots stay black
- Default 5: figures stay as long as the original shows them: they change only with the copy of the street under them
- Hide 0xED05: the original keeps its figures +1 frames (recording): each copy changes the figures together with the street; in the original the copy (64,300 T, bottom row first) always meets the beam, so part of each picture is one frame old
- See-through effect: no: the masks blank the body (0xEB16)
- Player colour: game ink 5, bright 1: the boy is bright cyan all street long (98 % of his dots; magenta only in the lower right corner, the road's colour for the van); 1 pixel black outline, because the pavement is cyan too; dark white is an option
- Player figure: frame 11601, 111,136-126,158: the figure at (0xCC6A, 0xCC6B) that the keys move (0xBCBD), alone on the black road
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all; the masks hold most of it already, dots of the ink without a black neighbour get one. The car's two halves get one outline round both. The van keeps the original's bright magenta (100 % of its dots); every other kind takes the street's cyan there and has a colour given
- Figure colours: by picture number (HL at 0xEAC4), which names the kind
- Attribute squares: none: the window's colours never change in play
- Items: the bundle of papers is a figure of its own shape; papers in the bag (0xC628) are panel
- Painting: each of 16 figure kinds has a palette of its own: entry 1 body, 2 inside, 3 outline, 4-15 free (12). Every picture has patterns of its own and a margin of 1 pixel all round, outline or not. A paint file changes patterns and palettes of the finished .nex only (`recolour`); no colour is written in play
- New feature: no stray dots at the left edge or on a first paper
- NXC options: "No figure outlines" (pattern data only), "White paperboy" (one palette byte)
- Clean scenery: possible: it is saved each pass (see Design, plot)
- Smooth redesign: possible: scrolls by dots, diagonally: 1, 2 or 4 dots left and down a pass (by the boy's speed, 0xCCA1), 7 to 16 passes a second; 0xED6B turns the rows, 0xEDBD moves them; the level drawer is 0xEA38 with the map at 0x8CD0 (28 bytes a row, pointer 0xEABE) and tiles 0x5B1E / 0xF600; writers of the play area: 0xEA8F, 0xEAC4, 0xEC02, 0xC67E (start of a day), 0xBBCC; nothing reads the picture back. Step 2 (street on a Layer 2 that the hardware scrolls, figures gliding between passes) looks possible because the clean street and all positions are known at each copy; step 3 is not needed
- Reads its own picture: no: hits are worked out from the map (0x7F43) and from positions (0xC352, 0xC186)
- Rewritten by the game in its code: 0xBCFF (key table), 0xBFF3 and 0xC212 (save or put back), 0xD1D7, 0xD1DD, 0xD57B, 0xEA95 (tile set), 0xEC03 (picture base), 0xED71-0xEDB4 and 0xEDC0 (scroll step), 0xEDFF (saved stack), 0xEB82-0xEB8A (work bytes). No hook on them; 0xEC02 itself starts with such an operand, so the hook sits on the CALL at 0xC021.
- Beam: all 8,067 copies of the recording: planned change always while the window is not shown; at most 47,900 T after the call, of the original's 64,300 T.
- Blitter evaluation: CPU: 2,640 bytes saved and 2,640 shown a pass (a pass is 3 to 7 frames) in blocks of 22, below the crossover; no pattern upload in play
- Pace plan: the copy with its waits is 64,061 to 64,770 T (120 passes measured); the hooks' own time is added up over a pass and taken from the wait at the copy, so a pass keeps its length.
- Interrupts: off in play; on only in the moving text (0xCE96) and on the score page (0xE6CF), IM 2 by 0xFFFF, which needs the ROM's byte 0xF3 at 0x0000. Sound: loops at 0xC4D9, 0xCC57 and the ROM's 0x03B5 at the game's speed; the noise is read from the ROM's bytes 0x0000-0x01FF. No hook runs in them.
- Hook memory: stubs in the alt ROM at 0x3920; code, lists, the saved picture (2,640 bytes) and the palettes in one page at slot 0 while a hook runs (interrupts are off at every site, whole recording and 10 forced runs). Outside the hooks slot 0 is Sinclair's ROM, whose bytes the game reads as noise.
- Hook stack: the hooks have their own in that page; the game's stack at 0xCD6F gets only the call's own word.
- Free over the whole recording: 0xF540-0xF5DF (160 bytes, not zeros), 0xE836-0xE875. Not used by the build.
- Next pages: 21 (state), 24 (alt ROM), 26-27 (patterns). Patterns: 113 of 128 with the margin, 4 bits a dot, sent once at the start. Most sprites in the recording 19.
- Sprite window: x 8-183, y 64-182. At the right edge the original shows some dots of a figure at the left edge, one line higher (its rows run over): the sprites do not repeat that fault.
- The first paper of a game is drawn once from code bytes (picture 0x40): the sprite shows picture 0x00 instead.
- Draws 0xEB1B-0xEB3C: figures into the buffer, sprite for the callers in play and crash, stays for 0xC729, 0xC7CB, 0xC9C2.
- Draws 0xEC3A-0xEC42: papers into the buffer, sprite for 0xC021 and 0xC13D (lying), stays for 0xC826.
- Draws 0xED15-0xED47: the copy, stays (clean picture).
- Draws 0xEA9F: street tiles into the buffer, stays.
- Draws 0xED71-0xEDF1: scroll in the buffer, stays.
- Draws 0xEBAB-0xEBB1: puts the background back in the buffer, erases (game's own work, kept).
- Draws 0xEBE6-0xEBEC: save area, not the screen, stays.
- Draws 0xEC6F-0xEC71: background of papers put back in the buffer, erases (kept).
- Draws 0xBBD6-0xBBD7, 0xC682-0xC684: buffer cleared, erases (the next copy has no list).
- Draws 0xE91F, 0xE938-0xE93D: panel packed into the buffer area after a day, stays.
- Draws 0xC5E7, 0xC607-0xC60D: lives, colours, stays.
- Draws 0xC638-0xC650: papers in the bag, colours, stays.
- Draws 0xCED7-0xCEF0: moving text, stays.
- Draws 0xCFB2-0xCFB4, 0xCFFC-0xD009, 0xD021-0xD030, 0xD064-0xD078: menu and panel pictures, stays.
- Draws 0xD08E-0xD095: menu, title's colour, stays.
- Draws 0xD259, 0xD309, 0xD3C3, 0xD45F-0xD4AB: report page, colours, stays.
- Draws 0xE36B: score, stays.
- Draws 0xE3E1-0xE401: score page, stays.
- Draws 0xE880, 0xE89A-0xE89F: blinds over the whole screen at a day's end, erases (the empty copy before it has taken the sprites off).
- Draws 0xECEF: text, stays.
- Event first start: panel (0xE8C0), then street and figures with the first copy.
- Event menu: no figure is on show (0xCF94 comes after an empty copy).
- Event room change: the game has none; street to course: tiles change row by row at the top (0xC91E), figures stay.
- Event lost life: 0xC540 in the street, 0xC500 on the course: the crash sign and then the fallen boy alone, each with its own copy; then the street starts to move again. Forced.
- Event game over: 0xC5B4: buffer cleared and copied, figures go with it; score page. Forced.
- Event second game: like the first. Forced.
- Event pause: the game has none.
- Event box: text under the title (0xCE7F) stops play: figures stay, nothing is drawn in the window.
- Default 5: not covered: no switch of its own is needed: the game has no pause and no window over the street, and before the menu, the blinds and the score page it copies an empty buffer, which takes every sprite off.
- Event pick-up: the bundle (0xC398) is gone with the next copy; the bag is filled.
- Event level end: 0xCB90: buffer cleared and copied, then blinds and the report page; no figure there.
- Event ending: after Sunday 0xC5BF: the same, then the score page.
- Event all customers gone: 0xD236: report page, then game over. Forced.
- Event ramp on the course (0xCB6C, 0xCB46): the boy rises 2 dots a pass for 7 passes, then stands at C = 0x30 again; same plot. In the recording.
- Replay proof: 8059 pictures, 16127 figures, 0 unexplained dots (buffer and screen; 28919 frames between two copies compared too, records and plots agree in 8059 of 8059 pictures); 243 figures and papers left lying, 169336 dots, 0 differ; changes C 8067 (every copy), torn in the original 8067, in the design 0; figure lines one frame early E 23484, one frame late L 38071 of 281518, two frames or more 0 (planned times, nothing built; street and figures always change together); scenes forced: 127717 pictures, 215112 figures, 0 unexplained (1119 crashes in the street, 35 on the course, 193 last lives, 276 menus, 185 new games, 1369 pictures with a paper put on a figure, 7 of 9 kinds hit, cat and spanner cannot be: 0xC1A1; 7 days lost because all customers left); dots of a figure at the right edge that the original shows at the left edge: 38 pictures, 602 dots, left out on purpose; not reached: no kind and no end of the table; not understood: none
- Not reached: no kind and no end of the table; cat and spanner cannot be hit by a paper (0xC1A1 lets only pictures below 0x0D00 through). Record type 0 (0x7F74) has a picture address outside the pictures: the game draws it once above the window, where no row is shown (7 times).
- Not understood: none.
- Design asks: effects, outlines, colour none
- Controls: keyboard, Sinclair, cursor, Kempston by 1 on the menu (0xD0F2): kept.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9878 (simulator; emulator 1.0001) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 718, (107, 140): look there); f not judged: 5 figure(s) only crossed cells whose ink is their colour (first at frame 679 (112, 135)): one read from the cell would look the same; h not judged: the gaps of 4 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 965 (build frame 888) at (108, 154)); 4 moments, pace 0.99 (simulator; emulator 1.0001); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 1.0001); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Replay check, first 20,000 of 41,850 frames: 4,062 copies, 8,196 figures and 1,385 lying ones, 1,728,952 sprite pixels against the original's own drawing: identical. Most sprites 18. No copy begins inside the window. 9 of 9 planted faults caught. The whole recording was not replayed.
- Differences by design: outline and trimmed pixels (12,095); 4 just-thrown papers shown as a paper, where the original draws 8 stray bytes.
- Unit cases: every picture inside and at the edges (342), 24 random passes at the four scroll speeds, one painted map.
- Visible colour: method: the build's picture against the original's cells at every copy; cells checked 66,094; cells still holding a figure colour 0; in the original: none are written for figures (they take the street's colours), so 0 there too.
- Hook cost, T a call (original's drawing / build's hook): figure 11 / 4,003, copy 60,282 / 54,274 with its wait, street 13 / 849, move 13 / 663, clear 10 / 477.
- Speed (JNext, 500 updates, game state equal at every update): 1.0013 of the original; worst 20 updates 0.9987.
- JNext, beside the original with the same keys: same street and play at five moments; boy bright cyan, van magenta, bundle yellow, papers white; nothing left behind.
- OverSpec: starts and plays over 1,500 frames; the boy rides on, the score goes from 0 to 500, papers are used up; van and bundle in their colours.
- Divergence check: 245 passes, none; the time over its strict windows 0.993 of the original.
- Painting proof: the boy in five colours, his outline white, the van without an outline, by a paint file on the finished file: 258 copies over 2,000 frames, no fault.

- Look moment 1: build ec9d7d49: same street, score and bag; the boy solid bright cyan on the pavement at the same place; two papers on the drive white where the original has them cyan; the moving text under the title is not begun in the build's picture, which is 77 frames earlier (same pass of the game).
- Look moment 2: build ec9d7d49: same street, four lives, bonus 400; the boy at the kerb as in the original; two papers in the air white, at the same places.
- Look moment 3: build ec9d7d49: same street, bonus 1800; the boy beside two dustbins, a white paper on each side of them; nothing left behind.
- Look moment 4: build ec9d7d49: same street, bonus 2550, bag empty; the crash sign at the same place, yellow where the original has it cyan; the boy is not shown in either.

## Lessons
- [local: the free precheck names it at once, run it before B1's check too] failed: keys with spaces in the Pace keys line are read as one unknown key; the hook differential, the pace and the look then compare nothing. Commas
- [local: measured per kind of figure in this game's street, in the shared design check from now on] failed: the design gave the van green; in the original the road's cells are magenta for it alone. Found in the first emulator picture at B1; a table of the colour under each kind's own dots shows it before any hook
- [local: patch.tail-restore as its card says, nothing new for the card] worked: no free place below 0xC000 for the start-up tail; at 0x5B00, put back from the alt ROM
- [local: a paint margin planned before the tables were written, first tried on this game] worked: 1 pixel of room round every picture cost no more sprites here (113 patterns against 106 cut to the ink), because each picture is cut into tiles anew
- [local: one more way to use patch.display-atomic-switch, the save made at the first plot after a copy] worked: the game's plots run on, the first plot after a copy saves the buffer, and the copy shows that: memory, time and R stay the original's, and every kind of picture (play, crash, end) follows one rule
- [local: the survey names free bytes from its own 15,000 frames only; seen in this game, a toolkit change is asked for apart] failed: 128 bytes named free after 15,000 frames were a picture first shown at frame 15551; ask the whole recording
- [local: comparing successive recorded frames gave the scroll step and rate at once] worked: checked against 0xCCA1 at A1

## Friction
- reuse: [none: survey, dis, refs and dryrun of the toolkit]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no git or harness workaround]
- hand-rolled: [none: nothing missing done by hand beyond frame pictures]
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.restore-speed: used
- patch.pace-limiter: used: one padded window at the copy
- patch.preserve-r: used: constant differences, compared at every hook run
- patch.tail-restore: used
- patch.display-atomic-switch: used: street and sprites in one stretch ahead of the beam

## Lesson use
- lesson.back-buffer-displayed-frame: used (sprites change with the visible copy)
- lesson.count-moving-figures-not-plotter-records: used (lying figures are a list of their own)

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design: sprites from a list of plots, clean street copied at one moment).
- 2026-12-26 stage B1 (hooks, engine, three builds; van magenta, boy cyan, paint margin added to the design).
- 2026-12-26 stage B2 (record; 20,000 frames identical, 9 planted faults caught, speed 1.0013, JNext and OverSpec pictures looked at; the boy is cyan as in the original).
