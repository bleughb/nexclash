# Under Ground (48K, flick-screen adventure of flying figures over coloured scenery)

Techniques: `patch.preserve-r`, `patch.whole-altrom-image`, `patch.restore-speed`

## Next session
Stage: B2 passed 2026-12-24, beta 1. Next: a board test; B3 is optional. Inputs: Under Ground (1988)(System 4)(ES).z80 sha256 d4d7fca6da2e, no recording (the machine played), 8082 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## Snapshot and start (0b)
48K; PC 982 (0x03D6); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: Under Ground (1988)(System 4)(ES).nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (11 bytes the game reads there, first 0x5B04); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview and player frames: white player figure and several creatures over coloured scenery in a 256x128 play area). GATE: CHECK - 3 CALL site(s) to screen writers never reached (the open calls below; a report, not a stop).
- Gameplay reached: yes, the machine's run shows the play screen with moving figures, score panel, the high score table and the menu (player frames 461-5532).
- Open call 53116 -> 55652 (0xCF7C -> 0xD964): none. Disposition: own-site: `local.call.pick_nine` in the sites table: CALL 0xD964 becomes CALL e_draw (object 9 taken off its place); run in the unit cases and, forced, frame by frame beside the original.
- Open call 53285 -> 55652 (0xD025 -> 0xD964): none. Disposition: own-site: `local.call.mine_shot` in the sites table: CALL 0xD964 becomes CALL e_draw (what the hunter laid, taken off when it is shot); same hook and same cases.
- Open call 57511 -> 58278 (0xE0A7 -> 0xE3A6): none. Disposition: fallback: the title scroller, the original look is drawn there; no figure is on show and nothing of it is patched (0xE06B has emptied the list before).
- Machine-played calls: 17 (recording: machine.rzx + aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR figure plotters 0xD964 (pixel stores 0xD9B7/0xD9BB/0xD9BF, attribute store 0xD987; 13 CALL sites, main object loop from 0xD95D) and 0xEA93 (stores 0xEAE6/0xEAEA/0xEAEE, attribute store 0xEAB6; callers 0xEA6D/0xE646); copiers 0xFB2C (back buffer 0x8000-0x823F to screen), 0xE3FD/0xE419 (title block copy), 0xE3A6 (stores 0xE3B0/0xE3B4, full 256x192 draws from 0xE15D/0xE204).
- observed: IM 2, I=0xFE, vector 0xFEFF -> 0xEEEE (table not uniform), 7596 interrupts in 8082 frames, stack up to 26 bytes below SP; the survey reads the pace as frame-wait. LD A,R at 0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2. 36 operand bytes self-modified, no opcode.
- observed: Printer buffer 0x5B00-0x5BFF is read before written (0x5B68-0x5B87 from PC 0xEACC): the build needs keep_printer_buffer and a tail elsewhere. Unused in these runs: 0x6520-0x72DA, 0x9174-0x9A3D, 0xB724-0xCBE7, 0xEF88-0xF6C1.
- observed: Controls seen by the machine: Q up, P right, M down (ink moved); start key 0 (menu 0 JUGAR, 1 TECLADO) tested in the simulator.
- inferred: the white skull-headed figure is the player (it moves with the held keys; other creatures take cell colours); the two XOR plotters split the moving objects between them; each writes its own attribute cells.
- settled at A1: 0xD964 draws the player and his shot from the list at 0x5B04, 0xEA93 the creatures from the list at 0xEE48; the rules read a map of cells at 0x8000 (0 free, 1 solid, 2 ladder), made once when a room is drawn (0xFC95), never the screen; 0xE3A6 scrolls the title.
- observed (A1): with a list switched by (graphic, x, y) at every draw, and emptied where the screen is, both machine recordings never hold more than 6 figures: figures are taken off by the same draw, colour 2.
- observed (A1): the room drawer 0xFB2C run in the simulator for the 53 rooms of the table at 0x79DA draws every one but room 54: 1 to 3 creatures a room, 64 creature pictures in all, 0x8664 to 0x8F08, inks 2 to 7; the place of every room's object is on empty cells.
- corrected (2026-12-23): the table has 68 entries (0-67); 11 are unused (200, 200): 7, 18, 28, 29, 30, 37, 38, 39, 61, 64, 65. The other 57 were all entered in the game's own loop (0xCED4 set, on at 0xCE06).

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the pass 0xCF1C updates the creatures (0xE614, records of 16 bytes at 0x8200), waits for the interrupt and draws their list (0xEA6D, 0xEA75 HALT), then the objects, a delay, the keys, the player and his shot, waits again and draws their list (0xD93E, 0xD946 HALT): two frames a pass, sometimes 3 or 4. A list entry is x, y, graphic, colour (5 bytes, 255 ends). Every figure is 16 x 16, 32 bytes unshifted, XORed at any pixel by one of two copies of the same plotter, which first paints the 4 to 9 cells it touches in the entry's colour. It is taken off by the same draw in colour 2, so scenery it crossed is left red.
- Routine 0xD964: figure plotter. Evidence: 0xD9B7 LD (HL),A
- Routine 0xEA93: figure plotter. Evidence: 0xEAE6 LD (HL),A
- Routine 0xFB2C: other. Evidence: 0xFB50 LD (HL),0
- Routine 0xFBFC: rectangle filler. Evidence: 0xFC21 LD (HL),A
- Routine 0xE3A6: scroller. Evidence: 0xE3B0 RL (HL)
- Routine 0xD0EB: attribute writer. Evidence: 0xD0F5 LD (HL),A
- Routine 0xD244: erase. Evidence: 0xD24A LD (HL),A
- Settled at A1: render.composition.xor true (0xD9B6 XOR (HL)); render.target.back_buffer false (0xD9B7 LD (HL),A on the screen); render.paints_figure_attributes true (0xD987 LD (HL),A, 0xEAB6 LD (HL),A); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (one reader, 0xFC95 LD A,(HL), on a fresh room before any figure); exec.game_reads_r true (0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2 LD A,R); mem.hook_page_slot_free true (survey).
- Design: the two plotters keep running, but their eight stores become CP (HL): same time, same count of instructions, nothing on the screen. One list, switched by (graphic, x, y), says which figures are on, and is shown as sprites. Scenery keeps its colours, a figure keeps its own, and the pass keeps its length.
- Stores made CP (HL): 0xD987, 0xD9B7, 0xD9BB, 0xD9BF and 0xEAB6, 0xEAE6, 0xEAEA, 0xEAEE (A and the flags are not used after any of them).
- Hooks (as built, B1): the head of each list, HALT included (0xD942, 0xEA71: LD (nn),IX / HALT): the whole list is read right behind the HALT, each entry switched, the sprites set at line 249 to 260; the loop behind it draws silently, untouched. The 13 calls of the plotters outside the lists (0xCE45, 0xCF7C, 0xCFD6, 0xD025, 0xD059, 0xD085, 0xD117, 0xD23B, 0xD2DF, 0xD421, 0xDF40, 0xEC43, 0xEC6A): one figure switched and shown at once, when the beam is off its lines; a puff or the drop taken off waits for its next draw, which follows. The 14th, 0xD2FC, is no figure: it draws the object just taken in its place in the panel, for the rest of the game: the plotter gets its four stores back for that one draw. Empty the list: 0xFB2C (new room), 0xD42E (the ending screen) and 0xE06B (title, high scores). At a death the wipe at 0xD1BE closes in from all four sides, one cell a step, and cuts the figures as the scenery; the sprite clip window (NR 0x19) follows it: hook 0xD201 (LD HL,0x36B0, behind the four bars of step N), window = columns N to 31-N, rows N to 15-N; from step 8 on nothing is left: list empty, sprites off, window whole again. Graphic 0x5B68, the game's empty picture, is not logged.
- Objects: the room's object is drawn once at 0xCE45 and its four cells are then coloured from the table at 0xCED6 (0xCE59, 0xCE5B, 0xCE63, 0xCE65 LDI). It becomes a sprite whose picture holds those four quarters in the game's own colours, and the LDI pairs become NOPs (same instruction count; HL, DE and BC are loaded again after). Corrected at B1: 0xD2FC / 0xD310 are not "pieces laid down at the end" but every object picked up in its right order, drawn in the panel (x 48 to 112, y 152 or 168, on whole cells): it stays on the ULA with its colours.
- Pictures: 104 of 16 x 16 at 0x8244-0x8F27 and the menu's pointer at 0x9D56, all unshifted: under the 128 patterns, loaded once, no cache. Many fill their 16 x 16 box, so the edge falls outside it: the same pattern in black, one pixel up, down, left and right behind the figure (four more sprites a figure, a palette row that is all black). At most 7 figures: 35 sprites.
- Colours at run time: 4-bit patterns with one palette row per ink; the row comes from the entry's colour byte (AF' at the entry), so one pattern serves a creature that has another ink in another room.
- Hook memory (as built): code in the unused block of the 48K ROM, 0x386E-0x3CFC, in the alternative ROM image (whole image; the game prints through RST 16, calls 0x22B1 and 0x03B5 and takes numbers from ROM bytes at 0x0BB8 and 0x1B58, all left alone). List, variables and stack in a page of the Next's own (page 21), at slot 3 only while a hook runs: nothing of the build lies in the game's RAM but the patched bytes and the start-up tail (0x5CC0), and its interrupt routine needs nothing in slot 3. The survey's untouched ranges are not free: 0x6520-0x72DA, 0x9174-0x9A3D and 0xB724-0xBFFF hold rooms the machine never entered. Printer buffer kept.
- Timing (as built): two HALTs a pass and one plot is 3,950 to 7,790 T by its shift. A list hook adds about 1,020 T of the free time before the next HALT; a draw outside the lists adds nothing on average: the silent plotter runs at 28 MHz and the hook waits until the original's would have ended (by the beam's line; lines too many are taken off the next one). Pace 1.00.
- Beam (as built): the lists are read behind their HALT, so every sprite of a list changes in the border under the picture (lines 249 to 260). A draw outside the lists waits for the beam to leave the figure's lines. The verify counts any sprite changed with the beam on it as a fault.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xCE6F LD A,R); patch.whole-altrom-image (0xCECF RST 16 and 0xD975 CALL 0x22B1 run ROM code all the time); patch.restore-speed (hooks at 28 MHz, the caller's speed given back). Rejected: patch.xor-overlay-keep-ula (it would leave the painted cells and the red trail); patch.xor-shadow (every figure is a sprite, no shadow screen is needed); patch.attribute-shadow (0xFC95 reads colours only on a fresh room); optimise.pattern-cache (105 pictures fit); patch.figure-glide (25 passes a second in steps of 2 pixels; may be offered later).
- Default 1: player, shot, creatures, the falling drop, the room's object and the menu's pointer are sprites, solid, from all calls but one (0xD2FC, the panel) of the two plotters: gaps closed in by the body (eyes, mouths) are filled black as the game's paper shows them, gaps open to the outside (between legs) show the room.
- Default 2: rooms, ladders, panel, the objects collected in it, score, cauldron in the panel, texts, title and high scores stay on the ULA; also the green flash and the wipe after a death (0xD0EB, 0xD244).
- Default 3: later drawn in front: object, creatures, shot, player; figures are always in front of the scenery, as in the original.
- Default 4: one fixed colour per figure type: player dark white; objects in the game's own four quarters; creatures each in the ink of its own record, the same from its first frame to its last; black edge. Two figures change colour because the game's rules change it (line `Figure colours`).
- Default 5: figures stay as long as the original shows them: through the green flash and the falling puffs after a death, cut by the closing wipe, during the 100 frames before the ending screen; none on the title, the ending text and the high scores. The play area is lines 0-127, and no figure reaches the panel (y at most 112; the objects drawn in the panel are no figures).
- Hide 0xFB2C: the original keeps its figures +0 frames (random keys)
- 0xE3A6, the title scroller, needs no hide: it is reached only behind 0xE06B or from the menu, whose pointer has taken itself off
- Hide 0xE06B: the original keeps its figures +0 frames (random keys)
- Hide 0xD42E: not reached: the ending, only with the last object put in the player's way: on the original the figures stay through the 100 frames before it and go with the colours cleared at 0xD435, in the same frame; the build beside it the same
- Hide 0xD201: the original keeps its figures +0 frames (recording): the bars cut them with the scenery, cell by cell; at step 8, where the build's list is emptied, no cell of the room has ink left
- See-through effect: yes: XOR figures show scenery ink inverted inside them (0xD9BB, 0xD9BF, 0xEAEE); kept as the NXC option `Original see-through`, off
- Player colour: dark white
- Player figure: frame 1383, 94,40-109,55: the long-nosed figure on the cloud, drawn from (0xCBEE) with the pictures 0x8244-0x83E4, moved by the keys
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures; the paper is black everywhere in play, so it is seen where a figure crosses scenery. NXC option `No figure outlines`, off
- Figure colours: game: creatures, hunter, shot: a creature's ink is in its record (0xE7D8 LD A,(IX+11), top three bits); the hunter takes a new ink when it bounces (0xE9BF LD A,(0xECD6)); the shot's ink goes with its picture (0xD6EF LD A,0, set by the game to 0, 1, 2, 3)
- Attribute squares: none left by figures: both plotters' cell stores and the objects' LDI pairs are taken out
- Paint names from the start: RECOLOUR (player, shot, one name per creature picture set, drop, objects 0-9, pointer), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; rooms are drawn from tiles by 0xFBA8 / 0xFBFC, the hook for a later room paint).
- Controls: the default keys are Q up, A down, O left, P right, M shoots (table 0xD912, read at 0xD568; the survey's "M down" was the shot). The game's own menu stays: 1 keyboard, 2 Kempston, 3 redefine. The game reads the joystick at port 0xDF (0xD595 IN A,(223)), which the Next also uses for sound; B1 changes that operand to 0x1F, the same bits, and checks choice 2 with a joystick.
- In play: yes (59 pictures by random keys, two rooms). Clash: yes. BASIC: no (26 % of the time is the ROM's number printer and texts). Edition: 48K, the only one.
- Draws 0xCCFF-0xCD1A: panel and blank screen at the first start, stays.
- Draws 0xCE59-0xCE65: the object's four cell colours, sprite (taken out).
- Draws 0xD310-0xD31C: the colours of an object collected in the panel, stays.
- Draws 0xD0F5-0xD0F9: the green flash of the whole room at a death, stays; the sprites keep their own fixed colours.
- Draws 0xD1E5-0xD1FF, 0xD24A: the closing wipe, erases (clip window).
- Draws 0xD987, 0xD9B7-0xD9BF: player, shot, puffs, drop, object, menu pointer, sprite.
- Draws 0xDDA6-0xDDB5: colours of the menu screen, stays.
- Draws 0xDF77-0xDF78: clears the menu's middle rows before the key names, stays (the pointer has left by itself).
- Draws 0xE074-0xE076, 0xD435-0xD439: whole colour screen cleared, title and ending, erases.
- Draws 0xE3B0-0xE3B4, 0xE408-0xE40C, 0xE424-0xE428: title pictures sliding in and out, stays.
- Draws 0xEAB6, 0xEAE6-0xEAEE: creatures and the falling drop, sprite.
- Draws 0xFB43-0xFB52: empties the room, erases.
- Draws 0xFC21, 0xFC3D: room tiles, cauldron level, panel pieces, ending pictures, stays.
- The ROM draws for 0xCECF (texts), 0xED1B, 0xEEF7, 0xEF3A (score, panel), stays.
- Event first start: figures none, drawn by 0xCCFF, then 0xFB2C.
- Event menu: figures the pointer, takes itself off, drawn by 0xDF40.
- Event room change: figures go at 0xFB2C.
- Event lost life: figures stay, creatures stand still; the player turns into two puffs (0xD117-0xD1B0), then the wipe; "CATAPLOF"; new room at 0xFB2C.
- Event game over: figures as at a lost life, then go at 0xE06B or 0xE3A6 (high scores).
- Event second game: figures none before 0xFB2C.
- Event pause: none in the code of the pass.
- Event box: none over the room; texts stand in the panel.
- Event pick-up: objects 0 to 7 only in their right order (0xD26F CP (HL); a wrong one costs a life): taken off the room (0xD2DF), drawn in the panel (0xD2FC) for the rest of the game; 8 a life, 9 points: taken off (0xCFD6, 0xCF7C). Room and figures stay.
- Event level end: none.
- Event ending: figures stay 100 frames (0xD427), go at 0xD42E; pictures and text by 0xFBFC and 0xCECB.
- Reads its own picture: no (no-trace trial of both plotters: 9,048 frames of random keys, and 300 frames in each of 57 forced rooms). 0xEB5F reads all memory from 0 up as noise for the hunter's sound: harmless, not logic.
- Not understood: none left on the page. Reached only with an object put in the player's way (then walked onto with the game's keys): pick-up of objects 0 to 7, 9, and the ending; object 8 also in the machine's own play.
- LD A,R: 0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2 (random numbers and the sound).
- Pace start: 0
- Pace keys: P
- Pace pass: 0xCF1C
- Not covered: the rooms were entered, and picking up, a wrong object and the ending reached, only by putting the player or an object there; no person's recording exists. All draws go through the same two plotters.
- Design asks: effects, see-through, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 5 of 12 figure(s), never read at any moment (first frame 310 (build frame 309) at (124, 56): the edge's colour also goes on inside at 55 % of the places); the outline of 5 black figure(s) beside outlined ones (first frame 310 (build frame 309) at (136, 98)): a black outline would look the same: look; f not judged: the notes say the game sets the colours of creatures, hunter, shot: 1 figure(s) change colour (one figure in two colours at different times: #FFFFFF at frame 156 (78, 88), #FFFF00 at frame 208 (84, 88)); g not judged: items the notes keep on the ULA ("rooms, ladders, panel, the objects collected in it, score, cauldron in the panel, texts, title and high scores stay on t"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: the gaps of 4 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 310 (build frame 309) at (135, 89)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Verify: both machine recordings play on the original; at every hook the original and the build run from the same state and must end the same: registers with R, all memory (dead stack apart), and the sprite layer pixel by pixel what the original's switched figures are, in their colours; every draw of both plotters: the build's writes nothing on the screen, the original's changes exactly the picture it is taken for.
- Unit cases: the 105 pictures on and off at eight shifts; 60 random crowds at four speeds; the wipe's ten steps; every hide with figures on show; the eight objects laid in the panel. Seven broken builds, all caught.
- Both machines frame by frame with the same keys (simulator): in play, over a lost life, game over, high scores, BREAK, second game, menu, pick-ups and the ending, the figures on show are the original's in every frame but single ones where the original is caught half-way through a draw; all 57 rooms entered in the game's own loop: same figures, same places.
- A puff that runs over the right edge shows its other half at the left edge, a character row lower, as the original's screen address runs on: a second sprite does that.
- Random numbers: R counts as in the original in every hook, but the time a hook takes shortens the next HALT, so in some rooms a creature's random turn differs from the original's after a while.
- Untouched, whole recordings: 0x5CC0-0x5D3F (the start-up tail); the hooks keep nothing else in the game's memory, and a run of the build beside the original from equal states (750 passes) finds no byte or register that differs at a pass.
- Visible colours: method: the colour cells each draw of a figure touches; the original paints 81,796 of them in the first recording, the build none; the object's four cells are left alone too.
- Blitter evaluation: CPU: 25 bytes a figure that changes (five sprites of 5 bytes, each worked out on the way out), 50 to 150 a pass, below the crossover; the patterns (13,440 bytes) go once at the start; no copy or clear is added.
- Clean scenery: possible: the room is drawn from tiles once (0xFC21, 0xFC3D) and, since no figure touches it any more, stands in the game's own colours on the ULA until the next room
- Default 1: met: every draw of both plotters but the panel's (0xD2FC) is a sprite; 105 pictures, ink and closed-in paper solid, gaps open
- Default 2: met: the plotters write nothing on the screen; rooms, panel, collected objects, score, texts, title and high scores are the game's own bytes
- Default 3: met: sixteen places in order, a later one in front: object, creatures, shot / puffs / pointer, player (asm/underground_hooks.asm `P_OBJ` to `P_PLAY`)
- Default 4: met: one palette row a colour; the player's row is fixed (dark white), a creature's comes with its draw, an object's quarters are in its picture; no cell is read
- Default 5: met: the figures go where the original's go: 0xFB2C, 0xE06B, 0xD42E, and with the wipe, cell by cell (0xD201)

## Lessons
- [local: a call read from its place in the code, not from what it draws] failed: 0xD2FC was planned as a sprite "laid down at the end"; it draws every collected object in the panel, where the next room's hide would have wiped it and the clip window cut it; found by forcing one pick-up on the original
- [kb lesson.deferred-hide-needs-guaranteed-end] failed: a taken object waited for the next list to disappear; before the ending the next list is 100 frames away; found by comparing both machines frame by frame, fixed by showing every taking-off at once except where the redraw follows
- [local: a start-up as long as the start key was held] failed: 13,440 bytes of patterns at 3.5 MHz took five frames, so in JNext the key 0 came before the menu read it; the start-up now runs at 28 MHz; the simulator, which starts at the game, could not show it
- [local: waits for the beam in a scene that plays by itself] failed: waiting for the beam at each puff made the death scene a tenth slower; the silent plotter at 28 MHz and a wait to the original's end gave it back
- [kb lesson.xor-of-both-screens-is-the-sprites] worked: the original's visible pixels, the build's and the sprites' ink XORed must be nothing; every hide, caller and timing fault of this build showed there in two minutes a scene
- [local: a survey of machine play that stayed in one room] failed: the untouched memory of such a survey is not free: three of its ranges hold rooms never entered; found by reading the room table
- [local: rooms drawn by the game's own drawer] worked: running the room drawer in the simulator for every entry of the room table showed all rooms, creatures, pictures and inks, where play had shown one
- [local: a hide place taken from the code alone] failed: sprites were planned off at the first line of the wipe after a death (0xD1BE); on the original the figures stay 6 to 20 frames more, cut by the closing bars; and the ending screen (0xD42E) had no hide at all; found by running the original from each place
- [local: the shared lesson nop-stores-keep-timing says it already and is full (6 evidence items)] worked: with the stores made CP (HL) the plotters keep their time and their count of instructions, which also keeps the game's random numbers

## Friction
- reuse: [none: intake only]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: both XOR plotters draw nothing; one switched list shown as sprites).
- 2026-12-23 A1 corrected from the game's own file: figures stay as the original shows them; every drawing place answered.
- 2026-12-23 stage B1 (hooks, engine, record; both machines compared frame by frame).
- 2026-12-24 stage B2 passed (first counted check), beta.

## Look
- Look moment 1: build bcb3b96d: same place, the tree and clouds; the player stands on the ground dark white where the original has bright white, the horned head is one bright magenta, the claw creature red; cloud, tree and grass keep their colours, nothing left behind.
- Look moment 2: build bcb3b96d: the blue head flies over the red creature: it is whole and all blue, where the original's lower half has turned red; no red square round the two.
- Look moment 3: build bcb3b96d: head and red creature side by side: the head stays all blue, the original's right half is red; tree, bush, blocks and panel as in the original.
- Look moment 4: build bcb3b96d: the head is now yellow (the game gives it that colour), the red creature right of it, the player dark white; each whole, nothing left where they were.
