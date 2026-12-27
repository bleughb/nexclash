# Thrust (48K, cavern flying ship with thrust, gravity and pod)

Techniques: `patch.xor-overlay-keep-ula`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
B2 passed (2026-12-23), beta; 1.1: the level's colours, played on the KS3; 1.2 (52962225): Kempston. Open: 1.2 with a joystick on hardware, B3.

## New features
- New feature: Joystick plays the game's keys (option)

## Snapshot and start (0b)
48K; PC 57 (0x0039); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: thrust.nex: tail at 0x5B0F (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging).
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: does not stop play: the file free-runs into the game's key screen in the simulator (PC is in the ROM interrupt handler over running game code)
- Recording proof: 144/147 chunks of Thrust (1986)(Firebird).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 90% of 322 s). Clash: CLEAR, 7.4% of 16118 frames; see-through: yes (ship wears the scenery's colours).
GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 14373 bytes executed, 917 statically reached instructions never ran; unproven screen writers 0x6CB2, 0x8C4E, 0x8C52, 0xA217, 0xCD96, 0xCDBD.
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop around 0xC350: HALT, erase, draw, other work. 0xE04D is a stroke plotter: A = 0 restores saved bytes from a list (0xE138-0xE155, pointer 0x6D1B); else it walks a direction-coded shape (0xE09C-0xE122), pushes (address, byte) on a private stack (SP = 0xE21E) and ORs the pixel (0xE0F5). Callers 0xC359, 0xC3C8 (A = 3), 0xC470 (erase), 0xCF13.
- observed: collision is read from the screen: before plotting, a set pixel calls 0xE124, which tests BRIGHT of that cell and sets 0x6D18, tested at 0xC351.
- observed: the land scrolls by block copy: 0x9D6C, copiers 0xDA16, 0xDB59, 0xDBC4, 0xDC2F (SP-driven, DI, after an LDIR of 74 edge bytes to 0xDFCA). 0xC4C0 clears attribute rows 22-23 every pass.
- observed: start (simulator): the key list with 'redefine Y/N'; N, the high score table ('press any key to start'), then a key starts. Default keys: A left, S right, I thrust, P fire, M pickup/shield; 1 abort, 2 freeze, 3 start.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): a pass with no scroll waits at 0xC464 HALT, erases shield, ship and tether from their undo lists (0xC46C-0xC474) and draws them again from 0xC351; the pod is erased and drawn before the HALT (0xC452, 0xC457). A pass with a scroll (0xC37A-0xC405) moves the land by 8 pixels, erases the figures by a second plot and draws them new. All is line art plotted straight on the shown screen; each pixel is tested first (0xE124, 0x95C9), and a touch in a BRIGHT cell is the crash; the shots are tested the same way (0xAAB5, 0xAFB2).
- Routine 0xE04D: figure plotter. Evidence: 0xE0F6 LD (HL),A
- Routine 0x88B8: figure plotter. Evidence: 0x89B1 LD (HL),A
- Routine 0x9470: figure plotter. Evidence: 0x958B LD (HL),A
- Routine 0xE138: erase. Evidence: 0xE14D LD (HL),A
- Routine 0xAA9B: figure plotter. Evidence: 0xAABA LD (HL),A
- Routine 0xAB4B: erase. Evidence: 0xAB63 LD (HL),A
- Routine 0xAF7D: figure plotter. Evidence: 0xAFB7 LD (HL),A
- Routine 0x9BE8: rectangle filler. Evidence: 0x9BFA LD (HL),0
- Figures and where their state is, all readable at one moment:
  - ship: angle 0-23 at 0x6D27, stroke shapes from the table 0xD7A0, about 13 x 15; its place from CALL 0x93AA (0x6CFA: 175 - y, 0x6CFB: x), which only reads and writes that word; off while 0x6D18 is not 0.
  - pod: one shape 0x9605 (ring of 11 x 13); on while 0x6CF9 is not 0 and 0x6D19 is 0; place at 0x6D07.
  - shield: one ring 0x8A10 round the ship, 19 across; on while its key is held (0x941B is 0) and the ship is whole. The game draws it every second pass (0x88D2), so it blinks; since 1.1 the sprite does too.
  - the ship's shots: 4 records of 14 bytes at 0xACAD (+0 on, +6 picture, +8 screen address, 8 lines, 64 pictures at 0xD25E-0xD606: a 3 x 3 cross at each place of a cell, cut at the cell's edges).
  - enemy shots: records of 18 bytes at 0x9156, as many as 0x9150 says (+4 on, +0 x, +2 y), a 3 x 3 cross.
- Measured over the whole recording: at most 4 own and 6 enemy shots, never more than 8 together; 34,047 passes take 1 frame, 2,872 take 2 or 3 (scrolls: 2,568). SP at 0xC351 is always 0x604A. At the HALT the pass has used 41,954 T (median) and 67,537 T (99.9 %) of the frame's 69,888.
- Settled at A1: render.composition.xor true (0xE14C XOR E, 0xAFB6 XOR C, erase by toggling what was drawn); hook.updates_visible_image true (0xE0F6 LD (HL),A on the shown screen); screen.gameplay_reads_figure_pixels true (0xAAB5 AND (HL)), so no ULA write may go; render.paints_figure_attributes false (no figure plotter writes 0x5800-0x5AFF); exec.game_reads_r: 0xB779 LD A,R (the random stars), so the hooks give R back; mem.hook_page_slot_free is true for slot 1 at the two hook sites (the handler is the ROM's at 0x0038, slot 0 and the system variables only).
- Design: overlay. The game keeps every write and every test; sprites cover the line art exactly. The hooks read the state above and write nothing in the game's memory. Sites (docs/sites/thrust.json): 0xC351 (ship, pod, shield, and shots that have ended: right after the erase, 15,244 T into the frame at most, before the beam reaches the play area at 19,712 T); 0xC3B0, 0xC3B3, 0xC3DF (the scroll, next line); 0xA81C, 0xAF28, 0xC452 (one of the ship's shots, one enemy shot, the pod: erased, moved and drawn at any beam place).
- The small figures: the hook in front waits until the beam is clear of the figure's lines, the game's routine runs at 28 MHz, the hook behind it sets the sprite, so the beam never finds a picture without its sprite. The hook in front writes the way back over the return address, so the routine meets its own stack. A shot and the pod are shown by their own hooks only, never before the game has drawn them (0xAB16: a hit takes a shot off at once); a shot the land pushes over an edge keeps a sprite on the arm left there. The clip window is the play area, lines 24 to 175.
- The wipe 0x9BE8 is done like the scroll: sprites off, 28 MHz, the original's 658 lines given back (524 without waits).
- The scroll: the copy of the land by one cell takes about 128,000 T, at any beam place, and carries the line ship along: a second ship 8 pixels away for a frame. The hook at 0xC3B0 waits until the beam is under the play area (lines 176-207), the game then copies, erases and draws its figures at 28 MHz and is done before the beam is back; at 0xC3DF the hook waits until the original's own time has passed (a table by the way the land moves, 653-689 lines, 130 more with the pod, 60 more with the shield; on a machine whose screen memory makes no waits, or at a faster clock, a second table, 558-587 lines: the hook times 1,536 bytes of an LDIR on the screen once, at the first wipe before play) and gives the speed back. No sound is made between the two places.
- Hooks: in one Next page at memory slot 1, there only inside a hook, entered through trampolines in a hole of zeros (0xC89C-0xC949) and in the printer buffer (0x5B60-0x5BED), both untouched over the whole recording. The game takes random numbers from ROM bytes (0xB77E by R, 0xC507 by a pointer that walks up from 0), so the ROM it sees is Sinclair's, whole, as alternative ROM image 1 with no byte of the build in it; the start-up's register block sits in a RAM copy at slot 1 until the first hook's way out (the first wipe, before play). The two bytes 0xC8C8 and 0xC8C9 in the trampolines' hole stay zero, and the start-up tail ends before 0x5B5B: 0xB77E reads addresses n * 257.
- Pictures: made at build time from the game's own stroke shapes: 24 ship angles, pod, shield, two shots; lines in the figure's colour, the closed inside black and solid, a black outline round it. 24 x 4 + 4 + 4 + 2 = 106 patterns of 16 x 16 (4-bit), under the 128, so all are loaded at the start and no cache is needed.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xE14C XOR E; design.figures_in_front true: a figure that touches the land is lost, 0xE12E BIT 6,(HL), so it never stands behind it); patch.display-atomic-switch (hook.updates_visible_image true: 0xE0F6 LD (HL),A; one burst after the erase); patch.preserve-r (exec.game_reads_r true: 0xB779 LD A,R); patch.whole-altrom-image (0xB77E reads ROM bytes as random numbers). Rejected: patch.xor-shadow and patch.pixel-ownership (0xAAB5 AND (HL): shots and crash read the figures' own pixels); patch.inbetween-views (the land moves 8 pixels by five copiers and the crash test reads it; a later step).
- Nearest finished game: Cauldron (overlay over an unchanged screen). Difference: every figure's place is in memory, so no plotter is hooked, no list of plots kept.
- Blitter evaluation: not used because one burst is under 20 sprites of 5 bytes a frame (docs/DDMA.md).
- Pace: the HALT keeps the time; a pass's hook costs about 1,200 T of the frame, against a median 27,900 T free; a scroll takes the original's time by the table.
- Default 1: ship, pod, shield, own shots and enemy shots become sprites, solid.
- Default 2: the land, fuel tanks, guns, the pod's stand, the reactor, stars, panel and text stay on the ULA: they stand in their own colour cells and move only with the land.
- Default 3: order, front first: own shots, enemy shots, ship, pod, shield; the shield is a ring, open inside.
- Default 4: ship, pod, shield and own shots in the level's own colour, as the original (1.0: dark white, yellow, cyan, white); enemy shots bright red, their own colour: the danger is told from the player's own shots.
- Default 5: sprites off when the play area is cleared (0x9BE8), between levels, in text screens, with the ship lost.
- See-through effect: yes: the figures are lines with nothing between them and take the colour of the cells they cross (0xE0F5 OR (HL)). Solid by default; the NXC option `Original see-through` shows no sprite, the game's own lines stand (one byte of the hook page, so it goes with the other options), off
- Player colour: game ink 6, bright 0: level 1; by level: yellow, green, cyan, white, red, magenta, the ink of the level's empty cells: byte 0x6CEF, written at 0x9BAF at each start of a level or life (after the wipe), the same in all 34,364 passes of the recording for its level; land cells have it bright (0x6CCD), or 0x40 unlit
- Player figure: frame 13836, 117,101-129,115: the ship, place at 0x6CFA, angle at 0x6D27, turned and driven by the keys (0x9416 reads them)
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures; the figures are single colour. NXC option `No figure outlines`, off: pattern data alone (figpaint)
- Figure holes: the shield is a thin ring, only its line is solid; ship and pod are closed shapes and filled
- Figure mask: ship frame all 1,1-10,13 body: the hull's line is closed at all 24 angles (measured on the shapes); the game leaves the inside open only because it draws lines
- Figure mask: ship frame all 1,1-11,11 body: the same, at the angles between
- Figure mask: ship frame all 1,1-13,10 body: the same, lying on its side
- Figure mask: pod frame all 1,1-9,9 body: a closed ring, a solid ball
- Figure mask: shield frame all 1,1-17,17 hole: a thin ring round the ship, the scenery shows inside it
- Attribute squares: none: no figure writes a colour cell
- Effects: left as the original on the ULA: the tether line (0xB3B0), the ship's and the pod's explosion pieces (0xCF60, 0xD0F8), the sparks of a hit (0x8D72), the reactor's flashes (0x8C51)
- Paint names from the start: RECOLOUR (one table and pattern set per figure), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the land is drawn by the level set-up and the five scroll copiers, the hooks for a later land paint). Paintable: line, inside, outline = entries 1 to 3, 4 to 15 (12) free; 30 pictures, margin round all; the level's colour is written to entry 1 only.
- Controls: the game's own keys (five, the player can redefine them at the start) stay; NXC option `Joystick: keys`, off
- New feature: Kempston joystick: press K on the key screen
- Kempston (1.2): our addition, the original has none (owner, 2026-12-26: "on thrust is it feasible to add a kempston option to the menu and the game?"). The key screen, shown once after loading, has a line `K...KEMPSTON` (in the start picture too: the file starts with that screen drawn): K chooses it and goes on as N. The high score page says `K KEMPSTON OFF` / `ON`: K switches there and stays, every other key starts as before, the joystick's fire (pressed anew) too. Left, right turn, up or button 2 thrusts, fire shoots, down is shield and pick-up; the keys work beside it.
- Kempston, how: the one CALL of the key read (0xC48A) gets another operand only while it is chosen (`choose`); t_keys runs the game's read, then clears the flags 0x9418-0x941C of what the stick holds. A keyboard player runs the game's own bytes and port 0x1F is never read. Left and right at once = no joystick there. NR 0x05 goes to a mode that answers on 0x1F for both connectors, back when switched off: so `Joystick: keys` lives beside it, no double input. In play 0xFA00 on is the game's data.
- Joystick: keys:left=A,right=S,up=I,down=M,fire=P: the keys the file starts with (0x9448, tested in the simulator); up thrusts, down is the shield and the pick-up; a player who redefines the keys keeps to the keyboard
- Pace start: 50-60:N; 300-310:I; 500-505:I
- Pace keys: I,M,S
- Pace pass: 0xC351
- Not covered: levels after the sixth, with them the unlit land (rounds 13 to 24 of the table at 0x6128: 0xCD78 lights it only while the shield is held; flag 0x6CF0 always 0 in the recording). There the original hides whatever crosses an unlit cell, and that default is kept: a quarter of a figure whose cell shows no ink (ink and paper the same colour) gets no sprite. The cell is read to hide only, never for a colour; shown with made-up states in the unit tests.
- Design asks: effects, see-through, outlines, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-23 2 unknown of 5 divergence(s); first: divergence at pass 1, frame 447 not proven timing or fault: the game at 0x9C17 read 0x6048: build 87, original 9A (last written by game code at 0xC350: the chain goes back further)
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 508, (48, 62): look there); h not judged: no figure of the original could be told from its scenery at any moment (6 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator)); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Whole recording on the record's build (43,817 frames, 36,932 redraws, 2,568 scrolls): no failure; the scrolls take 411.8 million T, the original's 411.4.
- Emulators, every video frame: JNext, 2 x 400 with shots, turns and scrolls: every shot in its sprite. OverSpec beside the original from the same states and keys, 860 frames: shots, pod in tow, a shot carried onto the edge, a lost ship and the wipe: every figure whole and in its colour. A dot the original forgets on the last line stays, as there.
- Verify: the recording plays on the original; at every site the build's hook, or the whole routine between two hooks, runs from the same state and must end the same: registers with R, all memory 0x4000-0xFFFF (48 bytes of dead stack apart), the ROM back at slot 1. After every redraw the sprites' lines must be the pixels the game's own plotters drew, figure by figure (a shot's arms that the original cuts at its cell's edges allowed, and counted).
- Raster check: the build plays by itself from states of play, with and without the pod; every line of the play area is looked at when the beam comes to it. A sprite beside its picture, or a picture bare in the land's colour, is a fault. From 29 states over all six levels, five key sets, 29,000 frames: none. It fails without the waits.
- Kempston check: every joystick byte with three sets of keys, 32 sets of keys with two key tables, chosen and not, beside the original's key read (registers with R, all memory); both screens; six NR 0x05 values; four planted faults.
- Unit tests: the original's own plotters beside the sprites at all 24 angles, with and without the pod; made-up states with 33 guns, shots at every edge, unlit land; interrupts inside the hooks; the scroll's time for each way; no line counter.
- Untouched, whole recording (43,817 frames, start path included): 0xC89C-0xC949 (trampolines) and 0x5B60-0x5BFF (more of them) and 0x5B0F-0x5BFF (start-up tail 0x5B0F, 57 bytes; 0x5B0E is the game's level number, so the tail starts after it).
- Screen compared: the hooks write nothing on the ULA screen: every pixel and colour cell stays the game's own
- Blitter evaluation: CPU: 60 bytes a pass in single port writes and 5 a shot or 20 for the pod, below the crossover; patterns (13,568 bytes) go once at the start. The one large move, the game's own copy of the land (4,900 bytes a scroll, 0.06 a frame), ends at 28 MHz inside the border time: a DMA would gain nothing. Whole recording, at 3.5 MHz, waits included: 0xC351 0.78 calls a frame, 2,009 T each, worst 2,489; a ship's shot 3.4 a frame, 456 T (the original 195), worst 7,782; an enemy shot 0.8 a frame, 753 T (831), worst 5,573; the pod 0.78 a frame, 1,207 T (3,311), worst 7,505.
- Default 2: met: the hooks write nothing on the screen; land, tanks, guns, stand, reactor, stars, panel, text and tether are the game's own pixels and colours (memory 0x4000-0xFFFF equal after every hook of the recording)
- Default 3: met: sprite numbers give the order, the higher in front: shield 0-3, pod 4-7, ship 8-11, enemy shots 12-44 (one a gun), own shots 45-48 (asm/thrust_hooks.asm `figures`, `shots`); the game's line art has no order of its own
- Default 4: met: asm `ink` writes entry 1 of ship, pod, shield and own shots from 0x6CEF when it changes, before the beam; no screen cell is read for it. Checked at every redraw, and in rounds 1 to 6 and 13 begun by the build itself against the ink under the ship
- Default 5: met: 0x9BE8 hides all 49 sprites as the picture is wiped, 21 times in the recording, none left on any wiped screen
- Look moment 1: build 5790f146, JNext beside the original, level 1: ship, blinking ring and shot yellow as there, same pass, same place.
- Look moment 2: build 5790f146, levels 2, 3, 5, 6 forced: green, cyan, red, magenta, as there; the pieces of a lost ship are the game's own.
- Look moment 3: build 5790f146, round 13 forced: yellow, the build one pass off, so the ring blinks in the other frame.

## Design changes
- 2026-12-23 B2, second round: the raster check from more states found three more, all real: one arm of an enemy shot bare on the last line when the land takes the shot over the edge; the pod's sprite a frame before its picture when a life begins with it in tow; a sprite's arm over the panel.
- 2026-12-23 B2, after the first pass: a frame-by-frame emulator test found the game's own cross for one frame in 40: the beam came between the drawing and the hook behind it; the same for the pod, shots in a scroll and the wipe. Now each waits for the beam first.
- 2026-12-23 B2: a second time table for a machine without waits on the screen's memory, chosen by a measurement at the first wipe (with the first table alone the simulator gave 0.926).
- 2026-12-23 B1: 0x9264-0x93A9, free in the design, is the gun table of levels 5 and 6.

## Lessons
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.
- [kb lesson.kempston-beside-a-redefine-menu] worked: the joystick goes in behind the game's key read, on its flags, not on the port: redefined keys need no thought, one CALL to change. Sign: a table of ports and bits the player can rewrite
- [local: the colour byte of this game's levels] worked: the figures' colour from the byte the level start writes, not at the wipe: the wipe comes before the byte (0x9A41, 0x9A44), so a hook there has the last level's colour. Sign: a colour that changes by level
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.overlay-scroll-carries-the-figure] failed: the design left the land's scroll alone; the block copy moves the figure's own lines with the land, so for a frame a second line figure stands a cell away from its sprite. Cost: two more hooks. Warning sign: a copier that takes more than a frame under figures that stay on the ULA
- [kb lesson.overlay-scroll-carries-the-figure] worked: wait until the beam is under the play area, let the game's own copy, erase and redraw run at 28 MHz, wait out the original's time after it (a table by direction and by what is drawn): the scroll becomes one step, nothing in the game changes
- [kb lesson.tail-place-needs-no-reader-either] failed: memory called free because 15,000 frames did not touch it was the gun table of the last levels; the count byte in front of it (0x9150, up to 33) said so. Warning sign: zeros right behind a table with a count
- [kb lesson.whole-alt-rom-image] failed: the first builds had a hook page at slot 1 and no alternative ROM, so the game read the Next's own ROM for its random numbers and its interrupt ran there; the shared lesson (Fred, Heartland) named it before the first emulator run. Cost: one B1 rework. Warning sign: LD A,R followed by LD L,A / LD H,A / LD A,(HL)
- [kb lesson.overlay-scroll-carries-the-figure] failed: one sprite update at the frame's top was a frame late for the shots; a hook right behind each drawing was still wrong for one frame in 40, when the beam came between the two. Only a check that looks at each line when the beam is there sees it, from many states: one start hides the rare ones. Cost: a B2 pass on a faulty build, then a failed check. Warning sign: a figure the game draws after the wait, at no fixed beam place
- [local: lesson.original-time-by-running-it says it already and holds its six games, no room for a seventh] failed: a wait for the original's time taken from the recording's T-states holds the 48K's memory waits (160,000 T a scroll against 137,000 T without); 7 percent slow in the simulator. Cost: one precheck. Warning sign: a copy to the screen as the timed code
- [local: this game's main loop has all figure state in memory at one moment] failed: a hook at each of five plotters, as the survey suggested; every figure's place, picture and flag is in memory at one moment, so three plain sites do. Warning sign: a plotter with its undo list on its own stack

## Friction
- reuse: [none: Zombie Calavera Prologue's Patch, twin machine and auto taken as the model, hooklib.NextModel for the Next's side]
- retries: [local: no counted check failed; five rebuilds before the counted B2 check]
- environment: [none: no workaround needed]
- hand-rolled: [local: a state census, a scroll timer and a picture maker, on simrun.play_rzx and the engine's twin]
- scratch: [none: outside the checkout]

## Technique use
- patch.xor-overlay-keep-ula: used (every screen write and test of the game stays)
- patch.display-atomic-switch: used (all sprites in one burst after the erase, before the beam comes)
- patch.whole-altrom-image: used (no byte of the build in it)
- patch.preserve-r: used (R handed back by every hook)
- patch.restore-speed: used (28 MHz in every hook and through the scroll, the caller's speed back)

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.whole-alt-rom-image: helped: Sinclair's ROM whole, no hook byte in it
- lesson.r-address-random-reads-all-memory: helped: no changed byte at an address n * 257

## Stage log
- 2026-12-23 stage B1 (six hooks, engine, whole recording beside the original).
- 2026-12-22 stage A1 (design: overlay from the game's own state, three sites).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage B2 (shots' own hooks, a second time table, record): survey skipped: surveyed at A0, nothing new.
- 2026-12-23 stage B2 (each redraw waits for the beam, raster check, edge arms, pod from its first drawing; counted check passed on the fixed build): survey skipped: surveyed at A0, nothing new.
- 2026-12-26 1.1: ship, pod, shield and own shots in the level's colour, the shield blinks (owner: "Thrust moment 3 is yellow - why have you changed ours to white?").
- 2026-12-26 1.2: Kempston joystick, chosen on the key screen or the high score page.
- 2026-12-27: outline and colours are paint (parts declared); default build as before.
