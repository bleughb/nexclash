# Seymour Goes to Hollywood (Code Masters, Big Red Software, 1991, 128K)

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `detect.routine-removal`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.iff-safe-read`, `patch.display-atomic-switch`

## Next session
Stage: 4 (hardware)   State: 1.1 published (1.0 played on KS3 2026-11-29); 1.2 (t_char: the player's box fault)
built 2026-12-20, not published or on hardware
Inputs (private): the TZX, the .pok, seymour-loaded.z80, seymour-start.z80, seymour_loading.scr, seymour-bot.rzx in
the references; seymour-guard.rzx in $NEXCLASH_RECORDINGS/seymour/ (MD5s below)
Branch: fix-report-seymour   Commit: the maintainer's   Checks: selftest --game seymour --verify --stamp, doccheck
Pending user answers: none
Start with: the owner's review of 1.2, then hardware ("Hardware checklist": the guard's bubbles)
Read: "Box fault", "Build", "Verification", "Hardware checklist" below
Open: 1.2 to jattree/nxc (owner's OK) and hardware; an Enhanced painting round; new cheats

## Current build
Seymour Goes to Hollywood 1.0 patches the TOSEC tape. The build starts at the tape loader's entry, feeds the loader
the tape's own blocks, lets the game unpack itself and then puts its hooks in. Seymour is a hardware sprite in bright
white with his own black detail; every object the game draws as a figure (pickups, the guard, the cars) is a sprite
in its own colour byte, its enclosed paper black, the rest see-through. Scenery, text and the panel stay on the ULA.
The loading picture shows while the patch is built. Options, all off: Original graphics, Infinite lives, Infinite
energy. 1.2: speech bubbles and their text cover the sprites as they cover the figures in the original.

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Seymour at the Movies (1991)(Codemasters)[128K].tzx (TOSEC; the patch target) | 55,982 | c1d1e7fea23bc9543064d17ee3ecc917 |
| Seymour at the Movies (1991)(Code Masters Ltd).pok (archive) | 66 | 02a609589660b30be52995c10b5ed735 |
| seymour-loaded.z80: `tap2sna.py -c machine=128 TZX` (SkoolKit 10.1), byte for byte | 65,779 | 4e632265fb3bd35f43f7d5adef3166fb |
| seymour-start.z80: the same with `--start 32932` (the loader's entry; the patch's start state) | 4,034 | 92e6b93668187ff91320c291aa154151 |
| seymour_loading.scr: the game's loading picture (unpacked; 0x4000 of seymour-loaded.z80) | 6,912 | a8e188e85ca400bd35e8c07e0ae7c06d |
| seymour-bot.rzx: `nexclash.py record` from seymour-loaded.z80, 94 episodes, 41,530 frames | 7,546,986 | cde19574f1eb67a767252b1cf8f8b3a9 |
| seymour-guard.rzx: one machine-played episode from seymour-loaded.z80, 2,591 frames (the guard's bubbles twice) | 81,499 | 73c768fd8fc137f0bbd6196debf7a380 |

No human play (the owner's choice, 2026-11-29). Rooms: 22, 12, 23, 21 and the title; game over twice, a new game.

## Facts (stage 0)
- Survey (each episode from its own snapshot): 41,624 frames, 41,249 interrupts; GATE OK. The unreached CALL 0x8BB6
  -> 0x8A08 is the bank-call helper (a sound entry), not a plotter. kb: docs/kb/games/seymour.json.
- Tape: BASIC `RANDOMIZE USR 23768` puts a 389-byte loader at 0x8000 and a 256-byte unpacker at 0x5B00 (JP
  0x80A4). The loader tests 128K (0x5CD0) and loads with its own LD-BYTES at 0x8000: block 1 (5,354 to 0x8200, run:
  the Code Masters picture), 2 (4,883, bank 1, unpacked in place: the loading picture to 0x4000 and bank 1 0xE500),
  3 (32,375 to 0x8189: the packed game), 4 (10,191, bank 4), 5 (2,030, bank 6); then 18 bytes at 0x5CD0 unpack
  0x8189 -> 0x5F80 and JP 0xA980 (operand 0x813D: `LD HL,0xA980` at 0x816F). Packed blocks start "HR".
- seymour-loaded.z80 is the end of the tape, still in the loader (PC 0x808C, block 5's last bits): the game unpacks
  itself in the recording's first episode. The game's own entry 0xA980 shows the loading picture (bank 1 0xE500),
  moves the unpacked game into place (0x5F80 -> 0x5B00, 18,944 bytes, LDIR at 0xA9A7), tests for a Kempston joystick
  (about 2.2 s) and builds its tables (bit reverse 0xA500, rows 0xA8F0).
- Machine: 128K; in play IM 2 (I 0x89, handler 0x8888), the handler pages with unlocked 7FFD writes (bank-call helper
  0x8A01 / 0x8A08: bank 0 for 0x88B6, bank 4 for the AY player at 0xC00F) every frame, so MMU slots 0 / 1 go back to
  ROM every frame (as Prince of the Yolkfolk 128K): hooks in the whole alt ROM image. Bank 3 never touched; bank 1
  0xC040-0xE4FF never touched after the load. The handler switches SP (the plotter POPs graphics) and uses the
  alternate set, saved and restored.
- Pacing (card detect.pacing-structure): the update 0xABF2 waits at 0xAC33-0xAC3A until the handler's counter 0x88FC
  moved 4; ep42: 65 of 66 updates 4 frames, about 285,000 T each. Seymour is plotted / erased by the handler. Pace
  probe for later: 0xABF2.
- R: no LD A,R / LD R,A runs in any of the 94 episodes (the only ED 4F / ED 5F pairs, 0xF138 / 0xF13C, are graphics).

## Rendering model (observed)
- Seymour: a TID-family masked plotter with an XOR undo buffer, run by the handler: 0x88B6 runs the plot 0x8FD5 when
  0x8882 = 0 and the erase 0x9244 otherwise (JPs at 0x88D1 / 0x88D4; also JP 0x8A6F, JP 0x8C15, CALL 0x8A32). Frame
  0x8886, X 0x8800 (4-pixel units), Y 0x87FF, mirror 0x8802 bit 7 (bit-reverse table 0xA500). Frames 0-17 in bank 0
  (table 0xC27C; 0-13 24 pixels wide, 14-17 40 wide, 14-24 rows), 18-27 in bank 4 (table 0xE000, 40 wide; the plot
  pages bank 4 itself at 0x8FF1). Rows from the table 0xA8F0. Ten screen writes `LD (HL),B` (PLOT_W); XOR deltas
  to the undo buffer 0xA860 (144 bytes); the eraser XORs them back (0x927E-0x9294). It writes NO attributes: Seymour shows the ink and
  paper of whatever cells he crosses.
- Objects and scenery: Prince of the Yolkfolk's object plotter (survey: 0xA3FF = its 0x8D83, 1.00; 0xA207 / 0xA20A ~
  its 0x8B8C, 0.94). 0xA207 = frame lookup 0xA13E (table 0xCC80, data 0xCE80, bank 0) + colour fill 0xA15D + plot
  0xA20D. The colour fill paints the figure's cell rectangle with its own colour byte (0x881A = flags AND 0x47; when
  0x881D is set, XOR 0x47 and over the cell) into the screen attributes or the attribute buffer (base 0x8825). The
  plot overwrites nibbles (4-pixel steps) or XORs them (0x881C, flags bit 3: NOP / XOR (HL) self-modified at 0xA365);
  mirrored via 0xA500.
- Callers: room scenery from the room data (0xB295, static), objects (167 records of 12 bytes from 0x959B; first-draw
  table 0x94F3, update table 0x9547) through 0xB3FB (colour fill unless flags bit 4), text (0xA0F6, ROM font), the HUD
  item window (bank 4 0xC2A9 / 0xC2C7, colour 0x4E), the pocket strip at the top (0xAF68 / 0xAFA7, XOR), room clear
  0xA4A1 (attributes 0 + wipe 0xB2BD), room redraw 0xB190 and its attribute copy 0xB1A8 (buffer OR 0x40).
- Objects through 0xB3FB in the recording, each in its own colour byte: items (room 12), the guard (room 23, frame
  104), two crashing cars (room 21, 0x95BF / 0x95CB, frames 196-199, 199 XOR-erased by 0xBAF4; colours 0x44-0x47).
- Screen readers: none reads Seymour's pixels (ep01, 05, 42, 88); the object plotter overwrote drawn-player bytes
  25 times (0xA366: XOR ghosts the build will not have). Nothing reads the screen attributes. The floor test
  0x8D22-0x8DAB reads screen pixels in cells whose attribute-buffer byte has no BRIGHT bit (object buffer fills count).

## Packaging (the patch target is the tape)
- seymour-loaded.z80 as the start would carry 19,936 residual bytes (unpacked pictures and screen).
  seymour-start.z80 (the loader's entry) carries 565: system variables / BASIC, the ROM's UDGs and stack at
  0xFF25-0xFFFE and the 128K editor's workspace in bank 7. No game code.
- The build: the loader's five blocks as Next pages 32-40 (banks 16-20), which the .nxc takes from the player's tape
  (`--tape-bank 16..20`). t_feed replaces the loader's LD-BYTES (JP at 0x8000; the block chosen by its length) and
  copies through MMU slot 3 with interrupts off as the loader has them, leaving the registers and 32919 as the
  game's routine does. t_inst (the
  operand of `LD HL,0xA980` at 0x816F) writes a JP to t_inst2 over the entry code's XOR 255 at 0xA9AB after
  checking it; t_inst2 runs after the game's copy into place, checks every game site against its original bytes
  (any difference: none written, the game runs as the original), writes them, applies the chosen options and goes on
  at 0xA9B0. The unpacker runs from 0x5B00, so the stub puts the printer buffer back after NEXLOAD.
- Loading picture: packed on the tape, so the loading build carries it as its header screen (SCR1) and the .nxc
  shows it while patching (build_screen=nex), as Elite and BraveStarr.
- Tape start (docs/NXC_PATCHES.md 2): seymour_tape_start.z80 = seymour-start.z80 + t_feed's 105 bytes at FEED
  0x5E00 (spent BASIC; the copy into place overwrites it) + JP 0x5E00 at 0x8000; the installer stays in SIT1.
  delivery_tests: 0x80A4 to 0xA9B0 with no LD-BYTES, RAM and registers but R as seymour-loaded.z80 run there;
  negatives: no JP (tape wait), block 3 a page off.

## Design (approved 2026-11-29: the standing decisions; the owner chose option A for Seymour)
1. Sprites: Seymour (every plot and erase) and every object drawn through 0xB3FB (pickups, the guard, the room-21
   cars, any moving object). Room scenery (0xB295), text, the HUD item window, the pocket strip, room clear and
   redraw stay on the ULA.
2. Scenery, HUD, score and text on the ULA.
3. Depth: Seymour in front of the objects (the handler redraws him every update), objects in front of the ULA;
   objects among themselves by slot.
4. Colours: Seymour bright white with his own black detail (the owner's choice: he has no colour byte); objects
   their own colour byte at each draw (ink = flags AND 0x47, BRIGHT from bit 6), enclosed paper black (flood fill
   from outside, 4-connected), the rest transparent; no white outline.
5. Message windows: the game draws its bubbles and text over Seymour and the objects; t_char takes each drawn cell
   out of the sprites under it, as the original's ULA (1.2; 1.0-1.1 had no window hook: "Box fault").
Start: DivMMC automap off, all 128 sprites hidden, palette, the sprite clip window = the play area (8-247, 48-183).

## Build (asm/seymour_hooks.asm, nexclash/seymour.py, docs/profiles/seymour.json)
- Alt ROM image 1 = Sinclair's ROM + 948 bytes of hooks at 0x386E (the handler's 7FFD writes reset slots 0 / 1
  every frame). Hook page = Next page 25 (bank 12's upper half), mapped at slot 3 while a hook runs with interrupts
  off: state, nine object slots, the game-site table, the scenery-only attribute buffer, the figures shown (0x6620),
  the atlas index and 1,330 bytes of helpers at 0x7A00. Every hook: registers kept, IFF read twice, the caller's NR 7 on the stack, 28 MHz.
- Atlas (built at build time from the game's own plotters, run on a 0x00 and a 0xFF screen from the game set up by
  400 frames of seymour-loaded.z80): Seymour 28 frames x 2 mirrors, objects 256 frames x 2 (frame 187, over 6
  sprites, left out: no object uses it); 4-bit 16 x 16 patterns, value 1 ink, 2 black; 20 pages from page 44
  (163,840 bytes, identical patterns shared). Palette offset n: index 1 = Spectrum colour n, index 2 black.
- Seymour: t_plot at 0x8FD5 (the displaced LD A,(34946) after it) shows frame 0x8886 with mirror 0x8802 bit 7 at
  X * 4, Y (atlas offsets) in sprites 122-127, the new picture into the other pattern half (108 / 114), then the six
  attributes; a plot that draws nothing (0x8882 set, 38860 = 254) hides him. The ten plot writes and six erase writes
  are NOPs. t_erase at 0x9244 marks a pending hide when he was drawn; t_plot clears it; t_isr at the handler's music
  call 0x88A3 hides him when no plot followed.
- Objects: t_obj (0xB431) finds the object's slot by its record IX (or a free one of nine; none free: the game draws
  it on the ULA as the original), NOPs the nine pixel writes of the object plotter, runs it, puts them back and shows
  the object (6 sprites and 12 patterns a slot, double buffered); an XOR draw of the same picture hides it, any other
  draw shows. t_fill (0xB42C) skips the colour fill only into the screen attributes. t_objs (0xB1A5) keeps the room's
  attribute buffer before the objects are drawn into it; t_acopy (0xB1A8) copies that scenery-only buffer to the
  screen (OR 0x40) and leaves the loop's registers; the game's buffer keeps the objects' fills for its floor test.
  t_clear (0xA4A5, the room clear's wipe) hides and frees every object.
- Boxes and text (1.2): t_char at the print routine 0xA091 (PUSH AF / BC / DE displaced) takes the character's
  cell (8 x 8 or 16 x 16 at 34935 x 4, 34934, clipped by 0xA4FC-0xA4FF) out of every figure shown (fig_show records
  them at 0x6620): each pattern copied once from the atlas to page 26 (bank 13, not in the build), masked, uploaded
  over the one shown; the next fig_show puts it back. Guard recording: max 38,972 T (plot 40,895 T).
- DMA (docs/DDMA.md): at most 768 bytes a draw by OTIR at 28 MHz; zxnDMA would save under 0.6 ms: no DMA route.
- R: the game never reads it (no LD A,R in 94 episodes), so R is not preserved.

## Feasibility
- Removal experiment (detect.routine-removal, 128K): object pixel writes and screen colour fills undone after each:
  94 of 94 episodes identical, 72,525 writes undone. Negative control (the same writes undone on room-scenery draws,
  0xB295): 2 of 2 leave the recording.
- Budgets (ep01 + ep42, uncontended T): plot median 11,364 (max 19,501), erase 19,169 (max 26,820), handler 5,024
  (p90 23,741, max 34,895).

## Verification (auto, selftest --game seymour --verify --stamp)
- Replay (each episode from its own snapshot; the first from the game's copy into place): at every hook site the
  original and the patched code from the same state to the same return: registers but R and T, 128K of RAM but the
  screen, sites and dead stack; the patched screen unchanged (the attribute copy: the scenery-only buffer); the
  sprites against the pixels the original drew (ink set, black clear, every new ink pixel shown, colour); Seymour
  hidden after an erase with no plot; objects hidden at a room clear; at every handler call every figure shown still
  drawn in the original; at every character printed (1.2) no sprite pixel left in its cell, none changed outside it,
  the original drawing only inside it; alt ROM never written; slots 2-5, speed and IFF as on entry.
  seymour-bot.rzx (94 episodes, 41,530 frames) IDENTICAL: 6,465 plots (6,465 pictures), 6,448 erases (144 hides),
  41,248 handler calls, 918 object draws (835 pictures, 83 XOR), 918 fills, 160 room clears, 163 buffers kept, 173
  attribute copies, 11,392 characters (10 over a figure, 192 sprite pixels); 45,979 still-drawn checks.
  seymour-guard.rzx (2,591 frames) IDENTICAL: 2,658 characters (12 over a figure, 244 pixels), 397 plots.
  The event machines take no interrupt, so int_active = 0 (SkoolKit's LD A,I window left 2 characters' IFF off).
- Loader (loader_check): the NEX booted (with and without NEXLOAD's printer buffer) through the fed loader, the
  unpackers, the copy into place and the installers to 0xA9B0: all 131,072 RAM bytes (dead stack apart) and every
  register but R as the recording with the sites written (both builds). ROM paths from 0xA9B0: pass on every build.
- Unit cases (states sampled across the run): every hook at 3.5 / 7 / 14 / 28 MHz with interrupts on and off; an
  object with no slot free (drawn on the ULA as the original); an XOR draw of an object not shown (shown); the room
  clear with every sprite shown; the installer as expected, with one site changed, with each of the 7 options.
- Negative controls (each caught): Seymour's pictures mirrored the wrong way; the erase never marking the hide; the
  music-call hook leaving 28 MHz; the object writes left on; the colour fill left on the screen; the room clear
  leaving the objects; the attribute copy with the objects' colours; box characters leaving the figures on (1.1:
  32 characters on seymour-guard.rzx).
- JNext on 1.0 (docs/CHECKS.md, probe 0xABF2, plain build as control): x, y, room as lockstep state: 0 updates in
  lockstep (y 129 against 128), so pace without: -0.05% over 440 updates (worst window +1.37%); interrupts, longest
  gap and AY writes as the original. Flicker (frames 3000-3299): none. Soak (15 minutes): no freeze, loop or crash.
- Timing: an interrupt during an object's plot sees it half drawn; the still-drawn check skips that slot until 0xB434.

## Box fault (player report on 1.1, 2026-12-20: "sprites shown through dialog boxes and garbled text")
- Reproduced in OverSpec (published .nxc, fix on, default colours; original = the plain .nex): room 23, Seymour
  jumps into the guard from X 32 and the bubble opens with him frozen at X 38, Y 117. The original draws the tails
  over Seymour's head and the guard's hat; 1.1 shows both sprites over them (52 / 79 pixels). Text: a five-line
  message (constructed: 0xBB75 = 0x3E in both builds) goes below the speaker (0x9D9F) and 1.1 shows the figures over
  the words; the ULA there is the original's byte for byte, so only the sprites garble it.
- Cause: bubbles and text print through 0xA091 (box characters via 0xA0DC, text via bank 4 0xC290, both into
  0xA20A); 1.1 hooked only 0xB431 / 0xB42C. Missed: the still-drawn check needs half a figure's ink gone, and
  seymour-bot.rzx covers figure pixels in 10 characters only. Fix: t_char ("Build"); proof: "Verification".

## NXC (python -m nexclash.seymour nxc REFERENCE_DIR BUILD_DIR OUT.nxc PATCH_BY; docs/NXC_PATCHES.md 2)
- 1.2 (2026-12-20, test copy, unpublished): the same route and menu; 62,099 bytes, MD5 61e03fed (patch-by Jon
  Attree); every combination rebuilt exactly; nxc.py --bare of each toggle equal to its build; fix off as 1.1's.
- 1.1 (2026-12-01, published): `--start` seymour_tape_start.z80; 673 bytes in 30 sites; fix off = tape start +
  blocks (delivery_tests; JNext: 0xA9B0 at frame 740, no ROM LD-BYTES). 1.0: `--start` seymour-start.z80,
  `--tape-bank 16..20`, 565 bytes in 28 sites, build_screen=nex.
- Options as toggles (one hook-page byte each, all off): Original graphics (the installer writes no site), Infinite
  lives and Infinite energy (logic: the installer writes each cheat's byte after the game is unpacked; trainers
  would poke the packed start). Every combination (7) rebuilds its own build exactly.
- OverSpec (1.0, the .nxc with the TZX beside it): menu, loading picture, title, play in two rooms, Original graphics.

## Cheats (archive .pok; checked against the code and in play on the original; .nxc options)
| Name | POKE | Code | In play |
|---|---|---|---|
| Infinite lives | 0xABA3 (bank 2) = 0 | NOPs `DEC (HL)` on lives 0x8869; the following `JP NZ,0xAB5D` stays taken (0xAA78 returns NZ) | ep87: a death leaves lives 3, in step with the recording all 240 frames |
| Infinite energy | 0xC24C (bank 0) = 0 | NOPs `SUB B` on energy 0x886B (the only decrement; every hazard calls 0xC241) | ep42: the guard's hit leaves 20 (original 15); ep88: the room-21 car no longer kills |
Both kept, as options (the installer pokes the unpacked game; unit cases check each combination). New cheats: none
found that adds to these (every hazard goes through the one energy routine; no time limit, the clock counts up).

## Open
- Hardware: 1.0 played (KS3); 1.1 and 1.2 not tried.
- An Enhanced painting round (Seymour's 28 frames, the objects).
- New cheats nobody has published.

## Hardware checklist
Open the .nxc with the TZX beside it on a Next (1MB is enough: banks up to 47). Check: the patch menu; the loading
picture while patching; the game loads itself, the Code Masters and Big Red screens and the title; Seymour white with
his black detail everywhere (walk left past the limo, the Studio Entrance's wall and hedge); the sunglasses and
other pickups in their colours and gone when picked up; the guard; the cars on The Main Road (colours change between
crashes, no car left behind after its crash); speech bubbles covering Seymour and the guard as in the original
(jump right into the guard from just left of him); a death, game over and a new game; each option; speed
and music as the original; F8 speed choices kept during play.

## Lessons
- [doc docs/NXC_PATCHES.md §2. A tape target] A packed tape: start at the loader's entry, feed its LD-BYTES from the
  tape's raw blocks held as extra banks, install the hooks at the final jump; demonstrated by all 131,072 RAM bytes
  equal at the game entry (observed, simulator only).
- [doc docs/NXC_PATCHES.md §2. A tape target] A feeder with no absolute jump moves into the start as the build's own
  bytes, at RAM the game overwrites later: TAP1 delivers, builds unchanged (demonstrated: delivery_tests, JNext).
- [local: the player plotter writes no attributes while the object plotter fills its own colour byte] The colour rule
  splits by plotter (observed over 41,624 frames).
- [kb lesson.overwriters-leave-ghost-pixels: Seymour's eraser after an object overwrite, 25 times in 4 episodes] The
  build will not show the original's ghosts (observed).
- [local: an object's colour fill can target the attribute buffer the floor test reads] Skipping it for sprites must
  keep the buffer writes (observed in code).
- [kb lesson.undo-writes-removal-128k: the object writes, 94/94 episodes identical, scenery control detected] A 128K
  removal test that undoes each write keeps the recorded instruction stream (demonstrated; routine_skip.py is 48K).
- [doc docs/NXC_PATCHES.md §2. A tape target] The game's own entry moved its code after the loader's jump (0x5F80 ->
  0x5B00), so the first installer missed every site; a second stage written into the entry code fixed it
  (demonstrated: loader_check equal at 0xA9B0).
- [doc docs/NXC_PATCHES.md §4. Cheats] Archive POKEs cannot be trainers on a packed start (they poke the packed
  start state): logic toggles the installer applies after unpacking (demonstrated: 7 combinations rebuilt, unit cases).
- [kb lesson.interrupt-mid-hook-figure-half-drawn: Seymour's objects] A still-drawn check at interrupts must skip a
  figure whose original routine the interrupt cut in half (demonstrated).
- [kb lesson.pace-lockstep-handler-figures: Seymour moves in the handler] Pace lockstep fails from the first update
  when two builds boot a frame apart (observed in JNext).
- [local: the room's attribute copy carries the objects' colour fills] Kept the game's buffer for its floor test and
  copied a scenery-only copy to the screen instead (demonstrated: acopy 173 identical, negative caught).
- [doc docs/LEARNINGS.md §2.1d XOR engines] Design 5 waived the window rule on a recording with no bubble over a
  figure; the game places bubbles by the speaker, so the guard's covers Seymour mid-jump. Mask box cells out of the
  sprites; find box placement in code (demonstrated: guard recording, OverSpec, negative caught).
- [local: the still-drawn check needs half a figure's ink gone] A bubble tail passes it; the per-character check
  catches the 1.1 behaviour (demonstrated: 32 characters on the negative).

## Technique use
- detect.pacing-structure: helped (the 4-tick wait at 0xAC33)
- detect.gameplay-screen-readers: helped (no reader of the player's pixels; the floor test's buffer rule)
- tools/probes/pacing_census.py: helped (its --limiter does not fit a counter wait)
- detect.routine-removal: helped (object writes display-only; the scenery control proved the method)
- patch.whole-altrom-image: used (hooks at 0x386E)
- patch.restore-speed: used (every hook; unit cases at four speeds)
- patch.iff-safe-read: used (every hook)
- patch.display-atomic-switch: used (the other pattern half, then the attributes)
- verify.update-locked-pace: corrected (no lockstep state: lesson pace-lockstep-handler-figures)

## Lesson use
- lesson.overwriters-leave-ghost-pixels: no help: ghosts, not boxes over sprites (LEARNINGS 2.1d sharpened)

## Friction
- reuse: [tool nexclash.hooklib] NextModel under the verifier with an MMU and 7FFD; nextboot.boot for the loader check
- retries: [local: the installer first ran before the copy into place; negative lines holding "MISMATCH" failed a stamp]
- environment: [none: OverSpec headless and JNext, as other runs]
- hand-rolled: [local: the tape .nxc chain is nexclash.seymour make_nxc]
- scratch: [local: 1.0's in runs/seymour/to-test/work; 2026-12-20's in the fix round's run folder]

## Stage log
- 2026-11-29: stages 0-1 (about 1 h, 130 tool calls, 0 user rounds); stages 2-3 (engine, atlas, feeder, installer,
  verifier, record, .nxc, OverSpec; about 3 h, 200 tool calls, 1 user round).
- 2026-12-01: the tape start (the fix off runs without a tape), .nxc 1.1; every build byte for byte as before.
- 2026-12-20: fix round on the player's box fault: OverSpec reproduction, cause, t_char, guard recording, character
  check and negative, OverSpec after, test .nex and .nxc 1.2.
