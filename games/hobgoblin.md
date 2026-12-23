# Hobgoblin (128K, cell-map side-scrolling run and shoot)
Techniques: `patch.pace-limiter`, `patch.display-atomic-switch`, `patch.restore-speed`, `patch.preserve-r`

## Next session
Stage: B2 passed 2026-12-24, beta 1. Next: a board test; B3 (whole recording, stamp) is optional.

## Snapshot and start (0b)
128K; PC 40955 (0x9FFB); IM 2, DI, I = 0x80; up to 24 bytes below the interrupted SP; border 0. Plain: hobgoblin.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 89/118 chunks of Hobgoblin (1991)(Atlantis).tzx in the recording's start RAM (75%; needs 59): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png and the player frames: a cyan player, green and yellow enemies, projectiles). GATE: CHECK (7 CALL sites to screen writers never reached; open calls below). Clash: every figure is a set of whole cells on black, so it cuts a black block out of sky, trees and cave wall (measured by repaints only 0.9% of frames).
- Open call 36496 -> 41617 (0x8E90 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 93 bytes away at 36589 (0x8EED); prompts answered: 10. Disposition: fallback: it prints a page of text (0x8E8C LD IX,0x85BB / 0x8E90 CALL 0xA291) on the title page, where no figure is on show; the hooks do not touch the printer, so it runs as in the original
- Open call 36698 -> 41617 (0x8F5A -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 6 bytes away at 36692 (0x8F54); prompts answered: 10. Disposition: own-site: local.over.call in docs/sites/hobgoblin.json: CD 91 A2 becomes CALL e_box, which cuts the box out of the figures and then calls the printer; reached in OverSpec and JNext runs and in the unit cases from a state with the last life lost
- Open call 36751 -> 41283 (0x8F8F -> 0xA143): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 57856 pixel / 0 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 5 bytes away at 36746 (0x8F8A); prompts answered: 10. Disposition: own-site: local.fade.step and local.fade.end (0xA1B7, 0xA1C2) in docs/sites/hobgoblin.json: every fade-out of 0xA143 takes the figures' colours down with it; seen from a state at the end of the level
- Open call 36758 -> 41617 (0x8F96 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 10 bytes away at 36768 (0x8FA0); prompts answered: 10. Disposition: fallback: the "CONGRATULATIONS!" page (0x8F92 LD IX,0x8651 / 0x8F96 CALL 0xA291), printed after the fade has taken the figures off; the hooks do not touch the printer
- Open call 37276 -> 41283 (0x919C -> 0xA143): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 57856 pixel / 0 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 15 bytes away at 37291 (0x91AB); prompts answered: 10. Disposition: own-site: local.fade.step and local.fade.end: the fade before the high score page; seen from a state with a high score after GAME OVER
- Open call 37283 -> 41617 (0x91A3 -> 0xA291): none. role unknown (read the code), 97408 pixel / 32 attribute bytes; machine search: 911243 frames explored from 11 start(s) (the snapshot; hobgoblin.rzx frame 13472; hobgoblin.rzx frame 13474; hobgoblin.rzx frame 13499; hobgoblin.rzx frame 14672; hobgoblin.rzx frame 14674; hobgoblin.rzx frame 14699; hobgoblin.rzx frame 14947; hobgoblin.rzx frame 14949; hobgoblin.rzx frame 14974; hobgoblin.rzx frame 14999); nearest code run: 8 bytes away at 37291 (0x91AB); prompts answered: 10. Disposition: fallback: the high score page (0x919F LD IX,0x841A / 0x91A3 CALL 0xA291), no figure on show; the hooks do not touch the printer
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: controls are read in the IM 2 handler (0x8080 -> 0x9FFA): rows to 0x8205-0x820C, the method routine at (0x8201), result at 0x8203 (bit 4 fire, 3 right, 2 left, 1 down, 0 up). CAPS SHIFT + SPACE restarts. Menu 0xA0D5: 1 Kempston, 2 cursor, 3 Sinclair, 4 keyboard (Q up, A down, O left, P right, M fire). The snapshot is past that menu, keyboard chosen.
- observed: start keys tested in the simulator from hobgoblin.z80: M then M then M reaches play (0x9411 runs 80 times from frame 109); a single M does not.
- settled at A1 (Patch plan): all figures, shots and pick-ups are the nine records; 0x87B3 lists pairs of records that can touch; page 0xCD holds the backdrop's tiles (sky, moon, mountains, cave wall).

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, as black blocks: a figure's cells replace the scenery's (own colour on black), so each hero, beast, arrow and pick-up walks about in a black box over sky, mountains, trees, pillars and wall. BASIC: no. Edition: 48K game in a 128K state, no paging. In play: yes. Relative: none known.
- Seen: the whole recording, 25,977 frames: from the first screen to the golden orb and the high score page. 13 pictures of 14 places compared with the game while random keys went on from them.
- Structure (read at A1): one drawn picture is 0x8FD9: wait for the interrupt (0xA04F), list of 14 x 28 tile addresses from the map (0x93C3 into 0xDC00-0xDFFB), figures patched into the list (0x9C51), list copied to the screen (0x9411), three animated things (0x94EA). Two frames a picture, three when much moves.
- Record (23 bytes, nine from 0x823C): +0 bit 7 in use, bit 3 faces left; +1 x in pixels (steps of 4); +2 y; +3/4 width and height in cells (written by 0x9C51, read by the touch test 0x964E); +6 picture; +8 what it is doing.
- Who is who: record 0 the hero (made at 0x9789); 1 and 2 his daggers, arrows and axes; 3 to 5 creatures, puffs and pick-ups; 6 and 7 the creatures' shots; 8 never used. Most at once: 7.
- Pictures (0x8CD5: 33 to the right or alike, then the same moved 4 pixels; 0x8D59: 27 to the left): 1 to 4 hero, 5 dagger, 6 arrow, 7 axe, 8 bolt, 9 10 skeleton, 11 12 rolling skull, 13 14 archer, 15 16 helmet man, 17 18 rat, 19 witch, 20 21 ghost, 22 the crouching beast, 23 to 26 puff, 27 chest, 28 gem, 29 coin, 30 skull, 31 dagger, 32 arrow (pick-ups). An entry is width, height, tile codes (0: no tile). Tiles: pixels at 0xB100-0xB8FF and colours at 0xB900; moved by 4 pixels: 0xBA00-0xC1FF and 0xC200.
- Checked by content: left pictures are the right ones mirrored, bit for bit (0 to 22); moved pictures are the same moved by 4 pixels, but for one: the hero's second step to the left (table 0x8D59, picture 2, moved: 40 pixels differ), which gets a pattern of its own. In play and in the recording pictures 13, 14, 19 and 22 only ever face left.
- Routine 0x9CDD: figure plotter. Evidence: 0x9CE1 LD (IX+0),L
- Routine 0x9411: screen copier. Evidence: 0x943F LD (HL),A
- Routine 0xA291: character printer. Evidence: 0xA2E2 LD (HL),A
- Routine 0xA143: rectangle filler. Evidence: 0xA15E LD (HL),0
- Routine 0xA22D: attribute writer. Evidence: 0xA249 LDIR
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x943F LD (HL),A writes the shown screen; view and sprites change below the window in one gap); patch.pace-limiter (the copier's own time waited out). Rejected: patch.scratch-redirect (no pixel drawing to send elsewhere: two stores into a list, 0x9CE1); patch.xor-shadow and patch.xor-overlay-keep-ula (whole cells replaced, no XOR: 0x943F LD (HL),A); patch.attribute-shadow (nobody reads the figures' colours: the trial below); optimise.pattern-cache (75 patterns in all, under 128); patch.preserve-r (no LD A,R in the game).
- Design, patch 1 (no hook): 0x9CE1 DD 75 00 DD 74 01 becomes DD 6E 00 DD 66 01 (loads from the list in place of stores, same 38 T, H and L are thrown away by both loops). 0x9C51 still writes the records' sizes; the list keeps the scenery; the ULA shows no figure.
- Design, hook 1 (e_copy at 0x8FE2, CD 11 94; e_post at 0x8FE5, CD EA 94): entered at lines 82 to 118 with interrupts on; DI; the sprites' list from the records; at line 176, just below the window (lines 64-175), sprites, colours and the game's own copier 0x9411 at 28 MHz (about 50 lines); e_post waits until 387.9 lines after the entry (128K with its memory waits: CMIOSimulator 387.2 to 388.7, JNext 387.5 to 388.4; the design's 393.5 was a 48K's), then EI. The pass ends about a line before the next interrupt: a line too many costs a frame, so the wait is timed to a fraction of a line. The interrupt that falls into the original's copy is lost there too: DI stays on through line -64, or the keys are read once more often than in the original.
- Which display lines: the original starts its copy at lines 87 to 114, behind the beam, and ends at lines 168 to 195 of the next frame, ahead of it: the new picture is seen whole from the next frame on. The build changes everything below the window in the first frame: the same frame shows it. A copy started at once at 28 MHz would show the new picture's lower part a frame early: a torn step. So the wait for line 176 is needed.
- Place of a figure: x: (byte 1) and 0xF8, the picture itself holds the 4 pixels of bit 2; y: (byte 2 / 8) * 8 + 48; window x 16-239, y 64-175 (clip window). Order: the records' order, record 0 at the back. Proved by drawing them: 527 pictures from 14 places with random keys, 1,059 figures, clean view plus the figures' cells is the original's window, pixel and colour, in all of them.
- Sprite memory: 70 patterns of 4 bits with the outline, right-facing, mirrored by the sprite's own bit; all loaded at the start, no cache; slots from 70 on take the patterns the GAME OVER box cuts. Most sprites: 9 records x 4 = 36.
- Pace: patch 1 costs nothing, hook 1 ends when the original's copy would. Expected 1.00; the third frame of a slow picture stays (it comes from the thinking, not the drawing).
- Hook memory: stubs in the ROM copy at 0x2800, code, tables and all variables in a Next page at slot 0; patterns in bank 13; the start-up tail at 0x6100: 0x6100-0x7FF7 is blank and was not read, written or run in the whole recording (25,978 frames). No variables in 0x2000-0x3FFF of the ROM copy.
- Reads its own picture: no: the whole recording run twice, the second time with patch 1: at every 100th frame all memory from 0x5B00 up was equal but the tile list, the patch's four bytes and one cell in the fade's two colour buffers (0x5CAF, 0x5FAF: a figure's cell copied for fading).
- Build's own bytes: 0x9CE1-0x9CE6 (patch 1), the tile list 0xDC00-0xDFFB (the figures' entries hold scenery), 0x5B00-0x5DFF and 0x5E00-0x60FF (the fade's copies of the shown colours); R after a fade-out with figures on show: the fade takes a jump more or less for each colour it finds, and it finds scenery where the original has figures. No code of the game reads R.
- Interrupts: IM 2 at 0x9FFA reads the keys, no sound. CAPS SHIFT with SPACE jumps out of it to 0x8E48 (0xA030): play is left at any place; the fade there takes the sprites off as after a lost life.
- Default 1: met: hero, creatures, shots, puffs and pick-ups are sprites, solid; the one plotter has one caller.
- Default 2: met: backdrop, ground, trees, barrels, windows, torches, pots, orb, texts and panel stay on the ULA.
- Default 3: met: the records' order as the original stacks its cells; no scenery ever covers a figure.
- Default 4: met: one fixed colour a kind, from a table in the build: hero dark white (his cyan is also that of mountains and pillars); every other kind keeps the colour the game gives its tiles: dagger bright cyan, arrow and bolt bright yellow, axe bright red with a bright white head, skeleton and ghost bright white, rolling skull white, archer and rat bright green, helmet man bright green with a bright yellow helmet, witch bright cyan, beast bright yellow, puff bright cyan with a bright white heart. No screen cell is read. Provisional.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0xA143: the original keeps its figures +8 frames (recording): not a place where the build takes them off: the picture is faded, 0xA1B7 calls 0xA22D seven times, one step a frame; ink above the step's number goes down by one, so after step n a colour is min(colour, 7 - n). The sprites' palette follows at the same frame.
- Hide 0xA1C2: the original keeps its figures +0 frames (random keys and recording): all colours are 0 now; sprites off, palette back.
- Hook 2 (e_fade at 0xA1B7, CD 2D A2, the fade-out's call): the wait 0xA04F, then the palette for step C' (7 to 1) at line -60, then the game's copy of the colours (0xA230) at 28 MHz and a wait for the time it takes. A step fills nearly a whole frame of the original: the hook's own time had to come out of that copy, or steps took two frames. The fade-in (0xA20F) is not touched: no sprites are on show then.
- Hook 3 (e_hide at 0xA1C2, 06 10 CD): sprites off, palette back.
- Beam 0x8FE2: sprites change from line 176 on, within 5 lines, below the window; at 0xA1B7 at line -60; at 0x8F5A between lines 176 and 210.
- Texts over the window: "GAME OVER" (0x8F5A, list 0x862C) is a box in rows 11 to 14, columns 10 to 21, over the still picture: e_box cuts those cells out of the figures' patterns (into free pattern slots) and prints the box in the gap below the window, one frame later than the original at most. "PAUSED" (0x8FF7, 0x8586) stands in row 6, above the window: nothing to do.
- Cells that hide a figure: one tile: the hand of the witch in her pictures moved by 4 pixels has colour byte 0 (black on black), so the original's witch loses that hand at every other step. The build gives it her colour. All others have their own colours; ink equals paper only at the end of the fade and, for one step of eight, in the pick-ups' changing colour.
- Figure colours: game: axe, helmet man, puff, chest, gem, coin, skull, dagger and arrow pick-ups: axe, helmet man and puff have two colours in their own tiles (0xB900 table); the six pick-ups' tiles (codes 0x60-0x77) change all together, one step a picture, through the eight bright colours, black among them: 0x950D INC (HL), 0x9514 LDIR: the sprites take one palette entry from 0xB960
- Attribute squares: none left
- See-through effect: no: whole cells replace the scenery (0x9CE1); the default (solid) stands
- Player colour: dark white
- Player figure: frame 4346, 84,120-91,143: record 0, made at 0x9789 and moved by the keys (0x9831 on); the box is his picture at the record's place
- Figure outline: shape: 1 pixel, black, only above, below, left and right of the ink, one colour for all; made at the build. The tiles hold no mask: gaps the ink closes on all sides (the ghost's face, an eye) are black; a gap open to the outside shows the scenery past the outline, however narrow its mouth (between the skeleton's legs, between the archer and his bow); only specks of it that touch ink at a corner are black. Every picture was looked at on a sheet. NXC option `No figure outlines`, off
- Items: the six pick-ups are sprites
- Paint names from the start: RECOLOUR (hero, dagger, arrow, axe, bolt, skeleton, rolling_skull, archer, helmet_man, rat, witch, ghost, beast, puff, pickup), COLOURS, colour_identity, scenery_map (tiles 0xC300 and 0xCD00 with their colour pages; map 0xDBDD + (0x8237), backdrop 0xD7FD).
- Controls: menu 0xA0D5 (J at the title, 0x8E7B): 1 Kempston, 2 cursor, 3 Sinclair, 4 keyboard Q A O P M; the game's own Kempston choice is kept. H pauses, S goes on.
- Rooms: one long level of 40 screens (0x8239); the recording walks it from end to end; creatures are made from its tables: pictures 13, 14, 19, 22 facing right never appear.
- Clean scenery: possible: tiles from a list: the ULA holds the scenery alone after every copy
- Smooth redesign: possible: the view moves only when the hero reaches the edge: 14 steps of a whole cell (0x8FA0-0x8FD4), each a drawn picture of 2 frames. Map 36 bytes a row at (0x8237), tiles 0xC300, backdrop fixed at 0xD7FD (it does not move with the ground). One drawer (0x93C3 and 0x9411). The copy at 28 MHz leaves 1.1 of every 2 frames idle: a push of 14 cells could run 4 pixels a frame on a layer of its own; figures move 4 pixels every 2 frames and could glide 2 a frame.
- Blitter evaluation: CPU: the game's own copier at 28 MHz lies in time the original spends anyway; patterns are loaded once
- Draws 0x943F-0x94CE: tile list to the screen, stays, with scenery only.
- Draws 0xA15E-0xA167: window cleared after the fade, erases; no figure is left then.
- Draws 0xA249: colours of a fade, stays; palette of the sprites follows.
- Draws 0xA2E2-0xA2F8: texts and digits, stays; GAME OVER cuts the figures.
- Draws 0xA19A-0xA1A6, 0xA1F2, 0xA27F: colour buffers of the fade, stays.
- Rewritten in the drawing code: none (0x8219 keeps SP, 0x821B counts rows: data).
- Event first start: text page faded out, window cleared, figures from the first copy on.
- Event menu: figures none.
- Event room change: the push (0x8FA0): the hero and all records move 8 pixels left with the ground each step; figures stay.
- Event lost life: 0x8F66: the still picture with its figures for 50 frames, then the fade (0x8EEF); figures go at 0xA1C2.
- Event game over: 0x8F56: box over the still picture, waits for fire, then the fade; reached by turned decisions only.
- Event second game: as the first start.
- Event pause: 0x8FF3: the picture stands, figures stay.
- Event box: GAME OVER only.
- Event pick-up: the record becomes a puff or is freed (0x9751); the sprite with it.
- Event level end: none, one level.
- Event ending: 0x8F8D: fade with the figures, then "CONGRATULATIONS!" (in the recording); figures go at 0xA1C2.
- Not understood: none. Not reached in the recording: GAME OVER, PAUSED, a lost life, CAPS SHIFT with SPACE; each was forced from a state of the recording and looked at in an emulator beside the original.
- Biggest risk: the derived masks: a figure's inside is judged from its ink; the eye has to pass them.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 20-30:M; 200-210:M; 380-430:P
- Pace keys: M
- Pace pass: 0x9411
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 435, (131, 151): look there); h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Whole recording (by hand and as B1's window; not B3's stamp): 25,978 frames, 10,846 pictures, 24,689 figures: registers with R, all memory but the build's own bytes, 4,094,351 sprite pixels against the pictures the records ask for, and every pixel of the window against the original's: nothing differs. One fade with figures is in it; 24 more in the unit cases.
- Visible colour: method: the attribute and pixels of every cell the game put a figure into, build against original; 101,769 cells checked, 0 hold a figure colour; the original had 101,769.
- Pace: a copy: original 88,520 T with memory waits, build within 409 T of it at 1,356 copies; on the emulator 2.348 frames a drawn picture against 2.357, every fade step in the same frame.
- Seen on two emulators beside the original, single frames: play, the push, a lost life, GAME OVER with and without a high score, the end, pause, CAPS SHIFT with SPACE. The box of GAME OVER comes one frame later than in the original; the lowest rows, where the original's copy is overtaken by the beam, are whole in the build.

## Lessons
- [local: moved and mirrored pictures compared by content] failed: the first plan drew every picture from the right-facing table; comparing all of them bit for bit found one step of the hero that differs in the moved set. Cost: none, found before the build. Sign: two tables for one figure.
- [local: a store turned into a load of the same time] worked: six bytes keep all figures out of the tile list with no hook, no time and no register changed; proved by the whole recording run twice.
- [local: figures here are tiles patched into the PUSH-built tile list at 0xDC00 of this game] worked: reading the pointer-list builder 0x93C3 and the overwriter 0x9C51 showed the figures, which the role table had filed under the tile copier 0x942E; applies to compositors that patch a blit list.
- [kb lesson.frame-locked-pace-hides-cost] failed: the wait after the copy was timed in whole lines and ended up to 1.5 lines late; the game's pass ends one line before the interrupt, so a drawn picture took 2.56 frames instead of 2.36. Cost: one round, found on the emulator, not in the simulator (which allowed 4 lines). Sign: measure how far from the next interrupt the original's pass ends before choosing the limiter's precision. Cure: count the part of the line at the entry in a tight loop and give it back at the end.
- [kb lesson.frame-locked-pace-hides-cost] failed: a fade whose every step takes the original 0.99 of a frame took two frames a step with 3 lines of hook in it. Cure: run the game's own colour copy inside the hook at 28 MHz and wait for its time. Sign: a loop with one wait an interrupt and more than 0.9 frame of work.
- [local: outline masks from the shape alone] failed: the design's rule filled everything the outline cuts off from the outside, the space between the skeleton's legs with it. Cost: none, seen on the first sheet of masks.
- [local: a colour byte of 0 in one tile of one moved picture] failed: the design said every figure's cell has its own colours; the build's sheet of all pictures, moved ones too, showed a black hand.

## Friction
- reuse: [none: nothing built]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: the runner commands were enough]
- scratch: [none: none kept]

## Technique use
- patch.display-atomic-switch: used: view and sprites change together below the window
- patch.pace-limiter: used: the copy's and the fade's own time waited out, the copy to a fraction of a line
- patch.restore-speed: used at every hook
- patch.preserve-r: used at every hook

## Lesson use
- lesson.frame-locked-pace-hides-cost: used, with evidence added

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: figures kept out of the tile list by a patch, sprites from the nine records at the copy).
- 2026-12-23 stage B1 (hooks at the copy, the fade-out and GAME OVER; figures read from the nine records).
- 2026-12-24 stage B2 passed (first counted check), beta.

## Look
- Look moment 1: build cfe1a630: same place, the bridge right of the big tree; the hero stands on it 4 pixels further left, dark white with a thin black edge; fence, mountains and water show right up to him, where the original has a black box round him.
- Look moment 2: build cfe1a630: as moment 1; nothing left where he stood before, score line and TIME the same.
- Look moment 3: build cfe1a630: as moment 1; the fence runs on behind him without a gap.
- Look moment 4: build cfe1a630: as moment 1; panel, tree and ground the same as the original's.
