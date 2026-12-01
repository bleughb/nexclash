# Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - engine `dan_dare`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.behind-scenery`, `patch.preserve-r`, `patch.restore-speed`, `patch.whole-altrom-image`, `patch.display-atomic-switch`

## Next session
Stage: 3 (prove + deliver)   State: 2026-12-01 test copy 1.0 with the owner; record stamped
Inputs: reference-local/dan_dare (dan_dare.z80 = the start, the TOSEC .z80 and .tzx, dandare.rzx, dandare_mekon.rzx, dan_dare.pok); MD5s below
Branch: add-dan-dare   Commit: the branch head   Checks: selftest --game dan_dare --verify --stamp; JNext pace, three seeds; doccheck
Pending user answers: the colour proposal (~/nxc-test/Dan Dare colours: painting sheet included); the Mekon only seen in machine play
Start with: the owner's notes on ~/nxc-test/Dan Dare 1.0 test, then the pull request
Read: "Design", "Results", "Cheats", "Open"
Open: see "Open"

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Dan Dare - Pilot of the Future (1986)(Virgin Games).z80 (TOSEC Games [Z80]; the build's start and the .nxc's target: the tape loaded, BASIC line 40 `IF INKEY$=""`) | 42,412 | b9326752759da57c7336b7ef0e218612 |
| Dan Dare - Pilot of the Future (1986)(Virgin Games).tzx (TOSEC Games [TZX], the same release; two turbo blocks) | 47,843 | 28e10ee813efcede5c3694cce483482d |
| dandare.rzx (intake recording, from the title after the game's own start-up: 70,873 frames, sectors 1, 2, 4 and 5 (0xC3D9, the sector digit: the intake said 1-3), the getaway at ~67,700, the high-score entry) | 154,572 | d10d3bc1003d759fb10c005cb8064cfd |
| dan_dare.z80 (the build's start: the TOSEC .z80 with PC at the game's entry 39000, interrupts off; runs/dan_dare/scripts/start.py; memory identical) | 42,412 | f531730a5fe9f6584dc395daa092b9f3 |
| dandare_mekon.rzx (machine-played in OverSpec from dandare.rzx's state at frame 50,800, room 62 of sector 5: right into room 63, the Mekon's hologram (types 45-47), the Treens' capture, a fade, sector 4; 1,010 frames) | 26,479 | 64b70bf4ac37eb329a1f74b3ecca9e9a |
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
  3 T less; E dead, the loop reloads DE), the two ink stores `LD A,(HL)`. e_bul saves the ten entries (BOLD); after
  the pass a dash map (DMAP, a bit per screen byte, in the state page) takes each entry's head draw and tail erase in
  the game's own entry order, so a newer bullet's fresh dash that an older one's tail erase wipes in the same pass is
  gone as on the original's screen; each trail position +3..+5 shows as an 8 x 1 dash sprite (40-69, patterns 44
  ink 5 / 45 ink 7) where DMAP has a dash. The play-area clear and the panel empty DMAP.
- The shots: e_sh saves the shot table on the stack before the pass; a shot shows its shape less the rows a later
  shot erased at its cell this pass (two shots one step apart on one path), from a pattern of its own per set.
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
- The map is coloursheet's (key = graphics byte as the tape has it, with that byte as its check); the palette and
  each type's default index are PALETTE and TYPE_COLOUR in nexclash/dan_dare.py. Sheets: `python -m
  nexclash.dan_dare sheet dan_dare.z80 DIR` (50 figures: every drawn type whole, the four shot shapes); `nexclash.py
  recolour` rewrites the colour table (banks 13-15) and the state page's colour rows (bank 10), which the game never
  reads. An unchanged painting gives the build back byte for byte; the empty map and the full map recolour into
  each other's builds exactly.
- Dan: Spacefleet green uniform (0x34: the first proposal's darker green read poorly on the blue rooms), dark green
  cap, skin face, grey gun, brown boots.
- Treens (green-skinned in the comic): lime green heads, red tunics, dark red legs, grey guns.
- The Mekon: bright green head, gold chair. Flying mines: steel grey-blue with red lights. Wall-gun shots: yellow.
- The figures' bullets: the game's own cyan or white (its random pick, +7), as sprites.
- The flash frames 6, 11, 40, 42 (outline poses the game alternates with the solid ones when a figure is hit): white,
  the game's own forced colour for them.

## Results (2026-12-01)
| Check | Result |
|---|---|
| auto (dan_dare.z80 = the start at 39000, build only) | plain b37c4eb0, sprites e8ea6591, loading variant cbcaa073 (each with the automap-off start auto adds last); boot OK |
| Quick runs (auto --quick 3000, both recordings) | dandare.rzx: 952 figure calls, 674 shot calls, 1,997 bullet passes (6 same-pass dash reads explained), 104 forcings, 147,089 sprite pixels; dandare_mekon.rzx: 717 figure calls (types 45-47 drawn), 851 bullet passes, a fade of the same length: IDENTICAL; rom_paths pass |
| Units | 150 / 100 figure cases (types 11, 12, 37, 45-47, both edges, masks, mirrored, four speeds), 36 / 36 hide cases with every sprite shown, 12 bullet cases, 10 shot cases, the interrupt check catching an IX write and a low stack: pass; 11 of 11 negatives caught on each recording |
| selftest --game dan_dare --verify --stamp | SELFTEST PASSED, stamped (verified), NEXCLASH_ROM_PATHS_CACHE=off. dandare.rzx, 70,868 frames: 33,945 figure calls (32,452 drawn), 20,493 shot calls, 60,863 bullet passes (44 same-pass dash reads explained), 2,700 mirrors, 1,069 forcings (11,929 cells keep the scenery's colour), 311 clears, 2 panels, 1 fade of the same length, 4,589,880 sprite pixels, 96,951 shot pixels, 80,136 dash pixels, max 26 sprites: IDENTICAL; dandare_mekon.rzx, 1,010 frames: IDENTICAL; units as above, 11 of 11 negatives on each; rom_paths pass, tail 0x6500 never read before written |
| R and the game's random numbers | 461 bullet passes in 70,868 frames met a byte that is zero in one build and not the other (a figure's pixels or another dash under the bullet's head): R can part from the original's from there (Open) |
| Pace, JNext 1.1.104 (the meter in lockstep, probe 0x9CD2, sector 1; both builds from the start at 39000) | final build e8ea6591, seeds 1 / 2 / 3: +0.04 / +0.02 / +0.08 % over 100 / 200 / 80 updates; busy thirds +0.26 / +0.07 / +0.37 %; worst 20-update window +0.37 %; interrupts 50 a second in both; hook time 4.3-4.4 ms an update (6.6-7.8 % of the time). Lockstep ends at update 88-217 (the game's random numbers part, Open). The build before the dash map (b933164f): +0.03 / +0.19 / +0.09 % |
| Recolour | empty map and full map recolour into each other's builds byte for byte (also the selftest's guard); an unchanged painting gives the build back |
| .nxc 1.0 | 34,686 bytes, MD5 3f00fdda7a71c4953b3323a4a4bc20dd (~/nxc-test/Dan Dare 1.0 test): two targets, the TOSEC .z80 (b9326752) and .tzx (28e10ee8), each rebuilding the loading variant cbcaa073 exactly; build_screen nex; ZXDB 1235; four trainers, 4 bytes; the clash fix off gives the TOSEC .z80 back byte for byte |
| OverSpec from the .nxc menu (the .tzx beside it) | menu, all four trainers on, the loading picture while patching, the game's title at once, play; trainer bytes, sites and energy 12 (full) read back |
| Preview reel | ~/.local/share/overspec/previews/1235.rzx (ZXDB 1235): dandare_mekon.rzx frames 0-1,000 (the Mekon); decoded by OverSpec's preview worker (the range looped three times over) |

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
- The Mekon (room 63 of sector 5, 0xC3D9 = '5') is in dandare_mekon.rzx only by machine play from a state of the
  intake recording; no player's route to it is recorded.

## DMA / DDMA (CLAUDE.md rule)
Not used. A figure's patterns are built byte by byte from the colour table with the masked columns zeroed and sent
with OUTINB (768 bytes at 28 MHz, about 0.4 ms); a DMA burst would need a staging copy first and save little. The hook
time is 4.3-4.4 ms an update (7-8 % of the time) and the pace within 0.4 % of the original's (Results): no gain worth
a core gate or a no-blitter route.

## Hardware checklist (owner's KS3)
1. The .nxc from the loader's menu with the .tzx beside it, then with the .z80: the loading picture while patching,
   then the game's title at once (no "press a key").
2. Sector 1: Dan, Treens and mines in their colours, no green boxes; scenery (pillars, rails, cyan panels) keeps its
   colours where figures pass; figures go behind the pillars as in the original.
3. Bullets (dashes) and the wall guns' shots as sprites; two shots from one gun follow each other as the original
   shows them (the second wipes the first).
4. The game's speed against the original (pace +0.02 to +0.08 % in JNext); no flicker or tearing on the figures.
5. A screen change (lift, door, new room), the panel messages, "Dan falls unconscious" (the fade): no sprites left
   behind.
6. A dirty start: after another program left sprites or Layer 2 on (the setup hides all 128 sprites).
7. NEXLOAD writes 0x5B00-0x5BFF (auto's warning): the game never reads or writes it (scan from the tape start and the
   recording), so nothing is lost.
8. The four trainers (energy bar full, ammo, clock 02:00:00, no wall-gun shots).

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

- [kb lesson.jnext-basic-wait-stalls: new] JNext (1.1.104, warm start over NextZXOS) stalls a 48K .z80 saved at a
  BASIC key wait: five interrupts, then interrupts off for good, in the plain build too and in IM 1 as well; the
  game's own entry (here USR 39000, which zeroes the BASIC area) starts cleanly and drops the key waits besides.
- [doc docs/BRIEFING.md §A1. What we rely on] A write to port 0x303B selects the sprite for attribute writes as well
  as the pattern: select NR 0x34 again after a pattern upload (the shots' attributes landed on sprites 24-29).
- [local: this game's code] Two wall-gun shots one step apart on one path: the later one's erase wipes the earlier
  one's fresh drawing, so the original shows one; sprites built from the table alone showed both (caught by the
  machine-played recording; fixed by saving the table before the pass).
- [local: this game's input] The game's interrupt handler latches fire into 0x6295 bit 7, so it follows frames, not
  updates: leave it out of a pace profile's lockstep bytes.

- [card verify.model-reconstruction §Failure lookup] A shadow screen made of "every screen write the routine makes" took a destroyed
  wall gun's tiles (drawn inside the bullet routine) for dashes: key a shadow to the writing instructions' PCs. And a
  check "the patch writes no screen byte" refused the patch's own scenery writes: compare with the original's write,
  and catch the replaced stores by their PCs instead.

## Friction
- reuse: [local: none needed] the shared survey, isr, rzx.trace, NextModel and nxc.py covered the work
- retries: [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] the first package came from build() outputs without the automap-off start; remade from auto's
- retries: [doc docs/PLAYBOOK.md §6. Verify (differential test)] the first stamp failed at frame 19,708 (a bullet destroying a wall gun): after adding the bullets only 5,000-frame quick runs had been made; the playbook's 20,000-frame run would have found it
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
- 2026-12-01, stages 1-3 in one session (engine round), ~3 h 40 min, ~330 tool calls, no user rounds; six stamping
  runs: three stopped when the engine changed, one failed on a bullet destroying a gun (verifier), one on two bullets'
  overlapping trails (hook); the last passed.
