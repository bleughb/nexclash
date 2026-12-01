# Rick Dangerous (Firebird / Core Design, 1989, 48K and 128K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.restore-speed`, `patch.iff-safe-read`, `verify.update-locked-pace`

## Next session

Stage: 4 (hardware + colour rounds)   State: 1.1 (the approved colours, Enhanced) stamped 2026-11-30; test copy delivered
Inputs: reference-local/rick_dangerous (TOSEC TAP = the .nxc target, TZX, Z80, POK; rick1.rzx; rick1-start.z80 = the
recording's start; the loading screen from the TZX; rick_dangerous-checked.pok)
Branch: rick-dangerous-colours (base 91da3d3b; this work uncommitted, for the maintainer to commit)
Checks: lockstep replay of the whole recording, units, 11 negatives, JNext pace / soak / flicker, OverSpec from the menu
Pending user answers: the owner's test of ~/nxc-test/Rick Dangerous 1.1 test (README.txt there)
Start with: the owner's findings from the 1.1 test copy
Read: this file, docs/records/rick_dangerous.json, nexclash/rick_dangerous.py (module docstring)
Open: listed under "Open"

## Inputs and start

| Private reference file | Bytes | MD5 |
|---|---:|---|
| Rick Dangerous (1989)(Firebird Software)[48-128K].tap | 41,411 | 84ec8a54ad8c36fcb2017d007662f769 |
| Rick Dangerous (1989)(Firebird Software)[48-128K].tzx | 56,423 | 0975e1ad69f58b70b899c1cf5ca6a8a1 |
| Rick Dangerous (1989)(Firebird Software).z80 | 40,115 | 0b8d708f4400441cbdc9827ed1e258b0 |
| Rick Dangerous (1989)(Firebird Software).pok | 292 | 180d06fcd7ee1d2513ae257819ace01a |
| rick1.rzx (RZX archive, 59,869 frames, 20 min, the whole game) | 169,042 | 49479f2db12f4772e4c8e5f3e919470c |
| rick1-start.z80 (the recording's own start) | 44,958 | 9499cb6ba34aae4f4657dd1372f314b7 |
| Rick Dangerous (1989)(Firebird Software).scr (loading screen) | 6,912 | c378fbc295882f391a28936795d34157 |
| rick_dangerous-checked.pok (the trainers, original bytes checked) | see the record | |

- The recording's start is 128K, ROM 0 paged, PC 0xFF00 inside the IM 2 handler, at the control menu. The TOSEC Z80
  is a 48K snapshot of the same menu: 46,213 of 49,152 RAM bytes equal; the differences are system variables,
  buffers, object records and the stack.
- 128K-only code: at start-up 0xA043 tests for 128K (0xA08D = 0xFF on a 48K machine). On 128K it copies the AY
  player and music (3,492 bytes from 0x5E00) to bank 1 and patches the handler (0xFF11 CALL 0xA030: bank 1 at
  0xC000, CALL 0xC46C). Sound effects go to the AY too (0x9FFB) instead of the beeper (0xA08E). So the start that
  fits is the 128K one: the recording's.
- Patch target: the TOSEC TAP (BASIC + one 41,264-byte block at 0x5E88). `nxc.py make` takes 42,105 bytes of the
  start state from it in 87 copies; 4,977 bytes in 155 sites are game state not on the tape (screen, system
  variables, buffers, music player variables, object records, the stack). The TZX (the original Speedlock tape)
  is refused (44,254 bytes not on it: its blocks are encoded). The Z80 is 48K: its bank 1 would have to be carried.
- The TAP holds no SCREEN$. The loading screen was taken from the TZX by SkoolKit's simulated load (`tap2sna.py
  --tape-stop 56`): the loader keeps a clean copy at 0xCF00 (the picture at 0x4000 already carries its "Loading"
  counter). The .nxc carries it (SCR1, build_screen=nex).
- The game never reads or writes 0x0000-0x3FFF (scan, whole recording): the alt ROM is ours.
- 0x5B00-0x5BFF holds game data (the draw's bit-reverse table and more; 75 bytes read before written): NEXLOAD
  overwrites it, so both builds keep the printer buffer (the stub puts the snapshot's back).

## Engine (static reading, scan, census over the whole recording)

- Main loop 0xE428: HALT; 0xA749 composes the figures; 0xA234 waits for the next interrupt; 0xA267 copies to the
  screen; HUD 0xA919; logic; back to HALT. An update takes 2 frames (18,679 of 24,928), 3 frames (5,842) or more.
- Character-cell renderer. Tile map 0x6600 (32 x 24), tile graphics at (0xA747), tile flags 0x5C00, tile attributes
  0x7900, dirty map 0x6C00 (0 clean, 1 restore from the tile, 2 or more a composite cell).
- 0xA749 walks twelve 30-byte object records from 0xEAA7 (+1 x, +2/3 y, +4/5 graphics, +6 bit 0 mirrored; Rick is
  0xEAC5) and calls 0xA2F6. A figure is 24 x 21 (6 bytes a row: graphics 2, 1, 0 and masks 3, 5, 4). It gets a
  block of 3 or 4 columns x 3 or 4 rows of composite cells (8 bytes at 0x5CF0 + 8 x index; the counter 0xA746
  starts at 2 each update), numbered down each column. 0xA6DA copies the cell's tile, or the composite already in
  the cell (a figure over another), and sets the dirty entry; a cell whose tile flag AND 0x78 is set (a foreground
  tile) gets a junk index and keeps its tile: the figure is behind it (15% of cell preparations).
- The masked draw writes through IY: aligned 0xA472 (3 columns), shifted 0xA6AD (4 columns); it uses SP to read the
  graphics with interrupts off. 51,156 draws in the recording, 55 graphics addresses (0x8401 + 126 n, and 0x6A80 /
  0x7080, which the room scroll code also writes).
- 0xA267 (and 0xA83E, which also writes attributes, at a room change) copies every cell with a value of 2 or more
  and marks it 1. 0xA8C9, called by both, zeroes the dirty entries of the score and of as many HUD icons as there
  are bullets (0xA980), dynamite (0xA971) and lives (0xA962): figures never cover those cells.
- Room scroll (0xADC3 up, 0xADFA down, two steps): 0xAE2F / 0xAE57 shift the tile map, 0xAE80 / 0xAEA4 move every
  composite entry of the dirty map 4 rows, 0xA78B redraws the screen with 0xA83E (which keeps the composites), the
  figures' records move 32 pixels (0xAEC8). The figures composed before the scroll are shown at each step.
- Nothing reads the screen; the composite cells are read only by the drawer, 0xA6DA and the copiers (scan). R is
  never read (no LD A,R in the code).
- Colour clash: figures have no colour of their own; each cell shows the scenery's ink (in 12,000 frames 18% of
  figures spread over two or three inks: a figure on a ladder is part magenta, part green).

## Decisions (the owner's standing decisions, applied)

- Every figure the object walk draws is a hardware sprite (Rick, enemies, bullets, dynamite, explosions, pickups:
  all go through 0xA2F6). Scenery, HUD and text stay on the ULA.
- Colour (1.1, the owner's rule of 2026-11-29: figures need their own colour): each figure kind its colour, a table
  by graphics address (docs/profiles/rick_dangerous_kinds.json: 54 slots from 0x8401, 126 bytes apart, and the
  two drawn from RAM, 0x6A80 and 0x7080; fallback bank 15) into 16 banks (docs/profiles/rick_dangerous_palette.json,
  the owner's approved colours, 2026-11-30, from the Amiga game: Rick peach F1, shot blue 33, dynamite silver 92,
  explosion orange CC, the same as in Rick Dangerous 2). 1.0 took the ink of the scenery cell at the figure's centre,
  which copied the clash. Black lines: the mask's cleared pixels are opaque black. No white outline.
- Enhanced colours (1.1, approved by the owner 2026-11-30, used as painted): the menu line "Enhanced colours", off
  by default: every figure pixel in the painting's colour (docs/profiles/rick_dangerous_enhanced.json, 1,946
  graphics bytes; each bank in its group's 16-colour palette: the figures shared with Rick Dangerous 2 and the rest).
- Depth: the game's own rule, cell by cell: the sprite pixels in a cell the copier does not show (a foreground tile,
  a HUD cell) are cleared; later objects over earlier ones (sprite 127 on top).
- Timing: the game's own code keeps running with its own T-states; DivMMC automap off, 128 sprites cleared at the
  start. Trainers are off by default.

## Design (asm/rick_dangerous_hooks.asm, nexclash/rick_dangerous.py)

- The seven stores of the masked draw, LD (IY+d),A (0x77 at 0xA478, 0xA480, 0xA488, 0xA6B3, 0xA6BC, 0xA6C4, 0xA6CC),
  become LD A,(IY+d) (0x7E): the same T-states and the same contended accesses, nothing written. The composites
  keep the scenery, so the ULA never shows a figure; A is dead after each store.
- 0xA427 / 0xA5EA (the draw's LD (nn),SP after its DI) -> JP e_al / e_sh: record the figure. Which cells got a
  composite (dirty entry = the cell's index), their states (shown; clipped: no composite or a HUD cell 0xA8C9
  keeps; a composite off the screen), the colour (`kind`: the graphics address in the kind table, kindtab), and the
  32 x 32 4-bit pattern set built from the game's graphics and masks (two table lookups a byte pair; Z80N MIRROR for
  mirrored figures; the Enhanced set, `paint`: a graphics slot's painted image copied from banks 15-18, both mirrors
  made by rick_dangerous.py; the two graphics in RAM built, then the kind's pen and the painted pixels from bank 14;
  MMU slot 0 under the hooks' DI) with the clipped cells cleared,
  uploaded into the build half of pattern RAM unless that half's slots hold the same key (graphics, mirror,
  clipping; graphics below 0x8000 are always built). The first figure of an update (index 2) drops the last
  update's records.
- 0xA267 / 0xA83E (LD A,0xFF; LD (0x6F00),A) -> JP e_cp / e_rd: the commit. Each recorded figure whose check cell
  still holds its index or a later one (2 or more) is shown as four 16 x 16 sprites (object i = sprites 4i..4i+3);
  the others are hidden. e_cp then drops the records and flips the build half; e_rd keeps them.
- 0xAE80 / 0xAEA4 (LD A,0xFF; LD (nn),A) -> JP e_su / e_sd: every recorded figure moves 32 pixels with its
  composites; its cell states are derived again (a cell carried into the HUD row or onto the screen). The images go
  to the half of pattern RAM not on show (the sprites on show keep theirs until the next copy).
- 0xAB0D (the screen clear, LD HL,0x4000; called for the menu and a level's text screen) -> JP e_cl: every figure
  hidden, the records dropped. The first build without it left the last figures over the level text and the menu
  after a game over (seen on the JNext soak sheet: the recording clears the screen only before the first figure).
- 0xE385 (CALL 0xAA97, the game over box's first line over the play area) -> CALL e_go: every figure hidden while
  the box is up (default 5), then on to the printer.
- DMA / DDMA (docs/DDMA.md): evaluated, not used. A figure's image goes to pattern RAM by OTIR, 336 bytes (rows
  21-31 are always zero and never sent), about 7,000 T at 28 MHz; 40% of draws build an image (the build half's
  key saves the rest). hlib_dma patches its own packets, so it needs writable hook code (these hooks are in the alt
  ROM). The measured hooks cost 2.24 ms an update in JNext with the pace unchanged (+0.00%): CPU uploads kept, the
  CPU route is the only one.
- Memory: code 0x2800-0x30D5 (the stub's register block after it) and tables 0x2000-0x27FF in alt ROM images 0 and 1 (the game selects ROM 0); state,
  stack, the pattern buffer and the records' inputs in Next page 26 at MMU slot 6 while a hook runs (the game's
  page there is always 0). Interrupts are off in every hook: the draw hooks run under the game's DI, the others
  save IFF (HLIB_IFF_DI) and restore it. The caller's CPU speed is kept (hlib_speed).
- Start-up tail at 0x6040 (never read or written in the whole recording); printer buffer kept.

## Verification (verify)

Lockstep replay: the original and the patched machine replay rick1.rzx side by side. The patched machine does not
count the hooks' fetches (a site's JP counts as the instructions it replaces), so interrupts land at the same game
instruction. At each frame end: every register but R and T, and all RAM but the screen bitmap and the composite
cells. At each copier return, and at every second frame end with no copier return in it (outside a copy or the
clear): the original's screen bitmap against the patched ULA under the sprites (a sprite's body pixel over an
original ink pixel, its black line over a paper pixel, elsewhere the ULA bit unchanged), every figure the copier
shows on the screen and in its model colour, nothing else shown. No draw store may write in the
patched machine. Allowed, with a reason: stack bytes below SP (dead); A / F at a frame end inside the figure walk or
a composite copy (they hold a composite byte, dead after); a two-instruction site split by a frame end (the
replayed pair runs before the interrupt; the next frame starts one fetch early).

Results: see "Status".

## Cheats

The archive .pok was made for another build of the game: none of its eight addresses holds the instruction it
names in the TOSEC Z80, TAP or the recording (58356 is the offset of a JR in the pause test). Each was mapped to the
same instruction here, read in the code and run in the unconverted game (rick_dangerous-checked.pok, original bytes
checked by import-pok):

| Trainer | Code here (archive address) | Check in play |
|---|---|---|
| Infinite lives | 0xE40D DEC A -> NOP, the lives store at 0xE40E (58356) | free run from frame 200, fire-and-move keys: 16 deaths, lives stay 6 (without: 6, 5, 4, 3 ... game over) |
| Infinite bullets | 0xFA5E DEC A -> NOP before LD (0xA980),A (65075) | recorded shot at frame 928: 6 stays 6 (5 without) |
| Infinite dynamite | 0xFAB9 DEC A -> NOP before LD (0xA971),A (64166) | recorded dynamite at frame 4029: 6 stays 6 (5 without) |
| Immunity (new) | 0xFC00 RET: the death routine (dying flag 0xFD7B, sound 11) returns at once | free runs from frame 200: no death started (without: 1 with keys released, 13 with fire and move); the boulder rolls past (OverSpec) |
| Enemies die on arrival | 0xF826 XOR A; RET: the hit test against Rick's bullet and blasts reports a hit (63524) | free runs from frames 440 and 3000: the enemy dies at its first hit test, 8 and 1 frames in (without: 51 and 300 hit tests, none killed) |

All 32 combinations: each ran 3,000 frames from frame 200 with keys released and with fire and move, in the
unconverted game, and kept updating; applied from the .nxc each combination differs from the bare build only in
its trainer bytes (0 to 6). The recording itself never loses a life.

Dropped: Ammo = 255, Bombs = 255, Lives = 255 (one LD A,6 at 0xE311 sets all three here; the infinite trainers
cover them and the HUD shows six at most). No touch to object nor people (a RET at the contact test 0xF6F4: it
returns the caller's flags, so a contact can still kill, and the same test collects pickups and treasure; Immunity
replaces it).

## Status

Rick Dangerous 1.1, built 2026-11-30: plain dbad3abc75a5233b899fd30497c64e4c, sprites
cf99af97db20885a95922fa8c02570a6, Enhanced c17182c907fb7f7451ca08adffbb547f (after automap off; stamped). Release
`Rick Dangerous.nxc` 1.1 (53,448 bytes, MD5 55c21e3eac73149f41a457d987ba3888) against the TAP, the Enhanced colours line
and the trainers off by default; test copy in ~/nxc-test/Rick Dangerous 1.1 test. 1.0 (ed28d56e) was played by the
owner on a Spectrum Next 2026-11-29.

| Check | Result |
|---|---|
| Boot (Next model, with and without NEXLOAD) | plain, sprites and Enhanced: registers, banks, RAM but the tail, MMU, 7FFD, $8C, alt images, table banks: OK |
| Lockstep replay, whole recording, both modes | 59,867 frames IDENTICAL each: 95,370 draws (43,017 clipped), 24,928 copies + 403 room copies, 360 scroll shifts, 121,882 figures in their model colour, 16,776,047 ULA pixels under sprites, 33,858,410 sprite pixels against the original (Enhanced: each in its painted colour); no draw store wrote. Allowed: 3,024 stack bytes below SP, 1,558 A / F mid-routine, one pair site split by a frame end |
| Unit cases, both modes | every site at the four CPU speeds (76), commit after a dirty-map reset (3), screen clear after shown figures (3), game over box (3): PASS |
| Negative controls | 13 of 13 detected (1.0's 11, every figure the fallback kind, the painting ignored) |
| recolour | default and Enhanced turn into each other byte for byte (banks 10, 14-18); the approved sheet, read against its own layout with the map cleared, gives the Enhanced build exactly |
| JNext pace (600 updates, lockstep, cursor play) | default and Enhanced +0.00% all, thirds and worst window; interrupts and AY writes equal; hooks 2.28 / 1.96 ms an update (painting at run time had been +3.11%, 4.61 ms) |
| JNext flicker, frames 1200-1499, both modes | no out-of-step picture, vanished figure or transient |
| OverSpec soak, 15 min, both modes | no freeze; 15 different pictures; 18,021 / 18,032 updates (original 18,050), interrupts 44,659 / 44,696 (original 44,844) in 45,015 frames of frame-keyed play |
| OverSpec from the .nxc menu | patch menu (7 Enhanced colours), loading screen while patching, game menu, level text, play in both modes |
| .nxc | bare apply to the TAP = the loading build; Enhanced = the Enhanced loading build; 32 trainer combinations differ only at their bytes |

## Open

- Physical Spectrum Next.

## Hardware checklist

Start the .nxc with the TOSEC TAP present; the loading screen shows while it patches. Choose 2 (Kempston) or 3
(cursor), fire to start. Check: each figure kind in its own colour (and with Enhanced colours on, painted) against
every kind of scenery, black lines kept; figures cut at the cells of foreground tiles exactly as in the original; a room scroll (up and down) with
figures on the screen, a figure passing the HUD row; bullets, dynamite and explosions; pickups; death and the game
over screen; the music and effects (AY) at their normal speed; each trainer alone and all together.

## Lessons

- [kb lesson.archive-poke-translation: the archive POK was made for another build] None of the archive .pok's
  eight addresses holds the instruction it names in the TOSEC Z80, TAP or the recording (observed); each was mapped
  to the same instruction in this release (58356 -> 0xE40D, 65075 -> 0xFA5E, 64166 -> 0xFAB9, 63524 -> 0xF826).
- [kb lesson.disable-layers-on-nonplay-screens: stale figures over text screens] The first build left the last
  figures on the level text and the menu (the screen clear 0xAB0D) and over the game over box (0xE385): the commit
  ran only at the copier, which those screens never call (demonstrated: JNext soak sheet and OverSpec capture).
- [kb lesson.jnext-screen-shows-what-verifier-misses: picture checks only at commit points] The verifier compared
  pictures only at copier returns, and the recording clears the screen only before the first figure, so both
  stale-figure faults passed it. The verify now also checks every second frame end with no copier return, and
  unit cases cover the clear and the game over box.
- [kb lesson.store-to-load-neutralise: the first game to use it] Turning the masked draw's seven stores into loads of the same
  address keeps every T-state and contended access and leaves the composites with scenery only: no scratch memory
  (demonstrated: whole-recording lockstep, JNext pace +0.00%).
- [kb lesson.lockstep-replay-halt-rule: the first game to meet it] A lockstep replay loop of one's own must step past
  a HALT only when the last instruction run was the HALT, as rzxplay does; testing the next PC skipped a HALT and both
  machines desynced at frame 32,869.
- [local: the room scroll moves composites] 0xAE80 / 0xAEA4 move every composite entry of the dirty map 4 rows and
  0xA83E keeps composites, so figures composed before a scroll are shown two or three times at new places; the
  stored figures follow (a figure below the screen can scroll into view and needs its colour from the tile attributes).
- [local: two pattern halves and three commit points] A scroll's rebuilt images first went into the half on show
  and changed the old picture for a frame; then into a fixed other half, which after an 0xA267 flip was the half on
  show again. Tracking the half the last commit showed fixed both (the frame-end picture checks found them).
- [local: HUD cells] 0xA8C9 zeroes the dirty entries of the score and as many HUD icons as there are bullets,
  dynamite and lives at every copy: a figure cell there is never shown (seen when a scroll carried an enemy into
  row 1).
- [card patch.runtime-colour-map §Use / do not use] Painting at run time (each body pixel the kind's pen, then each
  painted pixel) made the Enhanced set +3.1% slower in JNext (hook 4.6 ms an update against 2.3); each graphics slot's
  painted image made in Python and copied in place of the build: +0.00%, 2.0 ms (demonstrated, 600 updates).
- [local: loading screen] The TAP holds no SCREEN$; the TZX's encoded loader keeps a clean copy of its picture at
  0xCF00 (SkoolKit tap2sna --tape-stop 56), while 0x4000 already carries its "Loading" counter.

## Friction

- reuse: [local: the lockstep verifier (two machines, hook fetches uncounted) is this engine's; nexclash/rick_dangerous.py verify]
- retries: [kb lesson.lockstep-replay-halt-rule: one whole-recording run] the HALT rule of the replay loop; the stale figures cost two builds
- environment: [local: env.sh sets TMPDIR from $PWD: sourced from the checkout it pointed at a missing folder and temp files went to /tmp until it was sourced from the run folder]
- environment: [local: OverSpec headless with a reused --data-dir resumed the file's last session (a .nxc opened in
  play, not at its menu): every run its own data folder]
- hand-rolled: [local: the TAP-target .nxc made by a run-folder script (nxc.py make --start, import-pok, set), as docs/NXC_PATCHES.md describes]
- scratch: [none: the run folder's scripts (census, slack, cheat checks, release) stay there as evidence; none is needed by another game yet]

## Technique use

- detect.pacing-structure: helped: the HALT, the wait for the next interrupt before the copy and the measured slack
  (1% of updates under 12,400 T) showed the hooks fit the game's own waits (JNext pace +0.00%).
- detect.gameplay-screen-readers: helped: scan --writers on the composite cells showed only the drawer, the cell
  copy and the copiers read them, so the draw's stores could be turned into loads.
- patch.restore-speed: used: every hook keeps the caller's NR 7 (unit cases at the four speeds, a negative control).
- patch.iff-safe-read: used: the copier, scroll and clear hooks save IFF with the double LD A,I.
- verify.update-locked-pace: used: probe 0xA749, cursor-key play, 600 updates in lockstep.
- verify.frame-layer-capture: used: JNext frames 1200-1499, no out-of-step picture or vanished figure.
- patch.scratch-redirect: no help: turning the stores into loads keeps the draw's T-states with no scratch memory.
- optimise.pattern-cache: no help: a per-object key of the build half's slots was simpler for 4 patterns a figure.
- patch.runtime-colour-map: used: the Enhanced set's images and override tables in banks 14-18, empty by default;
  recolour splices them and the palette (bank 10).

## Stage log

- 2026-11-29, stages 0-3 in one session (one brief): about 9 hours, about 300 tool calls, no user rounds (the owner's
  standing decisions applied).
- 2026-11-30, 1.1: the approved colours (a table by figure kind, data files), the Enhanced line from the approved
  painting (images made in Python), sheet identity and recolour; both modes verified, paced, stamped. About 4 hours.
