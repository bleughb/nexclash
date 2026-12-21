# Renegade III - The Final Chapter (Imagine, 1989, 128K) - engine `renegade_3`

Techniques: `detect.pacing-structure`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`, `patch.runtime-colour-map`

## Next session

Published: jattree/nxc Renegade III 1.3 (1.2 figures by default, painted scenery under Enhanced). The default here is
1.2's byte for byte ("Version 1.2"); Enhanced here is still 1.1's figure painting (never published). Open: a Spectrum
Next; an owner play of this default; the JNext pace spread (-17% to +7% per seed, not rerun for
1.2); 2 out-of-step frames at screen flips in 1,600 (the pen converter's route, now also the default's); starting in the
castle or the future. A repaint of Enhanced: `python nexclash.py recolour` on the Enhanced build with the painted
sheet, its `_colours.json` to `docs/profiles/renegade_3_enhanced_colours.json`, then `selftest.py --game renegade_3
--verify --stamp`, views. Re-stamping unchanged builds: NEXCLASH_ROM_PATHS_CACHE=off.

## Inputs

- Start: `renegade3-start.z80`, MD5 `c74603710b5b034e7b1529249b37c2fe`: the recording's own start (the menu, PC $6064
  inside the interrupt routine, 7FFD $10), byte-identical to the SpeedLock 4 and TAP loads in code and data.
- Target for the .nxc: `Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K].tap`, MD5
  `2266bfd0c2f99c6e7c7d233b3ca1dadd` (TOSEC, plain blocks; the same game code as the SpeedLock 4 tape, MD5
  `26de70519e6566475c5cba15cf3559b3`, whose turbo blocks make a tape table too big for the loader).
- Recordings (all replay in step):

| Recording | MD5 | Frames | Reaches |
|---|---|---:|---|
| renegade3.rzx (SPIN, human) | `738a8107fca790ffe274b54fe074caf1` | 58,440 | menu, all four zones, every zone-complete card, the ending |
| renegade3-gameover.rzx (machine-played) | `af511c489158450fdb78c021f8dd1840` | 6,241 | from the start: keyboard, no input; four lives lost, GAME OVER, the hi-score table, the menu, a second game |
| renegade3-timeup.rzx (machine-played) | `6b00e2146e2967b69a6b8d87ecb77d38` | 2,902 | renegade3.rzx at frame 30,000 (castle, score 17,710) with the clock poked to 0:05 in its snapshot: OUT OF TIME, GAME OVER, the hi-score name entry (Sinclair keys 6/7/0), the table, the menu, a second game |

## Facts

- 128K. IM 2 (I $9F, vector $9FFF -> $6060): music (pages bank 7 at $C000 and back to bank 0) and the clock tick
  ($98A5) every frame; interrupts on in play. No frame sync: the main loop runs flat out, about 3.6 frames an update.
- Main loop $876D: restore the backgrounds ($9887), logic ($813D, $D803, $86DF), draw every figure ($9849), panel,
  the copy ($9C11 at $87AD), loop. A new screen (flip-screen, $80BF) draws 10 rows of tiles into the buffer
  ($A0B8), draws the figures and enters the loop at its restore.
- Buffer: bank 0, screen layout at $C000 (char rows 0-19: $C000-$CFFF and $D000-$D77F's first 128 bytes of each
  line block). The copy (unrolled LDI / LDD, constant work, ~91,000 T plus contention) writes it to $4000.
- Draw list $8E00-$8E6F: 8 entries (record offsets, $FF = none) placed by depth; the draw walks it up from $8E00,
  the restore down from $8E6F. Records $8F00 + 32 n: +0 bit 0 drawn, +1 graphic, +3 height (lines), +4 width
  (bytes), +5 line ($D8-$FF above the area, $A0-$D7 not drawn), +6 column + 8, +7 bit 0 mirrored, +8 undo pointer.
- Blit (normal $9424, mirrored $9540 through the bit-reverse table $9B00): per byte (mask, graphic) pairs, row by row;
  background pushed to the undo stack ($BFC0 down), then (background AND mask) OR graphic. Byte columns, any line.
  Graphics at $6852-$7F0E (player, time capsule), $AA00-$B549 and $D800-$FFFF (bank 0; each zone's own, copied in
  at its start).
- Readers of the buffer (whole recording, `scan --writers`): only the blits (background) and the copy. No gameplay
  pixel test.
- Zone attributes: black paper, ink bright yellow ($46), yellow ($06), white ($07), bright white ($47): a figure's
  graphic bits show in the scenery's ink, its body is black paper.
- Screen clear $A043 (every card: zone start, OUT OF TIME, GAME OVER, hi-scores, the ending).
- The game reads R at $8363 (zones 0-3) and $FE4C (zone 3) for randomness; ROM reads only $0000-$00EF (the music,
  and the blits of a figure whose graphic pointer is 0).
- Hidden developer mode: holding Q+T at the menu sets $A041: in play Q+T then completes the zone and the clock
  never runs out.

## Design

| Site | Original | Hook |
|---|---|---|
| $87AD | CALL $9C11 (the copy) | e_copy: sprites from the draw list (28 MHz, its time to the pace debt); the game's restore early (caller's speed) unless a life was lost; the copy (28 MHz) in a pace window |
| $876D | CALL $9887 (the restore) | e_top: nothing if e_copy restored (V_DONE), with the registers and R the restore left; else the restore |
| $9849 | CALL $A155 (draw pass) | e_draw: V_DONE off (a life lost redraws the screen and draws before the loop's restore) |
| $A043 | LD HL,$5AFF (screen clear) | e_cls: sprite layer off, cache emptied |
| $65EB | LD HL,$A035 (a new game) | e_new: the start-zone trainer byte (0 by default: nothing) |

- The ULA only gets scenery: the buffer is restored before the game's own copy, which runs unchanged. Memory after each
  update equals the original's. A life lost ($87B1 set before the copy): the original leaves for $9661 and never runs
  the loop's restore, so the build skips the early restore too; its copy shows the composed buffer, under the sprites.
- Sprites: 16x16, 4-bit, a figure's w x h box in tiles (at most 4 x 4); ink nibble 1 (black), body nibble 2 (the
  kind's palette offset), the rest transparent; mirrored figures built mirrored (Z80N MIRROR). Draw order = sprite
  order; clip window the play area (0-255 x 0-159).
- Pattern cache: 64 entries (graphic, size, mirror), emptied at a clear and a zone change; 128 slots, new patterns only
  in slots no sprite of this or the last update shows. At most 57 tiles in an update; no slot: dropped (unit case).
- Interrupts stay on in every hook; the work page (page 25) at slot 2 with its own stack (the interrupt routine never
  touches $4000-$5FFF); hooks in alt ROM images 0 and 1 at $2000. Boot: the tail at $BC00 jumps to boot_resume.
- Pace (hlib_pace): the commit's time to the debt; the early restore outside any window; a window over the copy at 28
  MHz waits for TGT_COPY less the debt: 7,050 sixteenths of a line (100,500 T; the original's copy 99,600-103,400 T in
  JNext, probes at $87AD and $87B0). R: every hook leaves R as the original. DMA: not used (the conversion is the cost;
  the copy is the game's own code).

## Colours

1.0 (approved by the owner, 2026-11-30): ink black on every figure (Target Renegade's owner choice), the body colour by
kind of figure (palette offset). 1.1 Enhanced: the owner's painting ("Version 1.1").

| Kind | Body | Basis |
|---|---|---|
| The player, people (cavemen, Egyptian soldiers, knights, future thugs) | grey (white without bright) | owner choice: Target Renegade, "all characters grey" |
| Dinosaurs, aliens | green | proposal |
| Pterodactyl, birds | red | proposal |
| Mummies | bright white | proposal |
| Jackal guards, robots | cyan | proposal |
| The time capsule | magenta | proposal |
| Eggs, fire, shots | yellow | proposal |
| Flying craft | blue | proposal |

The kinds are graphic address ranges per zone (`RANGES`). No Renegade III graphic matches a Renegade or Target
Renegade bitmap (row search of every graphic in both games' memory), so Target Renegade's painted Enhanced colours
cannot be carried. In the castle the scenery ink is white without bright, the same grey as the people's bodies.

## Results

| Check | Result |
|---|---|
| Differential, renegade3.rzx | 58,440 frames, 16,482 pictures, 65,513 figures, 28,337,172 sprite pixels, 0 wrong; ULA play area = the restored buffer; memory, registers with R, MMU, speed, stack equal at every event |
| Differential, renegade3-gameover.rzx | 6,241 frames, 1,302 pictures, 6,561 figures, 2,579,174 sprite pixels, 0 wrong (6 copies with a life lost, no early restore) |
| Differential, renegade3-timeup.rzx | 2,902 frames, 394 pictures, 1,437 figures, 577,007 sprite pixels, 0 wrong |
| Figure model | at every copy (no life lost) the model's bytes rebuild the original's composed buffer from the restored one, byte for byte |
| Unit | 15 changed site bytes refused; 6 trainer bytes; every event at incoming speeds 7, 14, 28 MHz; the clear with 128 sprites shown; the start zone byte; no free pattern slot (dropped cleanly) |
| Negative controls | no early restore 786, body pixels left out 262, mirror ignored 232, cache ignores the mirror 111, R one off 262: 5 of 5 caught |
| JNext pace (cspect-next-1gb-fixed card, R and clock frozen in both builds) | update-locked against the plain build: -0.72% over 120 updates (quiet -1.6%, busy -2.4%; seed 1, target 7,050); interrupts 50.00 a second both, longest gap 20.3 ms both. Probe pairs, same game state, updates 2-13: the hook within -8 to +5 K T of the original's copy plus restore across targets 6,700-7,200 (run-to-run spread about 4 K) |
| NXC | 37,185 bytes, MD5 `668cc1a40b8b517cc925f680aab2ab10`; 99,058 bytes from the tape, 4,655 carried; the loading picture while patching; bare = the loading build, all 5 trainer selections = the engine's own builds byte for byte |

Outputs: plain `f1aaee79a6bcb508e3767abeef964bde`, sprites `9b3ca9a109f460fad4365f343da94780` (with the loading picture
`ddd85b5ea1123ef3cfafbfb0b17e52d1`). `selftest.py --game renegade_3 --verify --stamp`: PASSED and stamped 2026-11-30
(4 checks, boot OK) on 7940c27a plus this work. Not run: flicker and soak, OverSpec, hardware.

## Cheats

No .pok exists for this game (ZXDB and the 2011 collection). All read from the game's code, played on the original
(machine runs from the menu, 5,000 frames idle):

| Menu | Change | In play |
|---|---|---|
| Infinite energy | $963B DEC A -> OR A (the hit, energy $8BEA) | energy stays 8, no life lost |
| Infinite lives | $9664 DEC (HL) -> AND (HL) (lives $A035) | lives stay 4 while the energy runs out over and over |
| Infinite time | $98AD DEC (HL) -> OR H (the clock's tick returns at once) | the clock stays at 6:00 |
| Q+T skips a zone | $8791 LD A,($A041) -> LD A,1 (the game's own developer key, always on) | Q+T in play: the zone-complete card, the next zone (and +2 lives, as the game gives) |
| Start in Egypt (new; fixed in 1.1) | work-page byte 1, e_new sets the zone ($A034) at a new game; 1.1: a 14-byte helper at alt ROM $2A00 (free hook-page space) and $60EC LD DE,$AA00 -> CALL $2A00 | unit cases: the zone set, nothing else changed; the game's zone loader run from the start state with the cheat's bytes: zone 1's graphics at $AA00 and $D800 (1.0's bytes alone: other graphics); OverSpec from the 1.1 menu, both colour sets: the Egyptian zone with its mummies and jackal guards |

Start in Egypt in 1.0 gave ENTER THE EGYPTIAN ZONE, then an empty play area with the clock running (OverSpec, the
published 1.0 and 1.1 alike, 2026-11-30): the zone loader ($60BF) streams each zone's graphics from banks 1, 3, 4, 6 in
zone order, and only zone 0's path resets the stream pointer ($6127, bank index $6133); a game that starts in zone 1
read zone 0's data as zone 1's. 1.0's play test had not looked at the play area. 1.1's cheat also points the zone 1
path at a helper that sets the pointer to zone 1's place in the stream (bank 1 + $2F50), the same place a game coming
from zone 0 has: normal play is unchanged, and the default build does not hold these bytes (trainer bytes only).
Left out: starting in the castle or the future the same way (zone 2, 3) gave ENTER THE MEDIAEVAL / FUTURE ZONE and
then a blank play area with the clock stopped, likely the same stream pointer (not followed up). Q+T from the start
reaches them. Infinite energy, lives, time and Q+T are new as well: no POKEs exist.

## Version 1.1. Enhanced colours

The owner approved the painting on 2026-11-30 (`Renegade_III_PAINTING_SPRITES.png` and its layout, reference files),
read back unchanged into `docs/profiles/renegade_3_enhanced_colours.json` (11,884 graphics pairs). Enhanced colours is a
menu line that starts off; the default stays 1.0 byte for byte. Only banks 10 (palettes), 12 (one CALL operand, the
work page) and the new pen banks 13-22 differ.

- Hooks: the same source with ENHANCED (`asm/renegade_3_enhanced.asm`, its profile; every entry point and the tail at
  the same address). `fill` calls `tile_e` in the work page ($5600): pattern byte = (body mask AND the pair's pens) OR
  ink (TB0 holds the masks); mirrored, the pen bytes reversed, nibbles swapped. The palette offset by the zone's
  colour ranges as in 1.0, now by bank. The debt is read every tile (`hlib_debt_tick`).
- Data (`nexclash/renegade_3_paint.py`): each zone's graphics from the loader's stream ($60BF / $6129: banks 1, 3, 4,
  6; per zone an $AA00 then a $D800 block: $B50 / $2400, $A24 / $2000, $1018 / $2500, $FAA / $2800 bytes); figures from
  each zone's table at $E676 (55 slots): 133 shapes. A body pixel takes its painted colour, unpainted its figure's 1.0
  colour; shapes sharing a pair stay in one bank; 8 banks of at most 15 colours, black pen 1 (14, 13, 13, 13, 13, 15, 13,
  12: the review's packing); 6 to 11 ranges a zone, zone 4 as 3, above 4 as 0. Pens: 4 bytes a pair at 2 A AND $1FFF of
  its zone's page for that 4K (19 pages with a zero page); PMAP gives each zone and 4K the page and its check byte.
- Interrupts: the interrupt routine's 7FFD writes put the ROM back in slots 0-1, so `pr2e` maps the page for every
  pair, copies its 4 pen bytes, reads the page's check byte (a 0 where the hook code is not) and copies again on a
  mismatch; interrupts stay on.
- Recolour: `python nexclash.py recolour BUILD.nex PAINTED.png`: the unchanged painting reads back as the Enhanced build
  byte for byte (identity validated); `--replace` on 1.0 gives Enhanced; an empty map gives 1.0 (pen banks removed).
- The model (`renegade_3_verify.expected_colours`): every figure at every copy, each pixel's colour through the setup's
  palette against the painting (unpainted: the figure's 1.0 colour); a body pixel of a pair no shape holds fails.

| Check | Result |
|---|---|
| Differential, Enhanced | the three recordings, the counts of 1.0 (18,178 pictures, 73,511 figures, 31,493,353 sprite pixels): 0 wrong, each pixel's colour against the painting through the setup's palettes; ULA, memory, registers with R, MMU, speed, stack equal at every event |
| Unit, Enhanced | 7 map refusals; 36,531 body pixels of 133 figures: each pen its painted colour (8 banks); recolour both ways and 3 refusals; the identity; 7FFD writes injected every 13th converter instruction: held (105 and 284 copies made again), control caught; G_ZONE 4 as zone 3, 5 / 9 / 255 as zone 0; 1.0's cases; Start in Egypt's loader |
| Negative controls, Enhanced (1,500 frames) | blank pen pages 262, mirrored pens not swapped 232, 1.0 body tables 262, 1.0 palettes 263: 4 of 4 caught (1.0's five: 786, 262, 232, 111, 262) |
| Recolour | `nexclash.py recolour` with the unchanged painting: the Enhanced build byte for byte (identity validated); on the 1.0 build with `--replace`: the Enhanced build |
| JNext pace (R and clock frozen, 12 seeds a set) | over the same play (seeds 1, 2, 3, 5, 7, 9, 10: 45 s) Enhanced -5.70%, 1.0 -5.46% against the original: Enhanced against 1.0 -0.24%. Per seed both swing -17% to +7%; all seeds time-weighted Enhanced -4.88%, 1.0 -0.66%. Music off swung more (the copy's target holds the music's interrupts) |
| Flicker (JNext, frames 1900-3499) | Enhanced: no vanishings, attribute flashes or transients; 2 out-of-step frames, both at screen flips (the new screen's figures a frame before the scenery copy finished); 1.0 over the same frames: none |
| Soak (JNext, 15 minutes, Enhanced build against the original start) | no freeze, loop or crash; 1,477 distinct pictures of 1,801 (the original 1,366) |
| NXC | 64,551 bytes, MD5 `ff7c8fe797ad00d12aec40084587b9f3`; the loading picture while patching; all 64 selections (2 colour sets x 32 cheat choices) = the engine's own builds byte for byte |
| OverSpec (from the 1.1 menu, offscreen) | Enhanced on: the menu, the loading picture while patching, the zone card, play in the stone age (cavemen, dinosaurs, pterodactyl); Enhanced with Start in Egypt: the Egyptian zone, mummies and jackal guards; 1.0 with Start in Egypt alike |

Outputs: 1.0 unchanged (sprites `9b3ca9a109f460fad4365f343da94780`, loading `ddd85b5ea1123ef3cfafbfb0b17e52d1`); Enhanced
`3c223170bc15a30b36364802cd86d54d`, with the loading picture `591b778e63962850ab6b014a0dbb4f4d`. `selftest.py --game renegade_3
--verify --stamp`: PASSED and stamped 2026-11-30 (7 checks, boot OK, recolour guard OK) on c22b2b5a plus this work.

Reference files for specnext (renegade_3/): `Renegade_III_PAINTING_SPRITES.png` (MD5 `055f6e36d426f3f980b254ab20759059`),
`Renegade_III_PAINTING_SPRITES_layout.json` (`d0f441015246c7eac2f688256af53696`); still held from 1.0: renegade3-gameover.rzx,
renegade3-timeup.rzx, renegade3_loading.scr, the TOSEC .tap.

## Version 1.2. Figures (recovered from the published patch)

Fault (jattree/nxc#47, fixed in nxc 1.2): figures looked inverted, outline coloured, body black (1.0: graphic bits
black, the mask's other opaque bits coloured). Fix: both opaque parts take colours. The default runs Enhanced's
converter with body masks $FF and ink table 0 (each pattern pixel is its pen), one 15-colour palette in all 16 banks.
`docs/profiles/renegade_3_figures.json`: every figure pair's pens and the palette, read back from the published 1.2
build (colours after the Amstrad CPC figures, kept); its ranges are the build's (one palette: no pixel changes).
`Figures` in `renegade_3_paint.py`; an empty colour map builds it. The default loading build equals nxc 1.2's and
1.3's default byte for byte (a4120c0d), also with all five trainers on. Not carried: 1.3's Enhanced scenery (256
painted tiles, no source here). Verified 2026-12-21: both sets, three recordings, 31,493,353 sprite pixels each, 0 wrong;
12 controls caught.

## Hardware checklist

The loading picture while patching; menu, 1-4 control choices; each zone's figures in their colours over every kind
of scenery, no black boxes or figure ghosts left on the ULA; figures walking off both sides, at the top of a jump and
at the bottom edge; overlapping fighters (the later one in front); a screen flip (figures change with the scenery);
a life lost (the screen set up again); OUT OF TIME, GAME OVER, the hi-score entry and table with no sprites; a
second game; the zone-complete cards; the ending; pause (H) with figures still shown; music and speed against the
original; each cheat. 1.1 with Enhanced on: every figure in the painting's colours over each zone's scenery (no colour
outside a figure's black edge, holes see-through), mirrored figures facing both ways, the time capsule, a figure crossing
a screen edge, figures appearing in numbers at once (a zone start), the zone-complete cards and GAME OVER with no figure
left, Start in Egypt with Enhanced on, music and speed against 1.0; then Enhanced off, as 1.0.

## Lessons

- [card patch.runtime-colour-map §Failure lookup] [kb lesson.7ffd-write-maps-rom-over-slot-1: Renegade III's pen pages]
  The interrupt routine writes 7FFD every frame, putting the ROM back in slots 0-1: a converter that mapped its pen
  page once per page passed all three recordings (the lockstep verifier never interrupts a hook) and would have read
  pens from the ROM. Now: map for every pair, copy, read back a check byte, copy again on a mismatch; a unit case
  injects the 7FFD writes every 13th converter instruction (observed: 105 and 284 copies made again; control caught).
- [local: Renegade III DI] A DI around the pen copy came with a 40.5 ms interrupt gap in JNext, but 1.0 and even the
  original show the same gap at other seeds: the meter's (observed). The check byte keeps interrupts on anyway.
- [local: Renegade III 1.2] A fix made only in a published patch (the 1.2 figures) was lost on every rebuild: read the
  published build back into the engine's own data (pens, palette) and prove the rebuild byte for byte.
- [local: Renegade III Enhanced] Pens per (mask, graphic) pair in pages by zone and 4K paint every figure the game can
  draw with no figure list at run time; the conversion costs about twice 1.0's, inside the copy's window (simulated
  copy time equal in both sets) once the debt is read every tile (a commit can now pass a frame: +7.5% to +3.6%, seed 1).
- [local: Renegade III Start in Egypt] Only zone 0's loader path resets the stream pointer, so 1.0's cheat loaded zone
  0's graphics as zone 1's (an empty play area, seen in OverSpec; 1.0's play test had not checked it). A trainer may
  carry code: a helper in the hook page's free space; a unit case runs the game's loader with and without it.
- [local: Renegade III zones] Each zone's graphics come from one stream (banks 1, 3, 4, 6) in zone order: the build
  and the identity need no recording.
- [local: Renegade III ULA] Running the game's restore before its copy leaves the buffer scenery-only: no shadow
  buffer, memory as the original's; the loop top then loads the registers and M1 count it left (R exact).
- [local: Renegade III pace window] Hold / resume around the early restore inside the window did not keep it out in
  JNext (-10% busy); the commit's time to the debt and a window over the copy alone did (-0.7%, seed 1).
- [local: Renegade III pace] The enemies follow interrupt timing: with R and the clock frozen, runs part within 40-400
  updates and the meter swings -17% to +7% per seed in both sets; compare sets over the same play.
- [local: JNext card] The plain cspect card gives no warm start; cspect-next-1gb-fixed.img does (frame 500).
- [local: Renegade III printer buffer] The text routine reads $5B00-$5BFF: keep_printer_buffer puts it back.
- [local: Renegade III draw list] The draw list is 112 bytes ($8E00 up, $8E6F down); a 64-byte walk missed figures.

## Friction

- reuse: [local: Renegade III 1.1] Cabal 1.1's pattern (the same hooks with a switch, a paint module, recolour both
  ways, a parallel auto) carried over; the painting's own identity and key scheme kept; 1.0's verifier model reused.
- retries: [local: Renegade III pen copy] three converters (once per page, DI, the check byte) and the debt tick; the
  stamp was started three times before the code was final.
- environment: [local: temp quota and cache] the shared /tmp quota ran out (other sessions' files): TMPDIR and the JNext
  runs moved to ~/Dev_Projects/NextTang-evidence/2026-11-30-renegade3-enhanced; a second stamp of unchanged builds hit
  the ROM-path cache in ~/.cache, an undeclared input to the stamp's audit: NEXCLASH_ROM_PATHS_CACHE=off.
- hand-rolled: [local: scene captures from the verifier] the build's ULA and sprite layer at chosen frames, both sets
  side by side, to judge the colours at game size.
- scratch: [local: run folders] 1.1: fixture builds, pace, flicker and soak, the NXC with 64 selections, OverSpec, in
  the run folder above and the session scratch; 1.0: ~/Dev_Projects/NextTang-evidence/2026-11-30-renegade3.

## Technique use

- patch.runtime-colour-map: used: 1.1's pens per graphics pair in pages by zone and 4K, applied as each pattern is
  built; amended (the 7FFD hazard and the check byte).
- patch.pace-limiter: helped: one window over the commit and the copy, the early restore held out of it.
- patch.preserve-r: helped: every hook's R compared; the restore's M1s measured and handed on.
- patch.restore-speed: helped: the restore and the wait run at the latched speed.
- detect.pacing-structure: helped: no frame sync, so the update is its work and the copy a constant.
- verify.update-locked-pace: used: lockstep for about 40 updates only (Lessons), so the target came from probe timing.

## Lesson use
- [none: 1.2 read no shared lesson; a published build read back and matched byte for byte]

## Stage log

- 2026-11-30, version 1.1 (stages 2-4), about six hours, roughly 330 tool calls, no owner rounds. Enhanced colours from
  the owner's approved painting: the paint module, the work-page converter, recolour both ways, the colour model in the
  verifier, three converters (the 7FFD hazard, then the check byte), the debt tick per tile; both sets verified and
  stamped; JNext pace (12 seeds a set), flicker and soak; Start in Egypt fixed; the NXC with 64 selections, OverSpec from
  its menu, the 1.1 test copy. No source refresh: branch renegade3-dd2-enhanced from main c22b2b5a (no Git writes).

- 2026-11-30, stages 1 to 3, about six hours, roughly 300 tool calls, no owner rounds. New engine (restore moved before
  the copy), two machine-played recordings, seven cheats, JNext pace, the .nxc and the test copy, verify and stamp. No
  source refresh: main at 7940c27a (no Git writes in this session).
