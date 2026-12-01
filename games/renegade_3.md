# Renegade III - The Final Chapter (Imagine, 1989, 128K) - engine `renegade_3`

Techniques: `detect.pacing-structure`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session

Stage 4, Renegade III 1.0 with the owner: `~/nxc-test/Renegade III 1.0 test` (the .nxc, the TOSEC .tap, the .nfo,
README.txt, captures). The figure colours are a PROPOSAL (`~/nxc-test/Renegade III colours`, PROPOSAL.txt): the
player and the people keep Target Renegade's owner choice, the creatures are proposed per kind. Start with the owner's
answers on the colours and his play notes; a colour change is `KINDS` / `RANGES` in nexclash/renegade_3.py (no new
hooks), then the full check again. Maintainer: commit; the reference files (renegade3-gameover.rzx,
renegade3-timeup.rzx, renegade3_loading.scr, the TOSEC .tap) into specnext. Open: JNext flicker / soak, OverSpec from
the nxc menu, a physical Next.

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

- The ULA only ever gets scenery: the buffer is restored before the game's own copy, which runs unchanged (the
  same bytes, the same order) into the screen. Memory after each update equals the original's.
- A life lost (the death code at $87B1 set before the copy): the original leaves for $9661 after its copy and never
  runs the loop's restore (the screen is set up again, or GAME OVER). The build then skips the early restore too, so
  memory stays the original's; its copy shows the composed buffer, whose figures the sprites cover pixel for pixel.
  (The first stamp failed here: the early restore had rewritten the restore's own self-modified operands, $9845...,
  where the original, going to GAME OVER, never restores.)
- Sprites: 16x16, 4-bit; a figure is its w x h box cut into tiles (at most 4 x 4); pixel = ink (graphic bit, nibble 1,
  black) / body (mask and graphic clear, nibble 2, the kind's colour by palette offset) / transparent. Mirrored
  figures are built mirrored (Z80N MIRROR on each byte, bytes right to left). Attributes in draw order (later on
  top, the game's own depth), clip window = the play area (0-255 x 0-159).
- Pattern cache: 64 entries keyed by graphic, size and mirror (emptied at a clear and at a zone change); 128 slots;
  new patterns go only to slots no sprite of this or the last update shows (no tearing). At most 57 tiles in an
  update in the recordings; a figure that finds no slot is dropped (counted, unit case).
- Interrupts stay on in every hook; the work page (Next page 25) sits at slot 2 (the interrupt routine never touches
  0x4000-0x5FFF) with its own stack. Hooks in alt ROM images 0 and 1 at $2000 ($0000-$1FFF are Sinclair's: the
  game reads them).
- Boot: the converter's tail at $BC00 (the undo store, write-first) jumps to boot_resume, which puts the snapshot's
  64 bytes back and enters $6064.
- Pace (asm/lib/hlib_pace.asm): the commit's time goes to the pace debt; the early restore runs outside any window
  (it is the original's own time, moved from the loop top); a window over the copy at 28 MHz then waits until
  TGT_COPY less the debt has passed. The original's copy in JNext (probes at $87AD and $87B0, same game state):
  99,600-103,400 T a call, contention and interrupts included. TGT_COPY 7,050 sixteenths of a line (100,500 T),
  set from probe timing of the build's hook against the original's copy plus restore (below).
- R: every hook leaves R as the original (CMP includes R); the early restore's M1 count is measured and handed to
  e_top; the copy's is a constant (D_COPY).
- DMA: not used. The uploads are 128 bytes a tile from the CPU while converting (the conversion is the cost, not the
  transfer); the copy is the game's own code (the ULA must get its bytes in its order). No blitter fallback needed.

## Colours (PROPOSAL, owner to confirm)

Default set: ink black on every figure (Target Renegade's owner choice). Body colour by kind of figure (palette offset):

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
| Start in Egypt (new) | work-page byte 1, e_new sets the zone ($A034) at a new game | unit case: the zone set, nothing else changed; play test on the original (the same change at $65EB): ENTER THE EGYPTIAN ZONE, then play, 2,500 frames |

Left out: starting in the castle or the future the same way (zone 2, 3) gave ENTER THE MEDIAEVAL / FUTURE ZONE and
then a blank play area with the clock stopped (the game needs something an earlier zone sets; not followed up).
Q+T from the start reaches them. Infinite energy, lives, time and Q+T are new as well: no POKEs exist.

## Hardware checklist

The loading picture while patching; menu, 1-4 control choices; each zone's figures in their colours over every kind
of scenery, no black boxes or figure ghosts left on the ULA; figures walking off both sides, at the top of a jump and
at the bottom edge; overlapping fighters (the later one in front); a screen flip (figures change with the scenery);
a life lost (the screen set up again); OUT OF TIME, GAME OVER, the hi-score entry and table with no sprites; a
second game; the zone-complete cards; the ending; pause (H) with figures still shown; music and speed against the
original; each cheat.

## Lessons

- [local: Renegade III ULA] Running the game's own background restore before its copy instead of after it leaves the
  buffer scenery-only for the copy: no shadow buffer, no copy patch, memory equal to the original's after each update.
  The loop top then skips the restore and loads the registers and the M1 count it left (R exact).
- [local: Renegade III pace window] hold / resume around the early restore inside the copy's window did not keep it
  out in JNext (the build ran ahead by about one restore an update, -10% in busy play), though the simulator's line
  clock showed it held. The commit's time to the debt and a window over the copy alone fixed it (-0.7% over 120
  updates). Cause in JNext not established.
- [local: Renegade III pace] The game's enemies follow interrupt timing: with R and the clock frozen in both builds,
  the enemies' active flags part within 13-39 updates (the player's state up to 180), so update-locked runs compare
  different fights after that. The interrupt routine's pushes land in the draw list ($8E00-$8E6F) while the game's
  SP is there: a plausible cause, not followed up. Probe pairs (the hook against the original's copy plus restore, same
  game state, early updates) set the target.
- [local: JNext card] The plain cspect card left JNext without a warm start ("config mode still set", every run from
  frame 0, inputs offset); cspect-next-1gb-fixed.img warm-starts (frame 500).
- [local: Renegade III printer buffer] The text routine reads $5B00-$5BFF; the auto run's ROM-path audit flagged it and
  keep_printer_buffer puts it back after NEXLOAD.
- [local: Renegade III draw list] The draw list is 112 bytes placed by depth ($8E00 up for the draw, $8E6F down for the
  restore); a 64-byte walk missed every figure and the figure model check caught it at once.

## Friction

- reuse: [local: Next model] renegade_3_verify's MMU, alt ROM and sprite-port model follows impossamole_verify's; a
  line clock was added so the pace window's waits end in the simulator.
- retries: [local: the pace target] about twenty JNext runs: no window (-58%), the held restore (-10%), targets 6,700-7,200
  by update-locked runs and probe pairs.
- environment: [local: JNext card] the plain cspect card gives no warm start; the -fixed card does (Lessons).
- hand-rolled: [local: probe-pair timing] two `nexclash.pace` runs of the plain build, probes at $87AD and $87B0, give
  the copy's time per update (run folder tools/).
- scratch: [local: run folder] ~/Dev_Projects/NextTang-evidence/2026-11-30-renegade3 (probes, recordings, captures).

## Technique use

- patch.pace-limiter: helped: one window over the commit and the copy, the early restore held out of it.
- patch.preserve-r: helped: every hook's R compared; the restore's M1s measured and handed on.
- patch.restore-speed: helped: the restore and the wait run at the latched speed.
- detect.pacing-structure: helped: no frame sync, so the update is its work and the copy a constant.
- verify.update-locked-pace: used: lockstep for about 40 updates only (Lessons), so the target came from probe timing.

## Stage log

- 2026-11-30, stages 1 to 3, about six hours, roughly 300 tool calls, no owner rounds. New engine (restore moved before
  the copy), two machine-played recordings, seven cheats, JNext pace, the .nxc and the test copy, verify and stamp. No
  source refresh: main at 7940c27a (no Git writes in this session).
