# Match Day (Ocean, 1985; Jon Ritman / Chris Clarke) - engine `matchday`

48K. Code: nexclash/matchday.py (facts, shadow model, sheets, preview, build, verify, unit tests,
recolour), asm/matchday_hooks.asm, docs/profiles/match_day.json (after any .asm edit:
`python tools/asm2profile.py match_day`). Dispatch: nexclash/engines.py, `is_matchday` (profile
signature).
Reference (specnext/reference/match_day/): Match_Day_1985_Ocean.z80 + Match_Day_1985_Ocean.rzx
(Dean, 2026-10-20; 6210 frames, 124 s: title, menu, walk-on scene, the first ~6 match minutes with
a goal and a keeper dive) + Match_Day_spectrumcomputing.rzx (50403 frames, 1008 s; from
spectrumcomputing.co.uk entry 3067, supplied by Dean 2026-10-20; its own start snapshot: code
identical at every plotter / line writer, 13 bytes of game state differ). Manual: gamesdatabase.org scan (image only, no text layer).

    python -m nexclash.matchday sheet   Match_Day_1985_Ocean.z80 Match_Day_1985_Ocean.rzx Match_Day_spectrumcomputing.rzx -o match_day
    python -m nexclash.matchday preview Match_Day_1985_Ocean.z80 Match_Day_1985_Ocean.rzx --at 2200,3760,5400,6100
    python nexclash.py auto Match_Day_1985_Ocean.z80 --rzx Match_Day_1985_Ocean.rzx --rzx Match_Day_spectrumcomputing.rzx --no-record

## Next session
Stage: 4 (2.4)   State: 2.4 release candidate + test build in test/Match Day 2.4 nxb, not stamped; 2.2 published
Inputs: reference-local/match_day (record rework v23)   Branch: nxb-match-day
Checks: the owner plays the 2.4 test build; then selftest --game match_day --verify --stamp, doccheck
Pending user answers: 2.4 on the Next; crowd tiles or still stand, kit shades (2.3 open)
Start with / Read: "2.4" and its evidence README; "2.3"

## Status
Published: 2.2 (rework v21, automap off, loading picture); 2.3 (below): test copy. 2.4 (below, 2026-12-16): the
painting in a .nxb picture pack; release candidate and test build in test/Match Day 2.4 nxb; not stamped.

## Snapshot (0b)
- 48K, PC 0x0038 (in the ROM IM 1 handler), DI, IM 1, I=0x3F, SP 0xBDBC, border 0. Title/menu.
- In game: IM 2, I=0x3B, vector 0x3BFF -> 0xFFFF (x4729 in the RZX); menus run IM 1 (x1231).
- ISR (`isr`): reads the interrupted IY (ROM keyboard scan: LD C,(IY+7) at 764...), uses AF'
  (35320, 35352, 45917), <= 24 bytes of stack, OUT (254) only. Slots never touched: 3, 6.
- Plain conversion: tail 0xBD5C (converter default, checked safe).
- RZX: one segment; SZX snapshot with a ZXPR block (skoolkit warns "unsupported", harmless).

## Game facts (from the code + the RZX)
- Every figure is drawn by XOR straight to the screen; each draw erases the old image and draws
  the new one in ONE pass (old XOR new per byte; separate old / new loops when the address moved).
- Players: 0x8B45, IX = object record (27 bytes). 16 pitch objects at 0xB4FC + 27k (k = 0..15),
  the spare 0xB6AC (the keeper's second half while diving, also walk-on scene). Callers 0x821F loop
  (return 0x8223), 0x8250 loop (0x825A), 0x826D (single). The depth sort SWAPS whole records, so a
  figure changes IX between frames: identify a figure by its buffer pair (IX+0x14..0x17).
  - Fields: +0 flags (bit 0 = upper-body variant, bit 5 = which buffer, bit 6 = bottom-edge
    path), +3 frame, +5 x, +7 y, +8/9 new screen address, +0x0E STRIP colour, +0x0F SOCKS colour,
    +0x10 upper-body frame, +0x14/+0x16 the two image buffers (3 bytes x rows).
  - 0x8DEC builds an image: HL = graphics, B = rows/2 (TWO rows per iteration), A&6 = shift
    (0 / 2 / 4 / 6 px: 0x8E04, 0x8E9B, 0x8E1C+0x8E30 RLD, 0x8E57 stack). 28-row frames at
    0xC460 + 56n (n = 0..119; 72.. = the keeper's dive, left half 2k / right half 2k+1, 16 px apart);
    the 0x8CDA path: the frame's lower 14 rows + an 18-row upper body at 0xDDC0 + 36u (u = 0..17:
    arms up, headers, throw-ins), upper body first in the buffer.
  - 0x8ECE dispatches on ($93AC) (old + new row counts) to the XOR loops 0x8EF0-0x9165 (unrolled,
    clipped at the screen edges); the draw runs from the buffer's end = bottom row, upwards.
  - Cell paints 0x9168-0x9348 (writers 0x934E / 0x9369 / 0x937D): old cells back to the pitch ink
    ($93A5), new cells: bottom 1-2 cell rows (BIT 2 of y) IX+0x0F, 3 rows above IX+0x0E.
  - Socks indicator (Dean, 2026-10-20: "the player is indicated on-screen by his socks turning the
    colour of the rest of his strip"): 0x82BD-0x82CD writes the controlled players' IX+0x0F
    from $897F / $8981.
- Ball: 0x9FCF: shadow (B=1) then ball (5 rows) through 0xA046 (XOR old + new, 2 bytes a row);
  graphics 0xA111 + 14 * (x & 7) (pre-shifted); off screen = address 0x2000 (a ROM write).
- Scenery writers, all stay on the ULA: XOR line / block writers (pitch lines, boxes, goals, net):
  0x5F2A / 0x5F2E, 0x62D3 / 0x62DB, 0xE73B-0xEBED, 0xEC50-0xECB1, 0xEF3F-0xEF74, 0xF049-0xF0BA, 0xF198-0xF1C9; overwriters: screen
  clears 0x87DF / 0xEFAD, crowd copier 0x9936-0x9987 + 0x99DF attrs, the walk-on scene's 2x plotter
  0x95A6 (overwrites), text 0x5F2B.., 0x6136.., HUD.
- Pixel readers (an2 pass over BOTH recordings, 56k frames): every read of a figure byte is a writer
  reading the byte it rewrites (XOR writers, overwriters, the crowd LDI once); no collision or logic
  reads the screen -> no virtual reads needed.
- Shadow model (matchday.Capture): figure XOR writes into a 1-bit shadow, overwriters clear the
  shadow at the bytes they write; ULA XOR shadow = scenery only, checked by eye on 5 frames
  (preview) and by the per-figure footprints (XOR of the footprints == the shadow).
- Overwriters on figure bytes in the RZX: 0x9973 crowd copier x4 (a figure at the top edge), 0xEFB3
  screen clear x145 (end of the match part): both handled by the overwriter rule.
- Menus: "Main Menu", "Change Match Details" (length, difficulty, players, computer opponent,
  Colours: strip colours, border), "Change Team Names", pause key, "FINAL SCORE", "Kick Off",
  "Start Second Half", "Begin Extra Time", "MATCH TO BE DECIDED BY REPLAY" (strings at 0x5Fxx-0x7Exx).
  Team colours come from the menu at run time -> sprites must take IX+0x0E / IX+0x0F live.

## Coverage (sheet, both recordings)
- Frames drawn 0-115 (of 120), upper bodies 0-17 (all), ball all 8 shifts. Frames 116-119 (one dive
  pair look-alike + two halves) only "From the code" (2 figures). Dive halves are joined on the
  sheet only as matching pairs (2k left + 2k+1 right): the alternate-frame lag mixes steps.

## Dean's decisions (2026-10-20)
- Players SOLID: the see-through pixels (paper enclosed by the figure, `matchday.enclosed`) in the
  PITCH GREEN, opaque (14:08; replaces "opposite team's colours" 14:01 and "black" 14:05): the
  lines behind a player no longer show through. Preview: match_day_PREVIEW_solid.png.
- Bottom edge: as the original (figures drawn over the score line, no clipping).
- Keeper dive "torn in half" (Dean, from the preview): the ORIGINAL tears the same way - the keeper
  and the spare object 0xB6AC are drawn on alternate frames, so while the camera scrolls one half
  lags one update (~4 px; RZX frame 3760: halves 12 px apart instead of 8 by ink, frames 92/93 fit
  exactly 16 px apart). Fix (Dean 14:08: "still has a tear" = fix it): the spare half's sprite is
  shifted by (camera x at its draw - camera x at the keeper half's draw) (camera = 0xE60B), so
  both halves sit where they would at the same camera position; the shadow model and the logic
  unchanged. Preview: match_day_PREVIEW_dive.png (top original, bottom planned, frames 3746-3790).
- No further recording of his own (14:08); then supplied the spectrumcomputing.co.uk RZX (14:13),
  which covers all but frames 116-119 (unit tests for those).
- Sheet: Dean paints it later; build with the defaults (roles) until then, recolour afterwards.

## Phase A proposal - AGREED by Dean 2026-10-20 16:43 ("1-3, i agree"; no messages over the pitch)
- Sprites: every player (both teams, keepers, the dive joined), ball, ball shadow. ULA: pitch,
  lines, goals, crowd, clock, score, menus, the walk-on scene (2x overwriting plotter, no clash
  problem on a still screen).
- Colours by ROLE: sheet swatch 1 (orange) = the object's STRIP colour (IX+0x0E), swatch 2 (lilac)
  = its SOCKS colour (IX+0x0F), both from the game at run time (menu colours and the socks
  indicator keep working), swatches 3-15 fixed colours. Default: the bottom 8 rows SOCKS, the rest
  STRIP; ball / shadow white. Paper bits are paintable (outline / filled gaps).
- Depth: lower on the screen (nearer) in front; ball by its ground (shadow) position; shadow under
  every player.

## Open (ask, do not decide)
(none from phase A; Dean found no message window over the pitch either)

## Patch design (phase B)
- Every plotter keeps running; its 42 screen / attribute writes become NOPs (matchday.SCREEN_NOPS:
  the player XOR loops 0x8EF9..0x914E, the cell paints 0x9356..0x9385, the ball 0xA048..0xA05F),
  so registers and game memory stay the original's and the ULA keeps only the scenery.
- Hooks in alt ROM image 1 at 0x2300-0x2C51 (ROM 0x22CB-0x3BFE is never read: scan, both
  recordings; 0x3BFF/0x3C00 = the game's IM 2 vector FF FF stays ROM; nothing at 0x3D00-0x3DFF).
  Sites (original bytes checked): 0x8DEC e_bd (image build), 0x8D63 e_clr (the 4-row clear),
  0x8B5C e_pl (CALL 0x8ECE, the XOR draw), 0x9D15 e_ball (CALL 0x9FCF), 0x817F e_frame (match
  loop pass), 0xE62C e_cls (screen clear at match set-up), 0x819D e_exit (match loop exit).
- State: RAM page 26 at MMU slot 6 only while a hook runs (slot 6 = the only slot the IM 2 handler
  never touches -> interrupts stay ON); row tables (4-bit nibbles per graphics row, colours and
  the green fill baked in) pages 28-31, one row's page at slot 6 while a pattern is built. Hook
  stack 0x5BA8-0x5BFF (printer buffer bytes the game never touches). Hooks run at 28 MHz.
- Images: each figure keeps a ring of its last builds / clears (dest, graphics row, shift, seq);
  e_pl rebuilds the shown image row by row from the newest entry covering each buffer row (the
  game reuses, partly rebuilds and clears its two buffers per figure). Figure k = buffer pair
  index (IX+0x14 - 0xB736) / 192 (the depth sort swaps records). Patterns double buffered (built
  while the other shows, switched in e_frame).
- Colours: per-sprite palette offset per (strip, socks) pair (index 1 = IX+0x0E, 2 = IX+0x0F;
  16 banks, allocated on demand), fixed colours 3-15, fill = palette index 7 (pitch green 0x14).
- e_frame: sprites in depth order (shadow first, then players and ball by bottom y: lower =
  in front), the dive's spare half 0xB6AC shifted by the camera difference (Dean's tear fix).
- Recolour: RECOLOUR / recolour() (no rebuild); colours file docs/profiles/match_day_colours.json
  (none yet = the role defaults).

## Verification notes
- The verify models the new image AS AT THE DRAW (0x8ECE): 0x8D63 clears the top 4 rows of the buffer drawn later in
  the same call (RZX frame 3882, an arm-up figure at the right edge).
- Explained (original behaviour): "edge-dispatch debris" (the XOR loop dispatched on old + new column counts at the
  edge leaves stray columns) and "sprite shows the image column the original culls at the screen edge" (2 columns
  of a 3-column shifted image); both in the unit walks off / onto both edges.

## Hardware risk review (6b, 2026-10-20)
- DivMMC: no hook code at 0x3D00-0x3DFF (code ends 0x2C51). Interrupts in hooks: per-instruction safety check +
  negative (state page at slot 3). Raster: sprites switch in e_frame, not raster-synced (tearing: checklist).
- Speed: hooks ~14,900 T a TV frame at 28 MHz (4500 frames; a match-loop pass per ~3 frames): see 2.1.
- IM 2 vector at 0x3BFF read from the alt ROM image: left FF FF (the build refuses longer hooks).

## Hardware round 1 (Dean, 2026-10-20 18:42; builds 5bda1d78 / 6188bacd): fixed in round 2
- Title picture, menu icons, team names: the game keeps them in the printer buffer 0x5B00-0x5BFF, which NEXLOAD
  overwrites: z80tonex keep_printer_buffer, nextboot nexload=True; hooks save the 88 bytes under their stack.
- Slowdown (no frame sync in the match loop): builds, XOR draw and ball at 28 MHz (round 2), paced to the original
  in 2.1; the IM 2 handler's timed beeper loops at 3.5 MHz (isr_w / isr_x). Fill 0x1C (index 13), pitch attr 0x67.

## Rework (opt-in): whole alt ROM image + start-up tail (engine matchday_v2, `--altrom-fill whole`; 2.0)
Jon Attree, 2026-11-04 (refactor-unpinned 70a2529, pilot runs/match_day 4a6493d): matchday_v2.py, matchday.py
with the shared whole alt ROM fill (NextZXOS's ROM3 IM 1 handler CALLs 0x386E, 0xFF there. The menus run IM 1; only
NextZXOS's DivMMC trap hid it.) and the start-up tail at 0xBE00 (the default sat on the trophy screen's attributes
0xBD40-0xBDBB, read by PC 46378 at frame 140; 0xBDC0-0xBFFF is first written by PC 34581). Verifier: nextboot.alt_image,
the IM 1 handler at every 0x0038 (enNextZX.rom's ROM3); negatives rom3_left and the old tail. Plain 02fd1835, sprites
ec0706e9: both recordings IDENTICAL, unit 461 PASS (record rework v2); JNext: trophy clean. Superseded by 2.1.

## Hardware checklist
- Plain match_day.nex and match_day_sprites.nex both start (title, menu, match).
- Players, ball and shadow as sprites; no clash; pitch lines hidden behind players (green fill).
- Team colours from the Colours menu; the controlled player's socks indicator.
- Keeper dive joined (no tear); depth: nearer players in front, ball by its shadow.
- Bottom edge: figures over the score line as in the original; both side edges while scrolling.
- Half time, full time, replay / extra time screens: no sprites left over.
- Game speed equal to the plain build (round 2: +2.7 % measured); match sound / music at its normal
  pitch and tempo; any tearing.
- Title picture, menu icons, team names (and the cup's team names) intact in both builds.
- 2.3: each line alone and both; the crowd moving; the clock box and score line; Change Colours; no Layer 2 left
  on in the menus, walk-on or half time; pace as 2.2.
- 2.4 (test build, Painted scenery on): the painting with the .nxb beside the patch; without it the game's own pitch.

## Lessons
- [card patch.pace-limiter §Use / do not use] (engine refactor, 2026-11-07) A limiter that pays a signed debt once per
  pass (v2.1's w_pay) does not swap onto hlib_pace: the library waits at each window's close and carries only time
  behind. Moving it changes when the waits happen (and the draws' beam times), so it is a re-tune and a pace re-proof,
  not a change of calls. Check this before planning a port.
- [card patch.whole-altrom-image §Use / do not use] whole alt ROM image: the menus run IM 1 into 0xFF bytes once
  DivMMC no longer traps 0x0038 (RST 38 recursion; ROM paths 0x004A from frame 1); "Rework (opt-in)".
- [tool nextboot.rom_paths] the trophy corruption was the converter's start-up tail on the trophy screen's
  attributes; tail 0xBE00 ("Rework (opt-in)"); `auto` proves every tail.

- [card patch.whole-altrom-image §Verification] (rework, 2026-11-04) with the shared whole fill the verifier's
  model comes from nextboot.alt_image, so the old-image negative (rom3_left) is a flag on the patch, not a second
  build; detected by the IM 1 check at every menu interrupt. The tail proof's negative (the old tail) runs
  rom_paths on a build kept out of `auto`'s own .nex list.
- [none: v2.1 ported onto main unchanged; its findings are in "Rework v2.1" below]
- [deferred Open: reconsider when Hysteria's recolour is next touched] (2.3) `recolour` without --game stops at
  Hysteria's check (KeyError 36414 on another game's .nex, not ValueError): the 2026-11-27 refusal's real cause.
- [local: an .nxc toggle cannot add banks] (2.3) the painting went ZX0-packed into free bytes of 2.2's banks and is
  unpacked at start-up into unlisted pages, as Super Tank Simulator 1.1 did.
- [doc docs/BRIEFING.md §A3. Patch memory strategies (our Next-side runtime; engine-independent)] (2.3) the stub's
  20-byte register block is the first byte after the hooks; the boot check caught code placed there.
- [local: s_cols / s_crowd slips the layer check caught] LDI carries into D at column 255; INC sets P/V (step before
  LDI); INC L does not carry at the end of a 256-byte block.
- [deferred Open: reconsider when a second pixel-step scroller lands (Green Beret's painted stages)] (2.3) one shared
  Layer 2 camera layer (pixel-step column ring, packed pages, 0x123B model, copper HUD clip); Skool's is 8-px columns.
- [local: the palette check expects the patch's sources] (2.4) it read PE_KIT / PE_FIX from the page, so the kit
  negative moved its expectation too (NOT DETECTED); now patch.kit_bytes / fix_bytes: detected (4,588 failures).

## Lesson use
- [none: 2.4 read no shared lesson; the reader's checks follow docs/formats/NXB.md]

## Technique use
- patch.whole-altrom-image: no help: rework not applied, output pinned (record pin)
- patch.whole-altrom-image: used: matchday_v2 builds with the shared whole fill and verifies against the Next's image
- patch.hybrid-display-replacement: used (2.3): the ULA keeps running under Layer 2; the card got Match Day's copper HUD clip

## Friction
- reuse: [deferred Open: reconsider when a second pixel-step scroller lands (Green Beret's painted stages)] 2.3's Layer 2 camera layer and its verifier model; tools/sjasmplus asm2profile.assemble and coloursheet's owners() reused
- retries: [local: the stub register block and two asm slips, each caught by the boot check or the layer check]
- environment: [local: OverSpec scenarios: --patch-options wants the .nxc on the command line and no load step; the joystick refuses while the debugger holds the machine, detach first]
- hand-rolled: [local: OverSpec lockstep pace by match-loop pass (breakpoint hit counts) and the picture driver, pilot run folder work/]
- scratch: [none: probes (loop, screen, crowd) stayed in the pilot run folder: their findings are in "2.3"]
- environment: [local: 2.4's full verify 1h55m on a loaded machine; nxb-packs moved mid-work: merged in]

## Rework v2.1 (opt-in): speed pass (engine matchday_v21, NEXCLASH_REWORK=matchday_v21 + `--altrom-fill whole`)
Jon Attree, 2026-11-05. Target ORIGINAL (within 2 %, never faster than -2 %
in a trial). v2.0's hooks left every exit at 3.5 MHz (NEXTREG 7,0) and ran the game's own drawing at 28 MHz unpaid:
+2.4 to +4.1 %, the fastest third of updates +11 %. A copy of matchday_v2.py (nexclash/matchday_v21.py) with its own
hooks (asm/matchday_v21_hooks.asm, a copy of Dean's with the changes below; docs/profiles/match_day_v21.json) and pace
model (docs/profiles/match_day_v21_pace.json). Dean's files, matchday_v2 and both earlier builds are unchanged.
- Speed: every entry selects NR 7 at 0x243B and reads it (the stub's start-up leaves NR 8 selected; LINEHL and
  isr_x select 7 again, so an interrupt between an entry's OUT and IN changes nothing), latches it, runs at 28 MHz and
  gives the latch back on exit (never a fixed 3.5 MHz). isr_w / isr_x keep
  the handler at 3.5 MHz as Dean's did (its beeper loops are timed), now with the slot-6 page and R kept as well.
- Pace windows: e_objs (new site 0x8194, CALL 0x81FB: the 16 figures' draw calls), e_obj (new site 0x8B45, a light
  path inside e_objs' window), e_ball, e_frame (the crowd copier 0x9898 now inside the window at 28 MHz). Each window's
  target is the original's T for the code it runs fast, built up by the hooks: the image build (exact: 4 paths x B +
  the 0xFFB8 copy), the code after it (by return address), the XOR draw + cell paints (base[key] + adjust[key2], fitted
  on both recordings: mean error 21 T of 6,817, bias 0.003 %), the call's own code (433 T, +1014 T when it draws, +493 T
  with the clear), the loop (1328 / about 1880 T), the copier (10 / 18359 / 19316 T), the ball (mean 1950 T). The
  window's real time is read from the video line (NR 0x1E / 0x1F) less the interrupt handler's lines (ISRACC, added by
  isr_x), long windows ticked at each inner close. DEBT (1/16 lines) = real - target, carried (at most ~4 frames behind),
  paid in e_frpost once per match-loop pass by waiting on the line when the build is ahead.
- R: every hook leaves R as the original's count at its resume point (the game reads R at 0x8443); the verifier now
  compares R at every event (CMP includes R).
- Printer-buffer hook stack: 64 bytes (deepest hook 24 + the interrupt's 26), copied with unrolled LDI.
- Verifier: models the NextReg port pair (NR 7, 0x56, the line from a 3.5 MHz-rate clock), runs the figures' events
  inside 0x81FB as in e_objs' window (28 MHz, W_OBJ), checks every e_objs call against the original (side check at
  0x8194 with a copy of the Next state), every build / draw / copier target against the original's own T, the exit
  speed = the incoming one, the safety check against the registers at the last game instruction.
- Proof scripts (pilot runs/dean_match_day/work/v21): matrix_neg.py (every-site clock matrix + negatives: forced
  3.5 MHz exit, limiter removed, R one off), isr_unit.py (isr_w / isr_x on the simulator + negatives), mkpace.py and
  events*.py (the pace model's fit).
- Shared pace library (2026-11-07): not ported, by decision: v2.1 pays a signed debt once per pass (w_pay);
  hlib_pace waits at each window's close, so a port is a re-tune and a pace re-proof (Lessons).

## 2.3: the owner's painted look (engine matchday_v23, NEXCLASH_REWORK=matchday_v23 + `--altrom-fill whole`)
2026-12-01. Two standard lines over 2.2: "Enhanced colours" (colour set Enhanced) = the owner's painted players,
"Painted scenery" (display toggle) = his painted pitch and crowd. Both off = 2.2: the .nxc rebuilds a622ff6c.
- 2.2 = rework v21's build (c2af178d) + the tape's picture in the header (a622ff6c), every bank equal. The record
  lists v21 and v23; `recolour --game match_day` picks matchday_v23 and reproduces 2.2 (the 2026-11-27 refusal: Lessons).
- Code: nexclash/matchday_v23.py, asm/matchday_v23_hooks.asm (INCLUDEs v21's hooks unchanged), asm/lib/dzx0.inc;
  v21 is loaded as a private copy (B) for the verifier's overrides. The options change disjoint bytes of banks 2.2
  lists: Enhanced 10 (flag), 12 (pg_getbank 0x397B, JP at getbank), 13 (ball rows), 14-15 (row tables); Painted
  scenery 10 (s_setup 0xD080, tables; 2.4: 11, the reader), 12 (s_frame / s_cols / s_crowd / s_off 0x3A40, CALLs in
  e_frpost / e_cls / e_exit, page 25), 13 (page 27 tail), 15 (page 31 tail).
- Figures: the sheet read per pixel: 1 strip, 2 socks, 3 strip in shadow, 4 socks in shadow, 5-15 its eleven
  colours (9-bit), grey see-through (no fill). pg_getbank fills a bank per team pair: 1-4 from KIT by the game's
  3-bit kit colour. Kits are 3-bit inks; the original shows them BRIGHT through the pitch attribute (0x934E keeps
  BRIGHT and paper), 2.2 plain; no bright kit choice exists, so KIT is the owner's table as proposed.
- Pitch: Layer 2 (banks 16-18) under the sprites, over the ULA, which keeps running. Picture column-major in pages
  40-71, crowd tiles (t = 3 shift + block) in 72-73, unpacked by s_setup (2.4: from the pack). s_frame (in
  e_frame's pace window, after the copier): new columns since the last pass (the camera moves -2 / 0 / +2 between
  passes; all 256 after Layer 2 was off), the crowd, NR 0x16 = camera. Writes through the 0x123B window, picture
  page at slot 6. s_off at e_cls / e_exit: the menus, walk-on and half time stay the ULA's (the loop only runs over
  the pitch). A copper list clips Layer 2 to x 0-223 on lines 0-25 (the clock box) and lines 0-183 (score line).
- Crowd: 'tiles' (default): the painted tile where the copier put the game's (place p from its operand 0x9939 + 14p,
  byte i at screen column (E0 + 4p + i) mod 28, E0 = ((-camera) & 0x18) / 8): it changes when the game's does.
  'still' (`--crowd still`; the record's *_still outputs): the stand painted in the picture, scrolled with it.
- Painted scenery alone: 2.2's figures' green fill (index 13) becomes the darker mown green (73,146,73).
- Results: each look IDENTICAL on both recordings (record rework v23, stamped); OverSpec pace within +0.54 % of 2.2.
## 2.3 open
- The owner's look: played on his Next 2026-12-02, good, Painted scenery a beta; crowd tiles or still stand and
  the kit shades not answered here.

## 2.4: Painted scenery read from the picture pack (matchday_v23; branch nxb-match-day, 2026-12-16)
2.3's menu. The painting left the .nxc for the one entry of `Match Day (1984)(Ocean).nxb` (game_id match-day-1984,
fits match-day.pitch.1, codec nxc.match-day-pitch-zx0@1; 24,445 bytes), read once at start-up by
asm/lib/nxb_reader.asm (bank 11's page 22): 12,627,749 T + the card read = about 501 ms (25 frames) before the first
frame, never in play. No pack, a damaged entry or another game's pack: PS_OK stays 0, s_frame returns at once, the
game plays as with the option off (verified, `PACK_READ`). The .nxc's Painted scenery set: 2,807 bytes
(2.3: 23,225). Layout, recipe, results, OverSpec: evidence/2026-12-16-nxb-match-day/README.md.
