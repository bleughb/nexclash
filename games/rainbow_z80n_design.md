# Rainbow Islands (Ocean, 128K) - how the hooks of `rainbow_z80n` work, and why

Read with games/rainbow_z80n_facts.md (game facts, resources, decisions). Sections in the order the parts were built
(2026-10-01 to 10-19) in the first engine, removed 2026-12-26; rainbow_z80n forked from its last build cf017271, so all of it
is live unless a section says what replaced it. MD5s here name those old builds (`git show 82059f88:docs/VERIFICATION.md`).

## Patch design (speed build, 2026-10-01)
- Sites (bank 0): 58851 render start (sprite counter 0, render stamp +1; item list), 59539 piece
  dispatch, 59543 plotter return, 59087 render end (commit), 59547 band end (item fix), 60853 /
  60839 / 60965 cell drawers (item shadow map), 65172 / 65274 limiter, 65029 / 65076 sprites off.
- Plotter info (profile `plotters`, derived by plotter_layouts from the game's own
  plotters): per entry IX: off (= -leftmost column), nspr (= columns/2 rounded up: 2-wide 1,
  3/4-wide 2, OR-only 5/6-wide 3), stream length and a LAYOUT per AF' carry: one byte per
  stream byte = target row*6+column (bits 5-0), bit 6 mirrored (table page 245 = bit reversal,
  checked), bit 7 mask byte. Derived with single-bit streams on 00/FF screens.
- Per piece: stars / unknown IX / no sprites left (V_FMAX) -> original on the ULA. Else hash (IXl,
  carry, first <= 16 stream bytes) -> store set; compare both ways in FULL (IX, carry, whole
  stream). HIT: stamp. MISS: G=0/MG=FF buffers, apply the layout to the stream (G = ink, MG =
  mask|ink), NIBTAB -> patterns into the older way, store key + stream. Both: run the ORIGINAL
  plotter once over canvas 29 for the exact register state, then stage the sprite attributes:
  X = (E&31)*8 - 8*off + 32, Y = cell top + (D&7) + 32 (patterns hold rows from the piece's own
  start row, so D&7 is not in the key).
- Pixel: G=1 ink (index 1); MG=0 outline (index 2, or 0 when transparent); else transparent.
- AF' after the run may hold a canvas byte: verify proves it dies (converged counts).
- Rows >= 8 below the start cell (carry case of the 8-row entries) are dropped, as before; never
  seen in either RZX (the pixel check would fail).
- Measured (28 MHz hook T per piece, 32 cases incl. widest and LEFT4): hit avg 9.2k (worst 10.2k),
  miss avg 35.9k (worst 40.0k); store hits 91% on rainbow.rzx 2000 frames -> ~11.6k average,
  vs 28.1k every piece in 4dce14af and ~22k average in 78b9ed99. Max 38 sprites per render seen.
- History: spider fix (LEFT4 = 59906/59951/59996/60041 write E-3; now off = 3 from the table);
  4dce14af optimisation (pre-zeroed pattern bottoms, SWAPNIB); 78b9ed99 32-entry pattern-RAM
  cache (hits 48-67%: vertical scrolling changes every piece's band split -> misses).

## Pacing: frame limiter + turbo (2026-10-01, Dean chose steady speed over original slowdowns)
- The WHOLE game frame runs inside the IM2 handler (I=0xB8, vector 0xFDFD -> 65171: PUSH AF;
  LD A,(48768); CP 3; JR NC,65274 (main loop behind: skip); ... CALL 58851 (render) ...;
  65274 POP AF; EI; RET). Interrupts stay disabled during the frame, so the original runs one
  frame per 3 interrupts (95%) or 4 when busy (5%) (rainbow.rzx, 2500 frames). No limiter in the
  game: at 7 MHz the original runs too fast (Dean). Music is updated per game frame, so it slows
  with the game.
- Sites 65172 (3A 80 BE -> JP e_lim) and 65274 (F1 FB C9 -> JP e_hx). s_lim counts interrupts in
  V_TICK: below LIMIT-1 -> return at once (the exit stub); at LIMIT-1 -> tick 0, NextReg $07 = 3
  (28 MHz), continue at 65175 with A = (48768) (F differs: dead, CP 3 follows). e_hx: $07 = 0,
  POP AF, EI, RET. So: game frame every 3rd interrupt at 28 MHz; the main loop (keyboard, HUD,
  queue at 48768) keeps 3.5 MHz and its original timing. The piece hook no longer touches $07.
- Renderer 58851 is called only from the handler (65252), checked.
- Effect: constant original pace (3 interrupts per frame), no slowdowns - including the original's
  own busy-scene slowdowns (agreed). The verifier now measures the whole game frame (original T +
  every hook's extra T, at 28 MHz without wait states): max 23.4 ms (rainbow.rzx) / 25.2 ms (rainbownew.rzx); 8 / 13 game frames over
  20 ms, all with a full item-list rebuild in item-heavy scenes (0 without the item hooks): each
  such frame takes 4 interrupts instead of 3 (one 1/50 s hitch). Real hardware adds 28 MHz wait
  states on top of these simulated times.
- Not reached: interrupts while a bank other than 0 is paged at 0xC000 (the handler code would
  come from that bank, unpatched); neither RZX pages another bank.

## Commit at render end + sprites off on non-play screens (2026-10-02)
- Tearing/ghosting cause: sprites were changed piece by piece during the render while the beam
  was drawing them; a slot's new pattern also showed at the old position until its attributes
  followed. Now each piece is STAGED (attributes in ATTRB 0x1C80, 5 bytes per sprite; entry in
  CLIST 0x1B00: store page, entry high byte, nspr) and s_re COMMITS all of them in one burst,
  sprite by sprite (pattern OTIR, then its 6 NextRegs), then hides the rest. ~1.6k T (28 MHz) per
  sprite, 84 sprites ~5 ms.
- Store now 4-way (256 sets x 4 x 256 bytes); a miss never evicts an entry used this render (its
  patterns are read at commit); if all 4 are in use (2 pieces in rainbownew.rzx) the piece is
  converted into an OVERFLOW entry (RAM page 30, one 256-byte slot per piece, up to 32 per render,
  never looked up). ULA only after 32 overflows in one render (never expected).
- Non-play screens: sites 65029 (main loop start: CALL 23698) and 65076 (play state ended:
  death / continue / round end / game over: CALL 23643) -> alt-ROM stubs NextReg $15 = 0 (sprites
  off), then the original call. The next commit sets $15 = 1. Interrupts may be on there (main
  loop); the stubs touch no RAM.
- Verify: pixel checks at the piece use the STAGED sprites (`staged`); at render end the
  committed patterns + attributes must equal the staged ones, bottoms zero, $15 = 1, MMU1 back.
  Unit test control: commit writing attribute 4 to the wrong register -> detected.

## Collectables as sprites (2026-10-11)
Replaced the same day by the tilemap (below); the three cell drawers are still the hook sites.
- The prototype's 58 mismatches (rainbow.rzx 2500 frames, replicated exactly: 485 ok / 58): 36 =
  figures the original plotted over the item at render time (expected); 16 = stale records - the
  item had been overwritten by the full-tile drawer 60839, which the prototype did not track;
  6 = rows below the play area (the prototype checked 8 rows down to y=168, but the play area is
  (58850) = 160 rows). With 60839 tracked and the 160-row limit: 446 ok / 36 figure / 0 other.
- SHADOW MAP (page 27): hooks at the three cell drawers (interrupts off at all three in both RZX;
  no stack; every register incl. F as the original at the resume address):
  - 60853 `87 6F 26 00` -> JP e_bt (resume 60857): base tile A; colour (0xF200 + (A|128)) & 127.
  - 60839 `3D 6F 26 00` -> JP e_ov (resume 60843, carry kept for the replaced DEC A): full tile from
    0xF700 + 8*(A-1).
  - 60965 `3D 87 87 87` -> JP e_it (resume 60969; HL kept): masked object A.
- BAND END (59547 `2A 82 E8` -> JP e_bend, resume 59550), right after the band's blit + attribute copy: a render-end fix
  would leave the square visible for part of a frame on every render. The masks INCLUDE the gfx bits, so AND mask alone
  leaves the ink pixels. The game cycles object inks in the bonus scene through 51914, a third attribute-buffer writer.
- History of this build: render-end fix -> band-end fix (flicker); per-slot patterns -> keyed cache
  (slot shifts rebuilt every pattern); full list per render -> reuse + ink refresh; whole list per
  band -> RFIRST/RLAST; 64 -> 80 items (67 seen in the bonus scene of rainbow.rzx).

## Opaque-item base tile + raster-synced commit (2026-10-11, ab97c76a)
The "opaque items" here were rainbow pieces; CODES / BATTR became the object maps below. The raster wait went 2026-10-19.
- SQUARES: items the game draws OPAQUE (60839, codes 1-14) have no base tile under them - the game
  draws the item tile over a blank cell. Clearing the item's pixels left the blank square. Survey
  (both RZX, 1701 opaque draws): the cell's map tile is the byte at BC' at 60839 for both callers
  (60577: L = tile|128, 60696: C = tile|128), its table bit 7 is always clear; when the game later
  redraws that cell with 60853 at the same scroll the tile is that byte (verifier: 179 / 179 on
  rainbow.rzx, 376 / 376 on rainbownew.rzx; the "other scroll" redraws are cells reused for another map
  row). Now: TILES[cell] = tile at every 60853 / 60839; an opaque item gets CODES = code | 0x40 and
  BATTR = its tile's colour (as 60853 would); the band fix writes the tile's rows (0x8000 + 8*tile,
  tiles >= 128 mirrored through 0xF5xx, exactly as 60853) instead of clearing pixels (ifixo, third
  code block). Record +3 = gfx | 1 for opaque. A masked draw of the same code over an opaque item
  keeps it opaque; anything else -> FF (ULA) as before.

## Objects on the tilemap (2026-10-11, bffd9357)
Dean's report on ab97c76a: rainbows with black edges and black blocks, fruit / flowers on full
squares; he likes the rainbow border. Survey (both RZX, every cell-drawer call): the object codes
1-14 (masked 60965 AND opaque 60839) are the RAINBOW pieces (arc segments; the 0xF600 masked set
and 0xF700 opaque tiles 1-14 are the same pictures); fruit, cakes, flowers, big 2x2 objects are
OPAQUE overlay codes 15-190 (0xF700 + 8*(code-1)); the previous builds turned the rainbows into
sprites (black outline = the mask-cleared pixels painted black) and never touched the collectables.
Up to 114 object cells (137 objects) on screen at once: too many for sprites next to up to 84
figure sprites -> the Next TILEMAP (cell-aligned 8x8 tiles, in front of the ULA, behind sprites).
Composition order in the game (60633): the first object with code >= 15 opaque (or, if all are
rainbow pieces, the first one opaque when the tile's table bit 7 is clear, else the base tile),
then every further object masked; up to 4 objects in a cell seen (crossing rainbows).
- CELL HOOKS (60853 / 60839 / 60965, own stack): per cell TILES (60853: A; 60839: the map byte at
  BC' - the base tile the game draws after a pickup; verified at every same-map redraw: 0
  different), OBJO (60839 code; codes 0 / 255 or a 'leave as drawn' class -> FF), OBJM1/2 (60965
  codes appended, 4 max, else FF), FLAGS group bits from the class tables, RCNT + OCCM (occupancy),
  CTILE cleared on any change (with the cell's entry in the shadow map and the map on screen).
- RENDER START (obuild): shadow map cleared; every occupied visible cell (OCCM bits; rows 8*kk <
  (58850)) with a known map tile and no FF gets a tile number: KEY = (O, M1, M2, inks). One-ink
  tiles (one group, no fixed ink): pixels 2 = ink, 1 = border, key ink byte 0, the map entry's
  palette offset = the cell's ink index (so the bonus scene's ink cycling (51914) costs no tile
  rebuild). Two groups (rainbow + item): inks in the pixels (rainbow group = the cell's ink, item
  group = the ink remembered while the item was alone in the cell, else the cell's). Tile cache:
  176 entries (KEYS / STAMP, stamps = render counter | 0x80); first the cell's tile of last time
  (LASTT), else 16 probes from 1 + (hash & 127); a miss rebuilds the first probed entry not used
  this render or the previous one (that map is on screen until the commit); none -> CTILE 0, the
  cell stays as drawn. Cells not on screen get CTILE 0.
- TILE (ocomp / odraw / cpix): rainbow-group objects first (opaque, then masked in draw order),
  item-group objects on top; each object: border = 8-neighbours of its pixels inside the cell minus
  its pixels -> 1 (black), pixels -> its ink; earlier objects stay where it draws nothing.
- BAND END (s_bend): the band's object cells with CTILE: the map tile's rows (BGOVR applied; tiles
  >= 128 mirrored through 0xF5xx as 60853) on rows inside the play area, the tile's colour
  (0xF200 + (t|128)) & 127 while the screen attribute = the attribute buffer (a star keeps its ink).
- RENDER END (tcommit, after the raster wait): shadow rows copied into the map (rows 6-25, columns
  4-35), $6E/$6F, clip y 48 .. 47 + N, $6B = 0x81; tilemap off when the scroll was not a multiple
  of 8 (never seen). Sprites-off hooks: $6B = 0 and $7F = 1 (cache flush at the next render start).
- PROFILE `objects` (rainbow_z80n.json; tables built by RainbowPatch): per code or range under
  "opaque" / "masked": "group": "rainbow" | "item" (default item), "ula": true (cell left as the game
  draws it), "border": false, "ink": 0-7 + "bright": true (fixed colour); "background": {"tile":
  tile} draws another map tile under objects. Default: opaque 1-14 and masked 1-14 = rainbow.
  New islands: run the objects catalogue on a recording; codes that look wrong get an entry.
- Visual approximations (logic exact): a border pixel is drawn only inside the object's own cell
  (an object touching the cell edge has no border on the neighbouring cell's side); an object
  cell already in the back buffer when the snapshot starts stays as drawn until the game redraws
  it; the item ink in a mixed cell is the one last seen while the item was alone.
- Speed (simulated, 28 MHz): render start avg 2.3 ms (rainbow.rzx 2900 frames), band ends avg 1.4 ms
  per render, commit avg 2.0 ms (incl. the 1280-byte map copy); first attempt (one map per render,
  inks in the tiles) took up to 23 ms per render start - see docs/LEARNINGS.md (hook cost).

## Collectables without border + diagnostic build (2026-10-12, e50733b2 / 8f25bc61)
- Dean: black border on rainbow pieces, characters and creatures only. Profile `objects`: opaque
  15-255 {"border": false} (codes 1-14 stay "rainbow" with border). Collectables: their pixels in
  their ink, everything else in the cell transparent (the map tile shows, also through gaps inside
  the object - Dean chose see-through for now; filling enclosed gaps black is the alternative).
- Dean's report on bffd9357: sprite corruption and slowdowns seemingly at random, not tied to the
  amount on screen; Fuse cannot record the Next build. Suspects: (1) the raster wait (0-10 ms per
  render depending only on where the beam is when the render ends; can push a frame past the next
  interrupt = 4 interrupts instead of 3); (2) bursts of tile composition (up to ~12 ms per render);
  (3) a render ending at lines 0-15 commits at once and can tear the top play rows. Not simulated.
- DIAGNOSTIC BUILD (same code, V_DIAG = 1 set by Python; auto builds rainbow_sprites_diag.nex and
  verifies it on the first 1500 frames): OUT (0xFE) border colour: blue (1) in the raster-wait loop,
  black after it; red (2) around each tile composition (ocompd); frame start (s_lim run -> dfst):
  NextReg $C8 bit 0 cleared, black; frame end (e_hx -> dfend): $C8 bit 0 set = an interrupt came
  during the frame = overrun -> yellow (6) until the next frame start. dfst / dfend are jumped to
  from the ROM stubs and jump back (x_lrun / x_hx): no stack use. Normal build: V_DIAG = 0, no port
  writes (unit-tested).

## No raster wait + music queue + faster tiles and commit (2026-10-19, c5e1823d)
Profile first (rainbow.rzx 2900 frames, 838 game frames, simulated at 28 MHz, beam modelled from the
frame start at the interrupt, line 248): game itself 1.2 ms avg / 2.4 max per game frame; hooks:
pieces 2.0 / 9.8, render start 2.3 / 10.1, band ends 1.4 / 4.9, render-end commit 2.0 / 4.7, and the
RASTER WAIT 3.4 avg / 10.2 max (in 439 of 838 frames: renders mostly end with the beam in the play
area) - typical frame ~17 ms of the 20 ms budget before real-hardware wait states. Hardware
scrolling would not help (the blit is inside the game's 1.2 ms).
- COMMIT (s_re, alt ROM): never waits. rsafe reads the line L once: commit at once only when L >=
  240 (the frame will miss the interrupt at 248, or the render ended in the first ~4 ms after it) AND
  L + sprites <= 307 (311-line 128K frame: the commit fits before line 16; one line per sprite + 17 for
  the map + margin); otherwise V_PEND = 1 and s_int commits at the next interrupt (line 248, bottom
  border) at 28 MHz - the same displayed frame as a commit at line 176, outside the game frame.
  dcom drops a pending commit when a non-play screen came after the render ($7F set by the
  sprites-off stubs). (58850) is captured at the render end (V_N58) for the clip. Pieces are
  committed top to bottom, so a commit the beam catches up with has done the top rows first.
- COMMIT I/O: patterns by OUTI x 64 (8 x 8 unrolled; 0x5B decodes the low byte, so B is free) instead
  of OTIR; attributes by 0x303B = sprite (bits 6:0; the pattern upload is done) + 5 x OUTI to 0x57
  instead of $34 + 5 NEXTREGs. No $09 lockstep (it would also be needed only for $34 -> 0x57).
- MUSIC: the game ticks its AY player (bank 1 0xD4DE via trampoline 0x5C70) up to 3 times per game
  frame (65225, 65249 via 5C61, 65255): about 50 Hz at 3.5 MHz, but bunched into a few ms at 28 MHz
  then ~50 ms of nothing. All its register writes go through 0xD6D4 (LD BC,FFFD / OUT / LD BC,BFFD /
  OUT / RET; also the silence routine 0xD6F7). Hooks: 0xD4DE opens a tick slot, 0xD6D4 stores the
  write in the slot (registers >= 14 straight out); s_int sends the oldest tick each interrupt (a
  second one when 3+ are queued); a full queue (4) sends its oldest at once. The player still runs
  exactly where it did - game logic and memory untouched; the player has no IN / alternate
  registers / IY (checked by disassembly). In the verifier only one interrupt per game frame
  exists (the RZX's), so most ticks go out early there - the unit test covers the 3-per-frame case.
- TILE COMPOSER (odraw): nibble-expansion tables X8T (page 28, built at the first render) replace the
  bit loop: out = old & ~(m|b) | b & 0x11 | ink & m per byte, empty rows skipped. Same tiles,
  11.4k -> 7.0k T for a dense one-object tile (3.4k fixed cost per tile remains: clear + passes).
- Verifier: beam model (frame start = line 248, then patched T); commits checked where they happen
  (render end or the next 65172 event), dropped commits checked; AYModel = the queue + the
  original's chip state (after each tick sent the chip = the original's registers at that tick's
  close); bank-1 sites with entry-point proofs. Failure keys now always END with '!' (four unit
  checks had 'FAIL! detail' keys that the '!' suffix test could never see).
- Dean's video of diagnostic 71222105 (2026-10-19): blue band short, at the top of the border
  (deferred commit at the interrupt, done well before line 16). YELLOW in long stretches - solid on
  the ROUND 1 READY screen (frames that do almost nothing) and in calm play mostly where no blue
  band shows: taken as a FALSE overrun signal - probably the frame-start clear of $C8 bit 0 ran while
  the ULA INT was still asserted (frames without a deferred commit reach dfst within microseconds of
  the interrupt), so the flag set itself again. Hypothesis, not confirmed. Diagnostic since then:
  dfst (now in the alt ROM, with dfend) waits up to 255 polls for $22 bit 7 = 0, clears $C8, reads it
  back (V_CLRF); dfend shows yellow only when that clear took, magenta otherwise; a deferred commit
  restores the frame's colour (V_BCOL) instead of black. The collected-diamond row below the play
  area in the video is the game's own HUD.
- Not done: tile-build cap per render (offered); DMA (pattern / map copies; must stay clear of the
  interrupt); copper (no); render start fixed cost per tile.
- Approximation: the verifier's beam model runs 1792 T (224 x 8) per line and wraps at 312 lines
  (48K timing); 128K timing is 228 T x 311 lines. It only picks which commit path each render takes
  in the replay (both are checked); the asm's room test uses 311 lines.

## No rainbow border + collectable insides + playthrough sheets (2026-10-19, cf017271)
- BORDER: profile objects "1-14" (rainbow pieces, opaque and masked) and "15-255" border false.
  Thrown rainbow (graphics page 0xC3, OR-only plotters 60105-60130): class colours default
  {"pages": {"C3": 1}, "palettes": {"1": {"outline": "transparent"}}}; CLASSTAB bit 0 = class without
  outline -> store key bit 1 (V_KEY) and nooutl turns the entry's outline pixels (2) into 0. BUG found
  by the verifier's pixel check (sprite pixels vs the original plot; registers and memory passed):
  attr2 was CLASSTAB's byte, so bit 0 (the new flag) became X8 and every thrown-rainbow sprite sat
  256 px to the right. Fix: AND 0xF0 (LEARNINGS 1.4).
- INSIDES: page 25 (in the .nex as bank 12's upper half): FILLM = per opaque code 15-190 the enclosed
  paper (8 rows; profile `fills`, from the game's island graphics, identical on all 7 islands: the 2x2
  groups c..c+3 from 23 joined before the flood), FILLC = per-code override. ocomp's opaque path
  calls ofill: V_FPIX = the fill pixel pair (0x33 = palette pixel 3 of the tile's bank: the contrast
  colour of that ink, Config.tile_palette; 0x11 black / 0xFF white for overrides); odraw ORs it
  under the mask. Unit control: odraw.fc NOP -> inside not drawn, detected.
- Unit control 'no black border' runs on a profile copy with every border on (no object has one
  now; a control that cannot fail proves nothing); its base must pass first.
- SHEETS (PLAYBOOK 3b, Dean 2026-10-19): `python -m nexclash.rainbow_z80n sheet RZX... -o PREFIX` ->
  PREFIX_{PLAYER, ISLAND1-7, COLLECTABLES}_{PAINTING_SPRITES, REFERENCE_ALL_SPRITES}.png + layouts.
  Capture by `rzx.trace` (C simulator, the 28 bookmarks + both RZX in ~12 min). Game facts used:
  - objects: 54533 (creature / player record IX, builder D4A8; allocates codes at 54574), 50614
    (the thrown rainbow, C5A8; codes at 50635), 53318 (single pieces); the band lists at 0x6D3C
    are linked through the descriptors (0xB800 + code - 6: gfx, screen offset, next code + plotter);
    the walker reads the code at 59513. Pieces of one object = one figure; a boss's objects
    (graphics in 0x7800-0x7EFF) = one figure.
  - graphics buffers per island: creatures 0x9400-0x9EFF, boss 0x7800-0x7EFF (constant within an
    island) -> colour keys 'I<island>:<addr>'. Fixed: player 0xD662 + 144 k (k 0-7, 24 rows x 6 bytes:
    mask / gfx interleaved, 3 bytes wide), items 0xDB-0xDE, thrown rainbow 0xC3xx.
  - The PLAYER's graphics are SHIFTED IN PLACE (60300: rotate mask + gfx right/left to x & 6; the
    shift now at 0xC676 + n): an address holds other pixels after a move - the old sheet keyed them
    by address and showed corrupted players. Keys 'G<start>.<row>.<byte>' of the unshifted pixel
    (shifted_key); the engine must do the same when it applies painted colours.
  - Coverage (graphics bytes drawn / non-zero bytes of the island's buffer): creatures 53-88%, boss
    14-29%; the rest is either never drawn in the playthrough or not figure graphics (not resolved).

## What the verifier checks (rainbow_z80n.verify, every event)
Each cell hook = original (registers incl. F, memory) and the object maps = the model; at every same-map redraw of an opaque
object's cell the game's tile = the stored one; render start: the modelled objects give the game's own back-buffer cell, the
tiles and their keys = the model; band ends: screen writes = the model's rows; render end: staged = committed patterns and
attributes, or deferred / dropped; the chip = the original's registers after every tick sent. Recorded play never reaches
the 4-wide leftward entries (LEFT4, the boss): 96 synthetic pieces and the boss rounds cover them.
Known non-game case: a 6-wide piece at column >= 27 wraps on the ULA, the sprite clips.

## Lessons
- [kb lesson.negative-control-must-reach-path: this engine] the figure "negative control" and
  "store stale-pattern control" were n/a on every state - they read the
  committed attributes, which are only staged at piece time (found 2026-10-11).
- [doc LEARNINGS 1.4] only the pixel check against the original plot saw attr2 take a flag bit as X8 (sprites 256 px right).
- [none: 2026-12-26, notes of the removed first engine sorted into this file and games/rainbow_z80n_facts.md]

## Friction
- reuse: [none: text moved, no build work]
- retries: [none: text moved, no build work]
- environment: [none: text moved, no build work]
- hand-rolled: [none: text moved, no build work]
- scratch: [none: text moved, no build work]

## Technique use
- [none: text moved, no build work]
