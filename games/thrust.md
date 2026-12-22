# Thrust (48K, cavern flying ship with thrust, gravity and pod)

## Next session
Stage: A1 (design) closes with this check; B1 (the hooks) is open. Inputs: thrust.z80 sha256 4bf1b1c93b9c, thrust.rzx sha256 a63e6d2fe66e, 16118 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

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
- observed: the survey's loader-snapshot warning does not hold for behaviour: the file free-runs straight into the game's key screen (simulator); PC 0x0039 is the ROM interrupt handler over running game code.
- inferred: the player is the ship (one figure, centre of the play area, drawn by 0xE04D with A = 3); the tethered pod and beam come from 0xB3B0; guns, fuel, the reactor and bullets are other objects (drawn by routines in 0x88B8-0x9C13 and the 0xCE0E block copies).
- settled at A1 (Patch plan): the plotter and the record of every moving figure. Open for B1: the measured interrupt-handler footprint (741 instructions) cannot be the ROM handler alone and is probably a trace artefact of the private stacks; verify before placing hooks or a tail (tail candidate 0x5B0F).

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
  - shield: one ring 0x8A10 round the ship, about 37 across; on while its key is held (0x941B is 0) and the ship is whole. The game draws it every second pass, so it blinks; the sprite stands still.
  - the ship's shots: 4 records of 14 bytes at 0xACAD (+0 on, +6 picture, +8 screen address, 8 lines, 64 pictures at 0xD25E-0xD606 which are one dot at 64 places).
  - enemy shots: records of 18 bytes at 0x9156, as many as 0x9150 says (+4 on, +0 x, +2 y), a 3 x 3 cross.
- Measured over the whole recording (43,815 frames, 36,932 passes, levels 1-6): 24 ship shapes; at most 4 own and 6 enemy shots, never more than 8 together; 34,047 passes take 1 frame, 2,872 take 2 or 3 (scrolls: 2,568). SP at 0xC351 is always 0x604A. Over the first 16,118 frames, at the HALT the pass has used 41,954 T (median), 61,190 T (90 %) and 67,537 T (99.9 %) of the frame's 69,888; 3 of 11,412 passes were late.
- Settled at A1: render.composition.xor true (0xE14C XOR E, 0xAFB6 XOR C, erase by toggling what was drawn); hook.updates_visible_image true (0xE0F6 LD (HL),A on the shown screen); screen.gameplay_reads_figure_pixels true (0xAAB5 AND (HL) tests a shot against every pixel, the ship's too), so no ULA write may go; render.paints_figure_attributes false (no figure plotter writes 0x5800-0x5AFF); exec.game_reads_r: 0xB779 LD A,R (the random stars), so the hooks give R back; mem.hook_page_slot_free is true for slot 1 at the two hook sites (the handler is the ROM's at 0x0038, slot 0 and the system variables only).
- Design: overlay. The game keeps every write and every test; sprites cover the line art exactly. One routine reads the state above and sets all sprites in one burst. It is called at two sites, no more: 0xC351 (3A 18 6D, LD A,(0x6D18)), reached right after the erase, at 4,888 T into the frame (median) and 12,106 T at most, before the beam reaches the play area at about 19,700 T; and 0xC3C8 (CD 4D E0, CALL 0xE04D) in the scroll pass, when the land has moved. All sprites go off at 0x9BE8 (the play area is cleared). So the ship no longer blinks when the beam passes between its erase and its draw.
- Pictures: made at build time by the game's own plotters on an empty screen: 24 ship angles, pod, shield, one dot, one cross; lines in the figure's colour, the closed inside black and solid, a black outline round it. At most 24 x 4 + 1 + 9 + 2 = 108 patterns of 16 x 16 (4-bit), under the 128, so all are loaded at the start and no cache is needed.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xE14C XOR E; design.figures_in_front true: a figure that touches the land is lost, 0xE12E BIT 6,(HL), so it never stands behind it); patch.display-atomic-switch (hook.updates_visible_image true: 0xE0F6 LD (HL),A; one burst after the erase); patch.preserve-r (exec.game_reads_r true: 0xB779 LD A,R). Rejected: patch.xor-shadow and patch.pixel-ownership (0xAAB5 AND (HL): shots and crash read the figures' own pixels); patch.scratch-redirect (no buffer); patch.figure-glide (the ship moves every frame already); patch.inbetween-views (the land moves in steps of 8 pixels by five copiers and the crash test reads it; a later step, not this version); patch.attribute-shadow (no figure paints a cell).
- Nearest finished game: Cauldron (overlay over an unchanged screen; as in Brian Bloodaxe's design). Differences: every figure's place is in memory, so no plotter is hooked and no list of plots is kept; only 3 sites.
- Blitter evaluation: not used because one burst is under 20 sprites of 5 bytes a frame and the patterns are loaded once at the start (docs/DDMA.md).
- Pace: the HALT keeps the time; the burst costs under 1,000 T of the frame's 3.5 MHz time at 28 MHz, against a median 27,900 T free. Only the 0.1 % of passes with under 2,400 T left could slip a frame. Expected 0.99 or more; if not, the ship's own plotter runs at 28 MHz (0xE04D, 9,192 T a call, twice a pass).
- Default 1: ship, pod, shield, own shots and enemy shots become sprites, solid.
- Default 2: the land, fuel tanks, guns, the pod's stand, the reactor, stars, panel and text stay on the ULA: they stand in their own colour cells and move only with the land.
- Default 3: order, front first: own shots, enemy shots, ship, pod, shield; the shield is a ring, open inside.
- Default 4: one fixed colour per figure type from a table in the build: ship dark white, pod bright yellow, shield bright cyan, own shots bright white, enemy shots bright red. Provisional choices.
- Default 5: sprites off when the play area is cleared (0x9BE8), between levels, in text screens and while the ship is lost.
- See-through effect: yes: the figures are lines with nothing between them and take the colour of the cells they cross (0xE0F5 OR (HL)). Solid by default; the NXC option `Original see-through` leaves the inside open, off
- Player colour: dark white
- Player figure: frame 13836, 117,101-129,115: the ship, place at 0x6CFA, angle at 0x6D27, turned and driven by the keys (0x9416 reads them)
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all figures; the figures are single colour. NXC option `No figure outlines`, off
- Figure holes: the shield is a thin ring, only its line is solid; ship and pod are closed shapes and filled
- Attribute squares: none: no figure writes a colour cell
- Effects: left as the original on the ULA: the tether line (0xB3B0), the ship's and the pod's explosion pieces (0xCF60, 0xD0F8), the sparks of a hit (0x8D72), the reactor's flashes (0x8C51)
- Paint names from the start: RECOLOUR (one table and pattern set per figure), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the land is drawn by the level set-up and the five scroll copiers, the hooks for a later land paint).
- Controls: the game's own keys (five, the player can redefine them at the start) stay; NXC option `Joystick to keys` by the patch route for the game's one key reader (0x9438 IN A,(C)), off.
- Pace start: 50-60:N; 300-310:I; 500-505:I
- Pace keys: I
- Pace pass: 0xC351
- Not covered: levels after the sixth, with them the land that is black until something lights it (0xCD78, flag 0x6CF0 always 0 here). There the sprites follow the original: hidden while the cells under them have black ink on black, read to hide only, never for a colour.
- Design asks: effects, see-through, outlines, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [doc docs/stages/A0.md §Steps] failed: the survey's plot routines suggested a hook at each of five plotters with private stacks and rewritten code; reading the main loop showed that every figure's place, picture and on / off flag is in memory at one moment, so three plain sites are enough. Cost: none. Warning sign: a plotter that keeps its undo list on its own stack
- [local: this game's wait and its use of the frame] worked: the time in the frame at the game's own HALT, taken over the whole replay, gives the free time of every pass and shows which tenth of a percent is at risk

## Friction
- reuse: [none: nothing to reuse from a survey of an unknown engine]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no environment workaround was needed]
- hand-rolled: [none: a scratch key-schedule screen render outside the checkout]
- scratch: [none: scratch scripts stayed outside the checkout and are dropped]

## Technique use
- [none: no card or probe was used in this survey stage]

## Lesson use
- [none: no shared lesson was read beyond the survey digest]

## Stage log
- 2026-12-22 stage A1 (design: overlay from the game's own state, three sites).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
