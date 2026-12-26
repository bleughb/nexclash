# brian_bloodaxe (48K, flip-screen platform adventure with XOR-drawn figures)

Techniques: `patch.xor-overlay-keep-ula`, `patch.display-atomic-switch`

## Next session
Stage: B2 passed (beta); B3 (the full replay stamp) and a board test open. Inputs: brian_bloodaxe.z80 sha256 18fd8560cdbc, brian_bloodaxe.rzx sha256 b7a15ce611e5, 17361 frames surveyed (of 146092). Start with: `python tools/runner.py -d FOLDER next` and the Build section below.

## Snapshot and start (0b)
48K; PC 982 (0x03D6); IM 1, DI, I = 0x3F; up to 20 bytes below the interrupted SP; border 0. Plain: brian_bloodaxe.nex: tail at 0x5B16 (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM). Handled by: does not apply: the PC is inside a ROM BEEPER call made by the title code (0x8746), no loader has to run
- Recording proof: 161/164 chunks of Brian Bloodaxe (1985)(Edge, The).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process
- The snapshot waits on the title picture, inside its music.
- Start keys (tested in the simulator from this snapshot): `ENTER` at the title (frames 20-60), `ENTER` during the demo (frames 1900-1930), `ENTER` at the room titled with the game name (frames 2500-2530); the player then drops in with score 000000. Kempston left and right move him; keyboard P did nothing. The recording plays with Kempston (and reads V a few times).
- Snapshot code: none: every executed byte of the recording's start state equals the file to process.

## Suitability and coverage (stage 0)
Moving figures: yes (the player with his axe, knights and other creatures, the sea serpent, the car). GATE: CHECK (3 open CALL sites of the XOR plotter below machine-played, 1 machine-played). Clash CLEAR (2.3% of frames).
- Open call 28180 -> 24895 (0x6E14 -> 0x613F): none. the survey reads figure plotter from a code signature (read the code), 201489 pixel / 0 attribute bytes; machine search: 800036 frames explored from 8 start(s) (the snapshot; brian_bloodaxe.rzx frame 13497; brian_bloodaxe.rzx frame 13498; brian_bloodaxe.rzx frame 14697; brian_bloodaxe.rzx frame 14698; brian_bloodaxe.rzx frame 14972; brian_bloodaxe.rzx frame 14973; brian_bloodaxe.rzx frame 14999); nearest code run: 21 bytes away at 28201 (0x6E29); prompts answered: 202. Disposition: entry: 0x6E14 CALL 0x613F runs 0x613F CALL 0x5D10 / 0x6142 JP 0x5CF0, and the hook is that JP (every caller of 0x613F passes it with the graphic number at 0x5D11)
- Open call 28192 -> 24895 (0x6E20 -> 0x613F): none. the survey reads figure plotter from a code signature (read the code), 201489 pixel / 0 attribute bytes; machine search: 800036 frames explored from 8 start(s) (the snapshot; brian_bloodaxe.rzx frame 13497; brian_bloodaxe.rzx frame 13498; brian_bloodaxe.rzx frame 14697; brian_bloodaxe.rzx frame 14698; brian_bloodaxe.rzx frame 14972; brian_bloodaxe.rzx frame 14973; brian_bloodaxe.rzx frame 14999); nearest code run: 9 bytes away at 28201 (0x6E29); prompts answered: 202. Disposition: entry: 0x6E20 CALL 0x613F, the same way in as 0x6E14: 0x6142 JP 0x5CF0 is the hook. Frames after 15000 run both (6 calls each over the whole recording)
- Open call 32331 -> 24895 (0x7E4B -> 0x613F): none. the survey reads figure plotter from a code signature (read the code), 201489 pixel / 0 attribute bytes; machine search: 800036 frames explored from 8 start(s) (the snapshot; brian_bloodaxe.rzx frame 13497; brian_bloodaxe.rzx frame 13498; brian_bloodaxe.rzx frame 14697; brian_bloodaxe.rzx frame 14698; brian_bloodaxe.rzx frame 14972; brian_bloodaxe.rzx frame 14973; brian_bloodaxe.rzx frame 14999); nearest code run: 19 bytes away at 32312 (0x7E38); prompts answered: 202. Disposition: entry: 0x7E4B CALL 0x613F, the same way in: 0x6142 JP 0x5CF0 is the hook
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop 0x61FB: CALL 0x63FB, 0x6CB2, 0x6E32, 0x8AAD, 0x6E8C, 0x71AC, 0x8E4E, then a port 0xBFFE key test and JP 0x61FB (299 passes in the dry run, about one every 2 frames). XOR figure draw at 0x5CF0 (code in the printer buffer): B rows from 0x5CF5, row from 0x5CF1, graphic from 0x5CF3, width from 0x5D02, the store opcode at 0x5D03/0x5D04 is rewritten; entered through 0x613F (table set-up 0x5D10, from 0x66C0, the player: position at 0x6152/0x6154) and through 0x72A1 (other figures: position 0x716B/0x716C, frame flags 0x716F). 0x625A clears the room area (160 lines and its cells) before the tiles are drawn (corrected at A1). IM 1 (ROM handler). No R reads.
- inferred: all moving figures go through 0x5CF0; the rooms are static, so erase is the same XOR draw again.
- unknown: which keyboard keys play.
- observed (A1): a model that toggles the key (column, line, graphic, width, rows) at every XOR plot stays consistent over frames 1-12000: 17,006 XOR plots, at most 9 keys lit at once, at most 37 16x16 sprites, 44 different graphics; between 0 and 7 keys are still lit when a new room is drawn (0x625A), so a room draw empties the list.
- observed (A1): a pass takes 2 to 4 frames and follows the figures drawn; 2 to 11 plots a pass, none inside the interrupt handler (0x8383).
- observed (A1): the store at 0x5D03-0x5D05 has three modes: XOR (1A AE 77: figures), plain store (1A 00 77: room tiles and the panel, 0x5D36, 0x6A87) and clear (3E 00 77: 0x6C1B). Only the first draws figures.
- observed (A1): erase and draw are the same call. Player: 0x66A7 erases (0x66AB), copies the new place over the old, draws; a HALT at 0x66AA comes just before. Others: 0x7285 erases, 0x7306 moves the colour cells, 0x729D draws.
- observed (A1): the attribute map is the game's room map: the player's tests read its cells (0x655C, 0x6603), an object writes its colour only into cells that hold 71 (0x7372). These writes stay.
- observed (A1): the sea is a block of cells whose ink equals their paper: the serpent is drawn whole and hidden by that alone (frames 10377 and 12683).

## Patch plan (STANDARD 4-5)
- Routine 0x5CF0: figure plotter. Evidence: 0x5D05 LD (HL),A
- Routine 0x625A: rectangle filler. Evidence: 0x6263 LD (HL),0
- Routine 0x7306: attribute writer. Evidence: 0x7377 LD (HL),C
- Routine 0x8CE6: rectangle filler. Evidence: 0x8CF0 LD (HL),0
- Routine notes:
  - 0x5CF0 takes everything from memory: column from x at 0x5CD0 (x / 8), line 0x5CF1, graphic 0x5CF3, rows 0x5CF6, width in bytes 0x5D02. Graphics are stored already shifted, so a sprite sits at x AND 248. The table 0x5D3B + 4 * number gives [graphic word][width][rows] for numbers 1 up; mirrored copies are built in RAM and listed 5 bytes each from 0x7534 (number, word, width, rows).
  - Ways in for figures: 0x6142 JP 0x5CF0 (all callers of 0x613F) and 0x72D3 JP 0x5CF0 (the mirrored graphics). 0x6A87 and 0x6C1B draw tiles and clear, never figures; 0x5D36 comes through 0x613F with the store mode on, so the hook tests 0x5D04 = 0xAE.
  - Who draws: 0x66DD JP 0x613F is the player; 0x72A1 any object, its record copied to 0x716A-0x7171 (x 0x716B, line 0x716C, colour 0x716D, graphic 0x716E, flags 0x716F and 0x7170).
  - Open calls: 0x6E14 / 0x6E20 toggle one figure between two graphics, 0x7E4B and 0x7DE2 a thrown thing: all go through 0x6142 and are covered by the same hook. They never ran, so they are not proven.
- Design: Cauldron's build moved onto this game: the game keeps every write to the ULA, the hook at the two JPs calls the plotter itself and keeps a list of lit keys. A plot whose key is not lit shows its sprites before the body runs; a plot whose key is lit is an erase: the sprites stay until the same figure's next draw takes them over, or until the next pass at 0x61FB if none comes, so nothing blinks. Sprites are opaque over the figure's body and cover the inverted holes where figures cross scenery. A room draw (0x625A), the text screens (0x8CE6) and a panel redraw empty the list and take the sprites off.
- Water: a sprite pixel over a cell whose ink equals its paper is left out, as the original shows nothing there (the serpent and the sharks' fins rise out of the sea). This reads the room map to hide, never to choose a colour. The cut is made when the pattern is built, so the pattern key holds the cell mask.
- Pace: every plot, erase and HALT stays, so the only change is the hooks' own time, paid back by running the plotter at 28 MHz and waiting to its original time. Target 1.00, minimum 0.96.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x5D04 XOR (HL)); optimise.pattern-cache (working set at most 37 sprites a room, about 100 graphics in all: more than 128 patterns over the game); patch.display-atomic-switch (hook.updates_visible_image true: the plot runs on the shown screen, 0x5D05 LD (HL),A). Rejected: patch.xor-shadow (excluded with the overlay card, and nothing needs the figures off the ULA); patch.attribute-shadow (the colour cells are read by the game's own tests and make no visible square on black).
- See-through effect: yes: figures are XORed over the scenery (0x5D04 XOR (HL)) and wear the colour of the cells they cross; the default build is solid, the original's look is the NXC option `Original see-through`, off
- Player colour: game ink 7, bright 1: Brian is bright white in the original (owner 2026-12-26: "not every game should have a white character")
- Player figure: frame 6918, 74,44-91,67: the horned figure drawn by 0x66DD from the place at 0x6152 / 0x6154, which the controls move
- Figure outline: shape: no mask exists (XOR); 1 pixel, up, down, left and right only, one fixed colour, black; built with the patterns, switched off by the NXC option `No figure outlines`
- Figure body: closed gaps inside a figure (eyes, helmet slits) are filled black by the build (figmask body rule); gaps open to the outside (between legs, the sword's guard, the gate's bars and ropes) show the scenery.
- Colours: Brian bright white, the game's own (dark white in 1.0). Every other object uses the colour byte of its own record (0x716D), which the game sets and never changes with place.
- Figure colours: game: knight, swordsman, car, serpent, fins, sword, dagger, bomb, keys, money bag, plunger, gates, tank, scissors: 0x7333 LD C,A after 0x7330 LD A,(0x716D), the object's own record
- Items: drawn by the same plotter, so sprites in their record's colour; the cells they write stay for the game's tests.
- Paint: `RECOLOUR` (one table entry per graphic number), `COLOURS`, `colour_identity`, `scenery_map` from the first build.
- NXC options: `Original see-through`; `No figure outlines`.
- Controls: Kempston is the game's own (the recording plays with it); nothing to add.
- Default 1: met: every XOR plot goes through the two hooked JPs into 0x5CF0; the verify compares each lit figure's sprites with the bytes plotted, solid inside its body (figmask), 132,219 draws.
- Default 2: met: no store of the game is removed or moved: memory and screen equal the original's after every hook; rooms, sea, score, energy line, lives and carried things are drawn by the plain store, never a sprite.
- Default 3: met: Brian's sprites have the highest numbers (slot 31), so he is in front of every object; objects among themselves follow the slot they took (an XOR original has no front and back).
- Default 4: met: one fixed colour a figure, from data and never from the screen: Brian bright white, each object the colour byte of its own record, thrown things bright white, spikes white; the outline 1 pixel, black.
- Default 5: met: hide_sprites runs at each room clear (0x625A) and text screen (0x8CE6), so title, menu and text screens show none; the game has no pause window.
- Design asks: effects, see-through, outlines, colour differs, items, unconvertible
- Unconvertible: the panel (lives, carried things, energy) stays as the original; the flash and vanish effects of tile stores (0x5D36, 0x6C1B) stay on the ULA.
- Pace start: 20-60:ENTER; 1900-1930:ENTER; 2500-2530:ENTER
- Pace keys: K:LEFT,K:UP
- Pace pass: 0x61FB
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-22 2 unknown of 63 divergence(s); first: divergence at pass 1, frame 2525 not proven timing or fault: registers R differ at the return of hook 0x3873 (at 0x5CF0): build R=5F, original R=6E (after an interrupt was taken inside a hook call (hook 0x3873): the original gets it at the call's return)
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 2570, (119, 119): look there); f not judged: the notes say the game sets the colours of knight, swordsman, car, serpent, fins, sword, dagger, bomb, keys, money bag, plunger, gates, tank, scissors: 1 figure(s) change colour (one figure in two colours at different times: #00FF00/#B6B6B6 at frame 3179 (103, 65), #00FFFF/#FF00FF at frame 3211 (167, 71)); h not judged: the gaps of 4 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 2831 (build frame 2829) at (24, 131)); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- As designed (sprites over an unchanged ULA, a list of lit keys, deferred hides, the sea cut). Engine nexclash/brian_bloodaxe.py,
  hooks asm/brian_bloodaxe_hooks.asm: ways in, the wait and the interrupt hook in alt ROM 0x386E-; everything else (code,
  tables, the hooks' variables) in page 26, mapped at slot 1 inside a hook with a copy of the ROM hooks at their own address;
  patterns in pages 28 up (slot 6 only while one is uploaded). The game's memory holds nothing of the build but the patched sites.
- Patterns: no cache. The game has 202 graphics (table 0x5D3B), stored already shifted and never written over the whole
  recording, so the build makes every picture beforehand (body, outline, closed gaps), plain and mirrored, and a draw sends
  its 1 to 12 tiles (128 bytes each) to free hardware patterns, then switches the attributes. The same picture as before: only its place.
- Mirrored pictures: the game (0x7483) makes them in the opposite order: number b + i of the list at 0x7534 is graphic b +
  count - 1 - i mirrored (count 2 or 4, step flag bit 0), as a mirrored picture is shifted the other way. The build takes base and
  count from the 374 object records (0xE290, 0x9088).
- Slots: 22 with sprites (16 of 4, 4 of 8, 2 of 12), 9 without (a figure the original does not show keeps its key), and the
  player's own (6, the highest numbers: in front). At most 14 figures lit and 58 object sprites over the whole recording.
- The interrupt handler is hooked too (0x8389; its end 0x838C is a RET into the hook): it plays its notes in ROM BEEPER (up to
  56,000 T), which at 28 MHz would be eight times too high, so inside a hook's window it runs at the game's speed and its lines
  are left out of the wait. A hook waits for a frame interrupt due in the next 16 lines before it runs the game's plotter.
- Items: 27 graphics are drawn inside out: their records hold ink 0 on a coloured paper, so the figure is the clear bits
  and its colour the paper. The original shows them as a coloured shape on black, no square; so do the sprites.
- A tile, an effect or a clear drawn over a lit figure (the explosion 0x7F7D, the death 0x6CEB) takes its sprites off and
  keeps its key; the clear of a figure's own box drops it whole. The hook at 0x6C1B is for that.
- Colours: thrown things (0x7DE2, 0x7E34, 0x8071) have no record at hand: bright white, what the empty cells they cross show.
  The spikes 110 / 172 swapped by 0x6E14 / 0x6E20: white, their records' paper.
- Pace: each plot runs at 28 MHz with its sprites, then waits on the video line until its own time has passed: rows x (246 +
  46 x bytes) T, times 11/8 for the lines of the picture where the machine slows video memory down (measured once at the first
  room; 1.37 in the emulator, none in the simulator).
- R: every hook, the interrupt's too, hands R back as the original would have it (the plotter's fetches come from its record, the
  handler's share is counted in a window). The game never reads R; a comparison of the two machines does.
- Who plots: the return address (an object's record is plotted from five places, `local.object.ret_*`), else the graphic (1 to 8:
  Brian); 0x66DD and 0x72A1 are not patched. Callers counted over the whole recording: 5 for objects, 11 for Brian, 7 for thrown things.
- Options (outputs.json toggles): `No figure outlines`, `Original see-through`, `Player in game colour`.
- Attribute squares: kept: the cell colours are the game's own room map (0x7372 CP 71 / 0x7377 LD (HL),C; the player's tests at 0x655C read them), so every write stays; an object's colour goes only into empty cells (71: black paper, no scenery ink), where nothing shows of it but the figure itself, now under its sprite.

## Verify (B2)
- Whole recording once (146,092 frames, a faster Python, 2026-12-23, the final hooks; no frame lost sync):
  132,219 draws, 131,299 erases, 41,977 passes, 156 rooms, 46,568 tiles, 3,306 clears, 283,708 interrupts: registers, memory,
  ports, speed and MMU slots as the original at every hook, 96,095,796 sprite pixels as the model of the lit keys says.
- Visible colour (method: at each draw, the cells the figure's ink is drawn in; a cell still holds the clash when a pixel of
  that ink is not under the figure's own sprites; sea cells left out): 1,174,917 cells checked, 0 left; the original shows 352,905 of
  them in another colour than the figure's own.
- Blitter evaluation: CPU: 389 pattern bytes a draw on average (0 to 1,536) in blocks of 128 by OTIR at 28 MHz, about 350 bytes a frame, below the crossover: no DMA.
- Pace: the simulator from equal states 1.00 (611 passes), running free 0.99; the emulator's meter over 600 passes 0.996 in the title room (worst third 0.98) and 0.993 in the snooker room (worst third 0.97).
- Look moment 1: the same snooker room as the original; Brian at the lower left pocket all dark white, horns too, where the original turns his horns the pocket's yellow; four balls round and whole in their own colours, the magenta one 2 pixels further on; the six pockets one colour each, the top one without the original's white tips; nothing left behind.
- Look moment 2: the same room; the original was caught with the white ball half drawn, the build shows it whole; Brian solid in front of the pocket, a black pixel round him.
- Look moment 3: the same room; Brian one colour, the pocket seen between his horns; no square round any ball or the triangle.
- Look moment 4: the same room; every ball whole in its own colour, Brian dark white throughout, the scenery and the panel as the original's.
- Hook differential (advisory): it names Brian as a ghost where he falls past the title room's letters and bricks: the original's
  XOR leaves holes there, so the ink under the sprite has not his shape. The pictures and the model agree; no fault.
- Not proved: the music's pitch and the figures on a real Next; rooms the recording does not reach (it shows 31).

## Lessons
- [local: the main character in dark white by rule] failed: the owner saw at once that a character with a colour of its own had lost it; measure the original's colour first, dark white only where it has none
- [local: the start path is particular to this title and demo cycle] failed: guessed start keys left the game in its demo for four runs; the keys the recording itself presses gave the schedule.
- [kb lesson.xor-overlay-needs-no-state] worked: a census of the whole recording before the first line of the hook gave the slot sizes, showed that no graphic ever changes and that patterns can be made by the build: no cache, no run-time drawing, and the first full replay (146,092 frames) passed.
- [kb lesson.xor-overlay-needs-no-state] failed: the design took "ink 0" item colours for black figures; the picture sheet of all graphics showed they are drawn inside out (the ink is the ground). Sign: a record colour with ink 0 on a coloured paper.
- [kb lesson.model-shares-the-hooks-source] failed: every knight walking left was doubled (sprite in one step, ULA in another), and the full replay had passed: the build took the mirrored picture of number n for graphic n mirrored, and so did the verify model. Seen only in rendered pictures of the verify's own state; cost one full replay. The model must read the bytes at the plotter's own pointer, never the table the build reads. Sign: a model that shares a helper with the builder.
- [kb lesson.xor-overlay-needs-no-state] failed: the design chose a pattern cache for more than 128 patterns; with fixed graphics the build makes them all and a draw sends 389 bytes on average, so a cache would only add keys and misses.
- [kb lesson.simulator-pace-hides-hook-cost] failed: the wait's target took contention as 25/16; the emulator's plot times gave 11/8 (0.94 before, 0.99 after). Measure the original routine's length by video line first.
- [kb lesson.pace-clock-race] failed: a wait that polls with interrupts off lost 1 interrupt in 300; a counter the handler hook steps tells when to read the line again, and none is lost.
- [kb lesson.simulator-pace-hides-hook-cost] worked: the wait's contention factor comes from a copy the hook times once at the first room, so one build keeps its pace in a simulator without contention (0.99) and an emulator with it (1.00).
- [local: this build's set-up routine, found by the emulator probe] failed: the option builds changed 150 KB of patterns at 3.5 MHz in four seconds, so the start keys came too early; a byte table at 28 MHz takes 9 frames.
- [local: checks of this engine, the shared rule is in the stage pages] worked: a unit case for each of the 202 graphics and 110 mirrored ones, so no negative control depends on how far a replay window reaches.
- [local: how this build was laid out so that the check could prove it, the tool faults are reported] failed: the divergence check named hook side effects: variables in the game's RAM, page code at slot 5 and an interrupt hook ending inside the game's plotter. All in a page at slot 1, and no interrupt inside the plotter, settled it.
- [local: the notes had it already, the check is in the B2 page] failed: the converter's tail at 0x5B00 lay on bytes the game reads (0x5B0A-0x5B11); only the 20,000-frame verify's ROM path check saw it. The engine names 0x5B16 now.
- [local: one game's sea, drawn by colour alone, so far seen once] process: a solid sprite would show the serpent under water: two frames of the recording show it hidden only by cells whose ink equals their paper. Sign: a figure cut off along a straight cell edge.

## Friction
- reuse: [none: Kokotoni Wilf's verify skeleton (event, overlay memory, unit cases) was taken over by hand, as meant]
- retries: [local: my own order of work] one full replay had to run again after the mirrored pictures were put right.
- environment: [local: a machine shared by many runs] a build took 2 minutes and a precheck 20 instead of a few.
- hand-rolled: [none: the tools did their part]
- scratch: [local: probes kept in the run folder] a census of every plot, a renderer of the verify's own state beside the original, plot lengths in the emulator by video line.

## Technique use
- patch.xor-overlay-keep-ula: used: the list of lit keys at the one XOR plotter 0x5CF0, sprites over an unchanged ULA
- patch.display-atomic-switch: used: a new picture goes into free hardware patterns, then the attributes change; the old patterns are free after that
- patch.preserve-r: used: at all eight hooks, constants measured by the verify
- patch.pace-limiter: used: its idea with an own wait (the plot's length by video line, contention by place in the frame, the handler's lines left out); the library's window has no contention by place

## Lesson use
- lesson.xor-overlay-needs-no-state: used, checked with the parity model
- lesson.figure-colour-cells-read-back-as-map: used, the colour cells are the game's map and stay

## Stage log
- 2026-12-26 1.1: Brian bright white, as in the original; the option for it is gone; hooks unchanged.
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotter modes, callers, colour cells and pace read; nothing built).
- 2026-12-22 stage 2 B1 (engine, hooks, 202 graphics made by the build; first check passed).
- 2026-12-23 stage B2 (solid sprites, patterns made by the build, hook page at slot 1; first counted check passed): survey skipped: B2 used the A0 survey.
