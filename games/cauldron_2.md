# Cauldron II: The Pumpkin Strikes Back (Palace Software, 1986, 48K)

Techniques: `patch.xor-overlay-keep-ula`, `patch.attribute-shadow`, `patch.display-atomic-switch`, `detect.gameplay-screen-readers`, `patch.whole-altrom-image`, `patch.restore-speed`, `detect.pacing-structure`, `verify.update-locked-pace`, `verify.frame-layer-capture`

## Next session
Stage: 4 (hardware + colours)   State: 1.0 built, verified and stamped 2026-11-30; test copy in
"/home/jon/nxc-test/Cauldron II 1.0 test"; not on hardware
Inputs (private, nexclash-upstream/reference-local/cauldron_2): cauldron2-start.z80, cauldron2.rzx,
cauldron2-play.rzx, cauldron2-gameover.rzx, the TOSEC .tap and .pok (MD5s in docs/records/cauldron_2.json)
Branch: add-cauldron-2   Commit: the maintainer's   Checks: selftest --game cauldron_2 --verify --stamp, doccheck,
JNext pace / flicker / soak
Pending user answers: the figure colours (a proposal: "/home/jon/nxc-test/Cauldron II colours"); the panel left as
the game draws it
Start with: the owner's notes from the test copy
Read: "Design", "Colours", "Verification", "Hardware checklist" below
Open: hardware; the colour proposal; the room fade (0xD040) in no recording; pace +0.72%

## Inputs and the original release
- Target: `Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software).tap` (TOSEC, Palace's own loader), MD5
  96a4417aac819d1c40b4ee70280fc506, ZXDB 851. BASIC CLEAR 24575, a 19-byte loader (LD IX,0x3C18 / LD DE,0xC1CF /
  CALL 0x0556 / JP 0xCBD4) and one headerless 49,541-byte block from 0x3C18: screen, code and data. The loading
  picture is the block's bytes at 0x4000 (.tap offset 1149).
- Start: cauldron2-start.z80 (MD5 8c6aaadb35bb9811ea5ecf0a4d4325bf), cauldron2.rzx's start state at the title. Its
  game body equals the tape's block; 42 game bytes are run-time state and the BASIC is the cassette-maker loader's
  (the .nxc carries 766 bytes, 43,409 come from the player's tape).
- Recordings: cauldron2.rzx (MD5 af6ab07c3967fd824266bb497c59ad94): a whole game to the WELL DONE screen; it desyncs
  at frame 65,952. cauldron2-play.rzx (MD5 2f95c1656fa5f1af6f10657ec263d7d0) is its replayable part (the same snapshot
  and input, frames 1-65,951; same end state): the record verifies that one. cauldron2-gameover.rzx (MD5
  35c33c1943893580700807fbdfbd1eef, machine-played 2026-11-30, run folder mkgo.py): from cauldron2.rzx frame 48,300
  with the lives set to 0: the death, GAME OVER and its message, the title, a new game and play. OverSpec preview:
  ~/.local/share/overspec/previews/851.rzx (frames 3,740-4,799 of it, play; checked with OverSpec's preview worker).
- No high-score table (the game over shows the score and returns to the title).

## Rendering model (survey over 65,951 frames, run folder cauldron_2_survey)
- A plot: CALL 0xE047 shifts graphic A (table 0xE996: bytes a row, rows, address; 155 graphics) into a buffer
  (0x5EA1 / 0x5F6B), then 0xDF6A XORs it at (2E, D) and XORs each attribute cell of its box with 0xEC06 + A, or
  0xDEE2 goes to 0xDF6A through 0xDF5E (E - 12) when (24022) > 1, else draws clipped (0xDEF2): columns off the
  screen skipped, rows above 32 and below 191 into a dummy at 0x61A3 (row table 0xE633), no attribute XOR.
- The attribute XOR on the empty play area (0x46, bright yellow on black) is each figure's colour; elsewhere it is
  the colour clash. Graphics with value 0 take the cell's ink.
- Readers: collision code reads pixels (0xD6A2, 0xD753) and, through 0xDFEE, attributes against nine solid colours at
  0xE1D0: painted cells count. Writers besides the plotters: tiles 0xD4C0 (rooms, text), the room clear 0xD3C5, the
  room's attribute copy 0xD4E3, the screen clear 0xCF5F, the new game's clears (0xD2AB, 0xD298), the room fade
  0xD040 (clears the play area; reached by the 78 exits the room table 0xF80A marks with bit 7; in no recording).
- Panel: the lives (graphic 1, y 19), collected ingredients (146-152 at y 0) and the corner hags (53-58, y 13) are
  plotted into the panel by the plain plotter.
- Pacing: no frame wait in the main loop 0xCCCE (an update is its CPU time, about 5.5 frames); IM 2 at 0xE140 plays
  the beeper there; 0xE047 shifts with interrupts off (23% of the time).
- Free memory: 0x61E3-0x652B untouched in the whole recording and named by no code (the start-up tail at 0x6200).

## Design (standing decisions; no owner round)
- Overlay (card patch.xor-overlay-keep-ula): every ULA write stays. A plot toggles the key (graphic, sprite X, y): a
  draw's sprites shown at the plot's entry, an erase's hidden after its body. The room clear, the screen clear and the
  room fade forget every figure.
- Attributes (card patch.attribute-shadow, delta form): the attribute XOR goes into a 768-byte delta in the work page;
  0xDFEE returns screen XOR delta. Cells past 0x5AFF are the game's memory and XORed there, as the original.
- The panel (plain plotter at y < 32) stays the game's own drawing, its attribute XOR on the screen: the lives,
  ingredients and hags keep the panel's look. Sprites are clipped to lines 32-191, as the clipped plotter.
- A plain plot running past column 31 wraps its last bytes into other screen lines (62 pixels in the whole
  recording): they stay on the screen, as the original's.
- Not changed: logic, pace, sound, the panel, the menus and text.

## Colours (a proposal: /home/jon/nxc-test/Cauldron II colours)
Each figure kind one colour, nexclash/cauldron_2.KINDS:
- the game's own (17 kinds with an attribute value: its colour on the empty play area, e.g. the hand magenta, the
  spiky and the hunchback cyan, the hammer red);
- Cauldron's painted colours (colour round 2026-11-27) carried per pixel to the 14 graphics whose bitmap matches a
  painted Cauldron image (exact, mirrored, or 1-3 pixels apart): the pumpkin (0, 1, 3, 5, 14), sparkles (16, 19), a
  star burst (28), the bats (44-46), the ghosts (117, 118), the broom (128); the rest of those kinds in the
  painting's main colour; docs/profiles/cauldron_2_colours.json (Cauldron's default pixels take that image's v1.1 ink).
  The ghost is bright white in the game; Cauldron's painting makes it cyan.
- a proposal where the game gives none: skeleton bright white, frog head bright magenta, drips bright cyan, spider
  bright red, worm red, caterpillar green, mouse white, spark bright white, arrow and ingredients bright yellow, bolt
  bright white.
No outlines. Recolour: `python nexclash.py recolour cauldron2-start_sprites.nex PAINTED.png`; sheets:
`python -m nexclash.cauldron_2 sheet START.z80 PREFIX` (every graphic, not only those a recording reached).

## Build (asm/cauldron_2_hooks.asm, nexclash/cauldron_2.py, nexclash/cauldron_2_verify.py)
| Site | Original | Hook | What |
|---|---|---|---|
| 0xDF6A | PUSH AF / HL / DE | e_plot | key, draw shown; panel plots flagged |
| 0xDFA3 | LD HL,0xEC06 | e_attr | attribute XOR into the delta (panel: the screen); erase hidden |
| 0xDEF2 | POP AF / PUSH IX | e_clip | key, draw shown |
| 0xDF59 | POP AF / POP DE / POP IX | e_clipx | erase hidden |
| 0xDFEE | LD A,H / SRL A | e_rd | screen XOR delta, flags as the original |
| 0xD3C5 | LD HL,22656 | e_room | the clear runs, then every figure forgotten |
| 0xCF5F | LD HL,23296 | e_cls | the same |
| 0xD051 | CALL 0xD8B0 | e_fade | every figure forgotten, then the call |
- Hooks 1,007 bytes in alt ROM image 1 at 0x386E (whole Sinclair image); the plot hooks at 28 MHz with the caller's
  speed on the stack, 0xDFEE at the caller's speed. Work page 26 (bank 13) at MMU slot 5, pattern pages 28-37 (banks
  14-18) at slot 4, only inside the hooks (the interrupt routine never touches slots 1 and 3-5).
- Patterns: 474 4-bit 16x16 patterns (260 pairs) built from the 155 graphics in their colours. Pattern RAM is a
  cache of graphics (64 slot pairs); when it runs out every graphic no figure uses gives its slots back (1,981 pair
  uploads in the whole recording; CPU OTIR at 28 MHz).
- DMA / DDMA (docs/DDMA.md): evaluated, not used. The only transfer is a pattern pair on a graphic's first draw
  (0.03 a frame in the recording, about 5,400 T at 28 MHz each); a DMA upload would save under 0.1% of frame time and
  needs writable hook RAM for its program. The CPU path is the only path (no blitter, no core gating needed).
- Figure table: 16 entries, sprites 6i to 6i+5; full: the table starts again (never in the recordings).
- Start-up tail at 0x6200 (never read before written: ROM paths). NEXLOAD loses 0x5B00-0x5BFF: the game writes
  0x5B00-0x5B7F before reading it, 0x5B80-0x5BFF is never touched.

## Feasibility
- Pacing (card detect.pacing-structure): unlocked, an update is its CPU time; hook time is slowdown. Hook work runs at
  28 MHz, the plot bodies at the caller's speed: measured +0.72%.
- Dependencies (card detect.gameplay-screen-readers): the collision code reads figure pixels and painted attributes,
  so the ULA pixels stay and the attributes go through the delta.

## Verification
- Differential (nexclash/cauldron_2_verify.py): at every plot, clipped plot, attribute read, room clear, screen clear
  and room fade the original and the build run from the same state to the caller's return: registers but R, memory,
  the work page's delta against a model delta (each plot's own attribute change, other writers set it to 0), and after
  each plot the sprites it wrote against the pixels the original changed, each in its colour; the whole sprite layer
  every 500 frames. Screen writers outside the hooks are traced: a pixel write into a live figure or an attribute write
  into a painted cell fails the run.

| Recording | Frames | Plots (clipped) | Panel plots | Room / screen clears | Attribute reads | Sprite pixels | Failures |
|---|---:|---:|---:|---:|---:|---:|---:|
| cauldron2-play.rzx | 65,951 | 77,842 (39,380) | 76 | 334 / 3 | 5,164 | 3,031,640 | 0 |
| cauldron2-gameover.rzx | 4,811 | 1,485 (601) | 68 | 7 / 4 | 139 | 48,151 | 0 |

- Lowest SP in a hook 0xFFC0 (the IM 2 table ends at 0xFF00; the handler takes 26 bytes); figure table never full.
- Unit cases: all 155 graphics on both plotters at the screen edges and the four CPU speeds (1,085 cases, 102,970
  sprite pixels), the attribute XOR past 0x5AFF, panel plots, a full table, the pattern cache running out (80
  graphics), the attribute read with a delta (40 cells), the three clears with 16 figures shown.
- Negative controls, 12 of 12 caught: erase never hides (both plotters), delta row wrong, the read ignores the delta,
  the clears forget nothing, an erase taken for a draw, a draw never shown, upload skipped, sprites at y 0, hidden
  sprites stay shown, speed left at 28 MHz, the read site not applied.
- ROM paths: no ROM byte the game runs differs (36 read by the interrupt routine); the tail never read before written.
- Stamped: `selftest.py --game cauldron_2 --verify --stamp` (record docs/records/cauldron_2.json).

## Results
Plain cauldron2-start.nex 1f6c4364e2ae2f2f4fedd483194cd77e, sprites cauldron2-start_sprites.nex
7a506fdcc4c5de00f6523009fd58f313 (DivMMC automap off at start). Rebuild: `python nexclash.py auto
cauldron2-start.z80` (the tape beside it for the .nxc check); the .nxc: `python -m nexclash.cauldron_2 nxc START.z80
TAPE.tap SPRITES.nex OUT.nxc`.

## Pace
JNext 1.1.104 headless, plain .nex control, probe 0xCCCE, Interface II keys keyed to updates, seed 1 (profile
c2pace.json in the run folder), build ca63747d (7a506fdc without automap off):
- pace +0.72% over 600 updates in lockstep (quiet +0.49%, busy +0.59%); hook time 0.71% of the time; interrupts
  37.24 against 36.88 a second; interrupts off 23.2% in both; longest gap 79.9 ms in both.
- flicker, frames 2000-2299: 0 out of step, 0 vanished, 0 one-frame transients; warns 3.08 picture changes a game
  update against the original's 2.45 (a draw's show and an erase's hide are separate switches).
- soak, 15 emulated minutes each: no freeze, loop or crash; both played to game over and waited at the title.

## Cheats (all off; the menu holds four)
| Menu | Bytes (bank 0) | Proof |
|---|---|---|
| Infinite lives (archive) | 0xCEEE DEC A -> NOP | the lives store keeps its value (intake replay from frame 48,300: lives 6 kept) |
| Immunity (archive) | 0xDCFB LD A,0 -> RET, 0xE0F2 LD (DE),A -> LD A,(DE) | the death routine returns, magic never goes down; both writes needed (the underflow branch calls the death routine itself) |
| Free spells (new) | 0xCFE1 CALL 0xE0E0 -> 3 NOPs | a shot no longer costs 1% magic: recording replay, 34 shots and 0 magic taken by them, contacts still 8% |
| No ingredients needed (new) | 0xDDEE JP NZ,0xDCFB -> 3 NOPs | the witch kills a pumpkin without all seven ingredients (0xDDDA): with one taken out of the inventory at frame 65,700 the recording dies at the witch without it and wins with it |
The archive's third entry (52133 = 0) and the second write of its Infinite lives change a table byte the game never
reads: left out. Prior publication of the two new cheats: none found in the archive.

## NXC and test copy
`Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software).nxc`: the TOSEC TAP, the start state carried
(766 bytes), the loading picture from the player's tape while patching (build_screen 1149), the four cheats; all 16
selections rebuild their builds byte for byte. 29,094 bytes, MD5 a16e5c727f6472a1de7cf1c539bd282f (from the auto
sprite build 7a506fdc). Test copy: /home/jon/nxc-test/Cauldron II 1.0 test (the .nxc, the .tap, the .nfo, README.txt,
OverSpec captures from the nxc menu: menu, the loading picture while patching, title, play).

## Hardware checklist
The loading picture while patching; the menu and its four cheats; the title, 2 (Interface II) or 1 (Kempston) and
fire; the pumpkin and every figure in its colour over platforms, pillars and stairs, no cell-colour boxes; figures
entering from the screen's sides and the top of the play area clipped as the original; the panel (lives, ingredients,
hags) as the original; collisions with coloured platforms as the original (the attribute delta); room changes leave no
sprite behind; losing a life, GAME OVER, the title, a second game; the witch and WELL DONE; beeper sound effects;
speed against the original; a special room exit (the room fade) if one is found.

## Open
- The figure colours are a proposal (the owner's to change; the sheet shows each kind beside the original).
- The room fade (0xD040) is in no recording: unit case only (16 figures shown, forgotten, the delta cleared).
- Pace +0.72% (hook time); the hooks could be made cheaper (the table search, the per-cell sprite writes).
- The interrupt routine plays beeper effects; one that lands inside a 28 MHz hook section (0.71% of the time) runs at
  28 MHz: listen for a clipped effect on hardware.

## Lessons
- [local: Cauldron II plotters] The clipped plotter clips rows to the play area through its row table (rows above 32
  go to a dummy buffer); the sprite clip window has to match, and the panel's plots stay on the screen.
- [local: Cauldron II attributes] An attribute XOR plotter whose colours the collision code reads: a delta (screen
  XOR delta = the original) needs only the one reader hooked and the clears to zero it.
- [card patch.xor-overlay-keep-ula §Failure lookup] A room clear that forgets every figure must spare the panel's own
  plots, or the lives' later erase shows a pumpkin instead of removing one: the panel left as the game's drawing.
- [kb lesson.screen-writers-beyond-the-recording: the PLAYBOOK and the overlay card are at their size budgets] A rare screen writer found by searching the code for
  screen addresses (the room fade 0xD040), not by the survey's writers list, which only names what the recording ran.
- [deferred Open: reconsider when the owner asks for the original pace exactly] +0.72% from hook time in an unlocked
  game.

## Friction
- reuse: [local: Finders Keepers' verifier shape and Impossamole's Next model followed]
- retries: [local: the panel rule and the clear rule took three full runs to settle]
- environment: [local: the JNext card path in older run notes no longer exists; ~/.jnext/sdcard/cspect-next-1gb-fixed.img]
- hand-rolled: [local: census, colour carry and machine-play scripts in the run folder]
- scratch: [local: run folder pilot/runs/cauldron_2]

## Technique use
- patch.xor-overlay-keep-ula: used (keys toggled by plots; clears forget)
- patch.attribute-shadow: used in a delta form (one reader)
- patch.display-atomic-switch: used (draw shown at entry, erase hidden after the body)
- detect.gameplay-screen-readers: helped (the survey's readers list)
- patch.whole-altrom-image: used (Sinclair's ROM as the image, hooks at 0x386E)
- patch.restore-speed: used (the caller's speed on the stack)
- verify.update-locked-pace: used (+0.72%, lockstep to 600 updates)
- verify.frame-layer-capture: used (300 fields, no out-of-step or vanished frames)

## Stage log
- 2026-11-30, stages 0 (survey on the whole recording) to 3, about three hours, roughly 230 tool calls, no owner
  rounds. New engine, game-over recording, verify and stamp, cheats, .nxc, test copy, colour proposal.
