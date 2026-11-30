# Dizzy: The Ultimate Cartoon Adventure (Dizzy 1) - Layer 2 figures and player sprites

48K. Engine nexclash/dizzy1.py (`dizzy1_xor`; replaces the old printer-buffer builder
dizzy1_patch.py, which moved only Dizzy to a sprite), hooks asm/dizzy1_hooks.asm, profile
docs/profiles/dizzy1_ultimate_cartoon_adventure.json, colours docs/profiles/dizzy1_colours.json
(Dean's painted sheet, 2026-10-14). Reference files (private repo, specnext/reference/
dizzy_ultimate_cartoon_adventure/): the snapshot (md5 0659328f; selftest input dizzy1.z80),
dizzy1rzx (selftest input dizzy1.rzx), the colour sheets + painting layout, Dean's painted sheet
(dizzy1_PAINTING_SPRITES_painted.png).

## Version 1.2 release (2026-11-07)
Published default art retained; approved Enhanced colours by Jao Paulo (Spec256), optional and off by
default. Graphics match all 78 player and 256 object records; no executable bytes from the colour
conversion. Pixel-key artwork can be imported with `python -m nexclash.dizzy1 enhanced-paint`.
The Enhanced map is a private input, not part of this source contribution.

Both modes use the caller-speed latch, R preservation at every hook/inner continuation, hlib_pace drawing
windows, full hidden ROM and no added DI. Enhanced caches scenery lazily on first figure overlap,
bulk-copies complete colour bytes and skips unchanged pixels. Highest data bank 42, loading bank 43,
hidden ROM 47: both modes fit 1MB. Original movement, sound and collision logic remain unchanged.

| Final engine output | MD5 |
|---|---|
| dizzy1_sprites.nex (before loading screen) | ead92ef747096582da450f162d78e545 |
| dizzy1_enhanced.nex (before loading screen) | 1e2853767d0f90cc243352641b1b2df9 |
| dizzy1_sprites_loading.nex = published default | 9b793fa3e0e709b154f75e687d1ae4c4 |
| dizzy1_enhanced_loading.nex = published Enhanced | b8a8e84e13636c42d732256d34f7afaf |

Rebuild of the published .nxc 1.2 (nxc repo 365d510; `nxc.py PATCH GAME --bare [--colours Enhanced]`, byte for byte):
`selftest.py --game dizzy1` with the record's "enhanced" rework, or `auto` by hand. Two inputs stay out of this repository,
from the user's own files. Without them the rework is skipped, the base build still runs and no stamp is written:
- The original .tzx (8e405b02; or a .tap / .scr with the picture 05b41890) beside the snapshot. `find_screen` takes
  the screen from it and `loading_nex` adds it with asm/dizzy1_loading.asm in bank 43. Without it, no `_loading` builds.
- The Enhanced map, $NEXCLASH_DIZZY_ENHANCED (dizzy1-enhanced-art.json, 2ff3c3c3). It is derived from the Spec256 set, so
  it is never committed (as Underwurlde's). `python -m nexclash.dizzy1 enhanced GAME --planes X.256 --palette X.pal -o MAP`
  makes it again, byte for byte, from the conversion's .256 (5b8116cd) and palette (b095dc99). Enhanced needs that local input.

Source-frozen `selftest.py --game dizzy1 --verify --stamp`: PASS, no ROM-path waiver. Each mode completes
6,346 recording frames, 7,086 converted/1,356 kept object plots and 2,364 player plots. Default: 3,976,720
compared figure pixels, 126 unit cases, 15/15 faults caught. Enhanced: 4,287,960 pixels, 136 cases,
22/22 faults caught. All 780 used ROM bytes match the recording in both patched modes.

Native pace uses completed CALL 59515 (return 59518), three rooms and three seeds, 240 measured updates
per trial with 251 matched states. Percent elapsed-time penalty: negative is faster.

| Mode | Quiet trials | Busy trials | Worst 20-update window |
|---|---|---|---|
| Default | -1.069 to +0.859% | -2.800 to +0.033% | +1.163% |
| Enhanced | -1.846 to -0.020% | -1.732 to +0.042% | +1.095% |

Additional Enhanced death stress: +1.344% busy, +1.522% worst window. Thus within the 2% tolerance,
not a claim of zero penalty at every instant. Sound: ordered FE values/player updates match in two
scenes; every write at 3.5 MHz; uninterrupted same-instruction periods differ by at most 6 T (1.714 us).
Five-minute native soak passes. Flicker: no lost/misaligned sprites or one-frame picture transients;
room redraw yields two transient raw-attribute events versus one originally (warning retained).

Release candidate NXC MD5 cea8a16d8931b6157a930522e18017a2 (metadata reworked before publication; same two NEXs). Real .NEXCLASH on disposable v2.10 cards passes default,
Enhanced and Enhanced+four trainers, byte-exact rebuild and native play in each. Each trainer also
passes separate original/default/Enhanced enabled-versus-disabled routine checks. Four fixed-value
archive cheats; user-input POKs omitted. Original loading screen retained. No physical-hardware test
or natural full-game completion is claimed. Original scrolling/rotating effect strips keep Spectrum rendering.

## Build (2026-10-14, Midnight Resistance standard)
- Every figure the game draws leaves the ULA: Dizzy, creatures, items, carts, clouds, the wizard,
  spider threads, egg + rope dots (every caller of both plotters from the code). Objects show on
  LAYER 2 (Dean 2026-10-14, chosen over hardware sprites): per-pixel colour, exact for every path.
  DIZZY is hardware sprites 0-3, always in front of every object (Dean 2026-10-14, after the first
  hardware test: on one shared XOR layer Dizzy and the grease gun cancelled each other's pixels).
- Hardware round 1 (16a00451, Dean 2026-10-14): runs well; Dizzy mixed with objects he touched
  (fixed: sprite in front); collectables change colour - that is the game's own pulse (the item
  handler cycles IX+15 through 1-7, 56418 / 57625), KEPT by Dean's choice (painted pixels stay
  fixed).
- Hardware round 2 (83ea050d, Dean 2026-10-14): works on hardware, "looks to be perfect".
- Stay on the ULA: room tiles (58546), score digits / lives (62670 / 62691 / 62736), item name
  (60746). Figure pixels inside an effect strip (types 3 / 7: scrolling / rotating rectangles) are
  folded back to the ULA before the effect runs (the original garbles them there too).
- Method: converted writes go to a 1-bit SHADOW screen + shadow attributes (page 26, slot 3 during
  a hook) instead of the ULA, so ULA XOR shadow == the original screen at every moment (XOR is
  linear). Layer 2 shows the shadow: pixel set = the figure's colour, clear = transparent. XOR
  parity (double draws cancel) is therefore the original's by construction.
- Solid figures (Dean 2026-10-14): a figure's ENCLOSED paper (paper pixels not reachable from
  outside the frame through paper, 4-connected - Dizzy's eyes and mouth, the inside of a bottle) is
  opaque black by default, for every figure. A fill shadow (page 27) is XORed with the interior
  bits of each converted write, so the fill appears and disappears with the figure's ink (same XOR
  parity); display only - logic never sees it. Pixel rule: ink -> its colour; else this graphic's
  own interior -> its fill colour (another figure's interior -> black); else transparent; a pixel
  painted transparent shows nothing.
- Painted colours (Dean 2026-10-14): his painted sheet -> dizzy1_colours.json (1,846 pixels
  recoloured, 109 transparent, 633 graphics bytes; nothing ambiguous). 264 painted pixels were
  ignored: black on paper OPEN to the outside of a figure (the door's gaps, one "from the code"
  figure, edge pixels of 13 Dizzy frames). Outside paper is see-through by design; making it solid
  would need the reader to mark painted outside paper as fill (engine change: ask Dean first).
  Done the same day (Dean: outlines): outside paper is now paintable (Colours below); the earlier
  painting's 264 pixels would apply if re-read with a paint_clear layout - Dean's outlined painting
  (79218527) supersedes it.
  Dizzy now takes 92 sprite patterns (88 with default colours).
- Colours: per pixel the painted colour of its graphics bit (plane pages 40-54, 8 bytes per graphics
  byte: 8 colour nibbles, interior mask, transparent mask, has-colours flag; keys: G = plotter 2
  graphics address, D = Dizzy frame 0-38 byte, the shifted copies 39-77 share them). Painting sheet:
  interior pixels are paintable (black by default), and so is every other PAPER pixel of a graphic's
  bytes (OUTLINES, Dean 2026-10-14: "borders will be required in MANY future games"): a paper bit
  painted a colour is drawn opaque in it (fill_mask = interior | painted paper: plane byte 4, the
  fill shadow and Dizzy's patterns), painting it grey again makes it transparent. Only bits of the
  graphics bytes are paintable (paint beyond a graphic's byte span is reported, ignored); on Layer 2
  an outline follows the fill rule above (two figures' outlines on the same pixel cancel by XOR
  parity, another figure's outline over a fill shows black, ink always wins). Painting an opaque pixel (ink or interior) the
  sheet's GREY (RGB 100,100,100, the box background) makes it TRANSPARENT (e.g. inside the grease
  gun's handle), painting a colour back over it undoes that. Else the default: Dizzy bright white; plotter 2 figures that paint their cells
  (B bit 0/1) the bright ink of C ^ 7 (the colour they show on the rooms' white-ink cells; their
  attribute XOR goes to the shadow attributes, so they no longer recolour the scenery); others
  bright white.
- Dizzy: his writes go to his own shadow (page 28; ULA ^ objects ^ Dizzy == the original), not to
  Layer 2. Sprites 0-3 (2x2, 4-bit; 88 patterns built from frames 0-38 with the interiors black and
  the painted colours / transparency; the shifted copies are the same frames 4 px right) at x = 4E,
  y = 192 - L - rows. The sprite follows the XOR parity: a plot of the image shown = the erase, which
  only marks it pending (the draw follows at once in all 1,175 RZX cases, often across an
  interrupt: hiding there would flicker); any other plot = the draw. A pending erase is hidden at the
  next plotter-2 call or room wipe (death / room change). A plot the original skips (y + rows >= 200,
  8 bits) changes nothing.
- Logic reads stay the original's: collision 60244 / 60251 read ULA ^ objects ^ Dizzy (virtual
  read), the attribute read 58712 reads ULA ^ shadow attributes.
- Hooks: alt ROM image 1 at 0x2000- (1,984 bytes incl. the sprite table) (the game reads no ROM byte above 0x0369); variables +
  hook stack 0x5B40-0x5BC0 (printer buffer: never touched by the game, RZX scan; the interrupt
  handler's own stack is 0x5BCF-0x5BFE); tail at 0x5B00. Interrupts stay on: the in-game handler is
  the ROM's 0x0038 (keeps every register, reads IY) at every hook site in the RZX (verify checks it).
- Speed: the game has NO frame sync (no HALT in play, nothing reads FRAMES but the ROM), so hook
  time slows it directly. Both plotter entries switch to 28 MHz for the whole plot and swap the
  return address for a ROM trampoline (t_p2 / t_dz: dead slot rewritten with the original value,
  back to 3.5 MHz); the small hooks switch speed at their first / last instruction. Measured over
  the RZX: see the auto Speed line and docs/VERIFICATION.md (the median frame is faster than the
  original; a room change pauses up to about two frames longer: the wipe folds three shadows).

## Recolour (legacy/default map)
`python nexclash.py recolour dizzy1_sprites.nex PAINTED.png` uses the adjacent paint_clear layout
(or `--layout`) and writes a new painted NEX/map without overwriting the input. Only the colour
banks change; original game behaviour and verification are retained. The engine checks hook bytes,
patch sites, facts, interiors and graphic-input MD5s before recolouring. The selftest compares
recolour with full builds for both the default and empty maps. Grey RGB 100,100,100 means transparent;
only pixels within each graphic's byte span can be painted. Historical layouts without paint_clear
cannot import outside-ink outlines. To change the default map, update dizzy1_colours.json and rebuild,
verify and stamp. Enhanced uses `enhanced-sheet`/`enhanced-paint` and its own private map instead.

## Facts
- Snapshot: PC 63496 (title), IM 2 (I 0xFE; vector JP at 65021, rewritten by the game: 63578 =
  title music handler, which DECs the interrupted B / C and sets carry; 0x0038 = ROM handler in
  play, set at 63611), EI, SP 65534; the game stack in play is 23549 down to 0x5BCF.
- Plotter 1 (Dizzy) 58113: pure XOR, entered 59488 (erase) / 59515 (draw); screen write 58184;
  frames 0-38 + pre-shifted copies 39-77 (exactly frames 0-38 four pixels right, checked); graphics
  24290-29049 (crosses into slot 3: hooks read the byte before slot 3 changes).
- Plotter 2 57983: byte-aligned, clips to columns 1-30, frame table 53148 / data 43485, 256 frames
  (font 0-40, room tiles, objects). Attribute routine 58702 (B bit 0 before / bit 1 after, colour C).
  Self-modified by the game: 58079 = XOR C (0xA9) / OR C (0xB1) / LD A,C (0x79) and 58709 = XOR (HL)
  (0xAE) / NOP (0x00): the room renderer (58460) uses OR / LD and NOP for its tiles, 58575 restores
  XOR; 58010 = row helper 57771 or 57797 (clipped rows, 54811 from 56946 / 56972 / 57433; 76 calls
  in the RZX). The hooks compute the original's new byte from the virtual old one for every mode.
- Every caller of plotter 2 (static scan of all RAM + RZX): 54805 (object records: 256 x 20 bytes
  at 38365; +1 x, +2 y, +3 frame, +4 type, +6 animation, +15 colour; drawing types 1, 2, 4, 5, 6,
  8; 23 call sites via 54766 / 54762 / 54811), 54958 (spider threads, frame 73), 58546 (room
  renderer), 60698 / 60723 (egg + rope dots, frames 160-164), 60746 (item name), 62670 / 62691
  (score digits), 62736 (lives). Plotter 1: only 59488 / 59515. Every screen-addressing routine
  uses the line table 23750 (built at 58197): the plotters' row helpers, the wipe 58634, the effects
  55964 / 56092 / 56178 / 57104, the collision probes 56542 / 60158 (which read through 60228).
- Logic reads figure pixels only in the collision test 60228 and figure-coloured cells only through
  58712 (callers 56676, 58436, 60132, 60215: 884 reads of a figure cell in the RZX).
- Room wipe 58634 (lines 40-183, columns 1-30) + attribute wipe 58666 (rows 5-22): the hooks fold
  the shadow there first (ULA ^= shadow, shadow = 0, Layer 2 cleared; the game zeroes the ULA next).
- Executes `LD R,A` (machine.py re-runs such frames with exact counting).

## Verification (2026-10-14)
`auto` with dizzy1.rzx: every hooked routine forked from the real state (whole plotter calls to
their return, attribute reads, wipes; segments for the collision reads and effect folds), original
vs patched compared: all registers (AF' included), all memory, screen / attributes as ULA ^ shadow
== the original, Layer 2 pixels against an independent Python model of the shadow and colours;
per hook instruction IY / I / IFF / IM / alternate set unchanged, hook stack room for an interrupt,
no pushes below the game SP, slot 3 and 3.5 MHz restored, no fetch at 0x3D00-0x3DFF; the ROM
handler installed; no unhooked instruction reads or writes a byte / cell holding figure bits; the
game never writes a patch site; patch-site interiors only reached sequentially. Unit tests (paths
the RZX misses or reaches without figures): every plotter mode (XOR / OR / LD x attribute XOR /
NOP) converted and kept, kept / HUD / converted / Dizzy draws over figure bits, rows past line 191,
attribute and collision reads outside the screen, every effect branch with figures inside run to
its end, wipes with figures everywhere, a synthetic colour map (incl. the shifted Dizzy copies and a
wrong check byte); negative controls: no virtual read, no fold (rotator, wipe), room renderer
converted, hook stack too deep, colour map left out. Results: docs/VERIFICATION.md.

## Hardware checklist
No physical test is claimed for 1.2 to 1.4. 1.4: Enhanced Dizzy in Treasure Island's colours. On the build check title/beeper sound,
walking/jumping, solid figures over scenery, item pickup/collision, clean room changes and deaths,
all-lives-lost/title/new-game reset, both colour options, and each trainer. Scrolling strips retain
the original rendering. Historical hardware reports below apply only to their named older builds.

## Open
- Version 1.2 needs a physical test and a recording of later rooms/natural completion.
- Original screen-copy/rotate effects retain Spectrum rendering; editable pixels cannot exceed their
  graphics byte span. Dense player paintings can exceed the 128-pattern limit (the build refuses them).
- Archive POK value-input options are not supported by the package menu.
- The older `preview` command uses default colours; use the Enhanced sheet/export path for Enhanced.

## Speed (2026-11-07 / 08; consolidated 2026-11-30)
- 1.1: the caller's speed restored at every hook.
  Three latches: plotter 2, the Dizzy plotter and every other hook (those can run inside a plotter's 28 MHz window).
  With no frame sync every 3.5 MHz T in a hook is game time; HLIB_SPEED_IN after the stack switch cost 1.3-1.7%.
- Fix 1, DZ_SPEED_IN: each hook's first instructions read NR 7 without the stack (51 T, flags kept, 0x243B left on
  NR 7; a moved selection keeps the last latch and selects NR 7 again). Fix 2: the collision routine 60228 hooked whole
  (e_col, 28 MHz) instead of two hooks per call. JNext pace (probe 58113, seeds 2 / 3 / 5, all / quiet / busy): fixes
  1 + 2 953cf4e7 -0.33 / -0.51 / -0.39%, -0.27 / -0.00 / -0.01%, -0.15 / -0.07 / -0.03% (1.0: -0.28 to +0.11%).
- Verifier: exit speed = entry speed and 0x243B on NR 7 at every hook pair; unit cases at NR 7 = 1 / 2 / 3 and with
  the selection moved, with negatives. dizzy1.rzx then: 13 of 13 negatives, stamped.

## Dizzy series colours, v1.4 (2026-11-30, Jon Attree)
The owner's KS3 wish (2026-11-27): one Dizzy across the series (nexclash/dizzy_series.py; sheet and test copy in ~/nxc-test).
- Rework series = rework enhanced + Treasure Island Dizzy's colour source: the Enhanced map's Dizzy entries and sprite
  palette from Treasure Island's Enhanced Dizzy (13 colours in the free slots; black 8, white 15 kept). Dizzy 1's
  frames are Treasure Island's drawings without the outer outline: 39 carried by alignment, 6,580 of 6,776 pixels;
  196 of another kind keep white ink or black paper. Scenery: Jao Paulo's Dizzy 1 colours. Read-back: 0 wrong.
  Rework enhanced superseded (rebuilt only). Default look unchanged; built from main, so 1.4 carries the hook fixes
  since 1.3 (00679a69: the first hook selects NR 7; 93eeb075: hook RAM zeroed).
- Results: selftest --verify --stamp 2026-11-30, stamped verified: dizzy1.rzx (6,346 frames) both modes, default
  3,976,720 figure pixels, 153 unit cases, 17 of 17 faults caught; Enhanced 4,287,960, 163 cases, 24 of 24.
- Test copy ~/nxc-test/Dizzy 1.4 test (.nxc baeb742b): the builds + the patch's ULA screen, Enhanced a SET3 as 1.3.

## Enhanced painting sheet (2026-11-30)
dizzy1_enhanced_PAINTING_SPRITES.png (`python -m nexclash.dizzy_sheets sheet dizzy1_enhanced.nex -o PREFIX`): Dizzy's 39 frames in the Enhanced sprite palette, the carried colours pre-filled, outlines and see-through as the default sheet. dizzy1.recolour takes the Enhanced build too (D entries: bank 15 and the table only); the unchanged sheet gives the published Enhanced .nex back byte for byte (a6322ea0); a one-pose painting changes that frame only.

## Lessons
- [tool dizzy_sheets.D1] The Enhanced build's Dizzy map is read back from its sprites (its map is a private input).
- [kb lesson.carry-paint-across-series: Dizzy 1's Dizzy is Treasure Island's drawing without the outer outline (no pixel
  of its own, 60-89 only in Treasure Island's per frame): the paint carries by alignment (observed)]
- [local: Enhanced intake, 2026-11-07] The colour conversion's graphics match all 78 player frames and 256 plotter-2
  images, but its snapshot differs in state, title data and the lives instruction. Import colours by graphics address;
  never copy its executable snapshot. All 36 existing patch-site/fact checks match.
- [local: refresh audit in pilot dizzy_enhanced/work/audit_refresh.py] The inherited CMP excluded R. Including R exposed
  differences at seven hook sites in the first 400 replay frames; the legacy result was not an R proof; the new hooks and verifier cover it.
- [local: pilot dizzy_enhanced/work/pace-profile.json] Use the draw call at 59515 for player updates. The old 58113
  probe counts both erase and draw. Check position, animation, room and lives at each update; reject divergent trials.
- [local: this engine's hook RAM] The verifier's lowest-SP bound named the variables' end as 0x5B58 while they ran to
  0x5B65 (observed in the code): corrected with the new latch bytes (0x5B69).
- [card patch.restore-speed §Failure lookup] A short hook can run inside a plotter's 28 MHz window: a latch per window
  (three here), as the card's "a latch per level" row says.
- [card patch.restore-speed §Failure lookup] In a game with no frame sync the latch's own time is game time:
  HLIB_SPEED_IN after the stack switch cost 1.6% here (15 hook calls an update). Read NR 7 first without the stack
  (51 T), latch at 28 MHz, and hook a whole small routine rather than its reads (measured, JNext pace).

- [local: original-draw coverage] Check display pixels touched by the original as well as by the patch. A missing
  scenery hook writes nothing; following only patched writes let that negative control escape.
- [local: multi-room pace] Opening-room timings missed a room-transition penalty. Bench original-recording room
  starts separately, at the player draw call, with state equality and repeated quiet/busy trials.
- [local: scenery cache] A cleared validity flag makes backing pixels transparent. Read neither stale colours nor
  a stale OR tile after a wipe; compare the effective backing pixels and catch missing invalidation.

- [local: native update observer] A JNext execute event can occur both before and after an accepted interrupt at
  the same CALL. Rearm at the actual return; count completed player updates, never both notifications.
- [local: input schedule] P pauses this release. Use Z/X/SPACE, and allow ten idle updates before input because
  the first two recorded-start draws can be less than one video frame apart while key changes are frame-queued.
- [local: lazy backing] Flag 2 means scenery is still in visible Layer 2; materialise its backup only at first
  overlap. Compare the effective backing, poison the unused storage, and detect missing materialisation.
- [local: sound evidence] Compare ordered FE values at matched updates and periods at the same OUT instruction.
  Port counts per wall second alone mix game pace with pitch; report interrupt-free edge variation separately.
- [local: trainer intake] POK value 256 requests user input. Omit unsupported value-input trainers explicitly;
  do not turn them into zero pokes. Translate the lives address by checking the actual DEC A instruction.

- [local: published build vs engine output, 2026-11-08] The published NEXs were the engine's output plus a private
  loading-screen step, so main alone could not rebuild them. The step and its stub now live in the engine's own files, and
  the record checks the published MD5s; hook bytes did not change (ead92ef7 and 1e285376 stayed).

## Technique use
- patch.restore-speed: helped: three latches, one per window (2026-11-07); its 97 T latch was too slow for a game
  without frame sync: an engine-local 51 T first-instruction read (2026-11-08).

## Friction
- reuse: [tool nexclash.dizzy_series] carrying, palette and read-back shared by the six Dizzy engines
- retries: [none: the series build passed its first full verification]
- environment: [none: selftest with its own TMPDIR, the reference folder staged by MD5]
- hand-rolled: [local: the patch packaged from the published 1.3 with its fields, key and cheats kept]
- scratch: [none: sheet and packaging scripts stay in the session scratchpad]

## Next session
- 1.4 (2026-11-30): Enhanced Dizzy from Treasure Island Dizzy; test copy in ~/nxc-test, waiting on the owner. 1.2
  rebuilds byte for byte with its two local inputs (pilot runs/dizzy_enhanced); keep the approved maps.
- Physical test and natural completion remain unclaimed.
- Enhanced Dizzy sheet (2026-11-30) in ~/nxc-test/Dizzy series painting sheets; recolour reads it into the Enhanced build.

## Stage log
- 2026-11-07: Enhanced intake; fetched main, matched the published release and all graphics, produced three-room
  colour proposal, audited inherited refresh/pace checks. Jon approved the proposal; full source-frozen verification, native checks and release packaging passed.
- 2026-11-08: merged to main on current base; loading-screen step moved from the private package helper into the engine, both published MD5s reproduced from the record; hook bytes unchanged; re-stamped.
- 2026-11-30: the Dizzy series colour round: Enhanced Dizzy carried from Treasure Island Dizzy (1.4), re-stamped.
