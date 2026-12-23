# phantomas (48K, flip-screen XOR platform explorer, Dinamic 1986)

## Next session
Stage: A1 (design) done; B1 (build) open. Inputs: Phantomas (1986)(Dinamic)(ES)(en).z80 (file to process, MD5 0d8fdbddccbaaee55f6301bb98e2ed6e); recording start snapshot rec_snapshot.z80; recording rec.rzx (sha256 3e92d3d8d582, 102678 frames). Start with: the hooks and the attribute shadow (Patch plan).

## Snapshot and start (0b)
48K, PC 0xC7F8 (title tune), IM 1, DI, SP 0x5F92, border 0; plain .nex boots in simulation, tail at 0x5CC0, printer buffer 0x5B00-0x5BFF holds the plotter parameters (keep_printer_buffer).
- Recording proof: 145/159 chunks of Phantomas (1986)(Dinamic)(ES)(en).z80 in the recording's start RAM (91%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes (player and up to 5 moving objects, XOR, 16x16). GATE: CHECK - 5 CALL sites never reached; frames 1-15000 of 102678 analysed.
- Open call 53829 -> 53876 (0xD245 -> 0xD274): none. attribute-only: draws no pixels; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 64449 -> 53876 (0xFBC1 -> 0xD274): none. attribute-only: draws no pixels; machine search: 551913 frames explored from 8 start(s); nearest code run: 23 bytes away at 64472 (0xFBD8). Disposition: not yet (stage B1)
- Open call 64531 -> 55378 (0xFC13 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 64582 -> 55378 (0xFC46 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64581 (0xFC45). Disposition: not yet (stage B1)
- Open call 64653 -> 55378 (0xFC8D -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64652 (0xFC8C). Disposition: not yet (stage B1)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD0C1 is the one XOR plotter (94% of pixel bytes), parameters in 0x5B04 (graphic), 0x5B06 (x, y in ROM coordinates, y up: screen row = 175 - y), 0x5B08/09 (size in cells), 0x5B12 (flags), 0x5B13 (attribute); DI at entry, EI at exit. It paints attributes through 0xD1AC and draws scenery too (callers 0x70D6, 0x70FB, 0x7132, 0x7152).
- observed: player: 0xCC7B (XOR, graphics from 0xABB8 by frame 0xCD8D/0xCD8E, position 0xCD8B x,y; CALL 0xD0C1 at 0xCCBE). At frame 1876 x=168, y=147. 0xD201 handles the player's cells.
- observed: moving objects: table at 0x5B7D, count 0x5B7C is 0 or 2-5 (census over 15000 frames), 16 bytes each, drawn and moved by 0xCEBC (XOR at 0xCEBE, again at 0xCF6C / 0xCFDE); called from 0xAE9E. Static items drawn once by 0xCD6C; pickups by 0xCE2C (XOR loop at 0xCE12); life bar by 0xD094.
- observed: main loop 0xAE88 (1645 passes in frames 161-4999, about 3 frames a pass). Timing is its own code: a busy wait at 0xAEB6-0xAEC0 with a per-room value from the table at 0xFF80 (index 0x5B86), interrupts mostly off. Beam-chase wait 0x6E7C then copy at 0x7111.
- observed: controls table 0xD63D: O, P (sideways, order not checked), Caps Shift, Z, ENTER (-> 0xB02D), Symbol Shift (aborts to 0xAE13). Menu at 0xD394: 6/7 change the control option (0xD63C, 1 keyboard), ENTER starts. CEBC uses the ROM calculator (RST 40): keep IY.
- observed: XOR see-through: figures show scenery inverted inside them (84 of 112 draws over foreign ink).
- observed (A1): 0xD0C1 takes A = 1 erase, 2 player or fixed piece, any other value draw; graphic word 0x5B04, x 0x5B06, y 0x5B07 (screen line 175 - y), width 0x5B08 and height 0x5B09 in cells; graphics are cell by cell, 8 bytes each, left to right, shifted at draw time. 37,157 plots in 14,000 frames, median 10,241 T, 2 x 2 to 3 x 3 cells for the walkers and up to 5 x 2 and 3 x 5 for the helicopter and rocket pieces.
- observed (A1): with one list entry per (graphic, x, y, width, height), each plot toggling its entry, the list holds exactly the objects of 0x5B7C plus the player at every pass of 0xAE88 in rooms with objects (3,638 passes), up to three more for the rocket's pieces; nothing is left over. Life-bar plots (from 0xD0B1) are left out of the list.
- observed (A1): attributes: 0xD1AC paints the box, 0xD1E6 paints the same box in a second map 0x5FD0-0x62CF (screen attribute + 0x7D0), 0xD1DB reads that map back when the player is drawn. Game logic reads the screen's own attributes: 0xCC65 and 0xCBDF-0xCC1C test bit 6 (bright = an object or a deadly cell), through the address from 0xCEAC. It also reads pixels (0xCC2B-0xCC3F and 0xCC4B floor and walls, 0xCDB0 and 0xCE4A switches).
- observed (A1): attribute writers in 9,000 frames: 0xD1CE (the box painter), 0xD2AE, 0xD308, 0xD400, 0xD877 (room set-up and text), 0xBF53 (event flash), 0xCE73 and 0xCE9F (switches), ROM 0x0C08; 0xB858 (colour cycling) later in the recording.
- observed (A1): a pass is 159,028 T median (p10 92,591, p90 223,888, min 69,538): number and size of the plots plus the per-room busy wait 0xAEBD. LD A,R stands at 0xFCB3 and did not run.
- inferred: clash measure is low (3.1% of frames), so the gain is Next sprites with own colour plus the smoothness route.
- unknown: the five unreached CALL sites (two attribute, three text); behaviour past frame 15000; whether collision reads screen pixels.

## Patch plan (STANDARD 4-5)
- Routine 0xD0C1: figure plotter. Evidence: 0xD0FE LD (HL),A
- Routine 0xB45C: figure plotter. Evidence: 0xB47A LD (HL),A
- Routine 0xD1AC: attribute writer. Evidence: 0xD1CE LD (HL),A
- Routine 0xD1F2: other. Evidence: 0xD1FB LDIR
- Routine notes: 0xD0FE is preceded by 0xD0FD XOR (HL); 0xD1F2 copies the room's attributes to the second map 0x5FD0.
- Route: sprites laid exactly over an unchanged XOR picture, with an attribute shadow. Nearest finished game: cauldron (the same two cards, 48K, one XOR plotter with many callers); then incredible_shrinking_fireman. Different here: figures sit at any pixel (shifted by the plotter), the logic reads attributes in two places only, and the object records give the colour.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xD0FD XOR (HL); logic reads pixels, so the picture must stay). Chosen: patch.attribute-shadow (render.paints_figure_attributes true: 0xD1CE LD (HL),A; screen.gameplay_reads_figure_attributes true: 0xCC65 LD A,(HL); mem.hook_page_slot_free true: slot 4 with interrupts on, any slot in a hook that holds them off). Chosen: patch.pace-limiter, patch.restore-speed, patch.preserve-r (hook library defaults). Rejected: patch.xor-shadow (logic reads figure pixels: 0xCC4B), patch.scratch-redirect (no back buffer), optimise.pattern-cache (at most 24 sprites, a picture is sent only when it changes).
- Hooks:
  - 0xD0C1 (F3 32 F1 D1): JP h_plot, every caller. The word at SP tells the caller: 0xD0B4 (life bar) passes through. An entry already in the list = an erase: the sprite stays until the same owner's next draw, or goes at the next 0xAE88 if none comes. A new entry = the sprite moves there as the plot starts. Then the plotter body runs at 28 MHz and the hook waits to its original time (table by width, height and x AND 7). Returns with the routine's own EI.
  - 0xB45C (F5 E5 4F): a second XOR plotter with no word in the first plan: the arrows of room 61 (called from 0xB3D0, 0xB3EF, 0xB40E, 0xB44A, 0xB458). A = x, B = y as in 0x5B07 (0x7F, 0x67, 0x47), picture 0xA978, 2 x 1 cells, no colours. Same list, same rule. It also tests the screen for a hit (0xB470 AND (HL)): the picture stays, so the hit stays.
  - 0xD1AC (E5 D5 ED 4B 08 5B): the box painter. Inside a figure's plot the values for 0x5800-0x5AFF go to the shadow only; the second map 0x5FD0 is written as now. Outside a figure's plot both get them.
  - 0xCBB8 and 0xCC62 (CD AC CE): the address helper of the two readers: fetches the cell and the two after it from the shadow into three bytes of the free printer-buffer span 0x5B20-0x5B22 and returns HL there.
  - 0xD1F2 (21 00 58): the room is set up: shadow = screen attributes, then the copy to 0x5FD0 from the shadow.
  - 0xCE73, 0xCE9F, 0xBF53, 0xB852, and three that were missing: 0xB700-0xB708 (the door sign that changes colour, room 17), 0xFCAB (flashing pieces of wall), 0xB07C (the window's colours 48 times at game over): small writers in play: the value goes to both.
  - 0xD274 (21 21 40): the window is cleared: list empty, sprites off. The menu and text screens all come through it.
- Default 1: met: player, walkers, birds, clouds that move, rocket and helicopter pieces: every caller of 0xD0C1 but the life bar; the arrows of 0xB45C.
- Default 2: met: rooms, frame, life bar, text and the wall switches stay on the ULA.
- Default 3: met: the game's draw order: objects in list order, the player in front.
- Default 4: met: one fixed colour a figure: the player dark white, each object the ink of its own record. No screen cell is read.
- Default 5: figures stay as long as the original shows them: 0xD274 clears the sprites before every room, menu and text screen; while the window flashes at game over (0xB046) and in the flashing rooms they stay.
- Hide 0xD274: the original keeps its figures +1 frames (recording)
- Player colour: dark white
- Figure colours: game: objects of the list 0x5B7D: byte 15 of each record (0x5B13) is painted by 0xD15B, constant for the object's life
- Player figure: frame 8071, 45,118-58,133: the masked man drawn by 0xCC7B from 0xCD8B, the routine the control keys reach
- Attribute squares: none on the display: the objects' boxes go to the shadow, so a cloud or a tower keeps its colours when a bird crosses it.
- Items: the wall switches (pixels by 0xCE12, one cell of colour by 0xCE73 / 0xCE9F) stay on the ULA: black paper, one ink cell that holds only the switch, so no square shows.
- See-through effect: yes: the figures are XORed over the scenery (0xD0FD XOR (HL)), scenery shows inverted inside them; the default build is solid, the original's look is the NXC option `Original see-through`, off
- Figure outline: shape: no mask exists (XOR); 1 pixel, up / down / left / right only, black; the menu line `No figure outlines` gives the build without it
- Holes: a non-ink pixel enclosed by ink is black body; one joined to the outside is transparent (between the legs, rotor and frame of the helicopter, the rocket's struts).
- Colours of the 2 x 2 to 3 x 3 cell graphics are one ink each; body gaps black.
- Paint names: player_0..17 (0xABB8, 32 bytes each), then object_ADDR by graphic address and size, for example object_9000, object_90C0, object_9160, object_93A0, object_94C0, object_95E0, object_9660, object_8210, helicopter_73BC, rocket_77D4, rocket_784C, flame_78EC; scenery hook: scenery_map after 0xD1F2.
- Proved over the whole recording (102,678 frames): one list switched by every draw of both plotters and emptied at 0xD274 holds 1 to 7 entries at every pass of 0xAE88 (42,516 passes) and is never left with more; at most 18 sprites.
- Pictures: 190 (address, size) in the whole recording, looked at on one sheet: 0x73BC-0x7BEC (helicopter, rocket, spaceman), 0x80A0, 0x8210, 0x9000-0xAB70 objects up to 3 x 3 and 2 x 5 cells, 0xABB8-0xAE17 the player, 0xA978 the arrow.
- Sprites: each figure at its exact pixel, (width x 8 + 15) / 16 by (height x 8 + 15) / 16 sprites of 16 x 16, 4-bit: at most 24 for five 3 x 3 objects and the player; 48 pattern slots in two sets; 128 bytes a sprite sent only when the picture changes.
- Pace plan: about 5 to 11 plots a pass at 10,241 T median. A plot's body at 28 MHz costs about 1,280 T of the original's time, the hook (list, at most 512 to 1,152 pattern bytes, attributes) an estimated 1,500 to 3,000 T, the wait gives back the rest. The busy wait 0xAEBD and the ROM calculator calls in 0xCEBC stay at the game's speed. The four attribute hooks are paid from the next plot's wait. Target 1.00, minimum 0.96.
- Controls: Kempston is in the game's own menu (6 / 7 choose, ENTER starts): kept.
- In play: yes. Clash: yes, in the cells a figure crosses. BASIC: no. Edition: 48K, English file; the recording is the Spanish text of the same program.
- Rooms: 1 to 64 (0x5B86; set it at 0xAE88 and go on at 0xAE71; the old room stays under the new one then). 0 and 65 up are no rooms.
- Draws 0xD0FE-0xD108: every figure, sprite over it; the life bar's mark, stays.
- Draws 0xB47A: the arrows of room 61, sprite over them.
- Draws 0xCE1E: a wall switch or a thing taken, stays.
- Draws 0xD1CE: the figures' colour boxes, to the shadow only.
- Draws 0xCE73, 0xCE9F, 0xB700-0xB708, 0xBF53, 0xFCAB-0xFCAD, 0xB858, 0xB07C: colours of switches, door sign, lightning, walls, the whole window, stays.
- Draws 0xD296, 0xD2AE: the window emptied, erases.
- Draws 0xD308, 0xD400, 0xD4FD-0xD50A, 0xC35F: colours of panel, menu and title, stays.
- Draws 0xD862, 0xD877: characters and their colours, stays.
- The ROM draws for 0xC36D, 0xD2CF, 0xD322, 0xD389, 0xFC31: texts, stays.
- Event first start: title, menu, then the first room; all after 0xD274.
- Event menu: figures none.
- Event room change: figures go at 0xD274.
- Event lost life: no lives; the life bar shrinks, figures stay.
- Event game over: figures stay while the window flashes (0xB046-0xB06D), then go at 0xD274 (0xD245).
- Event second game: from the menu.
- Event pause: not found.
- Event box: none.
- Event pick-up: figures stay (0xCE12).
- Event level end: none; one map.
- Event ending: rocket and helicopter scenes (0x7070, 0xBE50) run through 0xD0C1; the end text after the last one not reached.
- Reads its own picture: yes at 0xCC2B, 0xCC4B (floor and walls), 0xCDB0 (switches), 0xB470 (arrows); no-trace trial: 30 of 80 forced rooms differ. The picture stays as it is.
- Not understood: none.
- Pace start: 40-46:ENTER; 100-104:ENTER
- Pace keys: Q,P
- Pace pass: 0xAE88
- Blitter evaluation: not used because the only block moved is sprite patterns of 128 bytes; CPU output at 28 MHz, a DMA send may be tried at B1 (docs/DDMA.md).
- Not covered: the five open calls (three text, two attribute, no figure).
- Unconvertible: the life bar and the switches stay as the original.
- Design asks: effects, see-through, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [none: nothing was tried and failed beyond the counted steps; A0 is survey and reading only] failed: none
- [none: the standard survey steps were enough at stage 0] worked: none

- [card patch.xor-overlay-keep-ula] worked: counting the toggled (graphic, x, y, size) list against the game's own object count at every pass proved the pairing of draws and erases before any hook: 3,638 passes, no entry left over.
- [local: the first look at A0 read the attribute painting as display only] failed: the attribute readers 0xCBDF-0xCC65 test the bright bit that the object painter sets, so dropping the paint would change deaths; found with `scan --range 0x5800-0x5AFF --writers`. Early sign: a second attribute map 0x5FD0 kept beside the screen's.

- [local: a survey cut at 15,000 frames] failed: "the one XOR plotter" was true only up to there; room 61 has a second one (arrows), and three more colour writers run later; found by comparing the drawing places of all 64 rooms and of the whole recording with the plan; cost none before the build

## Friction
- reuse: [none: only the toolkit commands were used]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: throwaway replay counting scripts, not kept]

## Technique use
- [none: no card or probe changed a decision at stage 0]

## Lesson use
- [none: the survey's shared lessons were listed but none was relied on at stage 0]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: XOR overlay with an attribute shadow).
- 2026-12-23 A1 corrected from the game's own file and the whole recording: arrows, three colour writers, picture list.
