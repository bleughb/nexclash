# Stormlord (Hewson Consultants, 1989, 48K) - engine `stormlord`

## Next session
Stage: 3 (prove + deliver)   State: 2026-12-01 test copy 1.0 built and checked in OverSpec; owner to play
Inputs: reference-local/stormlord (tap, stormlord.z80, stormlord.rzx, the two archive .pok); MD5s below
Branch: add-stormlord   Commit: this one   Checks: auto PASSED (verify IDENTICAL, units, 6/6 negatives); OverSpec pace
Pending user answers: the colour proposal (~/nxc-test/Stormlord colours); the background block (Open)
Start with: the owner's notes on ~/nxc-test/Stormlord 1.0 test
Read: "Design", "Results", "Open"
Open: the evidence record and the stamp (not written yet); rom_paths needs a recording from the tape start

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Stormlord (1989)(Hewson Consultants).tap (TOSEC Games [TAP], DAT 2025-01-15; the patch target) | 46,265 | 2f34877d8d4d06c7003f51a7766fdd37 |
| stormlord.z80 (`tap2sna.py --start 34635` of the tap: the tape loaded, PC at RANDOMIZE USR 34635; the build's start) | | 5f5282b69eb0631f72ba884b63333c97 |
| stormlord.rzx (intake recording, 61,906 frames, all four levels; starts in the game, its own snapshot) | 165,769 | |

## Facts (disassembly + rzx.trace censuses, runs/stormlord/scripts)
- Update loop 0x87C4-0x8865 (bonus loop 0xF0xx the same): logic adds objects to the list at 0x8ACF (0xFF01: 5 bytes
  flags, x, y, type|frame, colour), EI/HALT/DI at 0x880F, particles 0x8EAC, object attributes 0x90E4, tile attributes
  0x8FBC / 0x9020 (non-zero tiles only, after the objects'), padding 0x9176, then the redraw 0x8CDA, all with DI.
- Redraw 0x8CDA -> 0x8D01 / 0x8D36: per 16-line row, 0xFF4A clears the rectangles of last update's objects (list at
  0x886B; 0xDBF3 / 0xDCA7 / 0xDC3A), the row's non-zero tiles (0x8D82, SP as data pointer), then 0x9725 plots the
  objects with y <= the row's top: objects always over the tiles they overlap (16 lines tall at most).
- One dispatch 0x9792 CALL nnnn, operand from the table 0x97A1 by (IX+3) bits 7-6: type 0 0xDA90 (32x16 OR,
  run-time pre-shifted graphics at 0x8000-0x85FF, clipped at both edges), type 1 0xDB68 (24x16 solid, 0xC9ED +
  (4A & 0xFF) x 12; Stormlord as two of them), type 2 0xDBB0 (16x8 OR, 0xC71D + (16A & 0xFF) x 4 + shift x 16).
  Line table 0x5C00 / 0x5D00: y -> screen line y - 16; y 0-15 and 0xD0-0xFF -> 0x0000 (the ROM).
- Colours: (IX+4) = 0x40-0x47 (BRIGHT, paper black), painted by 0x90E4 into the object's cells, then repainted by
  the tiles' colours where a tile is drawn: the clash is the figure taking the scenery's colour.
- Readers of the screen: the plotters' own OR, 0x8F04 / 0x8F3B (background particles: draw only into empty bytes;
  the result changes only their own drawing), 0x70F0, 0x746C, 0xC70F, 0xC720 (clears and fills). No game logic
  reads figure pixels.
- AF': EX AF,AF' runs only at 0x8C63/68, the plotters, 0xDBF3, 0xE32F/42, 0xECD0/E0 (61,902 frames); each loads
  A and all flags before reading them, so the plotters' AF' is dead.
- No LD A,R anywhere in RAM: R has no consumer.
- Direct plotter calls not through the dispatch: HUD 0xE35A-0xE36A, 0x9515 (carried item), 0xF074 / 0xF085, title
  0x71D1 / 0x71D9, and 0x7E0C / 0x7E16 (frames 0x53 / 0x54, a 24x32 solid block drawn during the logic, behind the
  scenery: the redraw's tiles cover it).
- Clears: 0x70EA (whole screen, C = attribute; entry 0x70E8 too), 0xC705 (play area, from 0x7E23 / 0x7E75).
- Cheat flag 0xDE2D (DEC A in lose-life) is set to 0x3D at every start (0x874F); the title's secret code
  BRINGONTHEGIRLS (0x73D0) clears it and asks for a level 1-4 (0xC75C).

## Design (the hooks' header in asm/stormlord_hooks.asm has the details)
- Table 0x97A1 -> e_t0 / e_t1 / e_t2: the object's sprites from the exact graphic bytes the plotter would use, at
  its position, ink and BRIGHT from (IX+4); type 1 paper opaque black inside its 24x16 box (as the game draws him);
  then the original plotter runs with D = 0xF0 (its lines go to the ROM): every other effect stays.
- Registers at 0x9795 equal but D (POP DE at 0x9799), H, L (LD HL,0xFF49), AF' (above), R; memory equal but the
  screen, the operand 0x9793 (the hook address) and 0xDB44 (the clipped plot's own saved D, read only by itself).
- Sprites: two halves of 64 slots, 4-bit pattern = slot; a redraw writes one half hidden; the three CALL 0x8CDA
  (0x882F, 0xF0E7, 0x71AC) wrap the redraw and show that half at its end, hiding the other. 0x70EA / 0xC705 hide all.
- Hook code: alt ROM image 1 at 0x386E (598 bytes); state page 21 (code, 2 x 1K pixel tables, variables, the pace
  library) at slot 3 only with interrupts off. Pace: each plot hook in a window waiting for the original plotter's
  time (TGT0 203, TGT0C 245, TGT1 123, TGT2 84 sixteenths of a line); the commit's time in the debt.
- Left on the ULA: scenery, panel, text, the HUD figures, the background particles and the 0x7E0C block (Open).

## Results (2026-12-01)
| Check | Result |
|---|---|
| auto (stormlord.z80 + stormlord.rzx) | Plain 9d43b480 boot OK; sprites ea9e609c boot OK; Result PASSED |
| Verify, 61,902 frames, all four levels | 148,283 plots (57,949 / 58,081 / 32,253 by type), 27,533 redraws and commits, 30,478,800 sprite pixels equal to the original plot on a blank screen, max 24 sprites, none left out: IDENTICAL |
| Units | 90 plot cases (both clip edges, y 0 to 0xF8, frames to 0x66), full half 62/63/64, both clears at 4 speeds: pass |
| Negative controls | 6 of 6 caught (no sprite, no show, no commit, both clears, table unpatched) |
| rom_paths | MISMATCH by construction: the build's tail at 0x5B00 against a recording that starts after the game's set-up; from the tape start the game writes 0x5B00-0x5BFF before reading (scan, 300 frames) |
| Pace, OverSpec | 9,000 frames of seeded play, level 1: 4,526 updates against the plain build's 4,527 (-0.02%) |
| .nxc | 20,620 bytes, MD5 a673323689fe02c51256ea72cfc56438 (the copy in ~/nxc-test; a remake gives another key); rebuilds the sprite build exactly; 248 bytes carried, the rest from the tape; build_screen 215 |
| OverSpec from the .nxc menu | menu, loading picture while patching, title, play; levels 1-4 (the game's code) |
| Cheats | Infinite lives = POKE 34640,0 (the start writes 0 to 0xDE2D: checked 00 in OverSpec; lose-life as the intake's replay test); No clock = 58105,0 (clock 0 for 18,000 frames, the plain copy runs out of time) |

## Open
- The evidence record docs/records/stormlord.json, records views and the stamp; a recording from the tape start
  (title, define keys, play to a game over) for rom_paths and as a second verify input.
- The 24x32 block drawn by 0x7E0C / 0x7E16 behind the scenery stays the game's drawing: ask the owner.
- Pace in a busy scene (levels 2-4) and two more seeds.
- DMA / DDMA not evaluated (the pattern upload is ~1K T at 28 MHz an object, inside the pace window).
- Cheats found in the code beyond the game's own switch: not looked for yet.

## Lessons
- [local: probes in runs/stormlord/scripts] A plotter whose line table sends some y to the ROM can run unchanged off
  the screen: the hook only moves D there, and every other effect of the plot (self-modified clip code, saved SP)
  stays without being modelled.
- [deferred: a tool option] rom_paths judges a tape-start build against a recording that starts after the game's
  set-up; it needs a recording from the build's own start.

## Stage log
- 2026-12-01, stages 1-3 in one session (engine round), ~5 h, ~120 tool calls, no user rounds.
