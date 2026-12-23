# Under Ground (48K, flick-screen adventure of flying figures over coloured scenery)

## Next session
Stage: A1 (design) closes with this check; B1 (the hooks) is open. Inputs: Under Ground (1988)(System 4)(ES).z80 sha256 d4d7fca6da2e, no recording (the machine played), 8082 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 982 (0x03D6); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: Under Ground (1988)(System 4)(ES).nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (11 bytes the game reads there, first 0x5B04); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview and player frames: white player figure and several creatures over coloured scenery in a 256x128 play area). GATE: CHECK - 3 CALL site(s) to screen writers never reached (the open calls below; a report, not a stop).
- Gameplay reached: yes, the machine's run shows the play screen with moving figures, score panel, the high score table and the menu (player frames 461-5532).
- Open call 53116 -> 55652 (0xCF7C -> 0xD964): none. the survey reads figure plotter from a code signature (read the code), 424656 pixel / 52820 attribute bytes; no machine search reached it. Disposition: not yet (stage B1)
- Open call 53285 -> 55652 (0xD025 -> 0xD964): none. the survey reads figure plotter from a code signature (read the code), 424656 pixel / 52820 attribute bytes; machine search: 125618 frames explored from 8 start(s) (the snapshot; machine.rzx frame 4366; machine.rzx frame 4461; machine.rzx frame 5566; machine.rzx frame 5661; machine.rzx frame 5841; machine.rzx frame 5936; machine.rzx frame 5999); nearest code run: none within reach; prompts answered: 102; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 57511 -> 58278 (0xE0A7 -> 0xE3A6): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 835584 pixel / 0 attribute bytes; machine search: 664137 frames explored from 8 start(s) (the snapshot; machine.rzx frame 4366; machine.rzx frame 4461; machine.rzx frame 5566; machine.rzx frame 5661; machine.rzx frame 5841; machine.rzx frame 5936; machine.rzx frame 5999); nearest code run: 16 bytes away at 57495 (0xE097); prompts answered: 102. Disposition: not yet (stage B1)
- Machine-played calls: 17 (recording: machine.rzx + aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR figure plotters 0xD964 (pixel stores 0xD9B7/0xD9BB/0xD9BF, attribute store 0xD987; 13 CALL sites, main object loop from 0xD95D) and 0xEA93 (stores 0xEAE6/0xEAEA/0xEAEE, attribute store 0xEAB6; callers 0xEA6D/0xE646); copiers 0xFB2C (back buffer 0x8000-0x823F to screen), 0xE3FD/0xE419 (title block copy), 0xE3A6 (stores 0xE3B0/0xE3B4, full 256x192 draws from 0xE15D/0xE204).
- observed: IM 2, I=0xFE, vector 0xFEFF -> 0xEEEE (table not uniform), 7596 interrupts in 8082 frames, stack up to 26 bytes below SP; the survey reads the pace as frame-wait. LD A,R at 0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2. 36 operand bytes self-modified, no opcode.
- observed: Printer buffer 0x5B00-0x5BFF is read before written (0x5B68-0x5B87 from PC 0xEACC): the build needs keep_printer_buffer and a tail elsewhere. Unused in these runs: 0x6520-0x72DA, 0x9174-0x9A3D, 0xB724-0xCBE7, 0xEF88-0xF6C1.
- observed: Controls seen by the machine: Q up, P right, M down (ink moved); start key 0 (menu 0 JUGAR, 1 TECLADO) tested in the simulator.
- inferred: the white skull-headed figure is the player (it moves with the held keys; other creatures take cell colours); the two XOR plotters split the moving objects between them; each writes its own attribute cells.
- settled at A1: 0xD964 draws the player and his shot from the list at 0x5B04, 0xEA93 the creatures from the list at 0xEE48; the rules read a map of cells at 0x8000 (0 free, 1 solid, 2 ladder), made once when a room is drawn (0xFC95), never the screen; 0xE3A6 scrolls the title.
- observed (A1): replaying both machine recordings with a list switched by (graphic, x, y) at every draw, and emptied where the screen is emptied, it never held more than 7 entries and 6 figures, and held 0 at the end of the first: figures are taken off by the same draw, colour 2.
- observed (A1): the room drawer 0xFB2C run in the simulator for the 53 rooms of the table at 0x79DA draws every one but room 54: 1 to 3 creatures a room, 64 creature pictures in all, 0x8664 to 0x8F08, inks 2 to 7; the place of every room's object is on empty cells.
- corrected (2026-12-23): the table has 68 entries (0-67); 11 are unused (200, 200): 7, 18, 28, 29, 30, 37, 38, 39, 61, 64, 65. The other 57 were all entered in the game's own loop (0xCED4 set, on at 0xCE06): rooms 54, 66 and 67 too. No new picture and no new drawing place. Pictures looked at on one sheet: 0x8244-0x8F27.
- observed (A1): both machine recordings stay in room 5 of the map; random keys also reach a second room.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the pass 0xCF1C updates the creatures (0xE614, records of 16 bytes at 0x8200), waits for the interrupt and draws their list (0xEA6D, 0xEA75 HALT), then the objects, a delay, the keys, the player and his shot, waits again and draws their list (0xD93E, 0xD946 HALT): two frames a pass, sometimes 3 or 4. A list entry is x, y, graphic, colour (5 bytes, 255 ends). Every figure is 16 x 16, 32 bytes unshifted, XORed at any pixel by one of two copies of the same plotter, which first paints the 4 to 9 cells it touches in the entry's colour. It is taken off by the same draw in colour 2, so scenery it crossed is left red.
- Routine 0xD964: figure plotter. Evidence: 0xD9B7 LD (HL),A
- Routine 0xEA93: figure plotter. Evidence: 0xEAE6 LD (HL),A
- Routine 0xFB2C: other. Evidence: 0xFB50 LD (HL),0
- Routine 0xFBFC: rectangle filler. Evidence: 0xFC21 LD (HL),A
- Routine 0xE3A6: scroller. Evidence: 0xE3B0 RL (HL)
- Routine 0xD0EB: attribute writer. Evidence: 0xD0F5 LD (HL),A
- Routine 0xD244: erase. Evidence: 0xD24A LD (HL),A
- Settled at A1: render.composition.xor true (0xD9B6 XOR (HL)); render.target.back_buffer false (0xD9B7 LD (HL),A on the screen); render.paints_figure_attributes true (0xD987 LD (HL),A, 0xEAB6 LD (HL),A); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (the one reader outside the plotters and clears is 0xFC95 LD A,(HL), in the room drawer, on a fresh screen before any figure); exec.game_reads_r true (0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2 LD A,R: where objects lie and how the hunter bounces); mem.hook_page_slot_free true (survey).
- Design: the two plotters keep running, but their eight stores become CP (HL): same time, same count of instructions, nothing on the screen. A hook at each entry switches (graphic, x, y) on or off in one list for both, and the list is shown as sprites when a drawing list ends. Scenery keeps its colours, a figure keeps its own, and the pass keeps its length.
- Stores made CP (HL), one byte each: 0xD987, 0xD9B7, 0xD9BB, 0xD9BF and 0xEAB6, 0xEAE6, 0xEAEA, 0xEAEE (A and the flags are not used after any of them).
- Hooks: 0xD964 and 0xEA93 (LD A,B / AND 7, three bytes), log and go on; 0xD94B and 0xEA7A (INC A / RET Z / LD B,(IX+1), five bytes), at the end mark show the list; a draw that is not from a list (return address other than 0xD95D and 0xEA8C) and switches something on shows it at once; one that switches off waits for the next show, so nothing blinks. After the wipe 0xD234 draws the player's list once more on the black screen (one frame, red or white) and 0xFB2C clears it: the same with the sprites, nothing to do. Empty the list: 0xFB2C (new room), 0xD42E (the ending screen: colours cleared before its text), 0xE3A6 and 0xE06B (title). At a death the list is not emptied: the wipe at 0xD1BE closes in from all four sides, one cell a step in ten steps, and the figures are cut by it as the scenery is. The sprite clip window (NR 0x19) follows it: hook 0xD201 (LD HL,0x36B0, three bytes, behind the four bars of the step and before its delay; the step count, 10 down to 1, is the high byte of the word on the stack: N = 11 - count), window = columns N to 31-N, rows N to 15-N; from step 8 on nothing is left: sprites off. Whole again and on at 0xFB2C. Graphic 0x5B68 is the game's empty picture (32 zero bytes in the printer buffer, kept) and is not logged.
- Objects: the room's object is drawn once at 0xCE45 and its four cells are then coloured from the table at 0xCED6 (0xCE59, 0xCE5B, 0xCE63, 0xCE65 LDI); the same at 0xD2FC for the pieces laid down at the end (0xD310). The object becomes a sprite whose picture holds those four quarters in the game's own colours, and the LDI pairs become NOPs (same instruction count; HL, DE and BC are loaded again after).
- Pictures: 104 of 16 x 16 at 0x8244-0x8F27 and the menu's pointer at 0x9D56, all unshifted: under the 128 patterns, loaded once, no cache. Many pictures fill their 16 x 16 box, so their edge falls outside it: it is drawn by the same pattern in black, placed one pixel up, down, left and right behind the figure (four more sprites a figure, a palette row that is all black, no more patterns). At most 7 figures: 35 sprites.
- Colours at run time: 4-bit patterns with one palette row per ink; the row comes from the entry's colour byte (AF' at the entry), so one pattern serves a creature that has another ink in another room.
- Hook memory: code in the unused block of the 48K ROM, 0x386E-0x3CFF, in the alternative ROM image (whole image; the game prints through RST 16, calls 0x22B1 and 0x03B5 and takes numbers from ROM bytes at 0x0BB8 and 0x1B58, all left alone). List and state in 0x5E00-0x6167 (872 zero bytes nothing touched in 8,082 frames, below the first room at 0x61A8). The survey's other untouched ranges are not free: 0x6520-0x72DA, 0x9174-0x9A3D and 0xB724-0xBFFF hold rooms the machine never entered. Tail 0x5CC0; printer buffer kept.
- Timing: two HALTs a pass and one plot is about 4,050 T; 6 to 8 plots a pass. The hooks add about 1,500 T a pass at 28 MHz. Since the plotters draw nothing now, their loops can run at 28 MHz for as long as it takes to pay that back. Expected pace 1.00.
- Beam: the lists end at screen line 10 and 19 (median), 40 and 61 at worst, counted from the interrupt: a change of sprites there tears figures in the top quarter. So the two list loops run at 28 MHz from the instruction after their HALT (0xD947, 0xEA76) to the end mark, which puts the show above line 0; the time won is waited out behind the end mark, so the rest of the pass starts when it did. If that is not exact enough: show at the next HALT, one list later.
- R: the plotters stay whole, so only the hooks' own instructions are to be taken off R, a fixed number per path.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xCE6F LD A,R); patch.whole-altrom-image (0xCECF RST 16 and 0xD975 CALL 0x22B1 run ROM code all the time); patch.restore-speed (hooks at 28 MHz, the caller's speed given back). Rejected: patch.xor-overlay-keep-ula (it would leave the painted cells and the red trail); patch.xor-shadow (every figure is a sprite, no shadow screen is needed); patch.attribute-shadow (0xFC95 reads colours only on a fresh room, nobody else does); patch.ink-rectangle-sprites (same reason, and a whole 16 x 16 figure is known at each draw); optimise.pattern-cache (105 pictures fit); patch.figure-glide (25 passes a second in steps of 2 pixels; may be offered later).
- Nearest finished game: Cauldron (XOR figures kept in a list that a second draw switches off); here nothing reads the screen, so the pixels go too, and the colour comes with each draw.
- Blitter evaluation: not used: patterns loaded once at the start; at most 8 sprites set a pass.
- Default 1: player, shot, creatures, the falling drop, the room's object, the pieces laid down at the end and the menu's pointer are sprites, solid, from all 16 calls of the two plotters: gaps closed in by the body (eyes, mouths) are filled black as the game's paper shows them, gaps open to the outside (between legs) show the room.
- Default 2: rooms, ladders, panel, score, cauldron in the panel, texts, title and high scores stay on the ULA; also the green flash and the wipe after a death (0xD0EB, 0xD244).
- Default 3: later drawn in front: object, creatures, shot, player; figures are always in front of the scenery, as in the original.
- Default 4: one fixed colour per figure type: player dark white; objects in the game's own four quarters; creatures each in the ink of its own record, the same from its first frame to its last; black edge. Two figures change colour because the game's rules change it (line `Figure colours`).
- Default 5: figures stay as long as the original shows them: through the green flash and the falling puffs after a death, cut by the closing wipe, during the 100 frames before the ending screen; none on the title, the ending text and the high scores. The play area is lines 0-127, and no figure reaches the panel (y at most 112).
- Hide 0xFB2C: the original keeps its figures +0 frames (random keys)
- Hide 0xE3A6: the original keeps its figures +0 frames (random keys)
- Hide 0xE06B: the original keeps its figures +0 frames (random keys)
- Hide 0xD42E: not reached: the ending, forced once: figures there for 100 frames, gone with the colours cleared at 0xD435
- First plan, wrong: emptying at 0xD1BE; the original keeps its figures there +6 frames (median, up to 20) while the wipe closes.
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
- Draws 0xCE59-0xCE65, 0xD310-0xD31C: the object's four cell colours, sprite (taken out).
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
- Event pick-up: not reached in play; the object is taken off by 0xD964 (0xCF7C, 0xCFD6), the room stays.
- Event level end: none; a piece put down in its place (0xD269, forced): figures stay, the piece drawn by 0xD2DF and 0xD2FC.
- Event ending: figures stay 100 frames (0xD427), go at 0xD42E; pictures and text by 0xFBFC and 0xCECB.
- Reads its own picture: no (no-trace trial of both plotters: 9,048 frames of random keys, and 300 frames in each of 57 forced rooms). 0xEB5F reads all memory from 0 up as noise for the hunter's sound: harmless, not logic.
- Not understood: none left on the page. Not reached: pick-up, the pieces, the ending in real play.
- LD A,R: 0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2 (random numbers and the sound).
- Pace start: 0
- Pace keys: P
- Pace pass: 0xCF1C
- Not covered: rooms other than room 5, the pick-up of objects in play and the end were never played, only drawn or read; no person's recording exists. All their draws go through the same two plotters.
- Design asks: effects, see-through, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: a survey of machine play that stayed in one room] failed: the untouched memory of such a survey is not free: three of its ranges hold rooms never entered; found by reading the room table, cost none
- [local: rooms drawn by the game's own drawer] worked: running the room drawer in the simulator for every entry of the room table showed all rooms, creatures, pictures and inks in 8 seconds, where play had shown one room
- [local: a hide place taken from the code alone] failed: sprites were planned off at the first line of the wipe after a death (0xD1BE); on the original the figures stay 6 to 20 frames more, cut by the closing bars; and the ending screen (0xD42E) had no hide at all; found by running the original from each place, cost a minute
- [local: a room table read only as far as the loop's own limit] failed: 66 entries were read, there are 68, and room 54 was called no room; entering each one in the game's own loop showed it
- [kb lesson.nop-stores-keep-timing] worked: with the stores made CP (HL) the plotters keep their time and their count of instructions, which also keeps the game's random numbers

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
