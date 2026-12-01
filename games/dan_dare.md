# Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - engine `dan_dare`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.behind-scenery`, `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`, `patch.display-atomic-switch`

## Next session
Stage: 3 (prove + deliver)   State: 2026-12-01 test copy 1.0 with the owner
Inputs: reference-local/dan_dare (the TOSEC .z80 and .tzx, dandare.rzx, the archive .pok); MD5s below
Branch: add-dan-dare   Commit: the branch head   Checks: see Results
Pending user answers: the colour proposal (~/nxc-test/Dan Dare colours); the Mekon unseen in play
Start with: the owner's notes on ~/nxc-test/Dan Dare 1.0 test, then the pull request
Read: "Design", "Results", "Cheats", "Open"
Open: see "Open"

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Dan Dare - Pilot of the Future (1986)(Virgin Games).z80 (TOSEC Games [Z80]; the build's start and the .nxc's target: the tape loaded, BASIC line 40 `IF INKEY$=""`) | 42,412 | b9326752759da57c7336b7ef0e218612 |
| Dan Dare - Pilot of the Future (1986)(Virgin Games).tzx (TOSEC Games [TZX], the same release; two turbo blocks) | 47,843 | 28e10ee813efcede5c3694cce483482d |
| dandare.rzx (intake recording, from the title after the game's own start-up: 70,873 frames, sectors 1-3, the getaway at ~67,700, the high-score entry) | 154,572 | d10d3bc1003d759fb10c005cb8064cfd |
| Dan Dare - Pilot of the Future (1986)(Virgin Games).tap (reference folder: a LATER build, the re-releases' code, 18 bytes longer from 39,284; not a target) | 47,114 | 9a7caf190348d2a4e8ce45e3efb45fa5 |

## Facts (disassembly + rzx.trace censuses; scripts in the pilot notes runs/dan_dare/scripts)
- Main loop 0x9CD2-0x9D13 (40146-40211): logic, the wall guns 0xAD7D, their shots 0xAE33 (CALL at 0x9CEB), Dan
  0x9DEA (HALT at 0x9ECF, then his compositor call), HALT 0x9CFA, enemy 1 0xA308, HALT 0x9D04, enemy 2 0xBE8C: three
  HALTs a loop, each figure drawn right after its own HALT (racing the beam). Interrupts on (IM 2, handler 0xB619).
- The compositor 0xAF37 (A = 0: erase only) / 0xAF3A (A = 255: erase and draw), reached by CALL and by JP (0xA40A,
  0xBF42, 0xBFD9). Records at IX = 0xC011 (Dan), 0xC03B, 0xC065, 42 bytes: +1 y of the feet, +2 x byte, +3 type,
  +15..+20 the column masks, +21.. last update's copy. Type table 0xCF00 (4 bytes: graphics lo, hi - 209, width in
  bytes, lines). Mask: 0xB178 takes bit 7 of the cell map 0x5C00 (scenery in front) for each column of each character
  row from the top line; a set bit skips that byte column in both passes (the game's depth rule).
- Passes: erase 0xB03E (AND NOT the old shape with the old mask), draw 0xB096 (OR), interleaved row by row; one
  `LD (HL),A` per byte column (45133-45173, 45220-45256). Every other register effect is mask and pointer work; A is
  reloaded after each store.
- Ink forcing 0xA8D8 (43160, after the compositor when IX+14 bit 1 is clear): ONLY types 7, 39, 41, 12 (green) and
  6, 40, 42, 11 (white) get their cells' ink forced (lists 0xC1B9, 0xC1BE); every other figure takes the ink of the
  cells it crosses. The intake's "every figure forced green" is wrong: the figures look green because most scenery
  ink is green. 536 forcings (5,951 cells) in 20,000 frames.
- The game mirrors a type's graphics in place when a figure turns (0xB0FE walks a type list, 0xB10C flips one: bytes
  bit-reversed, columns swapped): 2,700 flips in the recording. Graphics are otherwise static (the .z80 and the
  recording's start equal over 0xCF00-0xE2FF).
- Wall guns' shots: pool 0x6299, 3 x 4 bytes (+0 bit 7 drawn, bits 3-0 the gun, +1 y, always a multiple of 8, +2 x
  byte, +3 direction, shape by & 3 from 0xC235). 0xAE33 erases (0xAE56), moves, and ORs (0xAE87) each.
- The figures' bullets (Dan's and the Treens'): list 0x6200, 10 x 10 bytes (+0 active, bit 7 leftwards; +1 the
  line's L bits; +2 screen H; +3..+6 the x trail, bit 6 not drawn, bit 7 ended; +7 ink 5 or 7, picked from R at the
  shot; +9 range), stepped by 0xAA23 three times a pass: the head drawn as an 8 x 1 dash (`LD (HL),255`, 0xAA8C), its
  cell's ink set to +7 when the byte was empty (0xAA99), the dash three steps back erased (0xAAC1) and the room's
  attribute put back (0xAADA); never drawn or erased in a cell with the map's bit 7. The room set-up frees all ten
  (0x9C28).
- The bullet's `LD A,(HL) / AND A` (0xAA8A) picks a path by the byte under its head (zero: recolour, 14 more M1s). The
  patch's screen holds neither figures nor dashes, so where the original's byte held one the patch's R parts from
  the original's (R feeds the game's random numbers). Measured, not prevented (Open).
- Screen readers: the passes, the shots' passes, 0xAA8A (a bullet's byte: whether it recolours the cell, and so the M1 count: R),
  the score digits 0xCEBA, the energy bar 0xBA57 / 0xBA8D, the interrupt's scenery animation (cell rows scrolled,
  lamps flashed), the fade 0x9D47. No logic reads figure pixels; collisions use coordinates and the cell map.
- The fade (0x9D37-0x9D63, before "Dan falls unconscious"): one HALT a step until every play-area cell's paper and ink
  are 0, so its length is the largest paper or ink there. The patch leaves the scenery's own ink where the original
  forced 4 or 7: the verifier compares both lengths at every fade (the recording's one: 7 both).
- R: 19 `LD A,R` (randomness): every hook leaves R as the original.
- The interrupt handler touches slots 2, 3, 5, 6, 7, never 0, 1, 4 (`nexclash.py isr`, 20,000 frames).
- The Mekon: types 45-47 (24 x 40), animation table 0xC7ED (46, 45, 47, 45), set up by 0xBF9F in enemy slot 2 at
  y 122, x 23 when the room (0x6266) is 63 and the room's enemy byte (0xC3D9) & 7 is 5 or more. Room 63 is not in the
  recording: never drawn there. Unit cases draw all three types.

## Design (the header of asm/dan_dare_hooks.asm has the details)
- The thirteen pixel stores (both passes, the shots' two, the forced ink) become `LD A,(HL)`: same length, time and
  memory cycle, A dead after each. Nothing of a figure, a shot or a forced ink reaches the ULA; the game's own code
  runs otherwise unchanged (all masks, pointers, self-modified offsets).
- 0xAF37 / 0xAF3A -> JP e_c0 / e_c1: the overwritten instructions, a return into `post` pushed, the original from
  0xAF3F. `post`: the figure's six sprites (2 x 3 of 16 x 16, 4-bit) built from the record the original just used,
  in the set not shown, then shown and the other set hidden (card patch.display-atomic-switch); not drawn: hidden.
- Pixels: the colour table (pages 26-30 at slot 0), 4 pattern bytes per graphics byte, per type as the tape has the
  graphics and mirrored; the masked columns left out. 0xB105 CALL C -> e_mir flips the type's bit in MIRB, so the
  mirrored block is used while the game has the type mirrored.
- 0x9CEB CALL 0xAE33 -> e_sh: the three shots shown where the original has them drawn (sprites 36-38, patterns 40-43
  uploaded by the setup).
- The bullets: 0xAA23 LD IY,0x6200 -> JP e_bul; the dash stores become `LD E,n` (one M1 as the original, so R stays;
  3 T less; E dead, the loop reloads DE), the two ink stores `LD A,(HL)`; after the pass each bullet's trail +3..+5
  is shown as 8 x 1 dash sprites (sprites 40-69, patterns 44 ink 5 / 45 ink 7) where the original has it drawn.
- Hidden: 0xB556 (play-area clear), 0xB54C (panel), 0x9D37 (fade).
- Start: the build starts at the game's entry 39000 with interrupts off (the TOSEC .z80's PC moved by
  runs/dan_dare/scripts/start.py): no "press a key" twice after the loading picture. 39000 runs DI, LD SP,25600 and
  zeroes 0x5C00-0x63FF, so no BASIC state reaches the game; memory is the .z80's, so both targets rebuild it.
  (JNext also stalls in the BASIC wait itself: interrupts off after five.)
- Interrupts stay on through the hooks: the verifier checks after every instruction of every hook run that IX, IY,
  I and IFF are as the game left them (IY may take only the bullets' own LD IY values) and that SP leaves the
  handler its 30 bytes above 0x62EF (0x62EF-0x63AF is never touched); unit cases show the check catching an IX write
  and a low stack.
- Memory: hook entries in the 48K ROM's free bytes (alt ROM image 1 at 0x386E, 381 bytes); the sprite work and state
  in page 21 at slot 4 inside the hooks; interrupts stay as the game has them (slots 0 and 4 are never the handler's).
  Tail at 0x6500 (untouched from the tape start and in the recording; NEXLOAD uses 0x5B00).
- Sprites: 0-35 the figures (12 a slot, two sets of six), 36-38 the shots, 40-69 the bullets' dashes; sprite 127 on
  top (enemy 2 over enemy 1 over Dan, shots and bullets over all: the original ORs them, no depth between figures).
- Left on the ULA: scenery, HUD, text, the scenery animation.

## Colours (proposal 1, docs/profiles/dan_dare_colours.json; sheet and screenshots in ~/nxc-test/Dan Dare colours)
- Dan: Spacefleet green uniform, dark green cap, skin face, grey gun, brown boots.
- Treens (green-skinned in the comic): lime green heads, red tunics, dark red legs, grey guns.
- The Mekon: bright green head, gold chair. Flying mines: steel grey-blue with red lights. Wall-gun shots: yellow.
- The flash frames 6, 11, 40, 42 (outline poses the game alternates with the solid ones when a figure is hit): white,
  the game's own forced colour for them.

## Results (2026-12-01)
| Check | Result |
|---|---|
| auto (dan_dare.z80, build only) | plain ff0336d8, sprites b36dc18e, loading variant 0b30e7ac (each with the automap-off start auto adds last); boot OK |
| Quick verify, 20,000 frames | 8,043 figure calls (7,706 drawn), 5,925 shot calls, 960 mirrors, 536 forcings, 79 clears: 1,188,598 sprite pixels equal to the original's draw, colours as the map: IDENTICAL |
| Units (auto --quick 3000) | 150 figure cases (types 11, 12, 37, 45-47 never drawn in play, both edges, masks, mirrored, four speeds), 36 hide cases at four speeds with every sprite shown: pass; 9 of 9 negatives caught |
| selftest --game dan_dare --verify --stamp | STAMP_RESULT |
| Pace, JNext (the meter in lockstep, keyed to 0x9CD2) | PACE_RESULT |
| .nxc 1.0 | 32,274 bytes, MD5 NXC_MD5 (~/nxc-test/Dan Dare 1.0 test): two targets, the TOSEC .z80 and .tzx, each rebuilding the loading variant 0b30e7ac exactly; build_screen nex; four trainers, 4 bytes |
| OverSpec from the .nxc menu (the .tzx beside it) | menu, all four trainers on, the loading picture while patching, the tape's key wait, the game's menu, play; trainer bytes and sites read back in memory; energy 12 (full) |

## Cheats (tested in replay of dandare.rzx with the POKE at the first frame, unless said)
| Menu line | POKE (value, original) | Test | Source |
|---|---|---|---|
| Infinite energy | 47722,201 (58) | the drain step returns before it draws the bar or knocks Dan out; refills still run: the bar fills at the start and stays 12/1 for 12,000 frames in step, no knock-out (baseline: 12/1 -> 4/128) | new: replaces the archive's 47714,201, which skipped the refills too and left the bar empty |
| Infinite ammo | 43526,0 (61) | intake: 25237 stays 64 | archive |
| Infinite time | 46887,0 (98) | intake: the clock stays 02:00:00; OverSpec 02:00:00 after 2,000 frames | archive |
| No roof/wall/floor guns | 44413,201 (205) | intake: the gun routine never fires | archive (name shortened to 25 characters) |
- Dropped (intake): "Energy" 23974 (a cell-map byte, no effect) and "Lives" (the game has no lives; one write breaks the
  score printer).

## Open
- R parts from the original's where a bullet's head byte held figure pixels or another dash in the original (the
  game's own screen read picks the path): the game's random numbers then differ. Counted in verify; not prevented.
- The Mekon (room 63, game phase 0xC3D9 = 53) not reached in the recording: unit cases only.
- Colour sheets for painting (docs/COLOURS.md) and `recolour` not yet written for this engine.

## Lessons
- [local: this game's code] The game mirrors figure graphics in place when a figure turns (0xB10C, 2,700 times in
  the recording): a colour table built from the snapshot's graphics needs a mirrored copy and a hook on the flip.
- [kb lesson.store-to-load-swap-removes-figure: new] Replacing a plotter's `LD (HL),A` by `LD A,(HL)` (same length, T and memory cycle) removes a
  figure from the ULA with no hook in the inner loop, when A is dead after the store: the game keeps its own masks,
  pointers and timing, and the verifier compares everything but the screen.
- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] A test copy packaged from `build()` outputs lacks the automap-off start that
  auto adds last; caught here before hand-over by the record's rebuild MD5s (b36dc18e against 9ced9b2c).
- [local: an intake finding about this game's colours] The intake's "every figure is forced green" is wrong: only eight poses get forced ink (green, or white for
  the flash frames); the rest take the cells' ink.
- [local: a limit of frame-keyed scenarios, already lesson.overspec-scenario-keys-are-frame-keyed] OverSpec runs of the plain and the sprite build with the same frame-keyed keys part within seconds (the
  bullets' colour and the enemies come from R): pairs for a proposal come from the first seconds only.

## Friction
- reuse: [local: none needed] the shared survey, isr, rzx.trace, NextModel and nxc.py covered the work
- retries: [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] the first package came from build() outputs without the automap-off start; remade from auto's
- environment: [local: a busy shared machine] a load average near 15 made every replay about three times slower than alone
- hand-rolled: [local: this game's addresses] runs/dan_dare/scripts census, energy, paint and sheet scripts
- scratch: [local: pilot notes] runs/dan_dare/scripts stay in the pilot notes

## Technique use
- detect.pacing-structure: helped: three HALTs a pass; the stores keep their time, so no pace limiter was needed
- detect.gameplay-screen-readers: helped: no logic reads figure pixels; the fade's attribute read was found and checked
- detect.behind-scenery: used: the game's column masks give the depth; the sprites leave the same columns out
- patch.preserve-r: used: wrappers set R before and after the original, with interrupts on
- patch.restore-speed: used: stack form in the alt ROM hooks
- patch.whole-altrom-image: used: hooks at 0x386E; state page at slot 4 (never the interrupt handler's)
- patch.display-atomic-switch: used: two sets of six sprites per figure slot

## Stage log
- 2026-12-01, stages 1-3 in one session (engine round), ~5 h, ~150 tool calls, no user rounds.
