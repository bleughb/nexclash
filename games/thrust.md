# Thrust (48K, cavern flying ship with thrust, gravity and pod)

Techniques: `patch.xor-overlay-keep-ula`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
B2 passed (2026-12-23), beta. Open: a hardware test (the scroll in one step first), the owner's look, B3. The `Speed revisit` line below comes from the simulator, whose screen memory makes no waits; the emulator's meter, which has them, says 1.00.

## Snapshot and start (0b)
48K; PC 57 (0x0039); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: thrust.nex: tail at 0x5B0F (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: does not stop play: the file free-runs into the game's key screen in the simulator (PC is in the ROM interrupt handler over running game code)
- Recording proof: 144/147 chunks of Thrust (1986)(Firebird).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 90% of 322 s). Clash: CLEAR, 7.4% of 16118 frames; see-through: yes (ship wears the scenery's colours).
GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 14373 bytes executed, 917 statically reached instructions never ran; unproven screen writers 0x6CB2, 0x8C4E, 0x8C52, 0xA217, 0xCD96, 0xCDBD.
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop around 0xC350: HALT (frame wait), erase and draw, then other work. 0xE04D is a stroke plotter for shapes: A = 0 restores the saved bytes from a list (0xE138-0xE155, list pointer 0x6D1B); A not 0 walks a direction-coded shape (0xE09C-0xE122), pushes (address, byte) pairs on a private stack (SP = 0xE21E, interrupts re-enabled) and ORs the pixel (0xE0F5). Callers 0xC359, 0xC3C8 (A = 3), 0xC470 (erase), 0xCF13.
- observed: collision is read from the screen: before plotting, a set pixel calls 0xE124, which tests BRIGHT (bit 6) of that cell's attribute and sets 0x6D18; the main loop tests 0x6D18 at 0xC351. Moving the ship off the screen bitmap removes nothing from the test only if the scenery pixels stay in place; measure it.
- observed: the landscape scrolls by block copy: 0x9D6C dispatches to copiers 0xDA16, 0xDB59, 0xDBC4, 0xDC2F (SP-driven with DI after an LDIR of 74 bytes of edge data to 0xDFCA). 0xC4C0 clears attribute rows 22-23 (0x5AC0, 64 bytes) every pass. 0xB779 runs LD A,R.
- observed: many routines drop return addresses (0x89F8, 0x95EC, 0xB0C6, 0xB726, 0xD80C, 0xE141 reported as stack unwinding) and 96 instruction bytes are self-modified (operand switches); a hook there must jump in and jump out.
- observed: start keys, tested in the simulator from the file: the file opens on the key list with 'redefine Y/N'; N, then the high score table ('press any key to start'), then a key (I) starts the game. Default keys: A left, S right, I thrust, P fire, M pickup/shield; 1 abort, 2 freeze, 3 start. I (thrust) after N starts play and the ship appears.
- settled at A1: the player is the ship; pod, beam, guns, fuel, reactor and shots are the other objects.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): a pass with no scroll waits at 0xC464 HALT, erases shield, ship and tether from their undo lists (0xC46C-0xC474), and draws ship and tether again at once from 0xC351; the pod is erased and drawn before the HALT (0xC452, 0xC455). A pass with a scroll (0xC37A-0xC405) moves the land by 8 pixels, erases ship, shield, tether and pod by a second plot at the old place, and draws them at the new one. Everything is line art plotted pixel by pixel straight on the shown screen; each pixel is tested against the screen first (0xE124, 0x95C9), and a touch in a BRIGHT cell is the crash. The bullets are tested the same way (0xAAB5, 0xAFB2).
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
  - shield: one ring 0x8A10 round the ship, 19 across; on while its key is held (0x941B is 0) and the ship is whole. The game draws it every second pass, so it blinks; the sprite stands still.
  - the ship's shots: 4 records of 14 bytes at 0xACAD (+0 on, +6 picture, +8 screen address, 8 lines, 64 pictures at 0xD25E-0xD606: a 3 x 3 cross at each place of a cell, cut at the cell's edges).
  - enemy shots: records of 18 bytes at 0x9156, as many as 0x9150 says (+4 on, +0 x, +2 y), a 3 x 3 cross.
- Measured over the whole recording (43,815 frames, 36,932 passes, levels 1-6): 24 ship shapes; at most 4 own and 6 enemy shots, never more than 8 together; 34,047 passes take 1 frame, 2,872 take 2 or 3 (scrolls: 2,568). SP at 0xC351 is always 0x604A. Over the first 16,118 frames, at the HALT the pass has used 41,954 T (median), 61,190 T (90 %) and 67,537 T (99.9 %) of the frame's 69,888; 3 of 11,412 passes were late.
- Settled at A1: render.composition.xor true (0xE14C XOR E, 0xAFB6 XOR C, erase by toggling what was drawn); hook.updates_visible_image true (0xE0F6 LD (HL),A on the shown screen); screen.gameplay_reads_figure_pixels true (0xAAB5 AND (HL) tests a shot against every pixel, the ship's too), so no ULA write may go; render.paints_figure_attributes false (no figure plotter writes 0x5800-0x5AFF); exec.game_reads_r: 0xB779 LD A,R (the random stars), so the hooks give R back; mem.hook_page_slot_free is true for slot 1 at the two hook sites (the handler is the ROM's at 0x0038, slot 0 and the system variables only).
- Design: overlay. The game keeps every write and every test; sprites cover the line art exactly. The hooks read the state above and write nothing in the game's memory. Eight sites (docs/sites/thrust.json): 0xC351 (all sprites: right after the erase, 4,888 T into the frame at the median, 15,244 T at most over the whole recording, before the beam reaches the play area at 19,712 T); 0xC3B0, 0xC3B3 and 0xC3DF (the scroll, next line); 0xC3F0 (all sprites, both kinds of shot have moved); 0xA875 and 0xAF28 (one shot moved and drawn, at any beam place: its sprite follows at once, the return address changed so that the routine meets its own stack); 0x9BE8 (the play area is cleared: all off). So the ship no longer blinks when the beam passes between its erase and its draw.
- The scroll: the copy of the land by one cell takes the original about 128,000 T, at any beam place, and carries the line ship along: beside a sprite it would show as a second ship 8 pixels away for a frame. The hook at 0xC3B0 waits until the beam is under the play area (lines 176-207), the game then copies, erases and draws its figures at 28 MHz and is done before the beam is back; at 0xC3DF the hook waits until the original's own time has passed (a table by the way the land moves, 653-689 lines, 130 more with the pod, 60 more with the shield; on a machine whose screen memory makes no waits, or at a faster clock, a second table, 558-587 lines: the hook times 1,536 bytes of an LDIR on the screen once, at the first wipe before play) and gives the speed back. No sound is made between the two places (whole recording). The land moves in one piece instead of tearing.
- Hooks: in one Next page at memory slot 1, there only inside a hook, entered through trampolines in a hole of zeros (0xC89C-0xC948, untouched over the whole recording). The game takes random numbers from ROM bytes (0xB77E by R, 0xC507 by a pointer that walks up from 0), so the ROM it sees is Sinclair's, whole, as alternative ROM image 1 with no byte of the build in it; the start-up's register block sits in a RAM copy at slot 1 until the first hook's way out (the first wipe, before play). The two bytes 0xC8C8 and 0xC8C9 in the trampolines' hole stay zero, and the start-up tail ends before 0x5B5B: 0xB77E reads addresses n * 257.
- Pictures: made at build time from the game's own stroke shapes: 24 ship angles, pod, shield, two shots; lines in the figure's colour, the closed inside black and solid, a black outline round it. 24 x 4 + 4 + 4 + 2 = 106 patterns of 16 x 16 (4-bit), under the 128, so all are loaded at the start and no cache is needed.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xE14C XOR E; design.figures_in_front true: a figure that touches the land is lost, 0xE12E BIT 6,(HL), so it never stands behind it); patch.display-atomic-switch (hook.updates_visible_image true: 0xE0F6 LD (HL),A; one burst after the erase); patch.preserve-r (exec.game_reads_r true: 0xB779 LD A,R); patch.whole-altrom-image (0xB77E reads ROM bytes as random numbers). Rejected: patch.xor-shadow and patch.pixel-ownership (0xAAB5 AND (HL): shots and crash read the figures' own pixels); patch.inbetween-views (the land moves 8 pixels by five copiers and the crash test reads it; a later step).
- Nearest finished game: Cauldron (overlay over an unchanged screen; as in Brian Bloodaxe's design). Differences: every figure's place is in memory, so no plotter is hooked and no list of plots is kept; only 3 sites.
- Blitter evaluation: not used because one burst is under 20 sprites of 5 bytes a frame and the patterns are loaded once at the start (docs/DDMA.md).
- Pace: the HALT keeps the time; a pass's hook costs about 1,200 T of the frame, against a median 27,900 T free; a scroll takes the original's time by the table.
- Default 1: ship, pod, shield, own shots and enemy shots become sprites, solid.
- Default 2: the land, fuel tanks, guns, the pod's stand, the reactor, stars, panel and text stay on the ULA: they stand in their own colour cells and move only with the land.
- Default 3: order, front first: own shots, enemy shots, ship, pod, shield; the shield is a ring, open inside.
- Default 4: one fixed colour per figure type from a table in the build: ship dark white, pod bright yellow, shield bright cyan, own shots bright white, enemy shots bright red. Provisional choices.
- Default 5: sprites off when the play area is cleared (0x9BE8), between levels, in text screens and while the ship is lost.
- See-through effect: yes: the figures are lines with nothing between them and take the colour of the cells they cross (0xE0F5 OR (HL)). Solid by default; the NXC option `Original see-through` shows no sprite, the game's own lines stand (one byte of the hook page, so it goes with the other options), off
- Player colour: dark white
- Player figure: frame 13836, 117,101-129,115: the ship, place at 0x6CFA, angle at 0x6D27, turned and driven by the keys (0x9416 reads them)
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures; the figures are single colour. NXC option `No figure outlines`, off
- Figure holes: the shield is a thin ring, only its line is solid; ship and pod are closed shapes and filled
- Figure mask: ship frame all 1,1-10,13 body: the hull's line is closed at all 24 angles (measured on the shapes); the game leaves the inside open only because it draws lines
- Figure mask: ship frame all 1,1-11,11 body: the same, at the angles between
- Figure mask: ship frame all 1,1-13,10 body: the same, lying on its side
- Figure mask: pod frame all 1,1-9,9 body: a closed ring, a solid ball
- Figure mask: shield frame all 1,1-17,17 hole: a thin ring round the ship, the scenery shows inside it
- Attribute squares: none: no figure writes a colour cell
- Effects: left as the original on the ULA: the tether line (0xB3B0), the ship's and the pod's explosion pieces (0xCF60, 0xD0F8), the sparks of a hit (0x8D72), the reactor's flashes (0x8C51)
- Paint names from the start: RECOLOUR (one table and pattern set per figure), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the land is drawn by the level set-up and the five scroll copiers, the hooks for a later land paint).
- Controls: the game's own keys (five, the player can redefine them at the start) stay; NXC option `Joystick: keys`, off
- Joystick: keys:left=A,right=S,up=I,down=M,fire=P: the keys the file starts with (0x9448, tested in the simulator); up thrusts, down is the shield and the pick-up; a player who redefines the keys keeps to the keyboard
- Pace start: 50-60:N; 300-310:I; 500-505:I
- Pace keys: I,M,S
- Pace pass: 0xC351
- Not covered: levels after the sixth, with them the unlit land (rounds 13 to 24 of the table at 0x6128: 0xCD78 lights it only while the shield is held; flag 0x6CF0 always 0 in the recording). There the original hides whatever crosses an unlit cell, and that default is kept: a quarter of a figure whose cell shows no ink (ink and paper the same colour) gets no sprite. The cell is read to hide only, never for a colour; shown with made-up states in the unit tests.
- Design asks: effects, see-through, outlines, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-22, pace 0.9987 (simulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Divergence advisory: 2026-12-22 2 unknown of 5 divergence(s); first: divergence at pass 1, frame 447 not proven timing or fault: the replay differs and no first cause was found; evidence {'byte': '0x5C78', 'registers': ['R'], 'writer': '0x003E', 'replay_reached_pass': True, 'unused_interrupt_points': 1, 'notes': []} (FOLDER/pace/DIVERGENCE.txt)
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 508, (48, 62): look there); h not judged: no figure of the original could be told from its scenery at any moment (6 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Whole recording on the record's build (43,817 frames, 36,932 redraws, 2,568 scrolls): no failure; the scrolls take 411.8 million T, the original's 411.4.
- Emulator, every video frame of 200 with the land scrolling: sprites never out of step with the screen, none missing for a frame; 2.04 picture changes an update, 2.43 in the original.
- Verify: the recording plays on the original; at each of the eight sites the build's hook runs from the original's own state and must end as the displaced code does: all registers with R, all memory 0x4000-0xFFFF (48 bytes of dead stack apart), the ROM back at slot 1. After every redraw the lines of the sprites must be exactly the pixels the game's own plotters looked at or stored, figure by figure.
- Allowed there, and counted: a shot's arms that the original cuts at the edges of its cell (the sprite is whole); an enemy shot that comes back into the play area, shown one pass before the original draws it; the shield in the passes the original leaves it out (it blinks there, the sprite stands).
- Unit tests, where the recording does not reach: the original's own plotters beside the sprites at all 24 angles, with and without the pod; made-up states with 33 guns, shots at every edge and five colour fields, unlit land among them; an interrupt at places all through the hooks; the scroll's time asked at every eighth of the frame for each way; no line counter.
- Untouched, whole recording (43,817 frames, start path included): 0xC89C-0xC949 (trampolines 0xC89C-0xC948) and 0x5B0F-0x5BFF (start-up tail 0x5B0F, 57 bytes; 0x5B0E is the game's level number, so the tail starts after it).
- Screen compared: the hooks write nothing on the ULA screen: every pixel and colour cell stays the game's own
- Blitter evaluation: CPU: 245 bytes a pass in single port writes (49 sprites of 5 bytes, each worked out on the way out), below the crossover; patterns (13,568 bytes) go once at the start. The one large move is the game's own copy of the land (19 rows of cells, about 4,900 bytes a scroll, 0.06 scrolls a frame): run by its own unrolled LDI at 28 MHz it ends inside the frame's border time, so a DMA would gain nothing the player sees. Measured over the whole recording: 0xC351 0.78 calls a frame, 1,400 T each, worst 2,327 T; 0xC3F0 0.06 a frame, 1,394 T; the scroll hooks are paid from the original's time.
- Default 2: met: the hooks write nothing on the screen; land, tanks, guns, stand, reactor, stars, panel, text and tether are the game's own pixels and colours (memory 0x4000-0xFFFF equal after every hook of the recording)
- Default 3: met: sprite numbers give the order, the higher in front: shield 0-3, pod 4-7, ship 8-11, enemy shots 12-44 (one a gun), own shots 45-48 (asm/thrust_hooks.asm `figures`, `shots`); the game's line art has no order of its own
- Default 4: met: one palette row a kind in the hooks' start-up (`palette`), pixel 1 the line, 2 the inside, 3 the outline; the colour cells are read only to leave a sprite out where they show no ink
- Default 5: met: 0x9BE8 hides all 49 sprites, 21 times in the recording, no sprite left on any wiped screen
- Look moment 1: same place; the ship dark white, solid black inside, in front of the cyan shield ring that is open round it; the enemy shot red at the same place, no second cross beside it; land, fuel tank and panel unchanged.
- Look moment 2: same place; the ship turned to the right, its nose over the ring, which is cut there with one ring pixel left outside the black edge; the sky shows inside the ring; nothing left behind.
- Look moment 3: same place; the ship pointing up inside the whole ring, both in their own colours as before; the land's edge unchanged.
- Look moment 4: same place; the ship turned on, white in the cyan ring; the enemy shot red just above the land, in the same place as the original's; no square round any figure.

## Design changes
- 2026-12-23 B2: R and every register are as the original's at the entry of a shot's own routine too, not only after its hook (the divergence check compares it there).
- 2026-12-23 B2: two more sites. The shots move on the screen while the frame is being shown, their sprites only at its top, so the look's pictures had a second cross in the land's colour 3 pixels beside the red one; now each shot's sprite follows right behind its own drawing.
- 2026-12-23 B2: a second time table for a machine without waits on the screen's memory, chosen by a measurement at the first wipe. With the recording's times alone the emulator's meter gave +0.00 percent (140 updates) and the toolkit's simulator, which has no such waits, 0.926.
- 2026-12-23 B1: six sites instead of three: the copy of the land carries the line ship along, a second ship 8 pixels beside the sprite, so the scroll is done between two pictures and its time given back.
- 2026-12-23 B1: the ship's shot is a cut 3 x 3 cross, not a dot; the shield is 19 pixels across, not 37. Trampolines at 0xC89C. The design's 0x9264-0x93A9 is the gun table of levels 5 and 6 (33 records of 18 bytes from 0x9156), and hooks in the alternative ROM would change the random numbers the game takes from ROM bytes; Sinclair's ROM is the alternative ROM, without a byte of the build.

## Lessons
- [kb lesson.overlay-scroll-carries-the-figure] failed: the design left the land's scroll alone; the block copy moves the figure's own lines with the land, so for a frame a second line figure stands a cell away from its sprite. Cost: two more hooks. Warning sign: a copier that takes more than a frame under figures that stay on the ULA
- [kb lesson.overlay-scroll-carries-the-figure] worked: wait until the beam is under the play area, let the game's own copy, erase and redraw run at 28 MHz, wait out the original's time after it (a table by direction and by what is drawn): the scroll becomes one step, nothing in the game changes
- [kb lesson.tail-place-needs-no-reader-either] failed: memory called free because 15,000 frames did not touch it was the gun table of the last levels; the count byte in front of it (0x9150, up to 33) said so. Cost: none, found before the build. Warning sign: zeros right behind a table with a count
- [kb lesson.whole-alt-rom-image] failed: the first builds had a hook page at slot 1 and no alternative ROM, so the game read the Next's own ROM for its random numbers and its interrupt ran there; the shared lesson (Fred, Heartland) named it before the first emulator run. Cost: one B1 rework. Warning sign: LD A,R followed by LD L,A / LD H,A / LD A,(HL)
- [kb lesson.overlay-scroll-carries-the-figure] failed: one sprite update at the frame's top was right for the ship and one frame late for the shots, which the game moves later in the frame; the pixel check compared at the one moment where both agree and passed the whole recording; the agent's look at the precheck pictures found it. Cost: one rebuild. Warning sign: figures drawn at different places of the loop
- [local: the time table of this game's scroll] failed: a table by direction alone gave 9 percent too little over the whole recording; erase and redraw take 2.5 times as long with the pod on its line. Cost: one long run. Warning sign: a median taken over the first levels
- [kb lesson.original-time-by-running-it] failed: a wait for the original's time taken from the recording's T-states holds the 48K's memory waits (160,000 T a scroll against 137,000 T without); right on a real machine and in the emulator, 7 percent slow in the simulator. Cost: one precheck. Warning sign: a copy to the screen as the timed code
- [local: this game's main loop has all figure state in memory at one moment] failed: the survey's plot routines suggested a hook at each of five plotters with private stacks and rewritten code; reading the main loop showed that every figure's place, picture and on / off flag is in memory at one moment, so three plain sites are enough. Cost: none. Warning sign: a plotter that keeps its undo list on its own stack
- [local: this game's wait and its use of the frame] worked: the time in the frame at the game's own HALT, taken over the whole replay, gives the free time of every pass and shows which tenth of a percent is at risk

## Friction
- reuse: [none: Zombie Calavera Prologue's Patch, twin machine and auto taken as the model, hooklib.NextModel for the Next's side]
- retries: [local: no counted check failed; five rebuilds before the counted B2 check: time table, ROM bytes, shots' own hooks, R and the other registers at their entry]
- environment: [none: no environment workaround was needed]
- hand-rolled: [local: a census of the state at six places over the whole recording, a scroll timer and a picture maker, on simrun.play_rzx and the engine's twin]
- scratch: [none: scratch scripts stayed outside the checkout]

## Technique use
- patch.xor-overlay-keep-ula: used (every screen write and test of the game stays)
- patch.display-atomic-switch: used (all sprites in one burst after the erase, before the beam comes)
- patch.whole-altrom-image: used (no byte of the build in it)
- patch.preserve-r: used (R handed back by every hook)
- patch.restore-speed: used (28 MHz in every hook and through the scroll, the caller's speed back)

## Lesson use
- lesson.whole-alt-rom-image: helped: Sinclair's ROM whole, no hook byte in it
- lesson.r-address-random-reads-all-memory: helped: no changed byte at an address n * 257

## Stage log
- 2026-12-23 stage B1 (six hooks, engine, whole recording beside the original).
- 2026-12-22 stage A1 (design: overlay from the game's own state, three sites).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage B2 (shots' own hooks, a second time table, record): survey skipped: surveyed at A0, nothing new.
