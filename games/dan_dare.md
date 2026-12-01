# Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - engine `dan_dare`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.behind-scenery`, `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`, `patch.display-atomic-switch`

## Next session
Stage: 3 (prove + deliver)   State: 2026-12-01 test copy 1.0 with the owner
Inputs: reference-local/dan_dare (the TOSEC .z80 and .tzx, dandare.rzx, the archive .pok); MD5s below
Branch: add-dan-dare   Commit: the branch head   Checks: see Results
Pending user answers: the colour proposal (~/nxc-test/Dan Dare colours); the figures' bullets left on the ULA; the Mekon unseen in play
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
- The figures' bullets (Dan's and the Treens'): list 0x6200, 10 x 10 bytes, drawn by 0xAA23 as 8-pixel one-line
  dashes (`LD (HL),255`, a trail of three), their cell's ink set to the bullet's colour (+7) when the byte was empty,
  the room's attribute put back behind the trail. Left on the ULA in 1.0 (Open).
- Screen readers: the passes, the shots' passes, 0xAA8A (a bullet's byte: decides only whether it recolours the cell),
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
- Hidden: 0xB556 (play-area clear), 0xB54C (panel), 0x9D37 (fade).
- Memory: hook entries in the 48K ROM's free bytes (alt ROM image 1 at 0x386E, 381 bytes); the sprite work and state
  in page 21 at slot 4 inside the hooks; interrupts stay as the game has them (slots 0 and 4 are never the handler's).
  Tail at 0x5B00 (the converter's default, untouched in the recording).
- Sprites: 0-35 the figures (12 a slot, two sets of six), 36-38 the shots; sprite 127 on top (enemy 2 over enemy 1
  over Dan, shots over all: the original ORs them, no depth between figures).
- Left on the ULA: scenery, HUD, text, the figures' bullets, the scenery animation.

## Colours (proposal 1, docs/profiles/dan_dare_colours.json; sheet and screenshots in ~/nxc-test/Dan Dare colours)
- Dan: Spacefleet green uniform, dark green cap, skin face, grey gun, brown boots.
- Treens (green-skinned in the comic): lime green heads, red tunics, dark red legs, grey guns.
- The Mekon: bright green head, gold chair. Flying mines: steel grey-blue with red lights. Wall-gun shots: yellow.
- The flash frames 6, 11, 40, 42 (outline poses the game alternates with the solid ones when a figure is hit): white,
  the game's own forced colour for them.

## Results
(filled below as checks run)

## Cheats
(below)

## Open
- The figures' bullets stay on the ULA (their own ink via the cell attribute, as the original).
- The Mekon (room 63) not reached in the recording.
- Colour sheets for painting (docs/COLOURS.md) and `recolour` not yet written for this engine.

## Lessons

## Friction

## Technique use

## Stage log
