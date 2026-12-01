# Stormlord (Hewson Consultants, 1989, 48K) - engine `stormlord`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.pace-limiter`, `patch.whole-altrom-image`, `patch.restore-speed`, `verify.update-locked-pace`

## Next session
Stage: 4 (hardware + colour)   State: published as jattree/nxc Stormlord 1.0 (c8bf5ca, patch ccea6231, game 143), checked by the owner in OverSpec 2026-12-01, good; not yet run on a Spectrum Next
Inputs: the eight reference files in specnext (reference/stormlord, pull request 124); locally reference-local/stormlord; MD5s below
Branch: add-stormlord   Commit: the branch head (pull request to main)   Checks: selftest --game stormlord --verify --stamp (stamped); JNext pace, 4 levels; doccheck
Pending user answers: none (colours approved as the game gives them: "nothing to review, it's as it always was")
Start with: the owner's notes from a Spectrum Next, or an Enhanced painting (below)
Read: "Design", "Results", "Cheats", "Open"
Open: hardware; the springboard figure stays the game's drawing; the colour sheet and recolour this engine does not have yet

## Published
- jattree/nxc main c8bf5ca "Stormlord 1.0": patch MD5 ccea62314575c43d8ac0b419c8eb8bc2 (the 1.0 test copy's bytes,
  79b8ec94, with the notes, changes, tested and proof fields filled in; the build it makes is unchanged, 745fe2a8),
  game 143. The owner: "stormlord is good" (OverSpec, 2026-12-01).

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Stormlord (1989)(Hewson Consultants).tap (TOSEC Games [TAP], DAT 2025-01-15; the patch target) | 46,265 | 2f34877d8d4d06c7003f51a7766fdd37 |
| stormlord.z80 (`tap2sna.py --start 34635` of the tap: the tape loaded, PC at RANDOMIZE USR 34635; the build's start) | 33,006 | 5f5282b69eb0631f72ba884b63333c97 |
| stormlord.rzx (intake recording from its own start in play: 61,906 frames, all four levels and their ends) | 165,769 | 39cef7bb2b376b3dee66ff0505cf8be0 |
| stormlord_gameover.rzx (machine-played from stormlord.z80: title, keys, level 1, eight lives lost, GAME OVER, the title again; 9,660 frames) | 242,518 | 3ac201687cb23d37473d80d4f0d34538 |

## Facts (disassembly + rzx.trace censuses, runs/stormlord/scripts)
- Update loop 0x87C4-0x8865 (bonus loop 0xF0xx the same): logic adds objects to the list at 0x8ACF (0xFF01: 5 bytes
  flags, x, y, type|frame, colour), EI/HALT/DI at 0x880F, particles 0x8EAC, object attributes 0x90E4, tile attributes
  0x8FBC / 0x9020 (non-zero tiles only, after the objects'), padding 0x9176, then the redraw 0x8CDA, all with DI.
  25 updates a second in play (JNext): every second frame.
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
  0x71D1 / 0x71D9, and 0x7E0C / 0x7E16 (below).
- The springboard flight: 0x7DC4-0x7E1C (object at (0x7D83)) draws frames 0x53 / 0x54, Stormlord curled up, 24x32
  solid, straight to the screen with 0xDB68 after erasing the last place with 0xDCA7, when a springboard throws him
  up: the play area is an empty starry sky while he rises and falls (stormlord.rzx frames 2,255 on; 1,834 draws).
- Clears: 0x70EA (whole screen, C = attribute; entry 0x70E8 too), 0xC705 (play area, from 0x7E23 / 0x7E75).
- Lives 0xE4EE (8); lose a life 0xDE1F (entered only from 0x95DC and 0xE08F; returns at once while the grace timer
  0xDF27 runs); its DEC A at 0xDE2D is also the game's cheat flag, set to 0x3D at every start (0x874F). The title's
  code BRINGONTHEGIRLS (0x73D0) clears it and asks for a level 1-4 (0xC75C; level 4 = 0). Game end 0xDED6: GAME OVER,
  or "out of time!" when the clock 0xE47F reaches 0x20, then the title (0x874B).
- Carried item 0x951A (0x27 key, 0x28, 0x2D, 0x30 boots; cleared at a level start 0x6FFA, swapped at a pick-up
  0x948F); a door takes the key at 0xE578-0xE5BC (0xE5AD stores 0, 0xE5B0 redraws the panel slot).
- Free and write-first memory (scan, both recordings): 0x5E00-0x67FF is written before it is read in the four-level
  recording, 0x5B00-0x6737 from the tape start.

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
  time less the hook's own time outside the window (TGT0 203, TGT0C 245, TGT1 123, TGT2 84, less D_PLOT 26,
  sixteenths of a line); the commit's time in the debt.
- Start-up tail at 0x5E00 (write-first in both recordings and from the tape start; 0x5B00 failed rom_paths on
  stormlord.rzx, which starts after the game has built its tables there).
- Left on the ULA: scenery, panel, text, the HUD figures, the background particles and the springboard flight figure.

## Results (2026-12-01, second build)
| Check | Result |
|---|---|
| auto (stormlord.z80 + both recordings) | Plain 79362f10, sprites 745fe2a8 (00a04ab8 / 7cfe07e0 before the automap-off start auto adds last), boot OK; checks COMPLETE |
| Verify stormlord.rzx, 61,902 frames, four levels | 148,283 plots (57,949 / 58,081 / 32,253 by type), 27,533 redraws and commits, 30,478,800 sprite pixels equal to the original plot on a blank screen, max 24 sprites, none left out: IDENTICAL |
| Verify stormlord_gameover.rzx, 9,660 frames | 11,190 plots, 4,530 redraws, 3,590,038 sprite pixels, eight lives lost and GAME OVER: IDENTICAL |
| Units | 90 plot cases (both clip edges, y 0 to 0xF8, frames to 0x66), full half 62/63/64, both clears from every state at 4 speeds: pass |
| Negative controls | 6 of 6 caught on each recording (no sprite, no show, no commit, both clears, table unpatched) |
| rom_paths | both recordings, both builds: every ROM byte as recorded, no tail byte read first |
| selftest --game stormlord --verify --stamp | SELFTEST PASSED, stamped (verified), NEXCLASH_ROM_PATHS_CACHE=off (Lessons) |
| Pace, JNext (the meter, update-keyed, lockstep at every update), 600 updates, seeds 1 / 2 | level 1 -0.00 / -0.00%; level 2 +0.17 / +0.50%; level 3 -0.61 / -0.08%; level 4 +0.24 / -0.37%; busy thirds -1.58 to +0.75%; worst 20-update window +7.50% (level 2 seed 2: one update spilled into a third frame, "interrupts held off 59.9 ms against 39.9") |
| Flicker, JNext (the meter's profiles, frames 1100-1399) | level 1: 34 out-of-step frames, 1.87 picture changes an update (original 1.76); level 4: 18, 1.85 (1.75); no figure vanished, no one-frame attribute change; warns only |
| First test copy (ea9e609c, .nxc a6733236) | no automap-off start: the first auto stopped at its failed rom_paths check before adding it; superseded |
| Pace, first build (targets not less D_PLOT) | overall -0.00 to +1.28%, busy thirds +1.00 to +2.67%, worst windows to +16% |
| .nxc 1.0 (second) | 20,828 bytes, MD5 79b8ec945375ca1a293c9e2fc92a8fa6 (~/nxc-test); rebuilds the sprite build exactly; 248 bytes carried, the rest from the tape; build_screen 215; four trainers, each writing only its POKEs |
| OverSpec from the .nxc menu | all four trainers on: menu, the loading picture while patching, title, play; the trainers' bytes read back in memory |
| Preview reel | ~/.local/share/overspec/previews/4922.rzx (ZXDB 4922): stormlord_gameover.rzx frames 3,400-6,400 (deaths, GAME OVER); decoded by overspec-preview, 1,500 pictures |

## Cheats (tested in emulation on stormlord.z80 with the game-over recording's key schedule unless said)
| Menu line | POKEs (value, original) | Test | Source |
|---|---|---|---|
| Infinite lives | 34640,0 (61) | the start writes 0 to 0xDE2D (the game's own cheat flag): the same eight deaths at frames 4,549-6,095, lives stay 8, no GAME OVER, 27 deaths in 9,660 frames; without it 8 -> 0 and GAME OVER at 6,220 | archive 56877,0 moved to the start (the start rewrites 56877) |
| No clock | 58105,0 (60) | OverSpec, 18,000 frames idle: clock 0 throughout; the plain copy runs out of time | archive |
| Immunity | 56863,201 (58) | 0xDE1F returns at once: no lose-life entry in 9,660 frames, lives 8, no game over | new (every harm goes through 0xDE1F) |
| Keep the key | 58799,0 (149); 58800,17 (205); 58801,146 (2); 58802,176 (149) | stormlord.rzx: after each of the first four doors the item stays 0x27 and the panel slot keeps the key (bytes at 0x50B2); without it 0 and an empty slot | new (the store goes to the ROM, the slot redraw becomes LD DE,0xB092, as that path leaves DE) |
- Left out, tested: Level select = 29648,255 (66): any key at the title, then 1-4 (levels 1-4, the game's own path; it
  also turns on infinite lives, as the code does). Not on the menu: four trainers already; the owner can swap it in.
- Left out (intake): the other archive entries (wrong release, data bytes, or the opposite effect).

## Open
- Hardware (the owner's KS3): 1.0 not yet run on a Spectrum Next.
- Out of step (JNext flicker, levels 1 and 4: 34 and 18 of 300 frames): the commit shows the sprites at the end of the
  redraw, mid-frame, so while the screen scrolls a figure can move a frame before or after the scenery under it. The
  owner did not see it in OverSpec. A 1.1 could show each row's sprites as the redraw finishes that row.
- The springboard flight figure stays the game's drawing (white on an empty sky in both builds: screenshot in
  ~/nxc-test/Stormlord colours); the owner decides whether it becomes a sprite.
- DMA / DDMA not evaluated: the pattern upload (about 1K T at 28 MHz an object) fits inside the pace windows.
- Level select on the menu if the owner wants it instead of a trainer.
- An Enhanced set (a painting run has started): this engine has no colour sheet, colour map or recolour yet. What
  it needs: sheet capture from the plots (coloursheet, the graphic bytes per plot), a colour map keyed by graphic
  byte and bit in a Next page, the conversion reading it in place of TAB1 / TAB2 (one palette offset per figure:
  up to 15 colours a figure), the verify model and recolour; type 0 graphics are pre-shifted each level into
  0x8000-0x85FF, so their keys must follow the source the pre-shifter reads.

## Lessons
- [kb lesson.plot-off-screen-through-rom-rows: new] A plotter whose line table sends some y to the ROM can run
  unchanged off the screen: the hook moves y there, and every other effect of the plot (self-modified clip code,
  saved SP, registers) stays without being modelled (demonstrated: 159,473 plots identical).
- [kb lesson.prove-free-memory-by-access-scan: evidence added] The tail at 0x5B00 was write-first from the tape
  start but read first in the recording that starts in play (rom_paths MISMATCH); 0x5E00, write-first in both, passes.
- [kb lesson.added-hook-time-costs-whole-frames: evidence added] JNext busy thirds were +1.00 to +2.67% until the
  hooks' 3.5 MHz parts and the wait's half-line poll came off the window targets (D_PLOT); then -1.58 to +0.75%.
- [kb lesson.overspec-scenario-keys-are-frame-keyed: new] OverSpec scenario pace comparisons drift apart on busy
  levels (level 4 read -4.7% where the JNext meter in lockstep read +1.03%); keys cannot be sent while stopped.
- [kb lesson.game-over-recording-by-branch-search: new] No recorder mode plays to a game over: save-state branches of
  random moves, keeping the one that lowers the lives counter, reached GAME OVER in 6,220 frames.
- [kb lesson.rebuild-without-recording-must-pass: evidence added] A failed auto leaves its .nex without the automap-off
  start; the first test copy was packaged from one (checked with z80tonex.automap_off_undo) and replaced.
- [kb lesson.stamp-reads-rom-paths-cache: new] selftest --verify --stamp failed its input audit on rom_paths'
  replay cache in ~/.cache/nexclash/rom_paths, left by an earlier auto; NEXCLASH_ROM_PATHS_CACHE=off stamps it.
- [local: this game's code] BRINGONTHEGIRLS on the title turns on the game's own infinite lives and level select;
  0xDE2D is both that flag and the lose-life DEC A, so a POKE there before the start is undone by 0x874F.

## Friction
- reuse: [kb lesson.game-over-recording-by-branch-search: the method, for a recorder option] runs/stormlord/rec/gameover.py is keyed to this game's keys and lives address
- retries: [kb lesson.rebuild-without-recording-must-pass: a failed auto's outputs lack the automap-off start] the first test copy was packaged from such an output and had to be remade
- environment: [kb lesson.stamp-reads-rom-paths-cache: stamp with the cache off] the first stamp run failed the input audit on ~/.cache/nexclash/rom_paths entries an earlier auto had left; OverSpec scenarios cannot send keys while stopped at a breakpoint (lesson.overspec-scenario-keys-are-frame-keyed)
- hand-rolled: [backlog C2 #46] per-recording write-first regions needed two separate scans
- scratch: [local: runs/stormlord/scripts, rec/, os/ stay in the pilot notes: censuses and tests keyed to this game's addresses]

## Technique use
- detect.pacing-structure: helped: the 25 Hz HALT pacing showed why a small overrun costs a whole frame
- detect.gameplay-screen-readers: helped: only the plotters' OR and the particles read the screen; no logic reads figures
- patch.pace-limiter: corrected: the targets must leave out the hook's 3.5 MHz entry and exit and the poll's half line
- patch.whole-altrom-image: used: hooks at 0x386E in Sinclair's 48K ROM image
- patch.restore-speed: used: HLIB_SPEED_IN / OUT with the latch in the state page, the clears with the stack form
- verify.update-locked-pace: used: the meter keyed to 0x8812, levels 1-4, two seeds

## Stage log
- 2026-12-01, stages 1-3 in one session (engine round), ~5 h, ~120 tool calls, no user rounds.
- 2026-12-01, stage 3 completion (game-over recording, cheats, pace on four levels, record and stamp, reel), ~3 h,
  ~90 tool calls, one coordinator round.
