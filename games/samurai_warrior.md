# Samurai Warrior: The Battle of Usagi Yojimbo (48K, side-view sword game)

Techniques: `patch.scratch-redirect`, `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.preserve-r`, `patch.tail-restore`

## Next session
Stage: B2 passed, beta. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K, PC 0x0038 (in the ROM IM 1 handler, return to 0x97FE), IM 1, SP 0x5B3A (stack in the printer buffer), border 0. The snapshot is at the control menu. Plain .nex: tail at 0x7628, 0x5B00-0x5BFF kept; simulated boot OK.
- Start-state warnings (survey): stack in the printer buffer (0x5B00 strategy unavailable)
Start keys (from the recording's own input, tried in the simulator): N (fire on the Keyboard setting) starts from the menu: `100-190:N` (dry run pass, 112 passes of 0x96AE in 600 frames).
- Recording proof: 124/155 chunks of Samurai Warrior - The Battles of... Usagi Yojimbo (1988)(Firebird)[aka Battle of... Usagi Yojimbo, The].z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (the rabbit samurai, enemies, villagers). GATE: CHECK - 1 CALL site(s) to these routines, in code that ran, were never reached.
- Open call 43050 -> 42787 (0xA82A -> 0xA723): none. 0xA723 wipes the whole screen; 0xA82A is the start of the page where a new high score gets its name (never run). Disposition: entry 0xA82A CALL 0xA723 / 0xA82D LD BC,0x1010 / 0xA830 LD DE,7: no argument goes in and none comes back; the hook stands at the routine's own entry 0xA723 XOR A / 0xA724 OUT (0xFE),A / 0xA726 LD HL,0x4000 / 0xA729 LD DE,0x4001 / 0xA72C LD BC,0x1800, which every caller reaches alike
- Machine-played calls: 4 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable
Recording of the file to process: proved by content (124 of 155 chunks). Its start state differs from the file in 5 bytes the game writes itself (0x9496 and 0x9551: LD A,n operands written at 0x9454 and 0x9451; 0x9866-0x9867: the slot of LD (0x9866),SP; 0x8722: a byte after RET used as data), so no cheat patch was seen.

## Observations (basis; scope: this recording)
- observed: 0x96AE is the screen copier: SP-driven POP and PUSH runs from a buffer (0x96C0 up) with interrupts off; it writes 96% of the pixel bytes.
- observed: the buffer is composed by code reached through stack jump tables (LD SP,HL; RET at 0x871E); 0x943F patches its own operands at 0x9495 and 0x9550.
- observed: interrupts are mostly off, so the game runs at its code's own speed. No LD A,R.
- settled at A1 (Patch plan): the scenery is drawn whole each pass (0x9218), then the figures (0x942B) from records of 41 bytes.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes where a figure reaches rows 2 to 5 (blue sky), else one shared colour: everybody is the same black and white lines as the scenery; telling them apart is the gain. BASIC: no. Edition: 48K, one load. In play: yes. Relative: none known.
- Seen: the whole recording, 67,559 frames: nine scenes in twelve visits, start to ending; death, game over, quit and pause forced.
- Structure (read at A1): a pass: 0x8513 keys and colours, 0x85xx-0xB2xx moves and decisions, 0x9218 draws the whole scenery anew into the buffer, 0x942B draws the figures over it, 0x965E EI and HALT, 0x9660 DI, a wait of 180 lines (0x96A6), 0x96AE copies the buffer to the screen. 5 frames a pass, 6 when much moves.
- Buffer: 0x5D00-0x6CBF: line addresses in the table 0x7800 (112 lines), columns 6 to 29 are shown at screen columns 7 to 30, lines 16 to 127. Pixel 0 is white, 1 is black (colour 0x38).
- Records: 41 bytes from 0x7B88, as many as 0x7B87 says (1 to 5; 3 at most seen), the player's (copied from 0x7B50) last and in front: +0 column, +1 line, +2 mirrored (0: as stored), +4/5 shift table (2 pixel steps: 0x6B00 to 0x7500), +6/7 edge masks, +0x0C lines, +0x0D width number, +0x0E/0F picture, from +0x10 up to three more parts of 6 bytes (column step, line step, picture, lines, width number), +0x22 kind.
- Kinds: player; 4 mole ninja (3 coming up, 6 turned away, 15 the later ones), 5 his head and body after a hit; 12, 13, 14 and 22 rhinoceros men; 20 the spotted fighter; 21 another rabbit; 9, 10, 11 peasants; 19 the innkeeper; 18 the panda lord; 0 puff and skull; 7 coin; 1 a falling icicle (scene 11). 1, 6 and 15 were found at B1: forced scenes and the code that writes +0x22.
- Pictures: two bytes for 8 pixels: ink and mask, ready in the picture; the plotter: (scenery AND mask) OR ink. Light body, black lines, a white ring of 1 pixel round all.
- Routine 0x943F: back buffer writer. Evidence: 0x94E0 LD (DE),A
- Routine 0x9532: figure plotter. Evidence: 0x958C LD (DE),A
- Routine 0x9471: figure plotter. Evidence: 0x94FB LD (DE),A
- Routine 0x923A: back buffer writer. Evidence: 0x9242 LD (DE),A
- Routine 0x96AE: screen copier. Evidence: 0x96C0 PUSH AF
- Routine 0xA723: rectangle filler. Evidence: 0xA730 LDIR
- Routine 0x8558: attribute writer. Evidence: 0x8566 LD (HL),C
- Routine 0xA536: character printer. Evidence: 0xA551 LD (HL),A
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0x958C LD (DE),A writes the buffer; screen.gameplay_reads_figure_pixels false); patch.display-atomic-switch (hook.updates_visible_image true: 0x96C0 PUSH AF); patch.pace-limiter. Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink: 0x9589 AND D, 0x958A OR C, no XOR); patch.attribute-shadow (no cell is coloured for a figure).
- Design, patch 1 (no hook, as built): 24 bytes: AND C / AND D becomes AND A (A7), OR D / OR C becomes OR A (B7), at 0x94A7, 0x94C2, 0x94DD, 0x94F8, 0x9513, 0x9527, 0x955D, 0x9573, 0x9589, 0x959F, 0x95B5, 0x95C4. The same time; the plotter runs in full and stores what it read.
- Design, hook 1 (as built; 0x96A6, 01 0E 06, a JP; interrupts off): the wait of 180 lines before the copy: at 28 MHz each record's pattern set goes from the library into sprite slots that are not on show; the rest of the 180 lines is waited out. After a sword's click the game does not come here: the copy's hook does the same work first.
- Design, hook 1b (as built; 0x96AE, 31 B2 6C, a JP): below line 127 the scenery to the screen, then the sprites; then the game's own plotter (0x942B-0x9659, its 24 bytes back for that moment, a jump at 0x965A) draws the figures into the buffer, so all memory is the original's again; the rest of 215 lines is waited out; registers as the copy leaves them; JP 0x972E.
- Library (as built): a record's bytes +0x0C to +0x21 say what a figure is made of (22 bytes). The build makes the 4 x 4 patterns (no shift, no mirror: the sprite does both) of 186 figures: 140 of the recording, 23 more of all twelve scenes forced with random keys, 23 sword fighters' bodies under each other's heads (docs/profiles/samurai_warrior.json, `poses`). A figure that is not among them is made by the hook once, by the same rule, and kept (38 places, the oldest goes first); that costs about 110 to 140 lines, given back in the same picture, or one frame when it meets a sword's click.
- Which display lines: the original copies lines 127 to 64 while the beam goes from 120 to 245, then 63 to 16 until line 23; after a click (74 times) it starts at 73 or 159 and tears the figures. The build changes all between line 128 and 289.
- Pace: patch 1 costs nothing, hook 1 ends up to three lines before the original does (measured with the memory waits: 215.5 lines from line 120, 219.3 from 73, 215.3 from 159), HALT decides.
- Rubbish in the original: a record whose shift table page is 0x6B (0x8B63) is drawn from the buffer's own bytes: two pictures of forced play (scene 2), none in the recording. The build shows the figure whole.
- Reads its own picture: no, with one stray byte: a figure leaving at the left edge writes at column -1 and hits 0x6CFF (0x952A LD (DE),A), the height of the ground (first at frame 29,433). The build runs the game's own plotter after each copy, so that byte is the original's too.
- Window: columns 7 to 30, lines 16 to 127: sprite clip window 56-247, 16-127; column -1 and beyond 31 wrap in the buffer and are hidden.
- Sprite memory: 16 patterns of 16 x 16 (4 bits a pixel) for a figure, four figures at most (0x9174 refuses a fifth record), two halves of 64 in turn: 128 patterns, none on show is written.
- Hook memory: hook page at slot 0, library pages at slot 1 (and slot 2 while a new figure is kept) while a hook runs, interrupts off; else the ROM copy stands there: interrupts use the ROM's IM 1 routine. Nothing in the game's RAM. No variables in 0x2000-0x3FFF of the ROM copy.
- Memory scan: the whole recording (67,559 frames): the 24 changed bytes, the six hooked places and 0x965A are run and never read as data nor written; no other byte of the game's memory is used. The start-up tail (54 bytes at 0x5B00, the game's stack page) is put back before the first instruction, in the plain build too; the converter's own place for it, 0x7628, is read by the game and is not used.
- Nearest finished game: Bounder and City Connection (one hook at the copy, figures from the game's records); nearest design hobgoblin. Different here: figures are kept out by 24 changed bytes.
- Default 1: met: all kinds are sprites, solid.
- Default 2: met: scenery, portrait, panel, texts stay on the ULA.
- Default 3: met: the records' order, the player in front.
- Default 4: met: one fixed colour a kind: player dark white (options `Rabbit bright yellow`, `Rabbit bright cyan`), 3 4 5 6 15 bright red, 12 13 14 22 magenta (the original never shows the bright one), 20 18 bright cyan, 1 dark white (as the ceiling: another colour would show which icicle is going to fall), 21 and 0 bright white, 9 10 11 19 bright green, coin 7 bright yellow. The colour goes on the light part of the body; lines and trousers stay black. Provisional. One table (KINDS, RABBIT in the engine), no hook knows a colour.
- Default 5: met: see Hide and Event.
- Player colour: dark white
- Player colour, look at it: in dark white he stays as hard to see as before (run/design/choice.png); bright yellow (proposed) and bright cyan are NXC options. A person has not chosen yet.
- Player figure: frame 4885, 127,66-155,117: record 0x7B50, drawn last; the box is his picture
- Figure outline: mask: the pictures carry their own ring, 1 pixel, white, round black lines; it is the pixels of the mask with a neighbour above, below, left or right outside it, and stays dark white for all, or the black trousers would vanish on black ground. Where a picture's black reaches its own edge (the top of a hat, a sword's far side) it has no ring; the build closes it there, 1 pixel, the four neighbours, the same colour; not below the last line, where raised ground cuts the legs. The coin, 8 pixels wide in its black square, is all bright yellow. NXC option `No figure outlines`, off
- Holes: mask 1: open
- See-through effect: no: mask and ink (0x958A OR C); the default (solid) stands
- Attribute squares: none left
- Figure colours: game: rabbit, mole, rhino, spotted_fighter, other_rabbit, peasant, innkeeper, panda, puff, coin, icicle: only in the seven steps in which a new scene comes, when the game writes paper 1 to 7 over its whole window (0x8558 LD (HL),C and 0x8566 LD (HL),C, C = 8 to 0x38 from 0x7B81), figures with it; from then on each kind has its one fixed colour, told by the kind byte +0x22 and the player by his place in the list. A rabbit in white is another figure (kind 21) than the player. A mole who throws off his peasant's clothes changes kind (10 to 15) and colour with it.
- Colours the game sets: a new scene comes in seven steps: 0x8558 and 0x8566 write paper 1 to 7 on black ink over the whole window, one a pass (0x7B81), then 0x8585 the sky's own. Hook 2 (0x854F, 21 47 58): light parts and ring take C / 8 as colour; hook 3 (0x857C, 21 47 58): own colours again. Both wait out the 13.1 lines of the rows of sky.
- Paint names from the start: RECOLOUR (rabbit, mole, rhino, spotted_fighter, other_rabbit, peasant, innkeeper, panda, puff, coin), COLOURS, colour_identity, scenery_map (map 0xFB61, seven rows of 16 x 16 tiles).
- Items: the coin is a sprite
- Controls: menu 1 Sinclair, 2 Kempston, 3 cursor, 4 keys, 5 define keys, fire starts; Kempston is the game's own and is kept. In play P pauses, 1 ends the game.
- Hide 0xA723: the original keeps its figures +1 frames (recording): the screen is wiped from the top by one LDIR of 1.9 frames. Hook 4 (0xA723, AF D3 FE): the LDIR in two halves, sprites off when it is half-way through the middle third, where the figures stand: frame for frame as the original (OverSpec).
- Hide 0x98BA: the original keeps its figures +0 frames (recording, at 0x98B6): all colours black. Hook 5 (0x98BA, 21 00 58): sprites off. Not at 0x98B6: the loop jumps back to 0x98B8.
- Hide: none at 0x80F2, 0x9732, 0x976D and 0x8025: the picture stands there with its figures for 37 frames and more (recording).
- Beam 0x96AE: line 120, after a click 73 or 159; screen and sprites change between line 128 and the frame's end.
- Cells that hide a figure: none: the window's colours change only as a whole.
- Rooms: forced: the recording walks through scenes 1, 3, 4, 5, 6, 8, 9, 10 and 12 (0x78E3) to the ending; 2, 7 and 11 forced (0x78E3 set, 0x80F2) and seen beside the original; all twelve scenes with random keys: at most four records at once (0x9174 refuses a fifth); every fifth picture there compared with the original pixel by pixel
- Clean scenery: possible: the buffer holds the scenery alone after every pass
- Smooth redesign: possible: one drawer (0x9218), one copier; the copy at 28 MHz leaves 3 of 5 frames idle: with the scenery drawn one tile wider on a layer the view could run 1 pixel a frame and the figures glide with it.
- Blitter evaluation: CPU: at 28 MHz a picture copies 2,688 bytes of scenery (24 LDI a line, about 30 lines of time) and sends 1,536 to 2,048 bytes of patterns a figure (OUTI, about 20 lines each); all of it fits the 395 lines the original waits and copies, so a DMA would save nothing
- Draws 0x96C0-0x96DE, 0x96FD-0x971B: buffer to screen, stays, scenery alone.
- Draws 0x919A-0x91E9, 0x9242-0x937C: scenery into the buffer, stays.
- Draws 0x94AA, 0x94C5, 0x94E0, 0x94FB, 0x9516-0x952A: figure as stored right to left: sprite.
- Draws 0x9560, 0x9576, 0x958C, 0x95A2, 0x95B8-0x95C7: figure left to right: sprite.
- Draws 0x8558-0x8566, 0x8585: window colours, stays; palette of the sprites follows.
- Draws 0x82F1-0x8305, 0x987B-0x98A0: portrait on the left, stays.
- Draws 0x8067, 0x9402-0x9409, 0xB038-0xB045, 0x8D5E: energy bars and frame colours, stays.
- Draws 0x98C0-0x98C5: colours black before a drawn frame, stays; sprites off.
- Draws 0xA367: text lines' colours, stays.
- Draws 0xA551, 0xA582: characters and their colours, stays; never in the window while figures stand there.
- Draws 0xA72F-0xA737: screen wiped, erases; sprites off.
- Rewritten in the drawing code: 0x9496, 0x9551 (edge masks), 0x9866 (kept SP), 0x9731 (which click): none in a hooked or patched instruction.
- Event first start: frame grows, panel, scene comes in colour steps.
- Event menu: figures none.
- Event room change: picture stands about 37 frames, wipe, next scene in colour steps.
- Event lost life: one life; energy at 0: the rabbit becomes a skull and is gone, the others stay (killed by enemies in the simulator).
- Event game over: 0x8025: "GAME OVER" below the window for about 160 frames, figures stay, then 0x98B6 (seen beside the original after a death and after 1).
- Event second game: as the first start (seen beside the original on the emulator).
- Event pause: P, 0xA9F3: the picture stands, figures stay (reached in the simulator).
- Event box: texts are in the box below the window.
- Event pick-up: coins thrown and food are kinds and numbers; nothing in the window goes.
- Event level end: as room change.
- Ends: how a figure ends: 0xA33C takes a record out, its picture becomes a puff or skull (kind 0), a scene ends (0x9732), the screen is wiped (0xA723), all colours go black (0x98B6). The first two need no hook: every picture reads the records anew.
- Drawn over a figure: nothing: only the copy, the wipe and the colour writers write the window; all text (0xA551) goes below it.
- Event ending: "WELL DONE NOBLE SAMURAI" below the window, figures stay 200 frames, then 0x98B6 and the score page (forced at 0x9732 and seen beside the original).
- Not understood: none. Not reached: the low score end (0x880F); the white sky columns of 0x8D4C (never run; colour cells only). The page for a new high score's name (0xA82A) was reached on the emulator only: no figure there.
- Biggest risk: the look: white ring and black lines round a coloured body have to please the eye on black ground and on white walls.
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 100-190:N
- Pace keys: L
- Pace pass: 0x972E
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 1.0000 (simulator; emulator 1.0000) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 787, (171, 75): look there); f not judged: the notes say the game sets the colours of rabbit, mole, rhino, spotted_fighter, other_rabbit, peasant, innkeeper, panda, puff, coin, icicle: 2 figure(s) change colour (one figure in two colours as it moves: #0000B6 at frame 233 (9, 65), #B60000 at frame 238 (9, 65)); h not judged: no figure of the original could be told from its scenery at any moment (5 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (simulator; emulator 1.0000); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0000); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Released now, improvable later
- Smooth redesign: possible (Patch plan, same line).
- How it scrolls: by pixels: the view moves with the rabbit 2 or 4 pixels a picture, a picture every 5 or 6 frames; 0x9218 draws the whole view anew into the buffer (shift tables 0x6D00 to 0x74FF: 1, 3, 5, 7 pixels), 0x96AE copies it.
- Map: packed, one a scene (table 0x6CC1), unpacked by 0xB176 to 0xFB61: seven rows of tile codes, the place in it at 0x78F0; code x 2 + 0x7500 points at a tile of 16 x 16; scene number 0x78E3; the sky's colour from 0x7990 by scene.
- Writers of the play area: the copy 0x96C0-0x971B, the wipe 0xA72F, the colours 0x8558, 0x8566, 0x8585, 0x98C0, 0x8D5E. Nothing reads the screen or a figure's pixels back.
- This build uses 8K pages 24 to 27 (alt ROM, state, canvas, keys), 32 to 87 (the library), sprites 0 to 63, patterns 0 to 127, no Layer 2, no Copper, no game RAM; free: Layer 2, the tilemap, pages 28 to 31, sprites 64 to 127.
- Timing: the game runs on its own code's speed with one HALT a picture; interrupts are on only there; the beeper clicks (0x9690, 0x966C) are timing loops between HALT and copy.
- The game saves nothing; file names and options stay.

## Results
- Whole recording (67,559 frames, a person's play from start to ending): 12,660 pictures with 19,851 figures: registers with R, all memory, every pixel and colour cell of the window as the original (the ring pixels the build adds left out); 96 colour steps, 107 times sprites off; no difference. The copy ends at most 4 lines before the original's, never after.
- Visible colour proof: method: every cell of the window on the ULA screen after each copy against the scenery in the buffer; 4,253,760 cells checked; 0 still hold a figure; 431,404 in the original.
- All twelve scenes forced, random keys: 5,287 pictures with this build, equal; two the original draws as rubbish (page 0x6B) were not compared.
- Unit cases: random scenes of one to four figures, every pose, both ways, past both sides, at four clocks; 48 figures the hook had to make, byte for byte the build's own; every colour step; wipe and black. 13 of 13 negative controls caught.
- Single frames beside the original (OverSpec): walking, fighting, sword clicks, a new scene with its wipe and colour steps, pause, death, GAME OVER after a death and after 1, the ending, scenes 2, 7 and 11: figures appear and go in the same frames. JNext: 6.18 frames a pass against 6.17 with three figures.

- Look moment 1: build 720f62aa: same place in front of the first door; the rabbit in the same pose and spot, solid, dark white with the picture's black lines and ring; his black trousers stand out from the ground by the ring; scenery and panel the same.
- Look moment 2: build 720f62aa: same place; the rabbit and a peasant, both whole; the peasant bright green in his own black dots, clear against the fence and the post, where the original has him in the scenery's grey; nothing left behind.
- Look moment 3: build 720f62aa: same place under the trees' edge; the rabbit steps, one fist forward, whole, in the same colour as before; scenery the same.
- Look moment 4: build 720f62aa: same place beside the big tree; the rabbit as in the original, dark white, no easier to see against the tree than he was (the yellow and cyan options are for that); scenery the same.

## Open
- none

## Lessons
- [local: a drawing loop silenced without a hook] worked: AND r and OR r before the store became AND A and OR A: the same time, the loop writes back what it read. The hook at the copy then runs the same loop once more with its own bytes, at 28 MHz: buffer, registers and even a stray byte past the buffer's edge (0x6CFF, frame 29,433) end as the original's, so no byte of the build differs at a pass.
- [local: a figure's store past the edge of this game's back buffer] failed: "no figure pixel is read" was nearly written down; the second run differed in one byte from frame 29,433 on, a figure's store past the edge of the buffer into the ground height. Cost: 20 minutes. Sign: two looks of 1,351 with another PC.
- [local: which figures there are, from the recording alone] failed: kinds 1, 6 and 15 and the spotted fighter with a sword were missing. The writes to the kind byte in the code and all scenes forced with random keys found them. Sign: on the emulator a picture took a frame more whenever a pose was new.
- [local: sprites off at the entry of a wipe] failed: "+1 frame" stood in the plan and the hook still hid the figures at the wipe's first byte; seen frame by frame beside the original. The LDIR runs in two halves now, sprites off between them.
- [local: the falling icicle hangs among those of the ceiling] failed: a colour of its own gave it away before it fell; seen on the emulator. Sign: a figure that the original hides in its scenery on purpose. It keeps the scenery's colour.
- [local: a ring with gaps is two outline colours] failed: at a hat's top and a sword's far side the pictures' own white ring is missing, and the look called the black line there a second outline colour. The ring is closed there now.

## Friction
- reuse: [none: survey, dis, refs and dryrun as shipped were enough]
- retries: [none: no counted attempt lost at this stage]
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing missing from the toolkit for this stage]
- scratch: [none: screen rendering scripts outside the checkout, dropped]

## Technique use
- patch.scratch-redirect: used: the plotter runs in full and stores what it read, so the buffer keeps clean scenery until the copy
- patch.display-atomic-switch: used: scenery and sprites change together below the window
- patch.pace-limiter: used: a window each for the wait and the copy; what the first takes too long the second gives back
- patch.preserve-r: used: a constant a hook, measured by the verifier
- patch.tail-restore: used: the converter's own place for the start-up tail is read by the game

## Lesson use
- lesson.back-buffer-copy-and-sprite-commit-timing: used: sprites are set after the fast copy, both off the beam

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage 0 repeated on the newer toolkit with the recording proof and code comparison on: recording kept; open calls unchanged.
- 2026-12-23 stage A1 (design: plotter silenced by 24 changed bytes, sprites from the records at the copy).
- 2026-12-24 stage B1 (six hooks, library of 186 ready figures, the game's own plotter run again after the copy; whole recording equal; 13 negative controls).
- 2026-12-24 stage B2 (first counted check: pace 1.0000 simulator and emulator, divergence strict to the end, look a-h; default 720f62aa; beta).
